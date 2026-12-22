package rooms

import (
	"math"
	"time"
)

type Member struct {
	PublicID string `json:"public_id"`
	Name     string `json:"display_name"`
	Tag      string `json:"tag"`
	Host     bool   `json:"is_host"`
	Ready    bool   `json:"ready"`
}

type GameView struct {
	Kind    string `json:"game_type"`
	MatchID string `json:"match_id"`
	State   any    `json:"state"`
}

type Detail struct {
	ID      string    `json:"id"`
	Name    string    `json:"name"`
	Status  string    `json:"status"`
	Private bool      `json:"is_private"`
	Members []Member  `json:"members"`
	Game    *GameView `json:"game"`
}

func (r *room) remaining() int {
	if r.Game == nil || r.Game.Deadline() == nil {
		return 0
	}
	left := *r.Game.Deadline() - float64(time.Now().UnixNano())/1e9
	return max(0, int(math.Round(left*1000)))
}

func (r *room) detail(remaining int) Detail {
	d := Detail{ID: r.ID, Name: r.Name, Status: r.Status, Private: r.Password != nil, Members: make([]Member, len(r.Members))}
	for i, p := range r.Members {
		d.Members[i] = Member{PublicID: p.publicID(), Name: p.Name, Tag: p.Tag, Host: i == 0, Ready: p.Ready}
	}
	if r.Game != nil {
		var ms *int
		if r.Game.Deadline() != nil {
			ms = &remaining
		}
		d.Game = &GameView{Kind: r.Kind, MatchID: *r.MatchID, State: r.Game.PublicView(r.ids(), ms)}
	}
	return d
}
