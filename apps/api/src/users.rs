use crate::{db::Db, error::*, now, room::User};
use axum::http::{HeaderMap, header};
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use rand::seq::IndexedRandom;
use serde::{Deserialize, Serialize};
use serde_json::{Value, json};

const ADJECTIVES: [&str; 16] = [
    "졸린",
    "씩씩한",
    "느긋한",
    "수줍은",
    "엉뚱한",
    "신나는",
    "다정한",
    "날쌘",
    "명랑한",
    "조용한",
    "부지런한",
    "호기심 많은",
    "용감한",
    "장난꾸러기",
    "배고픈",
    "멋진",
];
const ANIMALS: [&str; 12] = [
    "생쥐",
    "황소",
    "호랑이",
    "토끼",
    "용",
    "뱀",
    "조랑말",
    "양",
    "원숭이",
    "수탉",
    "강아지",
    "멧돼지",
];
const TAG: &[u8] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";
const TTL: i64 = 7 * 86400;

impl User {
    pub fn identity(id: i64) -> Self {
        Self {
            id,
            name: String::new(),
            tag: String::new(),
            ready: false,
        }
    }
    fn from_rows(rows: Vec<Vec<Value>>, missing: Error) -> Result<Self> {
        let row = rows.first().ok_or(missing)?;
        let [id, Value::String(name), Value::String(tag)] = row.as_slice() else {
            return Err(INTERNAL);
        };
        let user = Self {
            id: id.as_i64().ok_or(INTERNAL)?,
            name: name.clone(),
            tag: tag.clone(),
            ready: false,
        };
        if !user.valid() {
            return Err(INTERNAL);
        }
        Ok(user)
    }
}

impl Db {
    pub async fn user(&self, id: i64) -> Result<User> {
        User::from_rows(
            self.query(
                "SELECT id,display_name,tag FROM users WHERE id=? AND deleted_at IS NULL",
                json!([id]),
            )
            .await?,
            SESSION,
        )
    }

    pub async fn public(&self, key: &str) -> Result<User> {
        let (name, tag) = key
            .trim()
            .split_once('#')
            .filter(|(name, tag)| {
                !name.is_empty() && tag.len() == 6 && tag.bytes().all(|c| c.is_ascii_alphanumeric())
            })
            .ok_or(Error(
                422,
                "USER_INVALID_PUBLIC_ID",
                "닉네임#A1B2C3 형식으로 입력해 주세요.",
                vec![],
            ))?;
        let rows=self.query("SELECT id,display_name,tag FROM users WHERE display_name=? AND tag=? AND deleted_at IS NULL",json!([name,tag])).await?;
        User::from_rows(
            rows,
            Error(404, "USER_NOT_FOUND", "사용자를 찾을 수 없습니다.", vec![]),
        )
    }

    pub async fn guest(&self) -> Result<User> {
        let name = format!(
            "{} {}",
            ADJECTIVES.choose(&mut rand::rng()).unwrap(),
            ANIMALS.choose(&mut rand::rng()).unwrap()
        );
        for _ in 0..10 {
            let tag: String = (0..6)
                .map(|_| *TAG.choose(&mut rand::rng()).unwrap() as char)
                .collect();
            let rows=self.query("INSERT INTO users(display_name,tag) VALUES (?,?) ON CONFLICT(tag) DO NOTHING RETURNING id,display_name,tag",json!([name,tag])).await?;
            if !rows.is_empty() {
                return User::from_rows(rows, INTERNAL);
            }
        }
        Err(Error(
            409,
            "USER_TAG_UNAVAILABLE",
            "태그를 발급하지 못했습니다. 다시 시도해 주세요.",
            vec![],
        ))
    }
}

#[derive(Serialize, Deserialize)]
struct Claims {
    sub: String,
    iat: i64,
    exp: i64,
}

pub struct Sessions {
    encode: EncodingKey,
    decode: DecodingKey,
    validation: Validation,
}

pub fn local(host: &str) -> bool {
    host.parse::<axum::http::uri::Authority>().is_ok_and(|a| {
        matches!(a.host(), "127.0.0.1" | "localhost" | "[::1]") && !host.contains('@')
    })
}

pub fn host(headers: &HeaderMap) -> &str {
    headers
        .get(header::HOST)
        .and_then(|v| v.to_str().ok())
        .unwrap_or_default()
}

impl Sessions {
    pub fn new(key: &str) -> Self {
        let mut validation = Validation::new(Algorithm::HS256);
        validation.leeway = 0;
        validation.validate_nbf = true;
        Self {
            encode: EncodingKey::from_secret(key.as_bytes()),
            decode: DecodingKey::from_secret(key.as_bytes()),
            validation,
        }
    }

    pub fn cookie(&self, id: i64, headers: &HeaderMap) -> Result<String> {
        let iat = now() as i64;
        let claims = Claims {
            sub: id.to_string(),
            iat,
            exp: iat + TTL,
        };
        let token = encode(&Header::default(), &claims, &self.encode).map_err(|_| INTERNAL)?;
        let secure = if local(host(headers))
            && headers
                .get("x-forwarded-proto")
                .is_none_or(|s| s != "https")
        {
            ""
        } else {
            "; Secure"
        };
        Ok(format!(
            "guest_session={token}; Path=/api; Max-Age={TTL}; HttpOnly; SameSite=Lax{secure}"
        ))
    }

    pub fn verify(&self, headers: &HeaderMap) -> Result<(i64, f64)> {
        let token = headers
            .get_all(header::COOKIE)
            .iter()
            .filter_map(|h| h.to_str().ok())
            .flat_map(|s| s.split(';'))
            .find_map(|s| s.trim().strip_prefix("guest_session="))
            .ok_or(SESSION)?;
        let c = decode::<Claims>(token, &self.decode, &self.validation)
            .map_err(|_| SESSION)?
            .claims;
        let id = c.sub.parse::<i64>().map_err(|_| SESSION)?;
        let t = now() as i64;
        if id < 10000000 || id.to_string() != c.sub || c.iat > t || c.exp <= t {
            return Err(SESSION);
        }
        Ok((id, c.exp as f64))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn session_rejects_wrong_key_expiry_and_future_issue_time() {
        let key = Sessions::new(&"a".repeat(32));
        let mut headers = HeaderMap::new();
        headers.insert(header::HOST, "game.test".parse().unwrap());
        let cookie = key.cookie(10000000, &headers).unwrap();
        assert!(cookie.ends_with("; Secure"));
        headers.insert(header::COOKIE, cookie.parse().unwrap());
        assert_eq!(key.verify(&headers).unwrap().0, 10000000);
        assert_eq!(
            Sessions::new(&"b".repeat(32)).verify(&headers),
            Err(SESSION)
        );
        let t = now() as i64;
        for (iat, exp) in [(t - 1, t), (t + 10, t + 60)] {
            let token = encode(
                &Header::default(),
                &Claims {
                    sub: "10000000".into(),
                    iat,
                    exp,
                },
                &key.encode,
            )
            .unwrap();
            headers.insert(
                header::COOKIE,
                format!("guest_session={token}").parse().unwrap(),
            );
            assert_eq!(key.verify(&headers), Err(SESSION));
        }
    }
}
