package wordchain

import (
	"database/sql"
	"encoding/json"
	"slices"
	"testing"
	"time"
)

func check(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func TestJudgement(t *testing.T) {
	db, err := sql.Open("sqlite3", ":memory:")
	check(t, err)
	defer db.Close()
	_, err = db.Exec(`CREATE TABLE nouns(word TEXT PRIMARY KEY);
 INSERT INTO nouns VALUES('사과'),('과자'),('사랑'),('낭만'),('요셉'),('셉텟'),('그룹'),('눕혀묻기');`)
	check(t, err)
	dict := &Rules{db: db, safe: map[rune]bool{'과': true, '자': true, '만': true, '기': true}}

	for _, tc := range []struct {
		word   string
		used   []string
		left   float64
		points int
	}{
		{"사과", nil, 8, 10}, {"사과", nil, 5, 5}, {"사과", nil, 3, 3}, {"사과", nil, 1, 1},
		{"사과", []string{"사과"}, 8, -10}, {"없음", nil, 8, -5}, {"사랑", nil, 8, 10},
		{"낭만", []string{"사랑"}, 8, 10}, {"요셉", nil, 8, 0}, {"그룹", nil, 8, 10},
		{"그룹", []string{"눕혀묻기", "기차", "차그"}, 8, 0}, {"사랑", []string{"사과"}, 8, 0},
	} {
		_, points, err := dict.judge(tc.word, tc.used, tc.left)
		check(t, err)
		if points != tc.points {
			t.Errorf("%+v got %d", tc, points)
		}
	}
	if !slices.Equal(starts('력'), []string{"력", "역"}) || !slices.Equal(starts('녀'), []string{"녀", "여"}) {
		t.Fatal("두음법칙")
	}
}

func TestSaveAndRestoreValidateSameState(t *testing.T) {
	dict := &Rules{}
	ids := []int64{1, 2}
	now := time.Now()
	game := dict.Start(ids, now).(*match)
	game.Processed = history{{"action", 1, "한글\"요청"}}
	raw, err := dict.Encode(game, ids)
	check(t, err)
	restored, err := dict.Restore(raw, ids, now)
	check(t, err)
	if !restored.HasAction(1, "한글\"요청") {
		t.Fatal("요청 이력 유실")
	}
	for name, corruptMatch := range map[string]func(*match){
		"누락된 단어 목록":      func(m *match) { m.State.Words = nil },
		"중복된 행동":         func(m *match) { m.Processed = append(m.Processed, m.Processed[0]) },
		"남아 있는 참가자의 퇴장":  func(m *match) { m.Processed = append(m.Processed, eventKey{"departure", 2, "leave"}) },
		"진행 중인 판의 마감 누락": func(m *match) { m.State.Deadline = nil },
		"없는 차례":          func(m *match) { m.State.Turn = -1 },
		"잘못된 버전":         func(m *match) { m.Version = 2 },
	} {
		t.Run(name, func(t *testing.T) {
			m := game.Clone().(*match)
			corruptMatch(m)
			if _, err := dict.Encode(m, ids); err != corrupt {
				t.Fatal("저장 허용", err)
			}
			b, err := json.Marshal(m)
			check(t, err)
			if _, err = dict.Restore(string(b), ids, now); err != corrupt {
				t.Fatal("복원 허용", err)
			}
		})
	}
}
