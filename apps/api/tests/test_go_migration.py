"""기존 SQLite에 저장된 객실을 Go로 열고 다시 Python으로 복원한다."""
import json
import os
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from websockets.exceptions import ConnectionClosedError, InvalidStatus
from websockets.sync.client import connect

from domains.word_chain.noun_index import build_index
from main import app

ROOMS = "/api/v1/rooms"
API = Path(__file__).resolve().parents[1]


@pytest.fixture
def game_binary(tmp_path):
    binary = tmp_path / "game"
    index = tmp_path / "nouns.sqlite3"
    env = os.environ.copy()
    env.pop("GOROOT", None)
    subprocess.run(["go", "build", "-o", binary, "."], cwd=API / "game", env=env, check=True)
    build_index(index)
    return binary, index


@contextmanager
def integrated_server(game_binary):
    binary, index = game_binary
    env = os.environ.copy()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    env.update(API_HOST="127.0.0.1", API_PORT=str(port), NOUN_INDEX=str(index))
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


@pytest.mark.skipif(os.getenv("TEST_GAME") != "1", reason="Go 서버는 make test에서 실행")
@pytest.mark.parametrize("engine", ["sqlite"], indirect=True)
def test_python_go_roundtrip(engine, game_binary):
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

            # Go에서 보낸 정책 위반 종료 코드도 외부 소켓에 전달한다.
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
