CREATE TABLE room_states (
    room_id TEXT PRIMARY KEY NOT NULL,
    version INTEGER NOT NULL CHECK (version > 0),
    state TEXT NOT NULL CHECK (json_valid(state))
);
