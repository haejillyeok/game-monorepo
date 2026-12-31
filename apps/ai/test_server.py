import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from server import create_app


def test_only_inference(monkeypatch):
    infer = Mock(return_value="사과")
    monkeypatch.setitem(sys.modules, "test_model", SimpleNamespace(generate=infer))
    monkeypatch.setenv("AI_MODEL", "test_model:generate")

    with TestClient(create_app()) as client:
        for path in ("/docs", "/openapi.json", "/api/v1/users", "/api/v1/rooms"):
            assert client.get(path).status_code == 404
        assert client.post("/infer", json={"prompt": "과일", "room_id": "abc"}).status_code == 422
        response = client.post("/infer", json={"prompt": "과일"})
        assert response.json() == {"text": "사과"}
        infer.assert_called_once_with("과일")
        assert not response.cookies


def test_missing_model(monkeypatch):
    monkeypatch.delenv("AI_MODEL", raising=False)
    with pytest.raises(RuntimeError, match="AI_MODEL"):
        create_app()


def test_busy_model_rejects_overlapping_requests(monkeypatch):
    started, release = Event(), Event()

    def generate(prompt):
        started.set()
        assert release.wait(5)
        return "사과"

    monkeypatch.setitem(sys.modules, "test_model", SimpleNamespace(generate=generate))
    monkeypatch.setenv("AI_MODEL", "test_model:generate")
    with TestClient(create_app()) as client, ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(client.post, "/infer", json={"prompt": "과일"})
        try:
            assert started.wait(5)
            assert client.post("/infer", json={"prompt": "동물"}).status_code == 503
        finally:
            release.set()
        assert first.result().json() == {"text": "사과"}
        assert client.post("/infer", json={"prompt": "과일"}).status_code == 200
