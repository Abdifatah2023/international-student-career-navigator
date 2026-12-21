# One-pager: International Student Career Navigator

FlyRank Internship · Backend Track · Capstone

## Problem

F-1 students who want to work in the US after graduating have to track strict filing windows, collect the right documents, and find employers that have sponsored visas before. The information is official and public, but it is spread across USCIS, Study in the States, school pages and spreadsheets. Piecing it together takes hours, and a missed window can cost a student their work authorization.

Examples of the rules a student has to track:

| Rule | Limit |
|---|---|
| File for post-completion OPT | From 90 days before to 60 days after the program end date |
| File after the DSO's OPT recommendation in SEVIS | Within 30 days |
| File for the STEM OPT extension | Up to 90 days before the current OPT ends, and within 60 days of the DSO's STEM OPT recommendation |
| Unemployment allowed | 90 days in total on post-completion OPT, 150 days in total with the STEM extension |

Source: [USCIS Policy Manual, Volume 2, Part F, Chapter 5](https://www.uscis.gov/policy-manual/volume-2-part-f-chapter-5). Checked through search results on 2026-12-20. The page itself must be re-read before these rules are coded.

## Users

- **Primary:** F-1 students in the US who are close to graduating or already on OPT or STEM OPT.
- **Not served:** employers, attorneys, school officials (DSOs), and people on other visa types.

## 10x claim

**From hours of scattered research to one dashboard, in minutes.**

| Task | Today | With the app |
|---|---|---|
| Work out my filing dates | Read several pages and count days by hand | Enter dates once, see every deadline |
| Remember the dates | Personal calendar, if I set it up | Automatic email reminders |
| Check an employer's sponsorship history | Export and filter a government spreadsheet | One search |
| Answer a rules question | Search, then judge which page to trust | An answer with links to the official source |

This is a target, not a measured result. To test it, I will time the same four tasks by hand and in the app, and report both times.

## The 5 concepts

| # | Concept | Where it shows up |
|---|---|---|
| 1 | Relational data modeling in PostgreSQL | Users, deadlines, checklist items, employers, source pages and cost log |
| 2 | Authentication and per-user authorization | Checklist and deadlines behind login; every query is limited to the logged-in user |
| 3 | Scheduled background jobs | Cron job that emails reminders and never sends the same one twice |
| 4 | Retrieval-augmented generation (RAG) with citations | Q&A over a small seeded set of official pages; every answer cites its source URLs |
| 5 | LLM cost tracking with a swappable provider | Every call logs model, tokens, estimated cost and timestamp; the provider is set by an environment variable |

## Non-goal

**This app does not give legal advice.** It shows official information with its source and tells students to confirm decisions with their DSO or an immigration attorney.

Also out of scope: real applicant data, filing with USCIS, live web scraping, an LLM evaluation framework, and a mobile app.
