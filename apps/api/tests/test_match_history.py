import json

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from bootstrap.rooms import get_room_service
from bootstrap.users import get_user_service
from domains.games.domain import TurnDeadline
from domains.rooms.domain.room import RoomStatus
from domains.word_chain.rules import SubmitWord


def start_match(db, count):
    users = get_user_service(db)
    rooms = get_room_service(db)
    host, *guests = [users.create_guest().id for _ in range(count)]
    room = rooms.new_room("여러 판", host, None)
    rooms.create(room)
    for guest in guests:
        rooms.join(room.id, guest)
        rooms.set_ready(room.id, guest, True)
    return rooms, rooms.start(room.id, host)


@pytest.mark.parametrize("started_at", [None, "2025-01-01 00:00:00"])
def test_departures_preserve_original_or_unknown_start_time(engine, started_at):
    with Session(engine) as db:
        rooms, room = start_match(db, 3)
        # 마이그레이션 당시 이미 진행 중이던 판은 시작 시각을 알 수 없다.
        with db.begin():
            db.execute(
                text("UPDATE rooms SET match_started_at = :started_at WHERE id = :room_id"),
                {"started_at": started_at, "room_id": room.id},
            )

        rooms.leave(room.id, room.members[2])
        rooms.leave(room.id, room.members[1])

        assert db.execute(text("SELECT id, started_at FROM game_matches")).one() == (
            room.session.match_id, started_at,
        )


def test_timeout_preserves_departed_score_and_shared_ranks_after_restart(engine):
    with Session(engine) as db:
        rooms, room = start_match(db, 4)
        match = room.session.match_id
        players = room.members
        roles = room.session.state.roles
        for turn, word in enumerate(("사과", "과자", "자동차")):
            action = SubmitWord(match, players[turn], room.session.state.next_deadline - 9, str(turn), turn, word)
            room, _ = rooms.apply_action(room.id, action)
        rooms.leave(room.id, players[0])
        assert db.scalar(text("SELECT count(*) FROM game_matches")) == 0

    with Session(engine) as db:
        rooms = get_room_service(db)
        room = rooms.find_by_id(room.id)
        while room.status == RoomStatus.PLAYING:
            due = room.session.state.next_deadline
            room, _ = rooms.apply_action(room.id, TurnDeadline(match, due, due))

        match_id, reason, results = db.execute(text("SELECT id, end_reason, results FROM game_matches")).one()
        assert (match_id, reason) == (match, "completed")
        assert json.loads(results) == [
            {"role": roles[0], "score": 10, "rank": None},
            {"role": roles[1], "score": -60, "rank": 1},
            {"role": roles[2], "score": -60, "rank": 1},
            {"role": roles[3], "score": -80, "rank": 3},
        ]


@pytest.mark.parametrize("engine", ["sqlite"], indirect=True)
def test_result_write_failure_rolls_back_departure_and_game_end(engine):
    with Session(engine) as db:
        rooms, room = start_match(db, 2)
        guest = room.members[1]
        with db.begin():
            db.execute(text("""
                CREATE TRIGGER reject_result BEFORE INSERT ON game_matches
                BEGIN SELECT RAISE(ABORT, 'result failure'); END
            """))
            with pytest.raises(IntegrityError, match="result failure"):
                rooms.leave(room.id, guest)
            restored = rooms.find_by_id(room.id)
            assert restored.status == RoomStatus.PLAYING
            assert restored.members == room.members
            assert db.scalar(text("SELECT count(*) FROM game_matches")) == 0
