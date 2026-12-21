"""Локальный запуск для тестов: бот опрашивает Telegram (long polling), данные в local.db.

Нужен .env с BOT_TOKEN. Запуск:  python run_local.py
"""
import time

from bot import tg
from bot.env import load_env
from bot.handlers import handle_update

if __name__ == "__main__":
    load_env()
    tg.call("deleteWebhook")  # polling и вебхук одновременно не работают
    print("Бот запущен, Ctrl+C для остановки")
    offset = None
    while True:
        try:
            updates = tg.call("getUpdates", offset=offset, timeout=25)
        except Exception as exc:
            print("getUpdates:", exc)
            time.sleep(3)
            continue
        for upd in updates:
            offset = upd["update_id"] + 1
            try:
                handle_update(upd)
            except Exception as exc:
                print("Ошибка обработки:", repr(exc))
