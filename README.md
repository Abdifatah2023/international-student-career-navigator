# International Student Career Navigator

A web app that helps F-1 international students track OPT and STEM OPT deadlines, look up employers with visa sponsorship history, and get cited answers from official immigration pages, all in one dashboard.

FlyRank Internship · Backend Track · Capstone

> **Not legal advice.** Confirm any decision with your DSO or an immigration attorney. This project uses made-up demo data only.

## Status

| Milestone | State |
|---|---|
| M1. One-pager | Done: [docs/one-pager.md](docs/one-pager.md) |
| M2. Walking skeleton | Done: `POST /api/opt-timelines` |
| M3. Remaining features | In progress: login and document checklist done |
| M4. Run steps, seed script, demo path, concept map | Not started |
| M5. Overview document | Not started |

## Planned features

1. OPT and STEM OPT deadline tracker with email reminders
2. Per-user document checklist behind login
3. Employer sponsorship lookup from one dataset
4. Cited Q&A over a small seeded set of official immigration pages
5. Cost log for every LLM call

## Stack

Python and PostgreSQL, on free tiers or local tools only.

## Structure

| Folder | Purpose |
|---|---|
| `app/` | Application code |
| `db/` | Database schema |
| `data/` | Seed data |
| `scripts/` | Seed script and reminder job |
| `tests/` | Tests |
| `docs/` | One-pager and other documents |

## Running it

You need Python 3.13 and Docker. Commands are for Windows PowerShell. Full clean-machine steps will be added in M4.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env          # then set your own POSTGRES_PASSWORD in .env
docker compose up -d --wait     # PostgreSQL on port 5433
uvicorn app.main:app            # app: http://127.0.0.1:8000, API docs: /docs
python -m pytest                # needs the database running
```

If you already have a `.env` from an earlier version, compare it with `.env.example`: `COOKIE_SECURE=false` is needed for local http.

Use made-up details only. The OPT timeline endpoint is not behind login yet; that comes with the deadline tracker.

## Future ideas

None yet. Ideas outside the five features go here instead of into the code.
