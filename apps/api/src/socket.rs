use crate::{
    App,
    actor::{Action, Reply},
    now,
    room::{Room, User},
    users::{host, local},
};
use axum::{
    extract::{
        Path, State, WebSocketUpgrade,
        ws::{CloseFrame, Message, WebSocket},
    },
    http::{HeaderMap, StatusCode},
    response::{IntoResponse, Response},
};
use regex::Regex;
use serde_json::{Value, json};
use std::{
    sync::{Arc, LazyLock, Mutex},
    time::Duration,
};
use tokio::{
    sync::{broadcast, watch},
    time::{sleep, timeout},
};
use uuid::Uuid;

pub fn mask(text: &str) -> String {
    static FILTER: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new("(?i)씨발|시발|씨팔|씹새끼|개새끼|병신|좆같|지랄|꺼져|ㅅㅂ|ㅂㅅ|fuck|shit")
            .unwrap()
    });
    FILTER
        .replace_all(text, |c: &regex::Captures| {
            let m = c.get(0).unwrap();
            if m.as_str() == "시발" && text[m.end()..].starts_with(['점', '역']) {
                "시발"
            } else {
                "***"
            }
        })
        .into_owned()
}

// 사람끼리 하는 끝말잇기는 모든 참가자에게 같은 상태를 공개한다.
// 새 버전마다 한 번만 생성하고 전송 시각에 따라 남은 시간만 바꾼다.
pub struct Snapshot {
    room: Arc<Room>,
    frame: Mutex<Option<Frame>>,
}

struct Frame {
    value: Value,
    text: String,
    remaining: Option<u64>,
}

impl Snapshot {
    pub fn new(room: Arc<Room>) -> Self {
        Self {
            room,
            frame: Mutex::default(),
        }
    }

    fn render(&self) -> String {
        let mut guard = self.frame.lock().unwrap();
        let frame = guard.get_or_insert_with(|| Frame {
            value: json!({"type": "room.snapshot", "data": self.room.detail()}),
            text: String::new(),
            remaining: None,
        });

        let remaining = self
            .room
            .deadline()
            .map(|t| ((t - now()) * 1000.0).round() as u64);
        if frame.text.is_empty() || frame.remaining != remaining {
            if let Some(ms) = remaining {
                frame.value["data"]["game"]["state"]["remaining_ms"] = ms.into();
            }
            frame.text = frame.value.to_string();
            frame.remaining = remaining;
        }
        frame.text.clone()
    }
}

struct Peer {
    app: Arc<App>,
    id: String,
    user: User,
    ticket: Uuid,
    expires: f64,
}

pub async fn upgrade(
    State(app): State<Arc<App>>,
    Path(id): Path<String>,
    headers: HeaderMap,
    ws: WebSocketUpgrade,
) -> Result<Response, StatusCode> {
    let denied = StatusCode::FORBIDDEN;
    let host = host(&headers);
    let origin = headers
        .get("origin")
        .and_then(|v| v.to_str().ok())
        .ok_or(denied)?;
    if host.is_empty()
        || !(origin == format!("https://{host}")
            || local(host) && origin.strip_prefix("http://").is_some_and(local))
    {
        return Err(denied);
    }
    let (uid, expires) = app.sessions.verify(&headers).map_err(|_| denied)?;
    let user = app.db.user(uid).await.map_err(|_| denied)?;
    let Ok(Reply::Ticket(ticket)) = app.call(&id, &user, expires, Action::Prepare).await else {
        return Err(denied);
    };
    let peer = Peer {
        app,
        id,
        user,
        ticket,
        expires,
    };
    Ok(ws
        .max_message_size(16384)
        .max_frame_size(16384)
        .on_upgrade(move |socket| peer.run(socket))
        .into_response())
}

