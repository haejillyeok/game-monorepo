from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from domains.users.infrastructure.models import UserRow
from domains.users.domain.user import User


class SQLUserRepository:
    def __init__(self, session: Session):
        self.session = session

    def find_by_id(self, user_id: str) -> User | None:
        row = self.session.get(UserRow, user_id)
        if row is None:
            return None
        return User(row.id, row.display_name)

    def save(self, user: User) -> None:
        stmt = insert(UserRow).values(
            id=user.id, display_name=user.display_name
        )
        self.session.execute(stmt.on_conflict_do_update(
            index_elements=[UserRow.id],
            set_={"display_name": stmt.excluded.display_name},
        ))
        self.session.commit()
