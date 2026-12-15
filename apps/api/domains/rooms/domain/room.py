from enum import StrEnum, auto
from hashlib import pbkdf2_hmac
from secrets import compare_digest, token_bytes
from uuid import uuid4

from domains.rooms.domain import errors

KEEP_PASSWORD = sentinel("KEEP_PASSWORD")
MAX_PLAYERS = 4
PASSWORD_ITERATIONS = 600_000


class RoomStatus(StrEnum):
    WAITING = auto()
    PLAYING = auto()
    FINISHED = auto()
    CLOSED = auto()


def _password_digest(password: str, salt: bytes) -> bytes:
    return pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ITERATIONS)


class Room:
    """멀티플레이 객실. 입장 순서상 첫 번째 사람이 방장이다."""

    def __init__(self, name: str, host_id: int, password: str | None = None):
        self._id = str(uuid4())
        self._members = [host_id]
        self._ready: set[int] = set()
        self._status = RoomStatus.WAITING
        self.configure(host_id, name, password=password)

    @classmethod
    def restore(
        cls, *, room_id: str, name: str, status: RoomStatus, members: list[int],
        ready_guests: list[int], password_hash: tuple[bytes, bytes] | None,
    ) -> "Room":
        if not isinstance(members, list) or not isinstance(ready_guests, list):
            raise ValueError("객실 참가자 목록 형식이 잘못되었습니다.")
        if not all(type(user) is int and user > 0 for user in members + ready_guests):
            raise ValueError("참가자 ID가 잘못되었습니다.")
        if not 1 <= len(members) <= MAX_PLAYERS or len(set(members)) != len(members):
            raise ValueError("참가 인원 또는 입장 기록이 잘못되었습니다.")
        if password_hash is not None:
            salt, digest = password_hash
            if len(salt) != 16 or len(digest) != 32:
                raise ValueError("객실 비밀번호 저장 형식이 잘못되었습니다.")

        room = cls(name, members[0])
        room._id = room_id
        room._members = members.copy()
        room._password = password_hash

        if status == RoomStatus.WAITING:
            for guest in ready_guests:
                room.set_ready(guest, True)
        else:
            if ready_guests or status == RoomStatus.CLOSED:
                raise ValueError("객실 상태와 준비 기록이 일치하지 않습니다.")
            if (status == RoomStatus.FINISHED) != (len(members) == 1):
                raise ValueError("객실 상태와 참가 인원이 일치하지 않습니다.")
            room._status = status
        return room

    @property
    def password_hash(self) -> tuple[bytes, bytes] | None:
        return self._password

    @property
    def id(self) -> str:
        return self._id

    @property
    def name(self) -> str:
        return self._name

    @property
    def is_private(self) -> bool:
        return self._password is not None

    @property
    def status(self) -> RoomStatus:
        return self._status

    @property
    def host_id(self) -> int | None:
        return self._members[0] if self._members else None

    @property
    def members(self) -> tuple[int, ...]:
        return tuple(self._members)

    @property
    def ready_guests(self) -> frozenset[int]:
        return frozenset(self._ready)

    def configure(
        self, user_id: int, name: str, *, password: str | None | KEEP_PASSWORD = KEEP_PASSWORD,
    ) -> None:
        """비밀번호를 생략하면 유지하고 None을 지정하면 공개 객실로 바꾼다."""
        self._require_waiting()
        self._require_host(user_id)

        name = name.strip()
        if not name:
            raise errors.InvalidRoomNameError()

        if password is KEEP_PASSWORD:
            credentials = self._password
        elif password is None:
            credentials = None
        else:
            if not password.strip():
                raise errors.InvalidRoomPasswordError()
            salt = token_bytes(16)
            credentials = (salt, _password_digest(password, salt))

        self._name = name
        self._password = credentials

    def join(self, user_id: int, password: str | None = None) -> None:
        self._require_waiting()
        if user_id in self._members:
            raise errors.AlreadyJoinedError()
        if len(self._members) >= MAX_PLAYERS:
            raise errors.RoomFullError()

        if self._password is not None:
            salt, digest = self._password
            if password is None or not compare_digest(_password_digest(password, salt), digest):
                raise errors.InvalidRoomPasswordError()

        self._members.append(user_id)

    def leave(self, user_id: int) -> None:
        self._require_member(user_id)
        self._members.remove(user_id)
        self._ready.discard(user_id)

        if not self._members:
            self._status = RoomStatus.CLOSED
            return

        self._ready.discard(self._members[0])
        if self._status == RoomStatus.PLAYING and len(self._members) == 1:
            self._status = RoomStatus.FINISHED

    def set_ready(self, user_id: int, ready: bool) -> None:
        self._require_waiting()
        self._require_member(user_id)
        if user_id == self.host_id:
            raise errors.GuestRequiredError()

        if ready:
            self._ready.add(user_id)
        else:
            self._ready.discard(user_id)

    def start(self, user_id: int) -> None:
        self._require_waiting()
        self._require_host(user_id)
        guests = self._members[1:]
        if not guests or self._ready != set(guests):
            raise errors.RoomNotReadyError()

        self._ready.clear()
        self._status = RoomStatus.PLAYING

    def _require_waiting(self) -> None:
        if self._status != RoomStatus.WAITING:
            raise errors.RoomNotWaitingError()

    def _require_host(self, user_id: int) -> None:
        if user_id != self.host_id:
            raise errors.HostRequiredError()

    def _require_member(self, user_id: int) -> None:
        if user_id not in self._members:
            raise errors.NotInRoomError()
