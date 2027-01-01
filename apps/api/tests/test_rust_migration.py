"""기존 SQLite에 저장된 객실을 Rust로 열고 다시 Python으로 복원한다."""
import json
import os
import socket
import sqlite3
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import quote

import httpx
import pytest
from fastapi.testclient import TestClient
from websockets.exceptions import ConnectionClosedError, InvalidStatus
from websockets.sync.client import connect

from build_assets import build_assets
from conftest import send_d1
from main import app

ROOMS = "/api/v1/rooms"
API = Path(__file__).resolve().parents[1]
pytestmark = [
    pytest.mark.skipif(os.getenv("TEST_GAME") != "1", reason="Rust 서버는 make test에서 실행"),
    pytest.mark.parametrize("engine", ["sqlite"], indirect=True),
]


@pytest.fixture(scope="session")
def game_binary(tmp_path_factory):
    assets = tmp_path_factory.mktemp("api-assets")
    subprocess.run(["cargo", "build", "--locked"], cwd=API, check=True)
    build_assets(assets)
    return API / "target/debug/game-api", assets


@contextmanager
def integrated_server(game_binary):
    binary, assets = game_binary
    env = os.environ.copy()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env.update(API_HOST="127.0.0.1", API_PORT=str(port), API_ASSETS=str(assets))
    process = subprocess.Popen([binary], cwd=API, env=env)
    try:
        base = f"http://127.0.0.1:{port}"
        with httpx.Client(base_url=base, trust_env=False) as client:
            for _ in range(100):
                if process.poll() is not None:
                    pytest.fail("통합 서버가 시작되지 않았습니다.")
                try:
                    client.get("/api/v1/health").raise_for_status()
                    break
                except httpx.TransportError:
                    time.sleep(0.1)
            else:
                pytest.fail("통합 서버 기동 시간 초과")
            yield client
    finally:
        process.terminate()
        assert process.wait(timeout=15) == 0


def test_python_rust_roundtrip(engine, game_binary):
    with TestClient(app, base_url="https://game.test") as host, TestClient(app, base_url="https://game.test") as guest:
        for client in (host, guest):
            assert client.post("/api/v1/users").status_code == 201
        created = host.post(ROOMS, json={"name": "별관", "password": "해질녘"})
        url = ROOMS + "/" + created.json()["data"]["id"]
        assert guest.post(url + "/join", json={"password": "해질녘"}).status_code == 204
        assert guest.put(url + "/ready", json={"ready": True}).status_code == 204
        assert host.post(url + "/start").status_code == 204
        match = host.get(url).json()["data"]["game"]["match_id"]
        first = dict(match_id=match, turn=0, request_id="a", word="사과")
        assert host.post(url + "/words", json=first).status_code == 204
        cookies = [c.cookies["guest_session"] for c in (host, guest)]

    second = dict(match_id=match, turn=1, request_id="b", word="과자")
    with integrated_server(game_binary) as client:
        assert client.head(ROOMS).status_code == 405
        assert client.get(ROOMS).status_code == 401
        assert client.post(ROOMS, content=b"x" * (2**20 + 1)).status_code == 413
        assert client.post("/api/v1/users").status_code == 201
        assert client.get("/api/v1/users/me").status_code == 200
        assert ROOMS in client.get("/api/openapi.json").json()["paths"]
        assert client.get("/api/asyncapi.json").status_code == 200
        client.cookies.clear()
        client.cookies.set("guest_session", cookies[0])
        response = client.post(url + "/words", json=first)
        assert response.status_code == 204
        assert response.headers["date"]
        client.cookies.set("guest_session", cookies[1])
        origin = str(client.base_url).rstrip("/")
        socket_url = origin.replace("http://", "ws://") + url + "/ws"
        headers = {"Cookie": "guest_session=" + cookies[1], "X-Game-Host": "other.test"}
        with pytest.raises(InvalidStatus) as denied:
            connect(socket_url, origin="https://other.test", additional_headers=headers, proxy=None)
        assert denied.value.response.status_code == 403
        with connect(socket_url, origin=origin, additional_headers=headers, proxy=None) as ws:
            assert ws.recv(timeout=4) == "ping"
            ws.send("pong")
            assert json.loads(ws.recv(timeout=4))["data"]["game"]["state"]["turn"] == 1
            assert client.post(url + "/words", json=second).status_code == 204
            assert json.loads(ws.recv(timeout=4))["data"]["game"]["state"]["turn"] == 2

            # 정책을 어긴 연결은 코드 1008로 닫는다.
            ws.send("잘못된 메시지")
            with pytest.raises(ConnectionClosedError) as closed:
                ws.recv(timeout=4)
            assert closed.value.rcvd.code == 1008
        state = client.get(url).json()["data"]["game"]["state"]
        assert state["words"] == ["사과", "과자"]

    with TestClient(app, base_url="https://game.test") as guest:
        guest.cookies.set("guest_session", cookies[1])
        assert guest.post(url + "/words", json=second).status_code == 204
        game = guest.get(url).json()["data"]["game"]
        assert game["match_id"] == match
        assert game["state"]["players"] == state["players"]
        assert game["state"]["turn"] == 2


