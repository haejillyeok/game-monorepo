package storage

import (
	"database/sql"
	"errors"
	"fmt"
	"net/http"
	"os"
	"strings"
	"time"

	_ "github.com/mattn/go-sqlite3"
)

type Statement struct {
	SQL    string `json:"sql"`
	Params []any  `json:"params"`
}

type Store interface {
	Read(string, ...any) ([][]any, error)
	Write([]Statement) (bool, error)
}

func Open() (Store, error) {
	if os.Getenv("DB_BACKEND") != "d1" {
		db, err := sql.Open("sqlite3", "file:"+os.Getenv("GAME_SQLITE_PATH")+"?mode=rw&_foreign_keys=on&_busy_timeout=5000")
		if err != nil {
			return nil, err
		}
		db.SetMaxOpenConns(5)
		return SQLite{db}, db.Ping()
	}
	db := os.Getenv("DATABASE_ID")
	account := os.Getenv("D1_ACCOUNT_ID")
	token := os.Getenv("D1_API_TOKEN")
	if db == "" || account == "" || token == "" {
		return nil, errors.New("D1 설정 누락")
	}
	transport := &http.Transport{MaxConnsPerHost: 10, MaxIdleConnsPerHost: 10, IdleConnTimeout: 4 * time.Second}
	d := &d1{database: db, token: token, batchURL: "http://d1.internal/batch",
		base:   fmt.Sprintf("https://api.cloudflare.com/client/v4/accounts/%s/d1/database/%s", account, db),
		client: &http.Client{Timeout: 10 * time.Second, Transport: transport, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}}
	if key := os.Getenv("LOAD_KEY"); key != "" {
		base := os.Getenv("CF_D1_BASE_URL")
		if !strings.HasPrefix(base, "http://host.docker.internal:") || account != "account" || token != "token" {
			return nil, errors.New("로컬 D1 설정 오류")
		}
		d.base = base
		d.batchURL = base + "/batch"
		d.loadKey = key
	}
	return d, nil
}
