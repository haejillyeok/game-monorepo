use crate::error::*;
use rusqlite::{Connection, OpenFlags, params_from_iter, types::ValueRef};
use serde::Serialize;
use serde_json::{Value, json};
use std::{
    env,
    path::PathBuf,
    sync::{Arc, Mutex},
    time::Duration,
};
use tokio::sync::{mpsc, oneshot};

#[derive(Serialize)]
pub struct Statement {
    pub sql: &'static str,
    pub params: Value,
}
impl Statement {
    pub fn new(sql: &'static str, params: Value) -> Self {
        Self { sql, params }
    }
}

type Rows = Vec<Vec<Value>>;
type Write = (Statement, oneshot::Sender<Result<bool>>);

pub enum Db {
    Local(Arc<Mutex<Connection>>),
    Remote(Arc<D1>, mpsc::Sender<Write>),
}

impl Db {
    pub fn open(d1: bool, path: PathBuf) -> Result<Self> {
        if d1 {
            let remote = Arc::new(D1::open()?);
            let (send, recv) = mpsc::channel(128);
            tokio::spawn(collect(remote.clone(), recv));
            return Ok(Self::Remote(remote, send));
        }
        let db = Connection::open_with_flags(path, OpenFlags::SQLITE_OPEN_READ_WRITE)?;
        db.execute_batch("PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000;")?;
        Ok(Self::Local(Arc::new(Mutex::new(db))))
    }

    pub async fn query(&self, sql: &'static str, params: Value) -> Result<Rows> {
        let st = Statement::new(sql, params);
        match self {
            Self::Local(db) => local(db, vec![st]).await,
            Self::Remote(d, _) => {
                let mut body = d.post(false, &st).await?;
                if body["success"] != true
                    || body["result"].as_array().map(Vec::len) != Some(1)
                    || body["result"][0]["success"] == false
                {
                    return Err(INTERNAL);
                }
                serde_json::from_value(body["result"][0]["results"]["rows"].take())
                    .map_err(|_| INTERNAL)
            }
        }
    }

    pub async fn write(&self, mut batch: Vec<Statement>) -> Result<bool> {
        match self {
            Self::Local(db) => Ok(!local(db, batch).await?.is_empty()),
            Self::Remote(_, tx) if batch.len() == 1 => {
                let (reply, rx) = oneshot::channel();
                tx.send((batch.pop().unwrap(), reply))
                    .await
                    .map_err(|_| INTERNAL)?;
                rx.await.map_err(|_| INTERNAL)?
            }
            Self::Remote(d, _) => {
                let reply = d
                    .post(true, &json!({"database":d.database,"batch":batch}))
                    .await?;
                reply["written"].as_bool().ok_or(INTERNAL)
            }
        }
    }
}

impl From<rusqlite::Error> for Error {
    fn from(err: rusqlite::Error) -> Self {
        eprintln!("SQLite 오류 {:?}", err.sqlite_error_code());
        INTERNAL
    }
}

// 첫 문장의 RETURNING 결과로 조건부 갱신 여부를 확인한다.
async fn local(db: &Arc<Mutex<Connection>>, batch: Vec<Statement>) -> Result<Rows> {
    let db = db.clone();
    tokio::task::spawn_blocking(move || {
        let mut db = db.lock().unwrap();
        let tx = db.transaction()?;
        let mut result = vec![];
        for (index, st) in batch.iter().enumerate() {
            let mut stmt = tx.prepare_cached(st.sql)?;
            let count = stmt.column_count();
            let params = st
                .params
                .as_array()
                .ok_or(INTERNAL)?
                .iter()
                .map(|v| match v {
                    Value::String(s) => Ok(rusqlite::types::Value::Text(s.clone())),
                    Value::Number(n) => n
                        .as_i64()
                        .map(rusqlite::types::Value::Integer)
                        .ok_or(INTERNAL),
                    Value::Null => Ok(rusqlite::types::Value::Null),
                    _ => Err(INTERNAL),
                })
                .collect::<Result<Vec<_>>>()?;
            let mut rows = stmt.query(params_from_iter(params))?;
            while let Some(row) = rows.next()? {
                if index != 0 {
                    continue;
                }
                let mut values = Vec::with_capacity(count);
                for i in 0..count {
                    values.push(match row.get_ref(i)? {
                        ValueRef::Null => Value::Null,
                        ValueRef::Integer(n) => n.into(),
                        ValueRef::Real(n) => n.into(),
                        ValueRef::Text(s) => std::str::from_utf8(s).map_err(|_| INTERNAL)?.into(),
                        ValueRef::Blob(_) => return Err(INTERNAL),
                    });
                }
                result.push(values);
            }
        }
        tx.commit()?;
        Ok(result)
    })
    .await
    .map_err(|_| INTERNAL)?
}

pub struct D1 {
    client: reqwest::Client,
    base: String,
    batch: String,
    database: String,
    token: String,
    load_key: Option<String>,
}

