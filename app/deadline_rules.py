"""OPT and STEM OPT filing windows. Pure date logic: no database, no web.

Rules from the USCIS Policy Manual, Volume 2, Part F, Chapter 5 (section C),
read 2026-12-20:

Post-completion OPT
- file no earlier than 90 days before the program end date;
- file no later than 60 days after the program end date;
- file no more than 30 days after the DSO enters the OPT recommendation in SEVIS.

STEM OPT extension
- file up to 90 days before the current OPT work permit (EAD) expires;
- file no more than 60 days after the DSO enters the STEM OPT recommendation.

Two choices the page does not settle:
- it does not say how to count days, so this module counts calendar days;
- it does not say whether filing on the day OPT expires is in time, so the last
  STEM OPT day shown is the day before.
"""

from dataclasses import dataclass
from datetime import date, timedelta

SOURCE_URL = "https://www.uscis.gov/policy-manual/volume-2-part-f-chapter-5"
DISCLAIMER = "Not legal advice. Confirm your dates with your DSO."


class NoFilingWindowError(ValueError):
    """The dates leave no day on which the student could file."""


@dataclass(frozen=True)
class FilingWindow:
    earliest: date
    latest: date


@dataclass(frozen=True)
class StudentDates:
    """What the student enters. Every date is optional."""

    program_end_date: date | None = None
    opt_recommendation_date: date | None = None
    opt_end_date: date | None = None
    stem_recommendation_date: date | None = None


@dataclass(frozen=True)
class Deadline:
    key: str
    label: str
    date: date
    source_url: str = SOURCE_URL


def _limit_by_recommendation(
    name: str, window: FilingWindow, recommendation: date | None, days: int
) -> FilingWindow:
    """Filing follows the recommendation, so it can move either end inward."""
    if recommendation is not None:
        window = FilingWindow(
            max(window.earliest, recommendation),
            min(window.latest, recommendation + timedelta(days=days)),
        )
    if window.earliest > window.latest:
        raise NoFilingWindowError(
            f"These {name} dates leave no valid filing window. Check them with your DSO."
        )
    return window


def opt_filing_window(
    program_end: date, recommendation: date | None = None
) -> FilingWindow:
    """First and last day to file for post-completion OPT, both included."""
    window = FilingWindow(
        program_end - timedelta(days=90), program_end + timedelta(days=60)
    )
    return _limit_by_recommendation("OPT", window, recommendation, days=30)


def stem_filing_window(
    opt_end: date, recommendation: date | None = None
) -> FilingWindow:
    """First and last day to file for the STEM OPT extension, both included."""
    window = FilingWindow(opt_end - timedelta(days=90), opt_end - timedelta(days=1))
    return _limit_by_recommendation("STEM OPT", window, recommendation, days=60)


def deadlines_for(dates: StudentDates) -> list[Deadline]:
    """Every deadline that can be worked out from the dates given, earliest first."""
    deadlines = []
    if dates.program_end_date:
        window = opt_filing_window(dates.program_end_date, dates.opt_recommendation_date)
        deadlines += [
            Deadline("opt_opens", "First day to file for OPT", window.earliest),
            Deadline("opt_closes", "Last day to file for OPT", window.latest),
        ]
    if dates.opt_end_date:
        window = stem_filing_window(dates.opt_end_date, dates.stem_recommendation_date)
        deadlines += [
            Deadline("stem_opens", "First day to file for STEM OPT", window.earliest),
            Deadline("stem_closes", "Last day to file for STEM OPT", window.latest),
        ]
    return sorted(deadlines, key=lambda d: d.date)
