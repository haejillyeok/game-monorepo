package wordchain

import (
	"encoding/json"
	"strconv"
)

type eventKey struct {
	Source  string
	User    int64
	Request string
}

type history []eventKey

// 각 이벤트를 Python과 같은 세 칸짜리 배열로 쓴다. 요청마다 이력 전체를 any로 변환하지 않는다.
func (h history) MarshalJSON() ([]byte, error) {
	out := make([]byte, 0, 2+len(h)*32)
	out = append(out, '[')
	for i, k := range h {
		if i > 0 {
			out = append(out, ',')
		}
		out = append(out, '[')
		out = appendField(out, k.Source)
		out = append(out, ',')
		out = strconv.AppendInt(out, k.User, 10)
		out = append(out, ',')
		out = appendField(out, k.Request)
		out = append(out, ']')
	}
	return append(out, ']'), nil
}

// 복원한 요청 ID에는 따옴표나 제어 문자도 들어갈 수 있다.
func appendField(out []byte, value string) []byte {
	for i := 0; i < len(value); i++ {
		c := value[i]
		if c < 0x20 || c >= 0x7f || c == '"' || c == '\\' || c == '<' || c == '>' || c == '&' {
			encoded, _ := json.Marshal(value)
			return append(out, encoded...)
		}
	}
	out = append(out, '"')
	out = append(out, value...)
	return append(out, '"')
}

func (k *eventKey) UnmarshalJSON(data []byte) error {
	// 3개 필드를 한 번에 해석하고 남거나 빠진 값은 거절한다.
	parts := []any{&k.Source, &k.User, &k.Request}
	if json.Unmarshal(data, &parts) != nil || len(parts) != 3 {
		return corrupt
	}
	return nil
}
