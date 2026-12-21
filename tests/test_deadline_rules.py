from datetime import date

import pytest

from app.deadline_rules import (
    NoFilingWindowError,
    StudentDates,
    deadlines_for,
    opt_filing_window,
    stem_filing_window,
)

PROGRAM_END = date(2027, 5, 15)
FIRST_DAY = date(2027, 2, 14)  # 90 days before
LAST_DAY = date(2027, 7, 14)  # 60 days after


@pytest.mark.parametrize(
    "dso, earliest, latest",
    [
        pytest.param(None, FIRST_DAY, LAST_DAY, id="no recommendation yet"),
        pytest.param(date(2027, 4, 1), date(2027, 4, 1), date(2027, 5, 1), id="30-day limit"),
        pytest.param(date(2027, 2, 1), FIRST_DAY, date(2027, 3, 3), id="before window opens"),
        pytest.param(date(2027, 1, 15), FIRST_DAY, FIRST_DAY, id="30 days end on first day"),
        pytest.param(date(2027, 6, 14), date(2027, 6, 14), LAST_DAY, id="both limits agree"),
        pytest.param(date(2027, 7, 1), date(2027, 7, 1), LAST_DAY, id="60-day limit wins"),
        pytest.param(LAST_DAY, LAST_DAY, LAST_DAY, id="recommended on last day"),
    ],
)
def test_filing_window(dso, earliest, latest):
    window = opt_filing_window(PROGRAM_END, dso)
    assert (window.earliest, window.latest) == (earliest, latest)


@pytest.mark.parametrize("dso", [date(2027, 1, 14), date(2027, 7, 15)])
def test_no_window_one_day_outside_either_limit(dso):
    with pytest.raises(NoFilingWindowError):
        opt_filing_window(PROGRAM_END, dso)


def test_window_counts_leap_day():
    window = opt_filing_window(date(2028, 5, 15))
    assert window.earliest == date(2028, 2, 15)


OPT_END = date(2028, 6, 30)
STEM_FIRST = date(2028, 4, 1)  # 90 days before
STEM_LAST = date(2028, 6, 29)  # the day before OPT ends


@pytest.mark.parametrize(
    "dso, earliest, latest",
    [
        pytest.param(None, STEM_FIRST, STEM_LAST, id="no recommendation yet"),
        pytest.param(date(2028, 4, 10), date(2028, 4, 10), date(2028, 6, 9), id="60-day limit"),
        pytest.param(date(2028, 2, 1), STEM_FIRST, STEM_FIRST, id="60 days end on first day"),
        pytest.param(date(2028, 5, 20), date(2028, 5, 20), STEM_LAST, id="OPT end wins"),
        pytest.param(STEM_LAST, STEM_LAST, STEM_LAST, id="recommended on last day"),
    ],
)
def test_stem_filing_window(dso, earliest, latest):
    window = stem_filing_window(OPT_END, dso)
    assert (window.earliest, window.latest) == (earliest, latest)


@pytest.mark.parametrize("dso", [date(2028, 1, 31), OPT_END])
def test_no_stem_window_one_day_outside_either_limit(dso):
    with pytest.raises(NoFilingWindowError):
        stem_filing_window(OPT_END, dso)


def test_deadlines_only_cover_the_dates_given():
    assert deadlines_for(StudentDates()) == []
    stem_only = deadlines_for(StudentDates(opt_end_date=OPT_END))
    assert [d.key for d in stem_only] == ["stem_opens", "stem_closes"]


def test_deadlines_are_in_date_order():
    both = deadlines_for(StudentDates(program_end_date=PROGRAM_END, opt_end_date=OPT_END))
    assert [d.key for d in both] == ["opt_opens", "opt_closes", "stem_opens", "stem_closes"]
