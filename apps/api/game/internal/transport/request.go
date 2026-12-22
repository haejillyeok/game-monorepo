package transport

import (
	"encoding/json"
	"io"
	"net/http"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"

	"haejillyeok/game/internal/games/wordchain"
	"haejillyeok/game/internal/rooms"
)

var requestPattern = regexp.MustCompile("^[a-zA-Z0-9_-]{1,48}$")
var bodyFields = map[rooms.Operation][]string{
	rooms.Create: {"name", "password"}, rooms.Configure: {"name", "password"}, rooms.Join: {"password"},
	rooms.Submit: {"match_id", "turn", "request_id", "word"}, rooms.SetReady: {"ready"}, rooms.Rematch: {"match_id"},
}

func parseBody(r *http.Request, c *rooms.Command) error {
	names, ok := bodyFields[c.Op]
	if !ok {
		return nil
	}
	data, err := io.ReadAll(io.LimitReader(r.Body, 1<<20+1))
	if err != nil || len(data) > 1<<20 || !utf8.Valid(data) {
		return rooms.ErrInvalid
	}
	var fields map[string]json.RawMessage
	if len(data) > 0 && json.Unmarshal(data, &fields) != nil {
		return rooms.ErrInvalid
	}
	if fields == nil && c.Op == rooms.Join {
		return nil
	}
	if fields == nil || c.Op == rooms.Configure && len(fields) == 0 {
		return rooms.ErrInvalid
	}
	var input wordchain.Submission
	var bad []string
	for _, name := range names {
		raw, present := fields[name]
		valid := present && string(raw) != "null"
		switch name {
		case "name":
			valid = !present && c.Op == rooms.Configure || valid && json.Unmarshal(raw, &c.Name) == nil
		case "password":
			c.SetPassword = present
			valid = !present || json.Unmarshal(raw, &c.Password) == nil
		case "ready":
			valid = valid && json.Unmarshal(raw, &c.Ready) == nil
		case "match_id":
			valid = valid && json.Unmarshal(raw, &c.MatchID) == nil && c.MatchID != "" && utf8.RuneCountInString(c.MatchID) <= 128 && strings.IndexFunc(c.MatchID, unicode.IsSpace) < 0
		case "turn":
			valid = valid && json.Unmarshal(raw, &input.Turn) == nil && input.Turn >= 0 && input.Turn < wordchain.MaxTurns
		case "request_id":
			valid = valid && json.Unmarshal(raw, &c.RequestID) == nil && requestPattern.MatchString(c.RequestID)
		case "word":
			valid = valid && json.Unmarshal(raw, &input.Word) == nil && wordchain.ValidWord(input.Word)
		}
		if !valid {
			bad = append(bad, "body."+name)
		}
	}
	for k := range fields {
		if !slices.Contains(names, k) {
			bad = append(bad, "body."+k)
		}
	}
	if len(bad) > 0 {
		return validation{bad}
	}
	if c.Op == rooms.Submit {
		c.Input = input
	}
	return nil
}

func (s *api) list(r *http.Request, uid int64) (any, error) {
	q := r.URL.Query()
	limit, offset := int64(30), int64(0)
	var err error
	if q.Has("limit") {
		limit, err = strconv.ParseInt(q.Get("limit"), 10, 64)
	}
	if err != nil || limit < 1 || limit > 100 {
		return nil, validation{[]string{"query.limit"}}
	}
	if q.Has("offset") {
		offset, err = strconv.ParseInt(q.Get("offset"), 10, 64)
	}
	if err != nil || offset < 0 {
		return nil, validation{[]string{"query.offset"}}
	}
	playing := 0
	if q.Has("include_playing") {
		switch strings.ToLower(q.Get("include_playing")) {
		case "1", "true", "yes", "t", "y", "on":
			playing = 1
		case "0", "false", "no", "f", "n", "off":
		default:
			return nil, validation{[]string{"query.include_playing"}}
		}
	}
	return s.Search(uid, q.Get("q"), playing, limit, offset)
}
