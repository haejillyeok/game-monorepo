import json
from dataclasses import asdict

from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from domains.rooms.application.repository import Candidate, RoomRecord, RoomSummary, RoomWriteUncertain
from domains.rooms.domain.room import MAX_PLAYERS
from domains.rooms.infrastructure.models import RoomRow


MISSING_PROFILE = """
    EXISTS (
        SELECT 1 FROM json_each(rooms.members) AS member
        LEFT JOIN users ON users.id = member.value AND users.deleted_at IS NULL
        WHERE users.id IS NULL
    )
"""
WAITING = f"""
    FROM rooms
    WHERE deleted_at IS NULL AND status = 'waiting'
      AND NOT {MISSING_PROFILE}
      AND id NOT IN (SELECT value FROM json_each(:excluded))
      AND json_array_length(members) BETWEEN 1 AND :capacity
      AND json_array_length(members) = (
          SELECT count(DISTINCT value) FROM json_each(rooms.members)
          WHERE type = 'integer' AND value > 0
      )
"""
JOINED = "EXISTS (SELECT 1 FROM json_each(rooms.members) WHERE value = :user_id)"
PAGE = " ORDER BY created_at, rowid LIMIT :limit OFFSET :offset"


class SQLRoomRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_by_id(self, room_id: str) -> RoomRecord | None:
        row = self.session.scalar(
            select(RoomRow).where(RoomRow.id == room_id, RoomRow.deleted_at.is_(None))
        )
        return self._record(row) if row is not None else None

    def in_transaction(self) -> bool:
        return self.session.in_transaction()

    def list_active(self, after_id: str, limit: int) -> list[RoomRecord]:
        stmt = (
            select(RoomRow)
            .where(RoomRow.deleted_at.is_(None), RoomRow.id > after_id)
            .order_by(RoomRow.id)
            .limit(limit)
        )
        return [self._record(row) for row in self.session.scalars(stmt)]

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
              AND name IS :name AND status IS :status AND members IS :members
              AND ready_guests IS :ready_guests AND password_hash IS :password_hash
              AND (:require_missing = 0 OR {MISSING_PROFILE})
            RETURNING id
        """)
        result = self.session.execute(stmt, {**asdict(record), "require_missing": int(require_missing)})
        return result.scalar_one_or_none() is not None

    def search(
        self, user_id: int, term: str, limit: int, offset: int, excluded: set[str],
    ) -> list[RoomSummary]:
        stmt = text(f"""
            SELECT id, name, password_hash IS NOT NULL, json_array_length(members), {JOINED}
            {WAITING}
              AND (instr(lower(name), lower(:term)) OR instr(lower(id), lower(:term)))
            {PAGE}
        """)
        rows = self.session.execute(stmt, {
            "user_id": user_id, "capacity": MAX_PLAYERS, "term": term,
            "limit": limit, "offset": offset, "excluded": json.dumps(list(excluded)),
        })
        return [
            RoomSummary(room_id, name, bool(private), count, bool(joined))
            for room_id, name, private, count, joined in rows
        ]

    def candidates(
        self, user_id: int, limit: int, after: Candidate | None,
        excluded: set[str], expiring: set[str],
    ) -> list[Candidate]:
        stmt = text(f"""
            SELECT id, created_at, rowid {WAITING}
              AND password_hash IS NULL
              AND ((json_array_length(members) < :capacity AND NOT {JOINED})
                   OR id IN (SELECT value FROM json_each(:expiring)))
              AND (created_at, rowid) > (:created_at, :row_id)
            ORDER BY created_at, rowid LIMIT :limit
        """)
        rows = self.session.execute(stmt, {
            "user_id": user_id, "capacity": MAX_PLAYERS, "limit": limit,
            "excluded": json.dumps(list(excluded)), "expiring": json.dumps(list(expiring)),
            "created_at": after.created_at if after else "", "row_id": after.row_id if after else 0,
        })
        return [Candidate(*row) for row in rows]

    @staticmethod
    def _record(row: RoomRow) -> RoomRecord:
        return RoomRecord(
            id=row.id,
            name=row.name,
            status=row.status,
            members=row.members,
            ready_guests=row.ready_guests,
            password_hash=row.password_hash,
            version=row.version,
        )

    def insert(self, record: RoomRecord) -> bool:
        stmt = text("""
            INSERT INTO rooms (id, name, status, members, ready_guests, password_hash, version, deleted_at)
            SELECT :id, :name, :status, :members, :ready_guests, :password_hash, :version,
                   CASE WHEN :status = 'closed' THEN CURRENT_TIMESTAMP END
            WHERE NOT EXISTS (
                SELECT 1 FROM json_each(:members) AS member
                JOIN users ON users.id = member.value WHERE users.deleted_at IS NOT NULL
            )
            ON CONFLICT(id) DO NOTHING
            RETURNING id
        """)
        return self._write(stmt, record)

    def update(self, record: RoomRecord) -> bool:
        # 이전부터 남아 있던 삭제 계정이 있어도 다른 참가자의 퇴장은 허용한다.
        stmt = text("""
            UPDATE rooms
            SET name = :name, status = :status, members = :members, ready_guests = :ready_guests,
                password_hash = :password_hash, version = version + 1, updated_at = CURRENT_TIMESTAMP,
                deleted_at = CASE WHEN :status = 'closed' THEN CURRENT_TIMESTAMP END
            WHERE id = :id AND version = :version AND deleted_at IS NULL
              AND NOT EXISTS (
                  SELECT 1 FROM json_each(:members) AS member
                  JOIN users ON users.id = member.value
                  WHERE users.deleted_at IS NOT NULL
                    AND member.value NOT IN (SELECT value FROM json_each(rooms.members))
              )
            RETURNING id
        """)
        return self._write(stmt, record)

    def _write(self, stmt, record: RoomRecord) -> bool:
        try:
            return self.session.execute(stmt, asdict(record)).scalar_one_or_none() is not None
        except DBAPIError as exc:
            if self.session.get_bind().dialect.name != "cloudflare_d1":
                raise
            raise RoomWriteUncertain(record) from exc
