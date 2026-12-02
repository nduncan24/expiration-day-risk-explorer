"""Black-Scholes-Merton prices, Greeks and implied volatility.

Formulas only: no Streamlit code, so every function can be tested with pytest.

Conventions (Hull, Options, Futures, and Other Derivatives, 11th ed.):
    S      price of the underlying (index points)
    K      strike (index points)
    T      time to expiration in YEARS (see clock.py for how minutes become years)
    sigma  volatility, annual decimal (0.16, not 16)
    r      risk-free rate, annual decimal, continuously compounded
    q      dividend yield, annual decimal, continuously compounded (Hull Ch. 17)
    kind   "call" or "put"
Prices are per unit of the underlying (one index point); one SPX contract is 100 x that.

The first four functions are the course template's (no dividends) and are kept unchanged so its
tests still pass. The general, vectorized versions follow.
"""
from __future__ import annotations

from math import erf, exp, log, sqrt

import numpy as np

# ---------------------------------------------------------------------------------------------
# Course template functions (no dividend yield). Kept as they were.
# ---------------------------------------------------------------------------------------------


def norm_cdf(x: float) -> float:
    """Standard normal cumulative distribution function N(x)."""
    return 0.5 * (1.0 + erf(x / sqrt(2.0)))


def bs_d1_d2(S: float, K: float, r: float, sigma: float, T: float) -> tuple[float, float]:
    """Black-Scholes-Merton d1 and d2 (no dividends)."""
    if S <= 0 or K <= 0 or sigma <= 0 or T <= 0:
        raise ValueError("S, K, sigma and T must be positive")
    d1 = (log(S / K) + (r + 0.5 * sigma**2) * T) / (sigma * sqrt(T))
    return d1, d1 - sigma * sqrt(T)


def bs_call(S: float, K: float, r: float, sigma: float, T: float) -> float:
    """European call price under Black-Scholes-Merton (no dividends)."""
    d1, d2 = bs_d1_d2(S, K, r, sigma, T)
    return S * norm_cdf(d1) - K * exp(-r * T) * norm_cdf(d2)


def bs_put(S: float, K: float, r: float, sigma: float, T: float) -> float:
    """European put price under Black-Scholes-Merton (no dividends)."""
    d1, d2 = bs_d1_d2(S, K, r, sigma, T)
    return K * exp(-r * T) * norm_cdf(-d2) - S * norm_cdf(-d1)


# ---------------------------------------------------------------------------------------------
# General versions: dividend yield q, numpy arrays, expiration handled.
# ---------------------------------------------------------------------------------------------

KINDS = ("call", "put")
_erf = np.vectorize(erf, otypes=[float])


def _kind(kind: str) -> str:
    k = str(kind).lower()
    if k not in KINDS:
        raise ValueError(f"kind must be 'call' or 'put', got {kind!r}")
    return k


def N(x):
    """Standard normal CDF for scalars or numpy arrays."""
    return 0.5 * (1.0 + _erf(np.asarray(x, dtype=float) / np.sqrt(2.0)))


def n(x):
    """Standard normal density N'(x) for scalars or numpy arrays."""
    x = np.asarray(x, dtype=float)
    return np.exp(-0.5 * x * x) / np.sqrt(2.0 * np.pi)


def _out(x):
    """Return a Python float for scalar results and an array otherwise."""
    x = np.asarray(x, dtype=float)
    return float(x) if x.ndim == 0 else x


def _check_inputs(S, K, T, sigma):
    if np.any(np.asarray(S) <= 0) or np.any(np.asarray(K) <= 0):
        raise ValueError("S and K must be positive")
    if np.any(np.asarray(T) < 0):
        raise ValueError("T (years) cannot be negative")
    if np.any(np.asarray(sigma) < 0):
        raise ValueError("sigma cannot be negative")


def forward(S, T, r=0.0, q=0.0):
    """Forward price of the underlying for delivery at T: S e^{(r-q)T} (Hull eq. 5.3 with yield q)."""
    return _out(np.asarray(S, dtype=float) * np.exp((r - q) * np.asarray(T, dtype=float)))


