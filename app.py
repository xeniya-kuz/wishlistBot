"""Точка входа Vercel (FastAPI): вебхук Telegram и ежедневный крон.

Пути разбираем сами и принимаем любой префикс: Vercel может передать приложению
не оригинальный URL, а переписанный.
"""
import os

from fastapi import FastAPI, Header, HTTPException, Request

from bot import reminders
from bot.handlers import handle_update

app = FastAPI()


@app.get("/{path:path}")
def get_any(path: str, authorization: str | None = Header(default=None)):
    if path.rstrip("/").endswith("cron"):  # Vercel Cron делает GET /api/cron
        secret = os.environ.get("CRON_SECRET")
        if secret and authorization != f"Bearer {secret}":
            raise HTTPException(status_code=401)
        return {"sent": reminders.run()}
    return {"ok": True}


@app.post("/{path:path}")
async def post_any(path: str, request: Request,
                   x_telegram_bot_api_secret_token: str | None = Header(default=None)):
    secret = os.environ.get("WEBHOOK_SECRET")
    if secret and x_telegram_bot_api_secret_token != secret:
        raise HTTPException(status_code=403)
    update = await request.json()
    try:
        handle_update(update)
    except Exception as exc:  # всегда отвечаем 200, иначе Telegram будет слать апдейт повторно
        print(f"update failed: {exc!r}")
    return {"ok": True}
