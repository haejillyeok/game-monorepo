from dataclasses import dataclass


@dataclass(frozen=True)
class RoomState:
    room_id: str
    version: int
    state: dict[str, object]


class StateConflict(Exception):
    """방이 이미 생성됐거나 저장할 버전이 현재 버전과 다르다."""
