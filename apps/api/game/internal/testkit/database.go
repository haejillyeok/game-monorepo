package testkit

import (
	"database/sql"
	"os"
	"path/filepath"
	"testing"

	"haejillyeok/game/internal/games/wordchain"
	"haejillyeok/game/internal/storage"
)

func check(t testing.TB, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func Database(t testing.TB) (storage.SQLite, *wordchain.Rules) {
	t.Helper()
	path := filepath.Join(t.TempDir(), "test.sqlite3")
	db, err := sql.Open("sqlite3", path)
	check(t, err)
	db.SetMaxOpenConns(1)
	t.Cleanup(func() { db.Close() })
	files, err := filepath.Glob("../../../../../db/migrations/*.sql")
	check(t, err)
	for _, file := range files {
		data, err := os.ReadFile(file)
		check(t, err)
		_, err = db.Exec(string(data))
		check(t, err)
	}
	_, err = db.Exec(`INSERT INTO users(display_name,tag) VALUES('하늘','ABC123'),('별','DEF456');
 CREATE TABLE safe(letter TEXT PRIMARY KEY); INSERT INTO safe VALUES('과'),('자'),('만'),('기'); CREATE TABLE nouns(word TEXT PRIMARY KEY);
 INSERT INTO nouns VALUES('사과'),('과자'),('사랑'),('낭만'),('요셉'),('셉텟'),('그룹'),('눕혀묻기');`)
	check(t, err)

	rules, err := wordchain.Open(path)
	check(t, err)
	t.Cleanup(func() { rules.Close() })
	return storage.SQLite{DB: db}, rules
}
