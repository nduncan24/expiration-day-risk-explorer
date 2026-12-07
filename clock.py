"""The trading-day clock: turns "3:45 PM" into time to expiration in years.

Same-day SPX options (SPXW, PM-settled) stop trading and settle at the 4:00 PM ET close.
We measure time in TRADING minutes: one session runs 9:30 AM to 4:00 PM ET (390 minutes) and a
year has 252 sessions, so

    T (years) = minutes left to the close / (390 x 252) = minutes / 98,280.

Why this choice: the market only moves while it is open, so a minute of trading carries the same
risk all day. The implied volatility is backed out of each quote with this same T, so the
option's price, delta, gamma and theta do not depend on the convention. Two things do: the
annualized volatility number and vega, which is per point of that volatility. One trading-time
point equals about 2.31 points of the usual calendar-time volatility (see calendar_vol). The app
labels both "trading-time". See README, Method.
No Streamlit code here.
"""
from __future__ import annotations

from datetime import date, datetime, time
from math import sqrt

SESSION_MINUTES = 390          # 9:30 AM to 4:00 PM ET
SESSIONS_PER_YEAR = 252
MINUTES_PER_YEAR = SESSION_MINUTES * SESSIONS_PER_YEAR   # 98,280 trading minutes
CALENDAR_MINUTES_PER_YEAR = 365 * 24 * 60                 # 525,600 calendar minutes
OPEN = time(9, 30)
CLOSE = time(16, 0)

# Days the stock market closes early, at 1:00 PM ET (index options at 1:15 PM). The app's clock
# assumes a 4:00 PM close, so files from these days are refused. Source: NYSE Group holiday and
# early-closings calendars (press releases of Nov 2024 and Dec 2025); extend as NYSE adds years.
EARLY_CLOSES = frozenset({
    date(2025, 7, 3), date(2025, 11, 28), date(2025, 12, 24),
    date(2026, 11, 27), date(2026, 12, 24),
    date(2027, 11, 26),
    date(2028, 7, 3), date(2028, 11, 24),
})

# sigma_calendar^2 x (m / 525,600) = sigma_trading^2 x (m / 98,280) for the same m minutes left,
# so one trading-time volatility point is sqrt(525,600 / 98,280), about 2.31, calendar points.
VOL_TO_CALENDAR = sqrt(525_600 / 98_280)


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


def even_times(minutes_left: float) -> list[float]:
    """Evenly spaced clock times for the scenario map: now, then every hour on the hour to 4:00 PM.

    With less time left the step shrinks (30, 15, then 5 minutes) so there are always a few
    columns. Every column after the first is a round clock time, the same step apart; the last is
    the close (0 minutes left).
    """
    now = max(float(minutes_left), 0.0)
    for step in (60, 30, 15, 5):
        later = [float(m) for m in range(int(now // step) * step, -1, -step)
                 if m < now - step / 4 or (m == 0 and m < now)]       # no column a minute after now
        if len(later) >= 4 or step == 5:
            return [now] + later
    return [now]


def minutes_label(minutes_left: float) -> str:
    """Plain-English time left, e.g. '6 h 0 min', '45 min', 'at the close'."""
    m = int(round(max(minutes_left, 0)))
    if m == 0:
        return "at the close"
    h, mm = divmod(m, 60)
    return f"{h} h {mm} min" if h else f"{mm} min"


def calendar_vol(trading_vol: float) -> float:
    """The same volatility on the usual calendar-time basis (as VIX1D and most quote screens
    use): trading-time volatility x sqrt(525,600 / 98,280). Vega per trading-time point is the
    same factor larger than vega per calendar point; price, delta, gamma and theta are the same."""
    return trading_vol * VOL_TO_CALENDAR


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
