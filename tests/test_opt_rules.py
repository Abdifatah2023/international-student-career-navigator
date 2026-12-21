from datetime import date

import pytest

from app.opt_rules import NoFilingWindowError, opt_filing_window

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
