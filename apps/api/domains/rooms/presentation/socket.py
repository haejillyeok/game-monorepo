import asyncio
import json
import logging

from anyio import CancelScope
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from bootstrap.auth import CurrentUser
from bootstrap.connections import room_connection, send_chat, snapshot
from domains.errors import DomainError
from domains.rooms.application.presence import Membership, RoomListener
from domains.rooms.application.query import RoomDetail
from domains.rooms.domain.errors import NotInRoomError, RoomNotFoundError
from domains.rooms.presentation.asyncapi import PING, PONG, ChatResult, ChatSend, RoomChat, RoomSnapshot

logger = logging.getLogger(__name__)
router = APIRouter()
PING_SECONDS = 5
PONG_TIMEOUT = 10


async def handle_chat(socket: WebSocket, key: Membership, token: RoomListener, public_id: str, raw: str):
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return False
    if not isinstance(data, dict) or data.get("type") != "chat.send":
        return False

    request_id = data.get("request_id")
    try:
        command = ChatSend.model_validate(data)
    except ValidationError:
        if type(request_id) is not int or not 1 <= request_id < 2**53:
            request_id = None
        code = "INVALID_REQUEST"
    else:
        try:
            code = await asyncio.to_thread(
                send_chat, socket.state.presence, key, token, public_id, command.text,
            )
        except DomainError as exc:
            code = exc.code
        except Exception:
            logger.exception("객실 채팅 처리 실패")
            code = "INTERNAL_ERROR"

    await socket.send_text(ChatResult(request_id=request_id, code=code).model_dump_json())
    return True


async def receive_room_events(
    socket: WebSocket, key: Membership, token: RoomListener, public_id: str,
    started: asyncio.Event, changed: asyncio.Event,
):
    loop = asyncio.get_running_loop()
    awaiting_pong = True
    await socket.send_text(PING)
    deadline = loop.time() + PONG_TIMEOUT
    while True:
        # 채팅을 받아도 다음 ping 시각과 pong 기한은 연장하지 않는다.
        try:
            async with asyncio.timeout_at(deadline):
                if loop.time() >= deadline:
                    raise TimeoutError
                message = await socket.receive()
        except TimeoutError:
            if awaiting_pong:
                return 1001
            await socket.send_text(PING)
            awaiting_pong = True
            deadline = loop.time() + PONG_TIMEOUT
            continue

        if message["type"] == "websocket.disconnect":
            return None
        raw = message.get("text")
        if raw == PONG and awaiting_pong:
            awaiting_pong = False
            deadline = loop.time() + PING_SECONDS
            if not started.is_set():
                started.set()
                changed.set()
        elif not started.is_set() or not raw or len(raw) > 4096:
            return 1008
        elif not await handle_chat(socket, key, token, public_id, raw):
            return 1008


def encode_snapshot(detail) -> str:
    return RoomSnapshot(data=detail).model_dump_json()


def prepare_frame(detail: RoomDetail):
    frame = encode_snapshot(detail)
    if detail.game is None or detail.remaining_ms() is None:
        return lambda: frame

    # 공개 상태가 마지막 필드일 때만 원본 JSON 끝에 서버 시계를 추가한다.
    if "remaining_ms" in detail.game.state or not frame.endswith("}}}}"):
        return lambda: encode_snapshot(detail.for_delivery())
    prefix = frame[:-4] + ',"remaining_ms":'
    last_ms, last_frame = None, frame

    def render():
        nonlocal last_ms, last_frame
        remaining = detail.remaining_ms()
        if remaining != last_ms:
            last_frame = prefix + str(remaining) + "}}}}"
            last_ms = remaining
        return last_frame

    return render


async def load_frame(socket: WebSocket, key: Membership, token: RoomListener):
    presence = socket.state.presence
    frame = presence.cached_game_frame(key, token, prepare_frame)
    if frame is not None:
        return frame

    # 캐시가 비어 있으면 같은 객실의 첫 연결만 작업 스레드에서 조회한다.
    locks = socket.state.snapshot_locks
    lock = locks.setdefault(key[0], asyncio.Lock())
    async with lock:
        frame = presence.cached_game_frame(key, token, prepare_frame)
        if frame is not None:
            return frame
        return encode_snapshot(await asyncio.to_thread(snapshot, presence, key, token))


async def send_room_events(
    socket: WebSocket, key: Membership, token: RoomListener,
    changed: asyncio.Event, started: asyncio.Event,
):
    presence = socket.state.presence
    previous = None
    while True:
        await changed.wait()
        if not presence.connected(key, token):
            return 1000
        # 조회 중 발생한 변경은 다음 조회에 반영한다.
        changed.clear()
        if not started.is_set():
            continue
        # 전송 중 새 채팅이 들어와도 상태 갱신을 계속 미루지 않는다.
        pending = len(token.messages) if previous is not None else 0
        for _ in range(pending):
            if not presence.connected(key, token):
                return 1000
            await socket.send_text(RoomChat(data=token.messages.popleft()).model_dump_json())
        if not token.snapshot_due:
            continue
        token.snapshot_due = False
        try:
            frame = await load_frame(socket, key, token)
        except (NotInRoomError, RoomNotFoundError):
            return 1000
        except Exception:
            logger.exception("객실 상태 조회 실패")
            return 1011
        if not presence.connected(key, token):
            return 1000
        if frame != previous:
            await socket.send_text(frame)
            previous = frame
        if token.messages:
            changed.set()


@router.websocket("/rooms/{room_id}/ws")
async def room_websocket(socket: WebSocket, room_id: str, user: CurrentUser):
    key = room_id, user.id
    async with room_connection(socket, key) as connection:
        if connection is None:
            return
        token, changed = connection
        started = asyncio.Event()
        tasks = [
            asyncio.create_task(receive_room_events(socket, key, token, user.public_id, started, changed)),
            asyncio.create_task(send_room_events(socket, key, token, changed, started)),
        ]
        try:
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                code = next(task for task in tasks if task in done).result()
            finally:
                for task in tasks:
                    task.cancel()
                with CancelScope(shield=True):
                    await asyncio.gather(*tasks, return_exceptions=True)
            if code is not None:
                await socket.close(code=code)
        except (WebSocketDisconnect, OSError):
            pass
