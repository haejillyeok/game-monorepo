from contextlib import nullcontext
from unittest.mock import Mock

import pytest

from domains.rooms.application.matchmaking import RoomMatchmakingService
from domains.rooms.application.presence import RoomPresence
from domains.rooms.application.recovery import PendingMembership, PendingUpdate, RoomRecovery
from domains.rooms.application.recovery_service import RoomRecoveryService
from domains.rooms.application.repository import Candidate
from domains.rooms.domain.errors import RoomVersionConflictError


def test_recovery_does_not_expose_live_memberships_or_replace_pending_entry():
    wakes = []
    recovery = RoomRecovery(wakes.append)
    change = PendingMembership(True, 20, quick=True)
    key = "room", 1
    recovery.mark_pending(key, change)
    snapshot = recovery.pending_memberships("room")

    with pytest.raises(RoomVersionConflictError):
        recovery.mark_pending(key, PendingMembership(False, 40))
    assert recovery.pending_membership(key) == change
    recovery.clear_pending(key, remember=True)
    assert not recovery.has_pending_memberships("room")
    assert snapshot == ((1, change),)
    assert wakes == ["room", "room"]
    with recovery.quick_join(1) as confirmed:
        assert confirmed == "room"


def test_update_registration_and_completion_wake_only_affected_room():
    wakes = []
    recovery = RoomRecovery(wakes.append)
    update = PendingUpdate(2, 20)
    recovery.register_update("one", update)
    recovery.register_update("two", update)
    recovery.clear_update("one")
    recovery.clear_update("one")
    assert recovery.pending_update("two") == update
    assert recovery.pending_update("one") is None
    assert wakes == ["one", "two", "one"]


def test_recovery_service_keeps_unconfirmed_update_until_read_after_deadline():
    now = 19
    presence = RoomPresence(lambda: now)
    rooms = Mock()
    rooms.transaction = nullcontext
    rooms.repository.find_by_id.return_value.version = 3
    recovery = RoomRecoveryService(rooms, presence)
    update = PendingUpdate(3, 20)

    with presence.lock("room"):
        presence.recovery.register_update("room", update)
        recovery.check_update_locked("room")
        assert presence.recovery.pending_update("room") == update
        now = 20
        recovery.check_update_locked("room")
        assert presence.recovery.pending_update("room") is None


def test_matchmaking_retries_conflict_then_continues_in_candidate_order():
    rooms = Mock()
    rooms.transaction = nullcontext
    rooms.repository.candidates.return_value = [
        Candidate("one", "2026-01-01", 1), Candidate("two", "2026-01-01", 2),
    ]
    attempted = []

    def try_candidate(room_id, user_id):
        attempted.append((room_id, user_id))
        if len(attempted) == 1:
            raise RoomVersionConflictError()
        return room_id == "two"

    service = RoomMatchmakingService(rooms, RoomPresence(), try_candidate)
    assert service.quick_join(7) == "two"
    assert attempted == [("one", 7), ("one", 7), ("two", 7)]


def test_matchmaking_reuses_confirmed_result_without_candidate_query():
    rooms = Mock()
    presence = RoomPresence(lambda: 10)
    key = "room", 7
    with presence.lock("room"):
        presence.recovery.mark_pending(key, PendingMembership(True, 20, quick=True))
        presence.restore(key)
        presence.recovery.clear_pending(key, remember=True)

    rooms.transaction = nullcontext
    rooms.games.resolve.return_value.game_type = "word_chain"
    rooms.find_by_id.return_value.game_type = "word_chain"
    rooms.find_by_id.return_value.members = (7,)
    attempt = Mock()
    service = RoomMatchmakingService(rooms, presence, attempt)
    assert service.quick_join(7) == "room"
    rooms.repository.candidates.assert_not_called()
    attempt.assert_not_called()
