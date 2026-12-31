use crate::{
    App,
    error::*,
    now,
    room::{Op, Room, SaveScope, User},
    socket::{Snapshot, mask},
    sql,
};
use serde_json::{Value, json};
use std::{
    collections::{HashMap, HashSet},
    sync::Arc,
    time::Duration,
};
use tokio::sync::{broadcast, mpsc, oneshot, watch};
use uuid::Uuid;

pub enum Action {
    Request(Op, Value),
    Reuse,
    Prepare,
    Connect(Uuid),
    Disconnect(Uuid),
    Chat(Uuid, String),
    Stop,
}
pub enum Reply {
    Data(Value),
    Ticket(Uuid),
    Connected(watch::Receiver<Arc<Snapshot>>, broadcast::Receiver<String>),
}

struct Job {
    user: User,
    // 게스트 세션의 만료 시각이다. 객실 접속 기한은 Member에서 따로 관리한다.
    expires: f64,
    received: f64,
    action: Action,
    reply: oneshot::Sender<Result<Reply>>,
}

#[derive(Default)]
pub struct Registry {
    rooms: HashMap<String, mpsc::UnboundedSender<Job>>,
    isolated: HashSet<String>,
    joining: HashSet<i64>,
    quick: HashMap<i64, String>,
}

impl App {
    /// 객실마다 요청 대기열을 하나씩 두고 한 태스크가 순서대로 처리하게 한다.
    fn spawn_room(self: &Arc<Self>, id: String, room: Option<Room>) {
        let (tx, rx) = mpsc::unbounded_channel();
        let mut actor = Actor {
            app: self.clone(),
            id: id.clone(),
            current: None,
            members: HashMap::new(),
            pending: vec![],
            turn_retry: 0.0,
            chat: broadcast::channel(64).0,
        };
        // 복구 순서와 관계없이 기존 참가자의 재접속 기한은 서버 시작 시각부터 센다.
        actor.install(room, self.started + 20.0);
        self.registry.lock().unwrap().rooms.insert(id, tx);
        tokio::spawn(actor.run(rx));
    }

    /// 서버 시작 시 활성 객실을 복구한다. 저장 내용이 손상된 객실만 격리하고 계속 읽는다.
    pub async fn recover(self: &Arc<Self>) -> Result<()> {
        let mut after = String::new();
        loop {
            let rows = self
                .db
                .query(
                    "SELECT id FROM rooms WHERE deleted_at IS NULL AND id>? ORDER BY id LIMIT 100",
                    json!([after]),
                )
                .await?;
            if rows.is_empty() {
                return Ok(());
            }
            for row in rows {
                let id = row
                    .first()
                    .and_then(Value::as_str)
                    .filter(|id| *id > after.as_str())
                    .ok_or(INTERNAL)?
                    .to_owned();
                match Room::load(&self.db, &self.dict, &id, self.started).await {
                    Ok(Some(room)) => self.spawn_room(id.clone(), Some(room)),
                    Ok(None) => (),
                    Err(e) if e == CORRUPT => self.isolate(&id),
                    Err(e) => return Err(e),
                }
                after = id;
            }
        }
    }

    /// 복구할 수 없는 객실을 로비에서 숨기도록 기록한다.
    fn isolate(&self, id: &str) {
        eprintln!("객실 격리 {id}");
        self.registry.lock().unwrap().isolated.insert(id.into());
    }

    /// 로비 조회 SQL에 전달할 격리 객실 ID를 JSON 배열로 만든다.
    pub fn excluded(&self) -> String {
        json!(self.registry.lock().unwrap().isolated).to_string()
    }

    /// 요청을 객실 대기열에 넣고 이 요청 전용 채널에서 응답을 기다린다.
    pub async fn call(
        self: &Arc<Self>,
        id: &str,
        user: &User,
        expires: f64,
        action: Action,
    ) -> Result<Reply> {
        if matches!(action, Action::Request(Op::Create, _)) {
            self.spawn_room(id.into(), None)
        }
        let (reply, rx) = oneshot::channel();
        {
            let registry = self.registry.lock().unwrap();
            let tx = registry.rooms.get(id).ok_or(MISSING)?;
            tx.send(Job {
                received: now(),
                action,
                user: user.clone(),
                expires,
                reply,
            })
            .map_err(|_| MISSING)?;
        }
        // 응답을 기다릴 때는 다른 객실도 요청을 받을 수 있도록 잠금을 풀어 둔다.
        rx.await.map_err(|_| INTERNAL)?
    }

