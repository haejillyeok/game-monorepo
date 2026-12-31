use crate::{
    error::*,
    game::{CAPACITY, Game, KIND},
    lexicon::Lexicon,
    now,
};
use ring::pbkdf2::{self, PBKDF2_HMAC_SHA256};
use serde::Deserialize;
use serde_json::{Value, json};
use std::num::NonZeroU32;
use uuid::Uuid;

mod storage;
pub use storage::SaveScope;

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct User {
    pub id: i64,
    pub name: String,
    pub tag: String,
    pub ready: bool,
}

impl User {
    /// 같은 닉네임을 쓰는 사람도 구분할 수 있도록 태그를 붙인다.
    pub fn public_id(&self) -> String {
        format!("{}#{}", self.name, self.tag)
    }

    /// 내부 사용자 ID를 제외한 공개 프로필을 만든다.
    pub fn profile(&self) -> Value {
        json!({"public_id":self.public_id(),"display_name":self.name,"tag":self.tag})
    }

    /// 객실에 저장된 참가자의 ID, 닉네임과 태그 형식을 검사한다.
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
    // 조건부 갱신에서 DB와 대조할 원문을 보관하고, 판 진행에는 아래 game을 쓴다.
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

/// 저장된 객실 비밀번호에서 솔트와 해시를 분리하고 각각의 길이를 확인한다.
fn credentials(value: &str) -> Result<([u8; 16], [u8; 32])> {
    let (s, h) = value.split_once(':').ok_or(CORRUPT)?;
    let (mut salt, mut hash) = ([0; 16], [0; 32]);
    hex::decode_to_slice(s, &mut salt).map_err(|_| CORRUPT)?;
    hex::decode_to_slice(h, &mut hash).map_err(|_| CORRUPT)?;
    Ok((salt, hash))
}

/// 입장할 때는 기존 해시로 비밀번호를 확인하고, 설정할 때는 새 솔트로 해시를 만든다.
async fn password(value: &str, verify: Option<String>) -> Result<String> {
    if value.trim().is_empty() {
        return Err(PASSWORD_ERROR);
    }
    let value = value.to_owned();
    // 해시를 계산하는 동안 다른 객실의 비동기 작업이 밀리지 않도록 별도 스레드에서 실행한다.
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
    /// 객실을 만든 사람을 첫 자리에 두고 방장으로 지정한다.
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

    /// 참가자와 준비 상태를 검사하고 객실 상태가 판의 진행 상황과 맞는지 확인한다.
    fn validate(&self, dict: &Lexicon) -> Result<()> {
        if self.kind != KIND
            || self.name.trim().is_empty()
            || !(1..=CAPACITY).contains(&self.members.len())
        {
            return Err(CORRUPT);
        }
        // 같은 ID가 두 번 나오면 두 번째 자리부터 최초 위치와 일치하지 않는다.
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

    /// 저장 응답을 잃었을 때 버전과 쓰기 ID, 실제 저장 내용까지 대조한다.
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

    /// 입장 순서대로 참가자 ID를 모은다. 첫 번째 ID가 현재 방장이다.
    fn ids(&self) -> Vec<i64> {
        self.members.iter().map(|m| m.id).collect()
    }

    /// 현재 객실 명단에서 참가자의 위치를 찾는다. 앞사람이 나가면 한 칸씩 당겨진다.
    pub fn index(&self, id: i64) -> Option<usize> {
        self.members.iter().position(|m| m.id == id)
    }

    /// 대기 중이거나 판이 끝난 객실에는 차례 마감 시각이 없다.
    pub fn deadline(&self) -> Option<f64> {
        self.game.as_ref().and_then(Game::deadline)
    }

    /// 참가자에게 보여 줄 객실 정보와 판 상태를 만든다. 비밀번호는 설정 여부만 공개한다.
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
        let game = self.game.as_ref().map(|game| {
            json!({
                "game_type": KIND,
                "match_id": self.match_id,
                "state": game.view(&self.ids()),
            })
        });

        json!({
            "id": self.id,
            "name": self.name,
            "status": self.status,
            "is_private": self.password.is_some(),
            "members": members,
            "game": game,
        })
    }

    /// 같은 판에서 같은 참가자가 보낸 요청 ID가 이미 처리됐는지 확인한다.
    pub fn duplicate(&self, id: i64, body: &Value) -> bool {
        self.index(id).is_some()
            && self.match_id.as_deref() == body["match_id"].as_str()
            && self
                .game
                .as_ref()
                .is_some_and(|g| g.seen(id, body["request_id"].as_str().unwrap_or_default()))
    }

    /// 객실 상태와 요청자의 권한을 확인한 뒤 객실 사본에 변경을 적용한다.
    pub async fn apply(
        &mut self,
        dict: &Lexicon,
        op: Op,
        user: &User,
        body: &Value,
        received: f64,
    ) -> Result<()> {
        if op == Op::Leave {
            return self.leave(user.id);
        }
        if op == Op::Words {
            return self.submit_word(dict, user.id, body, received);
        }
        if op != Op::Rematch && self.status != "waiting" {
            return Err(NOT_WAITING);
        }

        let seat = self.index(user.id);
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
                // 이전 판의 재대결 요청이 늦게 도착해 새 판의 결과를 지우지 않도록 한다.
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

    /// 판 ID와 참가 자격을 확인한 뒤 접수 시각을 그대로 넘겨 단어를 판정한다.
    fn submit_word(&mut self, dict: &Lexicon, id: i64, body: &Value, received: f64) -> Result<()> {
        if self.match_id.as_deref() != body["match_id"].as_str() {
            return Err(CONFLICT);
        }
        self.index(id).ok_or(NOT_MEMBER)?;
        let game = self.game.as_mut().ok_or(CONFLICT)?;

        let request_id = body["request_id"].as_str().ok_or(INVALID)?;
        let turn = body["turn"].as_u64().ok_or(INVALID)? as usize;
        let word = body["word"].as_str().ok_or(INVALID)?;
        game.submit(dict, id, request_id, turn, word, received)?;

        self.check_end();
        Ok(())
    }

    /// 마지막 사람이 나가면 객실을 닫는다. 진행 중인 판에만 이탈을 반영한다.
    pub fn leave(&mut self, id: i64) -> Result<()> {
        let i = self.index(id).ok_or(NOT_MEMBER)?;
        self.members.remove(i);
        if self.members.is_empty() {
            self.clear("closed");
            return Ok(());
        }
        // 방장이 나가면 다음 참가자가 방장을 맡으므로 손님일 때의 준비 표시를 지운다.
        self.members[0].ready = false;
        if self.status == "playing" {
            let ids = self.ids();
            self.game.as_mut().ok_or(CORRUPT)?.leave(id, ids);
            self.check_end()
        }
        Ok(())
    }

    /// 시간 초과 감점을 반영한 뒤 마지막 차례였다면 객실도 종료 상태로 바꾼다.
    pub fn timeout(&mut self) -> Result<()> {
        self.game.as_mut().ok_or(CORRUPT)?.timeout()?;
        self.check_end();
        Ok(())
    }

    /// 정상 종료와 중도 이탈 모두 다음 차례의 마감 시각이 없으면 판이 끝난다.
    fn check_end(&mut self) {
        if self.deadline().is_none() {
            self.status = "finished".into()
        }
    }

    /// 재대결이나 객실 폐쇄 시 현재 판과 객실의 연결을 끊는다.
    fn clear(&mut self, status: &str) {
        self.status = status.into();
        self.game = None;
        self.match_id = None;
    }
}
