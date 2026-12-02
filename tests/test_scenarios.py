"""Checks for scenarios.py (positions, scenarios, payoff at the close) and checks.py.

References:
- The professor's published test numbers for option payoffs and strategies (MSF 8615 option
  payoffs worksheet and the payoff-builder page): worked examples, per share x 100 per contract.
- Identities: long + short = 0; call payoff - put payoff = S - K; value at the close = payoff.
- Another method: Monte Carlo simulation (Hull Ch. 21) against the closed form.
- Regression only (NOT independent): our presentation's numbers, computed with this same model.
"""
from math import sqrt
from pathlib import Path

import numpy as np
import pytest

import chain
import checks
import scenarios as sc
from scenarios import Leg, Market, Position

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "spx_pseudo_0dte_quotes_2026-11-05.csv"


def leg(kind, side, K, premium, n=1, iv=0.2):
    return Leg(kind, side, float(K), n, float(premium), iv)


def stats(*legs):
    return sc.payoff_stats(Position(list(legs)))


# ---- Payoff and profit at expiration: the professor's numbers ----------------------------------

def test_class_long_call_and_put():
    # Worksheet "Option payoffs": call K = 405 at 17.65, put K = 405 at 20, one contract.
    call = Position([leg("call", "long", 405, 17.65)])
    put = Position([leg("put", "long", 405, 20)])
    assert sc.payoff(call, [425])["profit"][0] == pytest.approx(235.0)     # $2.35 a share
    assert sc.payoff(put, [380])["profit"][0] == pytest.approx(500.0)      # $5 a share
    assert sc.payoff_stats(call).breakevens == [pytest.approx(422.65)]
    assert sc.payoff_stats(put).breakevens == [pytest.approx(385.0)]
    assert sc.payoff_stats(call).max_loss == pytest.approx(-1765.0)
    assert sc.payoff_stats(put).max_loss == pytest.approx(-2000.0)


def test_payoff_builder_single_options():
    # Payoff-builder test numbers (S0 = 100, multiplier 100)
    s = stats(leg("call", "long", 100, 5))
    assert s.max_loss == -500 and s.breakevens == [105.0] and s.unlimited_profit
    s = stats(leg("put", "long", 100, 5))
    assert s.max_profit == 9500 and s.max_loss == -500 and s.breakevens == [95.0]
    s = stats(leg("call", "short", 100, 5))
    assert s.max_profit == 500 and s.unlimited_loss


def test_payoff_builder_straddle_butterfly_iron_condor():
    s = stats(leg("call", "long", 100, 5), leg("put", "long", 100, 5))
    assert s.max_loss == -1000 and s.breakevens == [90.0, 110.0]
    s = stats(leg("call", "long", 90, 12), leg("call", "short", 100, 5, n=2),
              leg("call", "long", 110, 2))
    assert (s.max_profit, s.max_loss) == (600, -400) and s.breakevens == [94.0, 106.0]
    s = stats(leg("put", "long", 85, 1), leg("put", "short", 95, 3),
              leg("call", "short", 105, 3), leg("call", "long", 115, 1))
    assert (s.max_profit, s.max_loss) == (400, -600) and s.breakevens == [91.0, 109.0]


def test_payoff_identities():
    levels = np.linspace(7500, 7900, 81)
    long_ = Position([leg("call", "long", 7680, 30)])
    short = sc.flipped(long_)
    total = sc.payoff(long_, levels)["profit"] + sc.payoff(short, levels)["profit"]
    assert np.allclose(total, 0)                                          # long + short = 0
    c = sc.payoff(Position([leg("call", "long", 7680, 0)]), levels)["payoff"]
    p = sc.payoff(Position([leg("put", "long", 7680, 0)]), levels)["payoff"]
    assert np.allclose(c - p, (levels - 7680) * 100)                      # call - put = S - K


# ---- Scenarios -------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def sample():
    c = chain.build_chain(chain.read_cboe(SAMPLE))
    return c, Market.from_chain(c)


def test_value_just_before_the_close_converges_to_the_payoff(sample):
    # Limit (Hull Ch. 10). With a millionth of a trading minute left the Black-Scholes formula is
    # still evaluated (at exactly 0 the code returns the payoff itself, which would prove nothing),
    # so this compares the pricing formula with the separately written payoff rule. At the money
    # the leftover time value is about 0.4 sigma sqrt(T) S x 100 = $0.16 a contract.
    c, mkt = sample
    pos = sc.build_strategy(c, "Iron condor", center=7680, width=20)
    levels = np.linspace(7600, 7760, 33)
    near_close = sc.evaluate(pos, mkt, S=levels, minutes=1e-6)["value"]
    assert np.allclose(near_close, sc.payoff(pos, levels)["payoff"], atol=1.0)


