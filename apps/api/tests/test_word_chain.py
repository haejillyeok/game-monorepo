from dataclasses import replace

import pytest

from domains.games.domain import GameRestoreError, GameSession, InvalidAction, PlayerLeft, TurnDeadline
from domains.word_chain.lexicon import can_continue, rejection, starting_letters
from domains.word_chain.noun_index import CURRENT, LEGACY, SOURCES
from domains.word_chain.rules import SubmitWord, WordChainRules


@pytest.mark.parametrize(("seconds", "points"), [(10, 10), (8, 10), (7.9, 5), (5, 5), (3, 3), (0.1, 1)])
def test_time_score(seconds, points):
    state = WordChainRules().start((1, 2))
    result = state.apply(SubmitWord("m", 1, state.next_deadline - seconds, "a", 0, "사과"))
    assert result.scores == (points, 0)
    assert result.turn == 1


def test_delayed_correct_word_keeps_score_and_grants_full_next_turn(monkeypatch):
    now = 90
    monkeypatch.setattr("domains.word_chain.rules.time", lambda: now)
    state = WordChainRules().start((1, 2))
    action = SubmitWord("m", 1, 95, "first", 0, "사과")

    now = 110
    following = state.apply(action)
    assert following.scores == (5, 0)
    assert following.next_deadline == 120
    assert following.apply(TurnDeadline("m", 100, now)) is following

    now = 119
    result = following.apply(SubmitWord("m", 2, now, "second", 1, "과자"))
    assert result.scores == (5, 1)


def test_retries_timeouts_and_departure(monkeypatch):
    game = GameSession.start(WordChainRules(), (1, 2, 3))
    deadline = game.state.next_deadline
    monkeypatch.setattr("domains.word_chain.rules.time", lambda: deadline - 5)
    action = SubmitWord(game.match_id, 1, deadline - 5, "a", 0, "기쁨")
    game = game.apply(action)
    assert game.state.scores == (0, 0, 0)
    assert game.state.next_deadline == deadline
    with pytest.raises(InvalidAction):
        game.apply(replace(action, request_id="late", received_at=deadline))

    game = game.apply(replace(action, word="사과", request_id="b"))
    for key, word in enumerate(("사과", "사과", "과뫄뫄", "기차")):
        wrong = SubmitWord(game.match_id, 2, deadline, str(key), 1, word)
        game = game.apply(wrong)
        assert game.apply(wrong) is game
    assert game.state.scores == (5, -25, 0)
    assert game.state.next_deadline == deadline + 5

    timeout = TurnDeadline(game.match_id, deadline + 5, deadline + 5)
    game = game.apply(timeout)
    assert game.state.scores == (5, -35, 0)
    assert game.apply(timeout) is game
    game = game.apply(PlayerLeft(game.match_id, 3, (1, 2)))
    assert game.state.view(1)["current"] == 0
    assert game.state.view(1)["round"] == 2
    assert not game.state.finished
    game = game.apply(PlayerLeft(game.match_id, 2, (1,)))
    assert game.state.finished and game.state.next_deadline is None


def test_four_players_restore_each_turn_and_finish_without_input():
    rules = WordChainRules()
    members = (11, 12, 13, 14)
    game = GameSession.start(rules, members)
    for turn in range(32):
        game = GameSession.restore(rules, game.match_id, members, game.dump())
        view = game.state.view(11)
        assert view["round"] == turn // 4 + 1
        assert view["current"] == turn % 4
        due = game.state.next_deadline
        assert game.apply(TurnDeadline(game.match_id, due, due - 1)) is game
        game = game.apply(TurnDeadline(game.match_id, due, due))
    assert game.state.finished and game.state.next_deadline is None
    assert game.state.scores == (-80,) * 4
    assert all(p["rank"] == 1 for p in game.state.view(11)["players"])


