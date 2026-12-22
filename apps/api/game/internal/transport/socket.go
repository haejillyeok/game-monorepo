package transport

import (
	"encoding/json"
	"net/http"
	"net/url"
	"slices"
	"strings"
	"time"
	"unicode/utf8"

	"haejillyeok/game/internal/rooms"
)

func validOrigin(r *http.Request) bool {
	raw := r.Header.Get("Origin")
	if raw == "https://"+r.Host {
		return true
	}
	source, err := url.Parse(raw)
	if err != nil || source.Scheme != "http" || source.User != nil || source.Path != "" || source.RawQuery != "" || source.Fragment != "" {
		return false
	}
	local := []string{"127.0.0.1", "localhost", "::1"}
	host := url.URL{Host: r.Host}
	return slices.Contains(local, host.Hostname()) && slices.Contains(local, source.Hostname())
}

func (s *api) socket(w http.ResponseWriter, r *http.Request, id string, user rooms.Profile, expires time.Time) {
	r.Host = r.Header.Get("X-Game-Host")
	if r.Host == "" || r.Header.Get("Upgrade") != streamProtocol || !validOrigin(r) {
		http.Error(w, "Forbidden", 403)
		return
	}
	ticket, err := s.Prepare(id, user)
	if err != nil {
		http.Error(w, "Forbidden", 403)
		return
	}
	ws, err := openStream(w)
	if err != nil {
		return
	}
	defer ws.Close()
	p, err := ticket.Connect(expires)
	code := 1008
	if err == nil {
		code = s.exchange(ws, p, ticket, expires)
		ticket.Disconnect(p)
	}
	if code != 0 {
		ws.write(nil, code)
	}
}

func (s *api) exchange(ws *roomStream, p *rooms.Subscription, ticket *rooms.Admission, expires time.Time) int {
	incoming := make(chan []byte, 1)
	done := make(chan struct{})
	defer close(done)
	go func() {
		defer close(incoming)
		for {
			data, err := ws.read(4 * 4096)
			if err != nil {
				return
			}
			if !utf8.Valid(data) || utf8.RuneCount(data) > 4096 {
				data = nil
			}
			select {
			case incoming <- data:
			case <-done:
				return
			}
		}
	}()
	write := func(data []byte) bool {
		select {
		case <-p.Closed():
			return false
		default:
		}
		return ws.write(data, 0) == nil
	}
	if !write([]byte("ping")) {
		return 0
	}
	waiting := true
	var updates <-chan *rooms.Snapshot
	var chat <-chan []byte
	heartbeat := time.NewTimer(10 * time.Second)
	defer heartbeat.Stop()
	expiry := time.NewTimer(time.Until(expires))
	defer expiry.Stop()
	for {
		select {
		case <-p.Closed():
			return 1000
		case <-expiry.C:
			return 1008
		case <-heartbeat.C:
			if waiting {
				return 1001
			}
			if !write([]byte("ping")) {
				return 0
			}
			waiting = true
			heartbeat.Reset(10 * time.Second)
		case data, ok := <-incoming:
			if !ok {
				return 0
			}
			if waiting && string(data) == "pong" {
				waiting = false
				heartbeat.Reset(5 * time.Second)
				updates = p.Updates()
				chat = p.Messages()
				continue
			}
			if updates == nil {
				return 1008
			}
			reply := chatResult(ticket, p, data)
			if reply == nil {
				return 1008
			}
			if !write(reply) {
				return 0
			}
		case r := <-updates:
			if !write(r.Render()) {
				return 0
			}
		case data := <-chat:
			if !write(data) {
				return 0
			}
		}
	}
}

func chatResult(ticket *rooms.Admission, p *rooms.Subscription, data []byte) []byte {
	var body map[string]json.RawMessage
	var kind, text string
	var number int64
	if json.Unmarshal(data, &body) != nil || json.Unmarshal(body["type"], &kind) != nil || kind != "chat.send" {
		return nil
	}
	reply := object{"type": "chat.result", "request_id": nil, "code": "INVALID_REQUEST"}
	if json.Unmarshal(body["request_id"], &number) == nil && number > 0 && number < 1<<53 {
		reply["request_id"] = number
		if len(body) == 3 && json.Unmarshal(body["text"], &text) == nil {
			text = strings.TrimSpace(text)
			if text != "" && utf8.RuneCountInString(text) <= 300 {
				reply["code"] = ticket.Send(p, text)
			}
		}
	}
	result, _ := json.Marshal(reply)
	return result
}
