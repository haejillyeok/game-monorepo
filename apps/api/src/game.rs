use crate::{
    error::*,
    lexicon::{Lexicon, letters},
    now,
};
use rand::seq::SliceRandom;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use std::collections::HashSet;

const ROLES: [&str; 12] = [
    "쥐",
    "소",
    "호랑이",
    "토끼",
    "용",
    "뱀",
    "말",
    "양",
    "원숭이",
    "닭",
    "개",
    "돼지",
];
const ROUNDS: usize = 8;
pub const CAPACITY: usize = 4;
pub const MAX_TURNS: usize = ROUNDS * CAPACITY;
pub const KIND: &str = "word_chain";

#[derive(Clone, Serialize, Deserialize)]
pub struct Game {
    session_version: u8,
    state: Chain,
    processed: Vec<(String, i64, String)>,
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Chain {
    players: Vec<i64>,
    roles: Vec<String>,
    scores: Vec<i64>,
    active: Vec<i64>,
    turn: usize,
    #[serde(deserialize_with = "Deserialize::deserialize")]
    next_deadline: Option<f64>,
    words: Vec<String>,
    message: String,
    attempts: usize,
}

fn ordered(ids: &[i64], all: &[i64]) -> bool {
    let mut iter = all.iter();
    ids.iter().all(|id| iter.any(|i| i == id))
}

impl Game {
    pub fn start(ids: Vec<i64>, at: f64) -> Self {
        let mut roles = ROLES;
        roles.shuffle(&mut rand::rng());
        let n = ids.len();
        Self {
            session_version: 1,
            processed: vec![],
            state: Chain {
                players: ids.clone(),
                active: ids,
                roles: roles[..n].iter().map(|r| r.to_string()).collect(),
                scores: vec![0; n],
                words: vec![],
                turn: 0,
                attempts: 0,
                message: String::new(),
                next_deadline: Some(at + 10.0),
            },
        }
    }

    pub fn restore(raw: &str, ids: &[i64], started: f64) -> Result<Self> {
        #[derive(Deserialize)]
        #[serde(untagged)]
        enum Saved {
            Current(Game),
            Bare(Chain),
            Legacy(Value),
        }
        match serde_json::from_str(raw).map_err(|_| CORRUPT)? {
            Saved::Current(g) => Ok(g),
            Saved::Bare(state) => Ok(Self {
                session_version: 1,
                state,
                processed: vec![],
            }),
            Saved::Legacy(v) if v == json!({"finished":ids.len()==1}) && ids.len() <= CAPACITY => {
                let mut game = Self::start(ids.to_vec(), started);
                game.state.roles = ROLES[..ids.len()].iter().map(|r| r.to_string()).collect();
                if ids.len() == 1 {
                    game.state.next_deadline = None
                }
                Ok(game)
            }
            _ => Err(CORRUPT),
        }
    }

    pub fn validate(&self, ids: &[i64], dict: &Lexicon) -> Result<()> {
        let s = &self.state;
        let n = s.players.len();
        if self.session_version != 1
            || !(1..=CAPACITY).contains(&n)
            || ids.is_empty()
            || s.players.iter().any(|&id| id <= 0)
            || s.players.iter().collect::<HashSet<_>>().len() != n
            || !ordered(&s.active, &s.players)
            || !ordered(ids, &s.active)
            || s.roles.len() != n
            || s.roles.iter().collect::<HashSet<_>>().len() != n
            || s.roles.iter().any(|r| !ROLES.contains(&r.as_str()))
            || s.scores.len() != n
            || s.turn > n * ROUNDS
            || s.words.len() > s.turn
            || s.attempts > 50
            || s.message.chars().count() > 100
            || s.next_deadline.is_none() != (s.turn == n * ROUNDS || s.active.len() == 1)
            || s.next_deadline.is_some_and(|t| {
                t <= 0.0 || t >= 1e11 || s.active != ids || !ids.contains(&s.players[s.seat()])
            })
        {
            return Err(CORRUPT);
        }
        let mut seen = HashSet::new();
        for key @ (source, id, request) in &self.processed {
            if !seen.insert(key)
                || *id <= 0
                || request.trim().is_empty()
                || request.chars().count() > 128
                || !(source == "action"
                    || source == "departure" && request == "leave" && !ids.contains(id))
            {
                return Err(CORRUPT);
            }
        }
        dict.verify(&s.words)
    }

