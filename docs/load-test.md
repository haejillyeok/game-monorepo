# lite 서버 부하 테스트

> 이 문서는 [FastAPI와 Go를 함께 실행한 버전](https://github.com/haejillyeok/game-monorepo/blob/22ae2df7072056171112f9558ba7b870485bbffd/apps/api/Dockerfile)의 기록이다. 현재 서버의 측정값과 재현 방법은 [Rust 부하 시험](load-rust.md)에서 확인한다.

**변경 후 4인 객실 22개까지 10회 모두 `all_p95`가 500ms 이내였다.** 단어 제출부터 HTTP 응답과 네 명의 상태 확인이 모두 끝날 때까지 걸린 시간의 P95다. 20개 객실에서 이 지표의 중앙값은 344ms에서 190ms로, HTTP 응답 P95 중앙값은 341ms에서 179ms로 줄었다.

**운영 시작점은 10개 객실**을 권장한다. 게임 중 CPU 사용률 중앙값이 10개에서 73%, 15개에서 93%, 22개에서 99%였다. 입장과 채팅이 겹치거나 원격 D1이 늦어질 때를 고려했다.

![저장 이력 변경 전후 HTTP P95 중앙값](load/repeat/response.svg)

## 25개부터 지연이 불안정하다

25개에서 `all_p95` 중앙값은 418ms에서 320ms로 줄었지만 500ms를 넘은 회차는 2회에서 4회로 늘었다. 30개에서는 중앙값이 454ms에서 647ms로 늘었고, 기준을 통과한 회차는 10회 중 7회에서 2회로 줄었다. 추가 시험에서는 35개와 40개 모두 완주했지만 10회 내내 500ms를 넘었다.

아래 그래프는 HTTP 응답만 측정한 `http_p95`의 분포다.

![회차별 HTTP P95와 중앙값](load/repeat/spread.svg)

## CPU를 다 쓰면 저장과 전송이 함께 밀린다

FastAPI와 Go가 100ms마다 CPU 시간 6.25ms를 나눠 쓴다. 20개 객실에서 CPU 제한이 걸린 주기는 85%였다. 25개를 별도 계측하니 D1 묶음 대기 P95가 102ms, FastAPI 이벤트 루프 지연은 186ms였다. 내부 연결 풀 대기는 없었다.

Go에서 판 이력을 JSON으로 만들 때 임시 배열을 줄였다. 저장 준비 비용은 10.24μs에서 6.79μs로 줄었다. 실행 시점에 따라 FastAPI의 건당 CPU 비용도 달라져 응답 시간 차이 전체를 이 변경의 효과로 볼 수 없다.

![FastAPI와 Go의 CPU 사용률](load/repeat/process.svg)

로컬 Docker에서 1/16 vCPU와 256MiB로 측정했다. 5~40개 객실의 단독 시험 3,290판과 단어 105,280건을 모두 처리했다. 예열을 포함한 3,315판의 순위 13,260건이 남았고 활성 객실과 참가자는 모두 정리됐다.

[상세 기록과 재현 방법](load-test-details.md#단독-반복-시험) | [회차별 CSV](load/repeat/trials.csv) | [중앙값과 표준편차](load/repeat/summary.csv) | [35개와 40개 기록](load/repeat/high.csv) | [이전 HTTP 시험](load-test-details.md#http-처리-비교)
