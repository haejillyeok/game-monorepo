from dataclasses import dataclass
from typing import Protocol

from domains.rooms.domain.room import Room


@dataclass(frozen=True)
class VersionedRoom:
    room: Room
    version: int


class RoomRepository(Protocol):
    def create(self, room: Room) -> VersionedRoom: ...

    def find_by_id(self, room_id: str) -> VersionedRoom | None: ...

    def save(self, current: VersionedRoom) -> VersionedRoom:
        """조회한 버전이 최신일 때만 저장하고 새 버전을 반환한다."""
        ...
