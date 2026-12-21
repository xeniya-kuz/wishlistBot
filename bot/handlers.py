"""Вся логика бота: обработка апдейтов от Telegram."""
import re
import secrets
from datetime import date

from . import tg
from .db import Conn, connect

URL_RE = re.compile(r"https?://\S+")
MAX_LIST = 50

HELP = """Это вишлист для двоих 🎁

Просто пришли мне то, что хочешь получить в подарок: текст, ссылку или фото (с подписью). Я добавлю это в твой список.

Команды:
/my — мой вишлист
/gifts — вишлист партнёра
/idea — случайная идея подарка
/invite — пригласить партнёра
/birthday 25.03 — мой день рождения
/anniversary 14.02 — ваша годовщина
/dates — ближайшие даты
/unpair — разорвать пару
/cancel — отменить ввод

Секрет: партнёр может отметить «Беру это», а ты этой отметки не увидишь 🤫"""


# ---------- вспомогательное ----------

def get_user(db: Conn, tg_id: int, name: str = "") -> dict:
    user = db.one("SELECT * FROM users WHERE tg_id = ?", (tg_id,))
    if user is None:
        db.execute("INSERT INTO users (tg_id, name) VALUES (?, ?)", (tg_id, name))
        user = db.one("SELECT * FROM users WHERE tg_id = ?", (tg_id,))
    elif name and user["name"] != name:
        db.execute("UPDATE users SET name = ? WHERE tg_id = ?", (name, tg_id))
        user["name"] = name
    return user


def set_state(db: Conn, tg_id: int, state: str | None) -> None:
    db.execute("UPDATE users SET state = ? WHERE tg_id = ?", (state, tg_id))


def parse_date(text: str) -> tuple[int, int] | None:
    m = re.match(r"^\s*(\d{1,2})[./-](\d{1,2})(?:[./-]\d{2,4})?\s*$", text or "")
    if not m:
        return None
    day, month = int(m.group(1)), int(m.group(2))
    try:
        date(2000, month, day)  # 2000 — високосный, 29.02 допустимо
    except ValueError:
        return None
    return day, month


def stars(n: int) -> str:
    return "⭐" * max(1, min(3, n or 2))


def item_line(i: dict, n: int, mark: str = "") -> str:
    parts = [f"{n}. {stars(i['priority'])} {i['title']}"]
    if i["price"]:
        parts.append(f"— {i['price']}")
    extra = ("📷" if i["photo_id"] else "") + ("🔗" if i["url"] else "")
    if extra:
        parts.append(extra)
    if mark:
        parts.append(mark)
    return " ".join(parts)


def list_keyboard(items: list[dict]) -> list:
    buttons = [{"text": str(n), "callback_data": f"v:{i['id']}"} for n, i in enumerate(items, 1)]
    return [buttons[k:k + 5] for k in range(0, len(buttons), 5)]


def card(item: dict, viewer_id: int) -> tuple[str, list]:
    lines = [f"🎁 {item['title']}"]
    if item["price"]:
        lines.append(f"💰 {item['price']}")
    lines.append(f"{stars(item['priority'])} приоритет")
    if item["url"]:
        lines.append(f"🔗 {item['url']}")
    if item["owner_id"] == viewer_id:  # владелец: без отметок «беру»
        kb = [
            [{"text": "⭐", "callback_data": f"p:{item['id']}:1"},
             {"text": "⭐⭐", "callback_data": f"p:{item['id']}:2"},
             {"text": "⭐⭐⭐", "callback_data": f"p:{item['id']}:3"}],
            [{"text": "💰 Цена", "callback_data": f"e:price:{item['id']}"},
             {"text": "✏️ Название", "callback_data": f"e:title:{item['id']}"}],
            [{"text": "🗑 Удалить", "callback_data": f"d:{item['id']}"},
             {"text": "⬅️ К списку", "callback_data": "m"}],
        ]
    else:
        mine = item["claimed_by"] == viewer_id
        if mine:
            lines.append("\n✅ Ты отметил(а), что берёшь это (владелец не видит)")
        kb = [
            [{"text": "↩️ Передумал(а)" if mine else "🎁 Беру это", "callback_data": f"c:{item['id']}"}],
            [{"text": "⬅️ К списку", "callback_data": "g"}],
        ]
    return "\n".join(lines), kb


def send_card(chat_id: int, item: dict, viewer_id: int) -> None:
    text, kb = card(item, viewer_id)
    if item["photo_id"]:
        tg.send_photo(chat_id, item["photo_id"], text, kb)
    else:
        tg.send(chat_id, text, kb)


def edit_card(msg: dict, item: dict, viewer_id: int) -> None:
    text, kb = card(item, viewer_id)
    key, method = ("caption", "editMessageCaption") if "photo" in msg else ("text", "editMessageText")
    try:
        tg.call(method, chat_id=msg["chat"]["id"], message_id=msg["message_id"],
                reply_markup={"inline_keyboard": kb}, **{key: text})
    except RuntimeError:
        pass  # «message is not modified» и подобное


