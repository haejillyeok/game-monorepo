use super::Room;
use crate::{
    db::{Db, Statement},
    error::*,
    game::{Game, KIND},
    lexicon::Lexicon,
    sql::*,
};
use serde_json::{Value, json};
use uuid::Uuid;

pub enum SaveScope {
    RoomAndMembers,
    GameOnly,
}

impl Room {
    pub async fn load(db: &Db, dict: &Lexicon, id: &str, started: f64) -> Result<Option<Self>> {
        let rows = db.query(READ_ROOM, json!([id])).await?;
        let Some(row) = rows.first() else {
            return Ok(None);
        };

        let raw = row.first().and_then(Value::as_str).ok_or(INTERNAL)?;
        let mut room: Self = serde_json::from_str(raw).map_err(|_| CORRUPT)?;
        if room.id != id || room.version == 0 {
            return Err(CORRUPT);
        }
        if let Some(game_state) = &room.raw {
            room.game = Some(Game::restore(game_state, &room.ids(), started)?);
        }
        room.validate(dict)?;
        Ok(Some(room))
    }

    pub fn prepare(
        &mut self,
        old: Option<&Self>,
        dict: &Lexicon,
        scope: SaveScope,
    ) -> Result<Vec<Statement>> {
        if self.status != "closed" {
            self.validate(dict)?;
        }

        self.version += 1;
        self.write = Uuid::new_v4().to_string();
        self.raw = self
            .game
            .as_ref()
            .map(serde_json::to_string)
            .transpose()
            .map_err(|_| INTERNAL)?;

        let ids = json!(self.ids()).to_string();
        let mut batch = match scope {
            SaveScope::GameOnly => vec![self.update_game(old.ok_or(CONFLICT)?, &ids)?],
            SaveScope::RoomAndMembers => self.room_statements(old, &ids),
        };

        // 종료 후 퇴장할 때는 이미 확정한 결과를 다시 쓰지 않는다.
        if old.is_some_and(|room| room.status == "playing") && self.status == "finished" {
            let (reason, results) = self.game.as_ref().ok_or(CORRUPT)?.results();
            batch.push(Statement::new(
                INSERT_RESULTS,
                json!([reason, results, self.id, self.write]),
            ));
        }
        Ok(batch)
    }

    fn update_game(&self, old: &Self, ids: &str) -> Result<Statement> {
        let previous = old.raw.as_deref().ok_or(CORRUPT)?;
        let current = self.raw.as_deref().ok_or(CORRUPT)?;
        let (prefix, suffix) = game_delta(previous, current);

        Ok(Statement::new(
            UPDATE_GAME,
            json!([
                prefix,
                suffix,
                self.status,
                self.write,
                self.id,
                old.version,
                self.match_id,
                KIND,
                previous,
                ids
            ]),
        ))
    }

    fn room_statements(&self, old: Option<&Self>, ids: &str) -> Vec<Statement> {
        let (id, write, match_id) = (&self.id, &self.write, &self.match_id);
        let room = match old {
            Some(old) => Statement::new(
                UPDATE_ROOM,
                json!([
                    self.name,
                    self.status,
                    self.password,
                    write,
                    match_id,
                    match_id,
                    match_id,
                    self.raw,
                    self.status,
                    id,
                    old.version,
                    KIND,
                    ids
                ]),
            ),
            None => Statement::new(
                INSERT_ROOM,
                json!([
                    id,
                    self.name,
                    self.password,
                    write,
                    KIND,
                    id,
                    self.members[0].id
                ]),
            ),
        };

        let ready: Vec<_> = self
            .members
            .iter()
            .filter(|p| p.ready)
            .map(|p| p.id)
            .collect();
        vec![
            room,
            Statement::new(REMOVE_MEMBERS, json!([id, id, write, ids])),
            Statement::new(
                SAVE_MEMBERS,
                json!([id, id, json!(ready).to_string(), ids, id, write]),
            ),
        ]
    }
}

// SQLite substr는 문자 수를 받는다. 바뀐 부분은 새 문자열에서 그대로 빌린다.
fn game_delta<'a>(previous: &str, current: &'a str) -> (usize, &'a str) {
    let mut prefix = 0;
    let mut suffix = current;
    for letter in previous.chars() {
        let Some(rest) = suffix.strip_prefix(letter) else {
            break;
        };
        prefix += 1;
        suffix = rest;
    }
    (prefix, suffix)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{lexicon::tests::fixture, room::User};

    #[test]
    fn game_delta_counts_characters_and_borrows_the_new_suffix() {
        assert_eq!(game_delta("사과", "사자"), (1, "자"));
        assert_eq!(game_delta("사과", "사과🍎"), (2, "🍎"));
        assert_eq!(game_delta("사과🍎", "사과"), (2, ""));
        assert_eq!(game_delta("사과", "사과"), (2, ""));
        assert_eq!(game_delta("사과", "과자"), (0, "과자"));
    }

    #[test]
    fn only_the_last_timeout_writes_match_results() {
        let dict = fixture();
        let player = |id| User {
            id,
            name: format!("참가자{id}"),
            tag: "ABC123".into(),
            ready: false,
        };
        let mut room = Room::new("room".into(), player(10000001));
        room.name = "끝말잇기".into();
        room.members.push(player(10000002));
        room.status = "playing".into();
        room.match_id = Some("match".into());
        room.game = Some(Game::start(room.ids(), 100.0));
        room.prepare(None, &dict, SaveScope::RoomAndMembers)
            .unwrap();

        for turn in 1..=16 {
            let previous = room.clone();
            room.timeout().unwrap();
            let batch = room
                .prepare(Some(&previous), &dict, SaveScope::GameOnly)
                .unwrap();
            assert_eq!(batch[0].sql, UPDATE_GAME);
            if turn < 16 {
                assert_eq!(batch.len(), 1);
                continue;
            }
            assert_eq!(batch.len(), 2);
            assert_eq!(batch[1].sql, INSERT_RESULTS);
            assert_eq!(batch[1].params[0], "completed");
            let results: Value =
                serde_json::from_str(batch[1].params[1].as_str().unwrap()).unwrap();
            assert_eq!(results[1]["score"], -80);
            assert_eq!(batch[1].params[3], room.write);
        }

        let finished = room.clone();
        room.leave(10000002).unwrap();
        let batch = room
            .prepare(Some(&finished), &dict, SaveScope::RoomAndMembers)
            .unwrap();
        assert!(
            batch
                .iter()
                .all(|statement| statement.sql != INSERT_RESULTS)
        );
    }
}
