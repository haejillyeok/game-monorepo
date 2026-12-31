use crate::{
    db::{Db, Statement},
    error::*,
    game::{CAPACITY, Game, KIND},
    lexicon::Lexicon,
    now,
    sql::*,
};
use ring::pbkdf2::{self, PBKDF2_HMAC_SHA256};
use serde::Deserialize;
use serde_json::{Value, json};
use std::num::NonZeroU32;
use uuid::Uuid;

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct User {
    pub id: i64,
    pub name: String,
    pub tag: String,
    pub ready: bool,
}

impl User {
    pub fn public_id(&self) -> String {
        format!("{}#{}", self.name, self.tag)
    }
    pub fn profile(&self) -> Value {
        json!({"public_id":self.public_id(),"display_name":self.name,"tag":self.tag})
    }
    pub fn valid(&self) -> bool {
        self.id >= 10000000
            && !self.name.is_empty()
            && self.name.trim() == self.name
            && !self.name.contains(['#', '/', '\0'])
            && self.tag.len() == 6
            && self
                .tag
                .bytes()
                .all(|b| b.is_ascii_uppercase() || b.is_ascii_digit())
    }
}

#[derive(Clone, Deserialize)]
pub struct Room {
    pub id: String,
    name: String,
    pub status: String,
    password: Option<String>,
    pub version: u64,
    #[serde(rename = "writeID")]
    pub write: String,
    #[serde(rename = "matchID")]
    match_id: Option<String>,
    #[serde(rename = "type")]
    kind: String,
    pub members: Vec<User>,
    raw: Option<String>,
    #[serde(skip)]
    game: Option<Game>,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Op {
    Create,
    Configure,
    Quick,
    Join,
    Ready,
    Start,
    Leave,
    Rematch,
    Words,
    Show,
}

const ROUNDS: NonZeroU32 = NonZeroU32::new(600000).unwrap();
fn credentials(value: &str) -> Result<([u8; 16], [u8; 32])> {
    let (s, h) = value.split_once(':').ok_or(CORRUPT)?;
    let (mut salt, mut hash) = ([0; 16], [0; 32]);
    hex::decode_to_slice(s, &mut salt).map_err(|_| CORRUPT)?;
    hex::decode_to_slice(h, &mut hash).map_err(|_| CORRUPT)?;
    Ok((salt, hash))
}

async fn password(value: &str, verify: Option<String>) -> Result<String> {
    if value.trim().is_empty() {
        return Err(PASSWORD_ERROR);
    }
    let value = value.to_owned();
    tokio::task::spawn_blocking(move || {
        if let Some(existing) = verify {
            let (salt, hash) = credentials(&existing)?;
            pbkdf2::verify(PBKDF2_HMAC_SHA256, ROUNDS, &salt, value.as_bytes(), &hash)
                .map_err(|_| PASSWORD_ERROR)?;
            return Ok(existing);
        }
        let salt = rand::random::<[u8; 16]>();
        let mut hash = [0; 32];
        pbkdf2::derive(
            PBKDF2_HMAC_SHA256,
            ROUNDS,
            &salt,
            value.as_bytes(),
            &mut hash,
        );
        Ok(format!("{}:{}", hex::encode(salt), hex::encode(hash)))
    })
    .await
    .map_err(|_| INTERNAL)?
}

impl Room {
    pub fn new(id: String, user: User) -> Self {
        Self {
            id,
            name: String::new(),
            status: "waiting".into(),
            members: vec![user],
            version: 0,
            password: None,
            write: String::new(),
            kind: KIND.into(),
            match_id: None,
            raw: None,
            game: None,
        }
    }

    pub async fn load(db: &Db, dict: &Lexicon, id: &str, started: f64) -> Result<Option<Self>> {
        let rows = db.query(READ_ROOM, json!([id])).await?;
        let Some(row) = rows.first() else {
            return Ok(None);
        };
        let mut r: Self =
            serde_json::from_str(row.first().and_then(Value::as_str).ok_or(INTERNAL)?)
                .map_err(|_| CORRUPT)?;
        if r.id != id || r.version == 0 {
            return Err(CORRUPT);
        }
        if let Some(raw) = &r.raw {
            r.game = Some(Game::restore(raw, &r.ids(), started)?)
        }
        r.validate(dict)?;
        Ok(Some(r))
    }

