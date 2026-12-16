import json

from domains.errors import DomainError
from domains.rooms.application.repository import RoomRecord
from domains.rooms.domain.room import Room, RoomStatus


class RoomRestoreError(RuntimeError):
    """저장된 객실 데이터가 도메인 규칙을 위반했다."""


def restore_room(record: RoomRecord) -> Room:
    fields = (record.id, record.name, record.status, record.members, record.ready_guests)
    if not all(isinstance(value, str) for value in fields):
        raise RoomRestoreError()
    if record.password_hash is not None and not isinstance(record.password_hash, str):
        raise RoomRestoreError()

    try:
        password_hash = None
        if record.password_hash is not None:
            salt, digest = record.password_hash.split(":")
            password_hash = (bytes.fromhex(salt), bytes.fromhex(digest))

        return Room.restore(
            room_id=record.id,
            name=record.name,
            status=RoomStatus(record.status),
            members=json.loads(record.members),
            ready_guests=json.loads(record.ready_guests),
            password_hash=password_hash,
        )
    except (DomainError, ValueError) as exc:
        raise RoomRestoreError() from exc


def room_record(room: Room, version: int) -> RoomRecord:
    password_hash = None
    if room.password_hash is not None:
        salt, digest = room.password_hash
        password_hash = f"{salt.hex()}:{digest.hex()}"

    return RoomRecord(
        id=room.id,
        name=room.name,
        status=room.status.value,
        members=json.dumps(room.members, separators=(",", ":")),
        ready_guests=json.dumps(sorted(room.ready_guests), separators=(",", ":")),
        password_hash=password_hash,
        version=version,
    )
