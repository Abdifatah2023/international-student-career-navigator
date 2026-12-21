"""Works out which deadline reminders are due and sends each one once."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from app import db
from app.deadline_rules import DISCLAIMER, Deadline, StudentDates, deadlines_for

logger = logging.getLogger(__name__)

DAYS_BEFORE = (30, 7, 1)

# Called with (to, subject, body).
SendEmail = Callable[[str, str, str], None]


@dataclass(frozen=True)
class Reminder:
    deadline: Deadline
    days_before: int  # which reminder this is: 30, 7 or 1
    days_left: int  # the real number of days left


def due_reminders(deadlines: list[Deadline], today: date) -> list[Reminder]:
    """The reminder each upcoming deadline has reached, if any.

    Only the closest step counts. If the job missed day 30 and runs on day 28, the
    30-day reminder still goes out. With 5 days left, only the 7-day one does.
    """
    reminders = []
    for deadline in deadlines:
        days_left = (deadline.date - today).days
        reached = [step for step in DAYS_BEFORE if 0 <= days_left <= step]
        if reached:
            reminders.append(Reminder(deadline, min(reached), days_left))
    return reminders


def _in_days(days: int) -> str:
    return {0: "today", 1: "tomorrow"}.get(days, f"in {days} days")


def write_email(reminders: list[Reminder]) -> tuple[str, str]:
    """Return the subject and plain-text body."""
    lines = [
        f"{r.deadline.label}: {r.deadline.date:%b} {r.deadline.date.day},"
        f" {r.deadline.date.year} ({_in_days(r.days_left)})"
        for r in reminders
    ]
    subject = lines[0] if len(lines) == 1 else f"{len(lines)} OPT dates are coming up"
    sources = dict.fromkeys(r.deadline.source_url for r in reminders)
    body = "\n".join(
        ["Your upcoming dates:", "", *(f"- {line}" for line in lines), "",
         "Official source:", *sources, "", DISCLAIMER]
    )
    return subject, body


def run(today: date, send_email: SendEmail) -> tuple[int, int]:
    """Send everything due. Return (reminders sent, students that failed)."""
    sent = failed = 0
    for row in db.list_reminder_recipients():
        user_id, email = row.pop("user_id"), row.pop("email")
        try:
            due = due_reminders(deadlines_for(StudentDates(**row)), today)
            if due:
                sent += db.send_once(
                    user_id, due, lambda new: send_email(email, *write_email(new))
                )
        except Exception as exc:
            # One student's problem must not stop the others. The next run tries again.
            # Log only the error type: the message can include the email address.
            failed += 1
            logger.error("Reminder failed for user %s: %s", user_id, type(exc).__name__)
    return sent, failed
