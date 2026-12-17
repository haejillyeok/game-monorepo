from dataclasses import dataclass

from domains.games.domain import GameEvent, GamePolicy, GameRestoreError, PlayerLeft


@dataclass(frozen=True)
class WordChainState:
    finished: bool = False

    @property
    def next_deadline(self) -> float | None:
        return None

    def apply(self, event: GameEvent) -> "WordChainState":
        if isinstance(event, PlayerLeft):
            return WordChainState(finished=len(event.remaining) == 1)
        raise ValueError("지원하지 않는 끝말잇기 이벤트입니다.")

    def dump(self) -> dict[str, object]:
        return {"finished": self.finished}

    def view(self, user_id: int) -> dict[str, object]:
        return {"finished": self.finished}


class WordChainRules:
    """객실에서 시작하는 멀티플레이의 인원과 조기 종료 규칙."""

    game_type = "word_chain"
    policy = GamePolicy(
        min_players=2,
        max_players=4,
        require_ready=True,
        start_requirement="손님이 한 명 이상 있어야 하며 모든 손님이 준비를 마쳐야 합니다.",
    )

    def start(self, members: tuple[int, ...]) -> WordChainState:
        return WordChainState()

    def restore(self, members: tuple[int, ...], data: dict[str, object]) -> WordChainState:
        finished = data.get("finished")
        if set(data) != {"finished"} or type(finished) is not bool or finished != (len(members) == 1):
            raise GameRestoreError("끝말잇기 상태와 참가 인원이 일치하지 않습니다.")
        return WordChainState(finished)
