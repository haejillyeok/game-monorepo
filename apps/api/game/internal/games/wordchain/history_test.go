package wordchain

import (
	"encoding/json"
	"testing"
)

func TestHistoryWireFormat(t *testing.T) {
	for _, h := range []history{
		{}, {{"action", 12345678, "a-b_1"}, {"departure", 12, "leave"}},
		{{"action", 42, "한글\"\n\t\\<>&\x00\u2028"}},
	} {
		events := make([][3]any, len(h))
		for i, k := range h {
			events[i] = [3]any{k.Source, k.User, k.Request}
		}
		want, err := json.Marshal(events)
		check(t, err)
		got, err := h.MarshalJSON()
		check(t, err)
		if string(got) != string(want) {
			t.Errorf("got %s want %s", got, want)
		}
	}
}
