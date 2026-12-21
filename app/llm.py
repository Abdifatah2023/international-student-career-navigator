"""The only place that calls a language model, so every call is logged.

LLM_PROVIDER picks where calls go:
- local (default): the free model in compose.yaml, no key;
- hosted: any service with an OpenAI-style API;
- fake: a fixed answer with no network, for tests.

Search vectors always come from the local search model, whichever provider answers.
Stored vectors only work with questions turned into vectors by the same model.
"""

import hashlib
import math
import os
import re
from dataclasses import dataclass, field
from decimal import Decimal

import httpx

from app import db

TIMEOUT_SECONDS = 240  # a local model on a laptop can be slow
EMBED_MODEL = "nomic-embed-text-v1.5"
EMBED_SIZE = 768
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
        answer, input_tokens, output_tokens = _chat(settings, messages, max_tokens)
    finally:
        _log(user_id, settings, answer is not None, input_tokens, output_tokens)
    return answer


def embed_question(user_id: int, question: str) -> list[float]:
    """Turn a question into a search vector, and log the call."""
    settings = _embed_settings()
    vectors = tokens = None
    try:
        # The model was trained with these "search_..." labels in front of the text.
        vectors, tokens = _embed(settings, [f"search_query: {question}"])
    finally:
        _log(user_id, settings, vectors is not None, tokens, 0 if vectors else None)
    return vectors[0]


def embed_passages(texts: list[str]) -> list[list[float]]:
    """Used only by the seed script, so there is no user to log it for."""
    settings = _embed_settings()
    vectors = []
    for start in range(0, len(texts), 10):  # small batches stay under the timeout
        batch = [f"search_document: {text}" for text in texts[start : start + 10]]
        vectors += _embed(settings, batch)[0]
    return vectors


def _embed_settings() -> Settings:
    fake = os.environ.get("LLM_PROVIDER") == "fake"
    return Settings(
        "fake" if fake else "local",
        EMBED_MODEL,
        os.environ.get("EMBED_BASE_URL") or "http://127.0.0.1:8082/v1",
        input_price=Decimal(0),
        output_price=Decimal(0),
    )


def _log(
    user_id: int,
    settings: Settings,
    succeeded: bool,
    input_tokens: int | None,
    output_tokens: int | None,
) -> None:
    db.log_llm_call(
        {
            "user_id": user_id,
            "provider": settings.provider,
            "model": settings.model,
            "succeeded": succeeded,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": estimate_cost(settings, input_tokens, output_tokens),
        }
    )


def _post(settings: Settings, path: str, payload: dict) -> dict:
    headers = {"Authorization": f"Bearer {settings.api_key}"} if settings.api_key else {}
    try:
        response = httpx.post(
            f"{settings.base_url.rstrip('/')}/{path}",
            headers=headers,
            json={"model": settings.model, **payload},
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        raise LLMError(
            f"The language model returned error {exc.response.status_code}."
        ) from exc
    except httpx.HTTPError as exc:
        raise LLMError("The language model could not be reached.") from exc
    except ValueError as exc:
        raise LLMError("The language model sent an unreadable answer.") from exc


def _chat(
    settings: Settings, messages: list[dict], max_tokens: int
) -> tuple[str, int | None, int | None]:
    if settings.provider == "fake":
        words = sum(len(m["content"].split()) for m in messages)
        return FAKE_ANSWER, words, len(FAKE_ANSWER.split())

    body = _post(
        settings,
        "chat/completions",
        {"messages": messages, "max_tokens": max_tokens, "temperature": 0},
    )
    try:
        answer = body["choices"][0]["message"]["content"]
        usage = body.get("usage") or {}
    except (AttributeError, KeyError, IndexError, TypeError) as exc:
        raise LLMError("The language model sent an unreadable answer.") from exc
    if not answer:
        raise LLMError("The language model sent an empty answer.")
    return answer, usage.get("prompt_tokens"), usage.get("completion_tokens")


def _embed(settings: Settings, texts: list[str]) -> tuple[list[list[float]], int | None]:
    if settings.provider == "fake":
        return [_fake_vector(text) for text in texts], sum(len(t.split()) for t in texts)

    body = _post(settings, "embeddings", {"input": texts})
    try:
        vectors = [row["embedding"] for row in sorted(body["data"], key=lambda r: r["index"])]
        usage = body.get("usage") or {}
    except (AttributeError, KeyError, TypeError) as exc:
        raise LLMError("The search model sent an unreadable answer.") from exc
    if len(vectors) != len(texts) or any(len(v) != EMBED_SIZE for v in vectors):
        raise LLMError("The search model sent an unreadable answer.")
    return vectors, usage.get("prompt_tokens")


def _fake_vector(text: str) -> list[float]:
    """Texts that share words get similar vectors. Enough to test the search."""
    vector = [0.0] * EMBED_SIZE
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % EMBED_SIZE] += 1
    length = math.hypot(*vector) or 1
    return [value / length for value in vector]
