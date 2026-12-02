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


def test_value_at_the_close_equals_payoff(sample):
    c, mkt = sample
    pos = sc.build_strategy(c, "Iron condor", center=7680, width=20)
    levels = np.linspace(7600, 7760, 33)
    at_close = sc.evaluate(pos, mkt, S=levels, minutes=0)["value"]
    assert np.allclose(at_close, sc.payoff(pos, levels)["payoff"], atol=1e-9)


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
    assert result["At 4:00 PM, value = payoff"] == checks.PASS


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
