import json
from dataclasses import dataclass, replace
from functools import partial

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from bootstrap.games import GAMES
from bootstrap.users import get_user_service
from domains.games.domain import (
    GameEvent, GamePolicy, GameRestoreError, GameSession, GameStateValidationError, PlayerAction, PlayerLeft,
)
from domains.games.registry import GameRegistry
from domains.rooms.application.coordinator import RoomCoordinator
from domains.rooms.application.mapper import RoomRestoreError, restore_room, room_record
from domains.rooms.application.presence import RoomPresence
from domains.rooms.application.query import RoomQueryService
from domains.rooms.application.service import RoomService
from domains.rooms.domain.errors import NotInRoomError, RoomFullError, RoomNotReadyError
from domains.rooms.domain.room import Room, RoomStatus
from domains.rooms.infrastructure.sql_repository import SQLRoomRepository
from domains.word_chain.rules import WordChainRules
from storage.transaction import transaction


@dataclass(frozen=True)
class ExampleState:
    departures: int = 0
    finished: bool = False
    next_deadline: float | None = None

    def apply(self, event: GameEvent):
        if isinstance(event, PlayerAction):
            return replace(self, finished=True)
        assert isinstance(event, PlayerLeft)
        return replace(self, departures=self.departures + 1)

    def dump(self):
        return {"departures": self.departures, "finished": self.finished}

    def view(self, user_id: int):
        return {"viewer": user_id}


class ExampleRules:
    game_type = "example"
    policy = GamePolicy(min_players=1, max_players=2, require_ready=False)

    def start(self, members):
        return ExampleState()

    def restore(self, members, data):
        return ExampleState(departures=data["departures"], finished=data["finished"])


def test_registry_rejects_ambiguous_and_unknown_games():
    with pytest.raises(ValueError):
        GameRegistry(WordChainRules(), WordChainRules())
    with pytest.raises(ValueError):
        GAMES.resolve("unknown")
    with pytest.raises(ValueError):
        GamePolicy(min_players=3, max_players=2, require_ready=True)


def test_policies_can_vary_without_changing_room():
    default = Room("기본", 1, game=GAMES.resolve())
    with pytest.raises(RoomNotReadyError, match="손님이 한 명 이상"):
        default.start(1)
    assert default.session is None

    solo = Room("혼자", 1, game=ExampleRules())
    solo.start(1)
    assert solo.status == RoomStatus.PLAYING
    assert solo.session.state.next_deadline is None
    assert solo.session.state.view(1) == {"viewer": 1}

    room = Room("둘", 1, game=ExampleRules())
    room.join(2)
    with pytest.raises(RoomFullError):
        room.join(3)
    room.start(1)
    room.leave(1)
    assert room.host_id == 2
    assert room.status == RoomStatus.PLAYING
    assert room.session.state.departures == 1


def test_session_ignores_previous_match_and_late_events():
    game = GAMES.resolve()
    first = GameSession.start(game, (1, 2))
    second = GameSession.start(game, (1, 2))
    assert first.match_id != second.match_id
    assert second.apply(PlayerLeft(first.match_id, 2, (1,))) is second
    finished = second.apply(PlayerLeft(second.match_id, 2, (1,)))
    assert finished.state.finished
    assert finished.apply(PlayerAction(second.match_id, 1, 1, "late")) is finished


@pytest.mark.parametrize("fields", [
    {"game_type": "unknown"}, {"match_id": None}, {"match_id": " "},
    {"game_state": None}, {"game_state": "[]"}, {"game_state": "{"},
    {"game_state": '{"finished":true}'}, {"game_state": '{"finished":0}'},
    {"status": "waiting"}, {"status": "finished"},
])
def test_unknown_game_and_corrupt_session_fail_restore(fields):
    room = Room("객실", 1, game=GAMES.resolve())
    room.join(2)
    room.set_ready(2, True)
    room.start(1)
    record = room_record(room, 1)
    with pytest.raises(RoomRestoreError):
        restore_room(replace(record, **fields), GAMES)


