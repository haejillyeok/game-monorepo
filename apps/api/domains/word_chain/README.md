# 끝말잇기 명사 목록

새 판은 국립국어원의 [표준국어대사전](https://stdict.korean.go.kr/)과 [우리말샘](https://opendict.korean.go.kr/)을 함께 쓴다. [2026년 6월 XML 사본](https://github.com/spellcheck-ko/korean-dict-nikl/tree/42c0d01889f34536e9cf94fe57f62bd2055b1bde)에서 [게임 사전 기준](../../../../docs/adr/0027-game-dictionary.md)을 통과한 표기를 합쳤다. 표준국어대사전에서 166,522개를 골랐고 우리말샘에서 중복을 제외하고 106,975개를 더했다.

**첫 단어**는 한 판에서 처음으로 인정된 단어다. 첫 단어가 정해지기 전에는 오답을 내거나 차례가 넘어가도 시작 글자는 자유롭다. ‘사과’가 인정되면 다음에는 ‘과자’처럼 ‘과’로 시작해야 한다. 라운드가 바뀌거나 시간이 초과돼도 마지막으로 인정된 단어부터 잇는다.

아래 표는 사용한 단어가 없는 상태에서 각 명사를 하나씩 제출해 집계한 결과다. 게임이 진행되면 시작 글자와 이미 쓴 단어에 따라 선택지가 줄어든다.

| 사전 | 명사 수 | 한 판을 시작할 수 있는 단어 | 처음부터 이어 갈 수 없는 단어 |
| --- | ---: | ---: | ---: |
| [기존 판](nouns_2019.txt.gz) | 211,186 | 209,975 | 1,211 |
| [새 판](nouns.txt.gz) | 273,497 | 272,167 | 1,330 |

기존 목록은 [2019년 표준국어대사전 XML 사본](https://github.com/spellcheck-ko/korean-dict-nikl-stdict/tree/3bac283568a6a2ef5e2645a752fd011de56893a2)에서 추출했다. 기존 표기 중 190,826개가 남았고 20,360개가 빠졌다. 새로 들어온 표기는 82,671개다.

## 판정 예시

- ‘마라탕’, ‘탕후루’, ‘아메리카노’, ‘셀카’는 새로 인정한다.
- ‘이순신’, ‘한라산’, ‘가디건’은 제외한다. ‘카디건’은 인정한다. 사전의 분야와 뜻풀이로 고유명사와 비속어를 거르므로 분류가 누락된 표현이 남을 수 있다.
- ‘기쁨’처럼 [이어 갈 수 없는 단어](../../../../docs/adr/0023-playable-chain.md)는 목록에 남긴다. 그래야 사전에 없는 단어의 감점과 한방 단어의 0점을 구분할 수 있다. ‘나트륨’은 [두음법칙](../../../../docs/adr/0025-initial-sound.md)에 따라 ‘윰차’로 이어지지만, ‘윰차’를 이미 썼다면 한방이다.

## 같은 목록 다시 만들기

저장소 루트에서 실행한다. XML 전체가 필요하므로 빈 임시 디렉터리에 받는다. [추출기](collect_nouns.py)는 두 사전의 항목 수를 확인하고 표기를 중복 없이 정렬해 UTF-8로 한 줄에 하나씩 저장한다.

```sh
work=$(mktemp -d)
gh api repos/spellcheck-ko/korean-dict-nikl/tarball/42c0d01889f34536e9cf94fe57f62bd2055b1bde > "$work/nikl.tar.gz"
tar -xzf "$work/nikl.tar.gz" -C "$work" --strip-components 1
cd apps/api
mise exec -- uv run --locked python -m domains.word_chain.collect_nouns "$work" --output "$work/nouns.txt.gz"
cmp "$work/nouns.txt.gz" domains/word_chain/nouns.txt.gz
```

두 목록은 국립국어원 자료를 가공한 것으로 [CC BY-SA 2.0 KR](https://creativecommons.org/licenses/by-sa/2.0/kr/)을 따른다. 표제어만 배포하며 [우리말샘 저작권 정책](https://opendict.korean.go.kr/service/copyrightPolicy)에 따라 예문, 음성, 이미지 등은 포함하지 않는다.

## 서버에 적용하기

[이미지 빌드](../../Dockerfile)에서 [build_assets.py](../../build_assets.py)가 [색인 생성기](noun_index.py)로 사전마다 명사와 안전한 끝 글자를 계산한다. Rust 서버는 `assets/nouns.sqlite3`와 `assets/nouns_2019.sqlite3`를 읽기 전용으로 연다. 로컬에서는 `apps/api`에서 `mise exec -- uv run --locked python build_assets.py`를 실행하고 서버를 재시작한다. 운영에서는 API 이미지를 다시 배포한다. D1에 단어를 넣을 필요는 없다.

[사전 버전](../../docs/adr/0062-dictionary-version.md)은 판을 시작할 때 정한다. 다음에 목록을 바꿀 때도 진행 중인 판에서 쓰는 목록을 보존하고 새 버전을 추가한다.
