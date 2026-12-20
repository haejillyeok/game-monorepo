import json
from dataclasses import asdict
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import TextClause

from domains.rooms.application.repository import Candidate, RoomRecord, RoomSummary, RoomWriteUncertain
from domains.rooms.domain.room import RoomStatus
from storage.async_batch import AsyncBatch
from storage.batch import BatchUncertain, execute_batch


MEMBERS = """(SELECT json_group_array(user_id) FROM (
    SELECT user_id FROM room_members WHERE room_id = rooms.id ORDER BY position
))"""
READY = """(SELECT json_group_array(user_id) FROM (
    SELECT user_id FROM room_members WHERE room_id = rooms.id AND is_ready = 1 ORDER BY user_id
))"""
ROOM = f"""
    SELECT id, name, status, {MEMBERS} AS members, {READY} AS ready_guests, password_hash, version,
           game_type, match_id, game_state
    FROM rooms WHERE deleted_at IS NULL
"""
MISSING_PROFILE = """
    EXISTS (
        SELECT 1 FROM room_members AS member
        LEFT JOIN users ON users.id = member.user_id AND users.deleted_at IS NULL
        WHERE member.room_id = rooms.id AND users.id IS NULL
    )
"""
MEMBER_COUNT = "(SELECT count(*) FROM room_members WHERE room_id = rooms.id)"
AVAILABLE = f"""
    FROM rooms
    WHERE deleted_at IS NULL
      AND game_type = :game_type
      AND NOT {MISSING_PROFILE}
      AND id NOT IN (SELECT value FROM json_each(:excluded))
      AND {MEMBER_COUNT} BETWEEN 1 AND :capacity
"""
JOINED = "EXISTS (SELECT 1 FROM room_members WHERE room_id = rooms.id AND user_id = :user_id)"
PAGE = " ORDER BY created_at, rowid LIMIT :limit OFFSET :offset"


UPDATE_GAME = text(f"""
    UPDATE rooms SET game_state = substr(game_state, 1, :prefix) || :state,
        status = :status, version = version + 1,
        write_id = :write_id, updated_at = CURRENT_TIMESTAMP
    WHERE id = :id AND version = :version AND deleted_at IS NULL
      AND status = 'playing' AND match_id = :match_id AND game_type = :game_type
      AND game_state = :previous AND {MEMBERS} = :members AND NOT {MISSING_PROFILE}
    RETURNING 1
""")

INSERT_MATCH = text("""
    INSERT INTO game_matches (id, room_id, game_type, end_reason, started_at, finished_at, results)
    SELECT match_id, id, game_type, :end_reason, match_started_at, updated_at, :results
    FROM rooms WHERE id = :id AND write_id = :write_id AND status = 'finished'
""")


def _with_results(statements: list[TextClause], params: dict, record: RoomRecord) -> list[TextClause]:
    if record.result is not None:
        params["end_reason"] = record.result.end_reason
        params["results"] = json.dumps(
            [asdict(player) for player in record.result.players], ensure_ascii=False, separators=(",", ":"),
        )
        statements.append(INSERT_MATCH)
    return statements


def _shared_prefix(old: str, new: str) -> int:
    # 두 JSON의 앞부분이 같은 만큼만 기존 열에서 복사한다. SQL의 substr은 문자 단위다.
    low, high = 0, min(len(old), len(new))
    while low < high:
        middle = (low + high + 1) // 2
        if old[:middle] == new[:middle]:
            low = middle
        else:
            high = middle - 1
    return low


class SQLRoomRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_by_id(self, room_id: str) -> RoomRecord | None:
        row = self.session.execute(text(ROOM + " AND id = :id"), {"id": room_id}).first()
        return RoomRecord(*row) if row else None

    def in_transaction(self) -> bool:
        return self.session.in_transaction()

    def list_active_ids(self, after_id: str, limit: int) -> list[str]:
        stmt = text("""
            SELECT id FROM rooms WHERE deleted_at IS NULL AND id > :after ORDER BY id LIMIT :limit
        """)
        return list(self.session.scalars(stmt, {"after": after_id, "limit": limit}))

    def missing_profiles(self, room_ids: list[str]) -> set[str]:
        stmt = text(f"""
            SELECT id FROM rooms
            WHERE id IN (SELECT value FROM json_each(:ids))
              AND deleted_at IS NULL AND {MISSING_PROFILE}
        """)
        return set(self.session.scalars(stmt, {"ids": json.dumps(room_ids)}))

    def archive(self, record: RoomRecord, *, require_missing: bool) -> bool:
        stmt = text(f"""
            UPDATE rooms SET deleted_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP,
                version = version + 1
            WHERE id = :id AND version = :version AND deleted_at IS NULL
              AND name IS :name AND status IS :status
              AND game_type IS :game_type AND match_id IS :match_id AND game_state IS :game_state
              AND {MEMBERS} IS :members AND {READY} IS :ready_guests
              AND password_hash IS :password_hash
              AND (:require_missing = 0 OR {MISSING_PROFILE})
            RETURNING id
        """)
        result = self.session.execute(stmt, {**asdict(record), "require_missing": int(require_missing)})
        return result.scalar_one_or_none() is not None

    def search(
        self, user_id: int, term: str, limit: int, offset: int, excluded: set[str],
        game_type: str, capacity: int, include_playing: bool = False,
    ) -> list[RoomSummary]:
        stmt = text(f"""
            SELECT id, name, password_hash IS NOT NULL, {MEMBER_COUNT}, {JOINED}, status
            {AVAILABLE}
              AND (status = 'waiting' OR (:include_playing = 1 AND status = 'playing'))
              AND (instr(lower(name), lower(:term)) OR instr(lower(id), lower(:term)))
            {PAGE}
        """)
        rows = self.session.execute(stmt, {
            "user_id": user_id, "game_type": game_type, "capacity": capacity,
            "term": term, "include_playing": int(include_playing),
            "limit": limit, "offset": offset, "excluded": json.dumps(list(excluded)),
        })
        return [
            RoomSummary(room_id, name, bool(private), count, bool(joined), RoomStatus(status))
            for room_id, name, private, count, joined, status in rows
        ]

    def candidates(
        self, user_id: int, limit: int, after: Candidate | None,
        excluded: set[str], expiring: set[str], game_type: str, capacity: int,
    ) -> list[Candidate]:
        stmt = text(f"""
            SELECT id, created_at, rowid {AVAILABLE}
              AND status = 'waiting'
              AND password_hash IS NULL
              AND (({MEMBER_COUNT} < :capacity AND NOT {JOINED})
                   OR id IN (SELECT value FROM json_each(:expiring)))
              AND (created_at, rowid) > (:created_at, :row_id)
            ORDER BY created_at, rowid LIMIT :limit
        """)
        rows = self.session.execute(stmt, {
            "user_id": user_id, "game_type": game_type, "capacity": capacity,
            "limit": limit,
            "excluded": json.dumps(list(excluded)), "expiring": json.dumps(list(expiring)),
            "created_at": after.created_at if after else "", "row_id": after.row_id if after else 0,
        })
        return [Candidate(*row) for row in rows]

    def insert(self, record: RoomRecord) -> bool:
        stmt = text("""
            INSERT INTO rooms (id, name, status, write_id, password_hash, version,
                               game_type, match_id, game_state, match_started_at, deleted_at)
            SELECT :id, :name, :status, :write_id, :password_hash, :version,
                   :game_type, :match_id, :game_state,
                   CASE WHEN :match_id IS NOT NULL THEN CURRENT_TIMESTAMP END,
                   CASE WHEN :status = 'closed' THEN CURRENT_TIMESTAMP END
            WHERE NOT EXISTS (SELECT 1 FROM rooms WHERE id = :id)
              AND NOT EXISTS (
                SELECT 1 FROM json_each(:members) AS member
                LEFT JOIN users ON users.id = member.value WHERE users.id IS NULL OR users.deleted_at IS NOT NULL
            )
            RETURNING 1
        """)
        return self._write(stmt, record)

    def update(self, record: RoomRecord) -> bool:
        # 이전부터 남아 있던 삭제 계정이 있어도 다른 참가자의 퇴장은 허용한다.
        stmt = text("""
            UPDATE rooms
            SET name = :name, status = :status, write_id = :write_id,
                match_started_at = CASE
                    WHEN :match_id IS NULL THEN NULL
                    WHEN match_id IS NOT :match_id THEN CURRENT_TIMESTAMP
                    ELSE match_started_at END,
                match_id = :match_id, game_state = :game_state,
                password_hash = :password_hash, version = version + 1, updated_at = CURRENT_TIMESTAMP,
                deleted_at = CASE WHEN :status = 'closed' THEN CURRENT_TIMESTAMP END
            WHERE id = :id AND version = :version AND game_type = :game_type AND deleted_at IS NULL
              AND NOT EXISTS (
                  SELECT 1 FROM json_each(:members) AS member
                  LEFT JOIN users ON users.id = member.value
                  WHERE (users.id IS NULL OR users.deleted_at IS NOT NULL)
                    AND member.value NOT IN (SELECT user_id FROM room_members WHERE room_id = :id)
              )
            RETURNING 1
        """)
        return self._write(stmt, record)

    def update_game(self, previous: RoomRecord, updated: RoomRecord) -> bool:
        params = self._game_params(previous, updated)
        try:
            statements = _with_results([UPDATE_GAME], params, updated)
            return execute_batch(self.session, statements, params)
        except BatchUncertain as exc:
            raise RoomWriteUncertain(updated) from exc

    @staticmethod
    async def update_game_async(
        previous: RoomRecord, updated: RoomRecord, *, database: str, batch: AsyncBatch,
    ) -> bool:
        params = SQLRoomRepository._game_params(previous, updated)
        try:
            if updated.result is not None:
                statements = _with_results([UPDATE_GAME], params, updated)
                return await batch.execute_atomic(database, statements, params)
            return await batch.execute(database, UPDATE_GAME, params)
        except BatchUncertain as exc:
            raise RoomWriteUncertain(updated) from exc

    @staticmethod
    def _game_params(previous: RoomRecord, updated: RoomRecord) -> dict:
        # 저장된 판과 참가자가 그대로일 때만 판 상태를 교체한다.
        assert previous.game_state is not None and updated.game_state is not None
        prefix = _shared_prefix(previous.game_state, updated.game_state)
        return {
            "id": previous.id, "version": previous.version, "match_id": previous.match_id,
            "game_type": previous.game_type, "previous": previous.game_state, "members": previous.members,
            "prefix": prefix, "state": updated.game_state[prefix:],
            "status": updated.status, "write_id": uuid4().hex,
        }

    def _write(self, stmt, record: RoomRecord) -> bool:
        # 버전 충돌로 첫 문장이 0행을 갱신해도 배치는 계속 실행된다.
        written = "EXISTS (SELECT 1 FROM rooms WHERE id = :id AND write_id = :write_id)"
        remove = text(f"""
            DELETE FROM room_members
            WHERE room_id = :id AND {written}
              AND user_id NOT IN (SELECT value FROM json_each(:members))
        """)
        save = text(f"""
            INSERT INTO room_members (room_id, user_id, position, is_ready)
            SELECT :id, member.value,
                   (SELECT coalesce(max(position), -1) FROM room_members WHERE room_id = :id)
                       + 1 + member.key,
                   member.value IN (SELECT value FROM json_each(:ready_guests))
            FROM json_each(:members) AS member
            WHERE {written}
            ON CONFLICT(room_id, user_id) DO UPDATE
            SET is_ready = excluded.is_ready, updated_at = CURRENT_TIMESTAMP
            WHERE is_ready <> excluded.is_ready
        """)
        params = {**asdict(record), "write_id": uuid4().hex}
        try:
            statements = _with_results([stmt, remove, save], params, record)
            return execute_batch(self.session, statements, params)
        except BatchUncertain as exc:
            raise RoomWriteUncertain(record) from exc
