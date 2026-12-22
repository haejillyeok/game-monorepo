package transport

import (
	"crypto/sha256"
	"encoding/json"
	"net/http"
	"strconv"
	"sync"
	"time"

	"github.com/golang-jwt/jwt/v5"

	"haejillyeok/game/internal/rooms"
)

const sessionCacheLimit = 512

type session struct {
	uid, issued int64
	expires     time.Time
}

type verifier struct {
	secret   []byte
	mu       sync.Mutex
	verified map[[32]byte]session
}

func newVerifier(key []byte) *verifier {
	return &verifier{secret: key, verified: make(map[[32]byte]session)}
}

func (s *api) authenticate(r *http.Request) (int64, time.Time, error) {
	cookie, err := r.Cookie("guest_session")
	if err != nil {
		return 0, time.Time{}, rooms.ErrSession
	}
	return s.tokens.verify(cookie.Value)
}

func (s *verifier) verify(value string) (int64, time.Time, error) {
	hash := sha256.Sum256([]byte(value))
	s.mu.Lock()
	known, ok := s.verified[hash]
	s.mu.Unlock()
	if ok {
		now := time.Now()
		if now.Unix() < known.issued || !now.Before(known.expires) {
			return 0, time.Time{}, rooms.ErrSession
		}
		return known.uid, known.expires, nil
	}

	claims := jwt.MapClaims{}
	token, err := jwt.ParseWithClaims(value, claims, func(*jwt.Token) (any, error) { return s.secret, nil },
		jwt.WithValidMethods([]string{"HS256"}), jwt.WithExpirationRequired(), jwt.WithIssuedAt(), jwt.WithJSONNumber())
	if err != nil || !token.Valid || claims["aud"] != nil {
		return 0, time.Time{}, rooms.ErrSession
	}
	sub, _ := claims.GetSubject()
	id, err := strconv.ParseInt(sub, 10, 64)
	if err != nil || id < 10000000 || strconv.FormatInt(id, 10) != sub {
		return 0, time.Time{}, rooms.ErrSession
	}
	for _, name := range []string{"iat", "exp"} {
		n, ok := claims[name].(json.Number)
		if !ok {
			return 0, time.Time{}, rooms.ErrSession
		}
		if _, err = n.Int64(); err != nil {
			return 0, time.Time{}, rooms.ErrSession
		}
	}
	expires, _ := claims.GetExpirationTime()
	if expires == nil {
		return 0, time.Time{}, rooms.ErrSession
	}
	if len(value) <= 512 && len(claims) == 3 {
		issued, _ := claims["iat"].(json.Number).Int64()
		s.mu.Lock()
		if len(s.verified) >= sessionCacheLimit {
			for k := range s.verified {
				delete(s.verified, k)
				break
			}
		}
		s.verified[hash] = session{id, issued, expires.Time}
		s.mu.Unlock()
	}
	return id, expires.Time, nil
}
