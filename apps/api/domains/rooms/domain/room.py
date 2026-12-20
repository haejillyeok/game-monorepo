from copy import copy
from enum import StrEnum, auto
from hashlib import pbkdf2_hmac
from secrets import compare_digest, token_bytes
from uuid import uuid4

from domains.games.domain import GameRules, GameSession, InvalidAction, PlayerAction, PlayerLeft, TurnDeadline
from domains.rooms.domain import errors

KEEP_PASSWORD = sentinel("KEEP_PASSWORD")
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

    def __init__(self, name: str, host_id: int, password: str | None = None, *, game: GameRules, room_id: str | None = None):
        self._game = game
        self._session: GameSession | None = None
        self._id = str(uuid4()) if room_id is None else room_id
        self._members = [host_id]
        self._ready: set[int] = set()
        self._status = RoomStatus.WAITING
        self.configure(host_id, name, password=password)

    @classmethod
    def restore(
        cls, *, game: GameRules, match_id: str | None, game_data: dict[str, object] | None,
        room_id: str, name: str, status: RoomStatus, members: list[int],
        ready_guests: list[int], password_hash: tuple[bytes, bytes] | None,
    ) -> "Room":
        if not isinstance(members, list) or not isinstance(ready_guests, list):
            raise ValueError("객실 참가자 목록 형식이 잘못되었습니다.")
        if not all(type(user) is int and user > 0 for user in members + ready_guests):
            raise ValueError("참가자 ID가 잘못되었습니다.")
        if not 1 <= len(members) <= game.policy.max_players or len(set(members)) != len(members):
            raise ValueError("참가 인원 또는 입장 기록이 잘못되었습니다.")
        if password_hash is not None:
            salt, digest = password_hash
            if len(salt) != 16 or len(digest) != 32:
                raise ValueError("객실 비밀번호 저장 형식이 잘못되었습니다.")

        room = cls(name, members[0], game=game, room_id=room_id)
        room._members = members.copy()
        room._password = password_hash

        if status == RoomStatus.WAITING:
            if match_id is not None or game_data is not None:
                raise ValueError("대기 객실에 진행 중인 판이 있습니다.")
            for guest in ready_guests:
                room.set_ready(guest, True)
        else:
            if ready_guests or status == RoomStatus.CLOSED:
                raise ValueError("객실 상태와 준비 기록이 일치하지 않습니다.")
            if not isinstance(match_id, str) or not match_id.strip() or game_data is None:
                raise ValueError("진행한 판의 식별자나 상태가 없습니다.")
            session = GameSession.restore(game, match_id, room.members, game_data)
            if (status == RoomStatus.FINISHED) != session.state.finished:
                raise ValueError("객실 상태와 게임 진행 상태가 일치하지 않습니다.")
            room._session = session
            room._status = status
        return room

    def uses_rules(self, game: GameRules) -> bool:
        return self._game is game

    @property
    def game_type(self) -> str:
        return self._game.game_type

    @property
    def session(self) -> GameSession | None:
        return self._session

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
        if len(self._members) >= self._game.policy.max_players:
            raise errors.RoomFullError()

        if self._password is not None:
            salt, digest = self._password
            if password is None or not compare_digest(_password_digest(password, salt), digest):
                raise errors.InvalidRoomPasswordError()

        self._members.append(user_id)

    def leave(self, user_id: int) -> None:
        self._require_member(user_id)
        session = self._session
        if session is not None and len(self._members) > 1:
            remaining = tuple(member for member in self._members if member != user_id)
            self._session = session.apply(PlayerLeft(session.match_id, user_id, remaining))

        self._members.remove(user_id)
        self._ready.discard(user_id)

        if not self._members:
            self._session = None
            self._status = RoomStatus.CLOSED
            return

        self._ready.discard(self._members[0])
        if self._session is not None and self._session.state.finished:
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

    def rematch(self, user_id: int, match_id: str) -> None:
        self._require_host(user_id)
        if (self._status != RoomStatus.FINISHED or self._session is None
                or self._session.match_id != match_id):
            raise errors.RoomVersionConflictError()

        self._session = None
        self._ready.clear()
        self._status = RoomStatus.WAITING

    def start(self, user_id: int) -> None:
        self._require_waiting()
        self._require_host(user_id)
        if not self._game.policy.can_start(self.members, self.ready_guests):
            raise errors.RoomNotReadyError(self._game.policy.start_requirement)

        self._session = GameSession.start(self._game, self.members)
        self._ready.clear()
        self._status = RoomStatus.FINISHED if self._session.state.finished else RoomStatus.PLAYING

    def copy_for_action(self) -> "Room":
        # 판은 불변이다. 참가자와 준비 상태만 복사해 저장 전 상태를 격리한다.
        room = copy(self)
        room._members = self._members.copy()
        room._ready = self._ready.copy()
        return room

    def apply_action(self, action: PlayerAction | TurnDeadline) -> bool:
        if self._status != RoomStatus.PLAYING or self._session is None:
            return False
        if self._session.match_id != action.match_id:
            return False
        if isinstance(action, PlayerAction):
            self._require_member(action.user_id)
        try:
            updated = self._session.apply(action)
        except InvalidAction as exc:
            raise errors.RoomVersionConflictError() from exc
        if updated == self._session:
            return False
        self._session = updated
        if updated.state.finished:
            self._status = RoomStatus.FINISHED
        return True

    def _require_waiting(self) -> None:
        if self._status != RoomStatus.WAITING:
            raise errors.RoomNotWaitingError()

    def _require_host(self, user_id: int) -> None:
        if user_id != self.host_id:
            raise errors.HostRequiredError()

    def _require_member(self, user_id: int) -> None:
        if user_id not in self._members:
            raise errors.NotInRoomError()
