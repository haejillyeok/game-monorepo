"""전용 D1에서만 명시적으로 실행한다."""
import os
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from bootstrap.users import get_user_repository
from domains.users.domain.user import User
from storage.database import get_engine
from test_room_repository import check_room_state


def test_live_d1(monkeypatch):
    for key in ("D1_ACCOUNT_ID", "DATABASE_ID", "D1_API_TOKEN"):
        value = os.getenv(f"TEST_{key}")
        if not value:
            pytest.fail(f"TEST_{key} 환경변수가 필요합니다.")
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("DB_BACKEND", "d1")
    get_engine.cache_clear()
    engine = get_engine()
    key = f"test-{uuid4()}"
    try:
        check_room_state(engine, key)
        with Session(engine) as session:
            repo = get_user_repository(session)
            repo.save(User(key, "민지"))
            repo.save(User(key, "수민"))
            assert repo.find_by_id(key) == User(key, "수민")
    finally:
        try:
            with engine.begin() as conn:
                conn.execute(text("DELETE FROM room_states WHERE room_id = :id"), {"id": key})
                conn.execute(text("DELETE FROM users WHERE id = :id"), {"id": key})
        finally:
            engine.dispose()
            get_engine.cache_clear()
