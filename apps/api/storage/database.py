from functools import cache

from sqlalchemy import URL, Engine, create_engine, event

from config import Settings


@cache
def get_engine() -> Engine:
    settings = Settings()
    if settings.db_backend == "sqlite":
        url = URL.create(
            "sqlite",
            database=settings.sqlite_path.as_uri(),
            query={"mode": "rw", "uri": "true"},
        )
    else:
        assert settings.d1_api_token is not None
        url = URL.create(
            "cloudflare_d1",
            username=settings.d1_account_id,
            password=settings.d1_api_token.get_secret_value(),
            host=settings.database_id,
        )
        # D1 연결마다 HTTP 클라이언트가 있다. 부하가 몰려도 임시 연결을 반복 생성하지 않는다.
        return create_engine(url, pool_size=5, max_overflow=0)

    engine = create_engine(url)
    event.listen(engine, "connect", _enable_foreign_keys)
    return engine


def _enable_foreign_keys(connection, _):
    connection.execute("PRAGMA foreign_keys = ON")
