from copy import deepcopy

import pytest

import api


@pytest.fixture
def specs():
    return deepcopy(api.contracts(None))


@pytest.fixture
def limit(specs):
    http, _ = specs
    parameters = http["paths"]["/api/v1/rooms"]["get"]["parameters"]
    return next(p["schema"] for p in parameters if p["name"] == "limit")


def test_check_detects_smaller_room_page(specs, limit, monkeypatch, capsys):
    smaller = limit["default"] - 1
    limit.update(default=smaller, maximum=smaller)
    monkeypatch.setattr(api, "contracts", lambda origin: specs)
    monkeypatch.setattr("sys.argv", ["api.py", "--check"])

    with pytest.raises(SystemExit, match="api:generate"):
        api.main()
    assert capsys.readouterr().out.splitlines() == ["roomList.ts"]


def test_rejects_default_above_maximum(specs, limit):
    limit["maximum"] = limit["default"] - 1
    with pytest.raises(SystemExit, match="limit"):
        api.room_list_limit(specs[0])


def test_tracks_maximum_even_when_default_is_unchanged(specs, limit):
    http, _ = specs
    original = api.room_list_limit(http)
    limit["maximum"] += 1
    assert api.room_list_limit(http) != original


@pytest.mark.parametrize("document", [0, 1], ids=["OpenAPI", "AsyncAPI"])
@pytest.mark.parametrize("model", ["RoomDetail", "Member"])
def test_rejects_dangling_reference_before_merging(specs, document, model):
    del specs[document]["components"]["schemas"][model]
    with pytest.raises(SystemExit, match=model):
        api.room_socket(*specs)


@pytest.mark.parametrize("bindings", [{"ws": {"method": "POST"}}, {"mqtt": {}}])
def test_rejects_incompatible_socket_binding(specs, bindings):
    http, events = specs
    events["channels"]["room"]["bindings"] = bindings
    with pytest.raises(SystemExit, match="GET"):
        api.room_socket(http, events)


@pytest.mark.parametrize("action", ["send", "receive"])
def test_omitted_messages_include_the_whole_channel(specs, action):
    http, events = specs
    events["operations"]["all"] = {"action": action, "channel": {"$ref": "#/channels/room"}}
    with pytest.raises(SystemExit, match="송수신"):
        api.room_socket(http, events)


def test_rejects_reversed_direction(specs):
    http, events = specs
    events["operations"]["sendRoomEvents"]["action"] = "receive"
    with pytest.raises(SystemExit, match="송수신"):
        api.room_socket(http, events)


def test_rejects_wrong_channel(specs):
    http, events = specs
    events["operations"]["receivePong"]["channel"]["$ref"] = "#/channels/other"
    with pytest.raises(SystemExit, match="송수신"):
        api.room_socket(http, events)


@pytest.mark.parametrize("message", ["ping", "pong", "snapshot", "chat", "chatSend", "chatResult"])
def test_rejects_changed_content_type(specs, message):
    http, events = specs
    events["channels"]["room"]["messages"][message]["contentType"] = "application/octet-stream"
    with pytest.raises(SystemExit, match="형식"):
        api.room_socket(http, events)


def test_rejects_different_shared_models(specs):
    http, events = specs
    events["components"]["schemas"]["RoomDetail"]["properties"].pop("members")
    with pytest.raises(SystemExit, match="RoomDetail"):
        api.room_socket(http, events)