def create_pair(host, guest):
    for client in (host, guest):
        response = client.post("/api/v1/users")
        assert response.status_code == 201
        user = response.json()["data"]
        name, tag = user["public_id"].split("#")
        key = quote(f"{name}#{tag.lower()}")
        assert client.get("/api/v1/users/" + key).json()["data"] == user

    room = host.post(ROOMS, json={"name": "본관"}).json()["data"]
    url = ROOMS + "/" + room["id"]
    for _ in range(2):
        assert guest.post(ROOMS + "/quick-join").json() == {"data": room["id"]}
    assert guest.get(ROOMS + "?q=본관").json()["data"][0]["member_count"] == 2
    return url


def start_pair(host, guest, url):
    assert host.post(url + "/start").status_code == 409
    assert guest.put(url + "/ready", json={"ready": True}).status_code == 204
    assert host.post(url + "/start").status_code == 204
    return host.get(url).json()["data"]["game"]["match_id"]


def test_chat_duplicate_submissions_and_rematch(engine, game_binary):
    with integrated_server(game_binary) as host, httpx.Client(base_url=host.base_url, trust_env=False) as guest:
        url = create_pair(host, guest)
        origin = str(host.base_url).rstrip("/")
        headers = {"Cookie": "guest_session=" + guest.cookies["guest_session"]}
        with connect(origin.replace("http://", "ws://") + url + "/ws",
                     origin=origin, additional_headers=headers, proxy=None) as ws:
            assert ws.recv(timeout=3) == "ping"
            ws.send("pong")
            assert json.loads(ws.recv(timeout=3))["type"] == "room.snapshot"
            for i in range(1, 7):
                ws.send(json.dumps(dict(type="chat.send", request_id=i, text=" 시발점 SHIT ")))
                reply = json.loads(ws.recv(timeout=3))
                assert reply["code"] == ("OK" if i <= 5 else "RATE_LIMITED")
                if i <= 5:
                    assert json.loads(ws.recv(timeout=3))["data"]["text"] == "시발점 ***"
        assert guest.post(ROOMS + "/quick-join").status_code == 404
        match = start_pair(host, guest, url)
        body = dict(match_id=match, turn=0, request_id="r1", word="사과")
        with ThreadPoolExecutor(max_workers=6) as pool:
            replies = list(pool.map(lambda _: host.post(url + "/words", json=body), range(6)))
        assert all(r.status_code == 204 for r in replies)
        assert host.get(url).json()["data"]["game"]["state"]["words"] == ["사과"]
        assert guest.post(url + "/leave").status_code == 204
        assert host.post(url + "/words", json=body).status_code == 204
        assert host.post(url + "/rematch", json={"match_id": match}).status_code == 204
        assert host.post(url + "/words", json=body).status_code == 409
        assert host.post(url + "/leave").status_code == 204
        with sqlite3.connect(os.environ["GAME_SQLITE_PATH"]) as db:
            reason, raw = db.execute("SELECT end_reason,results FROM game_matches").fetchone()
            assert reason == "early_exit"
            assert [p["rank"] for p in json.loads(raw)] == [1, None]
            assert db.execute("SELECT count(*) FROM room_members").fetchone() == (0,)