    /// 각 객실 대기열 끝에 종료 요청을 넣고 앞선 요청 처리가 끝날 때까지 기다린다.
    pub async fn stop(&self) {
        let replies: Vec<_> = self
            .registry
            .lock()
            .unwrap()
            .rooms
            .values()
            .map(|tx| {
                let (reply, rx) = oneshot::channel();
                let _ = tx.send(Job {
                    received: now(),
                    action: Action::Stop,
                    user: User::identity(0),
                    expires: 0.0,
                    reply,
                });
                rx
            })
            .collect();
        for reply in replies {
            let _ = reply.await;
        }
    }

    /// 한 사용자의 빠른 입장 요청이 동시에 여러 객실에 들어가지 않도록 한다.
    pub async fn quick(self: &Arc<Self>, user: User, expires: f64) -> Result<String> {
        let prior = {
            let mut registry = self.registry.lock().unwrap();
            if !registry.joining.insert(user.id) {
                return Err(CONFLICT);
            }
            registry.quick.get(&user.id).cloned()
        };
        // HTTP 연결이 끊겨도 입장 결과를 확정한 뒤 진행 표시를 해제한다.
        let app = self.clone();
        tokio::spawn(async move {
            let result = app.find_room(&user, expires, prior).await;
            app.registry.lock().unwrap().joining.remove(&user.id);
            result
        })
        .await
        .map_err(|_| INTERNAL)?
    }

    /// 첫 연결 전 재요청이면 이전 객실을 먼저 확인하고, 새로 찾을 때는 생성 순서로 시도한다.
    async fn find_room(
        self: &Arc<Self>,
        user: &User,
        expires: f64,
        prior: Option<String>,
    ) -> Result<String> {
        if let Some(id) = prior {
            match self.call(&id, user, expires, Action::Reuse).await {
                Ok(_) => return Ok(id),
                Err(e) if e == MISSING => {
                    self.registry.lock().unwrap().quick.remove(&user.id);
                }
                Err(e) => return Err(e),
            }
        }
        let (mut created, mut row_id) = (json!(""), json!(0));
        loop {
            let rows = self
                .db
                .query(sql::CANDIDATES, json!([user.id, created, row_id]))
                .await?;
            if rows.is_empty() {
                return Err(UNAVAILABLE);
            }
            for row in rows {
                let [Value::String(id), time, index] = row.as_slice() else {
                    return Err(INTERNAL);
                };
                // 생성 시각이 같은 후보도 빠짐없이 조회하도록 행 번호까지 기억한다.
                created = time.clone();
                row_id = index.clone();
                match self
                    .call(id, user, expires, Action::Request(Op::Quick, Value::Null))
                    .await
                {
                    Ok(_) => return Ok(id.clone()),
                    Err(e)
                        if [
                            MISSING,
                            UNAVAILABLE,
                            FULL,
                            NOT_WAITING,
                            PASSWORD_ERROR,
                            JOINED,
                        ]
                        .contains(&e) =>
                    {
                        continue;
                    }
                    Err(e) => return Err(e),
                }
            }
        }
    }
}

struct Member {
    // 같은 사람이 재입장해도 이전 연결에서 보낸 요청은 구분해야 한다.
    ticket: Uuid,
    expires: f64,
    retry: f64,
    chats: Vec<f64>,
    updates: watch::Sender<Arc<Snapshot>>,
    connections: usize,
}
impl Member {
    /// 퇴장 저장에 실패했다면 접속 기한이 지났어도 재시도 시각까지 기다린다.
    fn due(&self) -> f64 {
        self.expires.max(self.retry)
    }
}

/// 저장 여부가 불분명한 변경과 DB를 다시 확인할 기한을 보관한다.
struct Pending {
    next: Room,
    until: f64,
    check: f64,
}

struct Actor {
    app: Arc<App>,
    id: String,
    current: Option<Arc<Room>>,
    members: HashMap<i64, Member>,
    pending: Vec<Pending>,
    turn_retry: f64,
    chat: broadcast::Sender<String>,
}

