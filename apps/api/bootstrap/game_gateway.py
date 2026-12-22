"""FastAPI의 객실 경계. 인증, 참가 자격과 게임 규칙은 Go가 처리한다."""
import asyncio
from functools import lru_cache
from urllib.parse import quote

import httptools
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send
from starlette.websockets import WebSocket

from bootstrap.game_stream import room_socket

ROOMS = "/api/v1/rooms"
BODY_LIMIT = 1 << 20
RESPONSE_LIMIT = 8 << 20
NO_CONTENT = Response(status_code=204)
EMPTY_REPLY = b"HTTP/1.1 204 No Content\r\n\r\n"


class GameResponse:
    """내부 HTTP 응답의 본문과 공개 API에 필요한 헤더만 받는다."""

    def on_header(self, name: bytes, value: bytes):
        key = name.lower()
        if key in (b"content-type", b"cache-control", b"allow"):
            self.headers[key.decode("ascii")] = value.decode("latin-1")

    def on_body(self, data: bytes):
        if len(self.body) + len(data) > RESPONSE_LIMIT:
            raise ValueError("객실 응답 크기 초과")
        self.body.extend(data)

    def on_message_complete(self):
        # feed_data가 반환된 뒤에는 파서가 다음 응답을 위해 연결 상태를 초기화한다.
        self.reusable = self.parser.should_keep_alive()
        self.complete = True

    async def read(self, reader):
        data = await reader.read(65536)
        if data == EMPTY_REPLY:
            self.reusable = True
            return NO_CONTENT

        self.body = bytearray()
        self.headers = {}
        self.complete = False
        self.parser = httptools.HttpResponseParser(self)
        try:
            while True:
                if not data:
                    raise ConnectionError("객실 응답 중 연결 종료")
                self.parser.feed_data(data)
                if self.complete:
                    break
                data = await reader.read(65536)
            status = self.parser.get_status_code()
        finally:
            # 파서가 콜백 객체를 참조하므로 오류와 취소 때도 순환 참조를 끊는다.
            del self.parser
        if status == 204 and not self.headers:
            return NO_CONTENT
        return Response(bytes(self.body), status, self.headers)


class GameClient:
    """요청 하나가 응답을 모두 읽을 때까지 연결을 독점한다. 쓰기를 자동 재시도하지 않는다."""

    def __init__(self, path: str):
        self.path = path
        self.slots = asyncio.Semaphore(64)
        self.idle = []

    def close(self):
        for _, writer, _ in self.idle:
            writer.close()
        self.idle.clear()

    async def acquire(self):
        now = asyncio.get_running_loop().time()
        while self.idle:
            reader, writer, expires = self.idle.pop()
            if now < expires and not reader.at_eof() and not writer.is_closing():
                return reader, writer
            writer.close()
        return await asyncio.open_unix_connection(self.path)

    async def request(self, packet):
        async with asyncio.timeout(25), self.slots:
            reader, writer = await self.acquire()
            reply = GameResponse()
            try:
                writer.write(packet)
                await writer.drain()
                response = await reply.read(reader)
            except BaseException:
                writer.close()
                raise
            if reply.reusable:
                self.idle.append((reader, writer, asyncio.get_running_loop().time() + 45))
            else:
                writer.close()
            return response


def request_line(method: str, path: str) -> bytes:
    verb = method.encode("ascii")
    if not verb.isalpha():
        raise ValueError
    return verb + b" " + quote(path, safe="/").encode("ascii")


cached_request_line = lru_cache(maxsize=256)(request_line)


def room_packet(scope: Scope, body: bytes | bytearray) -> bytes:
    # 짧은 경로와 메서드만 재사용한다. 쿼리와 쿠키, 본문은 매 요청에서 새로 읽는다.
    method, path = scope["method"], scope["path"]
    build = cached_request_line if len(path) <= 128 and len(method) <= 12 else request_line
    line = build(method, path)
    if query := scope["query_string"]:
        if b"\r" in query or b"\n" in query or b" " in query:
            raise ValueError
        line += b"?" + query

    cookie = b"; ".join([v for k, v in scope["headers"] if k == b"cookie"])
    if b"\r" in cookie or b"\n" in cookie:
        raise ValueError
    return b"".join((line, b" HTTP/1.1\r\nHost: game\r\nCookie: ", cookie,
                     b"\r\nContent-Type: application/json\r\nContent-Length: ", str(len(body)).encode(), b"\r\n\r\n", body))


async def room_http(client: GameClient, scope: Scope, receive: Receive):
    if scope["method"] == "HEAD":
        return Response(status_code=405)

    body = b""
    while True:
        message = await receive()
        if message["type"] == "http.disconnect":
            return None
        if len(body) + len(message["body"]) > BODY_LIMIT:
            return JSONResponse({"error": {"code": "INVALID_REQUEST", "detail": "요청이 너무 큽니다."}}, 413)
        if not body:
            body = message["body"]
        else:
            if isinstance(body, bytes):
                body = bytearray(body)
            body.extend(message["body"])
        if not message.get("more_body"):
            break

    try:
        packet = room_packet(scope, body)
    except ValueError:
        return JSONResponse({"error": {"code": "INVALID_REQUEST", "detail": "잘못된 요청입니다."}}, 400)
    try:
        return await client.request(packet)
    except (OSError, httptools.HttpParserError, ValueError):
        return JSONResponse({"error": {"code": "INTERNAL_ERROR", "detail": "객실 서버의 응답을 확인하지 못했습니다."}}, 502)


class GameGateway:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        path = scope.get("path", "")
        if path != ROOMS and not path.startswith(ROOMS + "/"):
            return await self.app(scope, receive, send)

        client = scope["state"]["game"]
        if scope["type"] == "websocket":
            return await room_socket(client.path, WebSocket(scope, receive, send))
        response = await room_http(client, scope, receive)
        if response is not None:
            await response(scope, receive, send)
