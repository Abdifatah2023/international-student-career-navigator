# International Student Career Navigator

A web app that helps F-1 international students track OPT and STEM OPT deadlines, look up employers with visa sponsorship history, and get cited answers from official immigration pages, all in one dashboard.

FlyRank Internship · Backend Track · Capstone · [One-pager](docs/one-pager.md) · [My 10x Solution](docs/My%2010x%20Solution%20-%20Cabdifataax%20Maxamuud.md)

> **Not legal advice.** Confirm any decision with your DSO or an immigration attorney. This project uses made-up demo data only.

## Features

1. **Deadline tracker:** works out OPT and STEM OPT filing windows and emails reminders 30, 7 and 1 day before each date.
2. **Document checklist:** private to each student, behind login.
3. **Employer lookup:** past H-1B approvals and denials from a USCIS file.
4. **Cited Q&A:** answers only from saved official pages, with links.
5. **Cost log:** every language model call with its model, tokens, estimated cost and time.

## The 5 concepts and where they live

| Concept | Main files | What to look for |
|---|---|---|
| 1. Relational data modeling in PostgreSQL | [`db/schema.sql`](db/schema.sql), [`app/db.py`](app/db.py) | Foreign keys, checks, generated columns; every query is parameterized |
| 2. Authentication and per-user authorization | [`app/auth.py`](app/auth.py), [`app/checklist.py`](app/checklist.py) | Argon2 password hashes, hashed session tokens; every query on personal data filters by `user_id` |
| 3. Scheduled background jobs | [`app/reminders.py`](app/reminders.py), [`scripts/send_reminders.py`](scripts/send_reminders.py), [`scripts/reminders.crontab`](scripts/reminders.crontab) | Daily cron job; `send_once` in `app/db.py` prevents duplicates |
| 4. RAG with citations | [`app/qa.py`](app/qa.py), [`scripts/seed.py`](scripts/seed.py) | Search by meaning and keyword, then a check of every sentence against its source |
| 5. LLM cost tracking with a swappable provider | [`app/llm.py`](app/llm.py), [`app/costs.py`](app/costs.py) | One place for all model calls; `LLM_PROVIDER` switches the provider |

## Run it on a clean machine

You need:

