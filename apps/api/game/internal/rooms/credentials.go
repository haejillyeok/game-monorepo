package rooms

import (
	"crypto/pbkdf2"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"strings"
)

func uuid() string {
	var b [16]byte
	rand.Read(b[:])
	b[6] = b[6]&15 | 64
	b[8] = b[8]&63 | 128
	return fmt.Sprintf("%x-%x-%x-%x-%x", b[:4], b[4:6], b[6:8], b[8:10], b[10:])
}

func digest(password string, salt []byte) []byte {
	key, err := pbkdf2.Key(sha256.New, password, salt, 600000, 32)
	if err != nil {
		panic(err)
	}
	return key
}

func credentials(hash string) ([]byte, []byte, error) {
	salt, hash, ok := strings.Cut(hash, ":")
	s, err := hex.DecodeString(salt)
	h, other := hex.DecodeString(hash)
	if !ok || err != nil || other != nil || len(s) != 16 || len(h) != 32 {
		return nil, nil, corrupt
	}
	return s, h, nil
}
