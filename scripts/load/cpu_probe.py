"""부하 테스트용 함수별 누적 CPU 시간. 대기 중인 코루틴은 제외한다."""
import gc
import os
from collections import Counter, defaultdict
from pathlib import Path
from sys import monitoring
from threading import local
from time import thread_time_ns

from uvicorn.protocols.websockets.websockets_sansio_impl import WebSocketsSansIOProtocol


INTEGRATED = os.getenv("GAME_OWNER") == "go"

if INTEGRATED:
    from asyncio import StreamReader
    from uvicorn.protocols.http.httptools_impl import HttpToolsProtocol, RequestResponseCycle

    from bootstrap.game_gateway import GameClient, GameResponse, room_http, room_packet
    from bootstrap.game_protocol import GameProtocol, text_frame
    from bootstrap.game_stream import GameStreamProtocol, browser_to_game, game_to_browser

    TARGETS = {func.__code__: func.__qualname__ for func in (
        HttpToolsProtocol.data_received, RequestResponseCycle.run_asgi, RequestResponseCycle.send,
        room_http, room_packet, GameClient.request, GameResponse.read,
        browser_to_game, game_to_browser, GameStreamProtocol.data_received, GameProtocol.try_send_utf8, text_frame,
        StreamReader.feed_data, StreamReader.readexactly, WebSocketsSansIOProtocol.data_received,
    )}
else:
    from jwt.api_jwt import PyJWT
    from starlette.websockets import WebSocket
    from websockets.frames import Frame
    from websockets.protocol import Protocol

    from bootstrap.words import WordSubmission, build_submission
    from domains.games.domain import GameSession
    from domains.rooms.application import mapper
    from domains.rooms.application.coordinator import RoomCoordinator
    from domains.rooms.application.presence import RoomPresence, SnapshotEntry
    from domains.rooms.application.service import RoomService
    from domains.rooms.infrastructure.sql_repository import SQLRoomRepository
    from domains.rooms.presentation import router, socket
    from domains.users.infrastructure.guest_tokens import GuestTokens
    from domains.word_chain.rules import WordChainRules, WordChainState, judge
    from storage import async_batch
    from storage.async_batch import AsyncBatch

    TARGETS = {
        func.__code__: func.__qualname__ for func in (
            RoomService.prepare_saved_action, mapper.room_record, mapper.restore_room,
            GameSession._restore_history, GameSession.__post_init__, WordChainRules.restore,
            RoomCoordinator.apply_async_action, GuestTokens.verify, AsyncBatch.post,
            RoomPresence.notify, RoomPresence.cached_game_frame, WordChainState.public_view,
            socket.encode_snapshot, socket.send_room_events, WebSocket.send_text,
            router.WordResponse.__call__, build_submission, PyJWT.decode, WordSubmission.submit,
            RoomCoordinator._prepare_locked, GameSession.apply, WordChainState.apply, judge,
            SQLRoomRepository._game_params, RoomCoordinator._finish_locked,
            SnapshotEntry.render, socket.prepare_frame, WebSocketsSansIOProtocol.send,
            Protocol.send_text, Frame.serialize,
        )
    }
    encode = async_batch.to_json

# HTTP 전송 안에서 실제로 쓰는 인코더를 한 번만 호출해 묶음 크기와 전송량을 센다.
sizes = Counter()
payload_bytes = 0


def measure_payload(payload):
    global payload_bytes
    start_ns = thread_time_ns()
    body = encode(payload)
    totals["encode_batch"] += thread_time_ns() - start_ns
    counts["encode_batch"] += 1
    sizes[len(payload["batch"])] += 1
    payload_bytes += len(body)
    return body


TOOL = monitoring.PROFILER_ID
events = monitoring.events
starts = local()
counts = Counter()
totals = Counter()


def enter(code, *_):
    if not hasattr(starts, "stack"):
        starts.stack = defaultdict(list)
    starts.stack[code].append(thread_time_ns())


