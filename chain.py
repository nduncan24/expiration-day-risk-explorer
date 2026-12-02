"""Option quotes: read a Cboe download, keep the same-day SPXW options, and add the forward,
implied volatilities and Greeks.

Steps (each tested in tests/test_chain.py):
1. read_cboe: parse the file. Two header lines carry the index level ("Last:") and the quote time
   ("Date:"); then one row per expiration and strike with call columns, the strike, put columns.
2. same_day_quotes: keep SPXW options that expire on the quote date (PM-settled at the 4:00 PM
   close). Monthly SPX options settle at the open and are left out.
3. parity_forward: the forward F from put-call parity on the strikes nearest the index:
   c - p = e^{-rT} (F - K), so F = K + e^{rT} (c - p), using mid-quotes (Hull eq. 17.3).
4. build_chain: implied volatility from each mid-quote, Greeks, data-quality flags, and a smooth
   smile fitted through the out-of-the-money quotes.
Units: prices per index point; T in years (clock.py); r and q annual decimals. No Streamlit code.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from math import exp, log, sqrt

import numpy as np
import pandas as pd
from scipy.interpolate import UnivariateSpline

import clock
from pricing import greeks, implied_vol, intrinsic, price

SYMBOL = re.compile(r"^([A-Z]+?)(\d{6})([CP])(\d{8})$")
SIDE_FIELDS = ["symbol", "last", "net", "bid", "ask", "mid", "volume", "cboe_iv", "cboe_delta",
               "cboe_gamma", "open_interest"]
CBOE_NAMES = {"Calls": "symbol", "Puts": "symbol", "Last Sale": "last", "Net": "net",
              "Bid": "bid", "Ask": "ask", "Mid": "mid", "Volume": "volume", "IV": "cboe_iv",
              "Delta": "cboe_delta", "Gamma": "cboe_gamma", "Open Interest": "open_interest"}


class QuoteFileError(ValueError):
    """The file cannot be read as a Cboe option-quotes download. The message says why."""


@dataclass
class Snapshot:
    """Everything read from one quotes file."""
    underlying: str
    spot: float
    quote_time: datetime
    quotes: pd.DataFrame          # one row per option: expiration, root, kind, strike, bid, ask, ...
    source: str = ""
    is_pseudo: bool = False


@dataclass
class Forward:
    """Forward price implied by put-call parity, with the evidence behind it."""
    value: float
    n_strikes: int
    low: float                    # smallest and largest single-strike estimate
    high: float
    per_strike: pd.DataFrame = field(repr=False, default_factory=pd.DataFrame)


@dataclass
class Smile:
    """The fitted volatility smile: vol(K) in trading-time convention.

    Inside the range of the fitted quotes it is a cubic smoothing spline in k = ln(K/F); beyond
    it, a straight line with the end slope. A curve extrapolated past the data bends and can
    imply probabilities above 1 (an arbitrage); holding it flat would put a kink at the end.
    """
    F: float
    k_lo: float
    k_hi: float
    curve: object                  # callable vol(k) with .derivative(), or None for a flat smile
    level: float = 0.2             # the flat smile's volatility when there are too few quotes

    def __call__(self, K) -> np.ndarray:
        k = np.log(np.asarray(K, dtype=float) / self.F)
        if self.curve is None:
            return np.full(k.shape, self.level) if k.ndim else np.asarray(self.level)
        k_in = np.clip(k, self.k_lo, self.k_hi)
        slope = self.curve.derivative()(k_in)
        return np.maximum(self.curve(k_in) + slope * (k - k_in), 0.01)


@dataclass
class Chain:
    """Same-day option chain ready for the app."""
    snapshot: Snapshot
    expiration: date
    minutes_left: int
    T: float                      # trading-time years (clock.years)
    r: float                      # annual risk-free rate (calendar), as entered
    q: float                      # annual dividend yield implied by the parity forward (calendar)
    r_eff: float                  # the same rates restated per trading year, for use with T
    q_eff: float                  #   (clock.rate_in_trading_time)
    forward: Forward
    smile: Smile                  # the fitted volatility smile (a callable of strike)
    table: pd.DataFrame           # one row per option with iv, Greeks and flags

    @property
    def spot(self) -> float:
        return self.snapshot.spot

    def smile_vol(self, K) -> np.ndarray:
        """Volatility from the fitted smile at strike(s) K (trading-time convention); see Smile."""
        return self.smile(K)

    def strikes(self) -> list[float]:
        return sorted(self.table["strike"].unique().tolist())

    def row(self, kind: str, strike: float) -> pd.Series:
        t = self.table
        hit = t[(t["kind"] == kind) & np.isclose(t["strike"], strike)]
        if hit.empty:
            raise KeyError(f"No {kind} quote at strike {strike:g}")
        return hit.iloc[0]


# ---------------------------------------------------------------------------------------------
# 1. Reading the file
# ---------------------------------------------------------------------------------------------

def _text(source) -> tuple[str, str]:
    """Accept a path, a file-like object (such as a Streamlit upload) or bytes."""
    name = ""
    if hasattr(source, "read"):
        name = getattr(source, "name", "")
        raw = source.read()
    elif isinstance(source, (bytes, bytearray)):
        raw = bytes(source)
    else:
        name = str(source)
        with open(source, "rb") as f:
            raw = f.read()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8-sig", errors="replace")
    return raw, name


def _number_after(label: str, text: str) -> float | None:
    m = re.search(label + r"\s*([-\d,]+\.?\d*)", text)
    return float(m.group(1).replace(",", "")) if m else None


def parse_quote_time(text: str) -> datetime:
    """Parse Cboe's 'Date: November 5, 2026 at 10:00 AM EST' or 'Date: December 2, 2026, 1:45 PM
    EST' (time zone text is ignored; Cboe reports US Eastern time)."""
    # Cboe has used both "November 5, 2026 at 10:00 AM EST" and "December 2, 2026, 1:45 PM EST"
    m = re.search(r"Date:\s*([A-Za-z]+\.? \d{1,2}, \d{4})"
                  r"(?:(?:,| at)\s*(\d{1,2}:\d{2})\s*([AaPp][Mm])?)?", text)
    if not m:
        raise QuoteFileError("No quote date found: the second line of a Cboe file starts with "
                             "'Date:'.")
    day_text = m.group(1).replace(".", "")
    for fmt in ("%B %d, %Y", "%b %d, %Y"):
        try:
            day = datetime.strptime(day_text, fmt)
            break
        except ValueError:
            continue
    else:
        raise QuoteFileError(f"Cannot read the quote date '{m.group(1)}'.")
    if not m.group(2):
        raise QuoteFileError("The 'Date:' line has no time of day (e.g. 'at 10:00 AM'), so the time "
                             "left to the 4:00 PM close is unknown.")
    hh, mm = (int(x) for x in m.group(2).split(":"))
    ampm = (m.group(3) or "").upper()
    if ampm == "PM" and hh != 12:
        hh += 12
    if ampm == "AM" and hh == 12:
        hh = 0
    return day.replace(hour=hh, minute=mm)


