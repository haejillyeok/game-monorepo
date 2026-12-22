package rooms

import (
	"strconv"
	"testing"
	"time"

	"haejillyeok/game/internal/games"
	"haejillyeok/game/internal/games/wordchain"
	"haejillyeok/game/internal/testkit"
)

// 반복 입력으로 이력이 쌓인 판에서 저장 전 검증과 SQL 매개변수 생성만 측정한다.
func BenchmarkPrepareSubmission(b *testing.B) {
	db, rules := testkit.Database(b)
	now := time.Now()
	repo := &repository{db, rules, now}
	r := &room{Status: "playing", MatchID: new("match"), Kind: rules.Policy().Kind,
		Members: []Profile{{ID: 10000000}, {ID: 10000001}, {ID: 10000002}, {ID: 10000003}}}
	r.Game = rules.Start(r.ids(), now)
	for i := range 24 {
		err := r.Game.Submit(games.Action{UserID: r.Members[0].ID, Received: now, RequestID: strconv.Itoa(i), Input: wordchain.Submission{Word: "없음"}})
		if err != nil {
			b.Fatal(err)
		}
	}
	r.Raw = new(encode(r.Game))
	next := r.copy()
	if err := next.Game.Submit(games.Action{UserID: r.Members[0].ID, Received: now, RequestID: "24", Input: wordchain.Submission{Word: "사과"}}); err != nil {
		b.Fatal(err)
	}
	b.ReportAllocs()
	for b.Loop() {
		if _, err := repo.prepare(r, next, true); err != nil {
			b.Fatal(err)
		}
	}
}
