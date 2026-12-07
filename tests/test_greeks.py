"""Checks for pricing.price, pricing.greeks and pricing.implied_vol.

Every expected value names its source. Kinds of reference (see the check-the-numbers skill):
worked examples (Hull, DerivaGem), another method (finite differences), identities (put-call
parity) and limits (expiration). Tolerances: Hull prints 2-3 significant digits, so we allow
half of the last printed digit; DerivaGem prints 6 decimals.
"""
from math import exp

import numpy as np
import pytest

import clock
from pricing import greeks, implied_vol, intrinsic, no_arbitrage_bounds, price

# Hull, Options, Futures, and Other Derivatives (11th ed.), Examples 19.1, 19.2, 19.4 and 19.6:
# a call with S0 = 49, K = 50, r = 5%, sigma = 20%, T = 20 weeks = 0.3846 years, no dividends.
HULL19 = dict(S=49.0, K=50.0, T=0.3846, sigma=0.20, r=0.05, q=0.0)


def test_delta_matches_hull_example_19_1():
    # Hull Example 19.1, p. 423: delta = N(d1) = 0.522
    assert greeks("call", **HULL19)["delta"] == pytest.approx(0.522, abs=0.0005)


def test_theta_matches_hull_example_19_2():
    # Hull Example 19.2, p. 428: theta = -4.31 per year, or -4.31/365 = -0.0118 per calendar day
    theta = greeks("call", **HULL19)["theta"]
    assert theta == pytest.approx(-4.31, abs=0.005)
    assert theta / 365 == pytest.approx(-0.0118, abs=0.00005)


def test_gamma_matches_hull_example_19_4():
    # Hull Example 19.4, p. 432: gamma = 0.066
    assert greeks("call", **HULL19)["gamma"] == pytest.approx(0.066, abs=0.0005)


def test_vega_matches_hull_example_19_6():
    # Hull Example 19.6, p. 436: vega = 12.1 per 1.00 of volatility (0.121 per volatility point)
    assert greeks("call", **HULL19)["vega"] == pytest.approx(12.1, abs=0.05)


def test_all_greeks_match_derivagem_for_the_hull_option():
    # DerivaGem 4.00a, Black-Scholes column for the same option, as shown in the MSF 8615 Ch. 19
    # slides ("Delta (binomial tree)"): price 2.400534, delta 0.521605, gamma 0.065544,
    # vega 0.121055 per %, theta -0.0118 per (calendar) day, rho 0.08907 per %.
    # DerivaGem uses T = 20/52 = 0.384615 exactly (Hull's text rounds it to 0.3846); with that T
    # delta, gamma, vega and rho agree to all six printed decimals. The price differs by about
    # 0.000007, consistent with DerivaGem's polynomial approximation of N(x) (error ~1e-7) times
    # S = 49, so the price tolerance is 0.00001.
    g = greeks("call", **{**HULL19, "T": 20 / 52})
    assert g["price"] == pytest.approx(2.400534, abs=1e-5)
    assert g["delta"] == pytest.approx(0.521605, abs=5e-6)
    assert g["gamma"] == pytest.approx(0.065544, abs=5e-6)
    assert g["vega"] / 100 == pytest.approx(0.121055, abs=5e-6)
    assert g["theta"] / 365 == pytest.approx(-0.0118, abs=5e-5)
    assert g["rho"] / 100 == pytest.approx(0.08907, abs=5e-6)