def test_value_split_into_intrinsic_and_time_value():
    # Hand arithmetic. Index 7,700: a long 7,680 call is 20 points in the money, so its intrinsic
    # value is 20 x $100 = $2,000 and its time value is the rest. A long 7,680 put is out of the
    # money: intrinsic 0, all time value.
    mkt = Market(spot=7700.0, minutes_left=120, r_eff=0.0, q_eff=0.0)
    call = Position([leg("call", "long", 7680, 0.0, iv=0.16)])
    s = sc.value_split(call, mkt)
    assert s["intrinsic"] == pytest.approx(2000.0)
    assert s["time_value"] == pytest.approx(s["value"] - 2000.0)
    assert s["time_value"] > 0
    put = Position([leg("put", "long", 7680, 0.0, iv=0.16)])
    assert sc.value_split(put, mkt)["intrinsic"] == 0.0
    # A short call has negative intrinsic value (a liability of $2,000)
    short = Position([leg("call", "short", 7680, 0.0, iv=0.16)])
    assert sc.value_split(short, mkt)["intrinsic"] == pytest.approx(-2000.0)


def test_long_plus_short_is_nothing_at_any_time(sample):
    c, mkt = sample
    pos = sc.build_strategy(c, "Straddle", center=7680)
    a = sc.evaluate(pos, mkt, S=7650, minutes=60)
    b = sc.evaluate(sc.flipped(pos), mkt, S=7650, minutes=60)
    for k in ("value", "pnl", "delta", "gamma", "theta_per_min", "vega_per_pt"):
        assert a[k] + b[k] == pytest.approx(0.0, abs=1e-9)


def test_position_greeks_are_the_sum_of_leg_greeks(sample):
    c, mkt = sample
    straddle = sc.build_strategy(c, "Straddle", center=7680)
    call = Position([straddle.legs[0]])
    put = Position([straddle.legs[1]])
    for k in ("delta", "gamma", "theta_per_min", "vega_per_pt"):
        assert sc.evaluate(straddle, mkt)[k] == pytest.approx(
            sc.evaluate(call, mkt)[k] + sc.evaluate(put, mkt)[k], rel=1e-12)


def test_no_move_and_no_time_means_no_pnl(sample):
    c, mkt = sample
    pos = sc.build_strategy(c, "Single option", center=7680)        # bought at the mid
    grid = sc.scenario_grid(pos, mkt, moves=[-40, 0, 40], minutes_list=[mkt.minutes_left, 60, 5])
    assert grid.iloc[1, 0] == pytest.approx(0.0, abs=1e-6)
    # A long call gains when the index rises and, standing still, loses value as time passes
    assert grid.loc[40.0].iloc[-1] > grid.loc[0.0].iloc[-1] > grid.loc[-40.0].iloc[-1]
    assert grid.loc[0.0].iloc[-1] < grid.loc[0.0].iloc[1] < 0


def test_paying_the_spread_costs_half_the_spread_per_leg(sample):
    # Hull problem 10.27: buying at the ask and selling at the bid costs half the spread each way
    c, mkt = sample
    at_mid = sc.build_strategy(c, "Single option", center=7680, fill="mid")
    at_ask = sc.build_strategy(c, "Single option", center=7680, fill="market")
    row = c.row("call", 7680)
    assert at_ask.net_premium - at_mid.net_premium == pytest.approx((row.ask - row.mid) * 100)


def test_unusable_quote_is_refused_with_a_reason(sample):
    c, _ = sample
    with pytest.raises(ValueError, match="no bid"):
        sc.build_strategy(c, "Single option", center=7880)


@pytest.mark.parametrize("bad", [
    dict(kind="straddle", side="long", strike=1.0, contracts=1, entry=1.0, iv=0.2),
    dict(kind="call", side="up", strike=1.0, contracts=1, entry=1.0, iv=0.2),
    dict(kind="call", side="long", strike=1.0, contracts=0, entry=1.0, iv=0.2),
    dict(kind="call", side="long", strike=1.0, contracts=1.5, entry=1.0, iv=0.2),
    dict(kind="call", side="long", strike=1.0, contracts=1, entry=1.0, iv=float("nan")),
])
def test_invalid_legs_raise(bad):
    with pytest.raises(ValueError):
        Leg(**bad)


