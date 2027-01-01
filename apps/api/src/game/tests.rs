use super::*;
use crate::lexicon::tests::fixture;

#[test]
fn only_an_accepted_word_sets_the_next_starting_letter() {
    let dict = fixture();
    let ids = [1, 2];
    let mut game = Game::start(ids.to_vec(), 100.0);
    game.submit(&dict, 1, "unknown", 0, "없는말", 101.0)
        .unwrap();
    game.submit(&dict, 1, "blocked", 0, "기쁨", 102.0).unwrap();
    assert_eq!(game.state.turn, 0);
    assert_eq!(game.state.scores, [-5, 0]);
    assert_eq!(game.view(&ids)["starting_letters"], json!([]));

    // 첫 차례가 끝났어도 아직 인정된 단어가 없으면 다음 사람이 자유롭게 시작한다.
    game.timeout().unwrap();
    assert_eq!(game.view(&ids)["starting_letters"], json!([]));
    let received = game.deadline().unwrap() - 9.0;
    game.submit(&dict, 2, "first", 1, "사과", received).unwrap();
    assert_eq!(game.view(&ids)["round"], 2);
    assert_eq!(game.view(&ids)["starting_letters"], json!(["과"]));

    // 한 번 시작한 뒤에는 시간이 지나도 마지막 인정 단어를 유지한다.
    game.timeout().unwrap();
    assert_eq!(game.view(&ids)["starting_letters"], json!(["과"]));
    let received = game.deadline().unwrap() - 9.0;
    game.submit(&dict, 2, "second", 3, "과자", received)
        .unwrap();
    assert_eq!(game.state.words, ["사과", "과자"]);
    game.validate(&ids, &dict).unwrap();
}

#[test]
fn wrong_start_keeps_the_turn_for_a_second_try() {
    let dict = fixture();
    let mut game = Game::start(vec![1, 2], 100.0);
    let show = |word: &str, state: &Chain| {
        println!(
            "{word} → 턴 {}, 점수 {:?}, 인정 단어 {:?}",
            state.turn, state.scores, state.words
        );
    };

    game.submit(&dict, 1, "first", 0, "사과", 102.0).unwrap();
    show("사과", &game.state);

    // ‘역사’는 사전에 있지만 ‘과’로 시작하지 않는다. 남은 시간 안에 ‘과자’로 다시 시도한다.
    let deadline = game.deadline().unwrap();
    game.submit(&dict, 2, "miss", 1, "역사", deadline - 7.0)
        .unwrap();
    show("역사", &game.state);
    assert_eq!(game.state.words, ["사과"]);
    assert_eq!(game.state.scores, [10, 0]);
    assert_eq!(game.state.turn, 1);
    assert_eq!(game.state.attempts, 1);
    assert_eq!(game.deadline(), Some(deadline));
    assert!(
        game.state
            .message
            .ends_with(" / ‘과’ 글자로 시작해 주세요 +0점")
    );
    assert!(game.seen(2, "miss"));

    game.submit(&dict, 2, "retry", 1, "과자", deadline - 5.0)
        .unwrap();
    show("과자", &game.state);
    assert_eq!(game.state.words, ["사과", "과자"]);
    assert_eq!(game.state.scores, [10, 5]);
    assert_eq!(game.state.turn, 2);
    assert_eq!(game.state.attempts, 0);
}

#[test]
fn stale_turn_and_wrong_player_do_not_consume_an_attempt() {
    let dict = fixture();
    let mut game = Game::start(vec![1, 2], 100.0);
    let before = json!(game);
    for (player, turn) in [(2, 0), (1, 1)] {
        assert_eq!(
            game.submit(&dict, player, "rejected", turn, "사과", 101.0),
            Err(CONFLICT)
        );
        assert_eq!(json!(game), before);
    }
}

#[test]
fn duplicate_penalty_takes_priority_over_wrong_start() {
    let dict = fixture();
    let mut game = Game::start(vec![1, 2], 100.0);
    game.submit(&dict, 1, "first", 0, "사과", 101.0).unwrap();
    let deadline = game.deadline().unwrap();
    game.submit(&dict, 2, "repeat", 1, "사과", deadline - 4.0)
        .unwrap();
    assert_eq!(game.state.scores, [10, -10]);
    assert_eq!(game.state.turn, 1);
    assert!(
        game.state
            .message
            .ends_with(" / 이미 사용한 단어예요 -10점")
    );
}

#[test]
fn dead_ends_count_toward_the_attempt_limit() {
    let dict = fixture();
    let mut game = Game::start(vec![1, 2], 100.0);
    for attempt in 0..50 {
        game.submit(&dict, 1, &attempt.to_string(), 0, "기쁨", 101.0)
            .unwrap();
    }
    assert_eq!(
        game.submit(&dict, 1, "over", 0, "사과", 102.0),
        Err(CONFLICT)
    );
    assert!(!game.seen(1, "over"));
    assert_eq!(game.state.attempts, 50);
    assert_eq!(game.state.scores, [0, 0]);
    assert!(game.state.words.is_empty());
    assert_eq!(game.deadline(), Some(110.0));
    assert!(game.state.message.ends_with(" / 한방 단어예요 +0점"));
}

