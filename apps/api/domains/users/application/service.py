from domains.errors import DomainError
from domains.transaction import Transaction
from domains.users.application.repository import UserRecord, UserRepository
from domains.users.domain.errors import TagUnavailableError, UserDeletedError, UserInRoomError
from domains.users.domain.user import User, generate_name, generate_tag, split_public_id

MAX_TAG_ATTEMPTS = 10


class UserRestoreError(RuntimeError):
    """저장된 사용자 데이터가 도메인 규칙을 위반했다."""


def restore_user(record: UserRecord | None) -> User | None:
    if record is None:
        return None

    if (
        type(record.id) is not int
        or not isinstance(record.display_name, str)
        or not isinstance(record.tag, str)
    ):
        raise UserRestoreError()

    try:
        return User(record.id, record.display_name, record.tag)
    except (DomainError, ValueError) as exc:
        raise UserRestoreError() from exc


class UserService:
    def __init__(self, repository: UserRepository, transaction: Transaction):
        self.repository = repository
        self.transaction = transaction

    def find_by_id(self, user_id: int) -> User | None:
        return restore_user(self.repository.find_by_id(user_id))

    def find_by_ids(self, user_ids: tuple[int, ...]) -> dict[int, User]:
        users = {}
        for record in self.repository.find_by_ids(user_ids):
            user = restore_user(record)
            if user is not None:
                users[user.id] = user
        return users

    def find_by_public_id(self, public_id: str) -> User | None:
        name, tag = split_public_id(public_id)
        return restore_user(self.repository.find_by_name_and_tag(name, tag))

    def create_guest(self) -> User:
        name = generate_name()
        with self.transaction():
            for _ in range(MAX_TAG_ATTEMPTS):
                tag = generate_tag()
                user_id = self.repository.insert(name, tag)
                if user_id is not None:
                    return User(user_id, name, tag)

            raise TagUnavailableError()

    def save(self, user: User) -> None:
        with self.transaction():
            if not self.repository.update_name(user.id, user.display_name):
                raise UserDeletedError()

    def delete(self, user_id: int) -> None:
        with self.transaction():
            if not self.repository.delete(user_id):
                raise UserInRoomError()
