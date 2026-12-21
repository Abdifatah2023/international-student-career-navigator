"""Load the demo data into PostgreSQL. Safe to run again: it replaces, never adds.

    python -m scripts.seed

The search model must be running (docker compose up -d --wait).
"""

import csv
import json
from pathlib import Path

from dotenv import load_dotenv

from app import db, llm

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


if __name__ == "__main__":
    load_dotenv()
    db.apply_schema()
    print(f"Employers: {seed_employers()}")
    print(f"Passages from official pages: {seed_passages()}")
