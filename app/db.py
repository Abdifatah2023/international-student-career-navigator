"""PostgreSQL access. All SQL is parameterized."""

import os
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import TYPE_CHECKING

import psycopg
from psycopg.rows import dict_row

if TYPE_CHECKING:
    from app.reminders import Reminder

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


def connect() -> psycopg.Connection:
    """Open a connection. Used as a context manager, it commits and closes."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env.")
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=5)


def apply_schema() -> None:
    with connect() as conn:
        # The app and the reminder job may start together, so take turns.
        conn.execute("SELECT pg_advisory_xact_lock(1)")
        conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))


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


def delete_user(email: str) -> None:
    """Delete a user and, through the foreign keys, everything they own."""
    with connect() as conn:
        conn.execute("DELETE FROM users WHERE email = %s", (email,))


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


def get_student_dates(user_id: int) -> dict | None:
    with connect() as conn:
        return conn.execute(
            """
            SELECT program_end_date, opt_recommendation_date,
                   opt_end_date, stem_recommendation_date
            FROM student_dates WHERE user_id = %s
            """,
            (user_id,),
        ).fetchone()


def save_student_dates(user_id: int, dates: dict) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO student_dates (user_id, program_end_date, opt_recommendation_date,
                                       opt_end_date, stem_recommendation_date)
            VALUES (%(user_id)s, %(program_end_date)s, %(opt_recommendation_date)s,
                    %(opt_end_date)s, %(stem_recommendation_date)s)
            ON CONFLICT (user_id) DO UPDATE SET
                program_end_date = EXCLUDED.program_end_date,
                opt_recommendation_date = EXCLUDED.opt_recommendation_date,
                opt_end_date = EXCLUDED.opt_end_date,
                stem_recommendation_date = EXCLUDED.stem_recommendation_date
            """,
            {"user_id": user_id, **dates},
        )


def list_reminder_recipients() -> list[dict]:
    with connect() as conn:
        return conn.execute(
            """
            SELECT users.id AS user_id, users.email, program_end_date,
                   opt_recommendation_date, opt_end_date, stem_recommendation_date
            FROM student_dates JOIN users ON users.id = student_dates.user_id
            ORDER BY users.id
            """
        ).fetchall()


def send_once(
    user_id: int,
    reminders: "list[Reminder]",
    send: "Callable[[list[Reminder]], None]",
) -> int:
    """Record the reminders not sent before, send those, and return how many.

    Sending happens inside the transaction. If it fails, the records are rolled back
    and the next run tries again. A second job running now waits, then skips them.
    """
    with connect() as conn:
        new = [
            r
            for r in reminders
            if conn.execute(
                "INSERT INTO sent_reminders"
                " (user_id, deadline_key, deadline_date, days_before)"
                " VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING user_id",
                (user_id, r.deadline.key, r.deadline.date, r.days_before),
            ).fetchone()
        ]
        if new:
            send(new)
        return len(new)


def replace_employers(rows: list[dict]) -> int:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM employers")
        cur.executemany(
            """
            INSERT INTO employers (name, fiscal_year, initial_approvals, initial_denials,
                                   continuing_approvals, continuing_denials)
            VALUES (%(name)s, %(fiscal_year)s, %(initial_approvals)s, %(initial_denials)s,
                    %(continuing_approvals)s, %(continuing_denials)s)
            """,
            rows,
        )
        return len(rows)


def search_employers(search_name: str, limit: int) -> list[dict]:
    """Names that start with the search come first, then the largest employers."""
    with connect() as conn:
        return conn.execute(
            """
            SELECT name, fiscal_year, initial_approvals, initial_denials,
                   continuing_approvals, continuing_denials
            FROM employers
            WHERE strpos(search_name, %(q)s) > 0
            ORDER BY starts_with(search_name, %(q)s) DESC,
                     initial_approvals + initial_denials
                     + continuing_approvals + continuing_denials DESC,
                     name
            LIMIT %(limit)s
            """,
            {"q": search_name, "limit": limit},
        ).fetchall()


def log_llm_call(call: dict) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO llm_calls (user_id, provider, model, succeeded,
                                   input_tokens, output_tokens, cost_usd)
            VALUES (%(user_id)s, %(provider)s, %(model)s, %(succeeded)s,
                    %(input_tokens)s, %(output_tokens)s, %(cost_usd)s)
            """,
            call,
        )


def list_llm_calls(user_id: int, limit: int) -> list[dict]:
    with connect() as conn:
        return conn.execute(
            """
            SELECT called_at, provider, model, succeeded,
                   input_tokens, output_tokens, cost_usd
            FROM llm_calls WHERE user_id = %s ORDER BY id DESC LIMIT %s
            """,
            (user_id, limit),
        ).fetchall()


def total_llm_calls(user_id: int) -> dict:
    with connect() as conn:
        return conn.execute(
            """
            SELECT count(*) AS calls,
                   coalesce(sum(cost_usd), 0) AS cost_usd,
                   count(*) FILTER (WHERE cost_usd IS NULL) AS calls_without_cost
            FROM llm_calls WHERE user_id = %s
            """,
            (user_id,),
        ).fetchone()


def replace_passages(rows: list[dict]) -> int:
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM passages")
        cur.executemany(
            """
            INSERT INTO passages (title, url, read_on, heading, text, embedding)
            VALUES (%(title)s, %(url)s, %(read_on)s, %(heading)s, %(text)s,
                    %(embedding)s::float8[]::vector)
            """,
            rows,
        )
        return len(rows)


def passages_by_meaning(embedding: list[float], limit: int) -> list[dict]:
    """Passages with the closest vectors. similarity is 1 for the same direction."""
    with connect() as conn:
        return conn.execute(
            """
            SELECT id, title, url, read_on, heading, text,
                   1 - (embedding <=> %(e)s::float8[]::vector) AS similarity
            FROM passages ORDER BY embedding <=> %(e)s::float8[]::vector, id
            LIMIT %(limit)s
            """,
            {"e": embedding, "limit": limit},
        ).fetchall()


def passages_by_keywords(question: str, limit: int) -> list[dict]:
    """Passages that share the most important words with the question."""
    with connect() as conn:
        return conn.execute(
            """
            -- plainto_tsquery asks for every word (&). Any word (|) suits questions better.
            WITH q AS (
                SELECT replace(plainto_tsquery('english', %(q)s)::text, '&', '|')::tsquery AS words
            )
            SELECT id, title, url, read_on, heading, text
            FROM passages, q WHERE keywords @@ words
            ORDER BY ts_rank(keywords, words, 1) DESC, id
            LIMIT %(limit)s
            """,
            {"q": question, "limit": limit},
        ).fetchall()
