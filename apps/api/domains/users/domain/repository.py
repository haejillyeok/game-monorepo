from typing import Protocol

from domains.users.domain.user import User


class UserRepository(Protocol):
    """사용자 저장소 계약."""

    def find_by_id(self, user_id: str) -> User | None: ...

    def create_guest(self, user: User) -> None: ...

    def save(self, user: User) -> None:
        """삭제된 사용자라면 UserDeletedError를 발생시킨다."""
        ...

    def delete(self, user_id: str) -> None: ...
