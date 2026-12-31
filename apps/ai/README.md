# Python 추론 서버

내부 요청 `POST /infer` 하나만 처리한다. `{"prompt":"..."}`에서 문자열을 꺼내 모델에 전달하고 `{"text":"..."}`로 응답한다. 모델이 이미 추론 중이면 503을 반환한다. 모델을 지정하지 않으면 기동하지 않는다.

모델과 가중치는 포함하지 않는다. 사용할 모델의 의존성을 이 프로젝트에 설치하고 Python 모듈에 동기 함수 `generate(prompt: str) -> str`를 제공한다. 모델은 모듈을 불러올 때 한 번 초기화한다. 예를 들어 `apps/ai/my_model.py`의 `generate`를 쓴다면 이 디렉터리에서 실행한다.

```sh
AI_MODEL=my_model:generate uv run --locked uvicorn server:create_app --factory --host 127.0.0.1 --port 8001
```

외부 Worker에 이 경로를 공개하지 않는다. 게임 DB나 게스트 세션을 사용하지 않는다. [Rust 서버](../api/docs/adr/0061-rust-api.md)가 게임 규칙과 기한을 관리한다. 사람끼리 하는 모드에서는 이 서버를 실행할 필요가 없다.

모델 없이 서버 계약만 검사하려면 `uv run --locked python -m pytest -q`를 실행한다.
