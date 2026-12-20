"""컨테이너 내부의 D1 배치 주소에만 쓰는 HTTP/1.1 연결."""
import asyncio
from time import monotonic
from urllib.parse import urlsplit

import httptools

from storage.batch import BatchUncertain

MAX_REPLY_BYTES = 64 * 1024
MAX_CONNECTIONS = 10


class _Reply:
    def __init__(self):
        self.body = bytearray()
        self.complete = False
        self.keep_alive = False

    def on_message_begin(self):
        if self.complete:
            raise BatchUncertain()

    def on_body(self, chunk):
        self.body.extend(chunk)

    def on_message_complete(self):
        self.complete = True
        # 콜백이 끝나면 파서는 이미 다음 메시지를 기다리는 상태다.
        self.keep_alive = self.parser.should_keep_alive()

    async def read(self, reader):
        self.parser = httptools.HttpResponseParser(self)
        try:
            # 결과는 최대 10개의 참거짓 값이다. 헤더와 청크 경계를 포함해 제한한다.
            remaining = MAX_REPLY_BYTES
            while remaining and not self.complete:
                chunk = await reader.read(min(8192, remaining))
                if not chunk:
                    raise BatchUncertain()
                remaining -= len(chunk)
                self.parser.feed_data(chunk)
            if not self.complete or self.parser.get_status_code() != 200:
                raise BatchUncertain()
            return self.body
        finally:
            del self.parser


class BatchHTTP:
    def __init__(self, url: str, headers: dict | None):
        endpoint = urlsplit(url)
        if (endpoint.scheme != "http" or endpoint.path != "/batch" or not endpoint.hostname
                or endpoint.username is not None or endpoint.query or endpoint.fragment):
            raise ValueError("D1 배치 주소를 확인하세요.")
        self.host, self.port = endpoint.hostname, endpoint.port or 80
        if headers and any(k != "x-load-key" or not v.isalnum() for k, v in headers.items()):
            raise ValueError("로컬 계측 헤더를 확인하세요.")
        extra = "".join(f"{k}: {v}\r\n" for k, v in (headers or {}).items())
        self.prefix = (
            f"POST /batch HTTP/1.1\r\nHost: {endpoint.netloc}\r\n"
            f"Content-Type: application/json\r\nAccept-Encoding: identity\r\n{extra}Content-Length: "
        ).encode("ascii")
        self.idle = []
        self.slots = asyncio.Semaphore(MAX_CONNECTIONS)

    async def _borrow(self):
        while self.idle:
            expiry, reader, writer = self.idle.pop()
            if expiry > monotonic() and not reader.at_eof() and not writer.is_closing():
                return reader, writer
            writer.close()
        return await asyncio.open_connection(self.host, self.port)

    async def post(self, body: bytes) -> bytearray:
        # 요청마다 연결을 독점한다. 전송을 시작한 뒤에는 재시도하지 않는다.
        try:
            async with asyncio.timeout(10), self.slots:
                reader, writer = await self._borrow()
                reusable = False
                try:
                    writer.write(self.prefix + str(len(body)).encode("ascii") + b"\r\n\r\n" + body)
                    await writer.drain()
                    reply = _Reply()
                    data = await reply.read(reader)
                    if reply.keep_alive:
                        self.idle.append((monotonic() + 4, reader, writer))
                        reusable = True
                    return data
                finally:
                    if not reusable:
                        writer.close()
        except (OSError, httptools.HttpParserError, httptools.HttpParserUpgrade) as exc:
            raise BatchUncertain() from exc

    def close(self):
        for _, _, writer in self.idle:
            writer.close()
        self.idle.clear()
