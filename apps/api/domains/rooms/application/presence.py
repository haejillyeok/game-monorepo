import asyncio
import logging
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field, replace
from threading import Lock
from time import monotonic, time
from typing import TYPE_CHECKING, Literal
from weakref import WeakValueDictionary

from domains.rooms.application.recovery import Membership, RoomRecovery
from domains.rooms.application.scheduling import SchedulePolicy
from domains.rooms.domain.errors import NotInRoomError

if TYPE_CHECKING:
    from domains.games.domain import GameSession
    from domains.rooms.application.query import RoomDetail
    from domains.rooms.application.repository import RoomRecord
    from domains.rooms.domain.room import Room

logger = logging.getLogger(__name__)
CONNECT_SECONDS = 20
RECONNECT_SECONDS = 10
RETRY_SECONDS = 1
CHAT_WINDOW_SECONDS = 3
CHAT_LIMIT = 5
type Listener = Callable[[], None]
type FrameFactory = Callable[["RoomDetail"], Callable[[], str]]


@dataclass(frozen=True)
class ChatMessage:
    public_id: str
    text: str


class RoomListener:
    def __init__(self, notify: Listener, schedule: Callable[[Listener], object]):
        self.room_lock: Lock | None = None
        self.notify = notify
        self.schedule = schedule
        self.messages: deque[ChatMessage] = deque(maxlen=64)
        self.snapshot_due = True

    def __call__(self):
        self.snapshot_due = True
        self.schedule(self.notify)

    @staticmethod
    def notify_group(listeners):
        # 같은 이벤트 루프의 소켓은 한 번에 깨운다.
        try:
            local_schedule = asyncio.get_running_loop().call_soon_threadsafe
        except RuntimeError:
            local_schedule = None

        groups = {}
        for listener in listeners:
            if isinstance(listener, RoomListener):
                listener.snapshot_due = True
                if listener.schedule == local_schedule:
                    listener.notify()
                else:
                    groups.setdefault(listener.schedule, []).append(listener.notify)
            else:
                listener()

        for schedule, callbacks in groups.items():
            def wake_all(callbacks=callbacks):
                for wake in callbacks:
                    wake()

            schedule(wake_all)

    def enqueue(self, message: ChatMessage):
        self.messages.append(message)
        self.schedule(self.notify)


@dataclass(frozen=True)
class RoomWork:
    kind: Literal["expire", "membership", "update", "game"]
    deadline: float
    user_id: int | None = None
    match_id: str | None = None
    game_deadline: float | None = None
    policy: SchedulePolicy = field(
        default_factory=lambda: SchedulePolicy(retry_interval=RETRY_SECONDS),
    )


@dataclass
class Connection:
    sockets: set[Listener] = field(default_factory=set)
    deadline: float | None = None
    retry_at: float | None = None
    awaiting_first_socket: bool = True
    chat_times: deque[float] = field(default_factory=deque)

    def accept_chat(self, now: float) -> bool:
        while self.chat_times and self.chat_times[0] <= now - CHAT_WINDOW_SECONDS:
            self.chat_times.popleft()
        if len(self.chat_times) >= CHAT_LIMIT:
            return False
        self.chat_times.append(now)
        return True

    @property
    def expiry_at(self) -> float | None:
        return self.retry_at if self.retry_at is not None else self.deadline


class RoomLockRegistry:
    def __init__(self):
        self._locks: WeakValueDictionary[str, Lock] = WeakValueDictionary()
        self._registry_lock = Lock()

    def get(self, room_id: str) -> Lock:
        # 잠금을 기다리는 동안에는 레지스트리 잠금을 보유하지 않는다.
        with self._registry_lock:
            lock = self._locks.get(room_id)
            if lock is None:
                lock = Lock()
                self._locks[room_id] = lock
            return lock


