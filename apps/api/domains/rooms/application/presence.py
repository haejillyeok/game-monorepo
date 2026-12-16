import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic
from typing import TYPE_CHECKING
from weakref import WeakValueDictionary

if TYPE_CHECKING:
    from domains.rooms.application.query import RoomDetail

logger = logging.getLogger(__name__)
CONNECT_SECONDS = 20
RECONNECT_SECONDS = 10
type Listener = Callable[[], None]
type Membership = tuple[str, int]


@dataclass(frozen=True)
class PendingMembership:
    entering: bool
    deadline: float


@dataclass(frozen=True)
class PendingUpdate:
    version: int
    deadline: float


@dataclass
class Connection:
    sockets: set[Listener] = field(default_factory=set)
    deadline: float | None = None


class RoomPresence:
    """한 API 프로세스에서 객실별로 입장, 재연결, 퇴장 확정을 직렬화한다."""

    def __init__(self, clock=monotonic):
        self.clock = clock
        self.restart_deadline = clock() + CONNECT_SECONDS
        self.pending: dict[Membership, PendingMembership] = {}
        self.pending_updates: dict[str, PendingUpdate] = {}
        self.snapshots: dict[str, tuple[tuple[int, ...], RoomDetail]] = {}
        self._rooms: dict[str, dict[int, Connection]] = {}
        self._locks: WeakValueDictionary[str, Lock] = WeakValueDictionary()
        self._registry_lock = Lock()
        self.quarantined: set[str] = set()

    def lock(self, room_id: str) -> Lock:
        # 잠금을 기다리는 동안에는 레지스트리 잠금을 보유하지 않는다.
        with self._registry_lock:
            lock = self._locks.get(room_id)
            if lock is None:
                lock = Lock()
                self._locks[room_id] = lock
            return lock

    def notify(self, room_id: str):
        self.snapshots.pop(room_id, None)
        # 객실 잠금 안에서는 전송을 기다리지 않고 연결별 작업만 깨운다.
        for connection in self._rooms.get(room_id, {}).values():
            for notify in connection.sockets:
                notify()

    def quarantine(self, room_id: str):
        # 호출자는 해당 객실의 잠금을 보유한다.
        self.notify(room_id)
        self.pending_updates.pop(room_id, None)
        self.quarantined.add(room_id)
        self._rooms.pop(room_id, None)
        for key in self.pending.copy():
            if key[0] == room_id:
                self.pending.pop(key, None)
        logger.error("객실 복원 실패. 객실을 격리합니다. id=%s", room_id)

    def tracked(self, room_id: str) -> bool:
        return room_id in self._rooms

    def get(self, key: Membership) -> Connection | None:
        return self._rooms.get(key[0], {}).get(key[1])

    def restore(self, key: Membership):
        if self.get(key) is None:
            # 먼저 재접속해도 저장 결과를 확인하고 다른 참가자에게 알릴 때까지 pending을 유지한다.
            pending = self.pending.get(key)
            deadline = pending.deadline if pending and pending.entering else self.restart_deadline
            self.expect(key, deadline)

    def expect(self, key: Membership, deadline: float | None = None):
        members = self._rooms.setdefault(key[0], {})
        if deadline is None:
            deadline = self.clock() + CONNECT_SECONDS
        members[key[1]] = Connection(deadline=deadline)

    def expired(self, key: Membership) -> bool:
        state = self.get(key)
        deadline = state.deadline if state else None
        return deadline is not None and deadline <= self.clock()

    def forget(self, key: Membership):
        self.pending.pop(key, None)
        members = self._rooms.get(key[0])
        if members is not None:
            removed = members.pop(key[1], None)
            if removed:
                for notify in removed.sockets:
                    notify()
            if not members:
                del self._rooms[key[0]]

    def attach(self, key: Membership, token: Listener):
        members = self._rooms.setdefault(key[0], {})
        current = members.setdefault(key[1], Connection())
        self.snapshots.pop(key[0], None)
        current.sockets.add(token)
        current.deadline = None

    def detach(self, key: Membership, token: Listener):
        with self.lock(key[0]):
            current = self.get(key)
            if not current or token not in current.sockets:
                return
            current.sockets.remove(token)
            if not current.sockets:
                current.deadline = self.clock() + RECONNECT_SECONDS
                if not any(member.sockets for member in self._rooms[key[0]].values()):
                    self.snapshots.pop(key[0], None)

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
