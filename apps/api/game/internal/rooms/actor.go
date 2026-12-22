package rooms

import (
	"sync"
	"time"

	"haejillyeok/game/internal/games"
	"haejillyeok/game/internal/storage"
)

const firstConnect = 20 * time.Second
const reconnect = 10 * time.Second

type Manager struct {
	db       *repository
	mu       sync.Mutex
	actors   map[string]*actor
	isolated map[string]bool
	quick    map[int64]string
	joining  map[int64]bool
	stopping bool
	done     sync.WaitGroup
}

func New(store storage.Store, rules games.Rules) *Manager {
	return newManager(&repository{store, rules, time.Now()})
}

func newManager(db *repository) *Manager {
	return &Manager{db: db, actors: map[string]*actor{}, isolated: map[string]bool{}, quick: map[int64]string{}, joining: map[int64]bool{}}
}

type task struct {
	received time.Time
	apply    func(*actor, time.Time) error
	done     chan error
}

type presence struct {
	expires, retry time.Time
	connections    map[*Subscription]bool
	chats          []time.Time
}

type pending struct {
	next         *room
	check, until time.Time
}

type actor struct {
	*Manager
	id        string
	queue     []task
	wake      chan struct{}
	current   *room
	frame     *Snapshot
	members   map[int64]*presence
	uncertain []pending
	turnRetry time.Time
	loaded    bool
}

// 접수 시각과 순서를 함께 확정한다. DB 요청이나 소켓 전송 중에는 이 잠금을 잡지 않는다.
func (m *Manager) call(id string, f func(*actor, time.Time) error) error {
	m.mu.Lock()
	if m.stopping || m.isolated[id] {
		m.mu.Unlock()
		return missing
	}
	a := m.actors[id]
	if a == nil {
		a = &actor{Manager: m, id: id, wake: make(chan struct{}, 1), members: map[int64]*presence{}}
		m.actors[id] = a
		m.done.Go(a.run)
	}
	job := task{time.Now(), f, make(chan error, 1)}
	a.queue = append(a.queue, job)
	select {
	case a.wake <- struct{}{}:
	default:
	}
	m.mu.Unlock()
	return <-job.done
}

func (m *Manager) Stop() {
	m.mu.Lock()
	m.stopping = true
	for _, a := range m.actors {
		select {
		case a.wake <- struct{}{}:
		default:
		}
	}
	m.mu.Unlock()
	m.done.Wait()
}

func (a *actor) run() {
	timer := time.NewTimer(time.Hour)
	defer timer.Stop()
	for {
		a.mu.Lock()
		if len(a.queue) == 0 && (a.stopping || a.current == nil && a.uncertain == nil) {
			delete(a.actors, a.id)
			a.mu.Unlock()
			for _, p := range a.members {
				p.close()
			}
			return
		}
		now := time.Now()
		var job task
		if len(a.queue) > 0 {
			job = a.queue[0]
			a.queue[0] = task{}
			a.queue = a.queue[1:]
			now = job.received
		}
		a.mu.Unlock()
		if job.apply != nil {
			err := a.ensure()
			if err == nil {
				a.runDue(now)
				err = job.apply(a, now)
			}
			job.done <- err
			continue
		}
		next := a.next()
		if !next.IsZero() && !next.After(now) {
			a.runDue(now)
			continue
		}
		if next.IsZero() {
			<-a.wake
			continue
		}
		timer.Reset(time.Until(next))
		select {
		case <-timer.C:
		case <-a.wake:
		}
	}
}

func (p *presence) close() {
	for conn := range p.connections {
		close(conn.closed)
	}
}

func (a *actor) clearQuick(uid int64) {
	a.mu.Lock()
	if a.quick[uid] == a.id {
		delete(a.quick, uid)
	}
	a.mu.Unlock()
}

func (a *actor) install(r *room, expires time.Time) {
	if r != nil && r.Status == "closed" {
		r = nil
	}
	a.current = r
	a.frame = &Snapshot{room: r}
	a.loaded = true
	for id, p := range a.members {
		if r == nil || r.index(id) < 0 {
			p.close()
			a.clearQuick(id)
			delete(a.members, id)
		}
	}
	if r == nil {
		return
	}
	for _, member := range r.Members {
		p := a.members[member.ID]
		if p == nil {
			p = &presence{expires: expires, connections: map[*Subscription]bool{}}
			a.members[member.ID] = p
		}
		for conn := range p.connections {
			conn.publish(a.frame)
		}
	}
}

func (a *actor) change(c Command, received time.Time) error { return a.applyChange(c, received, true) }

func (a *actor) applyChange(c Command, received time.Time, retry bool) error {
	if a.uncertain != nil {
		switch c.Op {
		case Join, Leave, SetReady, Configure:
			if a.membershipPending(c.User.ID) {
				return conflict
			}
		default:
			return conflict
		}
	}
	r := a.current
	if c.Op == Create {
		if r != nil {
			return conflict
		}
		r = &room{Kind: a.db.rules.Policy().Kind, ID: a.id, Status: "waiting", Members: []Profile{c.User}}
	} else if r == nil {
		return missing
	}
	for id, p := range a.members {
		if p.expired(received) && (id == c.User.ID || c.Op == Start || c.Op == Quick || c.Op == Submit) {
			return conflict
		}
	}
	if c.Op == Join {
		live := false
		for _, p := range a.members {
			live = live || !p.expired(received)
		}
		if !live {
			return conflict
		}
	}
	if c.Op == Submit && r.Game != nil && *r.MatchID == c.MatchID && r.index(c.User.ID) >= 0 && r.Game.HasAction(c.User.ID, c.RequestID) {
		_, err := a.db.user(c.User.ID)
		return err
	}
	next := r.copy()
	if err := next.change(c, a.db.rules, received); err != nil {
		return err
	}
	err := a.save(next, c.Op == Submit || c.Op == Timeout)
	if retry && err == conflict && c.Op == Submit && a.current != nil && a.current != r {
		// 조건부 갱신이 0행일 때만 새로 읽은 판으로 한 번 더 판정한다.
		if _, err := a.db.user(c.User.ID); err != nil {
			return err
		}
		return a.applyChange(c, received, false)
	}
	return err
}
