import gzip
import re
from xml.etree import ElementTree

import pytest

from domains.rooms.domain.chat import PROFANITY
from domains.word_chain.collect_nouns import BLOCKED_WORDS, collect, noun
from domains.word_chain.lexicon import rejection
from domains.word_chain.noun_index import LEGACY, SOURCE, SOURCES


def entry(word="사-과", unit="어휘", pos="명사", kind="일반어", category="", definition="과일의 하나."):
    return ElementTree.fromstring(f"""
        <item>
          <wordInfo><word>{word}</word><word_unit>{unit}</word_unit></wordInfo>
          <senseInfo>
            <pos>{pos}</pos><type>{kind}</type><cat_info><cat>{category}</cat></cat_info>
            <definition>{definition}</definition>
          </senseInfo>
        </item>""")


@pytest.mark.parametrize("word", ["사", "사과-", "-사과", "사--과", "사 과", "사^과", "사과1", "사과ㄱ", "가" * 33])
def test_only_internal_hyphens_can_be_removed(word):
    assert noun(entry(word=word)) is None


@pytest.mark.parametrize("fields", [
    {"unit": "구"}, {"pos": "동사"}, {"pos": "의존 명사"}, {"kind": "방언"},
    {"kind": "북한어"}, {"kind": "옛말"}, {"category": "인명"}, {"category": "지명"},
    {"category": "책명"}, {"category": "고유명 일반"}, {"definition": "→ 다른말."},
    {"definition": "다른말. ⇒규범 표기는 미확정이다."}, {"definition": "사람을 낮잡아 이르는 말."},
    {"word": "개-새끼"},
])
def test_excluded_entries(fields):
    assert noun(entry(**fields)) is None


def test_only_eligible_noun_senses_count(tmp_path):
    item = ElementTree.fromstring("""
        <item><word_info>
          <word>사-과</word><word_unit>단어</word_unit>
          <pos_info><pos>명사</pos><comm_pattern_info>
            <sense_info><type>방언</type><definition>방언.</definition></sense_info>
          </comm_pattern_info></pos_info>
          <pos_info><pos>동사</pos><comm_pattern_info>
            <sense_info><type>일반어</type><definition>움직이다.</definition></sense_info>
          </comm_pattern_info></pos_info>
        </word_info></item>""")
    assert noun(item) is None
    item.find("word_info/pos_info/comm_pattern_info").append(ElementTree.fromstring(
        "<sense_info><type>일반어</type><definition>과일의 하나.</definition></sense_info>"
    ))
    assert noun(item) == "사과"

    channel = ElementTree.Element("channel")
    channel.extend([entry(category="지명"), entry(), item])
    ElementTree.ElementTree(channel).write(tmp_path / "1.xml", encoding="utf-8")
    assert collect(tmp_path, 3) == {"사과"}
    with pytest.raises(ValueError):
        collect(tmp_path, 4)


def test_published_dictionary_is_sorted_unique_and_filtered():
    with gzip.open(SOURCE, "rt", encoding="utf-8") as source:
        words = source.read().splitlines()
    assert words == sorted(set(words))
    assert BLOCKED_WORDS.isdisjoint(words)
    assert all(re.fullmatch("[가-힣]{2,32}", word) and not PROFANITY.search(word) for word in words)
    with gzip.open(SOURCES[LEGACY], "rt", encoding="utf-8") as source:
        assert len(words) > sum(1 for _ in source)


def test_game_dictionary_additions_and_exclusions():
    for word in ("마라탕", "탕후루", "셀카", "아메리카노"):
        assert rejection(word, (), LEGACY) == ("게임 사전에 없는 단어예요", -5)
        assert rejection(word, ()) is None
    for word in ("서울", "시발점", "시발역", "정보지", "카디건", "주스", "새끼손가락"):
        assert rejection(word, ()) is None
    for word in ("이순신", "홍길동", "한라산", "백두산", "가디건", "설겆이", "갓생", "지랄", "개새끼", "쌍놈"):
        assert rejection(word, ()) == ("게임 사전에 없는 단어예요", -5)
