from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy.orm import Session, SessionTransactionOrigin


@contextmanager
def transaction(session: Session) -> Generator[None]:
    current = session.get_transaction()
    if current is None:
        with session.begin():
            yield
        return

    # 명시적으로 시작한 트랜잭션은 호출자가 끝낸다.
    if current.origin != SessionTransactionOrigin.AUTOBEGIN or session.in_nested_transaction():
        yield
        return

    # 앞선 조회로 시작된 트랜잭션은 가장 바깥의 서비스가 맡는다.
    if session.info.get("service_transaction") is current:
        yield
        return

    session.info["service_transaction"] = current
    try:
        with current:
            yield
    finally:
        session.info.pop("service_transaction", None)
