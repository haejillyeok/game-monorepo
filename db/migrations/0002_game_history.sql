ALTER TABLE rooms ADD COLUMN match_started_at TEXT;

CREATE TABLE game_matches (
    id TEXT PRIMARY KEY NOT NULL,
    room_id TEXT NOT NULL REFERENCES rooms(id),
    game_type TEXT NOT NULL,
    end_reason TEXT NOT NULL CHECK (end_reason IN ('completed', 'early_exit')),
    started_at TEXT,
    finished_at TEXT NOT NULL,
    results TEXT NOT NULL CHECK (
        json_valid(results) AND json_type(results) = 'array' AND json_array_length(results) > 0
    ),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at TEXT
);

CREATE INDEX game_matches_by_room ON game_matches(room_id, finished_at);
