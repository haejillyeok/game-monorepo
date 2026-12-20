# 끝말잇기 명사 목록

[nouns.txt.gz](nouns.txt.gz)는 국립국어원의 [표준국어대사전](https://stdict.korean.go.kr/)에서 추출했다. [2019년 XML 사본](https://github.com/spellcheck-ko/korean-dict-nikl-stdict/tree/3bac283568a6a2ef5e2645a752fd011de56893a2)의 단어 중 명사 표제어에서 붙임표와 동형어 번호를 지우고 한글 완성형 두 글자 이상만 남겼다. 중복을 제거하고 정렬한 211,186개를 한 줄에 하나씩 UTF-8로 저장했다. 예문과 음성은 포함하지 않았다.

원본과 가공한 명사 목록은 [CC BY-SA 2.0 KR](https://creativecommons.org/licenses/by-sa/2.0/kr/)을 따른다.

## 서버에서 명사 조회

Docker 이미지 빌드 중 [색인 생성기](noun_index.py)가 명사와 안전한 끝 글자를 읽기 전용 SQLite 파일에 저장한다. 안전한 글자 계산은 [한방 단어 판정](../../../../docs/adr/0023-playable-chain.md)과 [두음법칙](../../../../docs/adr/0025-initial-sound.md)을 따른다. 명사 목록이나 판정 규칙을 바꾸면 이미지를 다시 빌드한다.

서버는 파일에서 제출한 단어와 이어갈 후보만 조회한다. SQLite 페이지 캐시는 128KiB로 설정하고 최근 명사 512개와 끝 글자 1,024개의 판정 결과를 재사용한다. 로컬 개발과 테스트에서는 색인이 없을 때 첫 조회에서 임시 파일을 만든다.

### 운영 배포

[API 배포 워크플로](../../../../.github/workflows/api.yml)는 `apps/api`를 빌드 컨텍스트로 사용한다. [Dockerfile](../../Dockerfile)에서 저장소의 `nouns.txt.gz`를 복사하고 `python -m domains.word_chain.noun_index`를 실행한다. 로컬에서 생성한 색인은 [.dockerignore](../../.dockerignore)로 제외한다.

이미지에 포함된 `/app/domains/word_chain/nouns.sqlite3`를 컨테이너마다 그대로 연다. 별도 볼륨과 D1 초기 데이터 작업은 필요 없다. 명사 목록을 바꿀 때는 원본 압축 파일을 교체하고 API 이미지를 다시 배포한다. 이전 이미지로 되돌리면 해당 버전의 단어집도 함께 복원된다.
