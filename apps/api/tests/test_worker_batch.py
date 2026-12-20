import json
import os
import subprocess
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session

from domains.games.domain import MatchResult, PlayerResult
from domains.rooms.application.repository import RoomRecord
from domains.rooms.infrastructure.sql_repository import SQLRoomRepository


@pytest.mark.skipif(os.getenv("TEST_WORKER") != "1", reason="로컬 D1은 make test에서 실행")
@pytest.mark.parametrize("engine", ["d1"], indirect=True)
def test_worker_batch(engine, monkeypatch, tmp_path):
    requests = []

    def capture(request, **kwargs):
        assert str(request.url) == "http://d1.internal/batch"
        requests.append(json.loads(request.content))
        return httpx.Response(200, request=request, json={"written": True})

    monkeypatch.setattr(httpx.Client, "send", staticmethod(capture))
    room = RoomRecord("r", "별관", "waiting", "[10000001,10000000]", "[]", None, 1, "word_chain")
    with Session(engine) as session:
        repository = SQLRoomRepository(session)
        repository.insert(room)
        repository.update(replace(room, ready_guests="[10000000]"))
        repository.update(replace(room, members="[10000000]"))
        repository.update(replace(room, version=2, members="[10000001]", ready_guests="invalid"))
        start = replace(
            room, version=2, status="playing", match_id="test-match", game_state='{"words":["사과"],"turn":1}',
        )
        repository.update(start)

        current = replace(start, version=3)
        next_turn = replace(current, game_state='{"words":["사과","과자"],"turn":2}')
        repository.update_game(current, next_turn)
        repository.update_game(replace(current, version=4), next_turn)
        result = MatchResult("completed", (PlayerResult("쥐", 5, 2), PlayerResult("토끼", 10, 1)))
        finished = replace(next_turn, status="finished", result=result)
        repository.update_game(replace(next_turn, version=4), finished)
        repository.update_game(replace(next_turn, version=4), finished)

    test = Path(__file__).resolve().parents[3] / "infra/deploy/web/test-d1-batch.mjs"
    subprocess.run(["node", test], input=json.dumps(requests), text=True, cwd=tmp_path,
                   check=True, timeout=60)