def test_expected_move_by_hand():
    # Hand arithmetic: 7,678.72 x 0.18 x sqrt(390 / 98,280) = 87.07 points
    assert sc.expected_move(7678.72, 0.18, 390) == pytest.approx(7678.72 * 0.18 * sqrt(390 / 98280))
    assert sc.expected_move(7678.72, 0.18, 390) == pytest.approx(87.07, abs=0.01)


# ---- Risk-neutral chance of finishing above a level / in profit ---------------------------------
# References: N(d2) is the risk-neutral probability of S_T > K under a flat volatility (Hull
# Ch. 15), computed here with the standard library, not pricing.py. With the sample's skewed
# smile, two identities of the risk-neutral distribution (Breeden-Litzenberger, Hull Ch. 20):
#     integral from 0 to infinity of P(S_T > x) dx = F          (the forward)
#     integral from K to infinity of P(S_T > x) dx = e^(rT) C(K)  (the call's price, grown)

def _nd2(S, K, minutes, sigma, r, q):
    from statistics import NormalDist
    T = minutes / 98_280
    d2 = (np.log(S / K) + (r - q - 0.5 * sigma**2) * T) / (sigma * sqrt(T))
    return np.array([NormalDist().cdf(x) for x in np.atleast_1d(d2)])


def test_prob_above_with_a_flat_smile_is_n_d2():
    S, m, r, q, vol = 7680.0, 360, 0.0255, 0.008, 0.16
    K = np.array([7550.0, 7680.0, 7709.7, 7800.0])
    p = sc.prob_above(K, S, m, r, q, lambda k: np.full_like(np.asarray(k, float), vol))
    assert np.allclose(p, _nd2(S, K, m, vol, r, q), atol=1e-6)
    # At the close it is certain: 1 below the index, 0 above
    assert list(sc.prob_above([7600, 7700], S, 0, r, q, lambda k: vol)) == [1.0, 0.0]


def test_prob_profit_single_option_is_n_d2_at_the_break_even():
    S, m, r, q, vol = 7680.0, 360, 0.0255, 0.008, 0.16
    flat = lambda k: np.full_like(np.asarray(k, float), vol)
    long_call = Position([leg("call", "long", 7680, 29.70, iv=vol)])
    short_call = sc.flipped(long_call)
    expected = _nd2(S, 7709.70, m, vol, r, q)[0]                     # break-even 7,680 + 29.70
    assert sc.prob_profit(long_call, S, m, r, q, flat) == pytest.approx(expected, abs=1e-6)
    assert sc.prob_profit(short_call, S, m, r, q, flat) == pytest.approx(1 - expected, abs=1e-6)
    # A long put profits below its break-even: P(S_T < 7,650.30) = N(-d2)
    put = Position([leg("put", "long", 7680, 29.70, iv=vol)])
    assert sc.prob_profit(put, S, m, r, q, flat) == pytest.approx(
        1 - _nd2(S, 7650.30, m, vol, r, q)[0], abs=1e-6)


def test_prob_above_matches_the_forward_and_call_prices_on_the_sample_smile(sample):
    c, mkt = sample
    from pricing import price
    T = mkt.minutes_left / 98_280
    x = np.arange(c.forward.value - 900, c.forward.value + 900, 0.25)   # quotes span ±200
    p = sc.prob_above(x, c.spot, mkt.minutes_left, mkt.r_eff, mkt.q_eff, c.smile_vol)
    assert np.all(np.diff(p) <= 1e-9)        # falls everywhere, also past the quoted strikes
    assert p[0] > 0.999 and p[-1] < 0.001                       # 12 standard deviations out
    area = x[0] + np.trapezoid(p, x) if hasattr(np, "trapezoid") else x[0] + np.trapz(p, x)
    assert area == pytest.approx(c.forward.value, abs=0.1)
    # From a strike near the money to the end of the grid: e^(rT) (C(K) - C(K_end))
    i = int(np.searchsorted(x, 7680.0))
    K, K_end = x[i], x[-1]
    call = lambda k: float(price("call", c.spot, k, T, float(c.smile_vol(k)), mkt.r_eff, mkt.q_eff))
    integral = np.trapezoid(p[i:], x[i:]) if hasattr(np, "trapezoid") else np.trapz(p[i:], x[i:])
    assert integral == pytest.approx(np.exp(mkt.r_eff * T) * (call(K) - call(K_end)), abs=0.005)


