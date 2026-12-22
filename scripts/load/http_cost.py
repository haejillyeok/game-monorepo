"""같은 객실의 단어 제출에 FastAPI가 쓰는 CPU 시간을 측정한다. 소켓과 Go 대기는 제외한다."""
import asyncio
import json
import logging
import sys
from pathlib import Path
from statistics import median
from time import process_time_ns

from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware
from uvicorn.protocols.http.flow_control import FlowControl
from uvicorn.protocols.http.httptools_impl import RequestResponseCycle

sys.path.append(str(Path(__file__).resolve().parents[2] / "apps/api"))
from accounts import app
from bootstrap import game_gateway
from bootstrap.game_gateway import GameClient

COUNT = 5000
DATE = b"Tue, 22 Dec 2026 01:01:05 GMT"
HEADERS = [(b"date", DATE), (b"server", b"uvicorn")]
BODY = '{"match_id":"test","turn":0,"request_id":"a","word":"사과"}'.encode()


class LocalReply:
    def __init__(self, reader, dated):
        self.reader = reader
        date = b"Date: " + DATE + b"\r\n" if dated else b""
        self.reply = b"HTTP/1.1 204 No Content\r\n" + date + b"\r\n"

    def write(self, packet):
        self.reader.feed_data(self.reply)

    def is_closing(self):
        return False

    async def drain(self):
        pass


class Output:
    def write(self, data):
        if data and not data.startswith(b"HTTP/1.1 204 "):
            raise ValueError("204 응답을 기대했습니다.")


async def measure(dated):
    gateway = ProxyHeadersMiddleware(app)
    log = logging.getLogger()
    game = GameClient("unused")
    reader = asyncio.StreamReader()
    game.idle.append((reader, LocalReply(reader, dated), float("inf")))

    path = "/api/v1/rooms/room1/words"
    scope = dict(type="http", method="POST", path=path, raw_path=path.encode(),
                 headers=[(b"host", b"test"), (b"cookie", b"guest_session=" + b"a" * 250)],
                 state={"game": game}, query_string=b"", client=("192.0.2.1", 12345))
    output = Output()
    flow = FlowControl(output)
    samples = []
    for _ in range(11):
        start = process_time_ns()
        for _ in range(COUNT):
            event = asyncio.Event()
            cycle = RequestResponseCycle(scope.copy(), output, flow, log, log, False,
                                         HEADERS, event, False, True, lambda: None)
            cycle.body.extend(BODY)
            cycle.more_body = False
            event.set()
            await cycle.run_asgi(gateway)
            if not cycle.response_complete:
                raise RuntimeError("HTTP 응답이 끝나지 않았습니다.")
        samples.append(round((process_time_ns() - start) / COUNT / 1000, 3))
        await asyncio.sleep(0)

    return dict(requests=COUNT, date_header=dated, samples_us=samples[1:], median_us=median(samples[1:]))


if __name__ == "__main__":
    if "--uncached" in sys.argv:
        game_gateway.cached_request_line = game_gateway.request_line
    if "--parse" in sys.argv:
        game_gateway.EMPTY_REPLY = None
    print(json.dumps(asyncio.run(measure("--date" in sys.argv))))
