import pytest

from app import llm, qa
from scripts import seed

URL = "/api/questions"
UNEMPLOYMENT = "How many days of unemployment may a student accrue on post-completion OPT?"


@pytest.fixture
def user(new_user):
    assert seed.seed_passages() > 50
    return new_user()


def model_says(monkeypatch, reply):
    """Replace only the model's words. Search, checks and logging stay real."""
    prompts = []

    def fake_chat(settings, messages, max_tokens):
        prompts.append(messages[-1]["content"])
        return (reply(prompts[-1]) if callable(reply) else reply), 10, 5

    monkeypatch.setattr(llm, "_chat", fake_chat)
    return prompts


def test_answer_cites_an_official_page(user, monkeypatch):
    prompts = model_says(
        monkeypatch, "A student may not accrue more than 90 days of unemployment [1]."
    )
    body = user.post(URL, json={"question": UNEMPLOYMENT}).json()

    assert body["status"] == "answered"
    assert "90 days of unemployment" in prompts[0]
    cited = {s["source"] for s in body["sentences"]}
    assert cited == {s["number"] for s in body["sources"]} != set()
    for source in body["sources"]:
        assert source["url"].startswith(
            ("https://www.uscis.gov/", "https://studyinthestates.dhs.gov/")
        )
        assert source["read_on"] == "2026-12-20"
        assert "90" in source["text"]
    assert "Not legal advice" in body["disclaimer"]


def test_made_up_answer_is_not_shown(user, monkeypatch):
    model_says(monkeypatch, "A student may not accrue more than 777 days of unemployment [1].")
    body = user.post(URL, json={"question": UNEMPLOYMENT}).json()
    assert body["status"] == "unverified"
    assert body["sentences"] == []
    assert len(body["sources"]) == qa.PASSAGES_USED
    assert "777" not in str(body)


def test_model_can_say_the_pages_do_not_cover_it(user, monkeypatch):
    model_says(monkeypatch, "NOT IN SOURCES.")
    body = user.post(URL, json={"question": UNEMPLOYMENT}).json()
    assert (body["status"], body["sentences"], body["sources"]) == ("not_covered", [], [])


def test_unrelated_question_never_reaches_the_model(user, monkeypatch):
    prompts = model_says(monkeypatch, "Deep dish [1].")
    body = user.post(URL, json={"question": "Best pizza near Chicago?"}).json()
    assert body["status"] == "not_covered"
    assert prompts == []


def test_every_model_call_is_logged_without_the_question(user, monkeypatch):
    model_says(monkeypatch, "NOT IN SOURCES")
    user.post(URL, json={"question": UNEMPLOYMENT})
    log = user.get("/api/llm-calls").json()
    assert [c["model"] for c in log["latest"]] == ["fake", llm.EMBED_MODEL]
    assert "unemployment" not in str(log)


def test_model_failure_is_a_clear_error(user, monkeypatch):
    def broken(*args):
        raise llm.LLMError("The language model could not be reached.")

    monkeypatch.setattr(llm, "_chat", broken)
    response = user.post(URL, json={"question": UNEMPLOYMENT})
    assert response.status_code == 503
    assert response.json()["detail"] == "The language model could not be reached."


@pytest.mark.parametrize("question", ["", "OPT?", "x" * 301, "two\nlines here"])
def test_bad_questions_are_rejected(user, question):
    assert user.post(URL, json={"question": question}).status_code == 422


def test_login_is_required(client):
    assert client.post(URL, json={"question": UNEMPLOYMENT}).status_code == 401


FILING = "A student may apply no later than 60 days after the program end date."
JOBLESS = "An F-1 student may not accrue more than 90 days of unemployment."


@pytest.mark.parametrize(
    "answer, expected",
    [
        pytest.param("Students may not accrue more than 90 days of unemployment [2].", [2], id="right"),
        pytest.param("Students may not accrue more than 90 days of unemployment [1].", [2], id="corrected"),
        pytest.param("Students may not accrue more than 90 days of unemployment.", [2], id="added"),
        pytest.param("Students may not accrue more than 90 days of unemployment. [9]", [2], id="no such source"),
        pytest.param(
            "Apply no later than 60 days after the program end date. [1] "
            "Students may not accrue more than 90 days of unemployment. [2]",
            [1, 2],
            id="two sentences",
        ),
        pytest.param("Students may not accrue more than 60 days of unemployment [2].", None, id="wrong number"),
        pytest.param("Employers must pay relocation bonuses [1].", None, id="made up"),
        pytest.param(
            "Students may not accrue more than 90 days of unemployment [2]. Lawyers cost extra.",
            None,
            id="one bad sentence",
        ),
        pytest.param("[1]", None, id="no words"),
    ],
)
def test_citation_check(answer, expected):
    checked = qa.check_citations(answer, [FILING, JOBLESS])
    assert (checked and [s.source for s in checked]) == expected


def test_short_forms_count_as_the_same_words():
    sentence = "Submit the form to your designated school official (DSO)."
    assert qa.support(sentence, "Students submit the form to the DSO.") >= qa.MIN_SUPPORT
