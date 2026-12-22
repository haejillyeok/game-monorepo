package rooms

import (
	"crypto/hmac"
	"crypto/rand"
	"fmt"
	"slices"
	"strings"
	"time"

	"haejillyeok/game/internal/games"
)

type object = map[string]any

type Profile struct {
	ID        int64
	Name, Tag string
	Ready     bool
}

func (p Profile) publicID() string { return p.Name + "#" + p.Tag }

type room struct {
	ID, Name, Status string
	Password         *string
	Version          int
	Members          []Profile
	MatchID          *string
	Raw              *string
	Game             games.Session
	Kind             string
	WriteID          string
}

func (r *room) ids() []int64 {
	ids := make([]int64, len(r.Members))
	for i, p := range r.Members {
		ids[i] = p.ID
	}
	return ids
}

func (r *room) index(id int64) int {
	return slices.IndexFunc(r.Members, func(p Profile) bool { return p.ID == id })
}

func (r *room) copy() *room {
	next := *r
	next.Members = slices.Clone(r.Members)
	if r.Game != nil {
		next.Game = r.Game.Clone()
	}
	return &next
}

func (r *room) leave(id int64) error {
	i := r.index(id)
	if i < 0 {
		return notMember
	}
	r.Members = slices.Delete(r.Members, i, i+1)
	if len(r.Members) == 0 {
		r.Game = nil
		r.MatchID = nil
		r.Status = "closed"
		return nil
	}
	r.Members[0].Ready = false
	if r.Status == "playing" {
		r.Game.Leave(id, r.ids(), time.Now())
		if r.Game.Deadline() == nil {
			r.Status = "finished"
		}
	}
	return nil
}

type Operation string

const (
	Create    Operation = "create"
	Configure Operation = "configure"
	Quick     Operation = "quick"
	Join      Operation = "join"
	Start     Operation = "start"
	Submit    Operation = "words"
	Leave     Operation = "leave"
	Rematch   Operation = "rematch"
	SetReady  Operation = "ready"
	Timeout   Operation = "timeout"
	Show      Operation = "detail"
	List      Operation = "list"
	Socket    Operation = "socket"
)

type Command struct {
	Op                 Operation
	User               Profile
	Name, Password     *string
	SetPassword, Ready bool
	MatchID, RequestID string
	Input              any
}

func (r *room) change(c Command, rules games.Rules, received time.Time) error {
	if c.Op == Leave {
		return r.leave(c.User.ID)
	}
	if err := r.apply(c, rules, received); err != nil {
		return err
	}
	if r.Status == "playing" && r.Game.Deadline() == nil {
		r.Status = "finished"
	}
	return nil
}

func (r *room) apply(c Command, rules games.Rules, received time.Time) error {
	seat := r.index(c.User.ID)
	switch c.Op {
	case Rematch:
		return r.rematch(seat, c.MatchID)
	case Submit:
		return r.submit(seat, c, received)
	case Timeout:
		if r.Status != "playing" {
			return conflict
		}
		r.Game.Timeout(time.Now())
		return nil
	}

	if r.Status != "waiting" {
		return notWaiting
	}
	switch c.Op {
	case Join, Quick:
		return r.join(c.User, c.Password, rules.Policy().Capacity)
	case SetReady:
		return r.setReady(seat, c.Ready)
	case Create, Configure:
		return r.configure(seat, c)
	case Start:
		return r.start(seat, rules)
	default:
		return ErrInvalid
	}
}

func (r *room) rematch(i int, matchID string) error {
	if i != 0 {
		return hostOnly
	}
	if r.Status != "finished" || r.MatchID == nil || *r.MatchID != matchID {
		return conflict
	}
	r.Status = "waiting"
	r.Game = nil
	r.MatchID = nil
	return nil
}

func (r *room) submit(i int, c Command, received time.Time) error {
	if r.MatchID == nil || *r.MatchID != c.MatchID {
		return conflict
	}
	if i < 0 {
		return notMember
	}
	action := games.Action{UserID: c.User.ID, RequestID: c.RequestID, Received: received, Input: c.Input}
	if err := r.Game.Submit(action); err != nil {
		if err == games.ErrAction {
			return conflict
		}
		return err
	}
	return nil
}

func (r *room) join(user Profile, password *string, capacity int) error {
	if r.index(user.ID) >= 0 {
		return joined
	}
	if len(r.Members) >= capacity {
		return full
	}
	if r.Password != nil {
		salt, want, err := credentials(*r.Password)
		if err != nil || password == nil || !hmac.Equal(digest(*password, salt), want) {
			return passwordError
		}
	}
	r.Members = append(r.Members, user)
	return nil
}

func (r *room) setReady(i int, ready bool) error {
	if i < 0 {
		return notMember
	}
	if i == 0 {
		return guestOnly
	}
	r.Members[i].Ready = ready
	return nil
}

func (r *room) configure(i int, c Command) error {
	if i != 0 {
		return hostOnly
	}
	if c.Name != nil {
		r.Name = strings.TrimSpace(*c.Name)
	}
	if r.Name == "" {
		return nameError
	}
	if c.SetPassword {
		r.Password = nil
		if c.Password != nil {
			if strings.TrimSpace(*c.Password) == "" {
				return passwordError
			}
			salt := make([]byte, 16)
			rand.Read(salt)
			r.Password = new(fmt.Sprintf("%x:%x", salt, digest(*c.Password, salt)))
		}
	}
	return nil
}

func (r *room) start(i int, rules games.Rules) error {
	if i != 0 {
		return hostOnly
	}
	policy := rules.Policy()
	if len(r.Members) < policy.Minimum {
		return notReady
	}
	for _, p := range r.Members[1:] {
		if policy.RequireReady && !p.Ready {
			return notReady
		}
	}
	for j := range r.Members {
		r.Members[j].Ready = false
	}
	r.Game = rules.Start(r.ids(), time.Now())
	r.MatchID = new(uuid())
	r.Status = "playing"
	return nil
}
