import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from websockets.frames import Frame, Opcode
from websockets.protocol import OPEN

from bootstrap.game_protocol import GameProtocol, text_frame
from bootstrap.game_stream import GameStreamProtocol, MAX_UPDATE, SIZE, game_to_browser


@pytest.mark.parametrize("size", [0, 4, 125, 126, 65535, 65536, 1048576])
def test_utf8_frame_matches_websocket_encoder(size):
    data = "가".encode() * (size // 3) + b"a" * (size % 3)
    assert text_frame(data) == Frame(Opcode.TEXT, data).serialize(mask=False)


@pytest.mark.parametrize("state", ["blocked", "disconnected", "close_sent", "closing"])
def test_unavailable_browser_does_not_get_frame(state):
    protocol = SimpleNamespace(
        writable=asyncio.Event(), disconnected=state == "disconnected", close_sent=state == "close_sent",
        conn=SimpleNamespace(state=OPEN), transport=Mock(),
    )
    protocol.transport.is_closing.return_value = state == "closing"
    if state != "blocked":
        protocol.writable.set()
    assert not GameProtocol.try_send_utf8(protocol, b"ping")
    protocol.transport.write.assert_not_called()


@pytest.mark.parametrize("mode", ["whole", "split", "joined", "blocked", "standard"])
def test_frames_and_close_keep_order(mode):
    async def exercise():
        frames = []

        async def send(text):
            frames.append(text)

        def try_send(data):
            if mode == "blocked":
                return False
            frames.append(data.decode())
            return True

        reader = asyncio.StreamReader()
        protocol = GameStreamProtocol(reader)
        if mode != "standard":
            protocol.try_send = try_send
        first = SIZE.pack(4) + b"ping"
        second = SIZE.pack(3) + "방".encode()
        if mode == "split":
            protocol.data_received(first[:2])
            protocol.data_received(first[2:])
        elif mode == "joined":
            protocol.data_received(first + second)
        else:
            protocol.data_received(first)
        if mode != "joined":
            protocol.data_received(second)
        assert frames == (["ping", "방"] if mode == "whole" else [])

        protocol.data_received(SIZE.pack(-1008))
        code = await game_to_browser(SimpleNamespace(send_text=send), reader, protocol)
        assert code == 1008
        assert frames == ["ping", "방"]

    asyncio.run(exercise())


def test_oversized_frame_is_rejected_before_body():
    async def exercise():
        reader = asyncio.StreamReader()
        protocol = GameStreamProtocol(reader)
        send = Mock()
        protocol.try_send = send
        protocol.data_received(SIZE.pack(MAX_UPDATE + 1))
        assert await game_to_browser(None, reader, protocol) == 1011
        send.assert_not_called()

    asyncio.run(exercise())


def test_direct_delivery_resumes_after_queued_writes():
    async def exercise():
        reader = asyncio.StreamReader()
        protocol = GameStreamProtocol(reader)
        written = []
        paused = asyncio.Event()
        resume = asyncio.Event()

        async def send(text):
            paused.set()
            await resume.wait()
            written.append(("queued", text))

        def try_send(data):
            written.append(("direct", data.decode()))
            return True

        protocol.try_send = try_send
        task = asyncio.create_task(game_to_browser(SimpleNamespace(send_text=send), reader, protocol))
        header = SIZE.pack(1)
        protocol.data_received(header[:2])
        protocol.data_received(header[2:] + b"a")
        await asyncio.wait_for(paused.wait(), timeout=1)
        protocol.data_received(header + b"b" + header + b"c")
        assert written == []
        resume.set()
        async with asyncio.timeout(1):
            while protocol.pending_bytes:
                await asyncio.sleep(0)
        protocol.data_received(header + b"d")
        protocol.data_received(SIZE.pack(-1000))
        assert await task == 1000
        assert written == [("queued", "a"), ("queued", "b"), ("queued", "c"), ("direct", "d")]

    asyncio.run(exercise())
