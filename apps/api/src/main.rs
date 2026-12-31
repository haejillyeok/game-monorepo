mod actor;
mod db;
mod error;
mod game;
mod http;
mod lexicon;
mod metrics;
mod room;
mod socket;
mod sql;
mod users;
use crate::error::*;
use std::{
    env,
    path::PathBuf,
    sync::{Arc, Mutex},
    time::{SystemTime, UNIX_EPOCH},
};
use tokio::sync::watch;

fn now() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_secs_f64()
}

struct App {
    sessions: users::Sessions,
    db: db::Db,
    dict: lexicon::Lexicon,
    started: f64,
    registry: Mutex<actor::Registry>,
    shutdown: watch::Sender<bool>,
}

#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<()> {
    let _ = dotenvy::dotenv();
    let d1 = match env::var("DB_BACKEND").as_deref().unwrap_or("sqlite") {
        "sqlite" => false,
        "d1" => true,
        _ => return Err(INTERNAL),
    };
    let secret = match env::var("JWT_SECRET").ok().filter(|s| !s.is_empty()) {
        Some(s) if s.chars().count() >= 32 => s,
        None if !d1 => hex::encode(rand::random::<[u8; 32]>()),
        _ => {
            eprintln!("JWT_SECRET을 32자 이상으로 설정하세요.");
            return Err(INTERNAL);
        }
    };
    let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../..");
    let path =
        root.join(env::var("GAME_SQLITE_PATH").unwrap_or_else(|_| "db/data/game.sqlite3".into()));
    let assets = PathBuf::from(env::var("API_ASSETS").unwrap_or_else(|_| "assets".into()));
    let app = Arc::new(App {
        sessions: users::Sessions::new(&secret),
        db: db::Db::open(d1, path)?,
        dict: lexicon::Lexicon::open(&assets.join("nouns.sqlite3"))?,
        started: now(),
        registry: Mutex::default(),
        shutdown: watch::channel(false).0,
    });
    app.recover().await?;
    let host = env::var("API_HOST").unwrap_or_else(|_| "127.0.0.1".into());
    let port = env::var("API_PORT")
        .unwrap_or_else(|_| "8000".into())
        .parse::<u16>()
        .ok()
        .filter(|p| *p > 0)
        .ok_or(INTERNAL)?;
    let listener = tokio::net::TcpListener::bind((host.as_str(), port))
        .await
        .map_err(|e| {
            eprintln!("서버 시작 실패 {e}");
            INTERNAL
        })?;
    let router = http::router(app.clone(), assets)?;
    let shutdown = app.shutdown.clone();
    axum::serve(listener, router)
        .with_graceful_shutdown(async move {
            use tokio::signal::unix::{SignalKind, signal};
            let mut term = signal(SignalKind::terminate()).unwrap();
            tokio::select! {_=term.recv()=>(),_=tokio::signal::ctrl_c()=>()}
            shutdown.send_replace(true);
        })
        .await
        .map_err(|_| INTERNAL)?;
    app.stop().await;
    Ok(())
}
