from domains.games.domain import GameRules


class GameRegistry:
    """시작과 복구에서 같은 게임 종류에 같은 규칙을 사용한다."""

    def __init__(self, default: GameRules, *others: GameRules):
        self._games: dict[str, GameRules] = {}
        for rules in (default, *others):
            key = rules.game_type
            if not isinstance(key, str) or not key or any(c.isspace() for c in key):
                raise ValueError("게임 종류를 공백 없이 입력해 주세요.")
            if key in self._games:
                raise ValueError(f"이미 등록된 게임입니다. {key}")
            self._games[key] = rules
        self._default = default

    def resolve(self, game_type: str | None = None) -> GameRules:
        if game_type is None:
            return self._default
        try:
            return self._games[game_type]
        except KeyError as exc:
            raise ValueError("등록되지 않은 게임입니다.") from exc
