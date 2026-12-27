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


# ---------- друзья по ссылке /share ----------

F1, F2 = 333, 444  # два друга


def say_as(uid, name, text):
    _uid[0] += 1
    handlers.handle_update({"message": {"message_id": _uid[0], "chat": {"id": uid, "type": "private"},
                                        "from": {"id": uid, "first_name": name}, "text": text}})


def share_code():
    say(A, "/share")
    return texts(A)[-1].split("start=list_")[1].split()[0]


def test_friend_joins_and_reserves_anonymously():
    say(A, "Часы")
    code = share_code()
    say_as(F1, "Маша", f"/start list_{code}")
    assert any("Часы" in t for t in texts(F1))           # друг видит список
    assert any("Маша" in t and "открыл" in t for t in texts(A))  # владельца уведомили о подключении
    say_as(F2, "Петя", f"/start list_{code}")
    press(F1, "c:1")                                       # Маша бронирует
    sent.clear()
    say_as(F2, "Петя", "/friends")
    press(F2, "g:%d" % A)
    assert any("🔒 занято" in t for t in texts(F2))         # другой друг видит «занято»
    assert not any("Маша" in t for t in texts(F2))         # ...без имени
    press(F2, "c:1")                                       # Петя не может перебить бронь
    assert any(s.get("method") == "answerCallbackQuery" and s.get("text") == "Уже занято 🔒" for s in sent)
    sent.clear()
    say(A, "/my")
    press(A, "v:1")
    assert not any("занято" in t or "беру" in t.lower() or "Маша" in t for t in texts(A))  # владелец не видит
    press(F1, "c:1")                                       # Маша снимает бронь
    press(F2, "c:1")                                       # теперь Петя может
    with db.connect() as c:
        assert c.one("SELECT claimed_by FROM items WHERE id = 1")["claimed_by"] == F2


def test_friend_cannot_see_without_link_and_cannot_edit():
    say(A, "Часы")
    say_as(F1, "Маша", "/start list_wrongcode")
    assert any("недействительна" in t for t in texts(F1))
    press(F1, "v:1")                                       # без доступа карточка не открывается
    press(F1, "c:1")
    press(F1, "dd:1")                                      # и тем более не удаляется
    with db.connect() as c:
        row = c.one("SELECT claimed_by FROM items WHERE id = 1")
    assert row is not None and row["claimed_by"] is None


def test_share_reset_revokes_friends_and_releases_claims():
    say(A, "Часы")
    code = share_code()
    say_as(F1, "Маша", f"/start list_{code}")
    press(F1, "c:1")
    press(A, "sr")
    with db.connect() as c:
        assert c.one("SELECT claimed_by FROM items WHERE id = 1")["claimed_by"] is None
        assert c.one("SELECT * FROM follows") is None
    say_as(F1, "Маша", f"/start list_{code}")              # старая ссылка больше не работает
    assert any("недействительна" in t for t in texts(F1)[-1:])
    assert share_code() != code


def test_unfollow_releases_only_own_claims_and_unpair_keeps_friend_claims():
    say(A, "Часы")
    code = share_code()
    say_as(F1, "Маша", f"/start list_{code}")
    press(F1, "c:1")
    pair()
    say(B, "/unpair")                                      # разрыв пары не снимает бронь друга
    with db.connect() as c:
        assert c.one("SELECT claimed_by FROM items WHERE id = 1")["claimed_by"] == F1
    press(F1, f"uf:{A}")
    with db.connect() as c:
        assert c.one("SELECT claimed_by FROM items WHERE id = 1")["claimed_by"] is None
        assert c.one("SELECT * FROM follows") is None


# ---------- покупки ----------

def purchases():
    with db.connect() as c:
        return [(r["title"], r["done"]) for r in c.all("SELECT * FROM purchases ORDER BY id")]


def test_shopping_is_shared_in_pair_and_separate_from_wishlist():
    pair()
    say(A, "/buy\nСапоги\nКастрюля")
    assert purchases() == [("Сапоги", 0), ("Кастрюля", 0)]
    press(B, "bt:2")                                       # партнёр отмечает купленное
    assert purchases()[1] == ("Кастрюля", 1)
    sent.clear()
    say(B, "/gifts")
    say(B, "/idea")
    assert not any("Сапоги" in t or "Кастрюля" in t for t in texts(B))
    press(A, "bc")
    assert purchases() == [("Сапоги", 0)]


def test_shopping_add_by_button_then_back_to_wishlist():
    press(A, "ba")
    say(A, None, photo=[{"file_id": "p"}])                 # без подписи: переспросить
    say(A, "Чайник")
    say(A, "Часы")                                         # следующее сообщение снова подарок
    assert purchases() == [("Чайник", 0)]
    with db.connect() as c:
        assert [r["title"] for r in c.all("SELECT title FROM items")] == ["Часы"]


def test_shopping_hidden_from_strangers():
    say(A, "/buy Сапоги")
    code = share_code()
    say_as(F1, "Маша", f"/start list_{code}")
    say_as(F1, "Маша", "/shopping")
    press(F1, "bt:1")
    press(F1, "bc")
    assert not any("Сапоги" in str(s) for s in sent if s.get("chat_id") == F1)
    assert purchases() == [("Сапоги", 0)]
