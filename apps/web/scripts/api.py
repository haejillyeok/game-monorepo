"""FastAPI의 현재 명세로 웹 클라이언트를 생성하거나 저장소와 비교한다."""
import argparse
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


def validate_room_channel(events):
    channel = events["channels"]["room"]
    address = channel["address"]
    if not address.startswith("/api/") or address.count("{room_id}") != 1:
        sys.exit("객실 WebSocket 경로와 room_id 매개변수를 확인하세요.")

    directions = {
        (operation["action"], message["$ref"])
        for operation in events["operations"].values()
        if operation["channel"]["$ref"] == "#/channels/room"
        for message in operation.get("messages", [])
    }
    if directions != {
        ("send", "#/channels/room/messages/ping"),
        ("send", "#/channels/room/messages/snapshot"),
        ("receive", "#/channels/room/messages/pong"),
    }:
        sys.exit("객실 WebSocket 메시지의 송수신 방향과 채널을 확인하세요.")

    messages = channel["messages"]
    formats = {"ping": "text/plain", "pong": "text/plain", "snapshot": "application/json"}
    for name, content_type in formats.items():
        if messages[name].get("contentType") != content_type:
            sys.exit(f"객실 {name} 메시지 형식은 {content_type}이어야 합니다.")
    if messages["snapshot"]["payload"] != {"$ref": "#/components/schemas/RoomSnapshot"}:
        sys.exit("객실 상태 메시지의 스키마를 확인하세요.")


def room_socket(spec, events):
    validate_room_channel(events)

    # OAG가 두 명세의 공통 모델을 한 번만 생성하도록 합친다.
    models = spec["components"]["schemas"]
    for name, schema in events["components"]["schemas"].items():
        if models.setdefault(name, schema) != schema:
            sys.exit(f"OpenAPI와 AsyncAPI의 {name} 정의가 다릅니다.")

    channel = events["channels"]["room"]
    messages = channel["messages"]
    constants = {
        "address": channel["address"],
        "ping": messages["ping"]["payload"]["const"],
        "pong": messages["pong"]["payload"]["const"],
        "snapshot": models["RoomSnapshot"]["properties"]["type"]["const"],
    }
    values = json.dumps(constants, indent=2)
    return f"// AsyncAPI에서 생성한 파일입니다.\nexport const roomSocket = {values} as const;\n"


def generate(directory, spec, events):
    socket = room_socket(spec, events)
    source = directory / "openapi.json"
    source.write_text(json.dumps(spec), encoding="utf-8")
    output = directory / "client"
    result = subprocess.run([
        "uvx", "openapi-generator-cli==7.17.0", "generate",
        "-i", source, "-g", "typescript-fetch", "-o", output,
        "--additional-properties=withoutRuntimeChecks=true,modelPropertyNaming=original",
        "--global-property=apiDocs=false,modelDocs=false",
    ], stdout=subprocess.PIPE, text=True)
    if result.returncode:
        sys.exit(result.stdout or "OpenAPI 클라이언트를 생성하지 못했습니다.")

    files = {Path("socket.ts"): socket}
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
