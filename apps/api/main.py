from fastapi import FastAPI

from domains.users.presentation.router import router as users_router

app = FastAPI()
app.include_router(users_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
