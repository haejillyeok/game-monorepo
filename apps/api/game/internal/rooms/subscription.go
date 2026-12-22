package rooms

import (
	"regexp"
	"strings"
	"time"
)

type Subscription struct {
	closed   chan struct{}
	updates  chan *Snapshot
	messages chan []byte
}

func (p *Subscription) publish(r *Snapshot) {
	select {
	case <-p.updates:
	default:
	}
	p.updates <- r
}

var profanity = regexp.MustCompile("(?i)씨발|시발|씨팔|씹새끼|개새끼|병신|좆같|지랄|꺼져|ㅅㅂ|ㅂㅅ|fuck|shit")

func mask(text string) string {
	var out strings.Builder
	pos := 0
	for _, pair := range profanity.FindAllStringIndex(text, -1) {
		i, j := pair[0], pair[1]
		if text[i:j] == "시발" && (strings.HasPrefix(text[j:], "점") || strings.HasPrefix(text[j:], "역")) {
			continue
		}
		out.WriteString(text[pos:i])
		out.WriteString("***")
		pos = j
	}
	return out.String() + text[pos:]
}

// Admission은 소켓 승인 중 퇴장했다가 다시 들어온 참가자를 구분한다.
type Admission struct {
	manager      *Manager
	roomID       string
	user         Profile
	registration *presence
}

func (m *Manager) Prepare(id string, user Profile) (*Admission, error) {
	ticket := &Admission{manager: m, roomID: id, user: user}
	err := m.call(id, func(a *actor, now time.Time) error {
		p := a.members[user.ID]
		if p == nil || p.expired(now) || a.membershipPending(user.ID) {
			return notMember
		}
		ticket.registration = p
		return nil
	})
	return ticket, err
}

func (t *Admission) Connect(expires time.Time) (*Subscription, error) {
	p := &Subscription{make(chan struct{}), make(chan *Snapshot, 1), make(chan []byte, 64)}
	err := t.manager.call(t.roomID, func(a *actor, now time.Time) error {
		member := a.members[t.user.ID]
		if member != t.registration || member.expired(now) || !now.Before(expires) || a.membershipPending(t.user.ID) {
			return notMember
		}
		member.connections[p] = true
		member.expires = time.Time{}
		member.retry = time.Time{}
		a.clearQuick(t.user.ID)
		p.publish(a.frame)
		return nil
	})
	return p, err
}

func (t *Admission) Disconnect(p *Subscription) {
	t.manager.call(t.roomID, func(a *actor, now time.Time) error {
		member := a.members[t.user.ID]
		if member == t.registration && member.connections[p] {
			delete(member.connections, p)
			if len(member.connections) == 0 {
				member.expires = now.Add(reconnect)
			}
		}
		return nil
	})
}

func (p *Subscription) Closed() <-chan struct{} { return p.closed }

func (p *Subscription) Updates() <-chan *Snapshot { return p.updates }

func (p *Subscription) Messages() <-chan []byte { return p.messages }

func (p *Subscription) enqueue(data []byte) {
	select {
	case p.messages <- data:
		return
	default:
	}
	select {
	case <-p.messages:
	default:
	}
	p.messages <- data
}

func (p *presence) allowChat(now time.Time) bool {
	for len(p.chats) > 0 && now.Sub(p.chats[0]) >= 3*time.Second {
		p.chats = p.chats[1:]
	}
	if len(p.chats) >= 5 {
		return false
	}
	p.chats = append(p.chats, now)
	return true
}

func (t *Admission) Send(source *Subscription, text string) string {
	code := "OK"
	err := t.manager.call(t.roomID, func(a *actor, now time.Time) error {
		p := a.members[t.user.ID]
		if p != t.registration || !p.connections[source] {
			return notMember
		}
		if a.current.Status != "waiting" {
			return notWaiting
		}
		if !p.allowChat(now) {
			code = "RATE_LIMITED"
			return nil
		}
		message := object{"public_id": t.user.publicID(), "text": mask(text)}
		data := []byte(encode(object{"type": "room.chat", "data": message}))
		for _, member := range a.members {
			for conn := range member.connections {
				conn.enqueue(data)
			}
		}
		return nil
	})
	if err == nil {
		return code
	}
	if p, ok := err.(*Problem); ok {
		return p.Code
	}
	return "INTERNAL_ERROR"
}
