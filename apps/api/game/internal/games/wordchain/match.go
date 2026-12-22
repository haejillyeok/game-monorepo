package wordchain

import (
	"fmt"
	"math/rand/v2"
	"regexp"
	"slices"
	"time"

	"haejillyeok/game/internal/games"
)

const (
	gameType    = "word_chain"
	capacity    = 4
	rounds      = 8
	turnSeconds = 10
)

var (
	roles       = []string{"쥐", "소", "호랑이", "토끼", "용", "뱀", "말", "양", "원숭이", "닭", "개", "돼지"}
	wordPattern = regexp.MustCompile("^[가-힣]{2,32}$")
	corrupt     = games.ErrCorrupt
)

type match struct {
	dict      *Rules
	Version   int     `json:"session_version"`
	State     chain   `json:"state"`
	Processed history `json:"processed"`
}

type chain struct {
	Players  []int64  `json:"players"`
	Roles    []string `json:"roles"`
	Scores   []int    `json:"scores"`
	Active   []int64  `json:"active"`
	Turn     int      `json:"turn"`
	Deadline *float64 `json:"next_deadline"`
	Words    []string `json:"words"`
	Message  string   `json:"message"`
	Attempts int      `json:"attempts"`
}

func seconds(t time.Time) float64 { return float64(t.UnixNano()) / 1e9 }

func (dict *Rules) Start(ids []int64, now time.Time) games.Session {
	deck := slices.Clone(roles)
	rand.Shuffle(len(deck), func(i, j int) { deck[i], deck[j] = deck[j], deck[i] })
	state := chain{
		Players: slices.Clone(ids), Roles: deck[:len(ids)], Scores: make([]int, len(ids)),
		Active: slices.Clone(ids), Deadline: new(seconds(now) + turnSeconds), Words: []string{},
	}
	return &match{dict: dict, Version: 1, State: state, Processed: []eventKey{}}
}

func (s *chain) seat() int { return s.Turn % len(s.Players) }

func (s *chain) advance(now time.Time) {
	end := rounds * len(s.Players)
	s.Attempts = 0
	for s.Turn++; s.Turn < end; s.Turn++ {
		if slices.Contains(s.Active, s.Players[s.seat()]) {
			s.Deadline = new(seconds(now) + turnSeconds)
			return
		}
	}
	s.Deadline = nil
}

func (m *match) Leave(id int64, remaining []int64, now time.Time) {
	s := &m.State
	m.Processed = append(m.Processed, eventKey{"departure", id, "leave"})
	s.Active = slices.Clone(remaining)
	if len(remaining) == 1 {
		s.Deadline = nil
		s.Message = "다른 참가자가 모두 나갔어요."
	} else if s.Players[s.seat()] == id {
		s.advance(now)
	}
}

func (s *chain) score(reason string, points int) {
	seat := s.seat()
	s.Scores[seat] += points
	s.Message = fmt.Sprintf("%s / %s %+d점", s.Roles[seat], reason, points)
}

func (m *match) Submit(action games.Action) error {
	cmd, ok := action.Input.(Submission)
	if !ok {
		return games.ErrAction
	}
	k := eventKey{"action", action.UserID, action.RequestID}
	received := action.Received

	s := &m.State
	if s.Deadline == nil || cmd.Turn != s.Turn || s.Players[s.seat()] != k.User || s.Attempts >= 50 {
		return games.ErrAction
	}
	left := *s.Deadline - seconds(received)
	if left <= 0 || left > turnSeconds {
		return games.ErrAction
	}
	reason, points, err := m.dict.judge(cmd.Word, s.Words, left)
	if err != nil {
		return err
	}
	m.Processed = append(m.Processed, k)
	s.score(reason, points)
	if points > 0 {
		s.Words = append(s.Words, cmd.Word)
		s.advance(time.Now())
	} else {
		s.Attempts++
	}
	return nil
}

func (s chain) rank(i int) *int {
	if !slices.Contains(s.Active, s.Players[i]) {
		return nil
	}
	rank := 1
	for _, id := range s.Active {
		if s.Scores[slices.Index(s.Players, id)] > s.Scores[i] {
			rank++
		}
	}
	return &rank
}

func (m *match) Results() (string, []games.Result) {
	s := m.State
	reason := "completed"
	if len(s.Active) == 1 {
		reason = "early_exit"
	}
	out := make([]games.Result, len(s.Players))
	for i := range out {
		out[i] = games.Result{Role: s.Roles[i], Score: s.Scores[i], Rank: s.rank(i)}
	}
	return reason, out
}

type Submission struct {
	Turn int
	Word string
}

func ValidWord(word string) bool { return wordPattern.MatchString(word) }

const MaxTurns = rounds * capacity

func (d *Rules) Policy() games.Policy {
	return games.Policy{Kind: gameType, Minimum: 2, Capacity: capacity, RequireReady: true}
}

func (m *match) Clone() games.Session {
	copy := *m
	copy.State.Scores = slices.Clone(m.State.Scores)
	copy.State.Words = slices.Clone(m.State.Words)
	copy.Processed = slices.Clone(m.Processed)
	return &copy
}

func (m *match) Deadline() *float64 { return m.State.Deadline }

func (m *match) HasAction(id int64, request string) bool {
	return slices.Contains(m.Processed, eventKey{"action", id, request})
}

func (m *match) Timeout(now time.Time) {
	m.State.score("시간 초과", -10)
	m.State.advance(now)
}
