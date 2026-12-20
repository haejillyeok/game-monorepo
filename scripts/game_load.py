"""로컬 전용. apps/api/.venv/bin/python scripts/game_load.py 10 25 50"""
import argparse
import asyncio
import json
import math
import multiprocessing
import os
import resource
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter
from contextlib import AsyncExitStack
from pathlib import Path

import httpx
import websockets

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "apps/api"
WORDS = (
    "사과 과각 각각 각간 간가 가가 가각 각감 감가 가간 간각 각강 강가 가감 감각 각개 "
    "개가 가객 객가 가거 거가 가게 게걸 걸가 가격 격간 간간 간감 감갈 갈개 개각 각거"
).split()


def serve(listener, path, delay):
    import uvicorn

    sys.path.insert(0, str(API))
    os.environ.update(DB_BACKEND="sqlite", GAME_SQLITE_PATH=str(path), JWT_SECRET=secrets.token_hex(32))
    if delay is not None:
        sys.path.insert(0, str(API / "tests"))
        from conftest import send_d1
        from storage.async_batch import AsyncBatch
        from storage.batch import BatchUncertain

        def local_send(request, **kwargs):
            time.sleep(delay / 1000)
            return send_d1(path, request, **kwargs)

        async def local_post(self, payload):
            request = httpx.Request("POST", self.url, json=payload)
            response = await asyncio.to_thread(local_send, request)
            if response.status_code != 200:
                raise BatchUncertain()
            return response.json()

        AsyncBatch.post = local_post
        httpx.Client.send = staticmethod(local_send)
        os.environ.update(DB_BACKEND="d1", D1_ACCOUNT_ID="account", DATABASE_ID="database", D1_API_TOKEN="token")

    from main import app

    @app.get("/metrics")
    async def metrics():
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return time.process_time(), rss / (1024**2 if sys.platform == "darwin" else 1024)

    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    server.run(sockets=[listener])


async def listen(ws, queue):
    try:
        async for raw in ws:
            if raw == "ping":
                await ws.send("pong")
            else:
                queue.put_nowait(json.loads(raw)["data"])
    finally:
        queue.put_nowait(None)


async def snapshot(queue, count):
    while True:
        room = await queue.get()
        if room is None:
            raise ConnectionError("연결 종료")
        game = room["game"]
        if game and len(game["state"]["words"]) >= count:
            state = game["state"]
            if state["words"] != WORDS[:count]:
                raise ValueError("단어 순서")
            if state["turn"] != count or len(state["players"]) != 4:
                raise ValueError("턴 또는 참가자 수")
            if count == len(WORDS) and (room["status"] != "finished" or state["round"] != 8):
                raise ValueError("최종 결과")
            return game["match_id"], state["players"]


async def receive_all(queues, count):
    async with asyncio.timeout(15):
        views = await asyncio.gather(*(snapshot(queue, count) for queue in queues))
    if any(view != views[0] for view in views):
        raise ValueError("참가자별 결과 불일치")
    match, players = views[0]
    scores = [p["score"] for p in players]
    for player in players:
        if player["rank"] != 1 + sum(score > player["score"] for score in scores):
            raise ValueError("순위")
    return match, scores


async def prepare(stack, base):
    users = []
    queues = []
    for i in range(4):
        client = await stack.enter_async_context(httpx.AsyncClient(base_url=base, trust_env=False, timeout=12))
        users.append(client)
        (await client.post("/api/v1/users")).raise_for_status()
        if i == 0:
            room = await client.post("/api/v1/rooms", json={"name": "부하검사"})
            url = "/api/v1/rooms/" + str(room.raise_for_status().json()["data"]["id"])
        else:
            (await client.post(url + "/join")).raise_for_status()

        cookie = client.build_request("GET", url).headers["cookie"]
        ws = websockets.connect(base.replace("http", "ws") + url + "/ws", proxy=None, origin=base,
                                additional_headers={"Cookie": cookie}, ping_interval=None)
        connection = await stack.enter_async_context(ws)
        queue = asyncio.Queue()
        reader = asyncio.create_task(listen(connection, queue))
        stack.callback(reader.cancel)
        queues.append(queue)
        if i:
            (await client.put(url + "/ready", json={"ready": True})).raise_for_status()
    return users, queues, url