class GameEventQueue:
    """같은 객실의 입력과 마감 작업만 접수 순서대로 실행한다."""

    def __init__(self):
        self._guard = Lock()
        self._last: dict[str, Future[None]] = {}

    @contextmanager
    def enter(self, room_id: str, clock: Callable[[], float]):
        with self.reserve(room_id, clock) as (received_at, previous):
            if previous is not None:
                previous.result()
            yield received_at

    @contextmanager
    def reserve(self, room_id: str, clock: Callable[[], float]):
        done = Future()
        with self._guard:
            received_at = clock()
            previous = self._last.get(room_id)
            self._last[room_id] = done

        # 앞선 작업이 객실 잠금과 DB 커넥션을 반환할 때까지 잠금 없이 기다린다.
        try:
            yield received_at, previous
        finally:
            # 대기 중에 취소되어도 뒤의 요청이 앞선 작업을 추월하지 않는다.
            if previous is not None and not previous.done():
                previous.add_done_callback(lambda _: self._finish(room_id, done))
            else:
                self._finish(room_id, done)

    def _finish(self, room_id: str, done: Future[None]):
        with self._guard:
            if self._last[room_id] is done:
                del self._last[room_id]
        done.set_result(None)


@dataclass
class SnapshotEntry:
    members: tuple[int, ...]
    detail: "RoomDetail"
    session: "GameSession | None"
    record: "RoomRecord | None" = None
    room: "Room | None" = None
    _views: dict[int, "RoomDetail"] = field(default_factory=dict, init=False)
    _public: "RoomDetail | None" = field(default=None, init=False)
    _frame: Callable[[], str] | None = field(default=None, init=False)

    def _view(self, user_id: int) -> "RoomDetail":
        if user_id not in self.members:
            raise NotInRoomError()
        if self.session is None:
            return self.detail
        public_view = getattr(self.session.state, "public_view", None)
        if public_view is not None:
            if self._public is None:
                self._public = self.detail.with_public_game(self.session, public_view())
            return self._public
        if user_id not in self._views:
            # 생성이 실패하면 이 참가자의 캐시만 비워 둔다.
            self._views[user_id] = self.detail.with_game(self.session, user_id)
        return self._views[user_id]

    def for_member(self, user_id: int) -> "RoomDetail":
        return deepcopy(self._view(user_id))

    def render(self, user_id: int, prepare: FrameFactory) -> str:
        detail = self._view(user_id)
        if detail is not self._public and self.session is not None:
            return prepare(detail)()

        if self._frame is None:
            self._frame = prepare(detail)
        return self._frame()


class RoomSnapshotCache:
    """공통 조회 결과와 요청자별 공개 상태는 객실 잠금 안에서 함께 교체한다."""

    def __init__(self):
        self._values: dict[str, SnapshotEntry] = {}

    def get(self, room_id: str) -> SnapshotEntry | None:
        return self._values.get(room_id)

    def store(self, room_id: str, entry: SnapshotEntry):
        self._values[room_id] = entry

    def invalidate(self, room_id: str):
        self._values.pop(room_id, None)


