import asyncio
from collections.abc import Awaitable, Callable
from contextlib import contextmanager
from dataclasses import replace
from time import time

from anyio import CapacityLimiter, to_thread

from domains.games.domain import PlayerAction, TurnDeadline
from domains.rooms.application.mapper import RoomRestoreError
from domains.rooms.application.matchmaking import RoomMatchmakingService
from domains.rooms.application.presence import ChatMessage, Connection, Membership, RoomListener, RoomPresence, RoomWork
from domains.rooms.application.recovery_service import RoomRecoveryService
from domains.rooms.application.repository import RoomRecord, RoomWriteUncertain
from domains.rooms.application.service import ActionResult, RoomService
from domains.rooms.domain import errors
from domains.rooms.domain.chat import mask_profanity
from domains.rooms.domain.room import KEEP_PASSWORD, Room, RoomStatus


class RoomCoordinator:
    """객실 변경과 접속 기한 확인을 같은 잠금 안에서 처리한다."""

    def __init__(self, rooms: RoomService, presence: RoomPresence):
        self.rooms = rooms
        self.presence = presence
        self.recovery_service = RoomRecoveryService(rooms, presence)

    def _lock(self, room_id: str):
        self.rooms.require_no_transaction()
        return self.presence.lock(room_id)

    def recover(self):
        self.recovery_service.recover()

    def prepare_connection(self, key: Membership) -> Connection | None:
        with self._lock(key[0]):
            if self.presence.is_quarantined(key[0]):
                return None
            try:
                room = self.recovery_service.load_locked(key[0], require_room=True)
            except RoomRestoreError:
                self.presence.quarantine(key[0])
                return None
            if room is None or key[1] not in room.members or self.presence.expired(key):
                return None
            return self.presence.get(key)

    def process_work(self, room_id: str, work: RoomWork):
        self.rooms.require_no_transaction()
        if work.kind == "game":
            assert work.game_deadline is not None
            with self.presence.game_events.enter(room_id, time) as received_at:
                if received_at >= work.game_deadline:
                    self._run_work(room_id, work)
            return
        self._run_work(room_id, work)

    def _run_work(self, room_id: str, work: RoomWork):
        with self.presence.lock(room_id):
            if work not in (self.presence.schedule_locked(room_id) or ()):
                return

            try:
                self._run_work_locked(room_id, work)
            except RoomRestoreError:
                self.presence.quarantine(room_id)

    def _run_work_locked(self, room_id: str, work: RoomWork):
        if work.kind == "update":
            self.recovery_service.check_update_locked(room_id)
            return

        if work.kind == "game":
            assert work.match_id and work.game_deadline is not None
            event = TurnDeadline(work.match_id, work.game_deadline, time())
            try:
                self._apply_locked(room_id, event)
            except RoomWriteUncertain as exc:
                self.recovery_service.confirm_update_locked(room_id, exc)
            return

        assert work.user_id is not None
        key = room_id, work.user_id
        if work.kind == "expire":
            self._expire_locked(key)
        else:
            self.recovery_service.reconcile_membership_locked(key)

    @contextmanager
    def _membership_change(self, key: Membership, *, entering: bool, quick: bool = False):
        if self.presence.change_deferred(key):
            raise errors.RoomVersionConflictError()

        try:
            yield
        except RoomWriteUncertain as uncertain:
            self.recovery_service.confirm_membership_locked(key, uncertain, entering=entering, quick=quick)
        else:
            if entering:
                self.presence.expect(key)
                if quick:
                    self.presence.recovery.remember_quick_join(key)
            else:
                self.presence.forget(key)
            self.presence.notify(key[0])

    def _expire_finished_locked(self, room_id: str) -> bool:
        if self.presence.recovery.pending_update(room_id) or self.presence.recovery.has_pending_memberships(room_id):
            return False
        keys = [key for key in self.presence.due_in_room(room_id) if not self.presence.change_deferred(key)]
        if len(keys) < 2:
            return False

        try:
            if not self.rooms.expire_finished(room_id, [user for _, user in keys]):
                return False
        except RoomWriteUncertain:
            self.recovery_service.defer_departures_locked(keys)
            return True
        except Exception:
            for key in keys:
                self.presence.defer_expiry(key)
            raise

        for key in keys:
            self.presence.forget(key)
        self.presence.notify(room_id)
        return True

    def _expire_locked(self, key: Membership):
        if not self.presence.expired(key) or self.presence.change_deferred(key):
            return
        try:
            if self._expire_finished_locked(key[0]):
                return
            with self._membership_change(key, entering=False):
                self._left_locked(*key)
        except RoomRestoreError:
            self.presence.quarantine(key[0])
            return
        except (errors.NotInRoomError, errors.RoomNotFoundError):
            self.presence.forget(key)
        except RoomWriteUncertain:
            # 퇴장 결과 확인은 이미 예약됐다. 호출자의 요청은 참가자 확정 필요 여부로 판단한다.
            return
        except Exception:
            # HTTP와 객실 태스크가 잠금을 넘기기 전에 같은 재시도 시각을 보게 한다.
            self.presence.defer_expiry(key)
            raise

    def _unsettled(self, room_id: str) -> bool:
        return (
            self.presence.recovery.has_pending_memberships(room_id)
            or bool(self.presence.due_in_room(room_id))
        )

    @contextmanager
    def _active_room(self, room_id: str, *, expire: bool = True):
        with self._lock(room_id):
            if self.presence.is_quarantined(room_id):
                raise errors.RoomNotFoundError()
            try:
                self.recovery_service.load_locked(room_id, require_room=False)
                if expire:
                    for key in self.presence.due_in_room(room_id):
                        self._expire_locked(key)
                    if self.presence.is_quarantined(room_id):
                        raise errors.RoomNotFoundError()
                yield
            except RoomRestoreError as exc:
                self.presence.quarantine(room_id)
                raise errors.RoomNotFoundError() from exc

    def create(
        self, name: str, host_id: int, password: str | None, *, game_type: str | None = None,
    ) -> Room:
        room = self.rooms.new_room(name, host_id, password, game_type=game_type)
        with self._lock(room.id):
            with self._membership_change((room.id, host_id), entering=True):
                self.rooms.create(room)
        return room

    def join(self, room_id: str, user_id: int, password: str | None = None):
        with self._active_room(room_id):
            self._join_locked(room_id, user_id, password)

    def _join_locked(self, room_id: str, user_id: int, password: str | None, *, quick: bool = False):
        if self.presence.all_expired(room_id):
            raise errors.RoomVersionConflictError()
        with self._membership_change((room_id, user_id), entering=True, quick=quick):
            self.rooms.join(room_id, user_id, password)

    def _left_locked(self, room_id: str, user_id: int):
        room = self.rooms.leave(room_id, user_id)
        if room is not None:
            self.presence.schedule_game(room_id, room.session if room.members else None)

    def leave(self, room_id: str, user_id: int):
        with self._active_room(room_id, expire=False):
            with self._membership_change((room_id, user_id), entering=False):
                self._left_locked(room_id, user_id)

    def _update(self, room_id: str, user_id: int, change: Callable[[], ActionResult | None]) -> bool:
        with self._active_room(room_id):
            if self.presence.change_deferred((room_id, user_id)):
                raise errors.RoomVersionConflictError()
            try:
                changed = change()
            except RoomWriteUncertain as exc:
                self.recovery_service.confirm_update_locked(room_id, exc)
            else:
                if changed is ActionResult.IGNORED:
                    return False
                # 판 입력은 저장된 상태로 스냅샷을 교체하면서 이미 알렸다.
                if changed is None:
                    self.presence.notify(room_id)
            return True

    def send_chat(self, key: Membership, token: RoomListener, public_id: str, text: str) -> str:
        room_id, user_id = key
        with self._lock(room_id):
            connection = self.presence.get(key)
            if connection is None or token not in connection.sockets:
                raise errors.NotInRoomError()
            if self.presence.change_deferred(key) or self.presence.recovery.pending_update(room_id):
                raise errors.RoomVersionConflictError()

            cached = self.presence.snapshots.get(room_id)
            if cached is None:
                # 입퇴장 직후에는 다음 스냅샷이 만들어지기 전일 수 있다.
                try:
                    with self.rooms.transaction():
                        room = self.rooms.find_by_id(room_id)
                except RoomRestoreError as exc:
                    self.presence.quarantine(room_id)
                    raise errors.RoomNotFoundError() from exc
                if room is None:
                    raise errors.RoomNotFoundError()
                members, status = room.members, room.status
            else:
                members, status = cached.members, cached.detail.status
            if user_id not in members:
                raise errors.NotInRoomError()
            if status != RoomStatus.WAITING:
                raise errors.RoomNotWaitingError()
            if not connection.accept_chat(self.presence.clock()):
                return "RATE_LIMITED"

            message = ChatMessage(public_id, mask_profanity(text))
            self.presence.broadcast_chat(room_id, members, message)
            return "OK"

    def set_ready(self, room_id: str, user_id: int, ready: bool):
        self._update(room_id, user_id, lambda: self.rooms.set_ready(room_id, user_id, ready))

    def configure(
        self, room_id: str, user_id: int, name: str | None,
        *, password: str | None | KEEP_PASSWORD = KEEP_PASSWORD,
    ):
        self._update(
            room_id, user_id, lambda: self.rooms.configure(room_id, user_id, name, password=password),
        )

    def rematch(self, room_id: str, user_id: int, match_id: str):
        self._update(room_id, user_id, lambda: self.rooms.rematch(room_id, user_id, match_id))

    def start(self, room_id: str, user_id: int):
        def start_locked():
            if self._unsettled(room_id):
                raise errors.RoomVersionConflictError()
            room = self.rooms.start(room_id, user_id)
            self.presence.schedule_game(room_id, room.session)

        self._update(room_id, user_id, start_locked)

    def _apply_locked(self, room_id: str, action: PlayerAction | TurnDeadline) -> ActionResult:
        if self.presence.recovery.pending_update(room_id):
            raise errors.RoomVersionConflictError()
        room, result = self.rooms.apply_action(room_id, action)
        if result is ActionResult.APPLIED:
            self.presence.schedule_game(room_id, room.session)
            self.presence.notify(room_id)
        return result

    def _prepare_locked(self, room_id: str, event: PlayerAction):
        entry = self.presence.snapshots.get(room_id)
        if (entry is None or entry.room is None or entry.record is None or entry.record.match_id != event.match_id
                or entry.detail.status != RoomStatus.PLAYING or event.user_id not in entry.members
                or entry.session is None or event.key in entry.session.processed
                or self.presence.is_quarantined(room_id) or self._unsettled(room_id)
                or self.presence.change_deferred((room_id, event.user_id))
                or self.presence.recovery.pending_update(room_id)):
            return None
        try:
            prepared = self.rooms.prepare_saved_action(entry.record, entry.room, event)
        except (errors.RoomVersionConflictError, RoomRestoreError):
            # 오래된 스냅샷만 보고 요청을 거절하지 않는다.
            return None
        if prepared is None:
            return None
        room, updated = prepared
        return entry.record, room, updated

    def _finish_locked(self, room_id: str, room: Room, updated: RoomRecord, written: bool) -> bool:
        if not written:
            self.presence.snapshots.invalidate(room_id)
            return False
        self.presence.schedule_game(room_id, room.session)
        self.presence.notify(room_id, updated_game=room, record=replace(updated, version=updated.version + 1))
        return True

    def _try_saved_action(self, room_id: str, event: PlayerAction) -> bool:
        with self._lock(room_id):
            prepared = self._prepare_locked(room_id, event)
            if prepared is None:
                return False
            previous, room, updated = prepared
            try:
                with self.rooms.transaction():
                    written = self.rooms.repository.update_game(previous, updated)
            except RoomWriteUncertain as exc:
                self.recovery_service.confirm_update_locked(room_id, exc)
                return True
            return self._finish_locked(room_id, room, updated, written)

    def _reload_action(self, room_id: str, event: PlayerAction, check_active: Callable[[], None] | None):
        if check_active is not None:
            check_active()
        return self._update(room_id, event.user_id, lambda: self._apply_locked(room_id, event))

    def apply_action(
        self, room_id: str, action: PlayerAction | Callable[[float], PlayerAction],
        *, check_active: Callable[[], None] | None = None,
    ) -> bool:
        """HTTP 입력은 대기열 등록 시각으로 생성하고 이미 접수한 이벤트는 원래 시각을 유지한다."""
        self.rooms.require_no_transaction()
        with self.presence.game_events.enter(room_id, time) as received_at:
            event = action(received_at) if callable(action) else action
            return self._try_saved_action(room_id, event) or self._reload_action(room_id, event, check_active)

    async def apply_async_action(
        self, room_id: str, action: Callable[[float], PlayerAction], check_active: Callable[[], None],
        write: Callable[[RoomRecord, RoomRecord], Awaitable[bool]], recovery_limit: CapacityLimiter,
    ) -> bool:
        self.rooms.require_no_transaction()
        with self.presence.game_events.reserve(room_id, time) as (received_at, previous_event):
            if previous_event is not None:
                await asyncio.shield(asyncio.wrap_future(previous_event))
            event = action(received_at)
            lock = self._lock(room_id)
            if lock.acquire(blocking=False):
                try:
                    prepared = self._prepare_locked(room_id, event)
                    if prepared is not None:
                        previous, room, updated = prepared
                        try:
                            written = await write(previous, updated)
                        except asyncio.CancelledError:
                            self.recovery_service.defer_update_locked(room_id, previous.version)
                            raise
                        except RoomWriteUncertain as exc:
                            # 다른 작업이 객실 잠금을 기다리며 일반 풀을 모두 쓰더라도 복구할 수 있다.
                            await to_thread.run_sync(
                                self.recovery_service.confirm_update_locked, room_id, exc, limiter=recovery_limit,
                            )
                            return True
                        if self._finish_locked(room_id, room, updated, written):
                            return True
                finally:
                    lock.release()

            return await to_thread.run_sync(self._reload_action, room_id, event, check_active)

    def _try_candidate(self, room_id: str, user_id: int) -> bool:
        with self._active_room(room_id):
            if self._unsettled(room_id):
                return False
            self._join_locked(room_id, user_id, None, quick=True)
            return True

    def quick_join(self, user_id: int, *, game_type: str | None = None) -> str:
        matchmaking = RoomMatchmakingService(self.rooms, self.presence, self._try_candidate)
        return matchmaking.quick_join(user_id, game_type=game_type)
