from dataclasses import dataclass
from uuid import uuid4

from domains.users.domain.errors import InvalidDisplayNameError


@dataclass(frozen=True)
class User:
    id: str
    display_name: str

    def __post_init__(self):
        if not self.display_name.strip():
            raise InvalidDisplayNameError()

    @classmethod
    def create(cls, display_name: str) -> "User":
        return cls(id=str(uuid4()), display_name=display_name.strip())