def get_item(db: Conn, item_id: int) -> dict | None:
    return db.one("SELECT * FROM items WHERE id = ?", (item_id,))


def sorted_items(db: Conn, owner_id: int) -> list[dict]:
    return db.all("SELECT * FROM items WHERE owner_id = ? ORDER BY priority DESC, id", (owner_id,))


def partner_of(db: Conn, user: dict) -> dict | None:
    if not user["partner_id"]:
        return None
    return db.one("SELECT * FROM users WHERE tg_id = ?", (user["partner_id"],))


# ---------- списки ----------

def show_my(db: Conn, user: dict, chat_id: int) -> None:
    items = sorted_items(db, user["tg_id"])
    if not items:
        tg.send(chat_id, "Твой вишлист пока пуст. Пришли мне текст, ссылку или фото — и я добавлю это 🎁")
        return
    shown = items[:MAX_LIST]
    text = f"Твой вишлист ({len(items)}):\n\n" + "\n".join(item_line(i, n) for n, i in enumerate(shown, 1))
    tg.send(chat_id, text + "\n\nНажми на номер, чтобы открыть, изменить или удалить.", list_keyboard(shown))


def show_gifts(db: Conn, user: dict, chat_id: int) -> None:
    partner = partner_of(db, user)
    if not partner:
        tg.send(chat_id, "Ты пока не в паре. Отправь /invite, чтобы пригласить партнёра.")
        return
    items = sorted_items(db, partner["tg_id"])
    if not items:
        tg.send(chat_id, f"У {partner['name'] or 'партнёра'} пока пусто 🤷")
        return
    shown = items[:MAX_LIST]
    lines = [item_line(i, n, "✅ беру" if i["claimed_by"] == user["tg_id"] else "")
             for n, i in enumerate(shown, 1)]
    text = f"Вишлист: {partner['name'] or 'партнёр'} ({len(items)}):\n\n" + "\n".join(lines)
    tg.send(chat_id, text + "\n\nНажми на номер, чтобы открыть или отметить «Беру это».", list_keyboard(shown))


def show_idea(db: Conn, user: dict, chat_id: int) -> None:
    partner = partner_of(db, user)
    if not partner:
        tg.send(chat_id, "Ты пока не в паре. Отправь /invite, чтобы пригласить партнёра.")
        return
    item = db.one("SELECT * FROM items WHERE owner_id = ? AND claimed_by IS NULL ORDER BY RANDOM() LIMIT 1",
                  (partner["tg_id"],))
    if not item:
        tg.send(chat_id, "Свободных идей нет: список пуст или вы всё уже разобрали 🙂")
        return
    text, kb = card(item, user["tg_id"])
    kb.insert(0, [{"text": "🎲 Другая идея", "callback_data": "r"}])
    if item["photo_id"]:
        tg.send_photo(chat_id, item["photo_id"], text, kb)
    else:
        tg.send(chat_id, text, kb)


# ---------- пара ----------

def do_invite(db: Conn, user: dict, chat_id: int) -> None:
    if user["partner_id"]:
        tg.send(chat_id, "Ты уже в паре. Чтобы создать новую, сначала /unpair.")
        return
    code = secrets.token_urlsafe(6)
    db.execute("UPDATE users SET invite_code = ? WHERE tg_id = ?", (code, user["tg_id"]))
    link = f"https://t.me/{tg.bot_username()}?start={code}"
    tg.send(chat_id, f"Отправь партнёру эту ссылку:\n{link}\n\nИли пусть он напишет мне: /join {code}")


def do_join(db: Conn, user: dict, chat_id: int, code: str) -> None:
    code = code.strip()
    inviter = db.one("SELECT * FROM users WHERE invite_code = ?", (code,)) if code else None
    if not inviter:
        tg.send(chat_id, "Код не найден или уже использован. Попроси партнёра выполнить /invite заново.")
    elif inviter["tg_id"] == user["tg_id"]:
        tg.send(chat_id, "Это твой собственный код 🙂 Отправь его партнёру.")
    elif user["partner_id"] or inviter["partner_id"]:
        tg.send(chat_id, "Кто-то из вас уже в паре. Сначала нужно сделать /unpair.")
    else:
        db.execute("UPDATE users SET partner_id = ? WHERE tg_id = ?", (inviter["tg_id"], user["tg_id"]))
        db.execute("UPDATE users SET partner_id = ?, invite_code = NULL WHERE tg_id = ?",
                   (user["tg_id"], inviter["tg_id"]))
        tg.send(chat_id, f"Готово! Вы в паре с {inviter['name'] or 'партнёром'} 💞\n/gifts — его/её вишлист, /my — твой.")
        tg.send(inviter["tg_id"], f"{user['name'] or 'Партнёр'} присоединился(ась) к вам 💞\n/gifts — вишлист партнёра.")


