from typing import Literal

from pydantic import BaseModel, ConfigDict

from domains.rooms.application.query import RoomDetail

PING = "ping"
PONG = "pong"


class RoomSnapshot(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    type: Literal["room.snapshot"] = "room.snapshot"
    data: RoomDetail


def room_asyncapi(address: str) -> dict:
    snapshot = RoomSnapshot.model_json_schema(
        mode="serialization", ref_template="#/components/schemas/{model}",
    )
    schemas = snapshot.pop("$defs")
    schemas["RoomSnapshot"] = snapshot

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
                    "snapshot": {
                        "contentType": "application/json",
                        "payload": {"$ref": "#/components/schemas/RoomSnapshot"},
                    },
                },
            },
        },
        "operations": {
            "sendRoomEvents": operation("send", "ping", "snapshot"),
            "receivePong": operation("receive", "pong"),
        },
        "components": {"schemas": schemas},
    }
