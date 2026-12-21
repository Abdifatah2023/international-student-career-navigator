import logging
from decimal import Decimal

import httpx
import pytest

from app import llm

KEY = "secret-key-123"
URL = "/api/llm-calls"
MESSAGES = [{"role": "user", "content": "one two three"}]
GOOD = {
    "choices": [{"message": {"content": "Hello"}}],
    "usage": {"prompt_tokens": 1000, "completion_tokens": 200},
}


@pytest.fixture
def user(new_user):
    browser = new_user()
    browser.id = browser.get("/api/auth/me").json()["id"]
    return browser


@pytest.fixture
def hosted(monkeypatch):
    for name, value in {
        "LLM_PROVIDER": "hosted",
        "LLM_BASE_URL": "https://llm.example/v1/",
        "LLM_MODEL": "some-model",
        "LLM_API_KEY": KEY,
        "LLM_INPUT_PRICE_PER_MILLION": "0.50",
        "LLM_OUTPUT_PRICE_PER_MILLION": "2",
    }.items():
        monkeypatch.setenv(name, value)


def answer_with(monkeypatch, status=200, error=None, **content):
    """Replace the network with one fixed response, and record the requests."""
    requests = []

    def post(url, **kwargs):
        requests.append((url, kwargs))
        if error:
            raise error
        return httpx.Response(status, request=httpx.Request("POST", url), **content)

    monkeypatch.setattr(llm.httpx, "post", post)
    return requests


def test_fake_provider_answers_and_is_logged(user):
    assert llm.chat(user.id, MESSAGES) == llm.FAKE_ANSWER
    log = user.get(URL).json()
    assert (log["calls"], log["cost_usd"], log["calls_without_cost"]) == (1, 0, 0)
    assert log["latest"][0]["model"] == "fake"
    assert log["latest"][0]["input_tokens"] == 3
    assert log["latest"][0]["called_at"]


def test_hosted_call_is_sent_and_priced(user, hosted, monkeypatch):
    requests = answer_with(monkeypatch, json=GOOD)
    assert llm.chat(user.id, MESSAGES) == "Hello"

    url, kwargs = requests[0]
    assert url == "https://llm.example/v1/chat/completions"
    assert kwargs["headers"] == {"Authorization": f"Bearer {KEY}"}
    assert kwargs["json"]["model"] == "some-model"

    call = user.get(URL).json()["latest"][0]
    assert (call["provider"], call["input_tokens"], call["output_tokens"]) == ("hosted", 1000, 200)
    assert call["cost_usd"] == pytest.approx(0.0009)  # 1000 x $0.50/M + 200 x $2/M


def test_local_model_is_the_default_and_free(user, monkeypatch):
    for name in ("LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    requests = answer_with(monkeypatch, json=GOOD)
    llm.chat(user.id, MESSAGES)
    assert requests[0][0] == "http://127.0.0.1:8081/v1/chat/completions"
    assert requests[0][1]["headers"] == {}
    call = user.get(URL).json()["latest"][0]
    assert (call["provider"], call["cost_usd"]) == ("local", 0)


@pytest.mark.parametrize(
    "response, message",
    [
        ({"status": 401, "json": {"error": f"bad key {KEY}"}}, "error 401"),
        ({"error": httpx.ConnectError("refused")}, "could not be reached"),
        ({"error": httpx.ReadTimeout("slow")}, "could not be reached"),
        ({"text": "<html>"}, "unreadable"),
        ({"json": {"choices": []}}, "unreadable"),
        ({"json": {"choices": [{"message": {"content": ""}}]}}, "empty"),
    ],
)
def test_failed_calls_are_logged_and_never_show_the_key(
    user, hosted, monkeypatch, caplog, response, message
):
    caplog.set_level(logging.DEBUG)
    answer_with(monkeypatch, **response)
    with pytest.raises(llm.LLMError, match=message) as error:
        llm.chat(user.id, MESSAGES)
    assert KEY not in str(error.value) + caplog.text

    log = user.get(URL).json()
    assert (log["calls"], log["calls_without_cost"]) == (1, 1)
    assert log["latest"][0]["succeeded"] is False


def test_unknown_price_is_not_shown_as_free(user, hosted, monkeypatch):
    monkeypatch.delenv("LLM_OUTPUT_PRICE_PER_MILLION")
    answer_with(monkeypatch, json=GOOD)
    llm.chat(user.id, MESSAGES)
    assert user.get(URL).json()["latest"][0]["cost_usd"] is None


@pytest.mark.parametrize(
    "name, value",
    [("LLM_PROVIDER", "typo"), ("LLM_API_KEY", ""), ("LLM_BASE_URL", "http://llm.example/v1")],
)
def test_wrong_settings_are_refused(hosted, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError) as error:
        llm.load_settings()
    assert KEY not in str(error.value)


def test_key_is_hidden_when_settings_are_printed(hosted):
    settings = llm.load_settings()
    assert settings.api_key == KEY
    assert KEY not in repr(settings)
    assert settings.input_price == Decimal("0.50")


def test_users_only_see_their_own_calls(client, user, new_user):
    llm.chat(user.id, MESSAGES)
    assert new_user().get(URL).json()["calls"] == 0
    assert client.get(URL).status_code == 401
