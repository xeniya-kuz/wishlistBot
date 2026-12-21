"""Ежедневные напоминания о датах (вызывается кроном Vercel)."""
import os
from datetime import date, datetime, timedelta, timezone

from . import tg
from .db import connect

REMIND_DAYS = (14, 3, 0)


def today_local() -> date:
    offset = float(os.environ.get("TZ_OFFSET_HOURS", "9"))  # по умолчанию Токио (UTC+9)
    return (datetime.now(timezone.utc) + timedelta(hours=offset)).date()


def days_until(day: int, month: int, today: date) -> int:
    for year in (today.year, today.year + 1):
        try:
            target = date(year, month, day)
        except ValueError:  # 29.02 в невисокосный год -> 01.03
            target = date(year, 3, 1)
        if target >= today:
            return (target - today).days
    return 9999


def run(today: date | None = None) -> int:
    """Отправляет напоминания, возвращает число отправленных сообщений."""
    today = today or today_local()
    sent = 0
    with connect() as db:
        for ev in db.all("SELECT * FROM events"):
            left = days_until(ev["day"], ev["month"], today)
            if left not in REMIND_DAYS:
                continue
            owner = db.one("SELECT * FROM users WHERE tg_id = ?", (ev["owner_id"],))
            if not owner or not owner["partner_id"]:
                continue
            partner = db.one("SELECT * FROM users WHERE tg_id = ?", (owner["partner_id"],))
            if not partner:
                continue

            if ev["kind"] == "birthday":  # напоминаем партнёру, подарок — для именинника
                recipient, gift_for = partner, owner
                what = "день рождения" if left else "день рождения!"
                subject = f"У {owner['name'] or 'партнёра'} {what}"
            else:  # годовщина: напоминаем владельцу строки, подарок — для партнёра
                recipient, gift_for = owner, partner
                subject = "Годовщина" if left else "Сегодня ваша годовщина!"

            when = "сегодня" if left == 0 else f"через {left} дн."
            head = f"🔔 {subject}" + ("" if left == 0 else f" — {when}")
            ideas = db.all(
                "SELECT title, price FROM items WHERE owner_id = ? AND claimed_by IS NULL "
                "ORDER BY priority DESC, id LIMIT 3", (gift_for["tg_id"],))
            if ideas:
                head += "\n\nИдеи подарка из вишлиста:\n" + "\n".join(
                    f"• {i['title']}" + (f" — {i['price']}" if i["price"] else "") for i in ideas)
                head += "\n\n/gifts — открыть весь список"
            try:
                tg.send(recipient["tg_id"], head)
                sent += 1
            except RuntimeError:
                pass  # пользователь мог заблокировать бота
    return sent
