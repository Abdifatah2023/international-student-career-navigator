"""Load the demo data into PostgreSQL. Safe to run again: it replaces, never adds.

    python -m scripts.seed
"""

import csv
from pathlib import Path

from dotenv import load_dotenv

from app import db

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def seed_employers() -> int:
    with open(DATA_DIR / "employers_fy2023.csv", encoding="utf-8", newline="") as file:
        return db.replace_employers(list(csv.DictReader(file)))


if __name__ == "__main__":
    load_dotenv()
    db.apply_schema()
    print(f"Employers: {seed_employers()}")
