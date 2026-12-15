import json

from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from domains.errors import DomainError
from domains.rooms.domain.errors import RoomVersionConflictError
from domains.rooms.domain.repository import VersionedRoom
from domains.rooms.domain.room import Room, RoomStatus
from domains.rooms.infrastructure.models import RoomRow


class RoomRestoreError(RuntimeError):
    """저장된 객실 데이터가 도메인 규칙을 위반했다."""


class SQLRoomRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_by_id(self, room_id: str) -> VersionedRoom | None:
        row = self.session.scalar(
            select(RoomRow).where(RoomRow.id == room_id, RoomRow.deleted_at.is_(None))
        )
        if row is None:
            return None

        try:
            password_hash = None
            if row.password_hash is not None:
                salt, digest = row.password_hash.split(":")
                password_hash = (bytes.fromhex(salt), bytes.fromhex(digest))

            room = Room.restore(
                room_id=row.id,
                name=row.name,
                status=RoomStatus(row.status),
                members=json.loads(row.members),
                ready_guests=json.loads(row.ready_guests),
                password_hash=password_hash,
            )
        except (DomainError, ValueError, TypeError) as exc:
            raise RoomRestoreError() from exc

        return VersionedRoom(room, row.version)

    def create(self, room: Room) -> VersionedRoom:
        stmt = (
            insert(RoomRow)
            .values(id=room.id, version=1, **self._values(room))
            .on_conflict_do_nothing(index_elements=[RoomRow.id])
            .returning(RoomRow.version)
        )
        version = self.session.execute(stmt).scalar_one_or_none()
        return self._commit(room, version)

    def save(self, current: VersionedRoom) -> VersionedRoom:
        room = current.room
        stmt = (
            update(RoomRow)
            .where(
                RoomRow.id == room.id,
                RoomRow.version == current.version,
                RoomRow.deleted_at.is_(None),
            )
            .values(version=RoomRow.version + 1, **self._values(room))
            .returning(RoomRow.version)
        )
        version = self.session.execute(stmt).scalar_one_or_none()
        return self._commit(room, version)

    def _commit(self, room: Room, version: int | None) -> VersionedRoom:
        if version is None:
            raise RoomVersionConflictError()

        self.session.commit()
        return VersionedRoom(room, version)

    @staticmethod
    def _values(room: Room) -> dict:
        password_hash = None
        if room.password_hash is not None:
            salt, digest = room.password_hash
            password_hash = f"{salt.hex()}:{digest.hex()}"

        now = func.current_timestamp()
        return {
            "name": room.name,
            "status": room.status.value,
            "members": json.dumps(room.members),
            "ready_guests": json.dumps(sorted(room.ready_guests)),
            "password_hash": password_hash,
            "updated_at": now,
            "deleted_at": now if room.status == RoomStatus.CLOSED else None,
        }