def do_unpair(db: Conn, user: dict, chat_id: int) -> None:
    partner = partner_of(db, user)
    if not partner:
        tg.send(chat_id, "Ты и так не в паре.")
        return
    me, other = user["tg_id"], partner["tg_id"]
    db.execute("UPDATE users SET partner_id = NULL WHERE tg_id IN (?, ?)", (me, other))
    db.execute("UPDATE items SET claimed_by = NULL WHERE claimed_by IN (?, ?)", (me, other))
    db.execute("DELETE FROM events WHERE owner_id IN (?, ?) AND kind = 'anniversary'", (me, other))
    tg.send(chat_id, "Пара разорвана. Отметки «беру» сброшены.")
    tg.send(other, f"{user['name'] or 'Партнёр'} разорвал(а) пару.")


# ---------- даты ----------

KIND_NAMES = {"birthday": "🎂 День рождения", "anniversary": "💍 Годовщина"}


def set_event(db: Conn, user: dict, chat_id: int, kind: str, arg: str) -> None:
    parsed = parse_date(arg)
    if not parsed:
        example = "/birthday 25.03" if kind == "birthday" else "/anniversary 14.02"
        tg.send(chat_id, f"Напиши дату в формате ДД.ММ, например: {example}")
        return
    day, month = parsed
    owners = [user["tg_id"]]
    if kind == "anniversary":
        if not user["partner_id"]:
            tg.send(chat_id, "Годовщина общая, поэтому сначала нужно быть в паре: /invite")
            return
        owners.append(user["partner_id"])
    for owner in owners:
        db.execute("DELETE FROM events WHERE owner_id = ? AND kind = ?", (owner, kind))
        db.execute("INSERT INTO events (owner_id, kind, day, month) VALUES (?, ?, ?, ?)",
                   (owner, kind, day, month))
    tg.send(chat_id, f"Запомнил: {KIND_NAMES[kind]} — {day:02d}.{month:02d} ✅\n"
                     "Напомню за 14 дней, за 3 дня и в сам день, и подкину идеи из вишлиста.")


def show_dates(db: Conn, user: dict, chat_id: int) -> None:
    ids = [user["tg_id"]] + ([user["partner_id"]] if user["partner_id"] else [])
    marks = ",".join("?" * len(ids))
    rows = db.all(f"SELECT * FROM events WHERE owner_id IN ({marks}) ORDER BY month, day", ids)
    if not rows:
        tg.send(chat_id, "Дат пока нет. Добавь: /birthday 25.03 или /anniversary 14.02")
        return
    seen, lines = set(), []
    for r in rows:
        who = "моё" if r["owner_id"] == user["tg_id"] else "партнёра"
        if r["kind"] == "anniversary":
            if "a" in seen:
                continue
            seen.add("a")
            who = "общая"
        lines.append(f"{KIND_NAMES[r['kind']]} ({who}): {r['day']:02d}.{r['month']:02d}")
    tg.send(chat_id, "\n".join(lines))


# ---------- сообщения ----------

def add_item(db: Conn, user: dict, chat_id: int, msg: dict) -> None:
    text = (msg.get("text") or msg.get("caption") or "").strip()
    photo_id = msg["photo"][-1]["file_id"] if msg.get("photo") else None
    if not text and not photo_id:
        tg.send(chat_id, "Пришли текст, ссылку или фото (лучше с подписью) 🙂")
        return
    url_match = URL_RE.search(text)
    url = url_match.group(0) if url_match else None
    title = URL_RE.sub("", text).strip(" \n-–—:") if url else text
    title = title.splitlines()[0] if title else ""
    if not title:
        title = re.sub(r"^https?://(www\.)?", "", url).split("/")[0] if url else "Подарок с фото"
    item_id = db.insert(
        "INSERT INTO items (owner_id, title, url, photo_id, created_at) VALUES (?, ?, ?, ?, ?)",
        (user["tg_id"], title[:200], url, photo_id, date.today().isoformat()),
    )
    tg.send(chat_id, "Добавлено в вишлист ✅")
    send_card(chat_id, get_item(db, item_id), user["tg_id"])


