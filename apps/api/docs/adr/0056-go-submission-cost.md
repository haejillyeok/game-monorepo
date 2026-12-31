# 0056 판 저장과 복원에 같은 상태 검사를 사용한다

> [0061 Rust API](0061-rust-api.md) 전환 전의 기록이다. 구현 링크는 당시 버전을 가리킨다.

[저장 전 검사](0041-game-state-validation.md), [D1 묶음 전송](0052-d1-batch-transport.md), [반복 작업 절감](0053-word-and-socket-cpu.md)과 [Go 통합 배포](0055-go-game-server.md)의 후속 결정이다.

## 직렬화와 검증

기존 구현은 매 입력마다 판 전체를 JSON으로 만든 직후 같은 자료를 다시 읽었다. 처리 이력이 길수록 반복되는 배열 해석과 메모리 할당이 늘었다.

- [게임 계약](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/games/contracts.go)의 `Rules.Encode`와 `Rules.Restore`가 [같은 검사](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/games/wordchain/restore.go)를 호출한다. 저장할 때는 규칙 인스턴스와 판의 타입을 확인하고 상태와 이력을 검증한 다음 한 번 직렬화한다. DB에서 읽을 때는 필수 필드와 자료형을 먼저 확인한다. 처리 이력은 기존 세 칸짜리 배열 형식을 유지한다.
- [객실 저장소](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/rooms/repository.go)는 객실 상태와 판 ID, 종료 여부를 대조한다. 이전 버전과 판 데이터, 참가 순서와 활성 계정 조건이 그대로일 때만 제출을 반영한다. 저장이 확인되기 전에는 소켓에 새 화면을 전송하지 않는다.
- [검사 테스트](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/games/wordchain/match_test.go)는 중복 이력이나 잘못된 퇴장, 마감 누락 등 같은 손상을 저장과 복원 모두에서 거부하는지 확인한다. [호환성 테스트](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/tests/test_go_migration.py)는 Python과 Go가 같은 판을 읽고 쓰는지 확인한다.

## 반복 요청과 전송

- [사전](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/games/wordchain/lexicon.go)은 읽기 전용 색인에서 확인한 명사를 최대 2,048개까지 보관한다. 앞서 쓴 단어에 따라 달라지는 판정은 단어 하나만으로 재사용하지 않는다. 검증한 단어열은 최대 256개 보관하고 구분자가 들어간 입력은 조회 전에 거부한다.
- [게스트 인증](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/transport/auth.go)은 4인 객실 32개를 초과해도 같은 사용자가 반복해서 서명을 검증하는 비용을 줄이기 위해 캐시 상한을 128개에서 512개로 올렸다. 발급 시각과 만료 확인은 매번 수행한다.
- [공개 화면](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/rooms/snapshot.go)은 같은 판 상태와 남은 밀리초가 일치할 때 직렬화된 바이트를 재사용한다. 다른 소켓이 아직 전송 중일 수 있으므로 반환한 버퍼는 수정하지 않는다.
- [D1](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/game/internal/storage/d1.go)은 단일 갱신을 모을 때 이미 전송 중인 묶음이 있으면 8ms, 없으면 3ms 타이머를 건다. 10건이 모이면 즉시 전송한다. CPU 할당량을 모두 사용하면 타이머 실행이 늦어질 수 있다. 묶음마다 각 문장의 결과를 원래 객실에 돌려주며, 잘못된 응답을 받으면 쓰기 결과를 재조회한다.

[부하 테스트](../../../../docs/load-test.md)는 저장 준비 비용과 사용자가 경험하는 응답 시간을 따로 비교한다. 운영 사양이나 D1 지연이 바뀌면 같은 기준으로 다시 측정한다.
