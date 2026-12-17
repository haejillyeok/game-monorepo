import asyncio
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from bootstrap.connections import room_connection
from main import app

ROOMS = "/api/v1/rooms"


@pytest.fixture
def admission(engine):
    with TestClient(app, base_url="https://game.test") as client:
        client.post("/api/v1/users")
        first, second = [
            client.post(ROOMS, json={"name": name}).json()["data"]["id"]
            for name in ("첫 객실", "둘째 객실")
        ]
        client.post("/api/v1/users")
        assert client.post(f"{ROOMS}/quick-join").json()["data"] == first
        yield client, client.app_state["presence"], (first, 10000001), second


def socket(presence, accept):
    return SimpleNamespace(state=SimpleNamespace(presence=presence), accept=accept, close=AsyncMock())


@pytest.mark.parametrize("cancel", [False, True])
def test_failed_approval_keeps_original_result_and_deadline(admission, cancel):
    client, presence, key, other = admission
    deadline = presence.get(key).deadline

    async def scenario():
        started = asyncio.Event()

        async def accept():
            started.set()
            if cancel:
                await asyncio.Event().wait()
            raise OSError("승인 실패")

        async def connect():
            async with room_connection(socket(presence, accept), key):
                pytest.fail("미승인 소켓이 등록되었습니다.")

        task = asyncio.create_task(connect())
        await asyncio.wait_for(started.wait(), 2)
        if cancel:
            task.cancel()
        with pytest.raises(asyncio.CancelledError if cancel else OSError):
            await task

    asyncio.run(scenario())
    assert client.post(f"{ROOMS}/quick-join").json()["data"] == key[0]
    assert presence.get(key).deadline == deadline
    assert not presence.get(key).sockets
    assert presence.get((other, key[1])) is None


def test_failed_tab_does_not_revert_accepted_tab(admission):
    _, presence, key, _ = admission

    async def scenario():
        waiting, release = asyncio.Event(), asyncio.Event()

        async def fail_later():
            waiting.set()
            await release.wait()
            raise OSError("승인 실패")

        async def open_other_tab():
            async with room_connection(socket(presence, fail_later), key):
                pytest.fail()

        other_tab = asyncio.create_task(open_other_tab())
        await asyncio.wait_for(waiting.wait(), 2)
        async with room_connection(socket(presence, AsyncMock()), key) as accepted:
            release.set()
            with pytest.raises(OSError):
                await other_tab
            assert presence.connected(key, accepted[0])
            assert not presence.recovery.has_result(key)
            assert presence.get(key).deadline is None

    asyncio.run(scenario())


@pytest.mark.parametrize("change", ["expire", "rejoin"])
def test_approval_revalidates_membership(admission, change):
    _, presence, key, _ = admission

    async def accept():
        with presence.lock(key[0]):
            if change == "expire":
                presence.get(key).deadline = 0
            else:
                presence.forget(key)
                presence.expect(key)

    async def scenario():
        connection = socket(presence, accept)
        async with room_connection(connection, key) as result:
            assert result is None
        connection.close.assert_awaited_once_with(code=1008)

    asyncio.run(scenario())


def test_cancel_during_registration_removes_token_after_thread_returns(admission, monkeypatch):
    _, presence, key, _ = admission
    started, release = Event(), Event()
    confirm = presence.confirm_connection

    def pause(*args):
        started.set()
        assert release.wait(3)
        return confirm(*args)

    monkeypatch.setattr(presence, "confirm_connection", pause)

    async def scenario():
        async def connect():
            async with room_connection(socket(presence, AsyncMock()), key):
                pytest.fail()

        task = asyncio.create_task(connect())
        try:
            assert await asyncio.to_thread(started.wait, 2)
            task.cancel()
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    assert not presence.get(key).sockets
    assert presence.get(key).deadline is not None
    assert not presence.recovery.has_result(key)


def test_old_socket_cannot_chat_through_new_connection(admission):
    from bootstrap.connections import send_chat
    from domains.rooms.domain.errors import NotInRoomError

    _, presence, key, _ = admission

    async def scenario():
        async with room_connection(socket(presence, AsyncMock()), key) as first:
            old_token, _ = first
        async with room_connection(socket(presence, AsyncMock()), key) as second:
            current, _ = second
            with pytest.raises(NotInRoomError):
                await asyncio.to_thread(send_chat, presence, key, old_token, "토끼#123456", "이전 탭")
            assert not current.messages

    asyncio.run(scenario())
