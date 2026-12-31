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
                queue.put_nowait((time.monotonic(), json.loads(raw)["data"]))
    finally:
        queue.put_nowait(None)


async def snapshot(queue, count):
    while True:
        item = await queue.get()
        if item is None:
            raise ConnectionError("연결 종료")
        arrived, room = item
        game = room["game"]
        if game and len(game["state"]["words"]) >= count:
            state = game["state"]
            if state["words"] != WORDS[:count]:
                raise ValueError("단어 순서")
            if state["turn"] != count or len(state["players"]) != 4:
                raise ValueError("턴 또는 참가자 수")
            if count == len(WORDS) and (room["status"] != "finished" or state["round"] != 8):
                raise ValueError("최종 결과")
            return game["match_id"], state["players"], arrived


async def receive_all(queues, count):
    async with asyncio.timeout(15):
        views = await asyncio.gather(*(snapshot(queue, count) for queue in queues))
    if any(view[:2] != views[0][:2] for view in views):
        raise ValueError("참가자별 결과 불일치")
    match, players, _ = views[0]
    scores = [p["score"] for p in players]
    for player in players:
        if player["rank"] != 1 + sum(score > player["score"] for score in scores):
            raise ValueError("순위")
    return match, scores, max(view[2] for view in views)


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
    match, scores, _ = await receive_all(queues, 0)
    started.append(time.monotonic())

    for turn, word in enumerate(WORDS):
        await asyncio.sleep(args.pause)
        body = dict(match_id=match, turn=turn, word=word, request_id=str(turn))
        begin = time.monotonic()
        result = await users[turn % 4].post(url + "/words", json=body)
        result.raise_for_status()
        http_ms = (time.monotonic() - begin) * 1000
        samples["http"].append(http_ms)
        current, updated, arrived = await receive_all(queues, turn + 1)
        # 제출까지 걸린 시간에 따라 유효 단어도 1점에서 10점까지 달라진다.
        delta = [new - old for new, old in zip(updated, scores)]
        points = delta.pop(turn % 4)
        if current != match or points not in (1, 3, 5, 10) or any(delta):
            raise ValueError("판 ID 또는 점수")
        scores = updated
        all_ms = (time.monotonic() - begin) * 1000
        samples["all"].append(all_ms)
        samples["ws"].append((arrived - begin) * 1000)
        if turn == len(WORDS) - 1:
            samples["last_http"].append(http_ms)
            samples["last_all"].append(all_ms)
    return time.monotonic(), match


async def rematch(group, match):
    users, _, url = group
    (await users[0].post(url + "/rematch", json={"match_id": match})).raise_for_status()
    for client in users[1:]:
        (await client.put(url + "/ready", json={"ready": True})).raise_for_status()


async def trial(base, n, args):
    await series(base, [n], args)


async def read_metrics(client, args, phase):
    params = {}
    if getattr(args, "resources", False):
        params["resources"] = "true"
        if phase == "stop" and not args.probe:
            params["calibrate"] = "true"
    if getattr(args, "probe", False) and phase in ("start", "stop"):
        params["probe"] = phase
    result = (await client.get("/metrics", params=params)).raise_for_status()
    return result.json()


def usage(before, after, args):
    start, end = before[2], after[2]
    elapsed = end["time"] - start["time"]
    quota = elapsed * args.vcpu
    periods = end["periods"] - start["periods"]
    throttled = end["throttled"] - start["throttled"]
    processes = {}
    for name, values in end["processes"].items():
        seconds = values["cpu_s"] - start["processes"][name]["cpu_s"]
        processes[name] = dict(
            cpu_ms=round(seconds * 1000, 2),
            cpu_quota_pct=round(100 * seconds / quota, 2),
            rss_mib=round(values["rss_mib"], 2),
        )

    return dict(cpu_max=end.get("cpu_max"), cpus=end.get("cpus"), seconds=round(elapsed, 3),
                cpu_quota_pct=round(100 * (after[0] - before[0]) / quota, 2),
                periods=periods, throttled=throttled,
                throttled_period_pct=round(100 * throttled / periods, 1) if periods else None,
                throttled_ms=round((end["throttled_usec"] - start["throttled_usec"]) / 1000, 2),
                current_mib=round(end["memory_mib"], 2),
                memory_pct=round(100 * end["memory_mib"] / args.memory_mib, 2), processes=processes)


