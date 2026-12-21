"""Post-completion OPT filing window. Pure date logic: no database, no web.

Rules from the USCIS Policy Manual, Volume 2, Part F, Chapter 5 (section C):
- file no earlier than 90 days before the program end date;
- file no later than 60 days after the program end date;
- file no more than 30 days after the DSO enters the OPT recommendation in SEVIS.

The page does not say how to count days. This module counts calendar days.
"""

from dataclasses import dataclass
from datetime import date, timedelta

SOURCE_URL = "https://www.uscis.gov/policy-manual/volume-2-part-f-chapter-5"

DAYS_BEFORE_PROGRAM_END = 90
DAYS_AFTER_PROGRAM_END = 60
DAYS_AFTER_DSO_RECOMMENDATION = 30


class NoFilingWindowError(ValueError):
    """The two dates leave no day on which the student could file."""


@dataclass(frozen=True)
class FilingWindow:
    earliest: date
    latest: date


def opt_filing_window(
    program_end: date, dso_recommendation: date | None = None
) -> FilingWindow:
    """Return the first and last day to file. Both days are included."""
    earliest = program_end - timedelta(days=DAYS_BEFORE_PROGRAM_END)
    latest = program_end + timedelta(days=DAYS_AFTER_PROGRAM_END)

    if dso_recommendation is not None:
        # Filing follows the recommendation, so it can move either end inward.
        earliest = max(earliest, dso_recommendation)
        latest = min(
            latest,
            dso_recommendation + timedelta(days=DAYS_AFTER_DSO_RECOMMENDATION),
        )

    if earliest > latest:
        raise NoFilingWindowError(
            "These dates leave no valid filing window. Check them with your DSO."
        )
    return FilingWindow(earliest, latest)
