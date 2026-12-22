package transport

import (
	"encoding/binary"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"

	"haejillyeok/game/internal/rooms"
	"haejillyeok/game/internal/testkit"
)

func check(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func TestSocketAndQuickJoin(t *testing.T) {
	db, rules := testkit.Database(t)
	manager := rooms.New(db, rules)
	s := &api{Manager: manager, tokens: newVerifier([]byte(strings.Repeat("x", 32)))}
	defer s.Stop()
	h, err := s.User(10000000)
	check(t, err)
	g, err := s.User(10000001)
	check(t, err)
	created, err := s.Execute("", rooms.Command{Op: rooms.Create, Name: new("별관"), User: h}, time.Now().Add(time.Minute))
	check(t, err)
	roomID := created.(rooms.Detail).ID
	for range 2 {
		id, err := s.QuickJoin(g)
		check(t, err)
		if id != roomID {
			t.Fatal(id)
		}
	}
	rows, err := s.Search(g.ID, " 별 ", 0, 10, 0)
	check(t, err)
	if len(rows) != 1 || !strings.Contains(string(rows[0]), `"joined":true`) {
		t.Fatal(rows)
	}
	server := httptest.NewServer(s.routes())
	defer server.Close()
	now := time.Now().Unix()
	token, err := jwt.NewWithClaims(jwt.SigningMethodHS256, jwt.MapClaims{"sub": fmt.Sprint(g.ID), "iat": now, "exp": now + 60}).SignedString(s.tokens.secret)
	check(t, err)
	req, err := http.NewRequest("GET", server.URL+base+"/"+roomID+"/ws", nil)
	check(t, err)
	req.Header = http.Header{"Cookie": {"guest_session=" + token}, "Origin": {server.URL},
		"Connection": {"Upgrade"}, "Upgrade": {streamProtocol}, "X-Game-Host": {req.Host}}
	res, err := http.DefaultClient.Do(req)
	check(t, err)
	defer res.Body.Close()
	if res.StatusCode != 101 {
		t.Fatal(res.Status)
	}
	ws := res.Body.(io.ReadWriteCloser)
	read := func() string {
		var size int32
		check(t, binary.Read(ws, binary.BigEndian, &size))
		if size < 0 || size > 1<<20 {
			t.Fatal(size)
		}
		data := make([]byte, size)
		_, err := io.ReadFull(ws, data)
		check(t, err)
		return string(data)
	}
	send := func(data []byte) {
		check(t, binary.Write(ws, binary.BigEndian, int32(len(data))))
		_, err := ws.Write(data)
		check(t, err)
	}
	send([]byte("accepted"))
	if read() != "ping" {
		t.Fatal("ping")
	}
	send([]byte("pong"))
	if !strings.Contains(read(), "room.snapshot") {
		t.Fatal("snapshot")
	}
	for i := 1; i <= 6; i++ {
		data, err := json.Marshal(object{"type": "chat.send", "request_id": i, "text": "시발점 FUCK"})
		check(t, err)
		send(data)
		reply := read()
		if i == 6 {
			if !strings.Contains(reply, "RATE_LIMITED") {
				t.Fatal(reply)
			}
			break
		}
		if !strings.Contains(reply, "OK") || !strings.Contains(read(), "시발점 ***") {
			t.Fatal(reply)
		}
	}
	if _, err := s.QuickJoin(g); err == nil || err.Error() != "ROOM_UNAVAILABLE" {
		t.Fatal(err)
	}
}
