import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from domains.rooms.domain.state import RoomState, StateConflict


class SQLRoomRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_by_id(self, room_id: str) -> RoomState | None:
        row = self.session.execute(
            text("SELECT version, state FROM room_states WHERE room_id = :id"),
            {"id": room_id},
        ).one_or_none()
        if row is None:
            return None
        return RoomState(room_id, row.version, json.loads(row.state))

    def save(self, room_id: str, state: dict[str, object], *, expected_version: int) -> int:
        """새 방은 버전 0으로 요청한다. 성공하면 저장된 버전을 반환한다."""
        if expected_version == 0:
            statement = text("""
                INSERT INTO room_states (room_id, version, state)
                VALUES (:id, 1, :state)
                ON CONFLICT (room_id) DO NOTHING
                RETURNING version
            """)
        else:
            statement = text("""
                UPDATE room_states SET version = version + 1, state = :state
                WHERE room_id = :id AND version = :version
                RETURNING version
            """)
        version = self.session.scalar(statement, {
            "id": room_id, "version": expected_version,
            "state": json.dumps(state, ensure_ascii=False, allow_nan=False),
        })
        if version is None:
            self.session.rollback()
            raise StateConflict(room_id)
        self.session.commit()
        return version
