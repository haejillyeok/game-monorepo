import atexit
from functools import lru_cache
from http.client import HTTPConnection, HTTPException
from queue import Empty, Full, LifoQueue
from time import monotonic

import httpx
from sqlalchemy import text
from sqlalchemy.dialects import sqlite
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import TextClause


class BatchUncertain(RuntimeError):
    """Worker에서 저장 결과를 받지 못했다."""


class BatchTransport(httpx.BaseTransport):
    """단일 내부 HTTP 주소에만 연결하며 전송 오류가 나도 쓰기를 반복하지 않는다."""

    def __init__(self):
        self.idle = LifoQueue(maxsize=10)

    def _borrow(self, url):
        while True:
            try:
                expires, connection = self.idle.get_nowait()
            except Empty:
                return HTTPConnection(url.host, url.port, timeout=10)
            if (expires > monotonic() and connection.host == url.host
                    and connection.port == (url.port or 80)):
                return connection
            connection.close()

    def handle_request(self, request):
        connection = self._borrow(request.url)
        try:
            connection.request("POST", request.url.path, request.content, dict(request.headers))
            with connection.getresponse() as response:
                body = response.read()
                status = response.status
        except (HTTPException, OSError) as exc:
            connection.close()
            raise httpx.TransportError("D1 내부 요청 실패", request=request) from exc

        if connection.sock is not None:
            try:
                self.idle.put_nowait((monotonic() + 4, connection))
            except Full:
                connection.close()
        return httpx.Response(status, content=body, request=request)

    def close(self):
        while True:
            try:
                self.idle.get_nowait()[1].close()
            except Empty:
                return


# 이 클라이언트는 프로세스 안에서 내부 D1 배치 요청에만 사용한다.
_client = httpx.Client(transport=BatchTransport(), trust_env=False, timeout=10, headers={"Accept-Encoding": "identity"})
atexit.register(_client.close)


@lru_cache(maxsize=16)
def _compile(sql: str) -> tuple[str, tuple[str, ...]]:
    query = text(sql).compile(dialect=sqlite.dialect(paramstyle="qmark"))
    return query.string, tuple(query.positiontup or ())


def execute_batch(session: Session, statements: list[TextClause], params: dict) -> bool:
    """첫 문장의 RETURNING 결과로 저장 여부를 판단한다."""
    engine = session.get_bind()
    if engine.dialect.name == "sqlite":
        connection = session.connection()
        # 첫 쓰기 전에 SAVEPOINT를 열면 RELEASE가 바깥 트랜잭션까지 커밋할 수 있다.
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN")
        with connection.begin_nested():
            if connection.execute(statements[0], params).scalar_one_or_none() is None:
                return False
            for statement in statements[1:]:
                connection.execute(statement, params)
        return True

    try:
        response = _client.post(
            "http://d1.internal/batch",
            json=batch_payload(engine.url.host, statements, params),
        )
        response.raise_for_status()
        result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise BatchUncertain() from exc
    return written(result)


def batch_payload(database: str, statements: list[TextClause], params: dict) -> dict:
    batch = []
    for statement in statements:
        sql, keys = _compile(statement.text)
        batch.append({"sql": sql, "params": [params[key] for key in keys]})

    return {"database": database, "batch": batch}


def written(result: object) -> bool:
    if not isinstance(result, dict) or not isinstance(result.get("written"), bool):
        raise BatchUncertain()
    return result["written"]
