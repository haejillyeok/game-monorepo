pub const READ_ROOM: &str =
    "SELECT json_object('id',id,'name',name,'status',status,'password',password_hash,
 'version',version,'writeID',write_id,'matchID',match_id,'raw',game_state,'type',game_type,
 'members',json((SELECT json_group_array(json_object('id',user_id,'name',display_name,
 'tag',tag,'ready',json(CASE is_ready WHEN 1 THEN 'true' ELSE 'false' END)))
 FROM (SELECT m.user_id,u.display_name,u.tag,m.is_ready FROM room_members m
 LEFT JOIN users u ON u.id=m.user_id AND u.deleted_at IS NULL
 WHERE m.room_id=rooms.id ORDER BY m.position))))
 FROM rooms WHERE id=? AND deleted_at IS NULL";

pub const INSERT_ROOM: &str =
    "INSERT INTO rooms(id,name,status,password_hash,version,write_id,game_type)
 SELECT ?,?,'waiting',?,1,?,? WHERE NOT EXISTS(SELECT 1 FROM rooms WHERE id=?)
 AND EXISTS(SELECT 1 FROM users WHERE id=? AND deleted_at IS NULL) RETURNING 1";

pub const UPDATE_ROOM: &str = "UPDATE rooms SET name=?,status=?,password_hash=?,version=version+1,write_id=?,
 match_started_at=CASE WHEN ? IS NULL THEN NULL WHEN match_id IS NOT ? THEN CURRENT_TIMESTAMP ELSE match_started_at END,
 match_id=?,game_state=?,updated_at=CURRENT_TIMESTAMP,deleted_at=CASE WHEN ?='closed' THEN CURRENT_TIMESTAMP END
 WHERE id=? AND version=? AND game_type=? AND deleted_at IS NULL AND NOT EXISTS(
 SELECT 1 FROM json_each(?) m LEFT JOIN users u ON u.id=m.value AND u.deleted_at IS NULL WHERE u.id IS NULL)
 RETURNING 1";

pub const UPDATE_GAME: &str = "UPDATE rooms SET game_state=substr(game_state,1,?)||?,status=?,version=version+1,
 write_id=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND version=? AND deleted_at IS NULL
 AND status='playing' AND match_id=? AND game_type=? AND game_state=? AND (SELECT json_group_array(user_id) FROM (
 SELECT user_id FROM room_members WHERE room_id=rooms.id ORDER BY position))=? AND NOT EXISTS(SELECT 1 FROM room_members m LEFT JOIN users u
 ON u.id=m.user_id AND u.deleted_at IS NULL WHERE m.room_id=rooms.id AND u.id IS NULL) RETURNING 1";

pub const REMOVE_MEMBERS: &str = "DELETE FROM room_members WHERE room_id=? AND EXISTS(
 SELECT 1 FROM rooms WHERE id=? AND write_id=?) AND user_id NOT IN(SELECT value FROM json_each(?))";

pub const SAVE_MEMBERS: &str = "INSERT INTO room_members(room_id,user_id,position,is_ready)
 SELECT ?,m.value,(SELECT coalesce(max(position),-1) FROM room_members WHERE room_id=?)+1+m.key,
 m.value IN (SELECT value FROM json_each(?)) FROM json_each(?) m
 WHERE EXISTS(SELECT 1 FROM rooms WHERE id=? AND write_id=?)
 ON CONFLICT(room_id,user_id) DO UPDATE SET is_ready=excluded.is_ready,
 updated_at=CURRENT_TIMESTAMP WHERE is_ready<>excluded.is_ready";

pub const INSERT_RESULTS: &str =
    "INSERT INTO game_matches(id,room_id,game_type,end_reason,started_at,finished_at,results)
 SELECT match_id,id,game_type,?,match_started_at,updated_at,? FROM rooms
 WHERE id=? AND write_id=? AND status='finished'";

pub const LOBBY: &str = "SELECT json_object('id',id,'name',name,'is_private',json(CASE WHEN password_hash IS NULL THEN 'false' ELSE 'true' END),
 'member_count',(SELECT count(*) FROM room_members WHERE room_id=rooms.id),
 'joined',json(CASE WHEN EXISTS(SELECT 1 FROM room_members WHERE room_id=rooms.id AND user_id=?) THEN 'true' ELSE 'false' END),
 'status',status) FROM rooms
 WHERE deleted_at IS NULL AND game_type='word_chain'
 AND NOT EXISTS(SELECT 1 FROM room_members m LEFT JOIN users u
 ON u.id=m.user_id AND u.deleted_at IS NULL WHERE m.room_id=rooms.id AND u.id IS NULL)
 AND id NOT IN(SELECT value FROM json_each(?))
 AND (SELECT count(*) FROM room_members WHERE room_id=rooms.id) BETWEEN 1 AND 4
 AND (status='waiting' OR (?=1 AND status='playing'))
 AND (instr(lower(name),lower(?)) OR instr(lower(id),lower(?)))
 ORDER BY created_at,rowid LIMIT ? OFFSET ?";

pub const CANDIDATES: &str =
    "SELECT id,created_at,rowid FROM rooms WHERE deleted_at IS NULL AND game_type='word_chain'
 AND status='waiting' AND password_hash IS NULL
 AND NOT EXISTS(SELECT 1 FROM room_members m LEFT JOIN users u
 ON u.id=m.user_id AND u.deleted_at IS NULL WHERE m.room_id=rooms.id AND u.id IS NULL)
 AND NOT EXISTS(SELECT 1 FROM room_members WHERE room_id=rooms.id AND user_id=?)
 AND (created_at,rowid)>(?,?) ORDER BY created_at,rowid LIMIT 20";
