import asyncio
import json

from pydantic_core import to_json
from sqlalchemy.sql.elements import TextClause

from storage.batch import BatchUncertain, batch_payload, written
from storage.batch_http import BatchHTTP

MAX_BATCH = 10
COLLECT_SECONDS = 0.010


class AsyncBatch:
    """이벤트 루프별로 D1 연결을 공유하고 같은 DB의 단일 갱신만 모은다."""

    url = "http://d1.internal/batch"
    headers = None

    def __init__(self):
        self.pending = {}
        self.running = set()
        self.supports_results = False
        self.shared_sql = False

    async def __aenter__(self):
        self.client = BatchHTTP(self.url, self.headers)
        return self

    async def __aexit__(self, *exc):
        for database, group in list(self.pending.items()):
            self._dispatch(database, group)
        await asyncio.gather(*self.running)
        self.client.close()

    async def post(self, payload: dict):
        return json.loads(await self.client.post(to_json(payload)))

    async def execute_atomic(self, database: str, statements: list[TextClause], params: dict) -> bool:
        """한 객실의 종료와 결과를 묶고 첫 갱신의 성공 여부를 확인한다."""
        payload = batch_payload(database, statements, params)
        try:
            return written(await self.post(payload))
        except (OSError, ValueError) as exc:
            raise BatchUncertain() from exc

    async def _send(self, database, statements):
        payload = {"database": database, "batch": statements, "individual": True}
        if self.shared_sql and len(statements) > 1:
            sql = statements[0]["sql"]
            if all(item["sql"] == sql for item in statements):
                payload["sharedSql"] = sql
                payload["batch"] = [item["params"] for item in statements]

        try:
            result = await self.post(payload)
        except (BatchUncertain, OSError, ValueError) as exc:
            # Worker가 교체됐을 수 있다. 다음 요청에서만 지원 여부를 다시 확인한다.
            self.shared_sql = self.supports_results = False
            raise BatchUncertain() from exc

        # 구버전 Worker는 첫 문장의 결과만 돌려준다. 확인 전에는 한 문장씩 전송한다.
        self.shared_sql = self.supports_results = False
        if isinstance(result, dict) and "results" in result:
            flags = result["results"]
            if not isinstance(flags, list) or len(flags) != len(statements) or not all(type(v) is bool for v in flags):
                raise BatchUncertain()
            self.supports_results = True
            self.shared_sql = result.get("sharedSql") is True
            return flags
        if len(statements) != 1:
            raise BatchUncertain()
        return [written(result)]

    async def execute(self, database: str, statement: TextClause, params: dict) -> bool:
        item = batch_payload(database, [statement], params)["batch"][0]
        if not self.supports_results:
            return (await self._send(database, [item]))[0]

        loop = asyncio.get_running_loop()
        result = loop.create_future()
        group = self.pending.setdefault(database, [])
        if not group:
            loop.call_later(COLLECT_SECONDS, self._dispatch, database, group)
        group.append((item, result))
        if len(group) == MAX_BATCH:
            self._dispatch(database, group)
        return await result

    def _dispatch(self, database, group):
        if self.pending.get(database) is not group:
            return
        del self.pending[database]
        task = asyncio.create_task(self._flush(database, group), eager_start=True)
        self.running.add(task)
        task.add_done_callback(self.running.discard)

    async def _flush(self, database, group):
        try:
            flags = await self._send(database, [item for item, _ in group])
        except Exception as exc:
            for _, result in group:
                if not result.done():
                    error = BatchUncertain()
                    error.__cause__ = exc
                    result.set_exception(error)
            return

        for (_, result), flag in zip(group, flags, strict=True):
            if not result.done():
                result.set_result(flag)
