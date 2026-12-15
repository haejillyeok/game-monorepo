import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from bootstrap.rooms import get_room_repository
from domains.rooms.domain.errors import InvalidRoomPasswordError, RoomVersionConflictError
from domains.rooms.domain.room import Room, RoomStatus
from domains.rooms.infrastructure.sql_repository import RoomRestoreError


def test_private_room_round_trip(engine):
    room = Room("별관", 10000000, "비밀번호")
    room.join(10000001, "비밀번호")
    room.set_ready(10000001, True)
    with Session(engine) as session:
        repo = get_room_repository(session)
        assert repo.find_by_id(room.id) is None
        assert repo.create(room).version == 1
        assert "비밀번호" not in session.scalar(text("SELECT password_hash FROM rooms"))

    with Session(engine) as session:
        repo = get_room_repository(session)
        current = repo.find_by_id(room.id)
        restored = current.room
        assert restored.id == room.id
        assert restored.name == "별관"
        assert restored.members == (10000000, 10000001)
        assert restored.ready_guests == {10000001}
        with pytest.raises(InvalidRoomPasswordError):
            restored.join(10000002, "wrong")
        restored.join(10000002, "비밀번호")
        restored.leave(10000002)
        restored.start(10000000)
        assert repo.save(current).version == 2
        playing = repo.find_by_id(room.id)
        assert playing.room.status == RoomStatus.PLAYING
        playing.room.leave(10000000)
        repo.save(playing)
        finished = repo.find_by_id(room.id)
        assert finished.room.status == RoomStatus.FINISHED
        assert finished.room.host_id == 10000001


def test_stale_save_and_duplicate_create_cannot_overwrite(engine):
    room = Room("별관", 10000000)
    with Session(engine) as first, Session(engine) as second:
        repo = get_room_repository(first)
        other = get_room_repository(second)
        current = repo.create(room)
        stale = other.find_by_id(room.id)
        current.room.join(10000001)
        repo.save(current)
        stale.room.join(10000002)
        with pytest.raises(RoomVersionConflictError):
            other.save(stale)
        with pytest.raises(RoomVersionConflictError):
            other.create(stale.room)
        saved = repo.find_by_id(room.id)
        assert saved.version == 2
        assert saved.room.members == (10000000, 10000001)


def test_last_departure_soft_deletes_room(engine):
    room = Room("별관", 10000000)
    with Session(engine) as session:
        repo = get_room_repository(session)
        current = repo.create(room)
        room.leave(10000000)
        closed = repo.save(current)
        assert repo.find_by_id(room.id) is None
        with pytest.raises(RoomVersionConflictError):
            repo.save(closed)
        with pytest.raises(RoomVersionConflictError):
            repo.create(room)
        assert session.scalar(text("SELECT deleted_at = updated_at FROM rooms"))


def test_invalid_stored_members_are_internal_error(engine):
    with Session(engine) as session:
        repo = get_room_repository(session)
        room = Room("별관", 10000000)
        repo.create(room)
        session.execute(text("UPDATE rooms SET members = '[]'"))
        with pytest.raises(RoomRestoreError):
            repo.find_by_id(room.id)
