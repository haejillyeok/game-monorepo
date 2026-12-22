package rooms

import (
	"bytes"
	"encoding/json"
	"strconv"
	"sync"
)

// 끝말잇기의 공개 화면만 공유하고 남은 시간은 소켓 쓰기 직전에 계산한다.
type Snapshot struct {
	room           *room
	mu             sync.Mutex
	remaining      int
	frame          []byte
	prefix, suffix []byte
}

func (s *Snapshot) Render() []byte {
	s.mu.Lock()
	defer s.mu.Unlock()
	if s.prefix == nil {
		data := s.room.detail(-1)
		frame, err := json.Marshal(struct {
			Type string `json:"type"`
			Data Detail `json:"data"`
		}{"room.snapshot", data})
		if err != nil {
			panic(err)
		}
		const field = `"remaining_ms":`
		if i := bytes.Index(frame, []byte(field+"-1")); i >= 0 {
			end := i + len(field)
			s.prefix = frame[:end]
			s.suffix = frame[end+2:]
		} else {
			s.prefix = frame
		}
	}
	if s.suffix == nil {
		return s.prefix
	}

	ms := s.room.remaining()
	if s.frame != nil && ms == s.remaining {
		return s.frame
	}
	// 이전 프레임은 다른 연결이 아직 쓰고 있을 수 있다.
	frame := make([]byte, 0, len(s.prefix)+len(s.suffix)+12)
	frame = append(frame, s.prefix...)
	frame = strconv.AppendInt(frame, int64(ms), 10)
	s.frame = append(frame, s.suffix...)
	s.remaining = ms
	return s.frame
}
