use crate::{
    error::*,
    lexicon::{Dictionary, Lexicon, Verdict, letters},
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
    // 재시작 후에도 재전송을 구별하도록 처리 종류, 사용자 ID, 요청 키를 함께 저장한다.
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
    #[serde(default)]
    dictionary: Dictionary,
    words: Vec<String>,
    message: String,
    attempts: usize,
}

impl Game {
    /// 입장 순서대로 자리를 정하고 캐릭터를 중복 없이 배정한다.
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
                dictionary: Dictionary::Nikl202606,
                words: vec![],
                turn: 0,
                attempts: 0,
                message: String::new(),
                next_deadline: Some(at + TURN_SECONDS),
            },
        }
    }

    /// 현재 차례의 마감 시각을 반환한다. 판이 끝나면 `None`이다.
    pub fn deadline(&self) -> Option<f64> {
        self.state.next_deadline
    }

    /// 이번 판에서 이 참가자의 요청 키를 이미 처리했는지 확인한다.
    pub fn seen(&self, id: i64, key: &str) -> bool {
        self.processed
            .iter()
            .any(|(source, user, request)| source == "action" && *user == id && request == key)
    }

    /// 차례와 접수 시각을 확인한 뒤 사전 판정을 점수와 진행 상태에 반영한다.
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
        let verdict = dict
            .index(self.state.dictionary)
            .judge(word, &self.state.words)?;
        self.state.apply_verdict(word, verdict, seconds_left)?;

        // 오답도 기록해야 같은 요청이 다시 왔을 때 감점과 시도 횟수가 중복되지 않는다.
        self.processed.push(("action".into(), id, key.into()));
        Ok(())
    }

    /// 시간 초과로 감점해도 다음 사람은 마지막 인정 단어부터 이어 간다.
    pub fn timeout(&mut self) -> Result<()> {
        self.state.score("시간 초과", -10)?;
        self.state.advance();
        Ok(())
    }

    /// 한 명만 남으면 판을 끝낸다. 두 명 이상 남으면 나간 사람의 차례만 건너뛴다.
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

    /// 종료 사유와 저장용 결과를 만든다. 중도 이탈자의 점수도 원래 자리에 남긴다.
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

    /// 판 참가자와 현재 객실 명단을 대조해 화면에 보낼 상태를 만든다.
    pub fn view(&self, ids: &[i64]) -> Value {
        let state = &self.state;
        let players: Vec<_> = state
            .active
            .iter()
            .map(|id| {
                let mut player = state.result(state.index(id));
                // 판이 끝난 뒤 나간 사람은 순위표에 남고 객실 명단에서만 빠진다.
                player["member"] = json!(ids.iter().position(|i| i == id));
                player
            })
            .collect();
        // current는 응답의 players 배열을 가리키므로 중도 이탈자를 빼고 위치를 다시 찾는다.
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
    /// 이탈자의 자리까지 포함해 현재 차례의 자리 번호를 구한다.
    fn seat(&self) -> usize {
        self.turn % self.players.len()
    }

    /// 참가자 ID로 판을 시작할 때 배정한 자리를 찾는다.
    fn index(&self, id: &i64) -> usize {
        self.players.iter().position(|i| i == id).unwrap()
    }

    /// 제출할 수 있는 차례라면 서버가 요청을 접수했을 때 남은 초를 반환한다.
    fn seconds_left(&self, id: i64, turn: usize, received: f64) -> Result<f64> {
        let remaining = self.next_deadline.ok_or(CONFLICT)? - received;
        // 남은 시간이 한 턴보다 길면 이번 차례가 시작되기 전에 들어온 요청이다.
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

    /// 인정된 단어만 목록에 넣고 차례를 넘긴다. 오답은 기존 마감 시각을 유지한다.
    fn apply_verdict(&mut self, word: &str, verdict: Verdict, seconds_left: f64) -> Result<()> {
        match verdict {
            Verdict::Accepted => {
                self.score(word, points_for_time(seconds_left))?;
                self.words.push(word.to_owned());
                self.advance();
                return Ok(());
            }
            Verdict::Duplicate => self.score("이미 사용한 단어예요", -10)?,
            Verdict::UnknownNoun => self.score("게임 사전에 없는 단어예요", -5)?,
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

        // 감점이 없는 한방 단어와 첫 글자 오류도 한 번의 시도로 센다.
        self.attempts += 1;
        Ok(())
    }

    /// 현재 자리의 누적 점수를 갱신하고 이번 점수 변동을 안내 문구에 담는다.
    fn score(&mut self, reason: &str, points: i64) -> Result<()> {
        let i = self.seat();
        self.scores[i] = self.scores[i].checked_add(points).ok_or(CORRUPT)?;
        self.message = format!("{} / {reason} {points:+}점", self.roles[i]);
        Ok(())
    }

    /// 이탈자의 차례를 건너뛴다. 남은 차례가 없으면 마감 시각을 비워 판을 끝낸다.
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

    /// 중도 이탈자는 순위에서 제외하고 점수와 캐릭터만 남긴다.
    fn result(&self, i: usize) -> Value {
        // 자신보다 높은 점수만 세면 공동 1위가 두 명일 때 다음은 3위가 된다.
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

/// 정답을 접수했을 때 남은 시간으로 점수를 정한다. 경계값은 높은 점수에 포함한다.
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
