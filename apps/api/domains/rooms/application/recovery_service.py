from dataclasses import replace

from domains.rooms.application.mapper import RoomRestoreError, restore_room
from domains.rooms.application.presence import CONNECT_SECONDS, RoomPresence
from domains.rooms.application.recovery import Membership, PendingMembership, PendingUpdate
from domains.rooms.application.repository import RoomRecord, RoomWriteUncertain
from domains.rooms.application.service import RoomService
from domains.rooms.domain.room import Room

RECOVERY_PAGE = 100


class RoomRecoveryService:
    """서버 시작 시 객실을 복구하고 객실 잠금 안에서 저장 결과를 확인한다."""

    def __init__(self, rooms: RoomService, presence: RoomPresence):
        self.rooms = rooms
        self.presence = presence
        self.state = presence.recovery

    def recover(self):
        self.rooms.require_no_transaction()
        after_id = ""
        while True:
            with self.rooms.transaction():
                room_ids = self.rooms.repository.list_active_ids(after_id, RECOVERY_PAGE)

            for room_id in room_ids:
                # 목록을 읽은 뒤 시작, 제출, 퇴장이 먼저 저장됐을 수 있다.
                with self.presence.lock(room_id):
                    try:
                        self.load_locked(room_id, require_room=True)
                    except RoomRestoreError:
                        self.presence.quarantine(room_id)

            if len(room_ids) < RECOVERY_PAGE:
                return
            after_id = room_ids[-1]

    def load_locked(self, room_id: str, *, require_room: bool) -> Room | None:
        with self.rooms.transaction():
            if self.rooms.repository.missing_profiles([room_id]):
                raise RoomRestoreError()
            if not require_room and self.presence.tracked(room_id):
                return None
            room = self.rooms.find_by_id(room_id)
        if room is not None:
            self.presence.restore_room(room_id, room.members)
            self.presence.schedule_game(room_id, room.session)
        return room

    def defer_departures_locked(self, keys: list[Membership]):
        deadline = self.presence.clock() + CONNECT_SECONDS
        for key in keys:
            self.state.mark_pending(key, PendingMembership(False, deadline))

    def confirm_membership_locked(
        self, key: Membership, uncertain: RoomWriteUncertain, *, entering: bool, quick: bool,
    ):
        deadline = self.presence.clock() + CONNECT_SECONDS
        self.state.mark_pending(key, PendingMembership(entering, deadline, quick))
        try:
            confirmed = self.reconcile_membership_locked(key)
        except RoomRestoreError:
            raise
        except Exception as read_error:
            raise uncertain from read_error
        if not confirmed:
            raise uncertain

    def reconcile_membership_locked(self, key: Membership) -> bool:
        pending = self.state.pending_membership(key)
        if pending is None:
            return False

        with self.rooms.transaction():
            read_started = self.presence.clock()
            room = self.rooms.find_by_id(key[0])
        member = room is not None and key[1] in room.members
        if member != pending.entering and read_started < pending.deadline:
            # 첫 조회가 원격 커밋보다 빠를 수 있다.
            return False
        if member:
            self.presence.restore(key)
            self.state.clear_pending(
                key, remember=self.presence.awaiting_first_socket(key),
            )
        else:
            self.presence.forget(key)
        if room is not None:
            self.presence.schedule_game(room.id, room.session)
        if member == pending.entering:
            self.presence.notify(key[0])
            return True
        return False

    def confirm_update_locked(self, room_id: str, uncertain: RoomWriteUncertain):
        # 같은 버전의 다른 쓰기와 구분하려면 저장 내용도 일치해야 한다.
        record = uncertain.record
        expected = replace(record, version=record.version + 1)
        previous = self.state.pending_update(room_id)
        if previous and record.version > previous.version:
            self.presence.notify(room_id)

        self.defer_update_locked(room_id, record.version)
        if self.check_update_locked(room_id) != expected:
            raise uncertain

    def defer_update_locked(self, room_id: str, version: int):
        deadline = self.presence.clock() + CONNECT_SECONDS
        self.state.register_update(room_id, PendingUpdate(version, deadline))

    def check_update_locked(self, room_id: str) -> RoomRecord | None:
        pending = self.state.pending_update(room_id)
        if pending is None:
            return None

        with self.rooms.transaction():
            read_started = self.presence.clock()
            current = self.rooms.repository.find_by_id(room_id)
        if current is None or current.version > pending.version:
            room = restore_room(current, self.rooms.games) if current else None
            self.presence.schedule_game(room_id, room.session if room else None)
            self.state.clear_update(room_id)
            self.presence.notify(room_id)
        elif read_started >= pending.deadline:
            self.state.clear_update(room_id)
        return current
