use crate::{
    App,
    actor::{Action, Reply},
    error::*,
    game::MAX_TURNS,
    lexicon, now,
    room::{Op, User},
    socket, sql,
};
use axum::{
    Extension, Json, Router,
    body::Bytes,
    extract::{DefaultBodyLimit, Path, Query, State},
    handler::Handler,
    http::{HeaderMap, StatusCode, header},
    response::{IntoResponse, Response},
    routing::{get, post, put},
};
use serde_json::{Value, json};
use std::{collections::HashMap, path::PathBuf, sync::Arc};
use uuid::Uuid;

async fn wrong_method() -> Error {
    Error(
        405,
        "METHOD_NOT_ALLOWED",
        "허용되지 않은 요청 방식입니다.",
        vec![],
    )
}

pub fn router(app: Arc<App>, assets: PathBuf) -> Result<Router> {
    let rooms = Router::new()
        .route(
            "/api/v1/rooms",
            get(list)
                .head(wrong_method)
                .post(command.layer(Extension(Op::Create))),
        )
        .route(
            "/api/v1/rooms/quick-join",
            post(command.layer(Extension(Op::Quick))),
        )
        .route(
            "/api/v1/rooms/{id}",
            get(command.layer(Extension(Op::Show)))
                .head(wrong_method)
                .patch(command.layer(Extension(Op::Configure))),
        )
        .route(
            "/api/v1/rooms/{id}/join",
            post(command.layer(Extension(Op::Join))),
        )
        .route(
            "/api/v1/rooms/{id}/leave",
            post(command.layer(Extension(Op::Leave))),
        )
        .route(
            "/api/v1/rooms/{id}/ready",
            put(command.layer(Extension(Op::Ready))),
        )
        .route(
            "/api/v1/rooms/{id}/start",
            post(command.layer(Extension(Op::Start))),
        )
        .route(
            "/api/v1/rooms/{id}/rematch",
            post(command.layer(Extension(Op::Rematch))),
        )
        .route(
            "/api/v1/rooms/{id}/words",
            post(command.layer(Extension(Op::Words))),
        )
        .route("/api/v1/rooms/{id}/ws", get(socket::upgrade));
    let mut router = rooms
        .route(
            "/api/v1/health",
            get(|| async { Json(json!({"status":"ok"})) }).head(wrong_method),
        )
        .route("/api/v1/users", post(guest))
        .route("/api/v1/users/me", get(me).head(wrong_method))
        .route("/api/v1/users/{key}", get(profile).head(wrong_method));
    for (url, file) in [
        ("openapi.json", "openapi.json"),
        ("asyncapi.json", "asyncapi.json"),
        ("docs", "docs.html"),
        ("redoc", "redoc.html"),
        ("docs/oauth2-redirect", "redirect.html"),
    ] {
        let content = Bytes::from(std::fs::read(assets.join(file)).map_err(|_| INTERNAL)?);
        let mime = if file.ends_with("json") {
            "application/json"
        } else {
            "text/html; charset=utf-8"
        };
        router = router.route(
            &format!("/api/{url}"),
            get(move || async move { ([(header::CONTENT_TYPE, mime)], content) }),
        );
    }
    if matches!(&app.db, crate::db::Db::Remote(..))
        && std::env::var("LOAD_KEY").is_ok_and(|s| !s.is_empty())
    {
        router = router
            .route("/metrics", get(crate::metrics::usage))
            .route("/metrics/rooms", get(crate::metrics::audit));
    }
    Ok(router
        .fallback(|| async {
            Error(
                404,
                "ROUTE_NOT_FOUND",
                "요청한 경로를 찾을 수 없습니다.",
                vec![],
            )
        })
        .method_not_allowed_fallback(wrong_method)
        .layer(DefaultBodyLimit::max(1 << 20))
        .with_state(app))
}

fn success(status: StatusCode, data: Value) -> Response {
    (
        status,
        [(header::CACHE_CONTROL, "no-store")],
        Json(json!({"data":data})),
    )
        .into_response()
}

async fn guest(State(app): State<Arc<App>>, headers: HeaderMap, bytes: Bytes) -> Result<Response> {
    parse(&bytes, &[], None)?;
    let user = app.db.guest().await?;
    let mut response = success(StatusCode::CREATED, user.profile());
    response.headers_mut().insert(
        header::SET_COOKIE,
        app.sessions
            .cookie(user.id, &headers)?
            .parse()
            .map_err(|_| INTERNAL)?,
    );
    Ok(response)
}

async fn me(State(app): State<Arc<App>>, headers: HeaderMap) -> Result<Response> {
    let (id, _) = app.sessions.verify(&headers)?;
    Ok(success(StatusCode::OK, app.db.user(id).await?.profile()))
}

async fn profile(State(app): State<Arc<App>>, Path(key): Path<String>) -> Result<Response> {
    Ok(success(
        StatusCode::OK,
        app.db.public(&key).await?.profile(),
    ))
}

