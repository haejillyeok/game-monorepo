"""내부 텍스트 추론 서버. 모델은 프로세스를 시작할 때 한 번 불러온다."""
import os
from importlib import import_module
from threading import Lock

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    prompt: str = Field(min_length=1)


class Output(BaseModel):
    text: str


def create_app() -> FastAPI:
    module, _, function = os.environ.get("AI_MODEL", "").partition(":")
    if not module or not function:
        raise RuntimeError("AI_MODEL에 모듈명:함수명을 지정하세요.")

    infer = getattr(import_module(module), function)
    if not callable(infer):
        raise TypeError("AI_MODEL이 가리키는 추론 함수를 확인하세요.")

    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    model_lock = Lock()

    @app.post("/infer")
    def predict(body: Input) -> Output:
        # 단일 모델이 사용 중이면 오래된 요청을 쌓지 않는다.
        if not model_lock.acquire(blocking=False):
            raise HTTPException(503, "모델이 다른 요청을 처리하고 있습니다.")
        try:
            return Output(text=infer(body.prompt))
        finally:
            model_lock.release()

    return app
