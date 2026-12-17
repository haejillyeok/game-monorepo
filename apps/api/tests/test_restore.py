from dataclasses import replace
from typing import cast

import pytest

from bootstrap.games import GAMES
from domains.rooms.application.mapper import RoomRestoreError, restore_room, room_record
from domains.rooms.domain.room import Room
from domains.users.application.repository import UserRecord
from domains.users.application.service import UserRestoreError, restore_user


def test_invalid_record_types_are_restore_errors():
    record = room_record(Room("별관", 10000000, game=GAMES.resolve()), version=1)
    with pytest.raises(RoomRestoreError):
        restore_room(replace(record, password_hash=cast(str, b"invalid")), GAMES)
    with pytest.raises(UserRestoreError):
        restore_user(UserRecord(10000000, cast(str, b"invalid"), "ABC123"))


@pytest.mark.parametrize("error", [AttributeError, TypeError])
def test_unexpected_restore_errors_propagate(monkeypatch, error):
    def broken_restore(*args, **kwargs):
        raise error("unexpected")

    record = room_record(Room("별관", 10000000, game=GAMES.resolve()), version=1)
    monkeypatch.setattr(Room, "restore", broken_restore)
    monkeypatch.setattr("domains.users.application.service.User", broken_restore)

    with pytest.raises(error, match="unexpected"):
        restore_room(record, GAMES)
    with pytest.raises(error, match="unexpected"):
        restore_user(UserRecord(10000000, "민지", "ABC123"))
