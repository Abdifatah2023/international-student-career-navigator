import pytest

from app.deadline_rules import SOURCE_URL

URL = "/api/deadlines"
DATES = {
    "program_end_date": "2027-05-15",
    "opt_recommendation_date": "2027-04-01",
    "opt_end_date": "2028-06-30",
    "stem_recommendation_date": None,
}


def test_new_user_has_no_dates_or_deadlines(new_user):
    body = new_user().get(URL).json()
    assert body["deadlines"] == []
    assert set(body["dates"].values()) == {None}


def test_deadlines_are_calculated_saved_and_cited(new_user):
    user = new_user()
    saved = user.put(URL, json=DATES)
    assert saved.status_code == 200
    body = user.get(URL).json()
    assert body == saved.json()
    assert body["dates"] == DATES
    assert {d["key"]: d["date"] for d in body["deadlines"]} == {
        "opt_opens": "2027-04-01",
        "opt_closes": "2027-05-01",
        "stem_opens": "2028-04-01",
        "stem_closes": "2028-06-29",
    }
    assert {d["source_url"] for d in body["deadlines"]} == {SOURCE_URL}
    assert "Not legal advice" in body["disclaimer"]


def test_saving_again_replaces_the_dates(new_user):
    user = new_user()
    user.put(URL, json=DATES)
    user.put(URL, json={"opt_end_date": "2028-07-31"})
    body = user.get(URL).json()
    assert body["dates"]["program_end_date"] is None
    assert [d["key"] for d in body["deadlines"]] == ["stem_opens", "stem_closes"]


def test_users_only_see_their_own_dates(new_user):
    owner, other = new_user(), new_user()
    owner.put(URL, json=DATES)
    assert other.get(URL).json()["deadlines"] == []
    other.put(URL, json={"program_end_date": "2029-01-01"})
    assert owner.get(URL).json()["dates"] == DATES


@pytest.mark.parametrize("method", ["GET", "PUT"])
def test_login_is_required(client, method):
    body = DATES if method == "PUT" else None
    assert client.request(method, URL, json=body).status_code == 401


@pytest.mark.parametrize(
    "change",
    [
        {"program_end_date": "2027-02-30"},
        {"program_end_date": "0206-05-15"},
        {"unknown": 1},
        {"program_end_date": None},
        {"opt_end_date": None, "stem_recommendation_date": "2028-05-01"},
        {"opt_end_date": "2027-05-15"},
        {"opt_recommendation_date": "2027-09-01"},
        {"stem_recommendation_date": "2028-06-30"},
    ],
)
def test_bad_dates_are_rejected_and_nothing_changes(new_user, change):
    user = new_user()
    user.put(URL, json=DATES)
    assert user.put(URL, json={**DATES, **change}).status_code == 422
    assert user.get(URL).json()["dates"] == DATES