def leave(code, offset, value):
    now = thread_time_ns()
    if INTEGRATED and code is GameProtocol.try_send_utf8.__code__:
        fallback.append(int(not value))
    stack = getattr(starts, "stack", {}).get(code)
    if stack:
        totals[TARGETS[code]] += now - stack.pop()


def begin(code, *_):
    counts[TARGETS[code]] += 1
    enter(code)


def collect(phase, info):
    if phase == "start":
        starts.gc_start = thread_time_ns()
    elif hasattr(starts, "gc_start"):
        totals["gc"] += thread_time_ns() - starts.gc_start
        counts["gc"] += 1


def usage():
    data = Path("/sys/fs/cgroup/cpu.stat").read_text().splitlines()
    return {key: int(value) for key, value in map(str.split, data)}


def start():
    global initial, payload_bytes, finish_timing
    if INTEGRATED:
        finish_timing = start_timing()
    if not INTEGRATED:
        async_batch.to_json = measure_payload
    sizes.clear()
    payload_bytes = 0
    counts.clear()
    totals.clear()
    monitoring.use_tool_id(TOOL, "game_load")
    monitoring.register_callback(TOOL, events.PY_START, begin)
    monitoring.register_callback(TOOL, events.PY_RESUME, enter)
    monitoring.register_callback(TOOL, events.PY_YIELD, leave)
    monitoring.register_callback(TOOL, events.PY_RETURN, leave)
    mask = events.PY_START | events.PY_RESUME | events.PY_YIELD | events.PY_RETURN
    for code in TARGETS:
        monitoring.set_local_events(TOOL, code, mask)
    gc.callbacks.append(collect)
    initial = usage()


def stop():
    final = usage()
    if not INTEGRATED:
        async_batch.to_json = encode
    gc.callbacks.remove(collect)
    monitoring.clear_tool_id(TOOL)
    monitoring.free_tool_id(TOOL)
    result = {
        "functions": {key: {"calls": counts[key], "cpu_ms": round(value / 1e6, 3)}
                      for key, value in totals.most_common()},
        "cgroup": {key: final[key] - value for key, value in initial.items()},
        "threads": len(os.listdir("/proc/self/task")),
    }
    if INTEGRATED:
        result["timing_ms"] = finish_timing()
    else:
        result["d1"] = {"batch_sizes": dict(sorted(sizes.items())), "request_bytes": payload_bytes}
    return result


fallback = []


def start_timing():
    import asyncio
    from time import monotonic

    loop = asyncio.get_running_loop()
    samples = defaultdict(list)
    original = GameClient.request, GameClient.acquire, GameResponse.read
    request, acquire, read = original

    def tick(due):
        nonlocal timer
        now = monotonic()
        samples["loop"].append(max(0, now - due))
        timer = loop.call_later(.02, tick, now + .02)

    async def measure_request(self, packet):
        start = monotonic()
        samples["queued"].append(int(self.slots.locked()))
        result = await request(self, packet)
        if b"/words HTTP/" in packet:
            samples["gateway"].append(monotonic() - start)
        return result

    async def measure_acquire(self):
        start = monotonic()
        result = await acquire(self)
        samples["acquire"].append(monotonic() - start)
        return result

    async def measure_reply(self, reader):
        start = monotonic()
        result = await read(self, reader)
        samples["reply"].append(monotonic() - start)
        return result

    fallback.clear()
    samples["fallback"] = fallback

    GameClient.request, GameClient.acquire, GameResponse.read = measure_request, measure_acquire, measure_reply
    timer = loop.call_later(.02, tick, monotonic() + .02)

    def finish():
        timer.cancel()
        GameClient.request, GameClient.acquire, GameResponse.read = original
        result = {}
        for name, values in samples.items():
            if name in ("queued", "fallback"):
                result[name] = [sum(values), len(values)]
                continue
            times = sorted(v * 1000 for v in values)
            result[name] = {p: round(times[(len(times) * p - 1) // 100], 4) for p in (50, 95, 99, 100)}
            result[name]["mean"] = round(sum(times) / len(times), 4)
        return result

    return finish
