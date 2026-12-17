import gzip
from collections import Counter
from pathlib import Path

with gzip.open(Path(__file__).with_name("nouns.txt.gz"), "rt", encoding="utf-8") as source:
    NOUNS = frozenset(source.read().splitlines())

STARTS = Counter(word[0] for word in NOUNS)


def judge(word: str, used: tuple[str, ...], remaining: float) -> tuple[str, int]:
    if word in used:
        return "이미 사용한 단어예요", -10
    if word not in NOUNS:
        return "사전에 없는 명사예요", -5
    if used and word[0] != used[-1][-1]:
        return f"‘{used[-1][-1]}’ 글자로 시작해 주세요", 0
    if STARTS[word[-1]] <= sum(w[0] == word[-1] for w in (*used, word)):
        return "한방 단어예요", 0

    points = 10 if remaining >= 8 else 5 if remaining >= 5 else 3 if remaining >= 3 else 1
    return word, points
