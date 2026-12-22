package rooms

import (
	"log"
	"slices"
	"time"
)

func (p *presence) expired(now time.Time) bool { return !p.expires.IsZero() && !now.Before(p.expires) }

func later(a, b time.Time) time.Time {
	if a.After(b) {
		return a
	}
	return b
}

func (a *actor) turnAt() time.Time {
	if a.current == nil || a.current.Status != "playing" {
		return time.Time{}
	}
	deadline := *a.current.Game.Deadline()
	return later(time.Unix(int64(deadline), int64((deadline-float64(int64(deadline)))*1e9)), a.turnRetry)
}

func (a *actor) next() time.Time {
	next := a.turnAt()
	if len(a.uncertain) > 0 {
		next = a.uncertain[0].check
		for _, u := range a.uncertain[1:] {
			if u.check.Before(next) {
				next = u.check
			}
		}
	}
	for id, p := range a.members {
		if a.membershipPending(id) {
			continue
		}
		t := later(p.expires, p.retry)
		if !t.IsZero() && (next.IsZero() || t.Before(next)) {
			next = t
		}
	}
	return next
}

func (a *actor) runDue(now time.Time) {
	for {
		next := a.next()
		if next.IsZero() || next.After(now) {
			return
		}
		if slices.ContainsFunc(a.uncertain, func(u pending) bool { return u.check.Equal(next) }) {
			a.confirm(time.Now(), nil)
			return
		}
		if a.current == nil {
			return
		}
		if a.uncertain == nil && next.Equal(a.turnAt()) {
			if err := a.change(Command{Op: Timeout}, now); err != nil {
				a.turnRetry = time.Now().Add(time.Second)
			} else {
				a.turnRetry = time.Time{}
			}
			continue
		}
		r := a.current.copy()
		for _, member := range a.current.Members {
			p := a.members[member.ID]
			if !a.membershipPending(member.ID) && p.expired(now) && !p.retry.After(now) && (r.Status == "finished" || next.Equal(later(p.expires, p.retry))) {
				p.retry = time.Now().Add(time.Second)
				r.leave(member.ID)
				if a.current.Status != "finished" {
					break
				}
			}
		}
		if err := a.save(r, false); err != nil {
			log.Printf("만료 처리 재확인 id=%s", a.id)
		}
	}
}