def test_non_current_departure_does_not_restart_timer():
    state = WordChainRules().start((1, 2, 3))
    result = state.apply(PlayerLeft("m", 2, (1, 3)))
    assert result.next_deadline == state.next_deadline
    next_state = result.apply(TurnDeadline("m", state.next_deadline, state.next_deadline))
    assert next_state.turn == 2
    assert next_state.view(3)["current"] == 1


@pytest.mark.parametrize(("first", "second"), [
    ("사랑", "랑데부"), ("사랑", "낭만"), ("능력", "역사"), ("법률", "율동"),
    ("음료", "요리"), ("남녀", "여자"), ("조류", "유리"), ("요리", "이사"),
])
def test_initial_sound_chain_survives_restore(first, second):
    rules = WordChainRules()
    state = rules.start((1, 2))
    for turn, word in enumerate((first, second)):
        state = state.apply(SubmitWord("m", turn + 1, state.next_deadline - 9, str(turn), turn, word))
    assert state.words == (first, second)
    assert state.scores == (10, 10)
    assert rules.restore((1, 2), state.dump()).words == state.words


def test_initial_sound_is_one_way_and_preserves_final():
    assert starting_letters("랑") == ("랑", "낭")
    assert starting_letters("낭") == ("낭",)
    assert starting_letters("역") == ("역",)
    assert rejection("나라", ("사랑",)) == ("‘랑’ 또는 ‘낭’ 글자로 시작해 주세요", 0)
    assert rejection("낭만", ("낭만", "사랑")) == ("이미 사용한 단어예요", -10)
    state = replace(WordChainRules().start((1, 2)), words=("사랑",), turn=1)
    assert state.view(2)["starting_letters"] == ["랑", "낭"]


def test_initial_sound_must_lead_to_an_unused_playable_word():
    assert can_continue("그룹", ())
    assert can_continue("그룹", ("눕혀묻기",))
    assert not can_continue("그룹", ("눕혀묻기", "눕방", "눕방러"))
    assert not can_continue("그룹", ("눕혀묻기",), LEGACY)
    assert not can_continue("나트륨", (), LEGACY)
    assert rejection("나트륨", ()) is None
    assert rejection("윰차", ("나트륨",)) is None
    assert not can_continue("나트륨", ("윰차",))


def test_reject_dead_end_before_it_blocks_every_remaining_turn():
    state = WordChainRules().start((1, 2))
    now = state.next_deadline - 8
    blocked = state.apply(SubmitWord("m", 1, now, "a", 0, "기쁨"))
    assert blocked.words == ()
    assert blocked.turn == 0 and blocked.next_deadline == state.next_deadline
    assert blocked.scores == (0, 0) and "한방" in blocked.message
    assert blocked.apply(SubmitWord("m", 1, now, "b", 0, "사과")).words == ("사과",)


def test_only_unused_follow_up_can_keep_a_chain_open():
    # 사전에서 숍으로 시작하는 명사는 숍제 하나뿐이다.
    assert can_continue("워크숍", ())
    assert not can_continue("워크숍", ("숍제",))


@pytest.mark.parametrize("words", [["기쁨"], ["숍제", "제사", "사워", "워크숍"]])
def test_restore_rejects_unplayable_chain(words):
    rules = WordChainRules()
    data = rules.start((1, 2)).dump()
    with pytest.raises(GameRestoreError):
        rules.restore((1, 2), {**data, "turn": len(words), "words": words})


def test_restore_checks_each_word_against_only_its_predecessors():
    rules = WordChainRules()
    data = rules.start((1, 2)).dump()
    state = rules.restore((1, 2), {**data, "turn": 2, "words": ["워크숍", "숍제"]})
    assert state.words == ("워크숍", "숍제")


@pytest.mark.parametrize("members", [(1,), (1, 2)])
def test_legacy_game_without_word_history_still_restores(members):
    finished = len(members) == 1
    state = WordChainRules().restore(members, {"finished": finished})
    assert state.finished is finished
    assert state.words == ()


