"""The only place that calls a language model, so every call is logged.

LLM_PROVIDER picks where calls go:
- local (default): the free model in compose.yaml, no key;
- hosted: any service with an OpenAI-style API;
- fake: a fixed answer with no network, for tests.
"""

import os
from dataclasses import dataclass, field
from decimal import Decimal

import httpx

from app import db

TIMEOUT_SECONDS = 120  # a local model on a laptop can be slow
FAKE_ANSWER = "This is a fixed answer from the fake provider."


class LLMError(Exception):
    """The model could not answer. The message is safe to show and never has the key."""


@dataclass(frozen=True)
class Settings:
    provider: str
    model: str
    base_url: str = ""
    api_key: str = field(default="", repr=False)
    # US dollars per million tokens. None means the price is unknown.
    input_price: Decimal | None = None
    output_price: Decimal | None = None


def _price(name: str) -> Decimal | None:
    value = os.environ.get(name)
    return Decimal(value) if value else None


def load_settings() -> Settings:
    provider = os.environ.get("LLM_PROVIDER") or "local"
    if provider == "fake":
        return Settings("fake", "fake", input_price=Decimal(0), output_price=Decimal(0))
    if provider == "local":
        return Settings(
            "local",
            os.environ.get("LLM_MODEL") or "granite-4.0-micro",
            os.environ.get("LLM_BASE_URL") or "http://127.0.0.1:8081/v1",
            input_price=Decimal(0),
            output_price=Decimal(0),
        )
    if provider == "hosted":
        missing = [
            name
            for name in ("LLM_BASE_URL", "LLM_MODEL", "LLM_API_KEY")
            if not os.environ.get(name)
        ]
        if missing:
            raise RuntimeError(f"LLM_PROVIDER=hosted also needs {', '.join(missing)}.")
        base_url = os.environ["LLM_BASE_URL"]
        if not base_url.startswith("https://"):
            raise RuntimeError("LLM_BASE_URL must use https, or the key could leak.")
        return Settings(
            "hosted",
            os.environ["LLM_MODEL"],
            base_url,
            os.environ["LLM_API_KEY"],
            _price("LLM_INPUT_PRICE_PER_MILLION"),
            _price("LLM_OUTPUT_PRICE_PER_MILLION"),
        )
    raise RuntimeError("LLM_PROVIDER must be local, hosted or fake.")


def estimate_cost(
    settings: Settings, input_tokens: int | None, output_tokens: int | None
) -> Decimal | None:
    if None in (settings.input_price, settings.output_price, input_tokens, output_tokens):
        return None
    return (
        settings.input_price * input_tokens + settings.output_price * output_tokens
    ) / 1_000_000


def chat(user_id: int, messages: list[dict], max_tokens: int = 500) -> str:
    """Send the messages, log the call and return the answer."""
    settings = load_settings()
    answer = input_tokens = output_tokens = None
    try:
        answer, input_tokens, output_tokens = _call(settings, messages, max_tokens)
    finally:
        db.log_llm_call(
            {
                "user_id": user_id,
                "provider": settings.provider,
                "model": settings.model,
                "succeeded": answer is not None,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_usd": estimate_cost(settings, input_tokens, output_tokens),
            }
        )
    return answer


def _call(
    settings: Settings, messages: list[dict], max_tokens: int
) -> tuple[str, int | None, int | None]:
    if settings.provider == "fake":
        words = sum(len(m["content"].split()) for m in messages)
        return FAKE_ANSWER, words, len(FAKE_ANSWER.split())

    headers = {"Authorization": f"Bearer {settings.api_key}"} if settings.api_key else {}
    try:
        response = httpx.post(
            f"{settings.base_url.rstrip('/')}/chat/completions",
            headers=headers,
            json={
                "model": settings.model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": 0,
            },
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        body = response.json()
        answer = body["choices"][0]["message"]["content"]
        usage = body.get("usage") or {}
    except httpx.HTTPStatusError as exc:
        raise LLMError(
            f"The language model returned error {exc.response.status_code}."
        ) from exc
    except httpx.HTTPError as exc:
        raise LLMError("The language model could not be reached.") from exc
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMError("The language model sent an unreadable answer.") from exc
    if not answer:
        raise LLMError("The language model sent an empty answer.")
    return answer, usage.get("prompt_tokens"), usage.get("completion_tokens")