def test_prob_profit_iron_condor_is_the_mass_between_its_break_evens(sample):
    c, mkt = sample
    pos = sc.build_strategy(c, "Iron condor", center=7680, width=20)
    lo, hi = sc.payoff_stats(pos).breakevens
    pa = sc.prob_above([lo, hi], c.spot, mkt.minutes_left, mkt.r_eff, mkt.q_eff, c.smile_vol)
    got = sc.prob_profit(pos, c.spot, mkt.minutes_left, mkt.r_eff, mkt.q_eff, c.smile_vol)
    assert got == pytest.approx(pa[0] - pa[1], abs=1e-12)
    # Long and short versions split the outcomes (no flat stretch at exactly $0)
    assert got + sc.prob_profit(sc.flipped(pos), c.spot, mkt.minutes_left, mkt.r_eff, mkt.q_eff,
                                c.smile_vol) == pytest.approx(1.0, abs=1e-12)


# ---- Monte Carlo (another method) and the live checks ------------------------------------------

@pytest.mark.parametrize("name", ["Single option", "Iron condor", "Butterfly"])
def test_monte_carlo_agrees_with_closed_form(sample, name):
    c, mkt = sample
    pos = sc.build_strategy(c, name, center=7680, width=20)
    mc, se = checks.monte_carlo_value(pos, mkt, n_paths=400_000, seed=1)
    assert abs(mc - sc.evaluate(pos, mkt)["value"]) <= 4 * se


def test_live_checks_pass_on_the_sample(sample):
    c, _ = sample
    pos = sc.build_strategy(c, "Iron condor", center=7680, width=20)
    result = {k.name: k.status for k in checks.run_checks(c, pos)}
    assert result["Put-call parity forward"] == checks.PASS
    assert result["Smile fits the quotes"] == checks.PASS
    assert result["Greeks vs. the file's Delta and Gamma"] == checks.PASS
    assert result["Quote quality"] == checks.WARN        # three far calls have no bid
    assert result["Position value = market mid-quotes"] == checks.PASS
    assert result["Monte Carlo agrees with Black-Scholes"] == checks.PASS
    assert result["Index level matches the quotes"] == checks.PASS
    assert result["Just before 4:00 PM, value = payoff"] == checks.PASS


def test_live_checks_warn_when_the_index_level_is_stale(sample):
    # Same quotes, but line 1 says the index is 7,685 instead of about 7,680: the checks must flag
    # the 5-point gap instead of silently reading it as a dividend yield of about 280% a year.
    from dataclasses import replace
    c, _ = sample
    stale = chain.build_chain(replace(c.snapshot, spot=7685.0))
    result = {k.name: k for k in checks.run_checks(stale)}
    assert result["Index level matches the quotes"].status == checks.WARN
    assert "-4.85 points" in result["Index level matches the quotes"].result


def test_live_checks_fail_when_the_model_does_not_return_the_quotes(sample):
    # A position whose leg volatility is not the one backed out of its quote must fail the
    # "value = mid-quotes" check, which shows the check can fail.
    from dataclasses import replace
    c, _ = sample
    pos = sc.build_strategy(c, "Single option", center=7680)
    wrong = Position([replace(pos.legs[0], iv=pos.legs[0].iv + 0.05)])
    result = {k.name: k.status for k in checks.run_checks(c, wrong)}
    assert result["Position value = market mid-quotes"] == checks.FAIL


# ---- Regression: the presentation's numbers (same model, so NOT an independent check) -------

def test_presentation_numbers_regression():
    # Presentation, Nov 5 running example: S = 7,678.72, K = 7,680, sigma = 18%, r = q = 0.
    mkt = Market(spot=7678.72, minutes_left=390, r_eff=0.0, q_eff=0.0)
    call = Position([leg("call", "long", 7680, 0.0, iv=0.18)])
    assert sc.evaluate(call, mkt)["value"] == pytest.approx(3410, abs=10)
    assert sc.evaluate(call, mkt)["theta_per_min"] == pytest.approx(-4.4, abs=0.2)
    assert sc.evaluate(call, mkt, minutes=5)["theta_per_min"] == pytest.approx(-39, abs=2)
    d = lambda S, m: sc.evaluate(call, mkt, S=S, minutes=m)["delta"] / 100
    assert (round(d(7660, 390), 2), round(d(7700, 390), 2)) == (0.41, 0.59)
    assert (round(d(7660, 10), 2), round(d(7700, 10), 2)) == (0.08, 0.92)