    fn validate(&self, dict: &Lexicon) -> Result<()> {
        if self.kind != KIND
            || self.name.trim().is_empty()
            || !(1..=CAPACITY).contains(&self.members.len())
        {
            return Err(CORRUPT);
        }
        for (i, user) in self.members.iter().enumerate() {
            if !user.valid()
                || self.index(user.id) != Some(i)
                || user.ready && (i == 0 || self.status != "waiting")
            {
                return Err(CORRUPT);
            }
        }
        if let Some(hash) = &self.password {
            credentials(hash)?;
        }
        match (&self.game, &self.match_id, self.status.as_str()) {
            (None, None, "waiting") => Ok(()),
            (Some(g), Some(id), "playing" | "finished")
                if !id.trim().is_empty()
                    && (self.status == "finished") == g.deadline().is_none() =>
            {
                g.validate(&self.ids(), dict)
            }
            _ => Err(CORRUPT),
        }
    }

    pub fn same(&self, r: &Self) -> bool {
        self.version == r.version
            && self.write == r.write
            && self.members == r.members
            && self.name == r.name
            && self.password == r.password
            && self.status == r.status
            && self.match_id == r.match_id
            && self.raw == r.raw
    }

    fn ids(&self) -> Vec<i64> {
        self.members.iter().map(|m| m.id).collect()
    }
    pub fn index(&self, id: i64) -> Option<usize> {
        self.members.iter().position(|m| m.id == id)
    }
    pub fn deadline(&self) -> Option<f64> {
        self.game.as_ref().and_then(Game::deadline)
    }

    pub fn detail(&self) -> Value {
        let members: Vec<_> = self
            .members
            .iter()
            .enumerate()
            .map(|(i, m)| {
                let mut profile = m.profile();
                profile["is_host"] = json!(i == 0);
                profile["ready"] = json!(m.ready);
                profile
            })
            .collect();
        let game = self.game.as_ref().map(
            |g| json!({"game_type":KIND,"match_id":self.match_id,"state":g.view(&self.ids())}),
        );
        json!({"id":self.id,"name":self.name,"status":self.status,"is_private":self.password.is_some(),"members":members,"game":game})
    }

    pub fn duplicate(&self, id: i64, body: &Value) -> bool {
        self.index(id).is_some()
            && self.match_id.as_deref() == body["match_id"].as_str()
            && self
                .game
                .as_ref()
                .is_some_and(|g| g.seen(id, body["request_id"].as_str().unwrap_or_default()))
    }

    pub async fn apply(
        &mut self,
        dict: &Lexicon,
        op: Op,
        user: &User,
        body: &Value,
        received: f64,
    ) -> Result<()> {
        let seat = self.index(user.id);
        if op == Op::Leave {
            return self.leave(user.id);
        }
        if op == Op::Words {
            if self.match_id.as_deref() != body["match_id"].as_str() {
                return Err(CONFLICT);
            }
            seat.ok_or(NOT_MEMBER)?;
            self.game.as_mut().ok_or(CONFLICT)?.submit(
                dict,
                user.id,
                body["request_id"].as_str().ok_or(INVALID)?,
                body["turn"].as_u64().ok_or(INVALID)? as usize,
                body["word"].as_str().ok_or(INVALID)?,
                received,
            )?;
            self.check_end();
            return Ok(());
        }
        if op != Op::Rematch && self.status != "waiting" {
            return Err(NOT_WAITING);
        }
        match op {
            Op::Join | Op::Quick => {
                if seat.is_some() {
                    return Err(JOINED);
                }
                if self.members.len() >= CAPACITY {
                    return Err(FULL);
                }
                if self.password.is_some() {
                    password(
                        body["password"].as_str().ok_or(PASSWORD_ERROR)?,
                        self.password.clone(),
                    )
                    .await?;
                }
                self.members.push(user.clone());
            }
            Op::Ready => {
                let i = seat.ok_or(NOT_MEMBER)?;
                if i == 0 {
                    return Err(GUEST_ONLY);
                }
                self.members[i].ready = body["ready"].as_bool().ok_or(INVALID)?;
            }
            _ if seat != Some(0) => return Err(HOST_ONLY),
            Op::Create | Op::Configure => {
                if let Some(name) = body["name"].as_str() {
                    self.name = name.trim().into()
                }
                if self.name.is_empty() {
                    return Err(NAME_ERROR);
                }
                if let Some(p) = body.get("password") {
                    self.password = match p.as_str() {
                        None => None,
                        Some(v) => Some(password(v, None).await?),
                    }
                }
            }
            Op::Start => {
                if self.members.len() < 2 || self.members[1..].iter().any(|p| !p.ready) {
                    return Err(NOT_READY);
                }
                for member in &mut self.members {
                    member.ready = false
                }
                self.match_id = Some(Uuid::new_v4().to_string());
                self.game = Some(Game::start(self.ids(), now()));
                self.status = "playing".into();
            }
            Op::Rematch => {
                if self.status != "finished"
                    || self.match_id.as_deref() != body["match_id"].as_str()
                {
                    return Err(CONFLICT);
                }
                self.clear("waiting");
            }
            _ => return Err(INVALID),
        }
        Ok(())
    }