impl Peer {
    async fn run(self, mut ws: WebSocket) {
        let code = if let Ok(Reply::Connected(updates, chat)) = self
            .app
            .call(
                &self.id,
                &self.user,
                self.expires,
                Action::Connect(self.ticket),
            )
            .await
        {
            let code = self.exchange(&mut ws, updates, chat).await;
            let _ = self
                .app
                .call(
                    &self.id,
                    &self.user,
                    self.expires,
                    Action::Disconnect(self.ticket),
                )
                .await;
            code
        } else {
            1008
        };
        let _ = timeout(
            Duration::from_secs(5),
            ws.send(Message::Close(Some(CloseFrame {
                code,
                reason: "".into(),
            }))),
        )
        .await;
    }

    async fn exchange(
        &self,
        ws: &mut WebSocket,
        mut updates: watch::Receiver<Arc<Snapshot>>,
        mut chat: broadcast::Receiver<String>,
    ) -> u16 {
        let mut shutdown = self.app.shutdown.subscribe();
        let (mut ready, mut waiting) = (false, true);
        updates.mark_changed();
        if !send(ws, "ping".into()).await {
            return 1001;
        }
        let mut heartbeat = Box::pin(sleep(Duration::from_secs(10)));
        let expiry = sleep(Duration::from_secs_f64(
            (self.expires - now()).clamp(0.0, 1e10),
        ));
        tokio::pin!(expiry);
        loop {
            if *shutdown.borrow() || updates.has_changed().is_err() {
                return 1000;
            }
            let text = tokio::select! {
                _=shutdown.changed()=>return 1001,
                _=&mut expiry=>return 1008,
                _=&mut heartbeat=>{
                    if waiting{return 1001}
                    waiting=true;
                    heartbeat=Box::pin(sleep(Duration::from_secs(10)));
                    "ping".into()
                }
                input=ws.recv()=>match input{
                    Some(Ok(Message::Text(text))) if waiting && text=="pong"=>{
                        waiting=false;
                        ready=true;
                        heartbeat=Box::pin(sleep(Duration::from_secs(5)));
                        continue
                    }
                    Some(Ok(Message::Text(text))) if ready && text.chars().count()<=4096=>{
                        match self.chat(&text).await{Some(reply)=>reply,None=>return 1008}
                    }
                    Some(Ok(Message::Ping(_)|Message::Pong(_)))=>continue,
                    Some(Ok(Message::Close(_)))|None=>return 1000,
                    _=>return 1008,
                },
                result=updates.changed(),if ready=>{
                    if result.is_err(){return 1000}
                    updates.borrow_and_update().render()
                }
                result=chat.recv(),if ready=>match result{
                    Ok(text)=>text,
                    Err(broadcast::error::RecvError::Lagged(_))=>continue,
                    Err(_)=>return 1000
                }
            };
            if !send(ws, text).await {
                return 1001;
            }
        }
    }

    async fn chat(&self, text: &str) -> Option<String> {
        let body: Value = serde_json::from_str(text).ok()?;
        if body["type"] != "chat.send" {
            return None;
        }
        let key = body["request_id"]
            .as_u64()
            .filter(|n| (1..1 << 53).contains(n));
        let mut code = json!("INVALID_REQUEST");
        if key.is_some()
            && body.as_object()?.len() == 3
            && let Some(message) = body["text"]
                .as_str()
                .map(str::trim)
                .filter(|s| (1..=300).contains(&s.chars().count()))
        {
            code = match self
                .app
                .call(
                    &self.id,
                    &self.user,
                    self.expires,
                    Action::Chat(self.ticket, message.into()),
                )
                .await
            {
                Ok(Reply::Data(code)) => code,
                Err(e) => json!(e.1),
                _ => json!("INTERNAL_ERROR"),
            }
        }
        Some(json!({"type":"chat.result","request_id":key,"code":code}).to_string())
    }
}

async fn send(ws: &mut WebSocket, text: String) -> bool {
    matches!(
        timeout(Duration::from_secs(5), ws.send(Message::Text(text.into()))).await,
        Ok(Ok(()))
    )
}
