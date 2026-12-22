package wordchain

import (
	"bytes"
	"encoding/json"
	"fmt"
	"math"
	"slices"
	"strings"
	"time"
	"unicode/utf8"

	"haejillyeok/game/internal/games"
)

func subsequence[T comparable](values, all []T) bool {
	for _, v := range values {
		i := slices.Index(all, v)
		if i < 0 {
			return false
		}
		all = all[i+1:]
	}
	return true
}

func unique[T comparable](values []T) bool {
	for i, v := range values {
		if slices.Contains(values[:i], v) {
			return false
		}
	}
	return true
}

func (dict *Rules) Restore(raw string, ids []int64, started time.Time) (games.Session, error) {
	m := match{dict: dict}
	var fields map[string]json.RawMessage
	if json.Unmarshal([]byte(raw), &fields) != nil {
		return nil, corrupt
	}
	if _, ok := fields["session_version"]; ok {
		if json.Unmarshal([]byte(raw), &m) != nil || m.Version != 1 || m.Processed == nil {
			return nil, corrupt
		}
		data := fields["state"]
		fields = nil
		if json.Unmarshal(data, &fields) != nil {
			return nil, corrupt
		}
	} else if len(fields) == 1 && string(fields["finished"]) == fmt.Sprint(len(ids) == 1) {
		legacy := dict.Start(ids, started).(*match)
		legacy.State.Roles = roles[:len(ids)]
		if len(ids) == 1 {
			legacy.State.Deadline = nil
		}
		return legacy, nil
	} else {
		m.Version = 1
		m.Processed = []eventKey{}
		if json.Unmarshal([]byte(raw), &m.State) != nil {
			return nil, corrupt
		}
	}
	if len(fields) != 9 {
		return nil, corrupt
	}
	for _, name := range []string{"players", "roles", "scores", "active", "turn", "next_deadline", "words", "message", "attempts"} {
		if fields[name] == nil || name != "next_deadline" && string(fields[name]) == "null" {
			return nil, corrupt
		}
	}
	// encoding/json은 정수 배열의 null을 0으로 해석한다.
	if bytes.Contains(fields["scores"], []byte("null")) {
		return nil, corrupt
	}
	if err := m.validate(ids); err != nil {
		return nil, err
	}
	return &m, nil
}

// Encode는 복원과 같은 규칙으로 메모리의 판을 검사한 뒤 한 번만 직렬화한다.
func (dict *Rules) Encode(session games.Session, ids []int64) (string, error) {
	m, ok := session.(*match)
	if !ok || m == nil || m.dict != dict {
		return "", corrupt
	}
	if err := m.validate(ids); err != nil {
		return "", err
	}
	raw, err := json.Marshal(m)
	return string(raw), err
}

func (m *match) validate(ids []int64) error {
	if m.Version != 1 || m.Processed == nil || m.State.Words == nil || m.State.Active == nil || !utf8.ValidString(m.State.Message) {
		return corrupt
	}
	seen := make(map[eventKey]bool, len(m.Processed))
	for _, k := range m.Processed {
		if seen[k] || !utf8.ValidString(k.Request) || k.User <= 0 || strings.TrimSpace(k.Request) == "" || utf8.RuneCountInString(k.Request) > 128 {
			return corrupt
		}
		if k.Source == "departure" {
			if k.Request != "leave" || slices.Contains(ids, k.User) {
				return corrupt
			}
		} else if k.Source != "action" {
			return corrupt
		}
		seen[k] = true
	}
	s := &m.State
	n := len(s.Players)
	if n < 1 || n > capacity || !unique(s.Players) || slices.Min(s.Players) <= 0 || !subsequence(s.Active, s.Players) || !subsequence(ids, s.Active) || len(s.Scores) != n || len(s.Roles) != n || !unique(s.Roles) {
		return corrupt
	}
	for _, role := range s.Roles {
		if !slices.Contains(roles, role) {
			return corrupt
		}
	}
	if s.Turn < 0 || s.Turn > n*rounds || len(s.Words) > s.Turn || s.Attempts < 0 || s.Attempts > 50 || utf8.RuneCountInString(s.Message) > 100 {
		return corrupt
	}
	if (s.Deadline == nil) != (s.Turn == n*rounds || len(s.Active) == 1) {
		return corrupt
	}
	if s.Deadline != nil && (math.IsNaN(*s.Deadline) || *s.Deadline <= 0 || *s.Deadline >= 1e11 || !slices.Equal(s.Active, ids) || !slices.Contains(ids, s.Players[s.seat()])) {
		return corrupt
	}
	return m.dict.verify(s.Words)
}
