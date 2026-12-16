import httpx
from sqlalchemy.dialects import sqlite
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import TextClause


class BatchUncertain(RuntimeError):
    """Worker에서 저장 결과를 받지 못했다."""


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

    batch = []
    for statement in statements:
        query = statement.compile(dialect=sqlite.dialect(paramstyle="qmark"))
        batch.append({"sql": query.string, "params": [params[key] for key in query.positiontup]})

    try:
        with httpx.Client(trust_env=False, timeout=10) as client:
            response = client.post(
                "http://d1.internal/batch",
                json={"database": engine.url.host, "batch": batch},
            )
        response.raise_for_status()
        result = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise BatchUncertain() from exc
    if not isinstance(result, dict) or not isinstance(result.get("written"), bool):
        raise BatchUncertain()
    return result["written"]
