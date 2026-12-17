CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT CHECK (id >= 10000000),
    tag TEXT NOT NULL COLLATE NOCASE UNIQUE CHECK (
        length(tag) = 6 AND tag NOT GLOB '*[^A-Z0-9]*' AND instr(tag, char(0)) = 0
    ),
    display_name TEXT NOT NULL CHECK (
        -- Python str.strip()과 같은 공백 문자를 제거한다.
        trim(display_name, char(9, 10, 11, 12, 13, 28, 29, 30, 31, 32, 133, 160, 5760, 8192, 8193, 8194, 8195, 8196, 8197, 8198, 8199, 8200, 8201, 8202, 8232, 8233, 8239, 8287, 12288)) <> ''
    ),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at TEXT
);

INSERT INTO sqlite_sequence (name, seq) VALUES ('users', 9999999);

CREATE TABLE rooms (
    id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('waiting', 'playing', 'finished', 'closed')),
    password_hash TEXT,
    write_id TEXT NOT NULL,
    version INTEGER NOT NULL CHECK (version >= 1),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at TEXT,
    game_type TEXT NOT NULL DEFAULT 'word_chain',
    match_id TEXT,
    game_state TEXT
);

CREATE TABLE room_members (
    room_id TEXT NOT NULL REFERENCES rooms(id),
    user_id INTEGER NOT NULL REFERENCES users(id),
    position INTEGER NOT NULL CHECK (position >= 0),
    is_ready INTEGER NOT NULL CHECK (is_ready IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (room_id, user_id),
    UNIQUE (room_id, position)
);

CREATE INDEX room_members_by_user ON room_members(user_id);
