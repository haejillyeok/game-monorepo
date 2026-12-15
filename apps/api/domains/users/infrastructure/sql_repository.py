from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from domains.users.domain.errors import InvalidDisplayNameError, UserDeletedError
from domains.users.domain.user import User
from domains.users.infrastructure.models import UserRow


class UserRestoreError(RuntimeError):
    """저장된 사용자 데이터가 도메인 규칙을 위반했다."""


class SQLUserRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_by_id(self, user_id: str) -> User | None:
        row = self.session.scalar(
            select(UserRow).where(UserRow.id == user_id, UserRow.deleted_at.is_(None))
        )

        return self._restore(row)

    def create_guest(self, user: User) -> None:
        stmt = insert(UserRow).values(
            id=user.id,
            display_name=user.display_name,
        ).on_conflict_do_nothing(index_elements=[UserRow.id]).returning(UserRow.id)
        created_id = self.session.execute(stmt).scalar_one_or_none()

        if created_id is None:
            if self.find_by_id(user.id) is None:
                raise UserDeletedError()
            raise RuntimeError("사용자 ID가 중복되었습니다.")

        self.session.commit()

    def save(self, user: User) -> None:
        stmt = insert(UserRow).values(
            id=user.id, display_name=user.display_name
        )
        upsert = stmt.on_conflict_do_update(
            index_elements=[UserRow.id],
            set_={
                "display_name": stmt.excluded.display_name,
                "updated_at": func.current_timestamp(),
            },
            where=UserRow.deleted_at.is_(None),
        ).returning(UserRow.id)
        saved_id = self.session.execute(upsert).scalar_one_or_none()

        if saved_id is None:
            raise UserDeletedError()

        self.session.commit()

    def delete(self, user_id: str) -> None:
        now = func.current_timestamp()
        self.session.execute(
            update(UserRow)
            .where(UserRow.id == user_id, UserRow.deleted_at.is_(None))
            .values(deleted_at=now, updated_at=now)
        )
        self.session.commit()

    @staticmethod
    def _restore(row: UserRow | None) -> User | None:
        if row is None:
            return None
        try:
            return User(row.id, row.display_name)
        except InvalidDisplayNameError as exc:
            raise UserRestoreError() from exc