def intrinsic(kind: str, S, K):
    """Payoff if exercised now, per unit: max(S - K, 0) for a call, max(K - S, 0) for a put."""
    kind = _kind(kind)
    S, K = np.asarray(S, dtype=float), np.asarray(K, dtype=float)
    return _out(np.maximum(S - K, 0.0) if kind == "call" else np.maximum(K - S, 0.0))


def d1_d2(S, K, T, sigma, r=0.0, q=0.0):
    """d1 and d2 with a dividend yield (Hull eqs. 17.4-17.5). Requires T > 0 and sigma > 0."""
    S, K = np.asarray(S, dtype=float), np.asarray(K, dtype=float)
    T, sigma = np.asarray(T, dtype=float), np.asarray(sigma, dtype=float)
    vol_t = sigma * np.sqrt(T)
    d1 = (np.log(S / K) + (r - q + 0.5 * sigma**2) * T) / vol_t
    return d1, d1 - vol_t


def price(kind: str, S, K, T, sigma, r=0.0, q=0.0):
    """European option price per unit (Hull eqs. 17.4 and 17.5).

    At expiration (T = 0) the price is the intrinsic value. With sigma = 0 the price is the
    discounted intrinsic value of the forward (no uncertainty left).
    """
    kind = _kind(kind)
    _check_inputs(S, K, T, sigma)
    S, K = np.asarray(S, dtype=float), np.asarray(K, dtype=float)
    T, sigma = np.asarray(T, dtype=float), np.asarray(sigma, dtype=float)
    S, K, T, sigma = np.broadcast_arrays(S, K, T, sigma)

    out = np.empty(S.shape, dtype=float)
    live = (T > 0) & (sigma > 0)
    expired = T <= 0
    flat = (T > 0) & (sigma <= 0)

    if np.any(live):
        s, k, t, v = S[live], K[live], T[live], sigma[live]
        d1, d2 = d1_d2(s, k, t, v, r, q)
        dq, dr = np.exp(-q * t), np.exp(-r * t)
        if kind == "call":
            out[live] = s * dq * N(d1) - k * dr * N(d2)
        else:
            out[live] = k * dr * N(-d2) - s * dq * N(-d1)
    if np.any(expired):
        out[expired] = np.asarray(intrinsic(kind, S[expired], K[expired]))
    if np.any(flat):
        s, k, t = S[flat], K[flat], T[flat]
        fwd_value = s * np.exp(-q * t) - k * np.exp(-r * t)
        out[flat] = np.maximum(fwd_value, 0.0) if kind == "call" else np.maximum(-fwd_value, 0.0)
    return _out(out)


