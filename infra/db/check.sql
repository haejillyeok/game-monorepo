SELECT u.id, u.tag, u.display_name, u.created_at, u.updated_at, u.deleted_at,
       r.id, r.name, r.status, r.game_type, r.match_id, r.game_state, r.password_hash, r.write_id, r.version,
       r.created_at, r.updated_at, r.deleted_at, r.match_started_at,
       m.room_id, m.user_id, m.position, m.is_ready, m.created_at, m.updated_at,
       g.id, g.room_id, g.game_type, g.end_reason, g.started_at, g.finished_at,
       g.results, g.created_at, g.updated_at, g.deleted_at
FROM users AS u, rooms AS r, room_members AS m, game_matches AS g
LIMIT 0