def read_cboe(source) -> Snapshot:
    """Read a Cboe delayed-quotes download into a Snapshot (raises QuoteFileError if it can't)."""
    text, name = _text(source)
    lines = text.splitlines()
    if len(lines) < 4:
        raise QuoteFileError("The file is empty or too short to be a Cboe quotes download.")
    head = "\n".join(lines[:3])
    spot = _number_after(r"Last:", head)
    if spot is None or spot <= 0:
        raise QuoteFileError("No index level found: the first line of a Cboe file has 'Last:'.")
    quote_time = parse_quote_time(head)

    header_at = next((i for i, ln in enumerate(lines[:10]) if ln.lstrip('"').startswith("Expiration Date")),
                     None)
    if header_at is None:
        raise QuoteFileError("No column header found (a line starting with 'Expiration Date').")
    raw = pd.read_csv(io.StringIO("\n".join(lines[header_at:])), header=None, dtype=str)
    columns = [c.strip() for c in raw.iloc[0].tolist()]
    raw = raw.iloc[1:].reset_index(drop=True)
    if "Strike" not in columns or "Calls" not in columns or "Puts" not in columns:
        raise QuoteFileError("The header needs 'Calls', 'Strike' and 'Puts' columns.")
    i_strike, i_calls, i_puts = columns.index("Strike"), columns.index("Calls"), columns.index("Puts")

    def side(start: int, stop: int, kind: str) -> pd.DataFrame:
        part = pd.DataFrame({"expiration_text": raw.iloc[:, 0], "strike": raw.iloc[:, i_strike]})
        for j in range(start, stop):
            key = CBOE_NAMES.get(columns[j])
            if key:
                part[key] = raw.iloc[:, j]
        part["kind"] = kind
        return part

    calls = side(i_calls, i_strike, "call")
    puts = side(i_puts, len(columns), "put")
    q = pd.concat([calls, puts], ignore_index=True)
    for col in SIDE_FIELDS:
        if col not in q:
            q[col] = np.nan
    numeric = ["strike", "last", "net", "bid", "ask", "mid", "volume", "cboe_iv", "cboe_delta",
               "cboe_gamma", "open_interest"]
    for col in numeric:
        q[col] = pd.to_numeric(q[col].astype(str).str.replace(",", ""), errors="coerce")
    q["expiration"] = pd.to_datetime(q["expiration_text"].str.strip(), format="%a %b %d %Y",
                                     errors="coerce").dt.date
    parts = q["symbol"].astype(str).str.strip().str.extract(SYMBOL)
    q["root"] = parts[0]
    bad = q["expiration"].isna() | q["strike"].isna()
    q = q[~bad].drop(columns=["expiration_text"]).reset_index(drop=True)
    if q.empty:
        raise QuoteFileError("No option rows could be read (check the expiration dates and strikes).")
    first = next(iter(pd.read_csv(io.StringIO(lines[0]), header=None, dtype=str).iloc[0]), "")
    first = str(first).strip()
    return Snapshot(underlying=first or "Index", spot=float(spot), quote_time=quote_time, quotes=q,
                    source=name, is_pseudo="PSEUDO" in lines[0].upper())


