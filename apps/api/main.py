from fastapi import APIRouter, Depends, FastAPI

from bootstrap.auth import require_guest
from bootstrap.lifespan import lifespan
from bootstrap.responses import register_error_handlers
from domains.rooms.presentation.asyncapi import room_asyncapi
from domains.rooms.presentation.router import register_word_route, router as rooms_router
from domains.rooms.presentation.socket import router as socket_router
from domains.users.presentation.router import protected_router as account_router
from domains.users.presentation.router import router as users_router

V1_PREFIX = "/api/v1"

app = FastAPI(
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    swagger_ui_oauth2_redirect_url="/api/docs/oauth2-redirect",
)

register_error_handlers(app)

protected = APIRouter(dependencies=[Depends(require_guest)])
protected.include_router(account_router)
protected.include_router(rooms_router)
protected.include_router(socket_router)

v1 = APIRouter()
v1.include_router(protected)
v1.include_router(users_router)


@v1.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


register_word_route(app.router, V1_PREFIX)
app.include_router(v1, prefix=V1_PREFIX)


@app.get("/api/asyncapi.json", include_in_schema=False)
def asyncapi():
    address = app.url_path_for("room_websocket", room_id="{room_id}")
    return room_asyncapi(str(address))
