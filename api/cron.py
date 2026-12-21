"""Vercel-функция /api/cron: ежедневные напоминания (вызывается Vercel Cron)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, Header, HTTPException  # noqa: E402

from bot import reminders  # noqa: E402

app = FastAPI()


# Принимаем любой путь: Vercel может передать функции не оригинальный URL.
@app.get("/{path:path}")
def cron(path: str = "", authorization: str | None = Header(default=None)):
    secret = os.environ.get("CRON_SECRET")
    if secret and authorization != f"Bearer {secret}":
        raise HTTPException(status_code=401)
    return {"sent": reminders.run()}
