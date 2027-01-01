"""정렬된 명사 파일에서 읽기 전용 SQLite 색인을 만든다."""
import gzip
import sqlite3
from contextlib import closing
from pathlib import Path

SOURCE = Path(__file__).with_name("nouns.txt.gz")
CURRENT = "nikl_202606"
LEGACY = "stdict_2019"
SOURCES = {CURRENT: SOURCE, LEGACY: SOURCE.with_name("nouns_2019.txt.gz")}


def build_index(path: Path, source_path: Path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE nouns(word TEXT PRIMARY KEY) WITHOUT ROWID")
        with gzip.open(source_path, "rt", encoding="utf-8") as source:
            db.executemany("INSERT INTO nouns VALUES (?)", ((line.rstrip(),) for line in source))

        db.execute("CREATE TABLE safe(letter TEXT PRIMARY KEY) WITHOUT ROWID")
        db.executemany("INSERT INTO safe VALUES (?)", ((letter,) for letter in safe_letters(db)))


def safe_letters(db):
    from domains.word_chain.lexicon import MAX_PLAYERS, ROUNDS, starting_letters

    # 모든 명사를 읽어 들이지 않고 첫 글자와 끝 글자별 개수만 센다.
    endings = {}
    safe = set()
    for first, last, count in db.execute(
        "SELECT substr(word, 1, 1), substr(word, -1), count(*) FROM nouns GROUP BY 1, 2"
    ):
        endings.setdefault(first, []).append((last, count))
        safe.add(last)

    while safe:
        narrowed = {
            letter for letter in safe
            if sum(count for first in starting_letters(letter)
                   for last, count in endings.get(first, ()) if last in safe) > ROUNDS * MAX_PLAYERS
        }
        if narrowed == safe:
            return safe
        safe = narrowed
    raise ValueError("끝말잇기를 계속할 수 있는 단어가 부족합니다.")


def index_path(source: Path) -> Path:
    return source.with_suffix("").with_suffix(".sqlite3")


def build_indexes(directory: Path):
    for source in SOURCES.values():
        index = directory / index_path(source).name
        temp = index.with_suffix(".tmp")
        temp.unlink(missing_ok=True)
        build_index(temp, source)
        temp.replace(index)


if __name__ == "__main__":
    build_indexes(SOURCE.parent)
