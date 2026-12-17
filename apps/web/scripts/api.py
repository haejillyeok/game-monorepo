"""FastAPI의 현재 명세로 웹 클라이언트를 생성하거나 저장소와 비교한다."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen

WEB = Path(__file__).resolve().parents[1]
GENERATED = WEB / "src/shared/api/generated"


def contracts(origin):
    if origin:
        def fetch(name):
            with urlopen(f"{origin.rstrip('/')}/api/{name}.json", timeout=10) as response:
                return json.load(response)

        return fetch("openapi"), fetch("asyncapi")

    sys.path.insert(0, str(WEB.parent / "api"))
    from main import app, asyncapi

    return app.openapi(), asyncapi()


def room_list_limit(spec):
    parameters = spec["paths"]["/api/v1/rooms"]["get"]["parameters"]
    schema = next((p["schema"] for p in parameters if p["in"] == "query" and p["name"] == "limit"), {})
    bounds = {key: schema.get(key) for key in ("minimum", "default", "maximum")}
    if (schema.get("type") != "integer" or any(type(n) is not int for n in bounds.values())
            or not 1 <= bounds["minimum"] <= bounds["default"] <= bounds["maximum"]):
        sys.exit("객실 목록의 limit 기본값과 허용 범위를 확인하세요.")

    values = json.dumps(bounds, indent=2)
    return f"// OpenAPI에서 생성한 파일입니다.\nexport const roomListLimit = {values} as const;\n"


def validate_model_refs(document, name):
    models = document["components"]["schemas"]
    prefix = "#/components/schemas/"

    def visit(value):
        if isinstance(value, dict):
            ref = value.get("$ref", "")
            if ref.startswith(prefix) and ref.removeprefix(prefix).split("/")[0] not in models:
                sys.exit(f"{name}에서 참조하는 모델이 없습니다. {ref}")
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(document)


def validate_room_channel(events):
    channel = events["channels"]["room"]
    address = channel["address"]
    if not address.startswith("/api/") or address.count("{room_id}") != 1:
        sys.exit("객실 WebSocket 경로와 room_id 매개변수를 확인하세요.")

    if channel.get("bindings", {}).get("ws", {}).get("method") != "GET":
        sys.exit("객실 WebSocket은 GET으로 연결해야 합니다.")

    messages = channel["messages"]
    directions = set()
    for operation in events["operations"].values():
        if operation["channel"]["$ref"] != "#/channels/room":
            continue
        # AsyncAPI에서 messages를 생략하면 해당 채널의 모든 메시지를 대상으로 한다.
        if "messages" in operation:
            refs = [message["$ref"] for message in operation["messages"]]
        else:
            refs = [f"#/channels/room/messages/{name}" for name in messages]
        directions.update((operation["action"], ref) for ref in refs)

    if directions != {
        ("send", "#/channels/room/messages/ping"),
        ("send", "#/channels/room/messages/snapshot"),
        ("send", "#/channels/room/messages/chat"),
        ("send", "#/channels/room/messages/chatResult"),
        ("receive", "#/channels/room/messages/chatSend"),
        ("receive", "#/channels/room/messages/pong"),
    }:
        sys.exit("객실 WebSocket 메시지의 송수신 방향과 채널을 확인하세요.")

    for name in ("ping", "pong"):
        if messages[name].get("contentType") != "text/plain":
            sys.exit(f"객실 {name} 메시지 형식은 text/plain이어야 합니다.")
    models = {"snapshot": "RoomSnapshot", "chat": "RoomChat", "chatSend": "ChatSend", "chatResult": "ChatResult"}
    for name, model in models.items():
        if messages[name].get("contentType") != "application/json":
            sys.exit(f"객실 {name} 메시지 형식은 application/json이어야 합니다.")
        if messages[name]["payload"] != {"$ref": f"#/components/schemas/{model}"}:
            sys.exit(f"객실 {name} 메시지의 스키마를 확인하세요.")


def room_socket(spec, events):
    validate_room_channel(events)
    validate_model_refs(spec, "OpenAPI")
    validate_model_refs(events, "AsyncAPI")

    models = spec["components"]["schemas"]
    event_models = events["components"]["schemas"]
    for name in models.keys() & event_models.keys():
        if models[name] != event_models[name]:
            sys.exit(f"OpenAPI와 AsyncAPI의 {name} 정의가 다릅니다.")

    channel = events["channels"]["room"]
    messages = channel["messages"]
    constants = {
        "address": channel["address"],
        "ping": messages["ping"]["payload"]["const"],
        "pong": messages["pong"]["payload"]["const"],
        "chat": event_models["RoomChat"]["properties"]["type"]["const"],
        "chatSend": event_models["ChatSend"]["properties"]["type"]["const"],
        "chatResult": event_models["ChatResult"]["properties"]["type"]["const"],
        "chatLimit": event_models["ChatSend"]["properties"]["text"]["maxLength"],
        "snapshot": event_models["RoomSnapshot"]["properties"]["type"]["const"],
    }
    values = json.dumps(constants, indent=2)
    return f"// AsyncAPI에서 생성한 파일입니다.\nexport const roomSocket = {values} as const;\n"


def generate(directory, spec, events):
    files = {
        Path("roomList.ts"): room_list_limit(spec),
        Path("socket.ts"): room_socket(spec, events),
    }

    # FastAPI가 캐시한 명세를 유지하고 OAG에 전달할 복사본에만 메시지 모델을 추가한다.
    merged = deepcopy(spec)
    merged["components"]["schemas"].update(events["components"]["schemas"])
    source = directory / "openapi.json"
    source.write_text(json.dumps(merged), encoding="utf-8")
    output = directory / "client"
    result = subprocess.run([
        "uvx", "openapi-generator-cli==7.17.0", "generate",
        "-i", source, "-g", "typescript-fetch", "-o", output,
        "--additional-properties=withoutRuntimeChecks=true,modelPropertyNaming=original",
        "--global-property=apiDocs=false,modelDocs=false",
    ], stdout=subprocess.PIPE, text=True)
    if result.returncode:
        sys.exit(result.stdout or "OpenAPI 클라이언트를 생성하지 못했습니다.")

    for path in output.rglob("*.ts"):
        lines = path.read_text(encoding="utf-8").splitlines()
        files[path.relative_to(output)] = "\n".join(line.rstrip() for line in lines).rstrip() + "\n"
    if Path("index.ts") not in files:
        sys.exit("OpenAPI 클라이언트의 진입 파일이 없습니다.")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="파일을 수정하지 않고 차이를 확인한다.")
    parser.add_argument("--origin", help="두 명세를 가져올 API 서버 주소")
    args = parser.parse_args()

    with TemporaryDirectory() as directory:
        expected = generate(Path(directory), *contracts(args.origin))

    current = {p.relative_to(GENERATED): p.read_text(encoding="utf-8") for p in GENERATED.rglob("*.ts")}
    changes = [p for p in sorted(current.keys() | expected.keys()) if current.get(p) != expected.get(p)]
    if not changes:
        print("웹 클라이언트가 OpenAPI 및 AsyncAPI 명세와 일치합니다.")
        return

    for path in changes:
        print(path)
    if args.check:
        sys.exit("API 명세와 다른 파일이 있습니다. apps/web에서 pnpm api:generate를 실행하세요.")

    for path in changes:
        target = GENERATED / path
        if path in expected:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(expected[path], encoding="utf-8")
        else:
            target.unlink()


if __name__ == "__main__":
    main()
