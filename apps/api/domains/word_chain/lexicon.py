import gzip
from collections import defaultdict
from pathlib import Path

with gzip.open(Path(__file__).with_name("nouns.txt.gz"), "rt", encoding="utf-8") as source:
    NOUNS = frozenset(source.read().splitlines())

ROUNDS = 8
MAX_PLAYERS = 4


def _continuations():
    starts = defaultdict(list)
    for word in NOUNS:
        starts[word[0]].append(word)

    # 이 집합 안에서는 최대 32턴을 모두 써도 다음 단어가 남는다.
    safe = set(starts)
    while True:
        narrowed = {
            letter for letter in safe
            if sum(word[-1] in safe for word in starts[letter]) > ROUNDS * MAX_PLAYERS
        }
        if narrowed == safe:
            break
        safe = narrowed
    if not safe:
        raise ValueError("끝말잇기를 계속할 수 있는 단어가 부족합니다.")
    return safe, {letter: words for letter, words in starts.items() if letter not in safe}


SAFE, STARTS = _continuations()


def can_continue(word: str, used: tuple[str, ...]) -> bool:
    if word[-1] in SAFE:
        return True

    # 도중에 같은 글자로 돌아오는 경로는 생략해도 도달 가능한 글자는 같다.
    unavailable = {*used, word}
    pending = [word[-1]]
    seen = set(pending)
    while pending:
        for candidate in STARTS.get(pending.pop(), ()):
            if candidate in unavailable:
                continue
            last = candidate[-1]
            if last in SAFE:
                return True
            if last not in seen:
                seen.add(last)
                pending.append(last)
    return False


def rejection(word: str, used: tuple[str, ...]) -> tuple[str, int] | None:
    if word in used:
        return "이미 사용한 단어예요", -10
    if word not in NOUNS:
        return "사전에 없는 명사예요", -5
    if used and word[0] != used[-1][-1]:
        return f"‘{used[-1][-1]}’ 글자로 시작해 주세요", 0
    if not can_continue(word, used):
        return "한방 단어예요", 0
    return None


def judge(word: str, used: tuple[str, ...], remaining: float) -> tuple[str, int]:
    if error := rejection(word, used):
        return error

    points = 10 if remaining >= 8 else 5 if remaining >= 5 else 3 if remaining >= 3 else 1
    return word, points
