/* tslint:disable */
/* eslint-disable */
/**
 *
 * @export
 * @interface ChatMessage
 */
export interface ChatMessage {
    /**
     *
     * @type {string}
     * @memberof ChatMessage
     */
    public_id: string;
    /**
     *
     * @type {string}
     * @memberof ChatMessage
     */
    text: string;
}
/**
 *
 * @export
 * @interface ChatResult
 */
export interface ChatResult {
    /**
     *
     * @type {string}
     * @memberof ChatResult
     */
    type: ChatResultTypeEnum;
    /**
     *
     * @type {number}
     * @memberof ChatResult
     */
    request_id: number | null;
    /**
     *
     * @type {string}
     * @memberof ChatResult
     */
    code: string;
}


/**
 * @export
 */
export const ChatResultTypeEnum = {
    ChatResult: 'chat.result'
} as const;
export type ChatResultTypeEnum = typeof ChatResultTypeEnum[keyof typeof ChatResultTypeEnum];

/**
 *
 * @export
 * @interface ChatSend
 */
export interface ChatSend {
    /**
     *
     * @type {string}
     * @memberof ChatSend
     */
    type: ChatSendTypeEnum;
    /**
     *
     * @type {number}
     * @memberof ChatSend
     */
    request_id: number;
    /**
     *
     * @type {string}
     * @memberof ChatSend
     */
    text: string;
}


/**
 * @export
 */
export const ChatSendTypeEnum = {
    ChatSend: 'chat.send'
} as const;
export type ChatSendTypeEnum = typeof ChatSendTypeEnum[keyof typeof ChatSendTypeEnum];

/**
 *
 * @export
 * @interface Code
 */
export interface Code {
}

/**
 *
 * @export
 */
export const CommonErrorCode = {
    InvalidRequest: 'INVALID_REQUEST',
    RouteNotFound: 'ROUTE_NOT_FOUND',
    MethodNotAllowed: 'METHOD_NOT_ALLOWED',
    HttpError: 'HTTP_ERROR',
    InternalError: 'INTERNAL_ERROR'
} as const;
export type CommonErrorCode = typeof CommonErrorCode[keyof typeof CommonErrorCode];

/**
 *
 * @export
 * @interface ConfigureRoomRequest
 */
export interface ConfigureRoomRequest {
    /**
     *
     * @type {string}
     * @memberof ConfigureRoomRequest
     */
    name?: string;
    /**
     *
     * @type {string}
     * @memberof ConfigureRoomRequest
     */
    password?: string | null;
}
/**
 *
 * @export
 * @interface CreateRoomRequest
 */
export interface CreateRoomRequest {
    /**
     *
     * @type {string}
     * @memberof CreateRoomRequest
     */
    name: string;
    /**
     *
     * @type {string}
     * @memberof CreateRoomRequest
     */
    password?: string | null;
}
/**
 *
 * @export
 * @interface ErrorDetail
 */
export interface ErrorDetail {
    /**
     *
     * @type {Code}
     * @memberof ErrorDetail
     */
    code: Code;
    /**
     *
     * @type {string}
     * @memberof ErrorDetail
     */
    detail: string;
    /**
     *
     * @type {Array<string>}
     * @memberof ErrorDetail
     */
    fields?: Array<string> | null;
}
/**
 *
 * @export
 * @interface ErrorResponse
 */
export interface ErrorResponse {
    /**
     *
     * @type {ErrorDetail}
     * @memberof ErrorResponse
     */
    error: ErrorDetail;
}
/**
 *
 * @export
 * @interface GameView
 */
export interface GameView {
    /**
     *
     * @type {string}
     * @memberof GameView
     */
    game_type: string;
    /**
     *
     * @type {string}
     * @memberof GameView
     */
    match_id: string;
    /**
     *
     * @type {object}
     * @memberof GameView
     */
    state: object;
}
/**
 *
 * @export
 * @interface JoinRoomRequest
 */
export interface JoinRoomRequest {
    /**
     *
     * @type {string}
     * @memberof JoinRoomRequest
     */
    password?: string | null;
}
/**
 *
 * @export
 * @interface Member
 */
export interface Member {
    /**
     *
     * @type {string}
     * @memberof Member
     */
    public_id: string;
    /**
     *
     * @type {string}
     * @memberof Member
     */
    display_name: string;
    /**
     *
     * @type {string}
     * @memberof Member
     */
    tag: string;
    /**
     *
     * @type {boolean}
     * @memberof Member
     */
    is_host: boolean;
    /**
     *
     * @type {boolean}
     * @memberof Member
     */
    ready: boolean;
}
/**
 *
 * @export
 * @interface ReadyRequest
 */
export interface ReadyRequest {
    /**
     *
     * @type {boolean}
     * @memberof ReadyRequest
     */
    ready: boolean;
}
/**
 *
 * @export
 * @interface RematchRequest
 */
export interface RematchRequest {
    /**
     *
     * @type {string}
     * @memberof RematchRequest
     */
    match_id: string;
}
/**
 *
 * @export
 * @interface RoomChat
 */
export interface RoomChat {
    /**
     *
     * @type {string}
     * @memberof RoomChat
     */
    type: RoomChatTypeEnum;
    /**
     *
     * @type {ChatMessage}
     * @memberof RoomChat
     */
    data: ChatMessage;
}


/**
 * @export
 */
export const RoomChatTypeEnum = {
    RoomChat: 'room.chat'
} as const;
export type RoomChatTypeEnum = typeof RoomChatTypeEnum[keyof typeof RoomChatTypeEnum];

/**
 *
 * @export
 * @interface RoomDetail
 */
