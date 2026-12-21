# My 10x Solution - Cabdifataax Maxamuud

**Project:** International Student Career Navigator
**Program:** FlyRank Internship, Backend Track capstone
**Code:** https://github.com/Abdifatah2023/international-student-career-navigator

> Not legal advice. The app shows official information with its source and tells students to confirm decisions with their DSO or an immigration attorney. It uses made-up demo data only.

## What problem am I solving?

F-1 students who want to work in the US after graduating have to manage a lot at once:

- **Strict filing windows.** Post-completion OPT can be filed from 90 days before to 60 days after the program end date, and within 30 days of the DSO's recommendation. The STEM OPT extension has its own window. A missed window can cost a student their work authorization.
- **Documents.** Each application needs a specific set of evidence, such as a recently signed I-20 and, for STEM OPT, a Form I-983 training plan.
- **Employers.** Students want to know which employers have sponsored visas before.
- **Rules questions.** The answers are on official pages, but students have to find the right page and trust it.

All of this information is public, but it is spread across USCIS, Study in the States, school pages and government spreadsheets. Putting it together takes hours, and mistakes are easy to make.

**Users:** F-1 students in the US who are close to graduating or already on OPT or STEM OPT.

## The 10x claim

**From hours of scattered research to one dashboard, in minutes.**

| Task | Today | With the app |
|---|---|---|
| Work out my filing dates | Read several pages and count days by hand | Enter dates once and see every deadline |
| Remember the dates | My own calendar, if I set it up | Automatic email reminders |
| Check an employer's sponsorship history | Export and filter a government spreadsheet | One search |
| Answer a rules question | Search, then judge which page to trust | An answer with links to the official source |

**This is a target, not a measured result.** I did not time these tasks by hand and in the app. To test it, I would time the same tasks both ways with several students.

## How did I implement it?

The app is a FastAPI backend with a PostgreSQL database and a simple web page. Everything runs locally with Docker and costs $0: no accounts or API keys are needed.

### The five features

1. **Deadline tracker with email reminders.** Students enter the dates they know, and the app works out their OPT and STEM OPT filing windows, each linked to the USCIS Policy Manual. A daily cron job emails reminders 30, 7 and 1 day before each date.
2. **Document checklist behind login.** New accounts start with a checklist taken from the official USCIS evidence list. Each student sees only their own data.
3. **Employer sponsorship lookup.** A search over the 500 employers with the most H-1B decisions in a USCIS data file. Searching "Walmart" finds "WAL MART ASSOCIATES INC".
4. **Cited Q&A.** Questions are answered only from five saved USCIS and Study in the States pages, with links and the date each page was read.
5. **Cost log.** Every language model call is recorded with its model, tokens, estimated cost and time.

### The five concepts

| Concept | How I used it | Where it lives |
|---|---|---|
| 1. Relational data modeling in PostgreSQL | Tables for users, sessions, checklist items, student dates, sent reminders, employers, passages and model calls. Foreign keys remove a user's data when the account is deleted, and checks stop bad data at the database. Every query is parameterized. | `db/schema.sql`, `app/db.py` |
| 2. Authentication and per-user authorization | Passwords are stored as Argon2 hashes and session tokens as SHA-256 hashes. Every query on personal data filters by the logged-in user, and another student's item gets the same "not found" as a missing one. Requests from other websites are blocked. | `app/auth.py`, `app/checklist.py`, `app/deadlines.py` |
| 3. Scheduled background jobs | A cron container runs the reminder job daily and once when it starts. A missed day is caught up on the next run. A database record of each sent reminder means the job never sends one twice, even when two copies run at once. | `app/reminders.py`, `scripts/send_reminders.py` |
| 4. RAG with citations | The search combines pgvector, which finds passages by meaning, with PostgreSQL full-text search, which finds them by keyword. The model answers only from those passages. The app then checks every sentence and number against them, corrects wrong citations, and hides answers it cannot match. | `app/qa.py`, `scripts/seed.py` |
| 5. LLM cost tracking with a swappable provider | All model calls go through one module, which logs every call, including failed ones. Unknown costs are shown as "unknown", never as $0. Questions and answers are not stored. | `app/llm.py`, `app/costs.py` |

### The swap reason

The brief asked for a $0 stack with a provider that can be swapped through an environment variable. `LLM_PROVIDER` in `.env` picks it:

- `local` (default): IBM Granite 4.0 Micro, run by llama.cpp in Docker. It is free, needs no key, and keeps students' questions on their own computer.
- `hosted`: any service with an OpenAI-style API, set by URL, model, key and prices. It is faster and stronger, but needs an account and sends questions to another company.
- `fake`: a fixed answer, so the tests never depend on a real model.

**Why the provider is swappable:** the right model depends on where the app runs. A student's laptop needs something free and private. A hosted version may want speed and quality and can pay for it. Tests need something predictable. Because only `app/llm.py` talks to a model, switching is one setting, and the cost log keeps working either way.

**Why I swapped Ollama for llama.cpp:** I first planned to run the local model with Ollama. Before downloading, I checked the sizes: Ollama's Docker image alone was a 3.5 GB download, and my disk had only 12 GB free. The official llama.cpp server image was 0.3 GB and offers the same OpenAI-style API, so only the default address and model name had to change. The swap was quick because the app was built to switch providers.

## How I checked it

- **Tests:** 128 automated tests cover the filing date limits, one student trying to reach another's data, duplicate reminders, failed model calls and the citation check. They run on a temporary database and a fake model.
- **Clean machine:** I followed the README in a fresh copy with an empty database. Setup took a few minutes, all tests passed and the demo path worked.
- **Real questions:** I asked the local model 11 questions. 7 were answered with a matching source and 3 were correctly reported as not covered by the pages. In the last one, the model made up a $410 filing fee that is in none of the passages, and the citation check stopped that answer from being shown.

## Limits

- **AI answers can leave out conditions.** Asked whether an employer needs E-Verify, the model answered "Yes" without saying this is only for STEM OPT. The page shows the source passages with every answer and warns about this.
- **Speed.** An answer took 40–80 seconds on my laptop, which has no graphics card.
- **Partial employer data.** The USCIS FY 2023 file adds up to about 177,000 approvals, while USCIS reported 386,318 for the year. The app says so next to every result.
- **Saved pages age.** Official pages change, so the saved copies show the date they were read and must be refreshed by hand.
- **Two rule choices.** The official page does not say how to count days or whether filing on the day OPT ends is in time. The app counts calendar days and shows the day before as the last day to file for STEM OPT.
- **Not production-ready.** There is no password reset and no limit on login attempts.

## Non-goals

No legal advice, no real applicant data, no filing with USCIS, no live web scraping, no LLM evaluation framework and no mobile app.
