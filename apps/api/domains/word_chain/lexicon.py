import atexit
import sqlite3
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from domains.word_chain.noun_index import INDEX, build_index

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


def _open_index():
    path = INDEX
    if not path.exists():
        # 개발 환경에서는 프로세스별 임시 색인을 한 번만 생성한다.
        directory = TemporaryDirectory()
        atexit.register(directory.cleanup)
        path = Path(directory.name) / INDEX.name
        build_index(path)

    db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True, check_same_thread=False)
    db.execute("PRAGMA cache_size = -128")
    atexit.register(db.close)
    return db


_index_lock = Lock()
_index = None


def _lookup(sql: str, value: str):
    global _index
    with _index_lock:
        if _index is None:
            _index = _open_index()
        return _index.execute(sql, (value,)).fetchall()


@lru_cache(maxsize=512)
def is_noun(word: str) -> bool:
    return bool(_lookup("SELECT 1 FROM nouns WHERE word = ?", word))


@lru_cache(maxsize=1024)
def _safe(letter: str) -> bool:
    return bool(_lookup("SELECT 1 FROM safe WHERE letter = ?", letter))


def _candidates(letter: str):
    for first in starting_letters(letter):
        for word, in _lookup("SELECT word FROM nouns WHERE word GLOB ?", first + "*"):
            yield word


def can_continue(word: str, used: tuple[str, ...]) -> bool:
    if _safe(word[-1]):
        return True

    # 도중에 같은 글자로 돌아오는 경로는 생략해도 도달 가능한 글자는 같다.
    unavailable = {*used, word}
    pending = [word[-1]]
    seen = set(pending)
    while pending:
        for candidate in _candidates(pending.pop()):
            if candidate in unavailable:
                continue
            last = candidate[-1]
            if _safe(last):
                return True
            if last not in seen:
                seen.add(last)
                pending.append(last)
    return False


def rejection(word: str, used: tuple[str, ...]) -> tuple[str, int] | None:
    if word in used:
        return "이미 사용한 단어예요", -10
    if not is_noun(word):
        return "사전에 없는 명사예요", -5
    if used:
        letters = starting_letters(used[-1][-1])
        if word[0] not in letters:
            hint = " 또는 ".join(f"‘{letter}’" for letter in letters)
            return f"{hint} 글자로 시작해 주세요", 0
    if not can_continue(word, used):
        return "한방 단어예요", 0
    return None


def judge(word: str, used: tuple[str, ...], remaining: float) -> tuple[str, int]:
    if error := rejection(word, used):
        return error

    points = 10 if remaining >= 8 else 5 if remaining >= 5 else 3 if remaining >= 3 else 1
    return word, points
