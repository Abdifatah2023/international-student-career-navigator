from datetime import date

import pytest

from app import db
from app.opt_rules import SOURCE_URL

URL = "/api/opt-timelines"


def test_timeline_is_calculated_stored_and_returned(client):
    response = client.post(
        URL,
        json={"program_end_date": "2027-05-15", "dso_recommendation_date": "2027-04-01"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["earliest_filing_date"] == "2027-04-01"
    assert body["latest_filing_date"] == "2027-05-01"
    assert body["source_url"] == SOURCE_URL

    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM opt_timelines WHERE id = %s", (body["id"],)
        ).fetchone()
    assert row["program_end_date"] == date(2027, 5, 15)
    assert row["dso_recommendation_date"] == date(2027, 4, 1)
    assert row["latest_filing_date"] == date(2027, 5, 1)


def test_recommendation_date_is_optional(client):
    response = client.post(URL, json={"program_end_date": "2027-05-15"})
    assert response.status_code == 201
    assert response.json()["dso_recommendation_date"] is None


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"program_end_date": "2027-02-30"},
        {"program_end_date": "0206-05-15"},
        {"program_end_date": "2027-05-15", "unknown": 1},
        {"program_end_date": "2027-05-15", "dso_recommendation_date": "2027-09-01"},
    ],
)
def test_bad_input_is_rejected_and_not_stored(client, payload):
    def count():
        with db.connect() as conn:
            return conn.execute("SELECT count(*) AS n FROM opt_timelines").fetchone()["n"]

    before = count()
    assert client.post(URL, json=payload).status_code == 422
    assert count() == before
