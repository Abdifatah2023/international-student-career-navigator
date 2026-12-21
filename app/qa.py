"""Cited Q&A over the saved official pages (retrieval-augmented generation).

1. Find the passages closest to the question, by meaning and by keywords.
2. Ask the language model to answer from those passages only.
3. Check every sentence against the passages. A small model sometimes cites the wrong
   one, so its citations are corrected, and an answer that no passage backs up is not
   shown at all.
"""

import re
from datetime import date
from itertools import chain, zip_longest
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from app import db, llm
from app.auth import CurrentUser

DISCLAIMER = "Not legal advice. Confirm with your DSO or an immigration attorney."
PASSAGES_USED = 4
# Below this, even the closest passage is about something else. The model is not asked.
MIN_SIMILARITY = 0.5
# Share of a sentence's words that must appear in the passage it cites.
MIN_SUPPORT = 0.6

# The pages and the model mix these, so both are written out before comparing.
SHORT_FORMS = {
    "DSO": "designated school official",
    "EAD": "employment authorization document",
    "OPT": "optional practical training",
    "CPT": "curricular practical training",
}

NOT_COVERED = "NOT IN SOURCES"
SYSTEM_PROMPT = f"""You answer questions from F-1 students using only the numbered sources.
Rules:
- Use only facts stated in the sources. Keep their wording and numbers.
- End every sentence with the number of its source, like [2].
- Use at most 3 short sentences.
- If the sources do not answer the question, reply only: {NOT_COVERED}"""

router = APIRouter(prefix="/api/questions", tags=["Q&A"])


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=5,
            max_length=300,
            pattern=r"^[^\x00-\x1f\x7f]+$",
        ),
    ]


class Sentence(BaseModel):
    text: str
    source: int  # number of the source that backs it up


class Source(BaseModel):
    number: int
    title: str
    heading: str
    text: str
    url: str
    read_on: date


class Answer(BaseModel):
    # not_covered: the saved pages do not answer this.
    # unverified: the model answered, but its answer failed the check, so only the
    # passages are returned.
    status: Literal["answered", "not_covered", "unverified"]
    sentences: list[Sentence]
    sources: list[Source]
    disclaimer: str = DISCLAIMER


def find_passages(user_id: int, question: str) -> list[dict]:
    by_meaning = db.passages_by_meaning(
        llm.embed_question(user_id, question), PASSAGES_USED
    )
    if not by_meaning:
        raise HTTPException(
            status_code=503, detail="No pages are loaded yet. Run the seed script."
        )
    if by_meaning[0]["similarity"] < MIN_SIMILARITY:
        return []
    by_keywords = db.passages_by_keywords(question, PASSAGES_USED)
    # Take turns between the two lists and skip repeats: each finds what the other misses.
    in_turn = chain.from_iterable(zip_longest(by_meaning, by_keywords))
    unique = {p["id"]: p for p in in_turn if p is not None}
    return list(unique.values())[:PASSAGES_USED]


def split_sentences(answer: str) -> list[tuple[str, list[int]]]:
    """Split into sentences without their [n] marks, and the numbers they cited."""
    # Move "... days. [1]" to "... days [1]." so the mark stays with its sentence.
    answer = re.sub(r"([.!?])\s*((?:\[\d+\]\s*)+)", r" \2\1 ", answer)
    result = []
    for part in re.split(r"\n+|(?<!U\.S\.)(?<=[.!?])\s+", answer):
        cited = [int(n) for n in re.findall(r"\[(\d+)\]", part)]
        text = " ".join(re.sub(r"\[\d+\]", "", part).split())
        text = re.sub(r"\s+([.,;:!?])", r"\1", text).lstrip("-* ")
        if re.search(r"[A-Za-z]", text):
            result.append((text, cited))
    return result


def support(sentence: str, passage: str) -> float:
    """How well a passage backs up a sentence, from 0 to 1.

    Every number in the sentence must be in the passage. Otherwise it is the share of
    the longer words found there. Only word beginnings are compared, so "applied"
    matches "apply". This cannot catch everything: a missing "not" would pass.
    """
    if not set(re.findall(r"\d+", sentence)) <= set(re.findall(r"\d+", passage)):
        return 0

    def words(text: str) -> set[str]:
        for short, full in SHORT_FORMS.items():
            text = re.sub(rf"\b{short}s?\b", full, text)
        return {w[:4] for w in re.findall(r"[a-z]{4,}", text.lower())}

    wanted = words(sentence)
    return len(wanted & words(passage)) / len(wanted) if wanted else 0


def check_citations(answer: str, passages: list[str]) -> list[Sentence] | None:
    """Give each sentence a source that backs it up, or return None if one has none."""
    checked = []
    for text, cited in split_sentences(answer):
        scores = {n: support(text, p) for n, p in enumerate(passages, start=1)}
        # Prefer the source the model named, if it holds up.
        best = max(scores, key=lambda n: (scores[n], n in cited))
        named = [n for n in cited if scores.get(n, 0) >= MIN_SUPPORT]
        source = max(named, key=scores.get) if named else best
        if scores[source] < MIN_SUPPORT:
            return None
        checked.append(Sentence(text=text, source=source))
    return checked or None


@router.post("", summary="Ask a question about the saved official pages")
def ask(body: Question, user: CurrentUser) -> Answer:
    try:
        passages = find_passages(user.id, body.question)
        if not passages:
            return Answer(status="not_covered", sentences=[], sources=[])
        numbered = "\n\n".join(
            f"[{n}] {p['title']}. {p['heading']}\n{p['text']}"
            for n, p in enumerate(passages, start=1)
        )
        reply = llm.chat(
            user.id,
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"Sources:\n\n{numbered}\n\nQuestion: {body.question}",
                },
            ],
            max_tokens=200,
        )
    except llm.LLMError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if NOT_COVERED in reply.upper():
        return Answer(status="not_covered", sentences=[], sources=[])

    sources = [Source(number=n, **p) for n, p in enumerate(passages, start=1)]
    sentences = check_citations(
        reply, [f"{p['title']} {p['heading']} {p['text']}" for p in passages]
    )
    if sentences is None:
        return Answer(status="unverified", sentences=[], sources=sources)
    used = {s.source for s in sentences}
    return Answer(
        status="answered",
        sentences=sentences,
        sources=[s for s in sources if s.number in used],
    )
