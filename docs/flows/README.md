# 끝말잇기 흐름도

[![사용자 분기 흐름도](map.png)](map.png)

Node.js 22 이상과 npm, Archify 3.3.5, Chrome을 준비한 뒤 저장소 루트에서 실행한다. Archify 설치 위치가 다르면 환경 변수 `ARCHIFY`에 `bin/archify.mjs`의 절대 경로를 지정한다.

```sh
npm ci --prefix docs/flows
node docs/flows/render.mjs
```

브라우저에서 `docs/flows/map.html`을 연다. React Flow와 데이터가 포함된 파일 하나로 볼 수 있다. 전체 흐름에서 노드를 선택하면 근거와 상세 화면 링크가 나온다. 화면을 이동하거나 확대했다면 오른쪽 아래 **화면 맞춤**을 누른다.

## 갱신

1. [ADR 0015](../adr/0015-user-flows.md)에 따라 웹 화면과 서버 처리를 각각 확인한다.
2. [flows.mjs](flows.mjs)의 해당 단계에서 상태와 근거 경로를 수정한다. `repository.revision`에는 근거가 포함된 커밋의 전체 해시를 적는다. 상태는 사람이 판정한다.
3. 분기가 바뀌면 상세도의 경로를 수정한다. 전체 지도에 표시할 주요 단계는 [viewer.jsx](viewer.jsx)의 `overview`에서 상세 노드를 참조하고 `routes`에서 연결한다. 배열 순서를 바꾸면 연결 번호와 우회 경로도 확인한다. 노드를 옮기면 같은 좌표계를 쓰는 `regions`의 영역 경계와 제목 위치도 확인한다.
4. 생성 명령을 다시 실행한다. Archify가 상세도 4개의 근거와 배치를 검증하고 [build.mjs](build.mjs)가 검증된 SVG 좌표를 React Flow에 적용한다. 전체 지도는 별도 배치이므로 다섯 탭을 모두 열어 선과 배지를 확인한다.

Archify 원본 HTML은 같은 디렉터리의 `index.html`, `room.html`, `presence.html`, `game.html`이다. 생성한 JSON과 검증 기록은 `.archify/workflow-game/` 아래 실행별 폴더에 남는다.

README에 표시할 [map.png](map.png)는 갱신한 map.html의 첫 화면을 Chrome에서 2080×1280 크기로 열고 2배 해상도로 캡처해 교체한다.
