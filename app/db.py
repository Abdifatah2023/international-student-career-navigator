"""PostgreSQL access. All SQL is parameterized."""

import os
from datetime import date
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
