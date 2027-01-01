import atexit
import sqlite3
from functools import cache, lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from domains.word_chain.noun_index import CURRENT, SOURCES, build_index, index_path

ROUNDS = 8
MAX_PLAYERS = 4


INITIALS = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
VOWELS = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
FINALS = 28


def starting_letters(letter: str) -> tuple[str, ...]:
    initial, rest = divmod(ord(letter) - ord("가"), len(VOWELS) * FINALS)
    consonant = INITIALS[initial]
    vowel = VOWELS[rest // FINALS]
    if consonant == "ㄹ" and vowel in "ㅏㅐㅗㅚㅜㅡ":
        replacement = "ㄴ"
    elif (consonant == "ㄹ" and vowel in "ㅑㅕㅖㅛㅠㅣ") or (consonant == "ㄴ" and vowel in "ㅕㅛㅠㅣ"):
        replacement = "ㅇ"
    else:
        return (letter,)

    # 초성만 바꿔 모음과 받침을 유지한다.
    offset = (INITIALS.index(replacement) - initial) * len(VOWELS) * FINALS
    return letter, chr(ord(letter) + offset)


@cache
def _open_index(dictionary: str):
    source = SOURCES[dictionary]
    path = index_path(source)
    if not path.exists() or path.stat().st_mtime_ns < source.stat().st_mtime_ns:
        # 개발 환경에서는 프로세스별 임시 색인을 한 번만 생성한다.
        directory = TemporaryDirectory()
        atexit.register(directory.cleanup)
        path = Path(directory.name) / path.name
        build_index(path, source)

    db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True, check_same_thread=False)
    db.execute("PRAGMA cache_size = -128")
    atexit.register(db.close)
    return db


_index_lock = Lock()


def _lookup(dictionary: str, sql: str, value: str):
    with _index_lock:
        return _open_index(dictionary).execute(sql, (value,)).fetchall()


@lru_cache(maxsize=512)
def is_noun(word: str, dictionary: str = CURRENT) -> bool:
    return bool(_lookup(dictionary, "SELECT 1 FROM nouns WHERE word = ?", word))


@lru_cache(maxsize=1024)
def _safe(letter: str, dictionary: str) -> bool:
    return bool(_lookup(dictionary, "SELECT 1 FROM safe WHERE letter = ?", letter))


def _candidates(letter: str, dictionary: str):
    for first in starting_letters(letter):
        for word, in _lookup(dictionary, "SELECT word FROM nouns WHERE word GLOB ?", first + "*"):
            yield word


def can_continue(word: str, used: tuple[str, ...], dictionary: str = CURRENT) -> bool:
    if _safe(word[-1], dictionary):
        return True

    # 도중에 같은 글자로 돌아오는 경로는 생략해도 도달 가능한 글자는 같다.
    unavailable = {*used, word}
    pending = [word[-1]]
    seen = set(pending)
    while pending:
        for candidate in _candidates(pending.pop(), dictionary):
            if candidate in unavailable:
                continue
            last = candidate[-1]
            if _safe(last, dictionary):
                return True
            if last not in seen:
                seen.add(last)
                pending.append(last)
    return False


def rejection(word: str, used: tuple[str, ...], dictionary: str = CURRENT) -> tuple[str, int] | None:
    if word in used:
        return "이미 사용한 단어예요", -10
    if not is_noun(word, dictionary):
        return "게임 사전에 없는 단어예요", -5
    if used:
        letters = starting_letters(used[-1][-1])
        if word[0] not in letters:
            hint = " 또는 ".join(f"‘{letter}’" for letter in letters)
            return f"{hint} 글자로 시작해 주세요", 0
    if not can_continue(word, used, dictionary):
        return "한방 단어예요", 0
    return None


def judge(word: str, used: tuple[str, ...], remaining: float, dictionary: str = CURRENT) -> tuple[str, int]:
    if error := rejection(word, used, dictionary):
        return error

    points = 10 if remaining >= 8 else 5 if remaining >= 5 else 3 if remaining >= 3 else 1
    return word, points
