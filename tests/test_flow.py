"""Сквозной тест с подменой Telegram: запуск `python -m pytest -q`."""
from datetime import date

import pytest

from bot import db, handlers, reminders, tg

A, B = 111, 222  # два пользователя
sent: list[dict] = []


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 't.db'}")
    monkeypatch.setenv("BOT_USERNAME", "test_bot")
    monkeypatch.setattr(db, "_initialized", False)
    sent.clear()

    def fake_call(method, **params):
        sent.append({"method": method, **params})
        return {"ok": True}

    monkeypatch.setattr(tg, "call", fake_call)


_uid = [0]


def say(uid, text=None, **extra):
    _uid[0] += 1
    msg = {"message_id": _uid[0], "chat": {"id": uid, "type": "private"},
           "from": {"id": uid, "first_name": "Она" if uid == A else "Он"}, **extra}
    if text is not None:
        msg["text"] = text
    handlers.handle_update({"message": msg})


def press(uid, data, photo=False):
    msg = {"message_id": 1, "chat": {"id": uid, "type": "private"}}
    if photo:
        msg["photo"] = [{}]
    handlers.handle_update({"callback_query": {"id": "cb", "data": data, "message": msg,
                                               "from": {"id": uid, "first_name": "x"}}})


def texts(to):
    return [s.get("text") or s.get("caption") or "" for s in sent if s.get("chat_id") == to]


def pair():
    say(A, "/invite")
    code = texts(A)[-1].split("start=")[1].split()[0]
    say(B, f"/start {code}")


def test_pairing_and_lists():
    pair()
    assert any("присоединился" in t for t in texts(A))
    say(A, "Книга https://shop.example/book 500")
    assert any("Добавлено" in t for t in texts(A))
    say(B, "/gifts")
    assert any("Книга" in t for t in texts(B))


def test_secret_claim_hidden_from_owner():
    pair()
    say(A, "Часы")
    press(B, "c:1")
    say(B, "/gifts")
    assert any("✅ беру" in t for t in texts(B))
    sent.clear()
    say(A, "/my")
    press(A, "v:1")
    assert not any("беру" in t.lower() for t in texts(A))


def test_owner_edit_flow_and_guard():
    pair()
    say(A, "Часы")
    press(A, "e:price:1")
    say(A, "3000 ₽")
    say(A, "/my")
    assert any("3000 ₽" in t for t in texts(A))
    press(B, "d:1")   # чужой не может удалить
    press(B, "dd:1")
    say(A, "/my")
    assert any("Часы" in t for t in texts(A)[-1:])
    press(A, "dd:1")
    say(A, "/my")
    assert any("пуст" in t for t in texts(A)[-1:])


def test_photo_and_idea():
    pair()
    say(A, None, photo=[{"file_id": "small"}, {"file_id": "big"}], caption="Сумка")
    assert any(s["method"] == "sendPhoto" and s["photo"] == "big" for s in sent)
    sent.clear()
    say(B, "/idea")
    assert any("Сумка" in t for t in texts(B))


def test_reminders():
    pair()
    say(A, "Часы")
    say(A, "/birthday 25.03")
    assert any("Запомнил" in t for t in texts(A))
    sent.clear()
    assert reminders.run(date(2027, 3, 11)) == 1      # за 14 дней
    assert any("Часы" in t and "14" in t for t in texts(B))
    sent.clear()
    assert reminders.run(date(2027, 3, 12)) == 0      # не «круглый» день
    say(B, "/anniversary 14.02")
    sent.clear()
    assert reminders.run(date(2027, 2, 14)) == 2      # оба получают в сам день


def test_bad_date_and_unpair():
    say(A, "/birthday 31.02")
    assert any("формате" in t for t in texts(A))
    pair()
    say(A, "/unpair")
    say(B, "/gifts")
    assert any("не в паре" in t for t in texts(B))