def expiration_summary(snap: Snapshot) -> pd.DataFrame:
    """One row per (expiration, root): number of strikes and whether it expires on the quote date."""
    g = (snap.quotes.groupby(["expiration", "root"], dropna=False)["strike"].nunique()
         .rename("strikes").reset_index())
    g["same_day"] = g["expiration"] == snap.quote_time.date()
    return g.sort_values(["expiration", "root"]).reset_index(drop=True)


def same_day_quotes(snap: Snapshot) -> pd.DataFrame:
    """SPXW options expiring on the quote date (PM-settled at the close). Raises QuoteFileError,
    with a reason, when there are none, on an early-close day, before the open, after the close,
    or when the same option is quoted twice at different prices (exact repeats are dropped)."""
    today = snap.quote_time.date()
    q = snap.quotes
    same = q[(q["expiration"] == today) & (q["root"] == "SPXW")]
    if same.empty:
        roots = sorted(q.loc[q["expiration"] == today, "root"].dropna().unique())
        hint = (f" Options expiring today have root(s) {roots}; only PM-settled SPXW options are "
                "supported." if roots else "")
        raise QuoteFileError(f"No SPXW options expire on the quote date, {today:%b %d, %Y}." + hint)
    taken = f"{snap.quote_time:%I:%M %p}".lstrip("0")
    if today in clock.EARLY_CLOSES:
        raise QuoteFileError(f"{today:%b %d, %Y} is an early-close day (the market closes at "
                             "1:00 PM), and the app's clock assumes the regular 4:00 PM close.")
    if snap.quote_time.time() < clock.OPEN:
        raise QuoteFileError(f"The quotes were taken at {taken}, before the 9:30 AM open. The app "
                             "needs quotes from the regular session.")
    if clock.minutes_to_close(snap.quote_time) == 0:
        raise QuoteFileError(f"The quotes were taken at {taken}, after the 4:00 PM close: today's "
                             "options have already settled.")
    same = same.drop_duplicates()
    repeated = same[same.duplicated(["kind", "strike"], keep=False)]
    if not repeated.empty:
        ks = ", ".join(f"{k:,.0f} {t}" for k, t in
                       repeated[["strike", "kind"]].drop_duplicates().itertuples(index=False))
        raise QuoteFileError(f"The file quotes the same option more than once with different "
                             f"prices ({ks}), so it is unclear which quote to use.")
    return same.reset_index(drop=True)