def test_expired_turn_and_corrupt_room_on_restart(engine, game_binary):
    with integrated_server(game_binary) as host, httpx.Client(base_url=host.base_url, trust_env=False) as guest:
        url = create_pair(host, guest)
        start_pair(host, guest, url)
        cookie = host.cookies["guest_session"]
        other = host.post(ROOMS, json={"name": "별관"}).json()["data"]["id"]
    with sqlite3.connect(os.environ["GAME_SQLITE_PATH"]) as db:
        db.execute("UPDATE rooms SET game_state=json_set(game_state,'$.state.next_deadline',1) WHERE status='playing'")
        db.execute("UPDATE rooms SET game_state='{}' WHERE id=?", (other,))
    with integrated_server(game_binary) as host:
        host.cookies.set("guest_session", cookie)
        state = host.get(url).json()["data"]["game"]["state"]
        assert state["turn"] == 1 and state["players"][0]["score"] == -10
        assert host.get(ROOMS + "/" + other).status_code == 404
        assert host.get(ROOMS).json()["data"] == []


@pytest.mark.parametrize("committed", [False, True])
def test_d1_lost_response_is_not_replayed(engine, game_binary, monkeypatch, committed):
    path = Path(os.environ["GAME_SQLITE_PATH"])
    submissions = []

    class D1(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = self.rfile.read(int(self.headers["Content-Length"]))
            batch = self.path == "/batch"
            target = ("http://d1.internal/batch" if batch else
                      "https://api.cloudflare.com/client/v4/accounts/account/d1/database/database/raw")
            request = httpx.Request("POST", target, content=payload, headers=dict(self.headers))
            if batch and json.loads(payload).get("individual"):
                submissions.append(payload)
                if committed:
                    send_d1(path, request)
                self.send_error(503)
                return
            reply = send_d1(path, request)
            self.send_response(reply.status_code)
            self.end_headers()
            self.wfile.write(reply.content)

    with ThreadingHTTPServer(("127.0.0.1", 0), D1) as db:
        thread = Thread(target=db.serve_forever, daemon=True)
        thread.start()
        for key, value in dict(DB_BACKEND="d1", D1_ACCOUNT_ID="account", DATABASE_ID="database",
                               D1_API_TOKEN="token", LOAD_KEY="test",
                               CF_D1_BASE_URL=f"http://127.0.0.1:{db.server_port}").items():
            monkeypatch.setenv(key, value)
        try:
            with integrated_server(game_binary) as host, httpx.Client(base_url=host.base_url, trust_env=False) as guest:
                url = create_pair(host, guest)
                match = start_pair(host, guest, url)
                body = dict(match_id=match, turn=0, request_id="a", word="사과")
                assert host.post(url + "/words", json=body).status_code == (204 if committed else 500)
                assert host.post(url + "/words", json=body).status_code == (204 if committed else 409)
                assert len(submissions) == 1
        finally:
            db.shutdown()
            thread.join()


def test_game_dictionary_filters_terms_and_preserves_dead_end_score(engine, game_binary):
    with integrated_server(game_binary) as host, httpx.Client(base_url=host.base_url, trust_env=False) as guest:
        url = create_pair(host, guest)
        match = start_pair(host, guest, url)
        for attempt, word in enumerate(("이순신", "기쁨", "마라탕")):
            body = dict(match_id=match, turn=0, request_id=str(attempt), word=word)
            assert host.post(url + "/words", json=body).status_code == 204
            state = host.get(url).json()["data"]["game"]["state"]
            if word == "마라탕":
                assert state["words"] == [word] and state["turn"] == 1
            else:
                assert state["players"][0]["score"] == -5
                assert state["words"] == [] and state["turn"] == 0
