-- Applied on every app start, so each statement must be safe to repeat.

CREATE TABLE IF NOT EXISTS opt_timelines (
    id                      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    program_end_date        DATE NOT NULL,
    dso_recommendation_date DATE,
    earliest_filing_date    DATE NOT NULL,
    latest_filing_date      DATE NOT NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (earliest_filing_date <= latest_filing_date)
);
