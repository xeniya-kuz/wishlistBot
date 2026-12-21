"""Проверка HTTP-слоя: секреты и независимость от переданного пути."""
import pytest
from fastapi.testclient import TestClient

from bot import db, tg


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 't.db'}")
    monkeypatch.setenv("WEBHOOK_SECRET", "s3")
    monkeypatch.setenv("CRON_SECRET", "c3")
    monkeypatch.setattr(db, "_initialized", False)
    monkeypatch.setattr(tg, "call", lambda method, **p: {"ok": True})


@pytest.mark.parametrize("path", ["/api/webhook", "/", "/api/index"])
def test_webhook_any_path(path):
    from app import app
    c = TestClient(app)
    assert c.post(path, json={}).status_code == 403
    ok = c.post(path, json={"update_id": 1}, headers={"X-Telegram-Bot-Api-Secret-Token": "s3"})
    assert ok.status_code == 200


@pytest.mark.parametrize("path", ["/api/cron", "/cron"])
def test_cron(path):
    from app import app
    c = TestClient(app)
    assert c.get(path).status_code == 401
    r = c.get(path, headers={"Authorization": "Bearer c3"})
    assert r.status_code == 200 and r.json() == {"sent": 0}


def test_health_does_not_run_cron():
    from app import app
    assert TestClient(app).get("/").json() == {"ok": True}
