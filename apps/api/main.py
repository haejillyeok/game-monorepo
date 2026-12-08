from fastapi import APIRouter, FastAPI

from domains.users.presentation.router import router as users_router

app = FastAPI(
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    swagger_ui_oauth2_redirect_url="/api/docs/oauth2-redirect",
)

v1 = APIRouter(prefix="/v1")
v1.include_router(users_router)


@v1.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(v1, prefix="/api")
