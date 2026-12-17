from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from domains.rooms.application.presence import ChatMessage
from domains.rooms.application.query import RoomDetail

PING = "ping"
PONG = "pong"


class RoomSnapshot(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    type: Literal["room.snapshot"] = "room.snapshot"
    data: RoomDetail


class RoomChat(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    type: Literal["room.chat"] = "room.chat"
    data: ChatMessage


class ChatSend(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    type: Literal["chat.send"]
    request_id: int = Field(ge=1, le=2**53 - 1)
    text: str = Field(min_length=1, max_length=300)


class ChatResult(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    type: Literal["chat.result"] = "chat.result"
    request_id: int | None
    code: str


def room_asyncapi(address: str) -> dict:
    schemas = {}
    events = {"snapshot": RoomSnapshot, "chat": RoomChat, "chatSend": ChatSend, "chatResult": ChatResult}
    for model in events.values():
        schema = model.model_json_schema(
            mode="serialization", ref_template="#/components/schemas/{model}",
        )
        schemas.update(schema.pop("$defs", {}))
        schemas[model.__name__] = schema

    def text(value):
        return {"contentType": "text/plain", "payload": {"type": "string", "const": value}}

    def operation(action, *messages):
        return {
            "action": action,
            "channel": {"$ref": "#/channels/room"},
            "messages": [{"$ref": f"#/channels/room/messages/{name}"} for name in messages],
        }

    return {
        "asyncapi": "3.1.0",
        "info": {"title": "해질녘 객실 서버", "version": "1.0.0"},
        "channels": {
            "room": {
                "address": address,
                "parameters": {"room_id": {"description": "객실 ID"}},
                "description": "참가자의 게스트 쿠키로 연결한다. 첫 pong 이후 객실 상태를 보낸다.",
                "bindings": {"ws": {"method": "GET"}},
                "messages": {
                    "ping": text(PING),
                    "pong": text(PONG),
                    **{
                        name: {
                            "contentType": "application/json",
                            "payload": {"$ref": f"#/components/schemas/{model.__name__}"},
                        }
                        for name, model in events.items()
                    },
                },
            },
        },
        "operations": {
            "sendRoomEvents": operation("send", "ping", "snapshot", "chat", "chatResult"),
            "receiveChat": operation("receive", "chatSend"),
            "receivePong": operation("receive", "pong"),
        },
        "components": {"schemas": schemas},
    }
