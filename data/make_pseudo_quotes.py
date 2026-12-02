"""Write the app's sample snapshot: MADE-UP same-day SPX option quotes in Cboe's download layout.

    python data/make_pseudo_quotes.py

writes data/spx_pseudo_0dte_quotes_2026-11-05.csv. Running it again writes the same file (fixed
random seed). These are NOT market data. Because every input below is known, the tests can check
that the app recovers them from the noisy quotes (the forward, the smile, the Greeks).

Layout, as in a Cboe delayed-quotes download (cboe.com -> SPX -> option chain -> download CSV):
two header lines with the index level ("Last:") and the quote time ("Date:"), then one row per
expiration and strike: call columns, the strike, put columns.
"""
from __future__ import annotations

import csv
import sys
from datetime import date, datetime
from math import exp, log, sqrt
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from clock import MINUTES_PER_YEAR, rate_in_trading_time  # noqa: E402
from pricing import greeks  # noqa: E402

OUT = ROOT / "data" / "spx_pseudo_0dte_quotes_2026-11-05.csv"

# ---- The known inputs (made up) -----------------------------------------------------------
QUOTE_TIME = datetime(2026, 11, 5, 10, 0)      # Thursday Nov 5, 2026, 10:00 AM ET
SPOT = 7680.00                                  # S&P 500 index level at the quote time
RATE = 0.0375                                   # risk-free rate, continuously compounded
DIV_YIELD = 0.012                               # index dividend yield, continuously compounded
ATM_VOL = 0.16                                  # trading-time volatility at the forward
SKEW = -0.10                                    # smile slope in standardized moneyness
CURVE = 0.03                                    # smile curvature in standardized moneyness
STRIKES = np.arange(7480, 7881, 5).astype(float)
SEED = 8615

# Expirations in the file: today (the app's subject) and tomorrow (to test the filter).
# SPXW = weekly/daily SPX options, PM-settled at the 4:00 PM close.
EXPIRATIONS = [
    (date(2026, 11, 5), 360),         # 10:00 AM to 4:00 PM today
    (date(2026, 11, 6), 360 + 390),   # rest of today plus Friday's full session
]


def minutes_left(expiration: date) -> int:
    return dict(EXPIRATIONS)[expiration]


# Rates restated per trading year, because T counts trading minutes (see clock.py)
R_EFF = rate_in_trading_time(RATE)
Q_EFF = rate_in_trading_time(DIV_YIELD)


def true_forward(T: float) -> float:
    """Forward for trading-time T: S e^{(r-q) x calendar time} = S e^{(R_EFF - Q_EFF) T}."""
    return SPOT * exp((R_EFF - Q_EFF) * T)


def true_vol(K, T: float):
    """The smile used to price the quotes: quadratic in standardized moneyness
    z = ln(K/F) / (ATM_VOL * sqrt(T)), floored at half the at-the-money level."""
    z = np.log(np.asarray(K, dtype=float) / true_forward(T)) / (ATM_VOL * sqrt(T))
    return np.maximum(ATM_VOL * (1.0 + SKEW * z + CURVE * z * z), 0.5 * ATM_VOL)


def tick(price: float) -> float:
    """Cboe's SPX minimum tick: 0.05 below 3.00, 0.10 from 3.00 up."""
    return 0.05 if price < 3.0 else 0.10


def quote(fair: float, rng: np.random.Generator) -> tuple[float, float]:
    """A bid and ask around the fair value: a spread that widens with price, a little noise, and
    rounding outward to the tick, so the fair value is always inside the spread."""
    if fair < 0.05:
        return 0.0, 0.05                      # far out of the money: no bid
    half = 0.05 + 0.004 * fair
    center = fair + rng.uniform(-0.3, 0.3) * half
    bid, ask = center - half, center + half
    bid = max(np.floor(bid / tick(bid) + 1e-9) * tick(bid), 0.0)
    ask = np.ceil(ask / tick(ask) - 1e-9) * tick(ask)
    return round(bid, 2), round(ask, 2)


def symbol(expiration: date, kind: str, strike: float) -> str:
    return f"SPXW{expiration:%y%m%d}{'C' if kind == 'call' else 'P'}{int(round(strike * 1000)):08d}"


def rows():
    rng = np.random.default_rng(SEED)
    for expiration, minutes in EXPIRATIONS:
        T = minutes / MINUTES_PER_YEAR
        vols = true_vol(STRIKES, T)
        for K, vol in zip(STRIKES, vols):
            line = [f"{expiration:%a %b %d %Y}"]
            for kind in ("call", "put"):
                g = greeks(kind, SPOT, K, T, vol, R_EFF, Q_EFF)
                bid, ask = quote(g["price"], rng)
                last = round(max(g["price"] + rng.normal(0, 0.1 * max(ask - bid, 0.05)), 0.05), 2)
                volume = int(rng.integers(0, 4000) * np.exp(-abs(log(K / SPOT)) * 60))
                oi = int(rng.integers(50, 9000) * np.exp(-abs(log(K / SPOT)) * 40))
                side = [symbol(expiration, kind, K), f"{last:.2f}", f"{rng.normal(0, 1):.2f}",
                        f"{bid:.2f}", f"{ask:.2f}", volume, f"{vol:.4f}",
                        f"{g['delta']:.4f}", f"{g['gamma']:.4f}", oi]
                line.extend(side)
                if kind == "call":
                    line.append(f"{K:.0f}")         # the strike sits between calls and puts
            yield line


def main() -> Path:
    header = ["Expiration Date", "Calls", "Last Sale", "Net", "Bid", "Ask", "Volume", "IV",
              "Delta", "Gamma", "Open Interest", "Strike", "Puts", "Last Sale", "Net", "Bid",
              "Ask", "Volume", "IV", "Delta", "Gamma", "Open Interest"]
    with OUT.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["S&P 500 INDEX (PSEUDO DATA: made-up quotes, not market data)",
                    f"Last: {SPOT:.2f}", "Change: 0.00"])
        w.writerow([f"Date: {QUOTE_TIME:%B} {QUOTE_TIME.day}, {QUOTE_TIME:%Y} at "
                    f"{QUOTE_TIME.hour % 12 or 12}:{QUOTE_TIME:%M} "
                    f"{'AM' if QUOTE_TIME.hour < 12 else 'PM'} EST",
                    f"Bid: {SPOT - 1:.2f}", f"Ask: {SPOT + 1:.2f}", "Size: 1*1", "Volume: 0"])
        w.writerow(header)
        for line in rows():
            w.writerow(line)
    return OUT


if __name__ == "__main__":
    print(f"wrote {main()}")