def test_registry_drives_matching_storage_and_restart(engine):
    games = GameRegistry(GAMES.resolve(), ExampleRules())
    with Session(engine) as db:
        users = get_user_service(db)
        host, guest, other = [users.create_guest().id for _ in range(3)]
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), games)
        presence = RoomPresence()
        coordinator = RoomCoordinator(rooms, presence)
        alternate = coordinator.create("다른 게임", host, None, game_type="example")
        default = coordinator.create("기본 게임", host, None)
        assert coordinator.quick_join(guest) == default.id
        assert coordinator.quick_join(other, game_type="example") == alternate.id

        query = RoomQueryService(rooms, users, presence)
        assert [r.id for r in query.search(host, "", 10, 0)] == [default.id]
        assert [r.id for r in query.search(host, "", 10, 0, game_type="example")] == [alternate.id]
        db.rollback()
        coordinator.start(alternate.id, host)
        match_id = rooms.find_by_id(alternate.id).session.match_id
        db.rollback()
        coordinator.leave(alternate.id, other)
        coordinator.set_ready(default.id, guest, True)
        coordinator.start(default.id, host)
        coordinator.leave(default.id, guest)

    with Session(engine) as db:
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), games)
        restarted = RoomPresence()
        RoomCoordinator(rooms, restarted).recover()
        assert restarted.tracked(alternate.id)
        recovered = rooms.find_by_id(alternate.id)
        assert recovered.status == RoomStatus.PLAYING
        assert recovered.session.match_id == match_id
        assert recovered.session.state == ExampleState(departures=1)
        assert rooms.find_by_id(default.id).status == RoomStatus.FINISHED

    with Session(engine) as db:
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), GAMES)
        restarted = RoomPresence()
        RoomCoordinator(rooms, restarted).recover()
        assert restarted.is_quarantined(alternate.id)
        assert not restarted.is_quarantined(default.id)


def test_unknown_game_never_starts_or_falls_back(engine):
    with Session(engine) as db:
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), GAMES)
        host = get_user_service(db).create_guest().id
        coordinator = RoomCoordinator(rooms, RoomPresence())
        with pytest.raises(ValueError):
            coordinator.create("없음", host, None, game_type="unknown")
        room = coordinator.create("기본", host, None)
        with db.begin():
            db.execute(text("UPDATE rooms SET game_type = 'unknown'"))
        with pytest.raises(RoomRestoreError):
            rooms.start(room.id, host)
        assert rooms.repository.find_by_id(room.id).match_id is None


def test_only_current_match_member_action_is_committed_and_announced(engine):
    with Session(engine) as db:
        games = GameRegistry(ExampleRules())
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), games)
        host = get_user_service(db).create_guest().id
        presence = RoomPresence()
        coordinator = RoomCoordinator(rooms, presence)
        room = coordinator.create("테스트", host, None)
        coordinator.start(room.id, host)
        match_id = rooms.find_by_id(room.id).session.match_id
        db.rollback()
        notifications = []
        presence.attach((room.id, host), lambda: notifications.append(room.id))

        coordinator.apply_action(room.id, PlayerAction("old", host, 1, "stale"))
        with pytest.raises(NotInRoomError):
            coordinator.apply_action(room.id, PlayerAction(match_id, host + 1, 2, "outsider"))
        assert not notifications

        action = PlayerAction(match_id, host, 3, "finish")
        coordinator.apply_action(room.id, action)
        coordinator.apply_action(room.id, action)
        assert notifications == [room.id]
        assert rooms.find_by_id(room.id).status == RoomStatus.FINISHED
        assert rooms.repository.find_by_id(room.id).version == 3


def test_unregistered_implementation_cannot_impersonate_registered_game(engine):
    class ShadowRules(ExampleRules):
        game_type = "word_chain"

    with Session(engine) as db:
        host = get_user_service(db).create_guest().id
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), GAMES)
        room = Room("잘못된 구현", host, game=ShadowRules())
        room.start(host)
        with pytest.raises(ValueError):
            rooms.create(room)
        assert rooms.repository.find_by_id(room.id) is None


def test_bad_game_data_does_not_abort_other_room_recovery(engine):
    with Session(engine) as db:
        host = get_user_service(db).create_guest().id
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), GameRegistry(ExampleRules()))
        created = [rooms.new_room("복구", host, None) for _ in range(2)]
        for room in created:
            room.start(host)
            rooms.create(room)
        first, second = sorted(room.id for room in created)
        with db.begin():
            db.execute(text("UPDATE rooms SET game_state = '{}' WHERE id = :id"), {"id": first})
        presence = RoomPresence()
        RoomCoordinator(rooms, presence).recover()
        assert presence.is_quarantined(first)
        assert presence.tracked(second)


def test_delayed_action_from_departed_member_is_ignored_after_finish():
    room = Room("끝", 1, game=GAMES.resolve())
    room.join(2)
    room.set_ready(2, True)
    room.start(1)
    delayed = PlayerAction(room.session.match_id, 2, 10, "late")
    room.leave(2)
    assert room.status == RoomStatus.FINISHED
    assert not room.apply_action(delayed)


@pytest.mark.parametrize("request_id", ["", "   ", "x" * 129])
def test_invalid_request_id_is_rejected(request_id):
    with pytest.raises(ValueError):
        PlayerAction("match", 1, 10, request_id)


