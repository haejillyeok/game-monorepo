package rooms

import (
	"encoding/json"
	"fmt"
	"strings"
	"time"
	"unicode/utf8"

	"haejillyeok/game/internal/games"
	"haejillyeok/game/internal/storage"
)

const membersSQL = `(SELECT json_group_array(user_id) FROM (
 SELECT user_id FROM room_members WHERE room_id=rooms.id ORDER BY position))`
const activeSQL = `NOT EXISTS(SELECT 1 FROM room_members m LEFT JOIN users u
 ON u.id=m.user_id AND u.deleted_at IS NULL WHERE m.room_id=rooms.id AND u.id IS NULL)`

const readRoom = `SELECT json_object('id',id,'name',name,'status',status,'password',password_hash,
 'version',version,'writeID',write_id,'matchID',match_id,'raw',game_state,'type',game_type,
 'members',json((SELECT json_group_array(json_object('id',user_id,'name',display_name,
 'tag',tag,'ready',json(CASE is_ready WHEN 1 THEN 'true' ELSE 'false' END)))
 FROM (SELECT m.user_id,u.display_name,u.tag,m.is_ready FROM room_members m
 LEFT JOIN users u ON u.id=m.user_id AND u.deleted_at IS NULL
 WHERE m.room_id=rooms.id ORDER BY m.position))))
 FROM rooms WHERE id=? AND deleted_at IS NULL`

var corrupt = games.ErrCorrupt

type repository struct {
	storage.Store
	rules   games.Rules
	started time.Time
}

func (db *repository) user(id int64) (Profile, error) {
	rows, err := db.Read("SELECT display_name,tag FROM users WHERE id=? AND deleted_at IS NULL", id)
	if err != nil {
		return Profile{}, err
	}
	if len(rows) == 0 {
		return Profile{}, ErrSession
	}
	if len(rows[0]) != 2 {
		return Profile{}, storage.ErrReply
	}
	name, _ := rows[0][0].(string)
	tag, _ := rows[0][1].(string)
	if name == "" || tag == "" {
		return Profile{}, corrupt
	}
	return Profile{id, name, tag, false}, nil
}

func (db *repository) load(id string) (*room, error) {
	rows, err := db.Read(readRoom, id)
	if err != nil {
		return nil, err
	}
	if len(rows) == 0 {
		return nil, nil
	}
	if len(rows[0]) != 1 {
		return nil, storage.ErrReply
	}
	data, ok := rows[0][0].(string)
	if !ok {
		return nil, storage.ErrReply
	}
	var record struct {
		room
		Type string
	}
	if json.Unmarshal([]byte(data), &record) != nil || record.Type != db.rules.Policy().Kind {
		return nil, corrupt
	}
	r := &record.room
	r.Kind = record.Type
	if r.ID != id || r.Version < 1 || len(r.Members) == 0 || len(r.Members) > db.rules.Policy().Capacity || strings.TrimSpace(r.Name) == "" {
		return nil, corrupt
	}
	for i, p := range r.Members {
		if r.index(p.ID) != i || p.ID < 10000000 || strings.TrimSpace(p.Name) == "" || p.Tag == "" || p.Ready && (i == 0 || r.Status != "waiting") {
			return nil, corrupt
		}
	}
	if r.Password != nil {
		if _, _, err = credentials(*r.Password); err != nil {
			return nil, err
		}
	}
	if r.Raw != nil {
		r.Game, err = db.rules.Restore(*r.Raw, r.ids(), db.started)
		if err != nil {
			return nil, err
		}
	}
	if err = r.checkGame(); err != nil {
		return nil, err
	}
	return r, nil
}

func (r *room) checkGame() error {
	if r.Status == "waiting" && r.MatchID == nil && r.Game == nil {
		return nil
	}
	if (r.Status != "playing" && r.Status != "finished") || r.Game == nil || r.MatchID == nil || strings.TrimSpace(*r.MatchID) == "" {
		return corrupt
	}
	if (r.Status == "finished") != (r.Game.Deadline() == nil) {
		return corrupt
	}
	return nil
}

const insertRoom = `INSERT INTO rooms(id,name,status,password_hash,version,write_id,game_type)
 SELECT ?,?,'waiting',?,1,?,? WHERE NOT EXISTS(SELECT 1 FROM rooms WHERE id=?)
 AND EXISTS(SELECT 1 FROM users WHERE id=? AND deleted_at IS NULL) RETURNING 1`
