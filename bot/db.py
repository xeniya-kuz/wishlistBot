"""Тонкий слой над БД: Postgres (Neon и т.п.) на Vercel, SQLite локально.

SQL пишем с плейсхолдерами `?`, для Postgres они автоматически меняются на `%s`.
"""
import os
import sqlite3
from contextlib import contextmanager

_initialized = False


def _url() -> str:
    return os.environ.get("DATABASE_URL", "").strip()


def is_postgres() -> bool:
    return _url().startswith(("postgres://", "postgresql://"))


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    tg_id       BIGINT PRIMARY KEY,
    name        TEXT NOT NULL DEFAULT '',
    partner_id  BIGINT,
    state       TEXT,
    invite_code TEXT
);
CREATE TABLE IF NOT EXISTS items (
    id         {pk},
    owner_id   BIGINT NOT NULL,
    title      TEXT NOT NULL,
    url        TEXT,
    price      TEXT,
    priority   INTEGER NOT NULL DEFAULT 2,
    photo_id   TEXT,
    claimed_by BIGINT,
    created_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS events (
    id        {pk},
    owner_id  BIGINT NOT NULL,
    kind      TEXT NOT NULL,
    day       INTEGER NOT NULL,
    month     INTEGER NOT NULL,
    UNIQUE (owner_id, kind)
);
CREATE TABLE IF NOT EXISTS follows (
    viewer_id BIGINT NOT NULL,
    owner_id  BIGINT NOT NULL,
    PRIMARY KEY (viewer_id, owner_id)
);
CREATE TABLE IF NOT EXISTS shares (
    owner_id BIGINT PRIMARY KEY,
    code     TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS purchases (
    id       {pk},
    owner_id BIGINT NOT NULL,
    title    TEXT NOT NULL,
    done     INTEGER NOT NULL DEFAULT 0
);
"""


class Conn:
    def __init__(self, raw, postgres: bool):
        self.raw = raw
        self.pg = postgres

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.pg else sql

    def execute(self, sql: str, params=()):
        cur = self.raw.cursor()
        cur.execute(self._sql(sql), tuple(params))
        return cur

    def all(self, sql: str, params=()) -> list[dict]:
        cur = self.execute(sql, params)
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]

    def one(self, sql: str, params=()) -> dict | None:
        rows = self.all(sql, params)
        return rows[0] if rows else None

    def insert(self, sql: str, params=()) -> int:
        """INSERT ... и возвращает id новой строки."""
        cur = self.execute(sql + " RETURNING id", params)
        return cur.fetchone()[0]


def _init_schema(conn: Conn) -> None:
    pk = "SERIAL PRIMARY KEY" if conn.pg else "INTEGER PRIMARY KEY AUTOINCREMENT"
    for stmt in SCHEMA.format(pk=pk).split(";"):
        if stmt.strip():
            conn.execute(stmt)


@contextmanager
def connect():
    global _initialized
    if is_postgres():
        import psycopg

        # prepare_threshold=None: совместимость с пулером Neon/pgbouncer
        raw = psycopg.connect(_url(), autocommit=False, prepare_threshold=None)
        conn = Conn(raw, True)
    else:
        path = _url().removeprefix("sqlite:///") or "local.db"
        raw = sqlite3.connect(path)
        conn = Conn(raw, False)
    try:
        if not _initialized:
            _init_schema(conn)
            raw.commit()
            _initialized = True
        yield conn
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()
