# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

FastAPI + PostgreSQL (pgvector) app that helps F-1 students track OPT/STEM OPT deadlines, keep a document checklist, look up H-1B employers and ask cited questions about official pages. The frontend is plain HTML/CSS/JS in `app/static/`, with no build step.

## Commands

Python 3.13 in `.venv`. Run everything from the repo root, or `app` will not import. No linter or formatter is configured.

```powershell
.venv\Scripts\activate
pip install -r requirements-dev.txt

docker compose up -d --wait           # all services; first run downloads about 3 GB
docker compose up -d --wait db        # enough for the tests
python -m scripts.seed                # employers, passages, demo account; needs db and embed
uvicorn app.main:app --reload         # http://127.0.0.1:8000, API docs at /docs

python -m pytest
python -m pytest tests/test_qa.py::test_answer_cites_an_official_page

docker compose up -d --build --wait   # after changing code the reminder job uses
docker compose exec reminders python -m scripts.send_reminders [--today YYYY-MM-DD]
```

- Settings come from `.env` (copy `.env.example`). `POSTGRES_PASSWORD` is fixed when the volume is first created; resetting it needs `docker compose down -v`, which deletes the database and downloaded models.
- Local ports: Postgres 5433, chat model 8081, embedding model 8082, Mailpit inbox 8025.
- Without the database, tests that use the `client` or `new_user` fixture fail with connection errors; pure ones such as `tests/test_deadline_rules.py` still pass.
- `--today` records reminders as really sent, so use it only with demo accounts.

## Architecture

Each feature is a module in `app/` with its own `APIRouter` and Pydantic models, registered in `app/main.py`. The static mount at `/` must stay last there. Three modules are deliberate chokepoints:

- **`app/db.py` holds all runtime SQL.** Functions open their own connection and return dict rows. Queries on personal data take `user_id` and filter by it. Routes get the user from `CurrentUser` (`app/auth.py`), and another user's item returns the same 404 as a missing one.
- **`app/llm.py` makes all model calls**, so every user call is logged to `llm_calls`, including failures. An unknown cost is `NULL`, never 0. Questions and answers are never stored. `LLM_PROVIDER` (`local`, `hosted`, `fake`) selects only the chat model: embeddings always use the local model (or the fake one), because stored vectors only match questions embedded by the same model. Changing the embedding model means updating `EMBED_SIZE`, `VECTOR(768)` in the schema, and reseeding.
- **`app/deadline_rules.py` is pure date logic** with no database or web code. Both the API (`app/deadlines.py`) and the reminder job (`app/reminders.py`) use it. Deadlines are computed from `student_dates` and never stored.

**Schema:** `db/schema.sql` runs on every app start, seed and reminder run, so each statement must be safe to repeat. There is no migration tool: editing a `CREATE TABLE IF NOT EXISTS` does not change an existing table, so add an idempotent `ALTER TABLE` too.

**Reminders:** the `reminders` container runs `scripts/send_reminders.py` at start and daily by cron, from a copy of `app/`, `db/` and `scripts/` built into its image. `db.send_once` inserts into `sent_reminders` and sends the email in one transaction, so a failed send rolls back and is retried, and concurrent jobs do not send duplicates. Keep the send inside that transaction.

**Cited Q&A (`app/qa.py`):** embed the question, stop with `not_covered` if the best similarity is below `MIN_SIMILARITY`, interleave vector and full-text results into 4 passages, ask the model, then check each sentence against the passages. Wrong citations are corrected; if any sentence has no support, the answer is withheld as `unverified` and only the passages are returned. The check compares words and numbers, not meaning.

**Seed data:** the app never reads live pages. `data/official_pages.json` and `data/employers_fy2023.csv` were generated once by `scripts/build_pages.py` and `scripts/build_employer_extract.py`. Employer search normalizes names in two places that must match: `search_name` in `db/schema.sql` and `search` in `app/employers.py`.

## Tests

`tests/conftest.py` creates a temporary database on the dev Postgres server and forces `LLM_PROVIDER=fake`. The database is shared for the whole session, so tests isolate themselves by registering fresh users with `new_user`. To control a model reply, monkeypatch `llm._chat` (see `model_says` in `tests/test_qa.py`), which keeps search, checking and logging real.

## Project constraints

- Scope is the five features in the README. Other ideas go under "Future ideas" there, not into the code.
- Out of scope per `docs/one-pager.md`: legal advice, real applicant data, filing with USCIS, live scraping, an LLM evaluation framework and a mobile app.
- Must run locally at $0 with no accounts or API keys. Demo data is made up, and the seed script only accepts a `DEMO_EMAIL` ending in `@example.com`.
- Immigration rules shown to students cite their official source and carry the "not legal advice" disclaimer.
