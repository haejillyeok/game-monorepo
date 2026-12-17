SELECT u.id, u.tag, u.display_name, u.created_at, u.updated_at, u.deleted_at,
       r.id, r.name, r.status, r.game_type, r.match_id, r.game_state, r.password_hash, r.write_id, r.version,
       r.created_at, r.updated_at, r.deleted_at,
       m.room_id, m.user_id, m.position, m.is_ready, m.created_at, m.updated_at
FROM users AS u, rooms AS r, room_members AS m
LIMIT 0
