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
    game_type: str
    match_id: str | None = None
    game_state: str | None = None

    @property
    def is_closed(self) -> bool:
        return self.status == RoomStatus.CLOSED.value


@dataclass(frozen=True)
class RoomSummary:
    id: str
    name: str
    is_private: bool
    member_count: int
    joined: bool
    status: RoomStatus


@dataclass(frozen=True)
class Candidate:
    id: str
    created_at: str
    row_id: int


class RoomWriteUncertain(RuntimeError):
    """저장 요청의 반영 여부를 확인하지 못했다."""

    def __init__(self, record: RoomRecord):
        super().__init__()
        self.record = record


class RoomRepository(Protocol):
    def missing_profiles(self, room_ids: list[str]) -> set[str]: ...

    def archive(self, record: RoomRecord, *, require_missing: bool) -> bool: ...

    def find_by_id(self, room_id: str) -> RoomRecord | None: ...

    def in_transaction(self) -> bool: ...

    def list_active_ids(self, after_id: str, limit: int) -> list[str]: ...

    def search(
        self, user_id: int, term: str, limit: int, offset: int, excluded: set[str],
        game_type: str, capacity: int, include_playing: bool = False,
    ) -> list[RoomSummary]: ...

    def candidates(
        self, user_id: int, limit: int, after: Candidate | None,
        excluded: set[str], expiring: set[str], game_type: str, capacity: int,
    ) -> list[Candidate]: ...

    def insert(self, record: RoomRecord) -> bool: ...

    def update(self, record: RoomRecord) -> bool: ...

    def update_game(self, previous: RoomRecord, updated: RoomRecord) -> bool: ...