fn parse(bytes: &[u8], names: &[&str], op: Option<Op>) -> Result<Value> {
    let body: Value = if bytes.is_empty() {
        Value::Null
    } else {
        serde_json::from_slice(bytes).map_err(|_| INVALID)?
    };
    if body.is_null() && matches!(op, None | Some(Op::Join)) {
        return Ok(json!({}));
    }
    let map = body.as_object().ok_or(INVALID)?;
    if op == Some(Op::Configure) && map.is_empty() {
        return Err(INVALID);
    }
    let mut fields = vec![];
    for &name in names {
        let v = &body[name];
        let valid = match name {
            "name" => v.is_string() || op == Some(Op::Configure) && !map.contains_key(name),
            "password" => v.is_string() || v.is_null(),
            "ready" => v.is_boolean(),
            "match_id" => v.as_str().is_some_and(|s| {
                (1..=128).contains(&s.chars().count()) && !s.contains(char::is_whitespace)
            }),
            "turn" => v.as_u64().is_some_and(|n| n < MAX_TURNS as u64),
            "request_id" => v.as_str().is_some_and(|s| {
                (1..=48).contains(&s.len())
                    && s.bytes()
                        .all(|c| c.is_ascii_alphanumeric() || c == b'_' || c == b'-')
            }),
            "word" => v.as_str().is_some_and(lexicon::valid),
            _ => false,
        };
        if !valid {
            fields.push(format!("body.{name}"))
        }
    }
    fields.extend(
        map.keys()
            .filter(|name| !names.contains(&name.as_str()))
            .map(|name| format!("body.{name}")),
    );
    if !fields.is_empty() {
        return Err(Error::fields(fields));
    }
    Ok(body)
}

async fn command(
    State(app): State<Arc<App>>,
    Path(path): Path<HashMap<String, String>>,
    Extension(op): Extension<Op>,
    headers: HeaderMap,
    bytes: Bytes,
) -> Result<Response> {
    let (uid, expires) = app.sessions.verify(&headers)?;
    let user = if op == Op::Words {
        User::identity(uid)
    } else {
        app.db.user(uid).await?
    };
    let names: &[&str] = match op {
        Op::Create | Op::Configure => &["name", "password"],
        Op::Join => &["password"],
        Op::Ready => &["ready"],
        Op::Rematch => &["match_id"],
        Op::Words => &["match_id", "turn", "request_id", "word"],
        _ => &[],
    };
    let body = if names.is_empty() {
        Value::Null
    } else {
        parse(&bytes, names, Some(op))?
    };
    if now() >= expires {
        return Err(SESSION);
    }
    if op == Op::Quick {
        return Ok(success(
            StatusCode::OK,
            json!(app.quick(user, expires).await?),
        ));
    }
    let id = if op == Op::Create {
        Uuid::new_v4().to_string()
    } else {
        path.get("id").ok_or(MISSING)?.clone()
    };
    let reply = app
        .call(&id, &user, expires, Action::Request(op, body))
        .await;
    if op == Op::Words && reply.is_err() {
        app.db.user(uid).await?;
    }
    let Reply::Data(data) = reply? else {
        return Err(INTERNAL);
    };
    if data.is_null() {
        return Ok(StatusCode::NO_CONTENT.into_response());
    }
    Ok(success(
        if op == Op::Create {
            StatusCode::CREATED
        } else {
            StatusCode::OK
        },
        data,
    ))
}

async fn list(
    State(app): State<Arc<App>>,
    headers: HeaderMap,
    Query(q): Query<HashMap<String, String>>,
) -> Result<Response> {
    let (uid, _) = app.sessions.verify(&headers)?;
    app.db.user(uid).await?;
    let bad = |key: &str| Error::fields(vec![format!("query.{key}")]);
    let number = |key: &str, default: i64, min: i64, max: i64| {
        q.get(key)
            .map_or(Some(default), |s| s.parse().ok())
            .filter(|v| (min..=max).contains(v))
            .ok_or_else(|| bad(key))
    };
    let limit = number("limit", 30, 1, 100)?;
    let offset = number("offset", 0, 0, i64::MAX)?;
    let playing = match q
        .get("include_playing")
        .map(|s| s.to_ascii_lowercase())
        .as_deref()
    {
        None | Some("0" | "false" | "no" | "f" | "n" | "off") => 0,
        Some("1" | "true" | "yes" | "t" | "y" | "on") => 1,
        _ => return Err(bad("include_playing")),
    };
    let term = q.get("q").map(|s| s.trim()).unwrap_or_default();
    let rows = app
        .db
        .query(
            sql::LOBBY,
            json!([uid, app.excluded(), playing, term, term, limit, offset]),
        )
        .await?;
    let mut data = vec![];
    for row in rows {
        data.push(
            serde_json::from_str::<Value>(row.first().and_then(Value::as_str).ok_or(INTERNAL)?)
                .map_err(|_| INTERNAL)?,
        )
    }
    Ok(success(StatusCode::OK, Value::Array(data)))
}
