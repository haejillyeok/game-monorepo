from copy import deepcopy

import pytest

from api import contracts, room_socket


@pytest.fixture
def specs():
    return deepcopy(contracts(None))


def test_rejects_reversed_direction(specs):
    http, events = specs
    events["operations"]["sendRoomEvents"]["action"] = "receive"
    with pytest.raises(SystemExit, match="송수신"):
        room_socket(http, events)


def test_rejects_wrong_channel(specs):
    http, events = specs
    events["operations"]["receivePong"]["channel"]["$ref"] = "#/channels/other"
    with pytest.raises(SystemExit, match="송수신"):
        room_socket(http, events)


@pytest.mark.parametrize("message", ["ping", "pong", "snapshot"])
def test_rejects_changed_content_type(specs, message):
    http, events = specs
    events["channels"]["room"]["messages"][message]["contentType"] = "application/octet-stream"
    with pytest.raises(SystemExit, match="형식"):
        room_socket(http, events)


def test_rejects_different_shared_models(specs):
    http, events = specs
    events["components"]["schemas"]["RoomDetail"]["properties"].pop("members")
    with pytest.raises(SystemExit, match="RoomDetail"):
        room_socket(http, events)
