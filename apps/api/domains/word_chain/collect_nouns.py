"""국립국어원 XML 사본에서 새 판에 쓸 명사 목록을 만든다."""
import argparse
import gzip
import re
from pathlib import Path
from xml.etree import ElementTree

from domains.rooms.domain.chat import PROFANITY
from domains.word_chain.noun_index import SOURCE

# 2026년 6월 사본에서 일부 XML이 빠진 채로 목록을 교체하지 않도록 확인한다.
ITEM_COUNTS = {"stdict": 436_578, "opendict": 1_204_559}
HEADWORD = re.compile(r"[가-힣]+(?:-[가-힣]+)*")
NAME_CATEGORIES = {"인명", "지명", "책명", "고유명 일반"}
DEROGATORY = re.compile(
    r"속되게|비속하게|상스럽게|낮잡|얕잡|놀림조로|욕하여|욕하거나|욕으로|비하하여|비하하는"
)
# 다른 뜻으로도 등재됐거나 뜻풀이에 비속어 표시가 없는 표기다. 부분 일치로 ‘정보지’ 등을 막지 않는다.
BLOCKED_WORDS = {
    "검둥이", "깜둥이", "쪽발이", "흰둥이",
    "개년", "개똥상놈", "개불쌍놈", "고추자지", "밴대보지", "보지", "쌍년", "쌍놈",
    "씹순이", "알보지", "자라자지", "자지", "조리자지",
}
# 인명이나 책명 밖에도 성경 인물, 영화 제목 등의 뜻이 실린다.
NAMED_ENTITY = re.compile(
    r"성경.{0,12}에 나오는 |의 주인공[.인]|감독이 만든 영화|작곡의 대중가요|작사한 노래|태풍의 이름"
    r"|(?:지은|쓴) (?:장편|중편|단편|대하|역사)?소설|안무하여 발표한 춤극|도읍하여 세운 나라"
)


def allowed_sense(sense: ElementTree.Element) -> bool:
    if sense.findtext("type") != "일반어":
        return False
    if any(cat.text in NAME_CATEGORIES for cat in sense.findall("cat_info/cat")):
        return False

    definition = sense.findtext("definition", "").strip()
    # 표준국어대사전은 화살표로, 우리말샘은 풀이 뒤의 규범 표기 안내로 표시한다.
    if not definition or definition.startswith("→") or "⇒" in definition:
        return False
    return not DEROGATORY.search(definition) and not NAMED_ENTITY.search(definition)


def noun(item: ElementTree.Element) -> str | None:
    info = item.find("word_info")
    if info is not None:
        if info.findtext("word_unit") != "단어":
            return None
        senses = info.iterfind("pos_info[pos='명사']/comm_pattern_info/sense_info")
    else:
        info = item.find("wordInfo")
        if info is None or info.findtext("word_unit") != "어휘":
            return None
        senses = item.iterfind("senseInfo[pos='명사']")

    raw = info.findtext("word", "")
    if not HEADWORD.fullmatch(raw):
        return None
    word = raw.replace("-", "")
    if not 2 <= len(word) <= 32 or PROFANITY.search(word) or "좆" in word or word in BLOCKED_WORDS:
        return None
    if any(allowed_sense(sense) for sense in senses):
        return word
    return None


def collect(directory: Path, expected: int) -> set[str]:
    words = set()
    count = 0
    for path in sorted(directory.glob("*.xml")):
        for _, item in ElementTree.iterparse(path):
            if item.tag != "item":
                continue
            count += 1
            if word := noun(item):
                words.add(word)
            item.clear()

    if count != expected or not words:
        raise ValueError(f"{directory}에서 {expected:,}개 중 {count:,}개를 읽고 명사 {len(words):,}개를 골랐습니다.")
    return words


def generate(root: Path, output: Path):
    words = set()
    for name, expected in ITEM_COUNTS.items():
        found = collect(root / name, expected)
        print(f"{name} 명사 {len(found):,}개, 새로 추가한 표기 {len(found - words):,}개")
        words.update(found)

    data = "".join(word + "\n" for word in sorted(words)).encode("utf-8")
    output.write_bytes(gzip.compress(data, compresslevel=9, mtime=0))
    print(f"{output}에 명사 {len(words):,}개를 저장했습니다.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="stdict와 opendict가 있는 디렉터리")
    parser.add_argument("--output", type=Path, default=SOURCE)
    args = parser.parse_args()
    generate(args.root, args.output)