    pub fn deadline(&self) -> Option<f64> {
        self.state.next_deadline
    }

    pub fn seen(&self, id: i64, key: &str) -> bool {
        self.processed
            .iter()
            .any(|(source, user, request)| source == "action" && *user == id && request == key)
    }

    pub fn submit(
        &mut self,
        dict: &Lexicon,
        id: i64,
        key: &str,
        turn: usize,
        word: &str,
        received: f64,
    ) -> Result<()> {
        let s = &mut self.state;
        let left = s.next_deadline.ok_or(CONFLICT)? - received;
        if turn != s.turn
            || s.players[s.seat()] != id
            || s.attempts >= 50
            || left <= 0.0
            || left > 10.0
        {
            return Err(CONFLICT);
        }
        let (reason, points) = dict.judge(word, &s.words, left)?;
        s.score(&reason, points)?;
        self.processed.push(("action".into(), id, key.into()));
        if points > 0 {
            s.words.push(word.into());
            s.advance()
        } else {
            s.attempts += 1
        }
        Ok(())
    }

    pub fn timeout(&mut self) -> Result<()> {
        self.state.score("시간 초과", -10)?;
        self.state.advance();
        Ok(())
    }

    pub fn leave(&mut self, id: i64, remaining: Vec<i64>) {
        self.processed
            .push(("departure".into(), id, "leave".into()));
        let s = &mut self.state;
        s.active = remaining;
        if s.active.len() == 1 {
            s.next_deadline = None;
            s.message = "다른 참가자가 모두 나갔어요.".into();
        } else if s.players[s.seat()] == id {
            s.advance()
        }
    }

    pub fn results(&self) -> (&'static str, String) {
        let s = &self.state;
        let reason = if s.active.len() == 1 {
            "early_exit"
        } else {
            "completed"
        };
        let results: Vec<_> = (0..s.players.len()).map(|i| s.result(i)).collect();
        (reason, json!(results).to_string())
    }

    pub fn view(&self, ids: &[i64]) -> Value {
        let s = &self.state;
        let players: Vec<_> = s
            .active
            .iter()
            .map(|id| {
                let mut player = s.result(s.index(id));
                player["member"] = json!(ids.iter().position(|i| i == id));
                player
            })
            .collect();
        let current = s
            .next_deadline
            .and_then(|_| s.active.iter().position(|&id| id == s.players[s.seat()]));
        let mut view = json!({"finished":s.next_deadline.is_none(),"round":ROUNDS.min(1+s.turn/s.players.len()),
            "turn":s.turn,"current":current,"deadline":s.next_deadline,"words":s.words,
            "starting_letters":if current.is_some(){letters(&s.words)}else{vec![]},
            "message":s.message,"players":players});
        if let Some(t) = s.next_deadline {
            view["remaining_ms"] = json!(((t - now()) * 1000.0).round() as u64)
        }
        view
    }
}

impl Chain {
    fn seat(&self) -> usize {
        self.turn % self.players.len()
    }
    fn index(&self, id: &i64) -> usize {
        self.players.iter().position(|i| i == id).unwrap()
    }

    fn score(&mut self, reason: &str, points: i64) -> Result<()> {
        let i = self.seat();
        self.scores[i] = self.scores[i].checked_add(points).ok_or(CORRUPT)?;
        self.message = format!("{} / {reason} {points:+}점", self.roles[i]);
        Ok(())
    }

    fn advance(&mut self) {
        self.attempts = 0;
        self.next_deadline = None;
        while self.turn < self.players.len() * ROUNDS {
            self.turn += 1;
            if self.turn < self.players.len() * ROUNDS
                && self.active.contains(&self.players[self.seat()])
            {
                self.next_deadline = Some(now() + 10.0);
                break;
            }
        }
    }

    fn result(&self, i: usize) -> Value {
        let rank = self.active.contains(&self.players[i]).then(|| {
            1 + self
                .active
                .iter()
                .filter(|id| self.scores[self.index(id)] > self.scores[i])
                .count()
        });
        json!({"role":self.roles[i],"score":self.scores[i],"rank":rank})
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::lexicon::tests::fixture;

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
}
