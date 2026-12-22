package rooms

import (
	"encoding/json"
	"strings"

	"haejillyeok/game/internal/storage"
)

const lobbySQL = `SELECT json_object('id',id,'name',name,'is_private',json(CASE WHEN password_hash IS NULL THEN 'false' ELSE 'true' END),
 'member_count',(SELECT count(*) FROM room_members WHERE room_id=rooms.id),
 'joined',json(CASE WHEN EXISTS(SELECT 1 FROM room_members WHERE room_id=rooms.id AND user_id=?) THEN 'true' ELSE 'false' END),
 'status',status),created_at,rowid FROM rooms
 WHERE deleted_at IS NULL AND game_type=? AND ` + activeSQL + `
 AND id NOT IN(SELECT value FROM json_each(?))
 AND (SELECT count(*) FROM room_members WHERE room_id=rooms.id) BETWEEN 1 AND ?
 AND (status='waiting' OR (?=1 AND status='playing'))
 AND (instr(lower(name),lower(?)) OR instr(lower(id),lower(?)))`

func (db *repository) search(uid int64, q string, playing int, limit, offset int64, excluded string) ([]json.RawMessage, error) {
	term := strings.TrimSpace(q)
	rows, err := db.Read(lobbySQL+" ORDER BY created_at,rowid LIMIT ? OFFSET ?", uid, db.rules.Policy().Kind, excluded, db.rules.Policy().Capacity, playing, term, term, limit, offset)
	if err != nil {
		return nil, err
	}
	out := []json.RawMessage{}
	for _, row := range rows {
		if len(row) != 3 {
			return nil, storage.ErrReply
		}
		raw, ok := row[0].(string)
		if !ok || !json.Valid([]byte(raw)) {
			return nil, storage.ErrReply
		}
		out = append(out, json.RawMessage(raw))
	}
	return out, nil
}

const candidates = `SELECT id,created_at,rowid FROM rooms WHERE deleted_at IS NULL AND game_type=?
 AND status='waiting' AND password_hash IS NULL AND ` + activeSQL + `
 AND NOT EXISTS(SELECT 1 FROM room_members WHERE room_id=rooms.id AND user_id=?)
 AND (created_at,rowid)>(?,?) ORDER BY created_at,rowid LIMIT 20`

type candidate struct {
	id             string
	created, rowID any
}

func (db *repository) candidates(uid int64, after candidate) ([]candidate, error) {
	rows, err := db.Read(candidates, db.rules.Policy().Kind, uid, after.created, after.rowID)
	if err != nil {
		return nil, err
	}
	out := make([]candidate, len(rows))
	for i, row := range rows {
		if len(row) != 3 {
			return nil, storage.ErrReply
		}
		id, ok := row[0].(string)
		if !ok {
			return nil, storage.ErrReply
		}
		out[i] = candidate{id, row[1], row[2]}
	}
	return out, nil
}

func (db *repository) activeIDs(after string) ([]string, error) {
	rows, err := db.Read("SELECT id FROM rooms WHERE deleted_at IS NULL AND id>? ORDER BY id LIMIT 100", after)
	if err != nil {
		return nil, err
	}
	ids := make([]string, len(rows))
	for i, row := range rows {
		if len(row) != 1 {
			return nil, storage.ErrReply
		}
		id, ok := row[0].(string)
		if !ok || id <= after {
			return nil, storage.ErrReply
		}
		ids[i] = id
	}
	return ids, nil
}
