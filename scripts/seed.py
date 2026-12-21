"""Load all demo data into PostgreSQL. Safe to run again: it replaces, never adds.

That includes the demo account, which goes back to its starting state. Other accounts
are not touched.

    python -m scripts.seed

The search model must be running (docker compose up -d --wait).
"""

import csv
import json
import os
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv

from app import db, llm
from app.auth import Credentials, hash_password
from app.default_checklist import DEFAULT_CHECKLIST

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def seed_employers() -> int:
    with open(DATA_DIR / "employers_fy2023.csv", encoding="utf-8", newline="") as file:
        return db.replace_employers(list(csv.DictReader(file)))


def seed_passages() -> int:
    pages = json.loads((DATA_DIR / "official_pages.json").read_text(encoding="utf-8"))
    rows = [
        {
            "title": page["title"],
            "url": page["url"],
            "read_on": page["read_on"],
            "heading": passage["heading"],
            "text": passage["text"],
        }
        for page in pages
        for passage in page["passages"]
    ]
    vectors = llm.embed_passages([row["text"] for row in rows])
    for row, vector in zip(rows, vectors, strict=True):
        row["embedding"] = vector
    return db.replace_passages(rows)


def seed_demo_account(today: date) -> str:
    """Create a made-up student whose OPT filing window closes in 7 days."""
    login = Credentials(
        email=os.environ["DEMO_EMAIL"], password=os.environ["DEMO_PASSWORD"]
    )
    # The account is deleted first, so never let this point at a real person's.
    if not login.email.endswith("@example.com"):
        raise ValueError("DEMO_EMAIL must end with @example.com.")
    db.delete_user(login.email)
    user_id = db.create_user(
        login.email, hash_password(login.password), DEFAULT_CHECKLIST
    )
    db.save_student_dates(
        user_id,
        {
            "program_end_date": today + timedelta(days=30),
            # 30 days after this recommendation is 7 days from now.
            "opt_recommendation_date": today - timedelta(days=23),
            "opt_end_date": today + timedelta(days=30 + 365),
            "stem_recommendation_date": None,
        },
    )
    for item in db.list_checklist(user_id)[:3]:
        db.set_checklist_item_done(user_id, item["id"], True)
    return login.email


if __name__ == "__main__":
    load_dotenv()
    db.apply_schema()
    print(f"Employers: {seed_employers()}")
    print(f"Passages from official pages: {seed_passages()}")
    if os.environ.get("DEMO_EMAIL") and os.environ.get("DEMO_PASSWORD"):
        print(f"Demo account: {seed_demo_account(date.today())}")
    else:
        print("Demo account: skipped, DEMO_EMAIL and DEMO_PASSWORD are not in .env")
