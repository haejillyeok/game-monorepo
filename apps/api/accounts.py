"""통합 컨테이너의 외부 HTTP와 WebSocket 진입점. 객실 처리와 복구는 Go에서만 실행한다."""
import os
from contextlib import asynccontextmanager
from importlib.util import find_spec

from fastapi import APIRouter, Depends, FastAPI

from bootstrap.game_gateway import GameClient, GameGateway
from bootstrap.auth import require_guest
from bootstrap.responses import register_error_handlers
from bootstrap.users import get_guest_tokens
from domains.users.presentation.router import protected_router, router


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = GameClient(os.environ["GAME_SOCKET"])
    try:
        yield {"guest_tokens": get_guest_tokens(), "game": client}
    finally:
        client.close()


def telemetry_settings():
    # 계측을 설정하지 않은 lite 이미지에서는 요청마다 세 공급자를 조회하지 않는다.
    if find_spec("opentelemetry.sdk") or any(k.startswith(("OTEL_", "FASTAPI_OTEL_")) for k in os.environ):
        return {}
    return {"tracing": False, "metrics": False, "logs": False}


app = FastAPI(
    telemetry=telemetry_settings(),
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    swagger_ui_oauth2_redirect_url="/api/docs/oauth2-redirect",
)
app.add_middleware(GameGateway)
register_error_handlers(app)
v1 = APIRouter()
v1.include_router(protected_router, dependencies=[Depends(require_guest)])
v1.include_router(router)


@v1.get("/health")
def health():
    return {"status": "ok"}


app.include_router(v1, prefix="/api/v1")


def schema():
    # 기존 HTTP 계약을 문서로만 사용한다. 해당 앱의 lifespan은 시작하지 않는다.
    from main import app as contracts

    return contracts.openapi()


app.openapi = schema


@app.get("/api/asyncapi.json", include_in_schema=False)
def asyncapi():
    from main import asyncapi as contracts

    return contracts()