impl Actor {
    /// 한 객실의 요청, 차례 마감, 접속 만료를 접수 시각과 기한 순으로 처리한다.
    async fn run(mut self, mut rx: mpsc::UnboundedReceiver<Job>) {
        loop {
            let delay = (self.next() - now()).clamp(0.0, 3600.0);
            tokio::select! {
                biased;
                job = rx.recv() => {
                    let Some(job) = job else { break };
                    if matches!(job.action, Action::Stop) {
                        break;
                    }

                    // 대기열에서 기다린 시간은 빼고, 접수 시점에 이미 지난 기한만 처리한다.
                    self.run_due(job.received).await;
                    let result = self.handle(job.action, &job.user, job.expires, job.received).await;
                    let _ = job.reply.send(result);
                }
                _ = tokio::time::sleep(Duration::from_secs_f64(delay)) => self.run_due(now()).await,
            }
            if self.current.is_none() && self.pending.is_empty() {
                let mut registry = self.app.registry.lock().unwrap();
                if rx.is_empty() {
                    registry.rooms.remove(&self.id);
                    break;
                }
            }
        }
    }

    /// 다른 객실에서 새로 확정한 빠른 입장 결과는 남겨 둔다.
    fn clear_quick(&self, id: i64) {
        let mut registry = self.app.registry.lock().unwrap();
        if registry.quick.get(&id) == Some(&self.id) {
            registry.quick.remove(&id);
        }
    }

    /// 확정된 객실 상태에 맞춰 명단을 갱신하고 참가자에게 같은 스냅샷을 보낸다.
    fn install(&mut self, room: Option<Room>, expires: f64) {
        let room = room.filter(|r| r.status != "closed").map(Arc::new);
        for (id, _) in self
            .members
            .extract_if(|id, _| room.as_ref().is_none_or(|r| r.index(*id).is_none()))
            .collect::<Vec<_>>()
        {
            self.clear_quick(id);
        }
        if let Some(r) = &room {
            let snapshot = Arc::new(Snapshot::new(r.clone()));
            for user in &r.members {
                // 기존 참가자의 연결과 접속 기한은 유지하고 새 참가자에게만 기한을 부여한다.
                let p = self.members.entry(user.id).or_insert_with(|| Member {
                    ticket: Uuid::new_v4(),
                    expires,
                    retry: 0.0,
                    chats: vec![],
                    connections: 0,
                    updates: watch::channel(snapshot.clone()).0,
                });
                p.updates.send_replace(snapshot.clone());
            }
        }
        self.current = room;
        self.turn_retry = 0.0;
    }

    /// 저장 결과에 따라 이 사람의 참가 여부가 달라지는지 확인한다.
    fn pending_member(&self, id: i64) -> bool {
        self.pending
            .iter()
            .any(|p| self.members.contains_key(&id) != p.next.index(id).is_some())
    }

    /// 저장 여부를 확인하는 동안에는 같은 차례를 다시 마감하지 않도록 처리를 보류한다.
    fn turn_at(&self) -> f64 {
        if !self.pending.is_empty() {
            return f64::INFINITY;
        }
        self.current
            .as_ref()
            .and_then(|r| r.deadline())
            .unwrap_or(f64::INFINITY)
            .max(self.turn_retry)
    }

    /// 접속 만료, 저장 결과 재조회, 차례 마감 중 가장 이른 처리 시각을 구한다.
    fn next(&self) -> f64 {
        self.members
            .iter()
            .filter(|(id, _)| !self.pending_member(**id))
            .map(|(_, p)| p.due())
            .chain(self.pending.iter().map(|p| p.check))
            .fold(self.turn_at(), f64::min)
    }

    /// 기준 시각까지 기한이 지난 작업을 하나씩 처리하고 매번 다음 기한을 다시 구한다.
    async fn run_due(&mut self, at: f64) {
        loop {
            let next = self.next();
            if next > at {
                return;
            }
            // 기한이 겹치면 DB부터 확인해야 이미 끝난 차례에 다시 감점하지 않는다.
            if self.pending.iter().any(|p| p.check == next) {
                let _ = self.reload(None).await;
                continue;
            }
            let Some(room) = &self.current else { return };
            let mut change = room.as_ref().clone();
            if next == self.turn_at() {
                if change.timeout().is_err()
                    || self.save(change, SaveScope::GameOnly).await.is_err()
                {
                    self.turn_retry = now() + 1.0
                }
                continue;
            }
            for user in &room.members {
                if self.pending_member(user.id) {
                    continue;
                }
                let p = self.members.get_mut(&user.id).unwrap();
                if p.due() == next || room.status == "finished" && p.due() <= at {
                    p.retry = now() + 1.0;
                    if change.leave(user.id).is_err() {
                        return;
                    }
                    // 판이 끝나 순위가 확정된 객실만 기한이 지난 사람을 한꺼번에 내보낸다.
                    if room.status != "finished" {
                        break;
                    }
                }
            }
            if self.save(change, SaveScope::RoomAndMembers).await.is_err() {
                eprintln!("객실 만료 처리 재확인 {}", self.id)
            }
        }
    }

