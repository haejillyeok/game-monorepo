from contextlib import contextmanager
from dataclasses import replace

from domains.rooms.application.mapper import RoomRestoreError, restore_room
from domains.rooms.application.presence import (
    CONNECT_SECONDS, Listener, Membership, PendingMembership, PendingUpdate, RoomPresence,
)
from domains.rooms.application.repository import RoomWriteUncertain
from domains.rooms.application.service import RoomService
from domains.rooms.domain import errors
from domains.rooms.domain.room import KEEP_PASSWORD, Room

CANDIDATE_PAGE = 20
RECOVERY_PAGE = 100


class RoomCoordinator:
    """객실 변경과 접속 기한 확인을 같은 잠금 안에서 처리한다."""

    def __init__(self, rooms: RoomService, presence: RoomPresence):
        self.rooms = rooms
        self.presence = presence

    def _lock(self, room_id: str):
        self.rooms.require_no_transaction()
        return self.presence.lock(room_id)

    def recover(self):
        self.rooms.require_no_transaction()
        after_id = ""
        while True:
            with self.rooms.transaction():
                records = self.rooms.repository.list_active(after_id, RECOVERY_PAGE)
                if not records:
                    return
                missing = self.rooms.repository.missing_profiles([record.id for record in records])
            for record in records:
                try:
                    if record.id in missing:
                        raise RoomRestoreError()
                    room = restore_room(record, self.rooms.games)
                except RoomRestoreError:
                    with self._lock(record.id):
                        self.presence.quarantine(record.id)
                    continue

                with self._lock(room.id):
                    self.presence.quarantined.discard(room.id)
                    for member in room.members:
                        self.presence.restore((room.id, member))
            if len(records) < RECOVERY_PAGE:
                return
            after_id = records[-1].id

    def _load_locked(self, room_id: str, *, require_room: bool) -> Room | None:
        with self.rooms.transaction():
            if self.rooms.repository.missing_profiles([room_id]):
                raise RoomRestoreError()
            if not require_room and self.presence.tracked(room_id):
                return None
            room = self.rooms.find_by_id(room_id)
        if room is not None:
            for user_id in room.members:
                self.presence.restore((room_id, user_id))
        return room

    def attach(self, key: Membership, token: Listener) -> bool:
        with self._lock(key[0]):
            if key[0] in self.presence.quarantined:
                return False
            try:
                room = self._load_locked(key[0], require_room=True)
            except RoomRestoreError:
                self.presence.quarantine(key[0])
                return False
            if room is None or key[1] not in room.members or self.presence.expired(key):
                return False
            self.presence.attach(key, token)
            return True

    def _reconcile_locked(self, key: Membership) -> bool:
        with self.rooms.transaction():
            room = self.rooms.find_by_id(key[0])
        pending = self.presence.pending[key]
        member = room is not None and key[1] in room.members
        if member != pending.entering and self.presence.clock() < pending.deadline:
            # 첫 조회가 원격 커밋보다 빠를 수 있다.
            return False
        if member:
            self.presence.restore(key)
            self.presence.pending.pop(key, None)
        else:
            self.presence.forget(key)
        if member == pending.entering:
            self.presence.notify(key[0])
            return True
        return False

    def reconcile(self, key: Membership):
        with self._lock(key[0]):
            if key not in self.presence.pending:
                return
            try:
                self._reconcile_locked(key)
            except RoomRestoreError:
                self.presence.quarantine(key[0])

    @contextmanager
    def _membership_change(self, key: Membership, *, entering: bool):
        try:
            yield
        except RoomWriteUncertain:
            # 재조회까지 실패하면 다음 만료 검사에서 원래 기한으로 다시 확인한다.
            deadline = self.presence.clock() + CONNECT_SECONDS
            self.presence.pending[key] = PendingMembership(entering, deadline)
            if not self._reconcile_locked(key):
                raise
        else:
            if entering:
                self.presence.pending.pop(key, None)
                self.presence.expect(key)
            else:
                self.presence.forget(key)
            self.presence.notify(key[0])

    def _expire_locked(self, key: Membership):
        if not self.presence.expired(key):
            return
        try:
            with self._membership_change(key, entering=False):
                self.rooms.leave(*key)
        except RoomRestoreError:
            self.presence.quarantine(key[0])
            return
        except (errors.NotInRoomError, errors.RoomNotFoundError):
            self.presence.forget(key)

    def expire(self, key: Membership):
        with self._lock(key[0]):
            self._expire_locked(key)

    @contextmanager
    def _active_room(self, room_id: str, *, expire: bool = True):
        with self._lock(room_id):
            if room_id in self.presence.quarantined:
                raise errors.RoomNotFoundError()
            try:
                self._load_locked(room_id, require_room=False)
                if expire:
                    for key in self.presence.due_in_room(room_id):
                        self._expire_locked(key)
                yield
            except RoomRestoreError as exc:
                self.presence.quarantine(room_id)
                raise errors.RoomNotFoundError() from exc

    def create(self, name: str, host_id: int, password: str | None) -> Room:
        room = self.rooms.new_room(name, host_id, password)
        with self._lock(room.id):
            with self._membership_change((room.id, host_id), entering=True):
                self.rooms.create(room)
        return room

    def join(self, room_id: str, user_id: int, password: str | None = None):
        with self._active_room(room_id):
            with self._membership_change((room_id, user_id), entering=True):
                self.rooms.join(room_id, user_id, password)

    def leave(self, room_id: str, user_id: int):
        with self._active_room(room_id, expire=False):
            with self._membership_change((room_id, user_id), entering=False):
                self.rooms.leave(room_id, user_id)

    def _check_update_locked(self, room_id: str):
        pending = self.presence.pending_updates[room_id]
        with self.rooms.transaction():
            current = self.rooms.repository.find_by_id(room_id)
        if current is None or current.version > pending.version:
            self.presence.pending_updates.pop(room_id)
            self.presence.notify(room_id)
        elif self.presence.clock() >= pending.deadline:
            self.presence.pending_updates.pop(room_id)
        return current

    def reconcile_update(self, room_id: str):
        with self._lock(room_id):
            if room_id in self.presence.pending_updates:
                self._check_update_locked(room_id)

    @contextmanager
    def _update(self, room_id: str):
        with self._active_room(room_id):
            try:
                yield
            except RoomWriteUncertain as exc:
                # 같은 버전의 다른 쓰기와 구분하려면 저장 내용도 일치해야 한다.
                expected = replace(exc.record, version=exc.record.version + 1)
                previous = self.presence.pending_updates.get(room_id)
                if previous and exc.record.version > previous.version:
                    self.presence.notify(room_id)
                self.presence.pending_updates[room_id] = PendingUpdate(
                    exc.record.version, self.presence.clock() + CONNECT_SECONDS,
                )
                if self._check_update_locked(room_id) != expected:
                    raise
            else:
                self.presence.notify(room_id)

    def set_ready(self, room_id: str, user_id: int, ready: bool):
        with self._update(room_id):
            self.rooms.set_ready(room_id, user_id, ready)

    def configure(
        self, room_id: str, user_id: int, name: str | None,
        *, password: str | None | KEEP_PASSWORD = KEEP_PASSWORD,
    ):
        with self._update(room_id):
            self.rooms.configure(room_id, user_id, name, password=password)

    def start(self, room_id: str, user_id: int):
        with self._update(room_id):
            self.rooms.start(room_id, user_id)

    def _join_candidate(self, room_id: str, user_id: int):
        try:
            self.join(room_id, user_id)
        except errors.RoomVersionConflictError:
            self.join(room_id, user_id)

    def quick_join(self, user_id: int) -> str:
        self.rooms.require_no_transaction()
        game = self.rooms.games.resolve()
        after = None
        expiring = {room_id for room_id, _ in self.presence.due()}
        while True:
            with self.rooms.transaction():
                candidates = self.rooms.repository.candidates(
                    user_id, CANDIDATE_PAGE, after, self.presence.quarantined.copy(), expiring,
                    game.game_type, game.policy.max_players,
                )
            for candidate in candidates:
                room_id = candidate.id
                try:
                    self._join_candidate(room_id, user_id)
                except (
                    errors.RoomNotFoundError, errors.RoomFullError, errors.RoomNotWaitingError,
                    errors.InvalidRoomPasswordError, errors.AlreadyJoinedError,
                ):
                    continue
                return room_id
            if len(candidates) < CANDIDATE_PAGE:
                raise errors.RoomUnavailableError()
            after = candidates[-1]
