from functools import cache

from sqlalchemy import URL, Engine, create_engine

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
    return create_engine(url)
