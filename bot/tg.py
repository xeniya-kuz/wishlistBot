"""Минимальный клиент Telegram Bot API."""
import os

import httpx


def call(method: str, **params):
    token = os.environ["BOT_TOKEN"]
    r = httpx.post(f"https://api.telegram.org/bot{token}/{method}", json=params, timeout=15)
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method}: {data.get('description')}")
    return data["result"]


def send(chat_id: int, text: str, keyboard: list | None = None, **extra):
    if keyboard:
        extra["reply_markup"] = {"inline_keyboard": keyboard}
    return call("sendMessage", chat_id=chat_id, text=text, disable_web_page_preview=True, **extra)


def send_photo(chat_id: int, photo: str, caption: str, keyboard: list | None = None):
    extra = {}
    if keyboard:
        extra["reply_markup"] = {"inline_keyboard": keyboard}
    return call("sendPhoto", chat_id=chat_id, photo=photo, caption=caption[:1024], **extra)


def answer_callback(callback_id: str, text: str = ""):
    try:
        call("answerCallbackQuery", callback_query_id=callback_id, text=text)
    except Exception:
        pass  # устаревший callback не должен ронять обработку


def bot_username() -> str:
    name = os.environ.get("BOT_USERNAME")
    return name or call("getMe")["username"]
