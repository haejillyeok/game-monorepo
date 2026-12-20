"""로컬 HTTP 클라이언트 비교. API 디렉터리에서 uv run --with aiohttp==3.14.5 ../../scripts/load/batch_cost.py"""
import asyncio
import json
import multiprocessing
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import thread_time_ns

import aiohttp
from pydantic_core import to_json

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/api"))
from storage.async_batch import AsyncBatch

PAYLOAD = {
    "database": "local",
    "batch": [{"sql": "SELECT ?", "params": ["한" * 800]} for _ in range(3)],
    "individual": True,
}
REPLY = {"results": [True, False, True]}
COUNT = 100


class Echo(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        if self.rfile.read(int(self.headers["Content-Length"])) != to_json(PAYLOAD):
            self.send_error(400)
            return
        body = to_json(REPLY)
        self.send_response_only(200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


def serve(pipe):
    with ThreadingHTTPServer(("127.0.0.1", 0), Echo) as server:
        pipe.send(server.server_port)
        server.serve_forever()


async def compare(port):
    target = AsyncBatch()
    target.url = f"http://127.0.0.1:{port}/batch"
    async with target, aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=10),
        connector=aiohttp.TCPConnector(keepalive_timeout=4),
        cookie_jar=aiohttp.DummyCookieJar(),
        headers={"Content-Type": "application/json"},
    ) as client:
        async def legacy(payload):
            async with client.post(target.url, data=to_json(payload), allow_redirects=False) as response:
                if response.status != 200:
                    raise ValueError(response.status)
                return json.loads(await response.read())

        variants = [("aiohttp", legacy), ("batch_http", target.post)]
        for _, send in variants:
            for _ in range(5):
                assert await send(PAYLOAD) == REPLY

        for i in range(6):
            for name, send in variants:
                start = thread_time_ns()
                for _ in range(COUNT):
                    result = await send(PAYLOAD)
                    assert result == REPLY
                elapsed = thread_time_ns() - start
                print(json.dumps({"round": i+1, "client": name, "requests": COUNT,
                                  "body_bytes": len(to_json(PAYLOAD)), "cpu_ms": round(elapsed/1e6, 3)}))
            variants.reverse()


if __name__ == "__main__":
    receiver, sender = multiprocessing.Pipe(duplex=False)
    server = multiprocessing.Process(target=serve, args=(sender,))
    server.start()
    try:
        asyncio.run(compare(receiver.recv()))
    finally:
        server.terminate()
        server.join()