    pub fn leave(&mut self, id: i64) -> Result<()> {
        let i = self.index(id).ok_or(NOT_MEMBER)?;
        self.members.remove(i);
        if self.members.is_empty() {
            self.clear("closed");
            return Ok(());
        }
        self.members[0].ready = false;
        if self.status == "playing" {
            let ids = self.ids();
            self.game.as_mut().ok_or(CORRUPT)?.leave(id, ids);
            self.check_end()
        }
        Ok(())
    }

    pub fn timeout(&mut self) -> Result<()> {
        self.game.as_mut().ok_or(CORRUPT)?.timeout()?;
        self.check_end();
        Ok(())
    }

    fn check_end(&mut self) {
        if self.deadline().is_none() {
            self.status = "finished".into()
        }
    }

    fn clear(&mut self, status: &str) {
        self.status = status.into();
        self.game = None;
        self.match_id = None;
    }

    pub fn prepare(
        &mut self,
        old: Option<&Self>,
        dict: &Lexicon,
        game_only: bool,
    ) -> Result<Vec<Statement>> {
        if self.status != "closed" {
            self.validate(dict)?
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
        let (id, write, mid) = (&self.id, &self.write, &self.match_id);
        let mut batch = vec![];
        if game_only {
            let old = old.ok_or(CONFLICT)?;
            let a = old.raw.as_deref().ok_or(CORRUPT)?;
            let b = self.raw.as_deref().ok_or(CORRUPT)?;
            // SQLite substr는 UTF-8 바이트가 아닌 문자 단위로 센다.
            let prefix = a.chars().zip(b.chars()).take_while(|(a, b)| a == b).count();
            let suffix = &b[b.char_indices().nth(prefix).map_or(b.len(), |(i, _)| i)..];
            batch.push(Statement::new(
                UPDATE_GAME,
                json!([
                    prefix,
                    suffix,
                    self.status,
                    write,
                    id,
                    old.version,
                    mid,
                    KIND,
                    a,
                    ids
                ]),
            ));
        } else {
            batch.push(if let Some(old) = old {
                Statement::new(
                    UPDATE_ROOM,
                    json!([
                        self.name,
                        self.status,
                        self.password,
                        write,
                        mid,
                        mid,
                        mid,
                        self.raw,
                        self.status,
                        id,
                        old.version,
                        KIND,
                        ids
                    ]),
                )
            } else {
                Statement::new(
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
                )
            });
            let ready: Vec<_> = self
                .members
                .iter()
                .filter(|p| p.ready)
                .map(|p| p.id)
                .collect();
            batch.push(Statement::new(REMOVE_MEMBERS, json!([id, id, write, ids])));
            batch.push(Statement::new(
                SAVE_MEMBERS,
                json!([id, id, json!(ready).to_string(), ids, id, write]),
            ));
        }
        if old.is_some_and(|r| r.status == "playing") && self.status == "finished" {
            let (reason, results) = self.game.as_ref().ok_or(CORRUPT)?.results();
            batch.push(Statement::new(
                INSERT_RESULTS,
                json!([reason, results, id, write]),
            ));
        }
        Ok(batch)
    }
}
