import pytest

from app.default_checklist import DEFAULT_CHECKLIST

URL = "/api/checklist"


def test_new_user_starts_with_the_sourced_default_list(new_user):
    items = new_user().get(URL).json()
    assert [(i["title"], i["source_url"]) for i in items] == DEFAULT_CHECKLIST
    assert not any(i["done"] for i in items)


def test_add_tick_and_delete(new_user):
    user = new_user()
    item = user.post(URL, json={"title": "  Transcript  "}).json()
    assert item["title"] == "Transcript"

    assert user.patch(f"{URL}/{item['id']}", json={"done": True}).json()["done"] is True
    assert {**item, "done": True} in user.get(URL).json()

    assert user.delete(f"{URL}/{item['id']}").status_code == 204
    assert item["id"] not in [i["id"] for i in user.get(URL).json()]


def test_users_cannot_see_or_change_each_others_items(new_user):
    owner, other = new_user(), new_user()
    item = owner.post(URL, json={"title": "Private"}).json()
    path = f"{URL}/{item['id']}"

    assert item["id"] not in [i["id"] for i in other.get(URL).json()]
    assert other.patch(path, json={"done": True}).status_code == 404
    assert other.delete(path).status_code == 404
    assert item in owner.get(URL).json()


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("GET", URL, None),
        ("POST", URL, {"title": "x"}),
        ("PATCH", f"{URL}/1", {"done": True}),
        ("DELETE", f"{URL}/1", None),
    ],
)
def test_every_route_needs_a_login(client, method, path, body):
    assert client.request(method, path, json=body).status_code == 401


@pytest.mark.parametrize("title", ["", "   ", "x" * 201, "a\x00b", "two\nlines"])
def test_bad_titles_are_rejected(new_user, title):
    assert new_user().post(URL, json={"title": title}).status_code == 422


def test_huge_item_id_is_rejected(new_user):
    assert new_user().delete(f"{URL}/{2**63}").status_code == 422
