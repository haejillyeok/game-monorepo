package rooms

import "time"

func (m *Manager) User(uid int64) (Profile, error) { return m.db.user(uid) }

func (m *Manager) Execute(id string, cmd Command, expires time.Time) (any, error) {
	if cmd.Op == Quick {
		return m.QuickJoin(cmd.User)
	}
	if cmd.Op == Create {
		id = uuid()
	}

	var data any
	err := m.call(id, func(a *actor, received time.Time) error {
		if !received.Before(expires) {
			return ErrSession
		}
		if cmd.Op == Show {
			if a.current == nil {
				return missing
			}
			if a.current.index(cmd.User.ID) < 0 {
				return notMember
			}
			data = a.current.detail(a.current.remaining())
			return nil
		}

		err := a.change(cmd, received)
		if err == nil && cmd.Op == Create {
			data = a.current.detail(a.current.remaining())
		}
		return err
	})
	// 정상 제출은 조건부 갱신에서 활성 계정까지 검사한다.
	if err != nil && cmd.Op == Submit {
		if _, authErr := m.User(cmd.User.ID); authErr != nil {
			return nil, authErr
		}
	}
	return data, err
}
