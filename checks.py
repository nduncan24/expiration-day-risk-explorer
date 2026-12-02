"""Live checks shown in the app's "Quotes & checks" tab.

The tests in tests/ verify the code once, against fixed references. These checks run on whatever
quote file is loaded, so a user can see, for THIS file and THIS position, whether the numbers hang
together. Each check states what it compares and passes, warns, or is not available.
No Streamlit code.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import exp

import numpy as np

import clock
from scenarios import Market, Position, evaluate, payoff

PASS, WARN, FAIL, NA = "pass", "warn", "fail", "n/a"


@dataclass
class Check:
    name: str
    status: str
    result: str                       # the number(s), in plain English
    reference: str                    # what it was compared with and why that is independent


def monte_carlo_value(pos: Position, mkt: Market, n_paths: int = 200_000, seed: int = 8615,
                      vol_shift: float = 0.0) -> tuple[float, float]:
    """Value the position by simulation (Hull Ch. 21; course Module 10): draw the index at the
    close under the risk-neutral lognormal model, one volatility per leg, and average the
    discounted payoffs. Returns (value in $, standard error in $).

    Each leg is simulated with its own volatility, so the same normal draws are reused across
    legs (the legs share one index path).
    """
    T = clock.years(mkt.minutes_left)
    if T <= 0:
        return float(payoff(pos, [mkt.spot])["payoff"][0]), 0.0
    rng = np.random.default_rng(seed)
    z = rng.standard_normal(n_paths)
    total = np.zeros(n_paths)
    disc = exp(-mkt.r_eff * T)
    for leg in pos.legs:
        vol = max(leg.iv + vol_shift, 1e-4)
        ST = mkt.spot * np.exp((mkt.r_eff - mkt.q_eff - 0.5 * vol**2) * T + vol * np.sqrt(T) * z)
        pay = np.maximum(ST - leg.strike, 0) if leg.kind == "call" else np.maximum(leg.strike - ST, 0)
        total += pay * leg.scale
    total *= disc
    return float(total.mean()), float(total.std(ddof=1) / np.sqrt(n_paths))


def run_checks(c, pos: Position | None = None) -> list[Check]:
    """All checks for a chain (chain.Chain) and, optionally, the selected position."""
    out: list[Check] = []
    t = c.table
    usable = t[t["mid"].notna()]
    spread = (usable["ask"] - usable["bid"]).median() if len(usable) else np.nan

    # 1. Forward: put-call parity strike by strike should agree within the quote noise
    f = c.forward
    width = f.high - f.low
    out.append(Check(
        "Put-call parity forward",
        PASS if width <= spread else WARN,
        f"F = {f.value:,.2f} from {f.n_strikes} strikes; single-strike estimates span "
        f"{width:.2f} points (median bid-ask spread {spread:.2f}).",
        "Each strike gives F = K + e^(rT)(c − p) (Hull eq. 17.3) independently; they should "
        "agree within the bid-ask noise."))

    # 2. The index level on line 1 ("Last:") against the forward implied by the quotes. The
    #    dividend yield is backed out of the gap, so a stale index level shows up only here: as an
    #    absurd yield, and in intrinsic value and every scenario, which start from that level.
    gap = f.value - c.spot
    out.append(Check(
        "Index level matches the quotes",
        PASS if abs(gap) <= 2.0 else WARN,
        f"Index (the file's 'Last:') {c.spot:,.2f}; forward from the quotes {f.value:,.2f}: a gap "
        f"of {gap:+.2f} points, read as a dividend yield of {c.q:.2%} a year (over "
        f"{c.minutes_left} minutes, a few tenths of a point of quote noise swings this figure "
        f"widely; prices are unaffected, because they rest on the forward).",
        "Over a few hours interest and dividends move the forward only a fraction of a point away "
        "from the index. A gap of more than 2 points means the index level and the option quotes "
        "were probably taken at different moments; intrinsic value and scenarios then start from "
        "a stale level."))

    # 3. Smile fit: a smooth smile should price most quotes inside their bid-ask spread
    inside = t["inside_spread"].dropna()
    share = float(inside.mean()) if len(inside) else np.nan
    out.append(Check(
        "Smile fits the quotes",
        NA if np.isnan(share) else (PASS if share >= 0.9 else WARN),
        "No usable quotes." if np.isnan(share) else
        f"{share:.0%} of {len(inside)} quotes with an implied volatility are priced inside their "
        f"bid-ask spread.",
        "The market's own bid and ask: a fitted price inside them cannot be rejected by the data."))

    # 4. Our Greeks against the file's Delta and Gamma columns, when the file has them
    has = t["cboe_delta"].notna() & (t["cboe_delta"].abs() > 0) & t["delta"].notna()
    if has.sum() >= 5:
        d_err = (t.loc[has, "delta"] - t.loc[has, "cboe_delta"]).abs()
        g_err = (t.loc[has, "gamma"] - t.loc[has, "cboe_gamma"]).abs()
        ok = float((d_err <= 0.02).mean())
        out.append(Check(
            "Greeks vs. the file's Delta and Gamma",
            PASS if ok >= 0.9 else WARN,
            f"Delta within 0.02 for {ok:.0%} of {int(has.sum())} quotes (median gap "
            f"{d_err.median():.4f}); gamma median gap {g_err.median():.5f}.",
            ("The sample file's columns, written by our generator from its true, noise-free "
             "volatilities: this tests whether the app recovers them from noisy bid-ask quotes."
             if c.snapshot.is_pseudo else
             "Computed by the data provider with its own model and inputs, not by this app. "
             "Small gaps are expected from different forwards, volatilities and time conventions.")))
    else:
        out.append(Check("Greeks vs. the file's Delta and Gamma", NA,
                         "This file has no Delta and Gamma columns to compare with.", "—"))

    # 5. Data quality
    bad = t[t["flag"] != ""]
    out.append(Check(
        "Quote quality",
        PASS if len(bad) == 0 else WARN,
        "Every quote is usable." if len(bad) == 0 else
        f"{len(bad)} of {len(t)} quotes are left out: " +
        ", ".join(f"{n} {k}" for k, n in bad["flag"].value_counts().items()) +
        f"; the nearest is {(bad['strike'] - f.value).abs().min():,.0f} points from the forward.",
        "Quotes with no bid, crossed or locked quotes, or prices outside no-arbitrage bounds get "
        "no implied volatility and are never used for a price."))

    if pos is None:
        return out
    mkt = Market.from_chain(c)

    # 6. Model value now equals the market's mid-quotes (each leg's volatility comes from its mid)
    model_now = evaluate(pos, mkt)["value"]
    market_now = 0.0
    for leg in pos.legs:
        market_now += float(c.row(leg.kind, leg.strike)["mid"]) * leg.scale
    gap = abs(model_now - market_now)
    out.append(Check(
        "Position value = market mid-quotes",
        PASS if gap < 0.01 * max(1.0, abs(market_now)) + 0.5 else FAIL,
        f"Model ${model_now:,.2f} vs. mid-quotes ${market_now:,.2f}.",
        "Observed prices: each leg's volatility is backed out of its own mid-quote, so the model "
        "must give back that quote."))

    # 7. Monte Carlo: a different method must agree with the closed form within its error
    mc, se = monte_carlo_value(pos, mkt)
    z = abs(mc - model_now) / se if se > 0 else 0.0
    out.append(Check(
        "Monte Carlo agrees with Black-Scholes",
        PASS if z <= 3 else WARN,
        f"Simulation ${mc:,.2f} ± ${se:,.2f} (200,000 paths) vs. formula ${model_now:,.2f}: "
        f"{z:.1f} standard errors apart.",
        "Another method (Hull Ch. 21, course Module 10): it shares the model's assumptions and "
        "inputs (rates, dividend yield, each leg's volatility) but not its formula, so an error "
        "in the pricing formula would show up here; an error in those inputs would not."))

    # 8. A limit: just before the close the Black-Scholes value must converge to the payoff
    #    (a millionth of a trading minute left, so the formula itself is evaluated, not skipped)
    tiny = 1e-6
    near_close = evaluate(pos, mkt, minutes=tiny)["value"]
    pay = float(payoff(pos, [mkt.spot])["payoff"][0])
    tol = 1.0 * sum(abs(leg.contracts) for leg in pos.legs)
    out.append(Check(
        "Just before 4:00 PM, value = payoff",
        PASS if abs(near_close - pay) <= tol else FAIL,
        f"Black-Scholes value with a millionth of a minute left ${near_close:,.2f}; payoff at "
        f"today's index ${pay:,.2f}.",
        "A limit (Hull Ch. 10): as time runs out an option's value must converge to its payoff. "
        "The two sides are computed separately, by the pricing formula and by the payoff rule."))
    return out
