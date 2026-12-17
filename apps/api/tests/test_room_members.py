from dataclasses import replace

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from bootstrap.games import GAMES
from bootstrap.rooms import get_room_service
from bootstrap.users import get_user_service
from domains.rooms.application.repository import RoomWriteUncertain
from domains.rooms.domain.room import Room


def test_member_failure_rolls_back_entire_write(engine):
    with Session(engine) as session:
        users = get_user_service(session)
        rooms = get_room_service(session)
        host, guest = [users.create_guest().id for _ in range(2)]
        room = Room("별관", host, game=GAMES.resolve())
        rooms.create(room)
        rooms.join(room.id, guest)
        before = rooms.repository.find_by_id(room.id)
        session.rollback()

        # 퇴장 처리 뒤 준비 목록을 읽는 마지막 문장에서 오류를 일으킨다.
        invalid = replace(before, members=f"[{host}]", ready_guests="invalid")
        error = OperationalError if engine.dialect.name == "sqlite" else RoomWriteUncertain
        with pytest.raises(error), session.begin():
            rooms.repository.update(invalid)
        assert rooms.repository.find_by_id(room.id) == before


def test_rejoining_moves_member_to_end_and_clears_readiness(engine):
    with Session(engine) as session:
        users = get_user_service(session)
        rooms = get_room_service(session)
        host, first, second = [users.create_guest().id for _ in range(3)]
        room = Room("별관", host, game=GAMES.resolve())
        rooms.create(room)
        rooms.join(room.id, first)
        rooms.join(room.id, second)
        rooms.set_ready(room.id, first, True)
        rooms.leave(room.id, first)
        rooms.join(room.id, first)
        rooms.leave(room.id, host)

        restored = rooms.find_by_id(room.id)
        assert restored.host_id == second
        assert restored.members == (second, first)
        assert not restored.ready_guests
        assert session.scalar(text("SELECT count(*) FROM room_members")) == 2


@pytest.mark.parametrize("engine", ["sqlite"], indirect=True)
def test_caught_batch_error_preserves_outer_transaction(engine):
    with Session(engine) as session:
        users = get_user_service(session)
        rooms = get_room_service(session)
        host, guest = [users.create_guest().id for _ in range(2)]
        room = Room("별관", host, game=GAMES.resolve())
        rooms.create(room)
        rooms.join(room.id, guest)

        with session.begin():
            before = rooms.repository.find_by_id(room.id)
            invalid = replace(before, members=f"[{host}]", ready_guests="invalid")
            with pytest.raises(OperationalError):
                rooms.repository.update(invalid)
            other = users.create_guest()

    with Session(engine) as session:
        assert get_room_service(session).repository.find_by_id(room.id) == before
        assert get_user_service(session).find_by_id(other.id) is not None
