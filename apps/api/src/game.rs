use crate::{
    error::*,
    lexicon::{Lexicon, Verdict, letters},
    now,
};
use rand::seq::SliceRandom;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

mod restore;
#[cfg(test)]
mod tests;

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
const TURN_SECONDS: f64 = 10.0;
const MAX_ATTEMPTS: usize = 50;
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
    // 시작할 때 정한 자리 순서대로 캐릭터와 점수를 기록한다.
    players: Vec<i64>,
    roles: Vec<String>,
    scores: Vec<i64>,
    // 도중에 나간 사람은 이 목록에서만 뺀다.
    active: Vec<i64>,
    turn: usize,
    #[serde(deserialize_with = "Deserialize::deserialize")]
    next_deadline: Option<f64>,
    words: Vec<String>,
    message: String,
    attempts: usize,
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
                next_deadline: Some(at + TURN_SECONDS),
            },
        }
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
        let seconds_left = self.state.seconds_left(id, turn, received)?;
        let verdict = dict.judge(word, &self.state.words)?;
        self.state.apply_verdict(word, verdict, seconds_left)?;

        self.processed.push(("action".into(), id, key.into()));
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
        let state = &mut self.state;
        state.active = remaining;
        if state.active.len() == 1 {
            state.next_deadline = None;
            state.message = "다른 참가자가 모두 나갔어요.".into();
        } else if state.players[state.seat()] == id {
            state.advance()
        }
    }

    pub fn results(&self) -> (&'static str, String) {
        let state = &self.state;
        let reason = if state.active.len() == 1 {
            "early_exit"
        } else {
            "completed"
        };
        let results: Vec<_> = (0..state.players.len()).map(|i| state.result(i)).collect();
        (reason, json!(results).to_string())
    }

    pub fn view(&self, ids: &[i64]) -> Value {
        let state = &self.state;
        let players: Vec<_> = state
            .active
            .iter()
            .map(|id| {
                let mut player = state.result(state.index(id));
                player["member"] = json!(ids.iter().position(|i| i == id));
                player
            })
            .collect();
        let current = state.next_deadline.and_then(|_| {
            state
                .active
                .iter()
                .position(|&id| id == state.players[state.seat()])
        });
        let starting_letters = if current.is_some() {
            letters(&state.words)
        } else {
            vec![]
        };

        let mut view = json!({
            "finished": state.next_deadline.is_none(),
            "round": ROUNDS.min(1 + state.turn / state.players.len()),
            "turn": state.turn,
            "current": current,
            "deadline": state.next_deadline,
            "words": state.words,
            "starting_letters": starting_letters,
            "message": state.message,
            "players": players,
        });
        if let Some(t) = state.next_deadline {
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

    fn seconds_left(&self, id: i64, turn: usize, received: f64) -> Result<f64> {
        let remaining = self.next_deadline.ok_or(CONFLICT)? - received;
        if turn != self.turn
            || self.players[self.seat()] != id
            || self.attempts >= MAX_ATTEMPTS
            || remaining <= 0.0
            || remaining > TURN_SECONDS
        {
            return Err(CONFLICT);
        }
        Ok(remaining)
    }

    fn apply_verdict(&mut self, word: &str, verdict: Verdict, seconds_left: f64) -> Result<()> {
        match verdict {
            Verdict::Accepted => {
                self.score(word, points_for_time(seconds_left))?;
                self.words.push(word.to_owned());
                self.advance();
                return Ok(());
            }
            Verdict::Duplicate => self.score("이미 사용한 단어예요", -10)?,
            Verdict::UnknownNoun => self.score("사전에 없는 명사예요", -5)?,
            Verdict::DeadEnd => self.score("한방 단어예요", 0)?,
            Verdict::WrongStart(allowed) => {
                let prefix = allowed
                    .iter()
                    .map(char::to_string)
                    .collect::<Vec<_>>()
                    .join("’ 또는 ‘");
                self.score(&format!("‘{prefix}’ 글자로 시작해 주세요"), 0)?;
            }
        }

        self.attempts += 1;
        Ok(())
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

        let total_turns = self.players.len() * ROUNDS;
        while self.turn < total_turns {
            self.turn += 1;
            if self.turn < total_turns && self.active.contains(&self.players[self.seat()]) {
                self.next_deadline = Some(now() + TURN_SECONDS);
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
        json!({"role": self.roles[i], "score": self.scores[i], "rank": rank})
    }
}

fn points_for_time(seconds_left: f64) -> i64 {
    if seconds_left >= 8.0 {
        10
    } else if seconds_left >= 5.0 {
        5
    } else if seconds_left >= 3.0 {
        3
    } else {
        1
    }
}
