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

/// 참가자 명단과 준비 상태를 함께 저장할지 구분한다.
pub enum SaveScope {
    RoomAndMembers,
    GameOnly,
}

impl Room {
    /// 객실과 판을 복원해 검증한다. 활성 객실이 없으면 `Ok(None)`을 반환한다.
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

    /// 한 번에 실행할 SQL을 구성한다. 같은 변경에 속한 문장은 쓰기 ID를 공유한다.
    pub fn prepare(
        &mut self,
        old: Option<&Self>,
        dict: &Lexicon,
        scope: SaveScope,
    ) -> Result<Vec<Statement>> {
        if self.status != "closed" {
            self.validate(dict)?;
        }

        // 버전은 앞선 변경과의 충돌을 검사하고, 쓰기 ID는 실제로 반영된 요청을 구별한다.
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

    /// 이전 판 상태와 참가 순서가 DB에 그대로 남아 있을 때만 판을 갱신한다.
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

    /// 객실을 먼저 저장한다. 쓰기 ID가 일치할 때만 퇴장자를 지우고 참가자 정보를 갱신한다.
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

/// 앞에서부터 같은 문자 수와 새 문자열에서 그 뒤에 남은 부분을 반환한다.
fn game_delta<'a>(previous: &str, current: &'a str) -> (usize, &'a str) {
    // SQLite의 substr는 문자를 센다. 한글 ‘사’는 UTF-8로 3바이트지만 여기서는 1이다.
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

        // 두 사람이 8라운드를 모두 시간 초과로 마치면 16번째 갱신에만 결과가 붙는다.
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