def test_same_day_index_option_matches_derivagem():
    # DerivaGem 4.00a, Equity_FX_Indx_Fut_Opts_Calc sheet, Index, Black-Scholes - European, run by
    # Raghav Vohra on Dec 6, 2026 (Claude operated Excel; see AI_LOG.md): S = 7,680, K = 7,680,
    # sigma = 16%, r = 3.75%, q = 1.2%, T = 360 / 98,280 = 0.0036630037 years (6 hours of trading
    # time, as at 10:00 AM). Values as DerivaGem displays them. r and q are annual here, as DerivaGem
    # takes them, so this checks the pricing formula itself; the app restates r and q per trading
    # year before they meet trading-time T (clock.rate_in_trading_time), which is why the sample's
    # 7,680 call is 29.70 in the app, not 30.03.
    # DerivaGem shows vega and rho per 1%, theta per day (our theta is per year, so / 365).
    # All twelve numbers agree to every decimal shown (largest gap: 3e-7 on the put's theta); the
    # tolerances are the ones in the team guide, wide enough for DerivaGem's approximation of N(x).
    T = 360 / 98_280
    for kind, dg in [("call", dict(price=30.0267042, delta=0.5057573, gamma=0.00536347,
                                   vega=1.85406646, theta=-11.362199, rho=0.1411791)),
                     ("put", dict(price=29.3094066, delta=-0.4941987, gamma=0.00536347,
                                  vega=1.85406646, theta=-10.825748, rho=-0.1401009))]:
        g = greeks(kind, S=7680.0, K=7680.0, T=T, sigma=0.16, r=0.0375, q=0.012)
        assert g["price"] == pytest.approx(dg["price"], abs=0.005)
        assert g["delta"] == pytest.approx(dg["delta"], abs=5e-6)
        assert g["gamma"] == pytest.approx(dg["gamma"], abs=5e-7)
        assert g["vega"] / 100 == pytest.approx(dg["vega"], abs=5e-5)
        assert g["theta"] / 365 == pytest.approx(dg["theta"], abs=5e-4)
        assert g["rho"] / 100 == pytest.approx(dg["rho"], abs=5e-6)


def test_index_call_with_dividend_yield_matches_hull_example_17_1():
    # Hull Example 17.1, p. 392: index call, S0 = 930, K = 900, r = 8%, q = 3%, sigma = 20%,
    # T = 2 months -> c = 51.83 (one contract on 100 x the index costs $5,183)
    c = price("call", S=930.0, K=900.0, T=2 / 12, sigma=0.20, r=0.08, q=0.03)
    assert c == pytest.approx(51.83, abs=0.005)


@pytest.mark.parametrize("S,K,T,sigma,r,q", [
    (49.0, 50.0, 0.3846, 0.20, 0.05, 0.0),
    (930.0, 900.0, 2 / 12, 0.20, 0.08, 0.03),
    (7680.0, 7700.0, 120 / 98280, 0.16, 0.0375, 0.012),   # a same-day SPX option, 2 hours left
])
def test_put_call_parity_with_dividend_yield(S, K, T, sigma, r, q):
    # Identity (Hull eq. 17.3): c - p = S e^{-qT} - K e^{-rT}
    c = price("call", S, K, T, sigma, r, q)
    p = price("put", S, K, T, sigma, r, q)
    assert c - p == pytest.approx(S * exp(-q * T) - K * exp(-r * T), abs=1e-9)


def test_put_greeks_follow_from_call_greeks():
    # Identities from Hull Table 19.6: put delta = call delta - e^{-qT}; gamma and vega are equal
    args = dict(S=7680.0, K=7700.0, T=120 / 98280, sigma=0.16, r=0.0375, q=0.012)
    c, p = greeks("call", **args), greeks("put", **args)
    assert p["delta"] == pytest.approx(c["delta"] - exp(-args["q"] * args["T"]), abs=1e-12)
    assert p["gamma"] == pytest.approx(c["gamma"], rel=1e-12)
    assert p["vega"] == pytest.approx(c["vega"], rel=1e-12)


@pytest.mark.parametrize("kind", ["call", "put"])
def test_greeks_match_finite_differences(kind):
    # Another method: bump each input in the price function and compare with the closed forms.
    S, K, T, sig, r, q = 7680.0, 7690.0, 90 / 98280, 0.15, 0.04, 0.012
    g = greeks(kind, S, K, T, sig, r, q)
    h = 0.01
    up, mid, dn = (price(kind, s, K, T, sig, r, q) for s in (S + h, S, S - h))
    assert g["delta"] == pytest.approx((up - dn) / (2 * h), rel=1e-6)
    assert g["gamma"] == pytest.approx((up - 2 * mid + dn) / h**2, rel=1e-3)
    dt = 1e-9   # theta is the change as time PASSES, so T goes down
    assert g["theta"] == pytest.approx((price(kind, S, K, T - dt, sig, r, q) - mid) / dt, rel=1e-3)
    dv = 1e-6
    vega_fd = (price(kind, S, K, T, sig + dv, r, q) - price(kind, S, K, T, sig - dv, r, q)) / (2 * dv)
    assert g["vega"] == pytest.approx(vega_fd, rel=1e-5)
    dr = 1e-6
    rho_fd = (price(kind, S, K, T, sig, r + dr, q) - price(kind, S, K, T, sig, r - dr, q)) / (2 * dr)
    assert g["rho"] == pytest.approx(rho_fd, rel=1e-4)


