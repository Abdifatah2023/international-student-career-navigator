from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest

from app import mailer, reminders
from app.deadline_rules import SOURCE_URL, Deadline

DAY = date(2027, 5, 1)


@pytest.mark.parametrize(
    "days_left, expected",
    [(31, None), (30, 30), (28, 30), (8, 30), (7, 7), (2, 7), (1, 1), (0, 1), (-1, None)],
)
def test_which_reminder_is_due(days_left, expected):
    due = reminders.due_reminders(
        [Deadline("opt_closes", "Last day", DAY)], DAY - timedelta(days=days_left)
    )
    assert [r.days_before for r in due] == ([expected] if expected else [])


class Inbox:
    """Stands in for the mail server. Other tests' students are ignored."""

    def __init__(self, student):
        self.address = student.email
        self.emails = []
        self.broken = False

    def send(self, to, subject, body):
        if to == self.address:
            if self.broken:
                raise OSError("mail server down")
            self.emails.append((subject, body))


@pytest.fixture
def student(new_user):
    # First day to file 2027-04-01, last day 2027-05-01.
    user = new_user()
    save_dates(user, "2027-04-01")
    return user


def save_dates(user, recommendation):
    response = user.put(
        "/api/deadlines",
        json={"program_end_date": "2027-05-15", "opt_recommendation_date": recommendation},
    )
    assert response.status_code == 200


def test_each_reminder_is_sent_once_with_its_source(student):
    inbox = Inbox(student)
    for day in (30, 29, 8, 7, 6, 2, 1, 0):
        for _ in range(2):  # running the job twice a day must change nothing
            reminders.run(DAY - timedelta(days=day), inbox.send)

    # The first day to file is 30 days before the last one, so they share an email.
    assert [subject for subject, _ in inbox.emails] == [
        "2 OPT dates are coming up",
        "Last day to file for OPT: May 1, 2027 (in 7 days)",
        "Last day to file for OPT: May 1, 2027 (tomorrow)",
    ]
    first = inbox.emails[0][1]
    assert "- First day to file for OPT: Apr 1, 2027 (today)" in first
    assert "- Last day to file for OPT: May 1, 2027 (in 30 days)" in first
    for _, body in inbox.emails:
        assert SOURCE_URL in body and "Not legal advice" in body


def test_failed_email_is_retried_and_does_not_stop_others(student, new_user):
    other = new_user()
    save_dates(other, "2027-04-01")
    inbox, other_inbox = Inbox(student), Inbox(other)
    inbox.broken = True

    def send(to, subject, body):
        inbox.send(to, subject, body)
        other_inbox.send(to, subject, body)

    today = DAY - timedelta(days=7)
    _, failed = reminders.run(today, send)
    assert (failed, len(inbox.emails), len(other_inbox.emails)) == (1, 0, 1)

    inbox.broken = False
    _, failed = reminders.run(today, send)
    assert (failed, len(inbox.emails), len(other_inbox.emails)) == (0, 1, 1)


def test_changed_date_gets_new_reminders(student):
    inbox = Inbox(student)
    reminders.run(date(2027, 4, 24), inbox.send)
    save_dates(student, "2027-04-02")  # moves the last day to May 2
    reminders.run(date(2027, 4, 25), inbox.send)
    assert [s for s, _ in inbox.emails] == [
        "Last day to file for OPT: May 1, 2027 (in 7 days)",
        "Last day to file for OPT: May 2, 2027 (in 7 days)",
    ]


def test_two_jobs_at_the_same_time_send_one_email(student):
    inbox = Inbox(student)
    with ThreadPoolExecutor(4) as pool:
        for job in [pool.submit(reminders.run, date(2027, 4, 24), inbox.send) for _ in range(4)]:
            job.result()
    assert len(inbox.emails) == 1


def test_smtp_password_is_never_sent_unencrypted(monkeypatch):
    monkeypatch.setenv("MAIL_FROM", "a@example.com")
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_USER", "someone")
    monkeypatch.setenv("SMTP_STARTTLS", "false")
    with pytest.raises(RuntimeError, match="without encryption"):
        mailer.send_email("b@example.com", "Hi", "Hello")
