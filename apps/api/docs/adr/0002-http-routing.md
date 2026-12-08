# 0002 HTTP 경로와 버전 관리

로컬 FastAPI와 운영 Worker를 거치는 요청이 같은 URL에 도달해야 한다. FastAPI 진입점에서 공통 경로 `/api`와 버전 `/v1`을 한 번씩 붙이고, 개별 라우터는 자신이 담당하는 하위 경로만 선언한다. Worker는 요청 경로를 그대로 컨테이너에 전달한다. [앱 진입점](../../main.py), [운영 Worker](../../../../infra/deploy/web/worker.mjs)

상태 확인은 `/api/v1/health`에 등록한다. 버전별 경로 목록은 `/api/openapi.json`으로 제공하며 Swagger UI는 `/api/docs`에서 연다. [상태 확인 테스트](../../tests/test_health.py)
