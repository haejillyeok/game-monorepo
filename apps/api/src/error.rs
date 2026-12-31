use axum::{
    Json,
    http::StatusCode,
    response::{IntoResponse, Response},
};
use serde_json::json;

#[derive(Clone, Debug, PartialEq)]
pub struct Error(pub u16, pub &'static str, pub &'static str, pub Vec<String>);
pub type Result<T> = std::result::Result<T, Error>;

impl Error {
    pub fn fields(fields: Vec<String>) -> Self {
        Self(INVALID.0, INVALID.1, INVALID.2, fields)
    }
}
impl IntoResponse for Error {
    fn into_response(self) -> Response {
        let mut body = json!({"code":self.1,"detail":self.2});
        if !self.3.is_empty() {
            body["fields"] = json!(self.3);
        }
        (
            StatusCode::from_u16(self.0).unwrap(),
            Json(json!({"error":body})),
        )
            .into_response()
    }
}

pub const INTERNAL: Error = Error(
    500,
    "INTERNAL_ERROR",
    "서버에서 오류가 발생했습니다.",
    Vec::new(),
);
pub const CORRUPT: Error = Error(
    500,
    "ROOM_CORRUPT",
    "객실을 복원할 수 없습니다.",
    Vec::new(),
);
pub const CONFLICT: Error = Error(
    409,
    "ROOM_VERSION_CONFLICT",
    "객실 상태가 바뀌었습니다. 다시 조회해 주세요.",
    Vec::new(),
);
pub const MISSING: Error = Error(
    404,
    "ROOM_NOT_FOUND",
    "객실을 찾을 수 없습니다.",
    Vec::new(),
);
pub const UNAVAILABLE: Error = Error(
    404,
    "ROOM_UNAVAILABLE",
    "빠른 입장이 가능한 객실이 없습니다.",
    Vec::new(),
);
pub const SESSION: Error = Error(
    401,
    "USER_SESSION_REQUIRED",
    "유효한 게스트 세션이 필요합니다.",
    Vec::new(),
);
pub const NAME_ERROR: Error = Error(
    422,
    "ROOM_INVALID_NAME",
    "객실 이름을 입력해 주세요.",
    Vec::new(),
);
pub const PASSWORD_ERROR: Error = Error(
    422,
    "ROOM_INVALID_PASSWORD",
    "객실 비밀번호를 확인해 주세요.",
    Vec::new(),
);
pub const HOST_ONLY: Error = Error(
    409,
    "ROOM_HOST_REQUIRED",
    "방장만 할 수 있습니다.",
    Vec::new(),
);
pub const GUEST_ONLY: Error = Error(
    409,
    "ROOM_GUEST_REQUIRED",
    "손님만 준비 상태를 바꿀 수 있습니다.",
    Vec::new(),
);
pub const NOT_MEMBER: Error = Error(
    409,
    "ROOM_NOT_MEMBER",
    "객실에 참가하지 않은 사용자입니다.",
    Vec::new(),
);
pub const JOINED: Error = Error(
    409,
    "ROOM_ALREADY_JOINED",
    "이미 입장한 객실입니다.",
    Vec::new(),
);
pub const FULL: Error = Error(409, "ROOM_FULL", "객실에 빈자리가 없습니다.", Vec::new());
pub const NOT_WAITING: Error = Error(
    409,
    "ROOM_NOT_WAITING",
    "대기 중인 객실에서만 가능합니다.",
    Vec::new(),
);
pub const NOT_READY: Error = Error(
    409,
    "ROOM_NOT_READY",
    "손님이 한 명 이상 있어야 하며 모든 손님이 준비를 마쳐야 합니다.",
    Vec::new(),
);
pub const INVALID: Error = Error(
    422,
    "INVALID_REQUEST",
    "요청 형식을 확인해 주세요.",
    Vec::new(),
);