async def play(group, args, samples, started):
    users, queues, url = group
    (await users[0].post(url + "/start")).raise_for_status()
    match, scores = await receive_all(queues, 0)
    started.append(time.monotonic())

    for turn, word in enumerate(WORDS):
        await asyncio.sleep(args.pause)
        body = dict(match_id=match, turn=turn, word=word, request_id=str(turn))
        begin = time.monotonic()
        result = await users[turn % 4].post(url + "/words", json=body)
        result.raise_for_status()
        http_ms = (time.monotonic() - begin) * 1000
        samples["http"].append(http_ms)
        current, updated = await receive_all(queues, turn + 1)
        # 제출까지 걸린 시간에 따라 유효 단어도 1점에서 10점까지 달라진다.
        delta = [new - old for new, old in zip(updated, scores)]
        points = delta.pop(turn % 4)
        if current != match or points not in (1, 3, 5, 10) or any(delta):
            raise ValueError("판 ID 또는 점수")
        scores = updated
        all_ms = (time.monotonic() - begin) * 1000
        samples["all"].append(all_ms)
        if turn == len(WORDS) - 1:
            samples["last_http"].append(http_ms)
            samples["last_all"].append(all_ms)
    return time.monotonic()


async def trial(base, n, args):
    samples = {"http": [], "all": [], "last_http": [], "last_all": []}
    started = []

    async with AsyncExitStack() as stack:
        control = await stack.enter_async_context(httpx.AsyncClient(base_url=base, trust_env=False))
        async with asyncio.timeout(300):
            while True:
                try:
                    response = await control.get("/metrics")
                    response.raise_for_status()
                    break
                except httpx.TransportError:
                    await asyncio.sleep(0.5)

        # 모든 객실의 준비가 끝난 뒤 게임 진행 시간을 잰다.
        groups = []
        batch = getattr(args, "prepare_batch", 5)
        for offset in range(0, n, batch):
            groups.extend(await asyncio.gather(*(prepare(stack, base) for _ in range(min(batch, n - offset)))))

        probe = getattr(args, "probe", False)
        cpu, _ = (await control.get("/metrics?probe=start" if probe else "/metrics")).raise_for_status().json()
        begin = time.monotonic()
        results = await asyncio.gather(*(play(g, args, samples, started) for g in groups), return_exceptions=True)
        elapsed = time.monotonic() - begin
        metrics = await control.get("/metrics?probe=stop" if probe else "/metrics")
        end_cpu, rss, *details = metrics.raise_for_status().json()

        errors = Counter(str(r) or type(r).__name__ for r in results if isinstance(r, Exception))
        finished = [r for r in results if isinstance(r, float)]
        overlap = min(finished) - max(started) if len(finished) == n else 0

        row = dict(rooms=n, delay_ms=args.delay, pause=args.pause, started=len(started),
                   finished=len(finished), overlap_s=round(overlap, 2), seconds=round(elapsed, 2),
                   cpu_pct=round(100 * (end_cpu - cpu) / elapsed, 1), peak_mib=round(rss, 1), errors=errors)
        if probe:
            row["probe"] = details[0]
        if hasattr(args, "prepare_batch"):
            row.update(prepare_batch=batch, profile=args.profile, vcpu=args.vcpu, memory_mib=args.memory_mib)
        for key, values in samples.items():
            row[key + "_count"] = len(values)
            row[key + "_p95"] = round(sorted(values)[math.ceil(0.95 * len(values)) - 1], 1) if values else None
        print(json.dumps(row, ensure_ascii=False), flush=True)


def run(n, args):
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as listener:
        path = Path(tmp) / "game.sqlite3"
        subprocess.run([sys.executable, ROOT / "infra/db/migrate.py", "sqlite", path],
                       check=True, stdout=subprocess.DEVNULL)
        listener.bind(("127.0.0.1", 0))
        server = multiprocessing.get_context("spawn").Process(target=serve, args=(listener, path, args.delay))
        server.start()
        try:
            for _ in range(args.repeat):
                asyncio.run(trial(f"http://127.0.0.1:{listener.getsockname()[1]}", n, args))
        finally:
            server.terminate()
            server.join(5)
            if server.is_alive():
                server.kill()
                server.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rooms", type=int, nargs="+")
    parser.add_argument("--pause", type=float, default=0.25, help="턴 사이 대기 시간(초)")
    parser.add_argument("--delay", type=float, help="로컬 D1 대역의 호출당 추가 지연(ms)")
    parser.add_argument("--repeat", type=int, default=1, help="같은 서버에서 새 객실로 반복할 횟수")
    args = parser.parse_args()
    if min(args.rooms) < 1 or args.repeat < 1 or args.pause < 0 or (args.delay or 0) < 0:
        parser.error("객실 수와 반복 횟수는 양수, 지연 시간은 0 이상이어야 합니다.")
    for count in args.rooms:
        run(count, args)