def greeks(kind: str, S, K, T, sigma, r=0.0, q=0.0) -> dict:
    """Price and Greeks per unit, from Hull Table 19.6 (European option, dividend yield q).

    Units of the returned values:
        price  per unit of the underlying
        delta  change in price per 1.00 change in S
        gamma  change in delta per 1.00 change in S
        theta  change in price per YEAR of time passing (negative for a long option, usually)
        vega   change in price per 1.00 change in sigma (divide by 100 for one volatility point)
        rho    change in price per 1.00 change in r (divide by 100 for one percentage point)
    At expiration (T = 0): price = intrinsic value; delta = 1 or 0 for a call (0 or -1 for a put),
    using the convention that an option exactly at the strike settles worthless; the other
    Greeks are 0.
    """
    kind = _kind(kind)
    _check_inputs(S, K, T, sigma)
    S, K = np.asarray(S, dtype=float), np.asarray(K, dtype=float)
    T, sigma = np.asarray(T, dtype=float), np.asarray(sigma, dtype=float)
    S, K, T, sigma = np.broadcast_arrays(S, K, T, sigma)
    shape = S.shape

    res = {name: np.zeros(shape) for name in ("delta", "gamma", "theta", "vega", "rho")}
    res["price"] = np.asarray(price(kind, S, K, T, sigma, r, q), dtype=float).reshape(shape)

    live = (T > 0) & (sigma > 0)
    if np.any(live):
        s, k, t, v = S[live], K[live], T[live], sigma[live]
        d1, d2 = d1_d2(s, k, t, v, r, q)
        dq, dr = np.exp(-q * t), np.exp(-r * t)
        pdf = n(d1)
        res["gamma"][live] = pdf * dq / (s * v * np.sqrt(t))
        res["vega"][live] = s * np.sqrt(t) * pdf * dq
        decay = -s * pdf * v * dq / (2.0 * np.sqrt(t))
        if kind == "call":
            res["delta"][live] = dq * N(d1)
            res["theta"][live] = decay + q * s * N(d1) * dq - r * k * dr * N(d2)
            res["rho"][live] = k * t * dr * N(d2)
        else:
            res["delta"][live] = dq * (N(d1) - 1.0)
            res["theta"][live] = decay - q * s * N(-d1) * dq + r * k * dr * N(-d2)
            res["rho"][live] = -k * t * dr * N(-d2)

    done = ~live & (T <= 0)
    if np.any(done):
        itm = S[done] > K[done] if kind == "call" else S[done] < K[done]
        res["delta"][done] = np.where(itm, 1.0 if kind == "call" else -1.0, 0.0)

    flat = (T > 0) & (sigma <= 0)
    if np.any(flat):
        s, k, t = S[flat], K[flat], T[flat]
        itm = s * np.exp(-q * t) > k * np.exp(-r * t)
        if kind == "put":
            itm = ~itm
        sign = 1.0 if kind == "call" else -1.0
        res["delta"][flat] = np.where(itm, sign * np.exp(-q * t), 0.0)

    return {name: _out(val) for name, val in res.items()}


def no_arbitrage_bounds(kind: str, S, K, T, r=0.0, q=0.0) -> tuple[float, float]:
    """Lowest and highest price a European option can have without arbitrage (Hull Ch. 11, 17).

    Call: max(S e^{-qT} - K e^{-rT}, 0) <= c <= S e^{-qT}
    Put:  max(K e^{-rT} - S e^{-qT}, 0) <= p <= K e^{-rT}
    """
    kind = _kind(kind)
    s_pv, k_pv = S * exp(-q * T), K * exp(-r * T)
    if kind == "call":
        return max(s_pv - k_pv, 0.0), s_pv
    return max(k_pv - s_pv, 0.0), k_pv


def implied_vol(kind: str, option_price: float, S: float, K: float, T: float, r: float = 0.0,
                q: float = 0.0, tol: float = 1e-10, max_vol: float = 20.0) -> float:
    """Volatility (annual decimal) that makes the model price equal option_price.

    There is no closed form, so this searches: the price rises with volatility (Hull Ch. 15,
    "implied volatility"). Bisection, sped up with Newton steps, on [0, max_vol].
    Returns NaN when no volatility can produce the price: at or past expiration, a price at or
    below the no-arbitrage lower bound, or at or above the upper bound.
    """
    kind = _kind(kind)
    if T <= 0 or option_price is None or not np.isfinite(option_price):
        return float("nan")
    lower, upper = no_arbitrage_bounds(kind, S, K, T, r, q)
    if option_price <= lower + 1e-12 or option_price >= upper - 1e-12:
        return float("nan")

    lo, hi = 0.0, max_vol
    if price(kind, S, K, T, hi, r, q) < option_price:
        return float("nan")
    vol = 0.2
    for _ in range(200):
        g = greeks(kind, S, K, T, vol, r, q)
        diff = g["price"] - option_price
        if abs(diff) < tol:
            return float(vol)
        if diff > 0:
            hi = vol
        else:
            lo = vol
        step = vol - diff / g["vega"] if g["vega"] > 1e-12 else None
        vol = step if step is not None and lo < step < hi else 0.5 * (lo + hi)
        if hi - lo < 1e-14:
            break
    return float(vol)
