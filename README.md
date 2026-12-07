# 해질녘

Next.js 웹과 FastAPI 게임 서버를 함께 개발하는 저장소입니다.

## 로컬 실행

mise와 GNU Make를 설치한 뒤 저장소 루트에서 실행합니다.

```sh
mise trust
make setup
make dev
```

[웹](http://localhost:3000)과 [API 문서](http://localhost:8000/docs)에서 확인할 수 있습니다. 포트를 바꾸려면 `PORT=3300 API_PORT=8300 make dev`, 테스트를 실행하려면 `make test`를 사용합니다.

## 인프라와 배포

![해질녘 인프라와 배포](docs/architecture/haejillyeok.svg)

[최초 인프라 설정 가이드](docs/infra-setup.md)
