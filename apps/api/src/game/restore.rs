use super::{CAPACITY, Chain, Game, MAX_ATTEMPTS, ROLES, ROUNDS};
use crate::{error::*, lexicon::Lexicon};
use serde::Deserialize;
use serde_json::{Value, json};
use std::collections::HashSet;

fn preserves_order(ids: &[i64], all: &[i64]) -> bool {
    let mut iter = all.iter();
    ids.iter().all(|id| iter.any(|i| i == id))
}

impl Game {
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
        if self.session_version != 1 {
            return Err(CORRUPT);
        }
        self.state.validate_players(ids)?;
        self.state.validate_turn(ids)?;
        self.validate_history(ids)?;
        dict.verify(&self.state.words)
    }

    fn validate_history(&self, ids: &[i64]) -> Result<()> {
        let mut seen = HashSet::new();
        for key @ (source, id, request) in &self.processed {
            if !seen.insert(key)
                || *id <= 0
                || request.trim().is_empty()
                || request.chars().count() > 128
            {
                return Err(CORRUPT);
            }

            match source.as_str() {
                "action" => {}
                "departure" if request == "leave" && !ids.contains(id) => {}
                _ => return Err(CORRUPT),
            }
        }
        Ok(())
    }
}

impl Chain {
    fn validate_players(&self, ids: &[i64]) -> Result<()> {
        let count = self.players.len();
        if !(1..=CAPACITY).contains(&count)
            || ids.is_empty()
            || self.players.iter().any(|&id| id <= 0)
            || self.players.iter().collect::<HashSet<_>>().len() != count
            || !preserves_order(&self.active, &self.players)
            || !preserves_order(ids, &self.active)
        {
            return Err(CORRUPT);
        }

        if self.roles.len() != count
            || self.roles.iter().collect::<HashSet<_>>().len() != count
            || self
                .roles
                .iter()
                .any(|role| !ROLES.contains(&role.as_str()))
            || self.scores.len() != count
        {
            return Err(CORRUPT);
        }
        Ok(())
    }

    fn validate_turn(&self, ids: &[i64]) -> Result<()> {
        let total_turns = self.players.len() * ROUNDS;
        if self.turn > total_turns
            || self.words.len() > self.turn
            || self.attempts > MAX_ATTEMPTS
            || self.message.chars().count() > 100
        {
            return Err(CORRUPT);
        }

        // 종료 후 객실을 나가도 판이 끝날 때 확정한 순위는 유지한다.
        let finished = self.turn == total_turns || self.active.len() == 1;
        match (finished, self.next_deadline) {
            (true, None) => Ok(()),
            (false, Some(deadline))
                if deadline > 0.0
                    && deadline < 1e11
                    && self.active == ids
                    && ids.contains(&self.players[self.seat()]) =>
            {
                Ok(())
            }
            _ => Err(CORRUPT),
        }
    }
}