class RoomPresence:
    """한 API 프로세스에서 객실별로 입장, 재연결, 퇴장 확정을 직렬화한다."""

    def __init__(self, clock=monotonic, *, wake: Callable[[str], None] | None = None):
        self.clock = clock
        self.wake = wake or (lambda _: None)
        self.restart_deadline = clock() + CONNECT_SECONDS
        self.recovery = RoomRecovery(self.wake)
        self.game_events = GameEventQueue()
        self.snapshots = RoomSnapshotCache()
        self._rooms: dict[str, dict[int, Connection]] = {}
        self._games: dict[str, RoomWork] = {}
        self._locks = RoomLockRegistry()
        self._quarantined: set[str] = set()

    def lock(self, room_id: str) -> Lock:
        return self._locks.get(room_id)

    def cached_game_frame(
        self, key: Membership, token: RoomListener, prepare: FrameFactory,
    ) -> str | None:
        # 이벤트 루프에서는 잠금이나 DB를 기다리지 않는다.
        room_id, user_id = key
        lock = token.room_lock or self.lock(room_id)
        if not lock.acquire(blocking=False):
            return None
        try:
            entry = self.snapshots.get(room_id)
            if entry is None:
                return None
            if not self.connected(key, token):
                raise NotInRoomError()
            return entry.render(user_id, prepare)
        finally:
            lock.release()

    def notify(
        self, room_id: str, *, updated_game: "Room | None" = None, record: "RoomRecord | None" = None,
    ):
        cached = self.snapshots.get(room_id)
        if (record is not None and updated_game is not None and cached is not None and cached.session is not None
                and updated_game.session is not None and cached.members == updated_game.members
                and cached.session.match_id == updated_game.session.match_id):
            # 같은 판의 입력은 참가자 정보를 바꾸지 않는다. 이전 개인별 화면은 버린다.
            detail = cached.detail
            if detail.status != updated_game.status:
                detail = replace(detail, status=updated_game.status)
            self.snapshots.store(room_id, SnapshotEntry(cached.members, detail, updated_game.session, record, updated_game))
        else:
            self.snapshots.invalidate(room_id)

        # 객실 잠금 안에서는 전송을 기다리지 않고 연결별 작업만 깨운다.
        RoomListener.notify_group(
            listener for connection in self._rooms.get(room_id, {}).values() for listener in connection.sockets
        )

    def broadcast_chat(self, room_id: str, members: tuple[int, ...], message: ChatMessage):
        for user_id in members:
            connection = self.get((room_id, user_id))
            if connection:
                for token in connection.sockets:
                    if isinstance(token, RoomListener):
                        token.enqueue(message)

    def is_quarantined(self, room_id: str) -> bool:
        return room_id in self._quarantined

    def excluded_rooms(self) -> set[str]:
        return self._quarantined.copy()

    def restore_room(self, room_id: str, members: tuple[int, ...]):
        self._quarantined.discard(room_id)
        for member in members:
            self.restore((room_id, member))

    def quarantine(self, room_id: str):
        # 호출자는 해당 객실의 잠금을 보유한다.
        self.notify(room_id)
        self.recovery.discard(room_id)
        self._games.pop(room_id, None)
        self._quarantined.add(room_id)
        for user_id in self._rooms.pop(room_id, {}):
            self.recovery.clear_result((room_id, user_id))
        self.wake(room_id)
        logger.error("객실 복원 실패. 객실을 격리합니다. id=%s", room_id)

    def tracked(self, room_id: str) -> bool:
        return room_id in self._rooms

    def get(self, key: Membership) -> Connection | None:
        return self._rooms.get(key[0], {}).get(key[1])

    def awaiting_first_socket(self, key: Membership) -> bool:
        connection = self.get(key)
        return connection is not None and connection.awaiting_first_socket

    def all_expired(self, room_id: str) -> bool:
        members = self._rooms.get(room_id, {})
        now = self.clock()
        return bool(members) and all(
            member.deadline is not None and member.deadline <= now for member in members.values()
        )

    def schedule_game(self, room_id: str, session: "GameSession | None"):
        deadline = session.state.next_deadline if session else None
        previous = self._games.get(room_id)
        if session is None or deadline is None:
            if self._games.pop(room_id, None) is None:
                return
        else:
            if previous and (previous.match_id, previous.game_deadline) == (session.match_id, deadline):
                return
            # 판은 재시작 후에도 복원할 수 있게 절대 시각을 저장한다.
            due = self.clock() + (deadline - time())
            self._games[room_id] = RoomWork("game", due, match_id=session.match_id, game_deadline=deadline)
            # 기존 알람이 더 이르면 그때 최신 기한을 다시 읽는다.
            if previous and previous.match_id == session.match_id and previous.deadline <= due:
                return
        self.wake(room_id)

    def schedule(self, room_id: str) -> tuple[RoomWork, ...] | None:
        """빈 튜플은 상태 변경을 기다리는 객실이고 None은 정리할 객실이다."""
        with self.lock(room_id):
            return self.schedule_locked(room_id)

    def schedule_locked(self, room_id: str) -> tuple[RoomWork, ...] | None:
        # 호출자가 객실 잠금을 보유한 채 예약을 다시 확인한다.
        members = self._rooms.get(room_id, {})
        pending = self.recovery.pending_memberships(room_id)
        update = self.recovery.pending_update(room_id)
        if not members and not pending and not update:
            return None

        work = []
        confirmation = SchedulePolicy(first_delay=RETRY_SECONDS, retry_interval=RETRY_SECONDS)
        if update:
            work.append(RoomWork("update", update.deadline, policy=confirmation))
        for user_id, change in pending:
            work.append(RoomWork("membership", change.deadline, user_id, policy=confirmation))
        for user_id, connection in members.items():
            if connection.expiry_at is None:
                continue
            if self.recovery.pending_membership((room_id, user_id)) is None:
                work.append(RoomWork("expire", connection.expiry_at, user_id))
        if not update and not pending and room_id in self._games:
            work.append(self._games[room_id])
        return tuple(work)

    def restore(self, key: Membership):
        if self.get(key) is None:
            # 먼저 재접속해도 저장 결과를 확인하고 다른 참가자에게 알릴 때까지 pending을 유지한다.
            pending = self.recovery.pending_membership(key)
            deadline = pending.deadline if pending and pending.entering else self.restart_deadline
            self.expect(key, deadline)

    def expect(self, key: Membership, deadline: float | None = None):
        members = self._rooms.setdefault(key[0], {})
        if deadline is None:
            deadline = self.clock() + CONNECT_SECONDS
        members[key[1]] = Connection(deadline=deadline)
        self.wake(key[0])

    def expired(self, key: Membership) -> bool:
        state = self.get(key)
        deadline = state.deadline if state else None
        return deadline is not None and deadline <= self.clock()

    def change_deferred(self, key: Membership) -> bool:
        if self.recovery.pending_membership(key) is not None:
            return True
        state = self.get(key)
        return state is not None and state.retry_at is not None and state.retry_at > self.clock()

    def defer_expiry(self, key: Membership):
        state = self.get(key)
        if state is not None and self.recovery.pending_membership(key) is None:
            state.retry_at = self.clock() + RETRY_SECONDS
            self.wake(key[0])

    def forget(self, key: Membership):
        self.recovery.clear_pending(key)
        self.recovery.clear_result(key)
        members = self._rooms.get(key[0])
        if members is not None:
            removed = members.pop(key[1], None)
            if removed:
                for notify in removed.sockets:
                    notify()
            if not members:
                del self._rooms[key[0]]
                self._games.pop(key[0], None)
        self.wake(key[0])

    def confirm_connection(self, key: Membership, expected: Connection, token: Listener) -> bool:
        lock = self.lock(key[0])
        with lock:
            # 승인 전에 나갔다가 다시 입장하면 같은 사용자도 다른 연결 기록을 갖는다.
            if self.get(key) is not expected or self.expired(key):
                return False
            if isinstance(token, RoomListener):
                # 연결이 살아 있는 동안 약한 참조 레지스트리의 객실 잠금을 유지한다.
                token.room_lock = lock
            self.attach(key, token)
            return True

    def attach(self, key: Membership, token: Listener):
        members = self._rooms.setdefault(key[0], {})
        current = members.setdefault(key[1], Connection())
        self.snapshots.invalidate(key[0])
        self.recovery.clear_result(key)
        current.awaiting_first_socket = False
        current.sockets.add(token)
        current.deadline = None
        current.retry_at = None
        self.wake(key[0])

    def detach(self, key: Membership, token: Listener):
        with self.lock(key[0]):
            current = self.get(key)
            if not current or token not in current.sockets:
                return
            current.sockets.remove(token)
            if not current.sockets:
                current.deadline = self.clock() + RECONNECT_SECONDS
                self.wake(key[0])
                if not any(member.sockets for member in self._rooms[key[0]].values()):
                    self.snapshots.invalidate(key[0])

    def connected(self, key: Membership, token: Listener) -> bool:
        current = self.get(key)
        return current is not None and token in current.sockets

    def due_in_room(self, room_id: str) -> list[Membership]:
        now = self.clock()
        return [
            (room_id, user_id) for user_id, state in self._rooms.get(room_id, {}).copy().items()
            if (deadline := state.deadline) is not None and deadline <= now
        ]

    def due(self) -> list[Membership]:
        return [key for room_id in self._rooms.copy() for key in self.due_in_room(room_id)]
