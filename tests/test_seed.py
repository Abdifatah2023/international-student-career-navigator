from datetime import date

import pytest
from fastapi.testclient import TestClient

from app import reminders
from scripts import seed

EMAIL, PASSWORD = "seed-demo@example.com", "demo-password"


@pytest.fixture
def demo(client, monkeypatch):
    """Seed the demo account and return a function that logs in to it."""
    monkeypatch.setenv("DEMO_EMAIL", EMAIL)
    monkeypatch.setenv("DEMO_PASSWORD", PASSWORD)
    seed.seed_demo_account(date.today())

    def log_in():
        browser = TestClient(client.app)
        response = browser.post(
            "/api/auth/login", json={"email": EMAIL, "password": PASSWORD}
        )
        assert response.status_code == 200
        return browser

    return log_in


def test_demo_account_has_something_to_show(demo):
    user = demo()
    assert len(user.get("/api/deadlines").json()["deadlines"]) == 4
    assert sum(i["done"] for i in user.get("/api/checklist").json()) == 3


def test_demo_account_has_one_reminder_due_today(demo):
    emails = []

    def send(to, subject, body):
        if to == EMAIL:
            emails.append(subject)

    reminders.run(date.today(), send)
    assert len(emails) == 1
    assert emails[0].startswith("Last day to file for OPT")
    assert emails[0].endswith("(in 7 days)")


def test_seeding_again_resets_only_the_demo_account(demo, new_user):
    other = new_user()
    demo().post("/api/checklist", json={"title": "Added during the demo"})
    seed.seed_demo_account(date.today())
    titles = [i["title"] for i in demo().get("/api/checklist").json()]
    assert "Added during the demo" not in titles
    assert other.get("/api/auth/me").status_code == 200


def test_only_example_addresses_can_be_the_demo_account(monkeypatch):
    monkeypatch.setenv("DEMO_EMAIL", "someone@gmail.com")
    monkeypatch.setenv("DEMO_PASSWORD", PASSWORD)
    with pytest.raises(ValueError, match="example.com"):
        seed.seed_demo_account(date.today())
