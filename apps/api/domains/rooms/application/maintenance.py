from dataclasses import dataclass

from domains.rooms.application.mapper import RoomRestoreError, restore_room
from domains.rooms.application.service import RoomService
from domains.rooms.domain.errors import RoomNotFoundError, RoomVersionConflictError


@dataclass(frozen=True)
class Inspection:
    version: int
    reason: str | None


def inspect_room(rooms: RoomService, room_id: str, *, archive_version: int | None = None) -> Inspection:
    """현재도 복원이 불가능한 객실만 운영자가 확인한 버전으로 소프트 삭제한다."""
    with rooms.transaction():
        record = rooms.repository.find_by_id(room_id)
        if record is None:
            raise RoomNotFoundError()

        try:
            restore_room(record, rooms.games)
        except RoomRestoreError:
            reason = "객실 데이터 복원 실패"
            require_missing = False
        else:
            if not rooms.repository.missing_profiles([room_id]):
                return Inspection(record.version, None)
            reason = "활성 참가자 프로필 누락"
            require_missing = True

        if archive_version is not None:
            if archive_version != record.version:
                raise RoomVersionConflictError()
            if not rooms.repository.archive(record, require_missing=require_missing):
                raise RoomVersionConflictError()

        return Inspection(record.version, reason)