def test_at_expiration_price_is_intrinsic_value():
    # Limit: at T = 0 the option is worth exactly its payoff (Hull Ch. 10)
    assert price("call", 7700.0, 7680.0, 0.0, 0.16) == pytest.approx(20.0)
    assert price("put", 7700.0, 7680.0, 0.0, 0.16) == 0.0
    g = greeks("call", 7700.0, 7680.0, 0.0, 0.16)
    assert (g["delta"], g["gamma"], g["theta"], g["vega"]) == (1.0, 0.0, 0.0, 0.0)
    assert greeks("put", 7600.0, 7680.0, 0.0, 0.16)["delta"] == -1.0
    # Exactly at the strike the option settles worthless, so its delta is 0
    assert greeks("call", 7680.0, 7680.0, 0.0, 0.16)["delta"] == 0.0


def test_price_approaches_intrinsic_as_time_runs_out():
    # Limit: one second before the close, a 20-point in-the-money call is worth about 20
    one_second = 1 / 60 / 98280
    assert price("call", 7700.0, 7680.0, one_second, 0.16) == pytest.approx(20.0, abs=1e-6)
    assert price("call", 7660.0, 7680.0, one_second, 0.16) == pytest.approx(0.0, abs=1e-6)


def test_zero_volatility_gives_discounted_forward_payoff():
    # Limit: with no uncertainty, a call is worth max(S e^{-qT} - K e^{-rT}, 0)
    S, K, T, r, q = 100.0, 95.0, 0.5, 0.05, 0.02
    assert price("call", S, K, T, 0.0, r, q) == pytest.approx(S * exp(-q * T) - K * exp(-r * T))
    assert price("put", S, K, T, 0.0, r, q) == 0.0


def test_at_the_money_quarter_time_rule():
    # Limit (r = q = 0, at the money): value scales with sqrt(T), gamma and theta with 1/sqrt(T).
    # So a quarter of the time left means half the value and twice the gamma and theta.
    S = K = 7680.0
    early = greeks("call", S, K, 360 / 98280, 0.16)
    late = greeks("call", S, K, 90 / 98280, 0.16)
    assert late["price"] / early["price"] == pytest.approx(0.5, rel=1e-3)
    assert late["gamma"] / early["gamma"] == pytest.approx(2.0, rel=1e-3)
    assert late["theta"] / early["theta"] == pytest.approx(2.0, rel=1e-3)


def test_value_is_never_below_intrinsic_for_calls():
    # No-arbitrage (Hull Ch. 11): a European call on a low-yield index is worth at least its
    # lower bound, and an American-style intrinsic check holds when r >= q
    S = np.linspace(7500, 7900, 81)
    c = price("call", S, 7680.0, 60 / 98280, 0.16, 0.04, 0.012)
    assert np.all(c >= np.asarray(intrinsic("call", S, 7680.0)) - 1e-9)


def test_vectorized_matches_scalar():
    S = np.array([7600.0, 7680.0, 7760.0])
    vec = price("call", S, 7680.0, 0.002, 0.16, 0.04, 0.01)
    one = [price("call", s, 7680.0, 0.002, 0.16, 0.04, 0.01) for s in S]
    assert np.allclose(vec, one, rtol=0, atol=1e-12)


@pytest.mark.parametrize("kind", ["call", "put"])
@pytest.mark.parametrize("sigma", [0.05, 0.16, 0.45, 1.5])
def test_implied_vol_round_trip(kind, sigma):
    # Identity: price -> implied volatility -> the volatility we started from
    S, K, T, r, q = 7680.0, 7700.0, 150 / 98280, 0.0375, 0.012
    px = price(kind, S, K, T, sigma, r, q)
    assert implied_vol(kind, px, S, K, T, r, q) == pytest.approx(sigma, abs=1e-7)


def test_implied_vol_matches_hull_example_15_6():
    # Hull Example 15.6, p. 355: with sigma = 20% the call is worth 4.76. Given the more
    # precise model price, the solver must return 20%.
    c = price("call", 42.0, 40.0, 0.5, 0.20, 0.10)
    assert c == pytest.approx(4.76, abs=0.005)
    assert implied_vol("call", c, 42.0, 40.0, 0.5, 0.10) == pytest.approx(0.20, abs=1e-8)


