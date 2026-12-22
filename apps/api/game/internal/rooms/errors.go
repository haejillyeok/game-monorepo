package rooms

type Problem struct {
	Status       int
	Code, Detail string
}

func (p *Problem) Error() string { return p.Code }

var (
	conflict      = &Problem{409, "ROOM_VERSION_CONFLICT", "객실 상태가 바뀌었습니다. 다시 조회해 주세요."}
	missing       = &Problem{404, "ROOM_NOT_FOUND", "객실을 찾을 수 없습니다."}
	unavailable   = &Problem{404, "ROOM_UNAVAILABLE", "빠른 입장이 가능한 객실이 없습니다."}
	ErrSession    = &Problem{401, "USER_SESSION_REQUIRED", "유효한 게스트 세션이 필요합니다."}
	nameError     = &Problem{422, "ROOM_INVALID_NAME", "객실 이름을 입력해 주세요."}
	passwordError = &Problem{422, "ROOM_INVALID_PASSWORD", "객실 비밀번호를 확인해 주세요."}
	hostOnly      = &Problem{409, "ROOM_HOST_REQUIRED", "방장만 할 수 있습니다."}
	guestOnly     = &Problem{409, "ROOM_GUEST_REQUIRED", "손님만 준비 상태를 바꿀 수 있습니다."}
	notMember     = &Problem{409, "ROOM_NOT_MEMBER", "객실에 참가하지 않은 사용자입니다."}
	joined        = &Problem{409, "ROOM_ALREADY_JOINED", "이미 입장한 객실입니다."}
	full          = &Problem{409, "ROOM_FULL", "객실에 빈자리가 없습니다."}
	notWaiting    = &Problem{409, "ROOM_NOT_WAITING", "대기 중인 객실에서만 가능합니다."}
	notReady      = &Problem{409, "ROOM_NOT_READY", "손님이 한 명 이상 있어야 하며 모든 손님이 준비를 마쳐야 합니다."}
	ErrInvalid    = &Problem{422, "INVALID_REQUEST", "요청 형식을 확인해 주세요."}
)
