# ERD

[![데이터베이스 ERD](schema.png)](schema.png)

저장소 루트에서 실행한 뒤 브라우저로 `db/erd/schema.html`을 연다. Node.js 18 이상과 Chrome이 필요하다.

```sh
node db/erd/render.mjs
```

코어 테이블은 파란색, 일반 테이블은 주황색이다. 각 테이블의 `tag`에 `코어` 또는 `일반`을 지정한다.

범례가 한 줄에 들어가지 않으면 다음 줄에 표시한다. Chrome에서 최종 HTML 검사를 통과한 뒤 파일을 갱신한다.

## 갱신 방법

[초기 스키마](../migrations/0001_initial.sql)를 수정하면 같은 PR에서 [schema.json](schema.json)의 테이블과 키, 관계선을 맞추고 위 명령으로 검증한다.

[ADR 0022 데이터베이스 ERD 관리](../../apps/api/docs/adr/0022-database-erd.md)

README에 표시할 [schema.png](schema.png)는 갱신한 schema.html의 첫 화면을 Chrome에서 1300×650 크기로 열고 2배 해상도로 캡처해 교체한다.
