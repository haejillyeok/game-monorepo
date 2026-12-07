import json
import os
from datetime import UTC, datetime
from urllib.request import Request, urlopen


from storage.games import CompletedGame

def _query(sql: str, params: tuple = ()) -> list[dict]:
    """서버에서 D1에 SQL 한 문장을 실행하고 결과 행을 반환한다."""
    account = os.environ["D1_ACCOUNT_ID"]
    database = os.environ["DATABASE_ID"]
    request = Request(
        f"https://api.cloudflare.com/client/v4/accounts/{account}/d1/database/{database}/query",
        data=json.dumps({"sql": sql, "params": params}).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['D1_API_TOKEN']}",
            "Content-Type": "application/json",
        },
    )
    with urlopen(request, timeout=10) as response:
        payload = json.load(response)

    results = payload.get("result")
    if not payload.get("success") or not results or not results[0].get("success"):
        raise RuntimeError("D1 쿼리 실행에 실패했습니다.")
    return results[0]["results"]


class D1GameRepository:
    def find_by_id(self, game_id: str) -> CompletedGame | None:
        rows = _query(
            "SELECT id, finished_at FROM completed_games WHERE id = ?", (game_id,)
        )
        if not rows:
            return None
        row = rows[0]
        return CompletedGame(row["id"], datetime.fromisoformat(row["finished_at"]))

    def save(self, game: CompletedGame) -> None:
        if game.finished_at.utcoffset() is None:
            raise ValueError("게임 종료 시각에 시간대가 필요합니다.")
        # 같은 게임을 다시 저장해도 전적은 한 건만 남긴다.
        _query(
            """
            INSERT INTO completed_games (id, finished_at) VALUES (?, ?)
            ON CONFLICT(id) DO UPDATE SET finished_at = excluded.finished_at
            """,
            (game.id, game.finished_at.astimezone(UTC).isoformat()),
        )