# ---------------------------------------------------------------------------------------------
# 2. Forward from put-call parity
# ---------------------------------------------------------------------------------------------

def add_mid_and_flags(q: pd.DataFrame) -> pd.DataFrame:
    """Mid-quote and data-quality flags. A quote is usable only if it has a bid above 0, an ask
    above the bid. The file's own Mid column is ignored: we always compute (bid + ask) / 2."""
    q = q.copy()
    two_sided = (q["bid"] > 0) & (q["ask"] > q["bid"])
    q["mid"] = np.where(two_sided, (q["bid"] + q["ask"]) / 2, np.nan)
    q["flag"] = ""
    q.loc[q["bid"].isna() | (q["bid"] <= 0), "flag"] = "no bid"
    q.loc[q["ask"].isna() | (q["ask"] <= 0), "flag"] = "no ask"
    q.loc[(q["bid"] > 0) & (q["ask"] > 0) & (q["ask"] < q["bid"]), "flag"] = "crossed quote"
    q.loc[(q["bid"] > 0) & (q["ask"] == q["bid"]), "flag"] = "locked quote"
    return q


def parity_forward(q: pd.DataFrame, spot: float, r: float, T: float, n: int = 10) -> Forward:
    """Forward price from put-call parity, F = K + e^{rT}(c - p), on the n strikes nearest the
    index (r and T in the same time units: trading-time T with clock.rate_in_trading_time(r)),
    using strikes with usable call AND put quotes. Returns the median estimate (robust to one bad
    quote) and the range of single-strike estimates as a quality measure."""
    q = add_mid_and_flags(q) if "flag" not in q else q
    calls = q[q["kind"] == "call"].set_index("strike")["mid"]
    puts = q[q["kind"] == "put"].set_index("strike")["mid"]
    both = pd.concat([calls.rename("c"), puts.rename("p")], axis=1).dropna()
    if both.empty:
        raise QuoteFileError("No strike has usable call and put quotes, so the forward cannot be "
                             "derived from put-call parity.")
    both["distance"] = (both.index - spot).__abs__()
    near = both.nsmallest(n, "distance").copy()
    near["forward"] = near.index + exp(r * T) * (near["c"] - near["p"])
    return Forward(value=float(near["forward"].median()), n_strikes=len(near),
                   low=float(near["forward"].min()), high=float(near["forward"].max()),
                   per_strike=near.reset_index(names="strike"))


# ---------------------------------------------------------------------------------------------
# 3. Implied volatility, Greeks and the smile
# ---------------------------------------------------------------------------------------------

