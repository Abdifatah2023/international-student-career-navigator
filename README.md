# International Student Career Navigator

A web app that helps F-1 international students track OPT and STEM OPT deadlines, look up employers with visa sponsorship history, and get cited answers from official immigration pages, all in one dashboard.

FlyRank Internship · Backend Track · Capstone

> **Not legal advice.** Confirm any decision with your DSO or an immigration attorney. This project uses made-up demo data only.

## Status

| Milestone | State |
|---|---|
| M1. One-pager | Done: [docs/one-pager.md](docs/one-pager.md) |
| M2. Walking skeleton | Done: one OPT endpoint, since replaced by the deadline tracker |
| M3. Remaining features | Done: login, document checklist, deadline tracker, email reminders, employer lookup, LLM provider switch, cost log and cited Q&A |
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

You need Python 3.13 and Docker. Commands are for Windows PowerShell, run from the project folder. Full clean-machine steps will be added in M4.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env          # first time only; then set your own POSTGRES_PASSWORD in .env
docker compose up -d --wait     # database, test inbox, reminder job and language model
python -m scripts.seed          # loads employers and official pages (about a minute)
uvicorn app.main:app            # app: http://127.0.0.1:8000, API docs: /docs
python -m pytest                # needs the database running
```

Set the password before the first `docker compose up`. PostgreSQL keeps the password it was first created with, so changing `.env` later causes "password authentication failed".

If you already have a `.env` from an earlier version, compare it with `.env.example`: `COOKIE_SECURE=false` is needed for local http.

Use made-up details only.

### Email reminders

A cron container emails reminders 30, 7 and 1 day before each date. It runs daily at 08:00 New York time and once when it starts. If a run is missed, the next one catches up. No reminder is sent twice.

Emails go to a local test inbox at http://127.0.0.1:8025, not to real addresses. To run the job by hand, or as if it were another day:

```powershell
docker compose exec reminders python -m scripts.send_reminders
docker compose exec reminders python -m scripts.send_reminders --today 2027-04-24
```

A simulated day is saved as really sent, so use it only with demo accounts. After changing the code, rebuild with `docker compose up -d --build --wait`.

### Employer data

`data/employers_fy2023.csv` holds the 500 employers with the most decisions in the FY 2023 file from the [USCIS H-1B Employer Data Hub](https://www.uscis.gov/archive/h-1b-employer-data-hub-files). `scripts/build_employer_extract.py` made it by adding up each employer's rows.

The USCIS file is not a full year: it adds up to about 177,000 approvals, while [USCIS reported 386,318](https://www.uscis.gov/sites/default/files/document/reports/OLA_Signed_H-1B_Characteristics_Congressional_Report_FY2023.pdf) for FY 2023. The app says so next to every result.

### Cited Q&A

Answers come only from `data/official_pages.json`: the saved text of five USCIS and Study in the States pages, each with its link and the date it was read. The app never reads live pages. `scripts/build_pages.py` made the file from saved copies.

1. **Search:** `pgvector` finds passages by meaning and PostgreSQL full-text search finds them by keyword. Each finds passages the other misses.
2. **Answer:** the model may use only the four passages found.
3. **Check:** the app compares every sentence with the passages. It corrects wrong citations, and hides an answer that uses numbers or wording no passage has.

The check compares words, not meaning, so it can miss an error such as a dropped "not", or an answer that leaves out a condition like "only for STEM OPT". That is why the passages are always shown with the answer.

### Language model and cost log

`LLM_PROVIDER` picks the language model: `local` (default, free, no key), `hosted` (any service with an OpenAI-style API) or `fake` (a fixed answer, used by the tests). The settings are listed in `.env.example`.

The local model is [IBM Granite 4.0 Micro](https://huggingface.co/ibm-granite/granite-4.0-micro-GGUF) (Apache 2.0), run by [llama.cpp](https://github.com/ggml-org/llama.cpp) in Docker. A second small model, [nomic-embed-text](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5-GGUF) (Apache 2.0), powers the search. The first `docker compose up` downloads about 2.5 GB, so it can take a while. On a laptop without a graphics card, an answer takes about a minute.

Every call is logged with its model, tokens, estimated cost and time, including failed calls. Questions and answers are not stored.

## Future ideas

None yet. Ideas outside the five features go here instead of into the code.
