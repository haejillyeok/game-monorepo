from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


API_DIR = Path(__file__).resolve().parent
REPO_ROOT = API_DIR.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=API_DIR / ".env", env_file_encoding="utf-8", env_ignore_empty=True,
        extra="ignore", hide_input_in_errors=True,
    )

    api_port: int = Field(default=8000, ge=1, le=65535)
    db_backend: Literal["sqlite", "d1"] = "sqlite"
    game_sqlite_path: Path = Path("db/data/game.sqlite3")
    d1_account_id: str | None = None
    database_id: str | None = None
    d1_api_token: SecretStr | None = None

    @property
    def sqlite_path(self) -> Path:
        return (REPO_ROOT / self.game_sqlite_path).resolve()

    @model_validator(mode="after")
    def validate_d1(self) -> Self:
        if self.db_backend == "d1" and not all((self.d1_account_id, self.database_id, self.d1_api_token)):
            raise ValueError("D1 연결에는 D1_ACCOUNT_ID, DATABASE_ID, D1_API_TOKEN이 필요합니다.")
        return self
