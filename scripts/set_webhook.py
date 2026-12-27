"""Подключает бота к задеплоенному адресу и регистрирует список команд.

Использование:  python scripts/set_webhook.py https://your-project.vercel.app
Нужны BOT_TOKEN и WEBHOOK_SECRET (из .env или переменных окружения).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bot import tg  # noqa: E402
from bot.env import load_env  # noqa: E402

COMMANDS = [
    ("my", "Мой вишлист"),
    ("gifts", "Вишлист партнёра"),
    ("idea", "Случайная идея подарка"),
    ("invite", "Пригласить партнёра"),
    ("share", "Ссылка на мой вишлист для друзей"),
    ("friends", "Вишлисты друзей"),
    ("birthday", "Мой день рождения (ДД.ММ)"),
    ("anniversary", "Годовщина (ДД.ММ)"),
    ("dates", "Ближайшие даты"),
    ("shopping", "Список покупок"),
    ("buy", "Добавить в покупки"),
    ("help", "Помощь"),
]

if __name__ == "__main__":
    load_env()
    if len(sys.argv) != 2:
        sys.exit("Укажи адрес: python scripts/set_webhook.py https://your-project.vercel.app")
    url = sys.argv[1].rstrip("/") + "/api/webhook"
    tg.call("setWebhook", url=url, secret_token=os.environ["WEBHOOK_SECRET"],
            allowed_updates=["message", "callback_query"])
    tg.call("setMyCommands", commands=[{"command": c, "description": d} for c, d in COMMANDS])
    print("Вебхук установлен:", url)
