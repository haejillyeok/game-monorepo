from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class UserRecord:
    id: int
    display_name: str
    tag: str


class UserRepository(Protocol):
    def find_by_id(self, user_id: int) -> UserRecord | None: ...

    def find_by_ids(self, user_ids: tuple[int, ...]) -> list[UserRecord]: ...

    def find_by_name_and_tag(self, name: str, tag: str) -> UserRecord | None: ...

    def insert(self, name: str, tag: str) -> int | None: ...

    def update_name(self, user_id: int, name: str) -> bool: ...

    def delete(self, user_id: int) -> bool: ...