@pytest.mark.parametrize("bad", [
    {"players": [[1], 2]}, {"roles": ["쥐", {}]}, {"words": [[]], "turn": 1},
    {"active": None}, {"turn": "0"}, {"present": []}, {"unexpected": 0},
])
def test_malformed_word_chain_data_is_a_restore_error(bad):
    rules = WordChainRules()
    data = rules.start((1, 2)).dump()
    with pytest.raises(GameRestoreError):
        rules.restore((1, 2), {**data, **bad})


def test_restore_propagates_validator_bug(monkeypatch):
    rules = WordChainRules()
    data = rules.start((1, 2)).dump()

    def broken(state, members):
        raise TypeError("검증 코드 오류")

    monkeypatch.setattr(rules, "_valid", broken)
    with pytest.raises(TypeError, match="검증 코드 오류"):
        rules.restore((1, 2), data)


def test_noun_blocks_keep_exact_word_boundaries():
    from domains.word_chain.lexicon import is_noun

    assert is_noun("사과")
    assert not is_noun("사")
    assert not is_noun("사과\n사과")
    assert not is_noun("")


@pytest.mark.parametrize("dictionary", [CURRENT, LEGACY])
def test_noun_index_matches_source_and_is_read_only(dictionary):
    import gzip
    import sqlite3
    from itertools import zip_longest

    from domains.word_chain import lexicon

    db = lexicon._open_index(dictionary)
    with gzip.open(SOURCES[dictionary], "rt", encoding="utf-8") as source:
        rows = db.execute("SELECT word FROM nouns ORDER BY word")
        for row, line in zip_longest(rows, source):
            assert row == (line.rstrip(),)
    with pytest.raises(sqlite3.OperationalError, match="readonly"):
        db.execute("DELETE FROM nouns")


def test_chain_cache_matches_the_entire_ordered_prefix(monkeypatch):
    from domains.word_chain import rules

    original = rules.rejection
    checked = []

    def record(word, previous, dictionary):
        checked.append((word, previous))
        return original(word, previous, dictionary)

    rules._valid_chain.cache_clear()
    monkeypatch.setattr(rules, "rejection", record)
    game = WordChainRules()
    data = game.start((1, 2)).dump()
    game.restore((1, 2), {**data, "turn": 1, "words": ["사과"]})
    game.restore((1, 2), {**data, "turn": 2, "words": ["사과", "과자"]})
    assert checked == [("사과", ()), ("과자", ("사과",))]
    with pytest.raises(GameRestoreError):
        game.restore((1, 2), {**data, "turn": 2, "words": ["과자", "사과"]})


@pytest.mark.parametrize("value", [None, [], "unsupported", 1])
def test_unknown_dictionary_is_a_restore_error(value):
    rules = WordChainRules()
    data = rules.start((1, 2)).dump()
    with pytest.raises(GameRestoreError):
        rules.restore((1, 2), {**data, "dictionary": value})


def test_dictionary_is_fixed_for_the_match_and_its_cached_history():
    rules = WordChainRules()
    data = rules.start((1, 2)).dump()
    assert data.pop("dictionary") == CURRENT
    data.update(turn=1, words=["이순신"])
    old = rules.restore((1, 2), data)
    assert old.dictionary == LEGACY
    assert rules.restore((1, 2), old.dump()) == old
    with pytest.raises(GameRestoreError):
        rules.restore((1, 2), {**data, "dictionary": CURRENT})

    old = rules.restore((1, 2), {**data, "turn": 0, "words": []})
    retry = old.apply(SubmitWord("m", 1, old.next_deadline - 9, "a", 0, "마라탕"))
    assert retry.words == () and retry.scores == (-5, 0)
    accepted = retry.apply(SubmitWord("m", 1, old.next_deadline - 8, "b", 0, "이순신"))
    assert accepted.words == ("이순신",)
