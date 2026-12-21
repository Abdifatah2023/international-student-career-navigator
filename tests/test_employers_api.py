import pytest

from scripts import build_employer_extract, seed

URL = "/api/employers"


@pytest.fixture
def user(new_user):
    assert seed.seed_employers() == 500
    return new_user()


def names(user, q):
    response = user.get(URL, params={"q": q})
    assert response.status_code == 200
    return [e["name"] for e in response.json()["employers"]]


def test_search_returns_the_uscis_counts_and_source(user):
    body = user.get(URL, params={"q": "microsoft"}).json()
    assert body["employers"] == [
        {
            "name": "MICROSOFT CORPORATION",
            "fiscal_year": 2023,
            "initial_approvals": 42,
            "initial_denials": 0,
            "continuing_approvals": 2024,
            "continuing_denials": 46,
        }
    ]
    assert body["more"] is False
    assert body["source_url"].startswith("https://www.uscis.gov/")
    assert "less than half" in body["note"]


@pytest.mark.parametrize(
    "q, expected",
    [
        ("Walmart", "WAL MART ASSOCIATES INC"),
        ("Ernst & Young", "ERNST YOUNG US LLP"),
        ("  jp morgan ", "JPMORGAN CHASE CO"),
    ],
)
def test_spelling_differences_still_match(user, q, expected):
    assert expected in names(user, q)


def test_names_that_start_with_the_search_come_first(user):
    assert names(user, "apple")[0] == "APPLE INC"


def test_long_result_lists_are_cut_and_say_so(user):
    body = user.get(URL, params={"q": "inc"}).json()
    assert len(body["employers"]) == 20
    assert body["more"] is True


def test_no_match_is_an_empty_list(user):
    assert names(user, "zzzz no such company") == []


@pytest.mark.parametrize("q", ["", "a", "%%", "__", "x" * 101])
def test_unusable_searches_are_rejected(user, q):
    assert user.get(URL, params={"q": q}).status_code == 422


def test_login_is_required(client):
    assert client.get(URL, params={"q": "apple"}).status_code == 401


def test_seeding_twice_does_not_duplicate(user):
    seed.seed_employers()
    assert len(names(user, "microsoft")) == 1


def test_extract_adds_up_rows_and_keeps_the_largest(tmp_path):
    source, target = tmp_path / "in.csv", tmp_path / "out.csv"
    source.write_text(
        '"Fiscal Year",Employer,"Initial Approval","Initial Denial",'
        '"Continuing Approval","Continuing Denial",NAICS,"Tax ID",State,City,ZIP\n'
        "2023,,99,0,0,0,51,1,DE,X,1\n"
        "2023,BIG  CO,1,2,3,4,51,1,DE,X,1\n"
        "2023,BIG CO,10,20,30,40,51,2,NY,Y,2\n"
        "2023,SMALL CO,1,0,0,0,51,3,NY,Y,2\n",
        encoding="utf-8",
    )
    assert build_employer_extract.build(str(source), str(target), top=1) == 1
    assert target.read_text(encoding="utf-8").splitlines()[1:] == ["BIG CO,2023,11,22,33,44"]
