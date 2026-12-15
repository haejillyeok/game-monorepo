from dataclasses import asdict

from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from domains.rooms.application.repository import RoomRecord
from domains.rooms.infrastructure.models import RoomRow


class SQLRoomRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_by_id(self, room_id: str) -> RoomRecord | None:
        row = self.session.scalar(
            select(RoomRow).where(RoomRow.id == room_id, RoomRow.deleted_at.is_(None))
        )
        if row is None:
            return None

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
        stmt = (
            insert(RoomRow)
            .values(**asdict(record), deleted_at=func.current_timestamp() if record.is_closed else None)
            .on_conflict_do_nothing(index_elements=[RoomRow.id])
            .returning(RoomRow.id)
        )
        return self.session.execute(stmt).scalar_one_or_none() is not None

    def update(self, record: RoomRecord) -> bool:
        now = func.current_timestamp()
        stmt = (
            update(RoomRow)
            .where(
                RoomRow.id == record.id,
                RoomRow.version == record.version,
                RoomRow.deleted_at.is_(None),
            )
            .values(
                name=record.name,
                status=record.status,
                members=record.members,
                ready_guests=record.ready_guests,
                password_hash=record.password_hash,
                version=RoomRow.version + 1,
                updated_at=now,
                deleted_at=now if record.is_closed else None,
            )
            .returning(RoomRow.id)
        )
        return self.session.execute(stmt).scalar_one_or_none() is not None