    /// DB에 반영된 변경만 공개한다. 버전이 충돌하면 최신 상태를 다시 읽는다.
    async fn save(&mut self, mut change: Room, scope: SaveScope) -> Result<()> {
        let batch = change.prepare(self.current.as_deref(), &self.app.dict, scope)?;
        match self.app.db.write(batch).await {
            Ok(true) => {
                self.resolve(Some(&change), now());
                self.install(Some(change), now() + 20.0);
                Ok(())
            }
            Ok(false) => {
                self.reload(None).await?;
                Err(CONFLICT)
            }
            Err(e) => {
                // 쓰기는 성공하고 응답만 유실됐을 수 있으므로 다시 쓰기 전에 DB를 확인한다.
                let at = now();
                self.pending.push(Pending {
                    next: change.clone(),
                    until: at + 20.0,
                    check: at,
                });
                if self.reload(Some(&change)).await? {
                    Ok(())
                } else {
                    Err(e)
                }
            }
        }
    }

    /// DB에서 확인한 버전으로 미확인 목록을 정리하고 새 참가자의 접속 기한을 정한다.
    fn resolve(&mut self, observed: Option<&Room>, at: f64) -> f64 {
        let mut expires = at + 20.0;
        for p in std::mem::take(&mut self.pending) {
            let changed = observed.map_or(self.current.is_some(), |r| r.version >= p.next.version);
            if !changed && at < p.until {
                self.pending.push(p);
                continue;
            }
            // 입장을 뒤늦게 확인해도 처음 정한 접속 기한을 연장하지 않는다.
            if observed.is_some_and(|r| r.write == p.next.write) {
                expires = p.until
            }
            for user in p.next.members {
                if observed.is_none_or(|r| r.index(user.id).is_none()) {
                    self.clear_quick(user.id)
                }
            }
        }
        expires
    }

    /// 객실을 다시 읽고 확인할 변경이 있으면 실제 저장 내용과 일치하는지 반환한다.
    async fn reload(&mut self, want: Option<&Room>) -> Result<bool> {
        let at = now();
        for p in &mut self.pending {
            p.check = if p.until > at {
                p.until.min(at + 1.0)
            } else {
                at + 1.0
            };
        }
        let observed =
            match Room::load(&self.app.db, &self.app.dict, &self.id, self.app.started).await {
                Err(e) if e == CORRUPT => {
                    self.app.isolate(&self.id);
                    self.resolve(None, f64::INFINITY);
                    self.install(None, at);
                    return Err(MISSING);
                }
                other => other?,
            };
        // 닫힌 객실은 활성 객실 조회에서 빠지므로 폐쇄 요청은 조회 결과가 없어야 성공이다.
        let success = want.is_some_and(|r| {
            observed
                .as_ref()
                .map_or(r.status == "closed", |o| o.same(r))
        });
        let expires = self.resolve(observed.as_ref(), at);
        if self
            .current
            .as_ref()
            .zip(observed.as_ref())
            .is_none_or(|(a, b)| !a.same(b))
        {
            self.install(observed, expires)
        }
        Ok(success)
    }

