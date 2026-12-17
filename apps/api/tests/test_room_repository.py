import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from bootstrap.games import GAMES
from bootstrap.rooms import get_room_service
from bootstrap.users import get_user_service
from domains.rooms.application.mapper import RoomRestoreError, room_record
from domains.rooms.domain.errors import (
    InvalidRoomPasswordError,
    RoomNotFoundError,
    RoomVersionConflictError,
)
from domains.rooms.domain.room import Room, RoomStatus
from domains.rooms.infrastructure.sql_repository import SQLRoomRepository
from storage.transaction import transaction


@pytest.fixture
def room_users(engine):
    with Session(engine) as session:
        users = get_user_service(session)
        for _ in range(3):
            users.create_guest()


def test_room_repository_leaves_commit_to_caller(engine, room_users):
    with Session(engine) as session:
        repository = SQLRoomRepository(session)
        record = room_record(Room("별관", 10000000, game=GAMES.resolve()), version=1)
        assert repository.insert(record)
        assert not repository.insert(record)
        assert repository.find_by_id(record.id) == record
        session.rollback()

        persisted = repository.find_by_id(record.id)
        assert (persisted is not None) == (engine.dialect.name == "cloudflare_d1")


def test_private_room_round_trip(engine, room_users):
    room = Room("별관", 10000000, "비밀번호", game=GAMES.resolve())
    room.join(10000001, "비밀번호")
    room.set_ready(10000001, True)
    with Session(engine) as session:
        service = get_room_service(session)
        assert service.find_by_id(room.id) is None
        service.create(room)
        assert "비밀번호" not in session.scalar(text("SELECT password_hash FROM rooms"))

    with Session(engine) as session:
        service = get_room_service(session)
        with pytest.raises(InvalidRoomPasswordError):
            service.join(room.id, 10000002, "wrong")
        assert not session.in_transaction()
        assert SQLRoomRepository(session).find_by_id(room.id).version == 1

        restored = service.find_by_id(room.id)
        assert restored.id == room.id
        assert restored.name == "별관"
        assert restored.members == (10000000, 10000001)
        assert restored.ready_guests == {10000001}
        service.join(room.id, 10000002, "비밀번호")
        service.leave(room.id, 10000002)
        service.start(room.id, 10000000)

        assert SQLRoomRepository(session).find_by_id(room.id).version == 4
        assert service.find_by_id(room.id).status == RoomStatus.PLAYING
        service.leave(room.id, 10000000)

        finished = service.find_by_id(room.id)
        assert finished.status == RoomStatus.FINISHED
        assert finished.host_id == 10000001


def test_stale_save_and_duplicate_create_cannot_overwrite(engine, room_users, monkeypatch):
    room = Room("별관", 10000000, game=GAMES.resolve())
    with Session(engine) as first, Session(engine) as second:
        service = get_room_service(first)
        other = get_room_service(second)
        service.create(room)

        update = other.repository.update

        def concurrent_update(record):
            service.join(room.id, 10000001)
            return update(record)

        monkeypatch.setattr(other.repository, "update", concurrent_update)
        with pytest.raises(RoomVersionConflictError):
            other.join(room.id, 10000002)

        assert not second.in_transaction()
        with pytest.raises(RoomVersionConflictError):
            other.create(room)
        assert SQLRoomRepository(first).find_by_id(room.id).version == 2
        assert service.find_by_id(room.id).members == (10000000, 10000001)


def test_last_departure_soft_deletes_room(engine, room_users):
    room = Room("별관", 10000000, game=GAMES.resolve())
    with Session(engine) as session:
        service = get_room_service(session)
        service.create(room)
        service.leave(room.id, 10000000)

        assert service.find_by_id(room.id) is None
        with pytest.raises(RoomNotFoundError):
            service.leave(room.id, 10000000)
        with pytest.raises(RoomVersionConflictError):
            service.create(room)
        assert session.scalar(text("SELECT deleted_at = updated_at FROM rooms"))


def test_invalid_stored_members_are_internal_error(engine, room_users):
    with Session(engine) as session:
        service = get_room_service(session)
        room = Room("별관", 10000000, game=GAMES.resolve())
        service.create(room)
        session.execute(text("DELETE FROM room_members"))
        assert SQLRoomRepository(session).find_by_id(room.id).members == "[]"
        with pytest.raises(RoomRestoreError):
            service.find_by_id(room.id)


def test_outer_transaction_owns_service_writes(engine):
    with Session(engine) as session:
        users = get_user_service(session)
        rooms = get_room_service(session)
        with pytest.raises(RuntimeError, match="cancel"):
            with session.begin():
                user = users.create_guest()
                room = Room("별관", user.id, game=GAMES.resolve())
                rooms.create(room)
                raise RuntimeError("cancel")

        persisted = engine.dialect.name == "cloudflare_d1"
        assert (users.find_by_id(user.id) is not None) == persisted
        assert (rooms.find_by_id(room.id) is not None) == persisted


def test_repeated_ready_does_not_write(engine, room_users):
    room = Room("별관", 10000000, game=GAMES.resolve())
    room.join(10000001)
    room.set_ready(10000001, True)
    with Session(engine) as session:
        service = get_room_service(session)
        service.create(room)
        service.set_ready(room.id, 10000001, True)
        assert SQLRoomRepository(session).find_by_id(room.id).version == 1


def test_nested_services_after_read_leave_commit_to_outer_scope(engine, room_users):
    with Session(engine) as session:
        rooms = get_room_service(session)
        users = get_user_service(session)
        room = Room("별관", 10000000, game=GAMES.resolve())
        rooms.create(room)
        assert rooms.find_by_id(room.id).name == "별관"

        with pytest.raises(InvalidRoomPasswordError):
            with transaction(session):
                users.create_guest()
                rooms.configure(room.id, 10000000, "새 객실", password=" ")

        assert not session.in_transaction()
        assert rooms.find_by_id(room.id).name == "별관"
        persisted = engine.dialect.name == "cloudflare_d1"
        assert (users.find_by_id(10000003) is not None) == persisted
        rooms.configure(room.id, 10000000, "새 객실", password=None)

    with Session(engine) as session:
        assert get_room_service(session).find_by_id(room.id).name == "새 객실"
