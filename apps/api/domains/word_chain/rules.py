from dataclasses import dataclass, fields, replace
from functools import lru_cache
from random import sample
from time import time

from domains.games.domain import (
    GameEvent, GamePolicy, GameRestoreError, InvalidAction, MatchResult, PlayerAction, PlayerLeft,
    PlayerResult, TurnDeadline,
)
from domains.word_chain.lexicon import MAX_PLAYERS, ROUNDS, judge, rejection, starting_letters
from domains.word_chain.noun_index import CURRENT, LEGACY, SOURCES

ROLES = ("쥐", "소", "호랑이", "토끼", "용", "뱀", "말", "양", "원숭이", "닭", "개", "돼지")
SECONDS = 10
MAX_ATTEMPTS = 50
LEGACY_START = time()


@dataclass(frozen=True)
class SubmitWord(PlayerAction):
    turn: int
    word: str


@dataclass(frozen=True)
class WordChainState:
    players: tuple[int, ...]
    roles: tuple[str, ...]
    scores: tuple[int, ...]
    active: tuple[int, ...]
    turn: int
    next_deadline: float | None
    words: tuple[str, ...] = ()
    message: str = ""
    attempts: int = 0
    dictionary: str = CURRENT
    # 결과가 나온 뒤 퇴장한 사람의 순위는 남기고 현재 객실 명단만 다시 연결한다.
    present: tuple[int, ...] = ()

    @property
    def finished(self) -> bool:
        return self.next_deadline is None

    @property
    def seat(self) -> int:
        return self.turn % len(self.players)

    def advance(
        self, now: float, *, scores: tuple[int, ...] | None = None,
        message: str | None = None, words: tuple[str, ...] | None = None,
    ) -> "WordChainState":
        end = ROUNDS * len(self.players)
        turn = self.turn + 1
        while turn < end and self.players[turn % len(self.players)] not in self.active:
            turn += 1
        return replace(
            self, turn=turn, next_deadline=now + SECONDS if turn < end else None, attempts=0,
            scores=self.scores if scores is None else scores,
            message=self.message if message is None else message,
            words=self.words if words is None else words,
        )

    def apply(self, event: GameEvent | TurnDeadline) -> "WordChainState":
        deadline = self.next_deadline
        if deadline is None:
            return self
        seat = self.seat
        player = self.players[seat]
        if isinstance(event, PlayerLeft):
            state = replace(self, active=event.remaining)
            if len(event.remaining) == 1:
                return replace(state, next_deadline=None, message="다른 참가자가 모두 나갔어요.")
            return state.advance(time()) if player == event.user_id else state

        if isinstance(event, TurnDeadline):
            if event.deadline != deadline or event.now < deadline:
                return self
            reason, points = "시간 초과", -10
        elif isinstance(event, SubmitWord):
            if (event.user_id != player or event.turn != self.turn or event.received_at >= deadline
                    or event.received_at < deadline - SECONDS or self.attempts >= MAX_ATTEMPTS):
                raise InvalidAction()
            reason, points = judge(event.word, self.words, deadline - event.received_at, self.dictionary)
        else:
            raise ValueError("지원하지 않는 끝말잇기 이벤트입니다.")

        scores = self.scores[:seat] + (self.scores[seat] + points,) + self.scores[seat + 1:]
        message = f"{self.roles[seat]} / {reason} {points:+d}점"

        if isinstance(event, TurnDeadline):
            # 마감 이벤트 생성 후 객실을 복원하는 시간은 다음 턴에서 빼지 않는다.
            return self.advance(max(event.now, time()), scores=scores, message=message)
        if points <= 0:
            return replace(self, scores=scores, message=message, attempts=self.attempts + 1)

        return self.advance(time(), scores=scores, message=message, words=self.words + (event.word,))

    def dump(self) -> dict[str, object]:
        # 저장 필드는 모두 불변 값이다. JSON 변환 전에 튜플을 복사할 필요가 없다.
        return {name: getattr(self, name) for name in STORED_FIELDS}

    def view(self, user_id: int) -> dict[str, object]:
        return self.public_view()

    def _rank(self, seat: int, seats: list[int]) -> int:
        return 1 + sum(self.scores[j] > self.scores[seat] for j in seats)

    def final_result(self) -> MatchResult:
        if not self.finished:
            raise ValueError("진행 중인 판의 순위를 확정할 수 없습니다.")

        seats = [self.players.index(uid) for uid in self.active]
        players = tuple(
            PlayerResult(role, self.scores[i], self._rank(i, seats) if i in seats else None)
            for i, role in enumerate(self.roles)
        )
        return MatchResult("early_exit" if len(seats) == 1 else "completed", players)

    def public_view(self) -> dict[str, object]:
        present = self.present or self.active
        seats = [self.players.index(uid) for uid in self.active]
        return {
            "finished": self.finished,
            "round": min(ROUNDS, self.turn // len(self.players) + 1),
            "turn": self.turn,
            "current": None if self.finished else self.active.index(self.players[self.seat]),
            "deadline": self.next_deadline,
            "words": list(self.words),
            "starting_letters": list(starting_letters(self.words[-1][-1])) if self.words and not self.finished else [],
            "message": self.message,
            "players": [
                {"role": self.roles[i], "score": self.scores[i],
                 "member": present.index(self.players[i]) if self.players[i] in present else None,
                 "rank": self._rank(i, seats)}
                for i in seats
            ],
        }


STORED_FIELDS = {field.name for field in fields(WordChainState)} - {"present"}


@lru_cache(maxsize=256)
def _valid_chain(words: tuple[str, ...], dictionary: str) -> bool:
    # 사전이 같아도 단어 순서가 다르면 다시 검증한다.
    if not words:
        return True
    previous = words[:-1]
    return _valid_chain(previous, dictionary) and rejection(words[-1], previous, dictionary) is None


class WordChainRules:
    game_type = "word_chain"
    policy = GamePolicy(
        min_players=2,
        max_players=MAX_PLAYERS,
        require_ready=True,
        start_requirement="손님이 한 명 이상 있어야 하며 모든 손님이 준비를 마쳐야 합니다.",
    )

    def start(self, members: tuple[int, ...]) -> WordChainState:
        roles = tuple(sample(ROLES, len(members)))
        return WordChainState(members, roles, (0,) * len(members), members, 0, time() + SECONDS)

    def restore(self, members: tuple[int, ...], data: dict[str, object]) -> WordChainState:
        if set(data) == {"finished"} and data["finished"] is (len(members) == 1):
            deadline = None if len(members) == 1 else LEGACY_START + SECONDS
            return WordChainState(
                members, ROLES[:len(members)], (0,) * len(members), members, 0, deadline, dictionary=LEGACY,
            )

        if "dictionary" not in data:
            data = {**data, "dictionary": LEGACY}
        if data.keys() != STORED_FIELDS:
            raise GameRestoreError("끝말잇기 저장 형식이 잘못되었습니다.")

        state = WordChainState(**{
            key: tuple(value) if isinstance(value, list) else value for key, value in data.items()
        })
        if not self._valid(state, members):
            raise GameRestoreError("끝말잇기 상태와 참가 인원이 일치하지 않습니다.")
        return replace(state, present=members) if state.active != members else state

    @staticmethod
    def _valid(state: WordChainState, members: tuple[int, ...]) -> bool:
        groups = state.players, state.active, state.roles, state.scores, state.words
        if not all(type(group) is tuple for group in groups):
            return False

        n = len(state.players)
        if not 1 <= n <= MAX_PLAYERS:
            return False
        if not all(type(uid) is int and uid > 0 for uid in (*state.players, *state.active)):
            return False
        if len(set(state.players)) != n:
            return False
        if tuple(uid for uid in state.players if uid in state.active) != state.active:
            return False
        if tuple(uid for uid in state.active if uid in members) != members:
            return False
        if not state.finished and state.active != members:
            return False
        if not all(role in ROLES for role in state.roles):
            return False
        if not (len(state.roles) == len(set(state.roles)) == len(state.scores) == n):
            return False
        if not all(type(v) is int for v in state.scores):
            return False

        if type(state.turn) is not int or not 0 <= state.turn <= n * ROUNDS:
            return False
        if state.finished != (state.turn == n * ROUNDS or len(state.active) == 1):
            return False
        if not state.finished:
            if state.players[state.seat] not in members:
                return False
            if type(state.next_deadline) not in (int, float) or not 0 < state.next_deadline < 1e11:
                return False

        if type(state.attempts) is not int or not 0 <= state.attempts <= MAX_ATTEMPTS:
            return False
        if not isinstance(state.message, str) or len(state.message) > 100:
            return False

        if len(state.words) > state.turn or not all(type(word) is str for word in state.words):
            return False
        if type(state.dictionary) is not str or state.dictionary not in SOURCES:
            return False
        return _valid_chain(state.words, state.dictionary)
