from dataclasses import dataclass
from typing import Protocol

from domains.rooms.domain.room import RoomStatus


@dataclass(frozen=True)
class RoomRecord:
    id: str
    name: str
    status: str
    members: str
    ready_guests: str
    password_hash: str | None
    version: int

    @property
    def is_closed(self) -> bool:
        return self.status == RoomStatus.CLOSED.value


class RoomRepository(Protocol):
    def find_by_id(self, room_id: str) -> RoomRecord | None: ...

    def insert(self, record: RoomRecord) -> bool: ...

    def update(self, record: RoomRecord) -> bool: ...
