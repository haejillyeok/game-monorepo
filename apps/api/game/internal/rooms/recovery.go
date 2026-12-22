package rooms

import (
	"errors"
	"log"
	"slices"
	"time"
)

func (a *actor) ensure() error {
	if a.loaded {
		return nil
	}
	return a.reload(a.db.started.Add(firstConnect))
}

func (a *actor) reload(expires time.Time) error {
	r, err := a.db.load(a.id)
	if err == corrupt {
		a.mu.Lock()
		a.isolated[a.id] = true
		a.mu.Unlock()
		a.uncertain = nil
		a.install(nil, expires)
		log.Printf("객실 격리 id=%s", a.id)
		return missing
	}
	if err != nil {
		return err
	}
	if at := a.reconcile(r, time.Time{}); !at.IsZero() {
		expires = at
	}
	a.install(r, expires)
	return nil
}

func (a *actor) save(r *room, gameOnly bool) error {
	batch, err := a.db.prepare(a.current, r, gameOnly)
	if err != nil {
		return err
	}
	ok, err := a.db.Write(batch)
	if err != nil {
		now := time.Now()
		a.uncertain = append(a.uncertain, pending{r, now, now.Add(firstConnect)})
		if a.confirm(now, r) {
			return nil
		}
		return err
	}
	if !ok {
		a.loaded = false
		if err := a.reload(time.Now().Add(firstConnect)); err != nil {
			return err
		}
		return conflict
	}
	a.reconcile(r, time.Now())
	a.install(r, time.Now().Add(firstConnect))
	return nil
}

// 같은 버전에서 시작한 쓰기는 하나만 반영된다. 다른 참가자의 퇴장이
// 먼저 확정되면 이전 버전에 남아 있던 미확인 쓰기도 정리할 수 있다.
func (a *actor) reconcile(observed *room, now time.Time) time.Time {
	var expires time.Time
	if a.uncertain == nil {
		return expires
	}
	pendingWrites := a.uncertain[:0]
	for _, u := range a.uncertain {
		changed := observed != nil && observed.Version >= u.next.Version || observed == nil && a.current != nil
		if !changed && now.Before(u.until) {
			pendingWrites = append(pendingWrites, u)
			continue
		}
		if observed != nil && observed.WriteID == u.next.WriteID {
			expires = u.until
		}
		for _, p := range u.next.Members {
			if observed == nil || observed.index(p.ID) < 0 {
				a.clearQuick(p.ID)
			}
		}
	}
	clear(a.uncertain[len(pendingWrites):])
	a.uncertain = pendingWrites
	if len(a.uncertain) == 0 {
		a.uncertain = nil
	}
	return expires
}

func (a *actor) confirm(now time.Time, want *room) bool {
	for i := range a.uncertain {
		u := &a.uncertain[i]
		u.check = now.Add(time.Second)
		if u.until.After(now) && u.until.Before(u.check) {
			u.check = u.until
		}
	}
	observed, err := a.db.load(a.id)
	if err == corrupt {
		a.loaded = false
		a.reload(now.Add(firstConnect))
		return false
	}
	if err != nil {
		return false
	}
	expires := a.reconcile(observed, now)
	if expires.IsZero() {
		expires = now.Add(firstConnect)
	}
	if observed == nil || a.current == nil || observed.Version != a.current.Version {
		a.install(observed, expires)
	}
	if want == nil {
		return false
	}
	if observed == nil {
		return want.Status == "closed"
	}
	return observed.Version == want.Version && observed.WriteID == want.WriteID && sameRecord(observed, want)
}

func (a *actor) membershipPending(id int64) bool {
	for _, u := range a.uncertain {
		before := a.current != nil && a.current.index(id) >= 0
		if before != (u.next.index(id) >= 0) {
			return true
		}
	}
	return false
}

func sameRecord(a, b *room) bool {
	return a.Name == b.Name && a.Status == b.Status && nullable(a.MatchID) == nullable(b.MatchID) && nullable(a.Password) == nullable(b.Password) && nullable(a.Raw) == nullable(b.Raw) && slices.Equal(a.Members, b.Members)
}

func (m *Manager) Recover() error {
	after := ""
	for {
		rows, err := m.db.activeIDs(after)
		if err != nil {
			return err
		}
		for _, id := range rows {
			err = m.call(id, func(*actor, time.Time) error { return nil })
			if err != nil && !errors.Is(err, missing) {
				return err
			}
			after = id
		}
		if len(rows) < 100 {
			return nil
		}
	}
}