    /// 접수 시점의 세션을 확인하고 객실 요청과 소켓 연결, 채팅을 처리한다.
    async fn handle(
        &mut self,
        action: Action,
        user: &User,
        expires: f64,
        at: f64,
    ) -> Result<Reply> {
        let id = user.id;
        // 세션 만료로 연결이 끊겨도 연결 수를 줄여야 퇴장 기한을 계산할 수 있다.
        if at >= expires && !matches!(action, Action::Disconnect(_)) {
            return Err(SESSION);
        }
        if let Action::Request(op, body) = action {
            return self.request(op, user, &body, at).await.map(Reply::Data);
        }
        if matches!(action, Action::Reuse) {
            if !self.pending.is_empty() {
                return Err(CONFLICT);
            }
            if self.app.registry.lock().unwrap().quick.get(&id) != Some(&self.id)
                || self
                    .members
                    .get(&id)
                    .is_none_or(|m| m.expires <= at || m.connections > 0)
            {
                return Err(MISSING);
            }
            return Ok(Reply::Data(Value::Null));
        }
        if !matches!(action, Action::Disconnect(_)) && self.pending_member(id) {
            return Err(CONFLICT);
        }
        let p = self
            .members
            .get_mut(&id)
            .filter(|m| m.expires > at)
            .ok_or(NOT_MEMBER)?;
        match action {
            Action::Prepare => Ok(Reply::Ticket(p.ticket)),
            Action::Connect(ticket) if ticket == p.ticket => {
                p.connections += 1;
                p.expires = f64::INFINITY;
                p.retry = 0.0;
                let sub = p.updates.subscribe();
                self.clear_quick(id);
                Ok(Reply::Connected(sub, self.chat.subscribe()))
            }
            Action::Disconnect(ticket) if ticket == p.ticket && p.connections > 0 => {
                p.connections -= 1;
                // 다른 탭이 열려 있으면 마지막 연결이 끊길 때까지 재접속 기한을 두지 않는다.
                if p.connections == 0 {
                    p.expires = at + 10.0
                }
                Ok(Reply::Data(Value::Null))
            }
            Action::Chat(ticket, text) if ticket == p.ticket && p.connections > 0 => {
                if self.current.as_ref().ok_or(MISSING)?.status != "waiting" {
                    return Err(NOT_WAITING);
                }
                p.chats.retain(|t| at - t < 3.0);
                if p.chats.len() >= 5 {
                    return Ok(Reply::Data(json!("RATE_LIMITED")));
                }
                p.chats.push(at);
                let message = json!({"type":"room.chat","data":{"public_id":user.public_id(),"text":mask(&text)}});
                let _ = self.chat.send(message.to_string());
                Ok(Reply::Data(json!("OK")))
            }
            _ => Err(NOT_MEMBER),
        }
    }

    /// 저장 결과와 참가자의 접속 기한을 기준으로 이 요청을 처리해도 되는지 확인한다.
    fn check_change(&self, op: Op, id: i64, at: f64) -> Result<()> {
        let expired = |member: &Member| member.expires <= at;
        if op == Op::Quick && (!self.pending.is_empty() || self.members.values().any(expired)) {
            return Err(UNAVAILABLE);
        }

        if !self.pending.is_empty() {
            let can_continue = matches!(op, Op::Join | Op::Leave | Op::Configure | Op::Ready);
            if !can_continue || self.pending_member(id) {
                return Err(CONFLICT);
            }
        }
        if self.members.get(&id).is_some_and(expired) {
            return Err(CONFLICT);
        }

        match op {
            Op::Start | Op::Words if self.members.values().any(expired) => Err(CONFLICT),
            // 전원 만료된 객실에 새 손님이 들어와 방장을 넘겨받는 일을 막는다.
            Op::Join if self.members.values().all(expired) => Err(CONFLICT),
            _ => Ok(()),
        }
    }

    /// 조회에는 확정된 상태를 쓰고 변경은 사본에 적용한 뒤 저장한다.
    async fn request(&mut self, op: Op, user: &User, body: &Value, at: f64) -> Result<Value> {
        let id = user.id;
        if op == Op::Show {
            let room = self.current.as_ref().ok_or(MISSING)?;
            room.index(id).ok_or(NOT_MEMBER)?;
            return Ok(room.detail());
        }

        for attempt in 0..2 {
            self.check_change(op, id, at)?;
            let mut change = if op == Op::Create {
                Room::new(self.id.clone(), user.clone())
            } else {
                let room = self.current.as_deref().ok_or(MISSING)?;
                if op == Op::Words && room.duplicate(id, body) {
                    self.app.db.user(id).await?;
                    return Ok(Value::Null);
                }
                room.clone()
            };
            change.apply(&self.app.dict, op, user, body, at).await?;

            let scope = match op {
                Op::Words => SaveScope::GameOnly,
                _ => SaveScope::RoomAndMembers,
            };
            let result = self.save(change, scope).await;
            // 빠른 입장과 단어 제출만 최신 상태에서 한 번 더 시도한다. 접수 시각은 그대로 둔다.
            if result == Err(CONFLICT) && attempt == 0 && matches!(op, Op::Quick | Op::Words) {
                if op == Op::Words {
                    self.app.db.user(id).await?;
                }
                continue;
            }
            if op == Op::Quick && (result.is_ok() || self.pending_member(id)) {
                self.app
                    .registry
                    .lock()
                    .unwrap()
                    .quick
                    .insert(id, self.id.clone());
            }
            result?;
            return Ok(if op == Op::Create {
                self.current.as_ref().ok_or(MISSING)?.detail()
            } else {
                Value::Null
            });
        }
        Err(CONFLICT)
    }
}
