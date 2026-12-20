import json

from domains.errors import DomainError
from domains.games.domain import GameData, RankedGameState
from domains.games.registry import GameRegistry
from domains.rooms.application.repository import RoomRecord
from domains.rooms.domain.room import Room, RoomStatus


_GAME_ENCODER = json.JSONEncoder(ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
_GAME_DECODER = json.JSONDecoder(object_hook=GameData)
_MEMBERS_ENCODER = json.JSONEncoder(separators=(",", ":"))


class RoomRestoreError(RuntimeError):
    """저장된 객실 데이터가 도메인 규칙을 위반했다."""


def restore_room(record: RoomRecord, games: GameRegistry) -> Room:
    fields = (record.id, record.name, record.status, record.members, record.ready_guests, record.game_type)
    if not all(isinstance(value, str) for value in fields):
        raise RoomRestoreError()
    if record.password_hash is not None and not isinstance(record.password_hash, str):
        raise RoomRestoreError()

    try:
        password_hash = None
        if record.password_hash is not None:
            salt, digest = record.password_hash.split(":")
            password_hash = (bytes.fromhex(salt), bytes.fromhex(digest))

        game = games.resolve(record.game_type)
        data = None
        if record.game_state is not None:
            if not isinstance(record.game_state, str):
                raise RoomRestoreError()
            data = _GAME_DECODER.decode(record.game_state)
            if not isinstance(data, dict):
                raise RoomRestoreError()

        return Room.restore(
            game=game,
            match_id=record.match_id,
            game_data=data,
            room_id=record.id,
            name=record.name,
            status=RoomStatus(record.status),
            members=json.loads(record.members),
            ready_guests=json.loads(record.ready_guests),
            password_hash=password_hash,
        )
    except (DomainError, ValueError) as exc:
        raise RoomRestoreError() from exc


def room_record(room: Room, version: int, *, previous_status: str | None = None) -> RoomRecord:
    password_hash = None
    if room.password_hash is not None:
        salt, digest = room.password_hash
        password_hash = f"{salt.hex()}:{digest.hex()}"

    session = room.session
    game_state = None
    result = None
    if session is not None:
        game_state = _GAME_ENCODER.encode(session.dump())
        if (room.status == RoomStatus.FINISHED and previous_status == RoomStatus.PLAYING
                and isinstance(session.state, RankedGameState)):
            result = session.state.final_result()

    return RoomRecord(
        game_type=room.game_type,
        match_id=session.match_id if session else None,
        game_state=game_state,
        result=result,
        id=room.id,
        name=room.name,
        status=room.status.value,
        members=_MEMBERS_ENCODER.encode(room.members),
        ready_guests=_MEMBERS_ENCODER.encode(sorted(room.ready_guests)),
        password_hash=password_hash,
        version=version,
    )
