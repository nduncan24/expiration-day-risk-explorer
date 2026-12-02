"""Positions and scenarios: what a position is worth, and how sensitive it is, if the index moves
and the clock runs toward the 4:00 PM close.

A Position is one or more option legs (a single call, a spread, a straddle, an iron condor).
Every leg keeps its own implied volatility as the clock runs and the index moves ("sticky
strike", Hull Ch. 20), unless a scenario shifts all volatilities by the same amount.

Units returned (the app shows the same units):
    value, pnl           $ for the whole position (per-unit price x 100 x contracts x sign)
    delta                $ per 1-point index move (position "dollar delta")
    gamma                change in that $ delta per 1-point move
    theta_per_min        $ per trading minute of time passing
    vega_per_pt          $ per 1 volatility point (e.g. 16% -> 17%)
Scenario numbers are MODELED, not observed; the app labels them. No Streamlit code.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

import clock
from pricing import greeks, intrinsic, price

MULTIPLIER = 100                     # one SPX contract = $100 x the index
SIDES = ("long", "short")


@dataclass(frozen=True)
class Leg:
    kind: str                        # "call" or "put"
    side: str                        # "long" (bought) or "short" (sold / written)
    strike: float
    contracts: int                   # a positive whole number
    entry: float                     # premium per unit paid (long) or received (short)
    iv: float                        # this strike's implied volatility (trading-time, decimal)

    def __post_init__(self):
        if self.kind not in ("call", "put"):
            raise ValueError("kind must be 'call' or 'put'")
        if self.side not in SIDES:
            raise ValueError("side must be 'long' or 'short'")
        if int(self.contracts) != self.contracts or self.contracts < 1:
            raise ValueError("contracts must be a whole number of at least 1")
        if self.strike <= 0 or self.entry < 0 or not np.isfinite(self.iv) or self.iv <= 0:
            raise ValueError("strike and implied volatility must be positive, premium non-negative")

    @property
    def sign(self) -> int:
        return 1 if self.side == "long" else -1

    @property
    def scale(self) -> float:
        """$ per 1.00 of per-unit option price, signed: +100 x contracts long, -100 x short."""
        return self.sign * MULTIPLIER * self.contracts

    def label(self) -> str:
        verb = "Buy" if self.side == "long" else "Sell"
        n = f"{self.contracts} x " if self.contracts > 1 else ""
        return f"{verb} {n}{self.strike:,.0f} {self.kind}"


@dataclass
class Position:
    legs: list[Leg]
    name: str = "Position"

    def __post_init__(self):
        if not self.legs:
            raise ValueError("a position needs at least one leg")

    @property
    def net_premium(self) -> float:
        """$ paid up front (positive) or received (negative) for the whole position."""
        return float(sum(leg.entry * leg.scale for leg in self.legs))

    @property
    def strikes(self) -> list[float]:
        return sorted({leg.strike for leg in self.legs})


@dataclass(frozen=True)
class Market:
    """The market the position lives in, taken from the quote snapshot (chain.Chain)."""
    spot: float
    minutes_left: int
    r_eff: float                     # rates per trading year (clock.rate_in_trading_time)
    q_eff: float

    @classmethod
    def from_chain(cls, c) -> "Market":
        return cls(spot=c.spot, minutes_left=c.minutes_left, r_eff=c.r_eff, q_eff=c.q_eff)


# ---------------------------------------------------------------------------------------------
# Evaluating a position
# ---------------------------------------------------------------------------------------------

def evaluate(pos: Position, mkt: Market, S=None, minutes=None, vol_shift: float = 0.0) -> dict:
    """Value, P&L and Greeks of the whole position at index level(s) S and minutes left.

    S and minutes default to the snapshot (now) and may be numbers or same-shaped arrays.
    vol_shift adds the same amount to every leg's volatility (0.01 = one volatility point).
    """
    S = np.asarray(mkt.spot if S is None else S, dtype=float)
    m = np.asarray(mkt.minutes_left if minutes is None else minutes, dtype=float)
    if np.any(m < 0):
        raise ValueError("minutes left cannot be negative")
    S, m = np.broadcast_arrays(S, m)
    T = m / clock.MINUTES_PER_YEAR
    out = {k: np.zeros(S.shape) for k in ("value", "delta", "gamma", "theta_per_min", "vega_per_pt")}
    for leg in pos.legs:
        vol = max(leg.iv + vol_shift, 1e-4)
        g = greeks(leg.kind, S, leg.strike, T, vol, mkt.r_eff, mkt.q_eff)
        out["value"] += np.asarray(g["price"]) * leg.scale
        out["delta"] += np.asarray(g["delta"]) * leg.scale
        out["gamma"] += np.asarray(g["gamma"]) * leg.scale
        out["theta_per_min"] += clock.per_minute(np.asarray(g["theta"])) * leg.scale
        out["vega_per_pt"] += np.asarray(g["vega"]) / 100 * leg.scale
    out["pnl"] = out["value"] - pos.net_premium
    return {k: (float(v) if v.ndim == 0 else v) for k, v in out.items()}


def value_split(pos: Position, mkt: Market) -> dict:
    """Value now split into intrinsic value (worth if settled at today's index) and time value."""
    v = evaluate(pos, mkt)["value"]
    intr = sum(float(intrinsic(leg.kind, mkt.spot, leg.strike)) * leg.scale for leg in pos.legs)
    return {"value": v, "intrinsic": intr, "time_value": v - intr}


def expected_move(spot: float, vol: float, minutes_left: float) -> float:
    """One standard deviation of the index over the time left, in points: S x sigma x sqrt(T)."""
    return float(spot * vol * np.sqrt(clock.years(minutes_left)))


def prob_above(levels, spot: float, minutes_left: float, r_eff: float, q_eff: float, smile_vol,
               h: float = 0.05) -> np.ndarray:
    """Risk-neutral probability that the index closes above each level, read off the smile.

    A call spread with strikes K - h and K + h, scaled by 1 / (2h), pays about $1 if the index
    closes above K. Its price grown at the risk-free rate is the probability:
        P(S_T > K) = -e^(rT) dC/dK      (Breeden-Litzenberger; Hull Ch. 20, implied distributions)
    Each call is priced at its own smile volatility, so the skew is included. With a flat smile
    this equals N(d2) (Hull Ch. 15). r_eff, q_eff: rates per trading year (clock.rate_in_trading_time);
    smile_vol: function of strike giving the trading-time volatility. Returns values in [0, 1].
    """
    K = np.atleast_1d(np.asarray(levels, dtype=float))
    T = clock.years(minutes_left)
    if T <= 0:
        return (spot > K).astype(float)
    up = price("call", spot, K + h, T, smile_vol(K + h), r_eff, q_eff)
    dn = price("call", spot, K - h, T, smile_vol(K - h), r_eff, q_eff)
    return np.clip(-np.exp(r_eff * T) * (np.asarray(up) - np.asarray(dn)) / (2 * h), 0.0, 1.0)


def prob_profit(pos: "Position", spot: float, minutes_left: float, r_eff: float, q_eff: float,
                smile_vol) -> float:
    """Risk-neutral probability that the position shows a profit (> $0) at the 4:00 PM settlement.

    Profit at the close is a straight line between strikes, so its sign can only change at the
    exact break-evens (payoff_stats). The probability is the sum, over the stretches between
    break-evens where profit is positive, of P(close above the lower end) - P(close above the
    upper end), with P from prob_above. Not a forecast: risk-neutral probabilities also price how
    much investors pay to insure against moves.
    """
    edges = [0.0] + list(payoff_stats(pos).breakevens) + [np.inf]

    def above(x: float) -> float:
        if x <= 0:
            return 1.0
        if np.isinf(x):
            return 0.0
        return float(prob_above([x], spot, minutes_left, r_eff, q_eff, smile_vol)[0])

    total = 0.0
    for a, b in zip(edges[:-1], edges[1:]):
        inside = (a + b) / 2 if np.isfinite(b) else a + 1.0
        if payoff(pos, [inside])["profit"][0] > 1e-9:
            total += above(a) - above(b)
    return float(min(max(total, 0.0), 1.0))


# ---------------------------------------------------------------------------------------------
# Tables behind the charts
# ---------------------------------------------------------------------------------------------

def level_grid(spot: float, half_width: float, points: int = 241) -> np.ndarray:
    return np.linspace(spot - half_width, spot + half_width, points)


def minute_grid(minutes_now: int, step: int = 1) -> np.ndarray:
    """Minutes left from now to the close (inclusive), counting down."""
    return np.arange(int(minutes_now), -1, -step) if minutes_now > 0 else np.array([0])


def across_levels(pos: Position, mkt: Market, levels, minutes: float, vol_shift=0.0) -> pd.DataFrame:
    """Value, P&L and Greeks across index levels at one clock time."""
    res = evaluate(pos, mkt, S=np.asarray(levels, float), minutes=minutes, vol_shift=vol_shift)
    df = pd.DataFrame({"level": np.asarray(levels, float), **res})
    df["minutes_left"] = minutes
    df["clock"] = clock.label(minutes)
    return df


def across_time(pos: Position, mkt: Market, level: float | None = None, step: int = 1,
                vol_shift=0.0) -> pd.DataFrame:
    """Value, P&L and Greeks from now to the close with the index held at `level` (default: now)."""
    mins = minute_grid(mkt.minutes_left, step)
    if mins[-1] != 0:
        mins = np.append(mins, 0)
    S = mkt.spot if level is None else level
    res = evaluate(pos, mkt, S=np.full(mins.shape, S, dtype=float), minutes=mins, vol_shift=vol_shift)
    df = pd.DataFrame({"minutes_left": mins, **res})
    df["clock"] = [clock.label(x) for x in mins]
    return df


def scenario_grid(pos: Position, mkt: Market, moves, minutes_list, vol_shift=0.0) -> pd.DataFrame:
    """P&L ($) for each index move (rows, in points from now) at each clock time (columns)."""
    moves = np.asarray(moves, dtype=float)
    data = {}
    for m in minutes_list:
        data[clock.label(m)] = evaluate(pos, mkt, S=mkt.spot + moves, minutes=m,
                                        vol_shift=vol_shift)["pnl"]
    return pd.DataFrame(data, index=pd.Index(moves, name="move"))


def surface(pos: Position, mkt: Market, levels, minutes_list, field_name: str = "gamma",
            vol_shift=0.0) -> np.ndarray:
    """2-D array [time, level] of one output, for a 3-D view (rows follow minutes_list)."""
    L, M = np.meshgrid(np.asarray(levels, float), np.asarray(minutes_list, float))
    return evaluate(pos, mkt, S=L, minutes=M, vol_shift=vol_shift)[field_name]


# ---------------------------------------------------------------------------------------------
# Payoff at the 4:00 PM settlement (exact, piecewise linear)
# ---------------------------------------------------------------------------------------------

def payoff(pos: Position, levels) -> dict:
    """Settlement value and profit of the position for closing index level(s), in $."""
    levels = np.asarray(levels, dtype=float)
    value = sum(np.asarray(intrinsic(leg.kind, levels, leg.strike)) * leg.scale for leg in pos.legs)
    value = np.asarray(value, dtype=float)
    return {"payoff": value, "profit": value - pos.net_premium}


@dataclass
class PayoffStats:
    max_profit: float                 # np.inf if unlimited
    max_loss: float                   # most negative profit; -np.inf if unlimited
    breakevens: list[float] = field(default_factory=list)
    unlimited_profit: bool = False
    unlimited_loss: bool = False


def payoff_stats(pos: Position) -> PayoffStats:
    """Exact maximum profit, maximum loss and break-even closing levels.

    Profit at settlement is piecewise linear in the closing level with kinks only at the strikes,
    so it is enough to evaluate it at 0, at every strike, and to look at the slope above the
    highest strike (positive slope = unlimited profit, negative = unlimited loss). Break-evens are
    the exact zeros of each linear piece. Never read off a chart grid.
    """
    ks = pos.strikes
    pts = np.array([0.0] + ks)
    prof = payoff(pos, pts)["profit"]
    top = ks[-1]
    slope = float(payoff(pos, [top + 1.0])["profit"][0] - payoff(pos, [top])["profit"][0])
    stats = PayoffStats(max_profit=float(np.max(prof)), max_loss=float(np.min(prof)))
    if slope > 1e-9:
        stats.unlimited_profit, stats.max_profit = True, float("inf")
    if slope < -1e-9:
        stats.unlimited_loss, stats.max_loss = True, float("-inf")

    zeros: list[float] = []
    for (x0, y0), (x1, y1) in zip(zip(pts[:-1], prof[:-1]), zip(pts[1:], prof[1:])):
        if y0 == 0:
            zeros.append(float(x0))
        elif y0 * y1 < 0:
            zeros.append(float(x0 + (x1 - x0) * (0 - y0) / (y1 - y0)))
    if prof[-1] == 0 and abs(slope) > 1e-9:
        zeros.append(float(pts[-1]))
    if abs(slope) > 1e-9 and prof[-1] * slope < 0:
        zeros.append(float(top - prof[-1] / slope))
    # Flat stretches at zero would give many zeros; keep distinct, sorted values
    stats.breakevens = sorted({round(z, 6) for z in zeros if z > 0})
    return stats


# ---------------------------------------------------------------------------------------------
# Strategy templates built from the chain's quotes
# ---------------------------------------------------------------------------------------------

STRATEGIES = {
    "Single option": "One call or put, bought or sold.",
    "Vertical spread": "Buy one strike, sell another of the same type: a capped bet on direction.",
    "Straddle": "A call and a put at the same strike: a bet on a big move either way.",
    "Strangle": "An out-of-the-money put and call: a cheaper bet on a big move.",
    "Iron condor": "Sell a put spread and a call spread: a defined-risk bet the index stays in a range.",
    "Butterfly": "Long one low and one high strike, short two in the middle: a bet the index pins a level.",
}


def fill_price(row, side: str, fill: str = "mid") -> float:
    """Premium per unit for one leg: the mid-quote, or the realistic fill when paying the
    spread (buy at the ask, sell at the bid)."""
    if fill == "mid":
        return float(row["mid"])
    return float(row["ask"] if side == "long" else row["bid"])


def leg_from_chain(c, kind: str, side: str, strike: float, contracts: int = 1,
                   fill: str = "mid") -> Leg:
    """A leg priced from the chain. If the quote at this strike is unusable (no bid, crossed),
    raise a ValueError with the reason, so the app can say so instead of inventing a price."""
    row = c.row(kind, strike)
    if not np.isfinite(row["mid"]) or not np.isfinite(row["iv"]):
        reason = row["flag"] or "no usable quote"
        raise ValueError(f"The {strike:,.0f} {kind} has {reason}, so it cannot be priced.")
    return Leg(kind, side, float(strike), int(contracts), fill_price(row, side, fill), float(row["iv"]))


def build_strategy(c, name: str, *, kind: str = "call", side: str = "long", center: float,
                   width: float = 20.0, contracts: int = 1, fill: str = "mid") -> Position:
    """Build a strategy around a center strike from the chain's quotes.

    width: distance in index points between neighboring strikes of the strategy.
    side: "long" builds the structure as Hull Ch. 12 names it: a long straddle or strangle, a
    long butterfly, a debit vertical (bull call or bear put spread), and an iron condor that
    SELLS the inner strikes and buys the outer ones (a bet on a small move). "short" flips every
    leg (a short straddle, a credit vertical, a reverse iron condor, and so on).
    """
    def L(k, s, K, n=contracts):
        return leg_from_chain(c, k, s, K, n, fill)

    flip = {"long": "short", "short": "long"}
    s1, s2 = side, flip[side]
    if name == "Single option":
        legs = [L(kind, side, center)]
    elif name == "Vertical spread":
        # Bull call spread (calls) or bear put spread (puts) when bought: buy the nearer strike
        far = center + width if kind == "call" else center - width
        legs = [L(kind, s1, center), L(kind, s2, far)]
    elif name == "Straddle":
        legs = [L("call", s1, center), L("put", s1, center)]
    elif name == "Strangle":
        legs = [L("put", s1, center - width), L("call", s1, center + width)]
    elif name == "Iron condor":
        # Sold as named: short put spread below, short call spread above (Hull Ch. 12)
        legs = [L("put", s1, center - 2 * width), L("put", s2, center - width),
                L("call", s2, center + width), L("call", s1, center + 2 * width)]
    elif name == "Butterfly":
        legs = [L(kind, s1, center - width), L(kind, s2, center, 2 * contracts),
                L(kind, s1, center + width)]
    else:
        raise ValueError(f"unknown strategy {name!r}")
    return Position(legs=legs, name=name)


def flipped(pos: Position) -> Position:
    """The opposite position (every leg's side swapped). Position + flipped = no position."""
    flip = {"long": "short", "short": "long"}
    return Position([replace(l, side=flip[l.side]) for l in pos.legs], name=f"Opposite of {pos.name}")
