-- Applied on every app start, so each statement must be safe to repeat.

CREATE TABLE IF NOT EXISTS users (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email         TEXT NOT NULL UNIQUE CHECK (email = lower(email)),
    password_hash TEXT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Only a hash of the session token is stored, so a leaked table cannot be used to log in.
CREATE TABLE IF NOT EXISTS sessions (
    token_hash BYTEA PRIMARY KEY,
    user_id    BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS checklist_items (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    title      TEXT NOT NULL CHECK (char_length(title) BETWEEN 1 AND 200),
    source_url TEXT,
    done       BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS checklist_items_user_id_idx ON checklist_items (user_id);

-- One row per user. Deadlines are worked out from these dates, never stored,
-- so a rule change cannot leave old deadlines behind.
CREATE TABLE IF NOT EXISTS student_dates (
    user_id                  BIGINT PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    program_end_date         DATE,
    opt_recommendation_date  DATE,
    opt_end_date             DATE,
    stem_recommendation_date DATE
);

-- One row per reminder sent. The primary key is what stops duplicates. If a student
-- changes a date, deadline_date changes too, so reminders start again for the new date.
CREATE TABLE IF NOT EXISTS sent_reminders (
    user_id       BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    deadline_key  TEXT NOT NULL,
    deadline_date DATE NOT NULL,
    days_before   INTEGER NOT NULL,
    sent_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, deadline_key, deadline_date, days_before)
);

-- Loaded by scripts/seed.py from data/employers_fy2023.csv.
CREATE TABLE IF NOT EXISTS employers (
    name                 TEXT NOT NULL,
    fiscal_year          INTEGER NOT NULL,
    initial_approvals    INTEGER NOT NULL,
    initial_denials      INTEGER NOT NULL,
    continuing_approvals INTEGER NOT NULL,
    continuing_denials   INTEGER NOT NULL,
    -- Letters and digits only, so "Walmart" finds "WAL MART ASSOCIATES INC".
    search_name          TEXT NOT NULL GENERATED ALWAYS AS
                         (regexp_replace(lower(name), '[^a-z0-9]', '', 'g')) STORED,
    PRIMARY KEY (name, fiscal_year)
);

-- One row per LLM call, including failed ones. Questions and answers are not stored.
CREATE TABLE IF NOT EXISTS llm_calls (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id       BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    called_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    provider      TEXT NOT NULL,
    model         TEXT NOT NULL,
    succeeded     BOOLEAN NOT NULL,
    -- NULL means unknown, which is not the same as zero.
    input_tokens  INTEGER,
    output_tokens INTEGER,
    cost_usd      NUMERIC(14, 8)
);

CREATE INDEX IF NOT EXISTS llm_calls_user_id_idx ON llm_calls (user_id, id DESC);

-- Saved text of official pages, for the Q&A. Loaded by scripts/seed.py.
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS passages (
    id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title     TEXT NOT NULL,
    url       TEXT NOT NULL,
    read_on   DATE NOT NULL,
    heading   TEXT NOT NULL,
    text      TEXT NOT NULL,
    embedding VECTOR(768) NOT NULL,
    keywords  TSVECTOR NOT NULL GENERATED ALWAYS AS
              (to_tsvector('english', title || ' ' || heading || ' ' || text)) STORED
);
