"""Database access. Every request runs in one transaction that carries the user's identity."""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

SCHEMA = Path(__file__).with_name("schema.sql")


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def install(owner_dsn: str, app_password: str | None = None) -> None:
    with psycopg.connect(owner_dsn) as conn:
        conn.execute(SCHEMA.read_text(encoding="utf8"))
        if app_password:
            conn.execute(sql.SQL("alter role tieback_app password {}").format(sql.Literal(app_password)))


def add_user(owner_dsn: str, name: str) -> tuple[int, str]:
    """Creates a user and returns the API key. Only its hash is stored."""
    key = "tb_" + secrets.token_urlsafe(24)
    with psycopg.connect(owner_dsn) as conn:
        row = conn.execute(
            "insert into app_user (name, key_hash) values (%s, %s) returning id", (name, hash_key(key))
        ).fetchone()
    return row[0], key


def add_project(owner_dsn: str, name: str, members: dict[int, str], budget_usd: float = 5) -> int:
    with psycopg.connect(owner_dsn) as conn:
        pid = conn.execute(
            "insert into project (name, budget_usd) values (%s, %s) returning id", (name, budget_usd)
        ).fetchone()[0]
        for user, role in members.items():
            conn.execute("insert into membership values (%s, %s, %s)", (pid, user, role))
    return pid


@contextmanager
def session(app_dsn: str, user_id: int | None = None) -> Iterator[psycopg.Connection]:
    with psycopg.connect(app_dsn, row_factory=dict_row) as conn:
        if user_id is not None:
            conn.execute("select set_config('app.user_id', %s, true)", (str(user_id),))
        yield conn


def record(conn: psycopg.Connection, project_id: int, action: str, detail: dict) -> None:
    conn.execute(
        "insert into audit_event (project_id, actor, action, detail) values (%s, me(), %s, %s)",
        (project_id, action, Jsonb(detail)),
    )
