import pytest
from sqlalchemy.orm import Session

from domains.rooms.domain.state import RoomState, StateConflict
from domains.rooms.infrastructure.sql_repository import SQLRoomRepository


def test_room_recovery_and_conflicts(engine):
    check_room_state(engine, "a")


def check_room_state(engine, room_id):
    with Session(engine) as session:
        repo = SQLRoomRepository(session)
        assert repo.find_by_id(room_id) is None
        with pytest.raises(StateConflict):
            repo.save(room_id, {}, expected_version=1)
        assert repo.save(room_id, {"players": ["민지"]}, expected_version=0) == 1
        with pytest.raises(StateConflict):
            repo.save(room_id, {}, expected_version=0)

    with Session(engine) as session:
        repo = SQLRoomRepository(session)
        first = repo.find_by_id(room_id)
        assert first == RoomState(room_id, 1, {"players": ["민지"]})
        assert repo.save(room_id, {"ready": True}, expected_version=first.version) == 2

    with Session(engine) as session:
        repo = SQLRoomRepository(session)
        with pytest.raises(StateConflict):
            repo.save(room_id, {}, expected_version=first.version)
        assert repo.find_by_id(room_id) == RoomState(room_id, 2, {"ready": True})
