"""The trading-day clock: turns "3:45 PM" into time to expiration in years.

Same-day SPX options (SPXW, PM-settled) stop trading and settle at the 4:00 PM ET close.
We measure time in TRADING minutes: one session runs 9:30 AM to 4:00 PM ET (390 minutes) and a
year has 252 sessions, so

    T (years) = minutes left to the close / (390 x 252) = minutes / 98,280.

Why this choice: the market only moves while it is open, so a minute of trading carries the same
risk all day. The implied volatility is backed out of each quote with this same T, so the
option's price and its Greeks do not depend on the convention; only the annualized volatility
number does (it is labeled "trading-time volatility" in the app). See README, Method.
No Streamlit code here.
"""
from __future__ import annotations

from datetime import datetime, time

SESSION_MINUTES = 390          # 9:30 AM to 4:00 PM ET
SESSIONS_PER_YEAR = 252
MINUTES_PER_YEAR = SESSION_MINUTES * SESSIONS_PER_YEAR   # 98,280 trading minutes
CALENDAR_MINUTES_PER_YEAR = 365 * 24 * 60                 # 525,600 calendar minutes
OPEN = time(9, 30)
CLOSE = time(16, 0)


def _minute_of_day(t: time) -> int:
    return t.hour * 60 + t.minute


def minutes_to_close(t: time | datetime) -> int:
    """Trading minutes from clock time t to the 4:00 PM close, between 0 and 390.

    Before the open the full session (390) is left; at or after the close, 0.
    """
    if isinstance(t, datetime):
        t = t.time()
    left = _minute_of_day(CLOSE) - _minute_of_day(t)
    return int(min(max(left, 0), SESSION_MINUTES))


def years(minutes_left: float) -> float:
    """Convert trading minutes left into years: minutes / 98,280. Negative inputs count as 0."""
    return max(float(minutes_left), 0.0) / MINUTES_PER_YEAR


def clock_time(minutes_left: float) -> time:
    """Clock time that leaves `minutes_left` trading minutes to the close (rounded to a minute)."""
    m = int(round(min(max(minutes_left, 0), SESSION_MINUTES)))
    total = _minute_of_day(CLOSE) - m
    return time(total // 60, total % 60)


def label(minutes_left: float) -> str:
    """Clock label such as '9:30 AM' or '3:55 PM' for a number of minutes left."""
    t = clock_time(minutes_left)
    hour = t.hour % 12 or 12
    return f"{hour}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def minutes_label(minutes_left: float) -> str:
    """Plain-English time left, e.g. '6 h 0 min', '45 min', 'at the close'."""
    m = int(round(max(minutes_left, 0)))
    if m == 0:
        return "at the close"
    h, mm = divmod(m, 60)
    return f"{h} h {mm} min" if h else f"{mm} min"


def rate_in_trading_time(annual_rate: float) -> float:
    """Restate an annual interest rate (or dividend yield) per TRADING year.

    Interest accrues on the calendar clock, while T counts trading minutes. Within one session
    every remaining minute is a real minute, so interest for m minutes is r x m / 525,600 calendar
    minutes. Writing that as r_trading x T with T = m / 98,280 gives
        r_trading = r x 98,280 / 525,600 (about 0.187 r).
    Using the annual r directly with trading-time T would charge 5.3 times too much interest.
    """
    return annual_rate * MINUTES_PER_YEAR / CALENDAR_MINUTES_PER_YEAR


def rate_from_trading_time(trading_rate: float) -> float:
    """Inverse of rate_in_trading_time: back to an annual (calendar) rate."""
    return trading_rate * CALENDAR_MINUTES_PER_YEAR / MINUTES_PER_YEAR


def per_minute(annual_rate_of_change: float) -> float:
    """Convert a change per year (such as theta) into a change per trading minute."""
    return annual_rate_of_change / MINUTES_PER_YEAR
