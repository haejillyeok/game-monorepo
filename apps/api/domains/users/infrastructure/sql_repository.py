from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from domains.users.application.repository import UserRecord
from domains.users.infrastructure.models import UserRow


ACTIVE_USER = text("SELECT id, display_name, tag FROM users WHERE id = :id AND deleted_at IS NULL")


class SQLUserRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_by_id(self, user_id: int) -> UserRecord | None:
        row = self.session.execute(ACTIVE_USER, {"id": user_id}).first()
        return UserRecord(*row) if row else None

    def find_by_ids(self, user_ids: tuple[int, ...]) -> list[UserRecord]:
        stmt = select(UserRow).where(UserRow.id.in_(user_ids), UserRow.deleted_at.is_(None))
        return [UserRecord(row.id, row.display_name, row.tag) for row in self.session.scalars(stmt)]

    def find_by_name_and_tag(self, name: str, tag: str) -> UserRecord | None:
        return self._find(UserRow.display_name == name, UserRow.tag == tag)

    def _find(self, *conditions) -> UserRecord | None:
        row = self.session.scalar(
            select(UserRow).where(*conditions, UserRow.deleted_at.is_(None))
        )
        if row is None:
            return None
        return UserRecord(row.id, row.display_name, row.tag)

    def insert(self, name: str, tag: str) -> int | None:
        stmt = (
            insert(UserRow)
            .values(display_name=name, tag=tag)
            .on_conflict_do_nothing(index_elements=[UserRow.tag])
            .returning(UserRow.id)
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def update_name(self, user_id: int, name: str) -> bool:
        stmt = (
            update(UserRow)
            .where(UserRow.id == user_id, UserRow.deleted_at.is_(None))
            .values(display_name=name, updated_at=func.current_timestamp())
            .returning(UserRow.id)
        )
        return self.session.execute(stmt).scalar_one_or_none() is not None

    def delete(self, user_id: int) -> bool:
        stmt = text("""
            UPDATE users SET deleted_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
            WHERE id = :user_id AND deleted_at IS NULL
              AND NOT EXISTS (
                  SELECT 1 FROM rooms JOIN room_members AS member ON member.room_id = rooms.id
                  WHERE rooms.deleted_at IS NULL AND member.user_id = :user_id
              )
            RETURNING id
        """)
        deleted = self.session.execute(stmt, {"user_id": user_id}).scalar_one_or_none()
        return deleted is not None or self.find_by_id(user_id) is None
