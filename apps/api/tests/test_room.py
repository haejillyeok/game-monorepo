import pytest

from bootstrap.games import GAMES
from domains.rooms.domain import errors
from domains.rooms.domain.room import Room, RoomStatus


def test_private_room_checks_password_before_adding_guest():
    room = Room(" 별관 ", 10000000, password="달빛", game=GAMES.resolve())
    assert room.name == "별관"
    assert room.is_private
    for password in (None, "wrong"):
        with pytest.raises(errors.InvalidRoomPasswordError):
            room.join(10000001, password)
        assert room.members == (10000000,)

    room.join(10000001, "달빛")
    assert room.members == (10000000, 10000001)


def test_invalid_settings_leave_room_unchanged():
    with pytest.raises(errors.InvalidRoomNameError):
        Room(" ", 10000000, game=GAMES.resolve())

    room = Room("별관", 10000000, game=GAMES.resolve())
    with pytest.raises(errors.HostRequiredError):
        room.configure(10000002, "본관", password=None)
    with pytest.raises(errors.InvalidRoomPasswordError):
        room.configure(10000000, "본관", password=" ")
    assert room.name == "별관"
    assert not room.is_private

    room.configure(10000000, "본관", password="비밀")
    assert room.name == "본관"
    assert room.is_private
    room.configure(10000000, "본관", password=None)
    room.join(10000001)
    assert not room.is_private


def test_capacity_and_duplicate_join():
    room = Room("별관", 10000000, game=GAMES.resolve())
    for guest in (10000001, 10000002, 10000003):
        room.join(guest)
        room.set_ready(guest, True)
    with pytest.raises(errors.AlreadyJoinedError):
        room.join(10000001)
    with pytest.raises(errors.RoomFullError):
        room.join(10000004)
    assert room.members == (10000000, 10000001, 10000002, 10000003)
    room.start(10000000)


def test_only_host_can_start_with_at_least_one_guest_and_all_ready():
    room = Room("별관", 10000000, game=GAMES.resolve())
    with pytest.raises(errors.RoomNotReadyError):
        room.start(10000000)
    with pytest.raises(errors.GuestRequiredError):
        room.set_ready(10000000, True)
    with pytest.raises(errors.NotInRoomError):
        room.set_ready(10000001, True)

    room.join(10000001)
    room.join(10000002)
    room.set_ready(10000001, True)
    room.set_ready(10000002, True)
    room.set_ready(10000002, False)
    with pytest.raises(errors.RoomNotReadyError):
        room.start(10000000)
    assert room.status == RoomStatus.WAITING

    room.set_ready(10000002, True)
    with pytest.raises(errors.HostRequiredError):
        room.start(10000001)
    room.start(10000000)
    assert room.status == RoomStatus.PLAYING
    with pytest.raises(errors.RoomNotWaitingError):
        room.start(10000000)
    with pytest.raises(errors.RoomNotWaitingError):
        room.configure(10000000, "본관", password=None)
    with pytest.raises(errors.RoomNotWaitingError):
        room.set_ready(10000001, False)


def test_waiting_room_transfers_host_and_resets_returning_guest():
    room = Room("별관", 10000000, game=GAMES.resolve())
    for guest in (10000001, 10000002):
        room.join(guest)
        room.set_ready(guest, True)
    room.leave(10000000)
    assert room.host_id == 10000001
    assert room.ready_guests == {10000002}
    room.leave(10000002)
    room.join(10000002)
    assert not room.ready_guests
    room.leave(10000002)
    room.leave(10000001)
    assert room.status == RoomStatus.CLOSED
    assert room.host_id is None
    with pytest.raises(errors.RoomNotWaitingError):
        room.join(10000000)


def test_departure_during_game_prevents_reentry_and_finishes_at_one_human():
    room = Room("별관", 10000000, game=GAMES.resolve())
    for guest in (10000001, 10000002):
        room.join(guest)
        room.set_ready(guest, True)
    room.start(10000000)
    room.leave(10000000)
    assert room.host_id == 10000001
    assert room.status == RoomStatus.PLAYING
    for user in (10000000, 10000003):
        with pytest.raises(errors.RoomNotWaitingError):
            room.join(user)
    with pytest.raises(errors.NotInRoomError):
        room.leave(10000000)
    room.leave(10000002)
    assert room.status == RoomStatus.FINISHED
    assert room.members == (10000001,)
    with pytest.raises(errors.RoomNotWaitingError):
        room.join(10000002)
