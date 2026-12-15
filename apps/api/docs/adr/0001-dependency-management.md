# 0001 FastAPI 의존성 조립

DB 연결 방식이나 저장소 구현이 바뀌어도 라우터를 수정하지 않도록 [bootstrap/](../../bootstrap/users.py)에서 요청 세션에 연결된 저장소와 트랜잭션을 [서비스](0012-application-services.md)에 주입한다. [라우터](../../domains/users/presentation/router.py)는 서비스를 주입받고 테스트에서는 FastAPI 의존성을 교체할 수 있다.
