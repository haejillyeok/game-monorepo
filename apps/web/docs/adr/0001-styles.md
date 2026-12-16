# 0001 디자인 토큰과 스타일의 관리 범위

[모바일 시안](https://www.figma.com/design/vxKDygPS0oXuXGpIxt9Rum/hae-jil-nyeok?node-id=1900-44)의 공통 디자인과 화면별 배치를 독립적으로 바꿀 수 있도록 Tailwind CSS 4를 사용하고 적용 범위에 따라 스타일을 나눈다.

- [theme.css](../../app/theme.css)의 `@theme`에 여러 곳에서 사용하는 색상, 글꼴, 크기를 정의한다.
- [globals.css](../../app/globals.css)는 Tailwind와 테마를 불러오고 문서 기본값과 키보드 포커스처럼 앱 전체에 적용할 규칙만 둔다.
- [공통 컴포넌트](../../src/shared/ui/)에서 각 요소의 외형과 상태를 관리한다. 버튼 장식과 누름 효과는 버튼에서, 공통 화면 배경은 화면 컨테이너에서 정의한다.
- [진입 화면](../../src/views/entry/ui/entry-page.tsx)처럼 요소를 조합하는 쪽에서 화면별 순서, 위치, 간격을 정한다. 한 화면에만 필요한 수치를 전역 토큰으로 등록하지 않는다.