const updateRoom = `UPDATE rooms SET name=?,status=?,password_hash=?,version=version+1,write_id=?,
 match_started_at=CASE WHEN ? IS NULL THEN NULL WHEN match_id IS NOT ? THEN CURRENT_TIMESTAMP ELSE match_started_at END,
 match_id=?,game_state=?,updated_at=CURRENT_TIMESTAMP,deleted_at=CASE WHEN ?='closed' THEN CURRENT_TIMESTAMP END
 WHERE id=? AND version=? AND game_type=? AND deleted_at IS NULL AND NOT EXISTS(
 SELECT 1 FROM json_each(?) m LEFT JOIN users u ON u.id=m.value AND u.deleted_at IS NULL WHERE u.id IS NULL)
 RETURNING 1`
const updateGame = `UPDATE rooms SET game_state=substr(game_state,1,?)||?,status=?,version=version+1,
 write_id=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND version=? AND deleted_at IS NULL
 AND status='playing' AND match_id=? AND game_type=? AND game_state=? AND ` + membersSQL + `=? AND ` + activeSQL + ` RETURNING 1`
const removeMembers = `DELETE FROM room_members WHERE room_id=? AND EXISTS(
 SELECT 1 FROM rooms WHERE id=? AND write_id=?) AND user_id NOT IN(SELECT value FROM json_each(?))`
const saveMembers = `INSERT INTO room_members(room_id,user_id,position,is_ready)
 SELECT ?,m.value,(SELECT coalesce(max(position),-1) FROM room_members WHERE room_id=?)+1+m.key,
 m.value IN (SELECT value FROM json_each(?)) FROM json_each(?) m
 WHERE EXISTS(SELECT 1 FROM rooms WHERE id=? AND write_id=?)
 ON CONFLICT(room_id,user_id) DO UPDATE SET is_ready=excluded.is_ready,
 updated_at=CURRENT_TIMESTAMP WHERE is_ready<>excluded.is_ready`
const insertResults = `INSERT INTO game_matches(id,room_id,game_type,end_reason,started_at,finished_at,results)
 SELECT match_id,id,game_type,?,match_started_at,updated_at,? FROM rooms
 WHERE id=? AND write_id=? AND status='finished'`

func encode(value any) string {
	b, err := json.Marshal(value)
	if err != nil {
		panic(err)
	}
	return string(b)
}

func nullable(s *string) any {
	if s == nil {
		return nil
	}
	return *s
}

func (db *repository) prepare(old, r *room, gameOnly bool) ([]storage.Statement, error) {
	r.Version++
	r.WriteID = uuid()
	members := r.ids()
	r.Raw = nil
	if r.Status != "closed" {
		if err := r.checkGame(); err != nil {
			return nil, err
		}
		if r.Game != nil {
			raw, err := db.rules.Encode(r.Game, members)
			if err != nil {
				return nil, fmt.Errorf("저장 전 검사 실패: %w", err)
			}
			r.Raw = &raw
		}
	}

	ids := encode(members)
	var batch []storage.Statement
	if gameOnly {
		batch = []storage.Statement{gameUpdate(old, r, ids)}
	} else {
		batch = membershipUpdate(old, r, ids)
	}

	if old != nil && old.Status == "playing" && r.Status == "finished" {
		reason, results := r.Game.Results()
		batch = append(batch, storage.Statement{SQL: insertResults, Params: []any{reason, encode(results), r.ID, r.WriteID}})
	}
	return batch, nil
}

func gameUpdate(old, r *room, ids string) storage.Statement {
	// SQLite substr의 위치는 문자 단위다.
	a, b := *old.Raw, *r.Raw
	prefix := 0
	for prefix < len(a) && prefix < len(b) && a[prefix] == b[prefix] {
		prefix++
	}
	for prefix > 0 && prefix < len(b) && !utf8.RuneStart(b[prefix]) {
		prefix--
	}

	return storage.Statement{SQL: updateGame, Params: []any{
		utf8.RuneCountInString(b[:prefix]), b[prefix:], r.Status, r.WriteID,
		r.ID, old.Version, *r.MatchID, r.Kind, a, ids,
	}}
}

func membershipUpdate(old, r *room, ids string) []storage.Statement {
	id, token, mid := r.ID, r.WriteID, nullable(r.MatchID)
	var first storage.Statement
	if old == nil {
		first = storage.Statement{SQL: insertRoom, Params: []any{id, r.Name, nullable(r.Password), token, r.Kind, id, r.Members[0].ID}}
	} else {
		first = storage.Statement{SQL: updateRoom, Params: []any{
			r.Name, r.Status, nullable(r.Password), token, mid, mid, mid, nullable(r.Raw),
			r.Status, id, old.Version, r.Kind, ids,
		}}
	}

	ready := []int64{}
	for _, p := range r.Members {
		if p.Ready {
			ready = append(ready, p.ID)
		}
	}
	return []storage.Statement{
		first,
		{SQL: removeMembers, Params: []any{id, id, token, ids}},
		{SQL: saveMembers, Params: []any{id, id, encode(ready), ids, id, token}},
	}
}
