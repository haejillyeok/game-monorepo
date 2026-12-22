import asyncio
from unittest.mock import AsyncMock

import pytest
from starlette.responses import Response

import accounts
from bootstrap.game_gateway import BODY_LIMIT, NO_CONTENT, GameResponse, room_http, room_packet


def test_telemetry_keeps_framework_defaults_when_configured(monkeypatch):
    monkeypatch.setattr(accounts, "find_spec", lambda name: None)
    for name in list(accounts.os.environ):
        if name.startswith(("OTEL_", "FASTAPI_OTEL_")):
            monkeypatch.delenv(name)
    assert accounts.telemetry_settings() == {"tracing": False, "metrics": False, "logs": False}

    for name in ("OTEL_TRACES_EXPORTER", "FASTAPI_OTEL_AUTO_CONFIGURE"):
        monkeypatch.setenv(name, "true")
        assert accounts.telemetry_settings() == {}
        monkeypatch.delenv(name)

    monkeypatch.setattr(accounts, "find_spec", lambda name: object())
    assert accounts.telemetry_settings() == {}


def test_repeated_path_uses_current_cookie_query_and_body():
    scope = {"method": "POST", "path": "/api/v1/rooms/별/words", "query_string": b"id=old",
             "headers": [(b"cookie", b"guest=old")]}
    room_packet(scope, b"old")
    scope.update(query_string=b"id=2", headers=[
        (b"cookie", b"guest=new"), (b"content-length", b"70"),
        (b"transfer-encoding", b"chunked"), (b"cookie", b"other=3"),
    ])
    assert room_packet(scope, b"new") == (
        b"POST /api/v1/rooms/%EB%B3%84/words?id=2 HTTP/1.1\r\nHost: game\r\n"
        b"Cookie: guest=new; other=3\r\nContent-Type: application/json\r\nContent-Length: 3\r\n\r\nnew"
    )


@pytest.mark.parametrize("invalid", [
    {"method": "P OST"}, {"query_string": b"a b"}, {"query_string": b"a\nb"},
    {"headers": [(b"cookie", b"a\r\nX-Test: b")]},
])
def test_invalid_request_is_rejected_after_cache_hit(invalid):
    scope = {"method": "POST", "path": "/api/v1/rooms", "query_string": b"", "headers": []}
    room_packet(scope, b"")
    with pytest.raises(ValueError):
        room_packet(scope | invalid, b"")


def test_split_and_nonpersistent_replies_use_http_parser():
    async def exercise():
        reader = AsyncMock()
        reader.read.side_effect = [b"HTTP/1.1 204 No ", b"Content\r\nConnection: close\r\n\r\n"]
        reply = GameResponse()
        assert await reply.read(reader) is NO_CONTENT
        assert not reply.reusable

        reader.read.side_effect = [b"HTTP/1.1 400 Bad Request\r\nContent-Length: 3\r\n\r\na", b"bc"]
        response = await GameResponse().read(reader)
        assert response.status_code == 400
        assert response.body == b"abc"

        reader.read.side_effect = [b"HTTP/1.1 204 No Content\r\n", b""]
        with pytest.raises(ConnectionError):
            await GameResponse().read(reader)

    asyncio.run(exercise())


def test_only_empty_responses_without_headers_are_shared():
    async def exercise():
        for headers in (b"", b"Cache-Control: no-store\r\n"):
            reader = asyncio.StreamReader()
            reader.feed_data(b"HTTP/1.1 204 No Content\r\n" + headers + b"\r\n")
            reader.feed_eof()
            reply = GameResponse()
            response = await reply.read(reader)
            assert reply.reusable
            assert response.status_code == 204
            if headers:
                assert response is not NO_CONTENT
                assert response.headers["cache-control"] == "no-store"
            else:
                assert response is NO_CONTENT
                assert not response.headers

    asyncio.run(exercise())


@pytest.mark.parametrize("parts", [[b"abc"], [b"a", b"", b"b", b"c"]])
def test_body_is_forwarded_once(parts):
    client = AsyncMock()
    client.request.return_value = Response(status_code=204)
    scope = {"method": "POST", "path": "/api/v1/rooms", "headers": [], "query_string": b""}
    receive = AsyncMock(side_effect=[
        {"type": "http.request", "body": part, "more_body": i + 1 < len(parts)}
        for i, part in enumerate(parts)
    ])
    asyncio.run(room_http(client, scope, receive))
    client.request.assert_awaited_once()
    assert client.request.await_args.args[0].endswith(b"Content-Length: 3\r\n\r\nabc")


def test_split_body_over_limit_is_rejected():
    client = AsyncMock()
    receive = AsyncMock(side_effect=[
        {"type": "http.request", "body": b"A" * BODY_LIMIT, "more_body": True},
        {"type": "http.request", "body": b"B"},
    ])
    response = asyncio.run(room_http(client, {"method": "POST"}, receive))
    assert response.status_code == 413
    client.request.assert_not_awaited()
