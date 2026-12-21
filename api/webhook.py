"""Vercel-функция /api/webhook: принимает апдейты от Telegram."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, Header, HTTPException, Request  # noqa: E402

from bot.handlers import handle_update  # noqa: E402

app = FastAPI()


# Принимаем любой путь: Vercel может передать функции не оригинальный URL.
@app.get("/{path:path}")
def health(path: str = ""):
    return {"ok": True, "service": "webhook"}


@app.post("/{path:path}")
async def webhook(path: str, request: Request,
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
