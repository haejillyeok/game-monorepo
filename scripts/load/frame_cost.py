"""공개 화면 생성 비용 비교. 저장소 루트에서 apps/api/.venv/bin/python scripts/load/frame_cost.py"""
import json
import sys
from pathlib import Path
from time import thread_time_ns
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/api"))
from domains.rooms.application.query import GameView, Member, RoomDetail
from domains.rooms.domain.room import RoomStatus
from domains.rooms.presentation.socket import encode_snapshot, prepare_frame
from domains.word_chain.rules import WordChainState

COUNT = 500
DEADLINE = 100.0


def previous_frame(detail):
    if detail.remaining_ms() is None:
        frame = encode_snapshot(detail)
        return lambda: frame

    frame = encode_snapshot(detail.with_remaining(0))
    prefix, field, suffix = frame.rpartition('"remaining_ms":')
    if suffix != "0}}}}":
        return lambda: encode_snapshot(detail.for_delivery())
    prefix += field
    end = suffix[1:]
    return lambda: f"{prefix}{detail.remaining_ms()}{end}"


def compare():
    players = (1, 2, 3, 4)
    members = [Member(f"손님#{i:04}", "손님", f"{i:04}", i == 1, i != 1) for i in players]
    state = WordChainState(
        players, ("쥐", "소", "호랑이", "토끼"), (10, 10, 10, 10), players, 4, DEADLINE,
        ("사과", "과자", "자동차", "차표"),
    )
    game = GameView("word_chain", "local", state.public_view())
    detail = RoomDetail("room", "객실", RoomStatus.PLAYING, False, members, game)
    variants = [("before", previous_frame), ("after", prepare_frame)]

    # 한 화면을 네 연결에 보낼 때 밀리초가 같거나 서로 다를 수 있다.
    for step_ms in (0, 1):
        times = [DEADLINE - 8 + i * step_ms / 1000 for i in range(4)]
        with patch("domains.rooms.application.query.time", lambda: now):
            expected = []
            for now in times:
                expected.append(encode_snapshot(detail.for_delivery()))
            for iteration in range(7):
                for name, prepare in variants:
                    start = thread_time_ns()
                    for _ in range(COUNT):
                        render = prepare(detail)
                        for now, value in zip(times, expected, strict=True):
                            if render() != value:
                                raise ValueError("전송할 공개 상태가 다릅니다.")
                    elapsed = thread_time_ns() - start
                    if iteration:
                        print(json.dumps({
                            "client": name, "round": iteration, "step_ms": step_ms,
                            "snapshots": COUNT, "sockets": 4, "cpu_ms": round(elapsed / 1e6, 3),
                        }))
                variants.reverse()


if __name__ == "__main__":
    compare()
