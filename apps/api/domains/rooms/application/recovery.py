from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock

from domains.rooms.domain.errors import RoomVersionConflictError

type Membership = tuple[str, int]


@dataclass(frozen=True)
class PendingMembership:
    entering: bool
    deadline: float
    quick: bool = False


@dataclass(frozen=True)
class PendingUpdate:
    version: int
    deadline: float


class RoomRecovery:
    """객실별 미확인 저장과 사용자별 빠른 입장 진행 상태를 관리한다."""

    def __init__(self, wake: Callable[[str], None]):
        self.wake = wake
        self._pending: dict[str, dict[int, PendingMembership]] = {}
        self._updates: dict[str, PendingUpdate] = {}
        self._guard = Lock()
        self._active: set[int] = set()
        self._entering: dict[int, set[str]] = {}
        self._confirmed: dict[int, str] = {}

    @contextmanager
    def quick_join(self, user_id: int):
        # 사용자 상태를 확인하고 표시할 때만 잠근다. 객실 잠금과 DB를 기다리지 않는다.
        with self._guard:
            if user_id in self._active or user_id in self._entering:
                raise RoomVersionConflictError()
            self._active.add(user_id)
            confirmed = self._confirmed.get(user_id)
        try:
            yield confirmed
        finally:
            with self._guard:
                self._active.remove(user_id)

    def pending_membership(self, key: Membership) -> PendingMembership | None:
        return self._pending.get(key[0], {}).get(key[1])

    def pending_memberships(self, room_id: str) -> tuple[tuple[int, PendingMembership], ...]:
        return tuple(self._pending.get(room_id, {}).items())

    def has_pending_memberships(self, room_id: str) -> bool:
        return bool(self._pending.get(room_id))

    def pending_update(self, room_id: str) -> PendingUpdate | None:
        return self._updates.get(room_id)

    def register_update(self, room_id: str, update: PendingUpdate):
        self._updates[room_id] = update
        self.wake(room_id)

    def clear_update(self, room_id: str):
        if self._updates.pop(room_id, None) is not None:
            self.wake(room_id)

    def mark_pending(self, key: Membership, change: PendingMembership):
        room_id, user_id = key
        with self._guard:
            if self.pending_membership(key) is not None:
                raise RoomVersionConflictError()
            self._pending.setdefault(room_id, {})[user_id] = change
            if change.entering:
                self._entering.setdefault(user_id, set()).add(room_id)
        self.wake(room_id)

    def clear_pending(self, key: Membership, *, remember: bool = False):
        room_id, user_id = key
        with self._guard:
            changes = self._pending.get(room_id)
            if not changes or user_id not in changes:
                return
            change = changes.pop(user_id)
            if not changes:
                del self._pending[room_id]
            if change.entering:
                rooms = self._entering[user_id]
                rooms.remove(room_id)
                if not rooms:
                    del self._entering[user_id]
                if change.quick and remember:
                    self._confirmed[user_id] = room_id
        self.wake(room_id)

    def remember_quick_join(self, key: Membership):
        room_id, user_id = key
        with self._guard:
            self._confirmed[user_id] = room_id

    def has_result(self, key: Membership) -> bool:
        with self._guard:
            return self._confirmed.get(key[1]) == key[0]

    def clear_result(self, key: Membership):
        room_id, user_id = key
        with self._guard:
            if self._confirmed.get(user_id) == room_id:
                del self._confirmed[user_id]

    def discard(self, room_id: str):
        self._updates.pop(room_id, None)
        for user_id in tuple(self._pending.get(room_id, {})):
            self.clear_pending((room_id, user_id))
