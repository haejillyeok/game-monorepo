package rooms

import (
	"errors"
	"slices"
	"strings"
	"sync"
	"testing"
	"time"

	"haejillyeok/game/internal/games/wordchain"
	"haejillyeok/game/internal/storage"
	"haejillyeok/game/internal/testkit"
)

func check(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func fixture(t *testing.T) (*repository, Profile, Profile) {
	db, rules := testkit.Database(t)
	repo := &repository{db, rules, time.Now()}
	host, err := repo.user(10000000)
	check(t, err)
	guest, err := repo.user(10000001)
	check(t, err)
	return repo, host, guest
}

func apply(m *Manager, id string, c Command) error {
	return m.call(id, func(a *actor, now time.Time) error { return a.change(c, now) })
}

func start(t *testing.T, m *Manager, h, g Profile) *room {
	t.Helper()
	for _, c := range []Command{{Op: Create, User: h, Name: new("본관")}, {Op: Join, User: g}, {Op: SetReady, User: g, Ready: true}, {Op: Start, User: h}} {
		check(t, apply(m, "r", c))
	}
	r, err := m.db.load("r")
	check(t, err)
	return r
}

func TestDuplicateAndRestart(t *testing.T) {
	db, h, g := fixture(t)
	m := newManager(db)
	r := start(t, m, h, g)
	c := Command{Op: Submit, User: h, MatchID: *r.MatchID, Input: wordchain.Submission{Word: "사과"}, RequestID: "1"}
	var wg sync.WaitGroup
	for range 10 {
		wg.Go(func() {
			if err := apply(m, "r", c); err != nil {
				t.Error(err)
			}
		})
	}
	wg.Wait()
	m.Stop()
	m = newManager(db)
	defer m.Stop()
	check(t, m.Recover())
	check(t, apply(m, "r", c))
	r, err := db.load("r")
	check(t, err)
	if r.Version != 5 || r.Game.PublicView(r.ids(), nil).(wordchain.View).Players[0].Score != 10 || r.Game.PublicView(r.ids(), nil).(wordchain.View).Turn != 1 {
		t.Fatal(r)
	}
	check(t, apply(m, "r", Command{Op: Leave, User: g}))
	check(t, apply(m, "r", c))
	check(t, apply(m, "r", Command{Op: Rematch, User: h, MatchID: c.MatchID}))
	if apply(m, "r", c) != conflict {
		t.Fatal("이전 판 입력")
	}
	check(t, apply(m, "r", Command{Op: Leave, User: h}))
	rows, err := db.Read("SELECT end_reason,results FROM game_matches")
	check(t, err)
	if len(rows) != 1 || rows[0][0] != "early_exit" || !strings.Contains(rows[0][1].(string), `"rank":null`) {
		t.Fatal(rows)
	}
}

type lostReply struct {
	storage.Store
	writes int
	commit bool
}

func (l *lostReply) Write(batch []storage.Statement) (bool, error) {
	l.writes++
	if l.commit {
		if _, err := l.Store.Write(batch); err != nil {
			return false, err
		}
	}
	return false, errors.New("응답 유실")
}

func TestLostReply(t *testing.T) {
	for _, commit := range []bool{true, false} {
		db, h, g := fixture(t)
		m := newManager(db)
		r := start(t, m, h, g)
		lost := &lostReply{db.Store, 0, commit}
		db.Store = lost
		c := Command{Op: Submit, User: h, MatchID: *r.MatchID, Input: wordchain.Submission{Word: "사과"}, RequestID: "1"}
		err := apply(m, "r", c)
		if (err == nil) != commit {
			t.Fatal(err)
		}
		if (apply(m, "r", c) == nil) != commit {
			t.Fatal("재전송")
		}
		m.Stop()
		if lost.writes != 1 {
			t.Fatal(lost.writes)
		}
	}
}

func TestPendingLeaveDoesNotBlockAnotherExpiry(t *testing.T) {
	db, h, g := fixture(t)
	m := newManager(db)
	defer m.Stop()
	check(t, apply(m, "a", Command{Op: Create, Name: new("별관"), User: h}))
	check(t, apply(m, "a", Command{Op: Join, User: g}))

	check(t, m.call("a", func(a *actor, now time.Time) error {
		real := db.Store
		lost := &lostReply{Store: real}
		db.Store = lost
		a.members[g.ID].expires = now
		a.runDue(now)
		db.Store = real
		if !a.membershipPending(g.ID) || lost.writes != 1 {
			return errors.New("첫 퇴장은 미확인 상태여야 합니다")
		}
		if err := a.change(Command{Op: Leave, User: g}, now); err != conflict {
			return errors.New("미확인 퇴장 중복 처리")
		}

		a.members[h.ID].expires = now
		a.runDue(now)
		if a.current == nil || !slices.Equal(a.current.ids(), []int64{g.ID}) || a.uncertain != nil {
			return errors.New("다른 참가자의 퇴장 실패")
		}
		return nil
	}))
}

func TestDeadlineAndRecovery(t *testing.T) {
	db, h, g := fixture(t)
	m := newManager(db)
	r := start(t, m, h, g)
	m.Stop()
	deadline := time.Now().Add(-time.Minute)

	store := db.Store.(storage.SQLite)
	_, err := store.Exec("UPDATE rooms SET game_state=json_set(game_state, '$.state.next_deadline',?) WHERE id='r'", deadline.Unix())
	check(t, err)

	m = newManager(db)
	defer m.Stop()
	check(t, m.Recover())
	current, err := db.load("r")
	check(t, err)
	state := current.Game.PublicView(current.ids(), nil).(wordchain.View)
	if state.Turn != 1 || state.Players[0].Score != -10 || *current.Game.Deadline() < float64(time.Now().Unix())+8 {
		t.Fatal(state)
	}
	if err := apply(m, "r", Command{Op: Submit, User: h, MatchID: *r.MatchID, Input: wordchain.Submission{Word: "사과"}, RequestID: "late"}); err != conflict {
		t.Fatal(err)
	}
	check(t, apply(m, "r", Command{Op: Submit, User: g, MatchID: *r.MatchID, Input: wordchain.Submission{Turn: 1, Word: "없음"}, RequestID: "wrong"}))
	next, err := db.load("r")
	check(t, err)
	if next.Game.PublicView(next.ids(), nil).(wordchain.View).Players[1].Score != -5 || *next.Game.Deadline() != *current.Game.Deadline() {
		t.Fatal(next.Game)
	}
}

func TestPrivateRoomAndHost(t *testing.T) {
	db, h, g := fixture(t)
	m := newManager(db)
	defer m.Stop()
	check(t, apply(m, "a", Command{Op: Create, User: h, Name: new("별관"), SetPassword: true, Password: new("비밀")}))
	if _, err := m.QuickJoin(g); err != unavailable {
		t.Fatal(err)
	}
	if err := apply(m, "a", Command{Op: Join, User: g, Password: new("오답")}); err != passwordError {
		t.Fatal(err)
	}
	check(t, apply(m, "a", Command{Op: Join, User: g, Password: new("비밀")}))
	check(t, apply(m, "a", Command{Op: SetReady, User: g, Ready: true}))
	check(t, apply(m, "a", Command{Op: Leave, User: h}))
	check(t, apply(m, "a", Command{Op: Configure, User: g, SetPassword: true}))
	r, err := db.load("a")
	check(t, err)
	if r.Members[0].Ready || r.Password != nil {
		t.Fatal(r)
	}
}

func TestCorruptRecoveryIsIsolated(t *testing.T) {
	db, h, g := fixture(t)
	m := newManager(db)
	r := start(t, m, h, g)
	check(t, apply(m, "other", Command{Op: Create, User: h, Name: new("정상")}))
	m.Stop()

	_, err := db.Store.(storage.SQLite).Exec("UPDATE rooms SET game_state=json_set(game_state, '$.processed',json_array(json_array('departure',?,'leave'))) WHERE id=?", h.ID, r.ID)
	check(t, err)
	m = newManager(db)
	defer m.Stop()
	check(t, m.Recover())
	if err := apply(m, "r", Command{Op: Leave, User: h}); err != missing {
		t.Fatal(err)
	}
	list, err := m.Search(h.ID, "", 1, 1, 0)
	check(t, err)
	if len(list) != 1 || !strings.Contains(string(list[0]), "정상") {
		t.Fatal(list)
	}
}
