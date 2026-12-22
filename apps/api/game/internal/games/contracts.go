// Package games는 객실에서 게임을 실행하고 복원할 때 쓰는 계약을 정의한다.
package games

import (
	"errors"
	"time"
)

var (
	ErrCorrupt = errors.New("저장된 판을 복원할 수 없습니다")
	ErrAction  = errors.New("현재 판에서 처리할 수 없는 입력입니다")
)

type Policy struct {
	Kind              string
	Minimum, Capacity int
	RequireReady      bool
}

type Rules interface {
	Policy() Policy
	Start(members []int64, now time.Time) Session
	Encode(Session, []int64) (string, error)
	Restore(raw string, members []int64, started time.Time) (Session, error)
}

type Action struct {
	UserID    int64
	RequestID string
	Received  time.Time
	Input     any
}

type Result struct {
	Role  string `json:"role"`
	Score int    `json:"score"`
	Rank  *int   `json:"rank"`
}

// Session은 객실에서 복사본에만 변경을 적용하고 저장한 뒤 공개한다.
// 공개 화면은 모든 참가자에게 같은 내용만 포함한다.
type Session interface {
	Clone() Session
	Deadline() *float64
	HasAction(userID int64, requestID string) bool
	Submit(Action) error
	Timeout(now time.Time)
	Leave(userID int64, remaining []int64, now time.Time)
	PublicView(members []int64, remainingMS *int) any
	Results() (reason string, players []Result)
}
