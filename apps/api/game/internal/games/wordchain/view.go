package wordchain

import "slices"

type Player struct {
	Role   string `json:"role"`
	Score  int    `json:"score"`
	Member *int   `json:"member"`
	Rank   *int   `json:"rank"`
}

type View struct {
	Finished        bool     `json:"finished"`
	Round           int      `json:"round"`
	Turn            int      `json:"turn"`
	Current         *int     `json:"current"`
	Deadline        *float64 `json:"deadline"`
	Words           []string `json:"words"`
	StartingLetters []string `json:"starting_letters"`
	Message         string   `json:"message"`
	Players         []Player `json:"players"`
	Remaining       *int     `json:"remaining_ms,omitempty"`
}

func (m *match) PublicView(ids []int64, remaining *int) any {
	s := m.State
	v := View{
		Finished: s.Deadline == nil, Round: min(rounds, s.Turn/len(s.Players)+1), Turn: s.Turn,
		Deadline: s.Deadline, Words: s.Words, StartingLetters: []string{}, Message: s.Message,
		Players: make([]Player, len(s.Active)), Remaining: remaining,
	}
	for seat, id := range s.Active {
		i := slices.Index(s.Players, id)
		v.Players[seat] = Player{Role: s.Roles[i], Score: s.Scores[i], Rank: s.rank(i)}
		if j := slices.Index(ids, id); j >= 0 {
			v.Players[seat].Member = &j
		}
	}
	if s.Deadline != nil {
		v.Current = new(slices.Index(s.Active, s.Players[s.seat()]))
		if len(s.Words) > 0 {
			v.StartingLetters = starts(last(s.Words[len(s.Words)-1]))
		}
	}
	return v
}
