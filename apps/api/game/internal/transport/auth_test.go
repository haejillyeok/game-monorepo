package transport

import (
	"crypto/sha256"
	"strconv"
	"strings"
	"testing"
	"time"

	"github.com/golang-jwt/jwt/v5"

	"haejillyeok/game/internal/rooms"
)

func TestBoundedSessionCacheChecksExpiry(t *testing.T) {
	v := newVerifier([]byte(strings.Repeat("s", 32)))
	now := time.Now()
	var last string
	for i := range sessionCacheLimit + 1 {
		user := int64(10000000 + i)
		token := jwt.NewWithClaims(jwt.SigningMethodHS256, jwt.MapClaims{
			"sub": strconv.FormatInt(user, 10), "iat": now.Unix(), "exp": now.Add(time.Minute).Unix(),
		})
		raw, err := token.SignedString(v.secret)
		check(t, err)
		got, _, err := v.verify(raw)
		check(t, err)
		if got != user {
			t.Fatal(got)
		}
		last = raw
	}
	if len(v.verified) != sessionCacheLimit {
		t.Fatal(len(v.verified))
	}

	hash := sha256.Sum256([]byte(last))
	cached := v.verified[hash]
	cached.expires = now.Add(-time.Second)
	v.verified[hash] = cached
	if _, _, err := v.verify(last); err != rooms.ErrSession {
		t.Fatal("만료된 세션", err)
	}
}