def test_mutable_state_and_mutable_nested_values_are_rejected():
    @dataclass
    class Mutable:
        finished: bool = False

    @dataclass(frozen=True)
    class Nested:
        history: tuple

    for state in (Mutable(), Nested(([],)), Nested(({"key": "secret"},))):
        with pytest.raises(TypeError, match="불변"):
            GameSession("test", "match", state)


def test_immutable_state_contract_rejects_bad_transition():
    @dataclass(frozen=True)
    class Broken(ExampleState):
        def apply(self, event):
            return {"score": 10}

    session = GameSession("test", "match", Broken())
    with pytest.raises(TypeError, match="불변"):
        session.apply(PlayerAction("match", 1, 10, "submit"))
    assert not session.processed


def test_programming_error_is_not_treated_as_invalid_saved_data():
    class Broken(ExampleRules):
        def restore(self, members, data):
            return {}["programming_error"]

    games = GameRegistry(Broken())
    room = Room("객실", 1, game=games.resolve())
    room.start(1)
    with pytest.raises(KeyError, match="programming_error"):
        restore_room(room_record(room, 1), games)


@dataclass(frozen=True)
class CounterState:
    count: int = 0
    finished: bool = False
    next_deadline: float | None = None

    def apply(self, event):
        return replace(self, count=self.count + 1)

    def dump(self):
        return {"count": self.count, "hidden": "private-data"}

    def view(self, user_id):
        return {"count": self.count, "seat": "east" if user_id == 10000000 else "west"}


class CounterRules(ExampleRules):
    game_type = "counter"

    def start(self, members):
        return CounterState()

    def restore(self, members, data):
        return CounterState(count=data["count"])


def test_same_request_is_applied_once_per_player_across_recovery(engine):
    games = GameRegistry(CounterRules())
    with Session(engine) as db:
        users = get_user_service(db)
        host, guest = [users.create_guest().id for _ in range(2)]
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), games)
        coordinator = RoomCoordinator(rooms, RoomPresence())
        room = coordinator.create("세기", host, None)
        coordinator.join(room.id, guest)
        coordinator.start(room.id, host)
        session = rooms.find_by_id(room.id).session
        db.rollback()
        action = PlayerAction(session.match_id, host, 1, "same")
        coordinator.apply_action(room.id, action)
        assert session.state.count == 0
        assert rooms.repository.find_by_id(room.id).version == 4

    with Session(engine) as db:
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), games)
        presence = RoomPresence()
        coordinator = RoomCoordinator(rooms, presence)
        coordinator.recover()
        notices = []
        presence.attach((room.id, host), lambda: notices.append(1))
        coordinator.apply_action(room.id, replace(action, received_at=2))
        assert not notices
        coordinator.apply_action(room.id, replace(action, user_id=guest))
        coordinator.apply_action(room.id, replace(action, request_id="next"))
        assert len(notices) == 2
        assert rooms.find_by_id(room.id).session.state.count == 3
        assert rooms.repository.find_by_id(room.id).version == 6


@pytest.mark.parametrize("processed", [None, {}, [["action", 0, "id"]], [["action", True, "id"]], [["action", 2, ""]], [["id"]]])
def test_corrupt_request_history_is_rejected(processed):
    with pytest.raises(GameRestoreError):
        GameSession.restore(CounterRules(), "id", (1,), {
            "session_version": 1, "state": {"count": 2}, "processed": processed,
        })


def test_legacy_game_state_can_still_be_read():
    session = GameSession.restore(GAMES.resolve(), "legacy:r", (1, 2), {"finished": False})
    assert not session.processed
    assert not session.state.finished


def test_snapshot_cache_returns_detached_views(engine):
    with Session(engine) as db:
        users = get_user_service(db)
        host = users.create_guest().id
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), GameRegistry(CounterRules()))
        presence = RoomPresence()
        coordinator = RoomCoordinator(rooms, presence)
        room = coordinator.create("공개 정보", host, None)
        coordinator.start(room.id, host)
        key = room.id, host
        def token():
            pass

        presence.attach(key, token)
        query = RoomQueryService(rooms, users, presence)
        for _ in range(2):
            snapshot = query.snapshot(key, token)
            assert snapshot.game.state["seat"] == "east"
            snapshot.game.state["seat"] = "changed"
        presence.forget(key)
        with pytest.raises(NotInRoomError):
            query.snapshot(key, token)


