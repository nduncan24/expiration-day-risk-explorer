"""Checks for the trading-day clock. References are the session times themselves (9:30 AM to
4:00 PM ET, 390 minutes) and hand arithmetic."""
from datetime import datetime, time

import pytest

from clock import (MINUTES_PER_YEAR, clock_time, even_times, label, minutes_label, minutes_to_close,
                   per_minute, rate_from_trading_time, rate_in_trading_time, years)


def test_session_constants():
    # 6.5 hours x 60 = 390 minutes; 390 x 252 sessions = 98,280 trading minutes a year
    assert MINUTES_PER_YEAR == 98_280


@pytest.mark.parametrize("clock,expected", [
    (time(9, 30), 390), (time(10, 0), 360), (time(12, 0), 240), (time(15, 0), 60),
    (time(15, 55), 5), (time(16, 0), 0),
    (time(8, 0), 390),     # before the open: the whole session is left
    (time(17, 30), 0),     # after the close: nothing left
])
def test_minutes_to_close(clock, expected):
    assert minutes_to_close(clock) == expected


def test_minutes_to_close_accepts_datetimes():
    assert minutes_to_close(datetime(2026, 11, 5, 14, 7)) == 113


def test_years():
    assert years(390) == pytest.approx(390 / 98_280)
    assert years(0) == 0.0
    assert years(-5) == 0.0


@pytest.mark.parametrize("minutes,text", [
    (390, "9:30 AM"), (360, "10:00 AM"), (240, "12:00 PM"), (5, "3:55 PM"), (0, "4:00 PM")])
def test_labels(minutes, text):
    assert label(minutes) == text


def test_clock_time_round_trip():
    for m in range(0, 391, 7):
        assert minutes_to_close(clock_time(m)) == m


def test_minutes_label():
    assert minutes_label(360) == "6 h 0 min"
    assert minutes_label(45) == "45 min"
    assert minutes_label(0) == "at the close"


def test_per_minute():
    # A theta of -98,280 per year is -1 per trading minute
    assert per_minute(-98_280) == pytest.approx(-1.0)


def test_interest_runs_on_the_calendar_clock():
    # Hand arithmetic: 6 hours of interest at 3.75% a year is 0.0375 x 360 / 525,600. Restated per
    # trading year, the rate times trading-time T must give exactly that.
    r = 0.0375
    assert rate_in_trading_time(r) * years(360) == pytest.approx(r * 360 / 525_600, rel=1e-12)
    assert rate_from_trading_time(rate_in_trading_time(r)) == pytest.approx(r)


def test_scenario_map_columns_are_evenly_spaced_clock_times():
    labels = [label(m) for m in even_times(360)]          # 10:00 AM
    assert labels == ["10:00 AM", "11:00 AM", "12:00 PM", "1:00 PM", "2:00 PM", "3:00 PM", "4:00 PM"]
    later = even_times(200)[1:]                                 # 12:40 PM: now, then on the hour
    assert [label(m) for m in later] == ["1:00 PM", "2:00 PM", "3:00 PM", "4:00 PM"]
    assert len({a - b for a, b in zip(later, later[1:])}) == 1        # one step between columns
    assert even_times(25)[1:] == [20.0, 15.0, 10.0, 5.0, 0.0]   # near the close: every 5 min
    assert even_times(301)[1] == 240.0                          # no column a minute after now
