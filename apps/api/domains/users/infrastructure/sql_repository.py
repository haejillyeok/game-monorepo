from sqlalchemy import func, select, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from domains.errors import DomainError
from domains.users.domain.errors import TagUnavailableError, UserDeletedError
from domains.users.domain.user import User, generate_name, generate_tag, normalize_name, split_public_id
from domains.users.infrastructure.models import UserRow


MAX_TAG_ATTEMPTS = 10


class UserRestoreError(RuntimeError):
    """저장된 사용자 데이터가 도메인 규칙을 위반했다."""


class SQLUserRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_by_id(self, user_id: int) -> User | None:
        return self._find(UserRow.id == user_id)

    def find_by_public_id(self, public_id: str) -> User | None:
        name, tag = split_public_id(public_id)
        return self._find(UserRow.display_name == name, UserRow.tag == tag)

    def _find(self, *conditions) -> User | None:
        row = self.session.scalar(
            select(UserRow).where(*conditions, UserRow.deleted_at.is_(None))
        )
        if row is None:
            return None
        try:
            return User(row.id, row.display_name, row.tag)
        except (DomainError, ValueError) as exc:
            raise UserRestoreError() from exc

    def create_guest(self) -> User:
        name = generate_name()
        for _ in range(MAX_TAG_ATTEMPTS):
            tag = generate_tag()
            stmt = (
                insert(UserRow)
                .values(display_name=name, tag=tag)
                .on_conflict_do_nothing(index_elements=[UserRow.tag])
                .returning(UserRow.id)
            )
            user_id = self.session.execute(stmt).scalar_one_or_none()
            if user_id is not None:
                user = User(user_id, name, tag)
                self.session.commit()
                return user

        raise TagUnavailableError()

    def save(self, user: User) -> None:
        stmt = (
            update(UserRow)
            .where(UserRow.id == user.id, UserRow.deleted_at.is_(None))
            .values(display_name=normalize_name(user.display_name), updated_at=func.current_timestamp())
            .returning(UserRow.id)
        )
        if self.session.execute(stmt).scalar_one_or_none() is None:
            raise UserDeletedError()
        self.session.commit()

    def delete(self, user_id: int) -> None:
        now = func.current_timestamp()
        self.session.execute(
            update(UserRow)
            .where(UserRow.id == user_id, UserRow.deleted_at.is_(None))
            .values(deleted_at=now, updated_at=now)
        )
        self.session.commit()