impl D1 {
    fn open() -> Result<Self> {
        let required = |name| {
            env::var(name)
                .ok()
                .filter(|v| !v.is_empty())
                .ok_or(INTERNAL)
        };
        let database = required("DATABASE_ID")?;
        let account = required("D1_ACCOUNT_ID")?;
        let token = required("D1_API_TOKEN")?;
        let load_key = required("LOAD_KEY").ok();
        let (base, batch) = if load_key.is_some() {
            let base = required("CF_D1_BASE_URL")?;
            let url = reqwest::Url::parse(&base).map_err(|_| INTERNAL)?;
            if token != "token"
                || account != "account"
                || database != "database"
                || url.scheme() != "http"
                || !matches!(url.host_str(), Some("host.docker.internal" | "127.0.0.1"))
            {
                return Err(INTERNAL);
            }
            (format!("{base}/raw"), format!("{base}/batch"))
        } else {
            (
                format!(
                    "https://api.cloudflare.com/client/v4/accounts/{account}/d1/database/{database}/raw"
                ),
                "http://d1.internal/batch".into(),
            )
        };
        let client = reqwest::Client::builder()
            .timeout(Duration::from_secs(10))
            .no_proxy()
            .redirect(reqwest::redirect::Policy::none())
            .retry(reqwest::retry::never())
            .build()
            .map_err(|_| INTERNAL)?;
        Ok(Self {
            client,
            base,
            batch,
            database,
            token,
            load_key,
        })
    }

    async fn post(&self, batch: bool, payload: &impl Serialize) -> Result<Value> {
        let mut request = if batch {
            self.client.post(&self.batch)
        } else {
            self.client.post(&self.base).bearer_auth(&self.token)
        };
        if let Some(key) = &self.load_key {
            request = request.header("x-load-key", key)
        }
        let mut response = request.json(payload).send().await.map_err(|_| INTERNAL)?;
        if response.status() != 200 {
            return Err(INTERNAL);
        }
        let limit = if batch { 65536 } else { 8 << 20 };
        let mut bytes = Vec::new();
        while let Some(chunk) = response.chunk().await.map_err(|_| INTERNAL)? {
            if bytes.len() + chunk.len() > limit {
                return Err(INTERNAL);
            }
            bytes.extend_from_slice(&chunk);
        }
        serde_json::from_slice(&bytes).map_err(|_| INTERNAL)
    }
}

// 서로 다른 객실의 단일 갱신만 모은다. 결과 저장과 입퇴장은 독립된 트랜잭션이다.
async fn collect(db: Arc<D1>, mut rx: mpsc::Receiver<Write>) {
    let mut flights = tokio::task::JoinSet::new();
    let (mut individual, mut shared) = (false, false);
    while let Some(first) = rx.recv().await {
        while let Some(Ok(flags)) = flights.try_join_next() {
            (individual, shared) = flags
        }
        let mut group = vec![first];
        if individual {
            let delay = if flights.is_empty() { 3 } else { 8 };
            let until = tokio::time::Instant::now() + Duration::from_millis(delay);
            while group.len() < 10 {
                match tokio::time::timeout_at(until, rx.recv()).await {
                    Ok(Some(item)) => group.push(item),
                    _ => break,
                }
            }
        }
        let db = db.clone();
        flights.spawn(async move {
            let sql = group[0].0.sql;
            let mut body = json!({"database":db.database,"individual":true});
            body["batch"] = if shared && group.len() > 1 && group.iter().all(|(s, _)| s.sql == sql)
            {
                body["sharedSql"] = sql.into();
                group.iter().map(|(s, _)| s.params.clone()).collect()
            } else {
                group.iter().map(|(s, _)| json!(s)).collect()
            };
            let reply = db.post(true, &body).await.unwrap_or_default();
            let flags = receipts(&reply, group.len());
            let ok = flags.is_some() && reply["results"].is_array();
            for (i, (_, tx)) in group.into_iter().enumerate() {
                let _ = tx.send(flags.as_ref().map(|f| f[i]).ok_or(INTERNAL));
            }
            (ok, ok && reply["sharedSql"] == true)
        });
    }
    flights.join_all().await;
}

fn receipts(reply: &Value, count: usize) -> Option<Vec<bool>> {
    if count == 1 && reply.get("results").is_none() {
        return Some(vec![reply["written"].as_bool()?]);
    }
    let flags = reply["results"].as_array()?;
    if flags.len() != count {
        return None;
    }
    flags.iter().map(Value::as_bool).collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn incomplete_receipts_cannot_confirm_a_batch() {
        assert_eq!(receipts(&json!({"written":true}), 1), Some(vec![true]));
        assert_eq!(receipts(&json!({"written":true}), 2), None);
        assert_eq!(receipts(&json!({"results":[true,null]}), 2), None);
        assert_eq!(
            receipts(&json!({"results":[true,false]}), 2),
            Some(vec![true, false])
        );
    }
}