def test_implied_vol_is_nan_when_no_volatility_fits():
    T = 60 / 98280
    # Below the no-arbitrage lower bound: a 20-point in-the-money call quoted at 5
    assert np.isnan(implied_vol("call", 5.0, 7700.0, 7680.0, T))
    # Above the upper bound: a call cannot be worth more than the index
    assert np.isnan(implied_vol("call", 8000.0, 7700.0, 7680.0, T))
    # Expired, missing or zero price
    assert np.isnan(implied_vol("call", 3.0, 7680.0, 7680.0, 0.0))
    assert np.isnan(implied_vol("put", float("nan"), 7680.0, 7680.0, T))
    assert np.isnan(implied_vol("put", 0.0, 7680.0, 7600.0, T))


def test_no_arbitrage_bounds_are_ordered():
    lo, hi = no_arbitrage_bounds("put", 7600.0, 7680.0, 0.01, 0.04, 0.01)
    assert 0 <= lo < hi


@pytest.mark.parametrize("bad", [
    dict(kind="straddle", S=1.0, K=1.0, T=1.0, sigma=0.2),
    dict(kind="call", S=-1.0, K=1.0, T=1.0, sigma=0.2),
    dict(kind="call", S=1.0, K=0.0, T=1.0, sigma=0.2),
    dict(kind="call", S=1.0, K=1.0, T=-0.1, sigma=0.2),
    dict(kind="call", S=1.0, K=1.0, T=1.0, sigma=-0.2),
])
def test_invalid_inputs_raise(bad):
    with pytest.raises(ValueError):
        price(**bad)


# ---- Time convention: what depends on it and what does not (critic finding, Dec 2) ----------

def test_price_delta_gamma_theta_do_not_depend_on_the_time_convention_but_vega_does():
    # The same quote priced two ways: trading time (T = m / 98,280, rate restated per trading
    # year) and calendar time (T = m / 525,600, annual rate). Backing out volatility with each T
    # gives the same price, delta and gamma, and the same theta per minute. Vega is per point of
    # a volatility that is sqrt(525,600 / 98,280) = 2.3126 (hand arithmetic) times larger.
    m, S, K, r, q = 360, 7680.0, 7680.0, 0.0375, 0.012
    T_tr, T_cal = m / 98_280, m / 525_600
    r_tr, q_tr = r * 98_280 / 525_600, q * 98_280 / 525_600
    target = 29.70
    vol_tr = implied_vol("call", target, S, K, T_tr, r_tr, q_tr)
    vol_cal = implied_vol("call", target, S, K, T_cal, r, q)
    assert vol_cal / vol_tr == pytest.approx(2.3126, abs=1e-4)
    assert clock.calendar_vol(vol_tr) == pytest.approx(vol_cal, rel=1e-6)
    a = greeks("call", S, K, T_tr, vol_tr, r_tr, q_tr)
    b = greeks("call", S, K, T_cal, vol_cal, r, q)
    for name in ("price", "delta", "gamma"):
        assert a[name] == pytest.approx(b[name], rel=1e-6)
    assert a["theta"] / 98_280 == pytest.approx(b["theta"] / 525_600, rel=1e-6)   # per minute
    assert a["vega"] / b["vega"] == pytest.approx(2.3126, abs=1e-4)


def test_no_arbitrage_bound_values_match_hull():
    # Hull Ch. 11 examples: a call with S0 = 20, K = 18, r = 10%, T = 1 has lower bound
    # 20 - 18 e^{-0.1} = 3.71; a put with S0 = 37, K = 40, r = 5%, T = 0.5 has lower bound
    # 40 e^{-0.025} - 37 = 2.01. Upper bounds: S0 for a call, K e^{-rT} for a European put.
    lo, hi = no_arbitrage_bounds("call", 20.0, 18.0, 1.0, 0.10)
    assert (round(lo, 2), hi) == (3.71, 20.0)
    lo, hi = no_arbitrage_bounds("put", 37.0, 40.0, 0.5, 0.05)
    assert (round(lo, 2), round(hi, 2)) == (2.01, 39.01)
    # With a dividend yield the stock term is S0 e^{-qT}: an out-of-the-money call's bound is 0
    assert no_arbitrage_bounds("call", 100.0, 120.0, 1.0, 0.05, 0.02)[0] == 0.0
