"""Send the deadline reminders that are due. Cron runs this once a day.

By hand:         docker compose exec reminders python -m scripts.send_reminders
Another day:     add --today 2027-04-24 (for the demo; it counts as really sent)
"""

import argparse
import logging
import sys
from datetime import date

from app import db, reminders
from app.mailer import send_email


def main() -> int:
    parser = argparse.ArgumentParser(description="Send due deadline reminders.")
    parser.add_argument(
        "--today",
        type=date.fromisoformat,
        default=date.today(),
        metavar="YYYY-MM-DD",
        help="run as if it were this day",
    )
    today = parser.parse_args().today

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    db.apply_schema()
    sent, failed = reminders.run(today, send_email)
    logging.info("Reminders for %s: %d sent, %d students failed", today, sent, failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
