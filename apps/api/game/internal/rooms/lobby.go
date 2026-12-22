package rooms

import (
	"encoding/json"
	"time"
)

func (m *Manager) excluded() string {
	m.mu.Lock()
	defer m.mu.Unlock()
	ids := []string{}
	for id := range m.isolated {
		ids = append(ids, id)
	}
	return encode(ids)
}

func (m *Manager) Search(uid int64, q string, playing int, limit, offset int64) ([]json.RawMessage, error) {
	return m.db.search(uid, q, playing, limit, offset, m.excluded())
}

func (m *Manager) QuickJoin(user Profile) (string, error) {
	uid := user.ID
	m.mu.Lock()
	if m.joining[uid] {
		m.mu.Unlock()
		return "", conflict
	}
	m.joining[uid] = true
	prior := m.quick[uid]
	m.mu.Unlock()
	defer func() { m.mu.Lock(); delete(m.joining, uid); m.mu.Unlock() }()
	if prior != "" {
		err := m.call(prior, func(a *actor, now time.Time) error {
			if a.uncertain != nil {
				return conflict
			}
			if p := a.members[uid]; p != nil && !p.expired(now) && len(p.connections) == 0 {
				m.mu.Lock()
				same := m.quick[uid] == prior
				m.mu.Unlock()
				if same {
					return nil
				}
			}
			return missing
		})
		if err != missing {
			return prior, err
		}
		m.mu.Lock()
		delete(m.quick, uid)
		m.mu.Unlock()
	}
	after := candidate{created: "", rowID: 0}
	for {
		rows, err := m.db.candidates(uid, after)
		if err != nil {
			return "", err
		}
		for _, entry := range rows {
			after = entry
			id := entry.id
			err = m.call(id, func(a *actor, now time.Time) error {
				if a.uncertain != nil {
					return unavailable
				}
				for _, p := range a.members {
					if p.expired(now) {
						return unavailable
					}
				}
				cmd := Command{Op: Quick, User: user}
				err := a.change(cmd, now)
				if err == conflict {
					err = a.change(cmd, now)
				}
				if err == nil || a.uncertain != nil {
					m.mu.Lock()
					m.quick[uid] = id
					m.mu.Unlock()
				}
				return err
			})
			switch err {
			case missing, unavailable, full, notWaiting, passwordError, joined:
				continue
			default:
				return id, err
			}
		}
		if len(rows) < 20 {
			return "", unavailable
		}
	}
}