#[test]
fn restore_checks_the_suffix_after_a_cached_word() {
    let dict = fixture();
    let ids = [1, 2];
    let mut game = Game::start(ids.to_vec(), 100.0);
    game.submit(&dict, 1, "first", 0, "사과", 102.0).unwrap();
    game.validate(&ids, &dict).unwrap();

    let mut saved = json!(game);
    assert_eq!(saved["processed"], json!([["action", 1, "first"]]));
    // 이미 검증한 ‘사과’ 뒤에 잘못된 단어를 붙여 캐시가 오류를 가리지 않는지 확인한다.
    saved["state"]["turn"] = json!(2);
    saved["state"]["words"] = json!(["사과", "역사"]);
    let restored = Game::restore(&saved.to_string(), &ids, 110.0).unwrap();
    assert_eq!(restored.validate(&ids, &dict), Err(CORRUPT));
}

#[test]
fn score_uses_receipt_time_and_only_success_advances() {
    let dict = fixture();
    for (left, points) in [(8.0, 10), (5.0, 5), (3.0, 3), (0.01, 1)] {
        let mut game = Game::start(vec![1, 2], 100.0);
        assert_eq!(
            game.submit(&dict, 1, "late", 0, "사과", 110.0),
            Err(CONFLICT)
        );
        game.submit(&dict, 1, "bad", 0, "없는말", 100.1).unwrap();
        assert_eq!(game.deadline(), Some(110.0));
        game.submit(&dict, 1, "ok", 0, "사과", 110.0 - left)
            .unwrap();
        assert_eq!(game.state.scores[0], points - 5);
        game.submit(&dict, 2, "again", 1, "사과", now()).unwrap();
        game.timeout().unwrap();
        assert_eq!(game.state.scores[1], -20);
        assert_eq!(game.state.turn, 2);
    }
}

#[test]
fn restored_history_and_deadline_are_checked() {
    let dict = fixture();
    let ids = [1, 2];
    let mut game = Game::start(ids.to_vec(), now());
    game.submit(&dict, 1, "x", 0, "사과", now()).unwrap();
    let mut record = json!(game);
    let read = |v: &Value| {
        Game::restore(&v.to_string(), &ids, now()).and_then(|g| g.validate(&ids, &dict))
    };
    assert!(read(&record).is_ok());
    record["processed"] = json!([["action", 1, "x"], ["action", 1, "x"]]);
    assert_eq!(read(&record), Err(CORRUPT));
    record["processed"] = json!([["departure", 1, "leave"]]);
    assert_eq!(read(&record), Err(CORRUPT));
    record["processed"] = json!([]);
    // 종료된 판의 null과 달리 필드 자체가 없으면 손상된 기록이다.
    record["state"]
        .as_object_mut()
        .unwrap()
        .remove("next_deadline");
    assert_eq!(read(&record), Err(CORRUPT));
}

#[test]
fn departure_preserves_seats_and_finished_ranks() {
    let mut g = Game::start(vec![1, 2, 3, 4], now());
    g.state.scores = vec![5, 10, 5, 0];
    g.leave(2, vec![1, 3, 4]);
    // 두 번째 자리를 건너뛰면 남은 세 명이 8라운드 동안 총 24번 차례를 받는다.
    for _ in 0..24 {
        g.timeout().unwrap()
    }
    assert_eq!(g.deadline(), None);
    let (reason, raw) = g.results();
    let results: Value = serde_json::from_str(&raw).unwrap();
    assert_eq!(reason, "completed");
    assert_eq!(results[1]["rank"], Value::Null);
    assert_eq!(results[3]["rank"], 3);
    assert_eq!(g.view(&[4])["players"][0]["member"], Value::Null);
    assert_eq!(g.view(&[4])["players"][1]["rank"], 1);
}

#[test]
fn restored_games_keep_their_dictionary_and_separate_validation_cache() {
    let dict = fixture();
    let ids = [1, 2];
    let mut new = Game::start(ids.to_vec(), 100.0);
    let mut saved = json!(new);
    saved["state"].as_object_mut().unwrap().remove("dictionary");
    let mut old = Game::restore(&saved.to_string(), &ids, 100.0).unwrap();

    old.submit(&dict, 1, "a", 0, "이순신", 101.0).unwrap();
    old.validate(&ids, &dict).unwrap();
    assert_eq!(old.state.words, ["이순신"]);
    assert_eq!(json!(old)["state"]["dictionary"], "stdict_2019");

    let mut wrong = json!(old);
    wrong["state"]["dictionary"] = json!("nikl_202606");
    let restored = Game::restore(&wrong.to_string(), &ids, 100.0).unwrap();
    assert_eq!(restored.validate(&ids, &dict), Err(CORRUPT));
    wrong["state"]["dictionary"] = json!("unknown");
    assert!(Game::restore(&wrong.to_string(), &ids, 100.0).is_err());

    new.submit(&dict, 1, "b", 0, "이순신", 101.0).unwrap();
    assert_eq!(new.state.scores, [-5, 0]);
    new.submit(&dict, 1, "c", 0, "마라탕", 102.0).unwrap();
    assert_eq!(new.state.words, ["마라탕"]);
    new.validate(&ids, &dict).unwrap();
}
