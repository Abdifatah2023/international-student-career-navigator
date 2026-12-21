"""PostgreSQL access. All SQL is parameterized."""

import os
from datetime import date, timedelta
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from app.opt_rules import FilingWindow

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def connect() -> psycopg.Connection:
    """Open a connection. Used as a context manager, it commits and closes."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env.")
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=5)


def apply_schema() -> None:
    with connect() as conn:
        conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))


def save_opt_timeline(
    program_end: date, dso_recommendation: date | None, window: FilingWindow
) -> int:
    with connect() as conn:
        row = conn.execute(
            """
            INSERT INTO opt_timelines (program_end_date, dso_recommendation_date,
                                       earliest_filing_date, latest_filing_date)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            (program_end, dso_recommendation, window.earliest, window.latest),
        ).fetchone()
        return row["id"]


def get_opt_timeline(timeline_id: int) -> dict:
    with connect() as conn:
        return conn.execute(
            """
            SELECT id, program_end_date, dso_recommendation_date,
                   earliest_filing_date, latest_filing_date, created_at
            FROM opt_timelines WHERE id = %s
            """,
            (timeline_id,),
        ).fetchone()


class EmailTakenError(Exception):
    """An account with this email already exists."""


def create_user(email: str, password_hash: str, items: list[tuple[str, str]]) -> int:
    """Create a user with a starting checklist of (title, source_url) items."""
    try:
        with connect() as conn:
            user_id = conn.execute(
                "INSERT INTO users (email, password_hash) VALUES (%s, %s) RETURNING id",
                (email, password_hash),
            ).fetchone()["id"]
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO checklist_items (user_id, title, source_url)"
                    " VALUES (%s, %s, %s)",
                    [(user_id, title, url) for title, url in items],
                )
            return user_id
    except psycopg.errors.UniqueViolation as exc:
        raise EmailTakenError from exc


def get_user_by_email(email: str) -> dict | None:
    with connect() as conn:
        return conn.execute(
            "SELECT id, email, password_hash FROM users WHERE email = %s", (email,)
        ).fetchone()


def create_session(token_hash: bytes, user_id: int, lifetime: timedelta) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= now()")
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at)"
            " VALUES (%s, %s, now() + %s)",
            (token_hash, user_id, lifetime),
        )


def get_session_user(token_hash: bytes) -> dict | None:
    with connect() as conn:
        return conn.execute(
            """
            SELECT users.id, users.email
            FROM sessions JOIN users ON users.id = sessions.user_id
            WHERE sessions.token_hash = %s AND sessions.expires_at > now()
            """,
            (token_hash,),
        ).fetchone()


def delete_session(token_hash: bytes) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = %s", (token_hash,))


# Every checklist query filters on user_id, so one user can never reach another's items.


def list_checklist(user_id: int) -> list[dict]:
    with connect() as conn:
        return conn.execute(
            "SELECT id, title, source_url, done FROM checklist_items"
            " WHERE user_id = %s ORDER BY id",
            (user_id,),
        ).fetchall()


def add_checklist_item(user_id: int, title: str) -> dict:
    with connect() as conn:
        return conn.execute(
            "INSERT INTO checklist_items (user_id, title) VALUES (%s, %s)"
            " RETURNING id, title, source_url, done",
            (user_id, title),
        ).fetchone()


def set_checklist_item_done(user_id: int, item_id: int, done: bool) -> dict | None:
    with connect() as conn:
        return conn.execute(
            "UPDATE checklist_items SET done = %s WHERE id = %s AND user_id = %s"
            " RETURNING id, title, source_url, done",
            (done, item_id, user_id),
        ).fetchone()


def delete_checklist_item(user_id: int, item_id: int) -> bool:
    with connect() as conn:
        cur = conn.execute(
            "DELETE FROM checklist_items WHERE id = %s AND user_id = %s",
            (item_id, user_id),
        )
        return cur.rowcount == 1