def on_message(db: Conn, msg: dict) -> None:
    if msg["chat"]["type"] != "private":
        return
    chat_id = msg["chat"]["id"]
    user = get_user(db, msg["from"]["id"], msg["from"].get("first_name", ""))
    text = msg.get("text") or ""

    if text.startswith("/"):
        head, _, arg = text.partition(" ")
        cmd = head.split("@")[0].lower()
        if cmd != "/cancel":
            set_state(db, user["tg_id"], None)
        if cmd == "/start":
            if arg.strip():
                do_join(db, user, chat_id, arg)
            else:
                tg.send(chat_id, f"Привет, {user['name'] or 'друг'}! 👋\n\n{HELP}")
        elif cmd == "/help":
            tg.send(chat_id, HELP)
        elif cmd == "/my":
            show_my(db, user, chat_id)
        elif cmd == "/gifts":
            show_gifts(db, user, chat_id)
        elif cmd == "/idea":
            show_idea(db, user, chat_id)
        elif cmd == "/invite":
            do_invite(db, user, chat_id)
        elif cmd == "/join":
            do_join(db, user, chat_id, arg)
        elif cmd == "/unpair":
            do_unpair(db, user, chat_id)
        elif cmd == "/birthday":
            set_event(db, user, chat_id, "birthday", arg)
        elif cmd == "/anniversary":
            set_event(db, user, chat_id, "anniversary", arg)
        elif cmd == "/dates":
            show_dates(db, user, chat_id)
        elif cmd == "/cancel":
            set_state(db, user["tg_id"], None)
            tg.send(chat_id, "Отменено.")
        else:
            tg.send(chat_id, "Не знаю такой команды. Список: /help")
        return

    state = user["state"] or ""
    if state.startswith("edit:") and text:
        _, field, item_id = state.split(":")
        item = get_item(db, int(item_id))
        set_state(db, user["tg_id"], None)
        if item and item["owner_id"] == user["tg_id"]:
            col = "price" if field == "price" else "title"
            db.execute(f"UPDATE items SET {col} = ? WHERE id = ?", (text[:200], item["id"]))
            send_card(chat_id, get_item(db, item["id"]), user["tg_id"])
        return

    add_item(db, user, chat_id, msg)


# ---------- нажатия на кнопки ----------

def on_callback(db: Conn, cb: dict) -> None:
    msg = cb.get("message")
    if not msg:
        return
    chat_id = msg["chat"]["id"]
    uid = cb["from"]["id"]
    user = get_user(db, uid, cb["from"].get("first_name", ""))
    parts = cb["data"].split(":")
    action = parts[0]
    answer = ""

    def item_for(idx: int, owner_only: bool = False, partner_only: bool = False):
        item = get_item(db, int(parts[idx]))
        if not item:
            return None
        if owner_only and item["owner_id"] != uid:
            return None
        if partner_only and item["owner_id"] != user["partner_id"]:
            return None
        if not owner_only and not partner_only and item["owner_id"] not in (uid, user["partner_id"]):
            return None
        return item

    if action == "m":
        show_my(db, user, chat_id)
    elif action == "g":
        show_gifts(db, user, chat_id)
    elif action == "r":
        show_idea(db, user, chat_id)
    elif action == "v":
        item = item_for(1)
        if item:
            send_card(chat_id, item, uid)
    elif action == "p":
        item = item_for(1, owner_only=True)
        if item:
            db.execute("UPDATE items SET priority = ? WHERE id = ?", (int(parts[2]), item["id"]))
            edit_card(msg, get_item(db, item["id"]), uid)
            answer = "Приоритет обновлён"
    elif action == "e":
        item = item_for(2, owner_only=True)
        if item:
            set_state(db, uid, f"edit:{parts[1]}:{item['id']}")
            tg.send(chat_id, "Напиши цену (например, 3000 ₽):" if parts[1] == "price"
                    else "Напиши новое название:")
    elif action == "d":
        item = item_for(1, owner_only=True)
        if item:
            tg.send(chat_id, f"Удалить «{item['title']}»?",
                    [[{"text": "✅ Да, удалить", "callback_data": f"dd:{item['id']}"},
                      {"text": "Отмена", "callback_data": "x"}]])
    elif action == "dd":
        item = item_for(1, owner_only=True)
        if item:
            db.execute("DELETE FROM items WHERE id = ?", (item["id"],))
            answer = "Удалено"
            try:
                tg.call("deleteMessage", chat_id=chat_id, message_id=msg["message_id"])
            except RuntimeError:
                pass
    elif action == "x":
        try:
            tg.call("deleteMessage", chat_id=chat_id, message_id=msg["message_id"])
        except RuntimeError:
            pass
    elif action == "c":
        item = item_for(1, partner_only=True)
        if item:
            new = None if item["claimed_by"] == uid else uid
            db.execute("UPDATE items SET claimed_by = ? WHERE id = ?", (new, item["id"]))
            edit_card(msg, get_item(db, item["id"]), uid)
            answer = "Отмечено 🎁" if new else "Отметка снята"

    tg.answer_callback(cb["id"], answer)


def handle_update(update: dict) -> None:
    with connect() as db:
        if "message" in update:
            on_message(db, update["message"])
        elif "callback_query" in update:
            on_callback(db, update["callback_query"])
