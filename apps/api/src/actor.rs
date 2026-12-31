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
        actor.install(room, self.started + 20.0);
        self.registry.lock().unwrap().rooms.insert(id, tx);
        tokio::spawn(actor.run(rx));
    }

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

    fn isolate(&self, id: &str) {
        eprintln!("객실 격리 {id}");
        self.registry.lock().unwrap().isolated.insert(id.into());
    }

    pub fn excluded(&self) -> String {
        json!(self.registry.lock().unwrap().isolated).to_string()
    }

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
        rx.await.map_err(|_| INTERNAL)?
    }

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
    ticket: Uuid,
    expires: f64,
    retry: f64,
    chats: Vec<f64>,
    updates: watch::Sender<Arc<Snapshot>>,
    connections: usize,
}
impl Member {
    fn due(&self) -> f64 {
        self.expires.max(self.retry)
    }
}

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

                    // 마감 전에 접수한 요청은 대기열에서 늦게 꺼내도 유효하다.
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

    fn clear_quick(&self, id: i64) {
        let mut registry = self.app.registry.lock().unwrap();
        if registry.quick.get(&id) == Some(&self.id) {
            registry.quick.remove(&id);
        }
    }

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

    fn pending_member(&self, id: i64) -> bool {
        self.pending
            .iter()
            .any(|p| self.members.contains_key(&id) != p.next.index(id).is_some())
    }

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

    fn next(&self) -> f64 {
        self.members
            .iter()
            .filter(|(id, _)| !self.pending_member(**id))
            .map(|(_, p)| p.due())
            .chain(self.pending.iter().map(|p| p.check))
            .fold(self.turn_at(), f64::min)
    }

    async fn run_due(&mut self, at: f64) {
        loop {
            let next = self.next();
            if next > at {
                return;
            }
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

    fn resolve(&mut self, observed: Option<&Room>, at: f64) -> f64 {
        let mut expires = at + 20.0;
        for p in std::mem::take(&mut self.pending) {
            let changed = observed.map_or(self.current.is_some(), |r| r.version >= p.next.version);
            if !changed && at < p.until {
                self.pending.push(p);
                continue;
            }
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

    async fn handle(
        &mut self,
        action: Action,
        user: &User,
        expires: f64,
        at: f64,
    ) -> Result<Reply> {
        let id = user.id;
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
            Op::Join if self.members.values().all(expired) => Err(CONFLICT),
            _ => Ok(()),
        }
    }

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