def fit_smile(table: pd.DataFrame, F: float) -> Smile:
    """Smile through the out-of-the-money quotes (puts below F, calls above), as in Hull Ch. 20.

    A cubic smoothing spline of implied volatility in k = ln(K/F), weighted by 1 / (half the
    bid-ask spread in volatility terms), so tight quotes count more. The smoothing allows the
    weighted residuals a sum of squares of n/3: what quote mids scattered evenly inside their
    spreads would give. Same-day smiles are too steep for a quadratic (on a real Dec 2, 2026
    file a quadratic priced 7% of these quotes inside their spreads; this spline, 97%).
    """
    otm = table[((table["kind"] == "put") & (table["strike"] < F)) |
                ((table["kind"] == "call") & (table["strike"] >= F))]
    otm = otm[otm["iv"].notna() & (otm["vega"] > 0)].sort_values("strike")
    otm = otm.drop_duplicates("strike")
    if len(otm) < 4:
        valid = table[table["iv"].notna()]
        level = float(valid["iv"].median()) if len(valid) else 0.2
        return Smile(F=F, k_lo=0.0, k_hi=0.0, curve=None, level=level)
    k = np.log(otm["strike"].to_numpy() / F)
    half_spread_vol = ((otm["ask"] - otm["bid"]) / 2 / otm["vega"]).to_numpy()
    w = 1.0 / np.maximum(half_spread_vol, 1e-4)
    curve = UnivariateSpline(k, otm["iv"].to_numpy(), w=w, k=3, s=len(k) / 3)
    return Smile(F=F, k_lo=float(k[0]), k_hi=float(k[-1]), curve=curve)


def build_chain(snap: Snapshot, r: float = 0.0375) -> Chain:
    """Same-day chain with forward, implied volatilities, Greeks, flags and the fitted smile."""
    q = add_mid_and_flags(same_day_quotes(snap))
    minutes = clock.minutes_to_close(snap.quote_time)
    T = clock.years(minutes)
    r_eff = clock.rate_in_trading_time(r)
    fwd = parity_forward(q, snap.spot, r_eff, T)
    qy = r_eff - log(fwd.value / snap.spot) / T      # dividend yield implied by the forward

    ivs, rows = [], []
    for rec in q.itertuples(index=False):
        iv = implied_vol(rec.kind, rec.mid, snap.spot, rec.strike, T, r_eff, qy) \
            if np.isfinite(rec.mid) else float("nan")
        ivs.append(iv)
    q["iv"] = ivs
    q.loc[q["mid"].notna() & q["iv"].isna() & (q["flag"] == ""), "flag"] = "price breaks a bound"

    for kind in ("call", "put"):
        m = q["kind"] == kind
        vol = q.loc[m, "iv"].fillna(0.2).to_numpy()
        g = greeks(kind, snap.spot, q.loc[m, "strike"].to_numpy(), T, vol, r_eff, qy)
        for name in ("delta", "gamma", "theta", "vega"):
            q.loc[m, name] = np.where(q.loc[m, "iv"].notna(), g[name], np.nan)
    q["intrinsic"] = [float(intrinsic(k, snap.spot, K)) for k, K in zip(q["kind"], q["strike"])]
    q["time_value"] = q["mid"] - q["intrinsic"]

    smile = fit_smile(q, fwd.value)
    q["smile_iv"] = smile(q["strike"].to_numpy())
    fitted = [price(k, snap.spot, K, T, v, r_eff, qy) for k, K, v in
              zip(q["kind"], q["strike"], q["smile_iv"])]
    q["smile_price"] = fitted
    usable = q["iv"].notna()          # quotes the app prices (flagged ones never are)
    q["inside_spread"] = np.where(usable, (q["smile_price"] >= q["bid"] - 1e-9) &
                                  (q["smile_price"] <= q["ask"] + 1e-9), np.nan)
    q = q.sort_values(["strike", "kind"]).reset_index(drop=True)
    return Chain(snapshot=snap, expiration=snap.quote_time.date(), minutes_left=minutes, T=T, r=r,
                 q=clock.rate_from_trading_time(qy), r_eff=r_eff, q_eff=qy, forward=fwd,
                 smile=smile, table=q)