export interface RoomDetail {
    /**
     *
     * @type {string}
     * @memberof RoomDetail
     */
    id: string;
    /**
     *
     * @type {string}
     * @memberof RoomDetail
     */
    name: string;
    /**
     *
     * @type {RoomStatus}
     * @memberof RoomDetail
     */
    status: RoomStatus;
    /**
     *
     * @type {boolean}
     * @memberof RoomDetail
     */
    is_private: boolean;
    /**
     *
     * @type {Array<Member>}
     * @memberof RoomDetail
     */
    members: Array<Member>;
    /**
     *
     * @type {GameView}
     * @memberof RoomDetail
     */
    game: GameView | null;
}



/**
 *
 * @export
 */
export const RoomErrorCode = {
    RoomMemberUnavailable: 'ROOM_MEMBER_UNAVAILABLE',
    RoomUnavailable: 'ROOM_UNAVAILABLE',
    RoomNotFound: 'ROOM_NOT_FOUND',
    RoomVersionConflict: 'ROOM_VERSION_CONFLICT',
    RoomInvalidName: 'ROOM_INVALID_NAME',
    RoomInvalidPassword: 'ROOM_INVALID_PASSWORD',
    RoomHostRequired: 'ROOM_HOST_REQUIRED',
    RoomGuestRequired: 'ROOM_GUEST_REQUIRED',
    RoomNotMember: 'ROOM_NOT_MEMBER',
    RoomAlreadyJoined: 'ROOM_ALREADY_JOINED',
    RoomFull: 'ROOM_FULL',
    RoomNotWaiting: 'ROOM_NOT_WAITING',
    RoomNotReady: 'ROOM_NOT_READY'
} as const;
export type RoomErrorCode = typeof RoomErrorCode[keyof typeof RoomErrorCode];

/**
 *
 * @export
 * @interface RoomSnapshot
 */
export interface RoomSnapshot {
    /**
     *
     * @type {string}
     * @memberof RoomSnapshot
     */
    type: RoomSnapshotTypeEnum;
    /**
     *
     * @type {RoomDetail}
     * @memberof RoomSnapshot
     */
    data: RoomDetail;
}


/**
 * @export
 */
export const RoomSnapshotTypeEnum = {
    RoomSnapshot: 'room.snapshot'
} as const;
export type RoomSnapshotTypeEnum = typeof RoomSnapshotTypeEnum[keyof typeof RoomSnapshotTypeEnum];


/**
 *
 * @export
 */
export const RoomStatus = {
    Waiting: 'waiting',
    Playing: 'playing',
    Finished: 'finished',
    Closed: 'closed'
} as const;
export type RoomStatus = typeof RoomStatus[keyof typeof RoomStatus];

/**
 *
 * @export
 * @interface RoomSummary
 */
export interface RoomSummary {
    /**
     *
     * @type {string}
     * @memberof RoomSummary
     */
    id: string;
    /**
     *
     * @type {string}
     * @memberof RoomSummary
     */
    name: string;
    /**
     *
     * @type {boolean}
     * @memberof RoomSummary
     */
    is_private: boolean;
    /**
     *
     * @type {number}
     * @memberof RoomSummary
     */
    member_count: number;
    /**
     *
     * @type {boolean}
     * @memberof RoomSummary
     */
    joined: boolean;
    /**
     *
     * @type {RoomStatus}
     * @memberof RoomSummary
     */
    status: RoomStatus;
}


/**
 *
 * @export
 * @interface SuccessResponseListRoomSummary
 */
export interface SuccessResponseListRoomSummary {
    /**
     *
     * @type {Array<RoomSummary>}
     * @memberof SuccessResponseListRoomSummary
     */
    data: Array<RoomSummary>;
}
/**
 *
 * @export
 * @interface SuccessResponseRoomDetail
 */
export interface SuccessResponseRoomDetail {
    /**
     *
     * @type {RoomDetail}
     * @memberof SuccessResponseRoomDetail
     */
    data: RoomDetail;
}
/**
 *
 * @export
 * @interface SuccessResponseStr
 */
export interface SuccessResponseStr {
    /**
     *
     * @type {string}
     * @memberof SuccessResponseStr
     */
    data: string;
}
/**
 *
 * @export
 * @interface SuccessResponseUserResponse
 */
export interface SuccessResponseUserResponse {
    /**
     *
     * @type {UserResponse}
     * @memberof SuccessResponseUserResponse
     */
    data: UserResponse;
}

/**
 *
 * @export
 */
export const UserErrorCode = {
    UserTagUnavailable: 'USER_TAG_UNAVAILABLE',
    UserInvalidPublicId: 'USER_INVALID_PUBLIC_ID',
    UserInvalidDisplayName: 'USER_INVALID_DISPLAY_NAME',
    UserNotFound: 'USER_NOT_FOUND',
    UserSessionRequired: 'USER_SESSION_REQUIRED',
    UserInRoom: 'USER_IN_ROOM',
    UserDeleted: 'USER_DELETED'
} as const;
export type UserErrorCode = typeof UserErrorCode[keyof typeof UserErrorCode];

/**
 *
 * @export
 * @interface UserResponse
 */
export interface UserResponse {
    /**
     *
     * @type {string}
     * @memberof UserResponse
     */
    public_id: string;
    /**
     *
     * @type {string}
     * @memberof UserResponse
     */
    display_name: string;
    /**
     *
     * @type {string}
     * @memberof UserResponse
     */
    tag: string;
}
/**
 *
 * @export
 * @interface WordRequest
 */
export interface WordRequest {
    /**
     *
     * @type {string}
     * @memberof WordRequest
     */
    match_id: string;
    /**
     *
     * @type {number}
     * @memberof WordRequest
     */
    turn: number;
    /**
     *
     * @type {string}
     * @memberof WordRequest
     */
    request_id: string;
    /**
     *
     * @type {string}
     * @memberof WordRequest
     */
    word: string;
}
