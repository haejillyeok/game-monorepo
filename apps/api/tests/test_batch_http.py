import asyncio
import json
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import text

from storage.async_batch import AsyncBatch
from storage.batch import BatchUncertain

UPDATE = text("UPDATE rooms SET name=:value RETURNING 1")
PARAMS = {"value": "테스트 객실"}


@asynccontextmanager
async def worker(*responses):
    requests = []
    connections = []
    replies = iter(responses)

    async def handle(reader, writer):
        connections.append(writer)
        try:
            while True:
                headers = await reader.readuntil(b"\r\n\r\n")
                size = int(headers.split(b"Content-Length: ")[1].split(b"\r\n")[0])
                requests.append(json.loads(await reader.readexactly(size)))
                response = next(replies, None)
                if response is None:
                    return
                for block in response:
                    writer.write(block)
                    await writer.drain()
                    await asyncio.sleep(0)
                if len(requests) >= len(responses):
                    return
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    batch = AsyncBatch()
    batch.url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/batch"
    async with server, batch:
        yield batch, requests, connections


def test_complete_responses_reuse_connection_and_preserve_utf8():
    async def scenario():
        fixed = [b'HTTP/1.1 200 OK\r\nContent-Length: 18\r\n\r\n', b'{"results":[true]}']
        chunked = [b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n',
                   b'13\r\n{"results":[false]}\r\n', b'0\r\n\r\n']
        async with worker(fixed, chunked) as (batch, requests, connections):
            assert await batch.execute("db", UPDATE, PARAMS)
            assert not await batch.execute("db", UPDATE, PARAMS)
            assert len(connections) == 1
            assert len(requests) == 2
            assert requests[0]["batch"][0]["params"] == ["테스트 객실"]

    asyncio.run(scenario())


@pytest.mark.parametrize("response", [
    None,
    [b'HTTP/1.1 200 OK\r\nContent-Length: 22\r\n\r\n{"results":[true]}'],
    [b'HTTP/1.1 500 Error\r\nContent-Length: 18\r\n\r\n{"results":[true]}'],
    [b'HTTP/1.1 200 OK\r\nContent-Length: bad\r\n\r\n'],
    [b'HTTP/1.1 302 Redirect\r\nLocation: /other\r\nContent-Length: 0\r\n\r\n'],
    [b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}'],
    [b'HTTP/1.1 200 OK\r\nContent-Length: 65536\r\n\r\n', b'{"results":[true]}'.ljust(65536)],
    [b'HTTP/1.1 200 OK\r\nContent-Length: 18\r\n\r\n{"results":[true]}' * 2],
])
def test_lost_or_invalid_response_never_replays_post(response):
    async def scenario():
        async with worker(response) as (batch, requests, connections):
            with pytest.raises(BatchUncertain):
                await batch.execute("db", UPDATE, PARAMS)
            assert len(requests) == len(connections) == 1

    asyncio.run(scenario())


def test_peer_close_retires_connection_before_next_write():
    async def scenario():
        close = [b'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: 18\r\n\r\n{"results":[true]}']
        async with worker(close, close) as (batch, requests, connections):
            assert await batch.execute("db", UPDATE, PARAMS)
            assert not batch.client.idle
            assert await batch.execute("db", UPDATE, PARAMS)
            assert len(requests) == len(connections) == 2

    asyncio.run(scenario())


def test_cancellation_closes_the_active_stream():
    async def scenario():
        started = asyncio.Event()
        closed = asyncio.Event()

        async def handle(reader, writer):
            await reader.readuntil(b"\r\n\r\n")
            started.set()
            await reader.read()
            writer.close()
            closed.set()

        server = await asyncio.start_server(handle, "127.0.0.1", 0)
        batch = AsyncBatch()
        batch.url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/batch"
        async with server, batch:
            pending = asyncio.create_task(batch.execute("db", UPDATE, PARAMS))
            await asyncio.wait_for(started.wait(), 2)
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            await asyncio.wait_for(closed.wait(), 2)
            assert not batch.client.idle

    asyncio.run(scenario())