async def series(base, stages, args):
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

        groups = []
        results = []
        batch = getattr(args, "prepare_batch", 5)
        for game, n in enumerate(stages, 1):
            setup = await read_metrics(control, args, "prepare") if getattr(args, "resources", False) else None
            # 기존 참가자는 같은 소켓으로 재대결하고 늘어난 객실만 새로 만든다.
            for offset in range(0, len(groups), batch):
                indices = range(offset, min(len(groups), offset + batch))
                await asyncio.gather(*(rematch(groups[i], results[i][1]) for i in indices))
            for offset in range(len(groups), n, batch):
                count = min(batch, n - offset)
                groups.extend(await asyncio.gather(*(prepare(stack, base) for _ in range(count))))

            results = await measure(groups, control, args, game, setup)
            if any(isinstance(result, Exception) for result in results):
                break


async def batch_times(args):
    async with httpx.AsyncClient(trust_env=False) as client:
        response = await client.post(args.timing_url, headers={"x-load-key": args.timing_key})
        return response.raise_for_status().json()


async def measure(groups, control, args, game, setup):
    samples = {"ws": [], "http": [], "all": [], "last_http": [], "last_all": []}
    started = []
    n = len(groups)
    probe = getattr(args, "probe", False)
    if probe:
        await batch_times(args)
    before = await read_metrics(control, args, "start")
    cpu = before[0]
    begin = time.monotonic()
    client_start = time.process_time()
    lag = samples["client_lag"] = []

    def check_loop(due):
        nonlocal timer
        now = time.monotonic()
        lag.append(max(0, now - due) * 1000)
        timer = asyncio.get_running_loop().call_later(0.02, check_loop, now + 0.02)

    timer = asyncio.get_running_loop().call_later(0.02, check_loop, begin + 0.02)
    results = await asyncio.gather(*(play(g, args, samples, started) for g in groups), return_exceptions=True)
    timer.cancel()
    elapsed = time.monotonic() - begin
    client_pct = 100 * (time.process_time() - client_start) / elapsed
    after = await read_metrics(control, args, "stop")
    end_cpu, rss = after[:2]

    errors = Counter(str(r) or type(r).__name__ for r in results if isinstance(r, Exception))
    finished = [r[0] for r in results if isinstance(r, tuple)]
    overlap = min(finished) - max(started) if len(finished) == n else 0

    row = dict(rooms=n, client_cpu_pct=round(client_pct, 2), host_load=os.getloadavg()[0],
               delay_ms=args.delay, pause=args.pause, started=len(started),
               finished=len(finished), overlap_s=round(overlap, 2), seconds=round(elapsed, 2),
               cpu_pct=round(100 * (end_cpu - cpu) / elapsed, 1), peak_mib=round(rss, 1), errors=errors)
    if setup is not None:
        row["prepare_usage"] = usage(setup, before, args)
        row["play_usage"] = usage(before, after, args)
        row["calibration_us"] = after[2].get("calibration_us")
        row["submissions_per_s"] = round(len(samples["http"]) / elapsed, 1)
    if probe:
        row["probe"] = after[-1]
        samples["d1_local"] = await batch_times(args)
    if hasattr(args, "prepare_batch"):
        row.update(prepare_batch=args.prepare_batch, profile=args.profile, vcpu=args.vcpu, memory_mib=args.memory_mib)
    for key, values in samples.items():
        row[key + "_count"] = len(values)
        values.sort()
        for p in (50, 95, 99):
            row[f"{key}_p{p}"] = round(values[math.ceil(p * len(values) / 100) - 1], 1) if values else None
    row["game"] = game
    print(json.dumps(row, ensure_ascii=False), flush=True)
    return results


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