- [Git](https://git-scm.com/), [Python 3.13](https://www.python.org/) and [Docker Desktop](https://www.docker.com/products/docker-desktop/), with Docker running
- about 8 GB of free disk space, and at least 6 GB of memory for Docker
- ports 5433, 8000, 8025, 8081 and 8082 free

No accounts or API keys are needed. The commands are for Windows PowerShell.

**1. Get the code and install the Python packages**

```powershell
git clone https://github.com/Abdifatah2023/international-student-career-navigator.git
cd international-student-career-navigator
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```

If PowerShell refuses to run `activate`, first run `Set-ExecutionPolicy -Scope Process RemoteSigned`. On macOS or Linux, use `source .venv/bin/activate`, and `cp` instead of `copy` below.

**2. Create your settings file**

```powershell
copy .env.example .env
```

Open `.env` and change `POSTGRES_PASSWORD` to your own password, using letters and digits only. Do this before step 3: PostgreSQL keeps the password it first starts with.

**3. Start the services**

```powershell
docker compose up -d --wait
```

This starts the database, test inbox, reminder job and two local models. The first time, it downloads about 3 GB, so it can take a while.

**4. Load the demo data**

```powershell
python -m scripts.seed
```

This takes about a minute. It loads the employers, the official pages and a demo account.

**5. Start the app**

```powershell
uvicorn app.main:app
```

Open http://127.0.0.1:8000 and log in with `DEMO_EMAIL` and `DEMO_PASSWORD` from your `.env`. The API docs are at http://127.0.0.1:8000/docs.

**Run the tests** (step 3 must be done; the tests use their own temporary database and a fake model)

```powershell
python -m pytest
```

**Stop everything** with Ctrl+C, then `docker compose stop`. Your data is kept.

### If something goes wrong

| Problem | Fix |
|---|---|
| `No module named 'app'` | Run the command from the project folder. |
| `password authentication failed` | `POSTGRES_PASSWORD` changed after the first start. Put the old one back, or run `docker compose down -v` to start over. This deletes the database and the downloaded models. |
| `port is already allocated` | Another program uses one of the ports above. Stop it and try again. |
| The Q&A says the model could not be reached | Run `docker compose up -d --wait` and wait for it to finish. |

## 5-minute demo

Before you start: run `docker compose up -d --wait`, then `python -m scripts.seed` to reset the demo account, then start the app. Ask one question to warm up the model.

| Time | Do this | Point out |
|---|---|---|
| 0:00 | Log in with the demo account. Under **Ask about OPT rules**, ask "How many days can I be unemployed on OPT?" | An answer takes about a minute on a laptop, so let it run |
| 0:30 | Scroll up to **Deadlines**. Change the OPT recommendation to one day later and save | The last filing day moves too, and each date links to its USCIS source |
| 1:15 | Tick an item in the **Document checklist** | Each student sees only their own list |
| 1:45 | In a second terminal, run `docker compose exec reminders python -m scripts.send_reminders`, twice. Open http://127.0.0.1:8025 | One email arrives; the second run sends nothing |
| 2:45 | Search for "Walmart" under **Employer sponsorship history** | It finds "WAL MART ASSOCIATES INC", and the note says what the data leaves out |
| 3:15 | Go back to the answer | The source passages are shown with links |
| 4:00 | Ask "What is the best pizza in Chicago?" | The app says the pages do not cover it, instead of guessing |
| 4:30 | Reload the page and scroll to the **AI cost log** | Every call is listed with tokens and cost; the local model costs $0 |

## How it works

### Deadlines

The rules come from the [USCIS Policy Manual](https://www.uscis.gov/policy-manual/volume-2-part-f-chapter-5) and live in `app/deadline_rules.py`. Two points are not settled by that page, so the app makes a choice: it counts calendar days, and it shows the day before OPT ends as the last day to file for STEM OPT.

### Email reminders

The job runs daily at 08:00 New York time and once when its container starts. If a run is missed, the next one catches up. No reminder is sent twice.

Emails go to a local test inbox at http://127.0.0.1:8025, not to real addresses. To run the job as if it were another day:

```powershell
docker compose exec reminders python -m scripts.send_reminders --today 2027-04-24
```

A simulated day is saved as really sent, so use it only with demo accounts. After changing the code, rebuild the job with `docker compose up -d --build --wait`.

### Employer data

`data/employers_fy2023.csv` holds the 500 employers with the most decisions in the FY 2023 file from the [USCIS H-1B Employer Data Hub](https://www.uscis.gov/archive/h-1b-employer-data-hub-files). `scripts/build_employer_extract.py` made it by adding up each employer's rows.

The USCIS file is not a full year: it adds up to about 177,000 approvals, while [USCIS reported 386,318](https://www.uscis.gov/sites/default/files/document/reports/OLA_Signed_H-1B_Characteristics_Congressional_Report_FY2023.pdf) for FY 2023. The app says so next to every result.

### Cited Q&A

Answers come only from `data/official_pages.json`: the saved text of five USCIS and Study in the States pages, each with its link and the date it was read. The app never reads live pages. `scripts/build_pages.py` made the file from saved copies.

1. **Search:** `pgvector` finds passages by meaning and PostgreSQL full-text search finds them by keyword. Each finds passages the other misses.
2. **Answer:** the model may use only the four passages found.
3. **Check:** the app compares every sentence with the passages. It corrects wrong citations, and hides an answer that uses numbers or wording no passage has.

The check compares words, not meaning, so it can miss an error such as a dropped "not", or an answer that leaves out a condition like "only for STEM OPT". That is why the passages are always shown with the answer.

### Swapping the language model

`LLM_PROVIDER` in `.env` picks the model that writes the answers:

| Value | What it uses |
|---|---|
| `local` (default) | [IBM Granite 4.0 Micro](https://huggingface.co/ibm-granite/granite-4.0-micro-GGUF) on [llama.cpp](https://github.com/ggml-org/llama.cpp) in Docker: free, no key, questions stay on your computer |
| `hosted` | Any service with an OpenAI-style API. Set the URL, model, key and prices listed in `.env.example` |
| `fake` | A fixed answer, for the tests |

The search always uses the local [nomic-embed-text](https://huggingface.co/nomic-ai/nomic-embed-text-v1.5-GGUF) model. Both local models use the Apache 2.0 licence. Failed calls are logged too, and questions and answers are never stored.

## Project structure

| Folder | Purpose |
|---|---|
| `app/` | Application code, with the web page in `app/static/` |
| `db/` | Database schema |
| `data/` | Seed data |
| `scripts/` | Seed script, reminder job and the scripts that built the seed data |
| `tests/` | Tests |
| `docs/` | One-pager and overview |

## Known limits

- There is no password reset and no limit on login attempts. A public site would need both.
- Official pages change. The saved copies show the date they were read and must be refreshed by hand.
- The local model is small: it can give incomplete answers and takes about a minute on a laptop without a graphics card.

## Future ideas

None yet. Ideas outside the five features go here instead of into the code.