def test_departure_and_player_request_have_separate_idempotency_keys():
    rules = CounterRules()
    game = GameSession.start(rules, (1, 2))
    game = game.apply(PlayerAction(game.match_id, 2, 10, "leave"))
    departure = PlayerLeft(game.match_id, 2, (1,))
    game = game.apply(departure)
    restored = GameSession.restore(rules, game.match_id, (1,), game.dump())
    assert restored.apply(departure) is restored
    assert restored.state.count == 2


@pytest.mark.parametrize("corruption", ["departed_member", "mutable_value"])
def test_recovery_isolates_invalid_session_and_continues(engine, corruption):
    games = GAMES if corruption == "departed_member" else GameRegistry(CounterRules())
    with Session(engine) as db:
        users = get_user_service(db)
        host, guest = [users.create_guest().id for _ in range(2)]
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), games)
        first, second = sorted([rooms.new_room("객실", host, None) for _ in range(2)], key=lambda r: r.id)
        for room in (first, second):
            room.join(guest)
            room.set_ready(guest, True)
            room.start(host)
            rooms.create(room)
        payload = first.session.dump()
        if corruption == "departed_member":
            payload["processed"] = [["departure", guest, "leave"]]
        else:
            payload["state"]["count"] = []
        with db.begin():
            db.execute(text("UPDATE rooms SET game_state=:state WHERE id=:room"),
                       {"state": json.dumps(payload), "room": first.id})

        presence = RoomPresence()
        RoomCoordinator(rooms, presence).recover()
        assert presence.is_quarantined(first.id)
        assert presence.tracked(second.id)
        with pytest.raises(RoomRestoreError):
            rooms.leave(first.id, guest)
        assert rooms.repository.find_by_id(first.id).version == 1


def test_snapshot_computes_only_requesting_member_and_isolates_failure(engine, monkeypatch):
    calls = []
    with Session(engine) as db:
        users = get_user_service(db)
        host, guest = [users.create_guest().id for _ in range(2)]
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), GameRegistry(CounterRules()))
        presence = RoomPresence()
        coordinator = RoomCoordinator(rooms, presence)
        room = coordinator.create("객실", host, None)
        coordinator.join(room.id, guest)
        coordinator.start(room.id, host)
        query = RoomQueryService(rooms, users, presence)

        def token():
            pass

        def project(state, user_id):
            calls.append(user_id)
            if user_id == guest:
                raise ValueError("손님 공개 정보 생성 실패")
            return {"count": state.count}

        presence.attach((room.id, host), token)
        presence.attach((room.id, guest), token)
        monkeypatch.setattr(CounterState, "view", project)
        first = query.snapshot((room.id, host), token)
        assert calls == [host]
        with pytest.raises(ValueError, match="손님"):
            query.snapshot((room.id, guest), token)
        assert query.snapshot((room.id, host), token) == first
        assert calls == [host, guest]
        assert not presence.is_quarantined(room.id)


@pytest.mark.parametrize("history", [
    [["unknown", 2, "submit"]],
    [["departure", 2, "invalid"]],
    [["action", 1, "submit"], ["action", 1, "submit"]],
])
def test_event_history_rejects_unknown_invalid_and_duplicate_keys(history):
    with pytest.raises(GameRestoreError):
        GameSession.restore(CounterRules(), "match", (1,), {
            "session_version": 1, "state": {"count": 0}, "processed": history,
        })


def test_runtime_transition_cannot_persist_an_unrestorable_state(engine):
    @dataclass(frozen=True)
    class InvalidAfterAction(CounterState):
        def dump(self):
            return {"count": [] if self.count else 0}

    class InvalidRules(CounterRules):
        def start(self, members):
            return InvalidAfterAction()

        def restore(self, members, data):
            return InvalidAfterAction(count=data["count"])

    with Session(engine) as db:
        host = get_user_service(db).create_guest().id
        rooms = RoomService(SQLRoomRepository(db), partial(transaction, db), GameRegistry(InvalidRules()))
        presence = RoomPresence()
        coordinator = RoomCoordinator(rooms, presence)
        room = coordinator.create("검사", host, None)
        coordinator.start(room.id, host)
        before = rooms.repository.find_by_id(room.id)
        db.rollback()
        with pytest.raises(GameStateValidationError):
            coordinator.apply_action(room.id, PlayerAction(before.match_id, host, 1, "submit"))
        assert rooms.repository.find_by_id(room.id) == before
        assert not presence.is_quarantined(room.id)


def test_ordinary_type_error_during_restore_remains_a_programming_error():
    class Broken(CounterRules):
        def restore(self, members, data):
            raise TypeError("implementation error")

    with pytest.raises(TypeError, match="implementation error"):
        GameSession.restore(Broken(), "match", (1,), {"count": 1})
