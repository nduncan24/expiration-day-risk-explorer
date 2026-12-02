"""Checks for chain.py: reading Cboe files, the parity forward, implied volatilities, Greeks,
the smile and data-quality handling.

References:
- The data itself: values typed by hand from data/spx_pseudo_0dte_quotes_2026-11-05.csv.
- The generator's known inputs (data/make_pseudo_quotes.py): the app must recover the forward and
  the smile that priced the quotes, within what the bid-ask spread allows.
- The file's own Delta and Gamma columns (computed by the generator, as Cboe's would be).
- Hand-built small files for edge cases (no bid, crossed quotes, wrong layout).
"""
import importlib.util
from datetime import date, datetime
from math import exp
from pathlib import Path

import numpy as np
import pytest

import chain
from chain import QuoteFileError, build_chain, parity_forward, read_cboe
from pricing import price

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "spx_pseudo_0dte_quotes_2026-11-05.csv"
_spec = importlib.util.spec_from_file_location("gen", ROOT / "data" / "make_pseudo_quotes.py")
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)

HEADER = ("Expiration Date,Calls,Last Sale,Net,Bid,Ask,Volume,IV,Delta,Gamma,Open Interest,Strike,"
          "Puts,Last Sale,Net,Bid,Ask,Volume,IV,Delta,Gamma,Open Interest")


def small_file(rows, last="7680.00", when="November 5, 2026 at 2:00 PM EST", header=HEADER):
    """A hand-built file in Cboe's layout. Each row: (strike, call bid, call ask, put bid, put ask)."""
    lines = [f'S&P 500 INDEX,Last: {last},Change: 0', f'"Date: {when}",Bid: 0,Ask: 0', header]
    for K, cb, ca, pb, pa in rows:
        lines.append(f"Thu Nov 05 2026,SPXW261105C0{K}000,0,0,{cb},{ca},0,0,0,0,0,{K},"
                     f"SPXW261105P0{K}000,0,0,{pb},{pa},0,0,0,0,0")
    return "\n".join(lines).encode()


@pytest.fixture(scope="module")
def sample_chain():
    return build_chain(read_cboe(SAMPLE), r=gen.RATE)


# ---- Reading ---------------------------------------------------------------------------------

def test_reads_header_values_from_the_sample_file():
    # The data itself: line 1 "Last: 7680.00"; line 2 "Date: November 5, 2026 at 10:00 AM EST"
    s = read_cboe(SAMPLE)
    assert s.spot == 7680.00
    assert s.quote_time == datetime(2026, 11, 5, 10, 0)
    assert s.is_pseudo
    assert "PSEUDO" in s.underlying


def test_reads_one_row_exactly():
    # The data itself: first data row, strike 7480, call bid 200.90 / ask 202.70, put 1.40 / 1.55
    q = read_cboe(SAMPLE).quotes
    row = q[(q["strike"] == 7480) & (q["expiration"] == date(2026, 11, 5))]
    call, put = row[row.kind == "call"].iloc[0], row[row.kind == "put"].iloc[0]
    assert (call.bid, call.ask, put.bid, put.ask) == (200.90, 202.70, 1.40, 1.55)
    assert call.root == "SPXW" and call.symbol == "SPXW261105C07480000"


def test_lists_expirations_and_keeps_only_today():
    # The sample has two SPXW expirations (Nov 5 and Nov 6), 81 strikes each
    s = read_cboe(SAMPLE)
    summary = chain.expiration_summary(s)
    assert summary["strikes"].tolist() == [81, 81]
    assert summary["same_day"].tolist() == [True, False]
    today = chain.same_day_quotes(s)
    assert set(today["expiration"]) == {date(2026, 11, 5)}
    assert len(today) == 162


def test_accepts_bytes_and_uploaded_files():
    data = SAMPLE.read_bytes()
    assert read_cboe(data).spot == 7680.0

    class Upload:   # what Streamlit's file_uploader returns behaves like this
        name = "spx_quotedata.csv"
        def read(self):
            return data
    assert read_cboe(Upload()).source == "spx_quotedata.csv"


def test_reads_cboe_layout_with_a_mid_column_and_pm_times():
    # Cboe's own download (as in the course's Ch. 12 workbook) adds a Mid column after Ask and
    # reports times like "2:07 PM EST". The reader must ignore Mid (we compute our own).
    header = HEADER.replace("Ask,Volume,IV", "Ask,Mid,Volume,IV", 1)
    line = ("Thu Nov 05 2026,SPXW261105C07680000,0,0,10.00,10.40,99.99,0,0,0,0,0,7680,"
            "SPXW261105P07680000,0,0,9.60,10.00,0,0,0,0,0")
    raw = (f'S&P 500 INDEX,Last: 7680.00,Change: 0\n"Date: November 5, 2026 at 2:07 PM EST",x\n'
           f"{header}\n{line}").encode()
    s = read_cboe(raw)
    assert s.quote_time == datetime(2026, 11, 5, 14, 7)
    call = chain.add_mid_and_flags(s.quotes).query("kind == 'call'").iloc[0]
    assert call.mid == pytest.approx(10.20)    # (bid + ask) / 2, not the file's 99.99


@pytest.mark.parametrize("raw,message", [
    (b"", "empty"),
    (b"a\nb\nc\nd", "index level"),
    (b"S&P 500 INDEX,Last: 7680\nnothing here\nx\ny", "quote date"),
    (b'S&P 500 INDEX,Last: 7680\n"Date: November 5, 2026 at 2:00 PM EST"\nfoo,bar\n1,2', "column header"),
])
def test_rejects_files_that_are_not_cboe_downloads(raw, message):
    with pytest.raises(QuoteFileError, match=message):
        read_cboe(raw)


def test_rejects_a_file_with_no_options_expiring_today():
    raw = small_file([(7680, 10, 10.4, 9.6, 10)]).replace(b"Thu Nov 05 2026", b"Fri Nov 06 2026")
    with pytest.raises(QuoteFileError, match="No SPXW options expire"):
        chain.same_day_quotes(read_cboe(raw))


def test_rejects_monthly_am_settled_spx_options():
    # Monthly SPX options (root SPX, not SPXW) settle at the open, so the app leaves them out
    raw = small_file([(7680, 10, 10.4, 9.6, 10)]).replace(b"SPXW261105", b"SPX261105")
    with pytest.raises(QuoteFileError, match="root"):
        chain.same_day_quotes(read_cboe(raw))


def test_rejects_quotes_taken_after_the_close():
    raw = small_file([(7680, 10, 10.4, 9.6, 10)], when="November 5, 2026 at 4:30 PM EST")
    with pytest.raises(QuoteFileError, match="after the 4:00 PM"):
        chain.same_day_quotes(read_cboe(raw))


# ---- Forward and implied volatility -------------------------------------------------------------

def test_forward_recovers_the_generators_forward(sample_chain):
    # Generator inputs: S = 7,680, r = 3.75%, q = 1.20%, 6 hours of calendar time to the close,
    # so F = 7,680 x e^{(0.0375 - 0.012) x 360/525,600} = 7,680.134.
    assert gen.true_forward(sample_chain.T) == pytest.approx(7680 * exp(0.0255 * 360 / 525600))
    assert sample_chain.forward.value == pytest.approx(gen.true_forward(sample_chain.T), abs=0.05)
    assert sample_chain.forward.n_strikes == 10
    # Within one day the dividend yield is only weakly pinned down by quotes rounded to 0.05:
    # an error of 0.005 in q moves the forward by 7,680 x 0.005 x 360/525,600 = 0.03 points.
    assert sample_chain.q == pytest.approx(gen.DIV_YIELD, abs=0.005)


def test_forward_from_exact_prices_is_exact():
    # Identity (Hull eq. 17.3) on noise-free prices: parity must give back F exactly
    from pricing import price
    S, r, q, T = 7680.0, 0.04, 0.01, 200 / 98280
    rows = []
    for K in (7660, 7670, 7680, 7690, 7700):
        c, p = price("call", S, K, T, 0.15, r, q), price("put", S, K, T, 0.15, r, q)
        rows.append({"kind": "call", "strike": K, "bid": c - 0.01, "ask": c + 0.01})
        rows.append({"kind": "put", "strike": K, "bid": p - 0.01, "ask": p + 0.01})
    import pandas as pd
    f = parity_forward(pd.DataFrame(rows), S, r, T)
    assert f.value == pytest.approx(S * exp((r - q) * T), abs=1e-9)
    assert f.high - f.low == pytest.approx(0.0, abs=1e-9)


def test_implied_vols_are_within_what_the_spread_allows(sample_chain):
    # The generator's true price is inside every bid-ask spread, so the mid's implied volatility
    # can differ from the true one by at most about half the spread divided by vega.
    t = sample_chain.table.dropna(subset=["iv"])
    true_vol = gen.true_vol(t["strike"], sample_chain.T)
    allowed = (t["ask"] - t["bid"]) / 2 / t["vega"]
    assert np.all(np.abs(t["iv"] - true_vol) <= allowed * 1.05 + 1e-9)
    assert np.median(np.abs(t["iv"] - true_vol)) < 0.001


def test_smile_fit_recovers_the_generators_smile(sample_chain):
    K = np.arange(7500, 7861, 5.0)
    assert np.max(np.abs(sample_chain.smile_vol(K) - gen.true_vol(K, sample_chain.T))) < 0.002
    assert sample_chain.table["inside_spread"].dropna().mean() == 1.0


def test_greeks_agree_with_the_files_delta_and_gamma_columns(sample_chain):
    # The file's Delta and Gamma columns come from the generator's true smile; ours come from the
    # noisy mid-quotes, so they agree within the quote noise.
    t = sample_chain.table.dropna(subset=["delta"])
    assert np.max(np.abs(t["delta"] - t["cboe_delta"])) < 0.01
    assert np.max(np.abs(t["gamma"] - t["cboe_gamma"])) < 0.0005


def test_time_value_and_flags(sample_chain):
    t = sample_chain.table
    # No-arbitrage (Hull Ch. 11 and 17): a European option is worth at least
    # max(S e^{-qT} - K e^{-rT}, 0) for a call and max(K e^{-rT} - S e^{-qT}, 0) for a put. A deep
    # in-the-money European put may sit slightly BELOW its intrinsic value (the strike is paid
    # later). The mid-quote can stray from the fair value by at most half the spread.
    from pricing import no_arbitrage_bounds
    usable = t.dropna(subset=["mid"])
    for row in usable.itertuples():
        lower, _ = no_arbitrage_bounds(row.kind, sample_chain.spot, row.strike, sample_chain.T,
                                       sample_chain.r_eff, sample_chain.q_eff)
        assert row.mid >= lower - (row.ask - row.bid) / 2 - 1e-9
    # Far out-of-the-money calls quoted 0.00 bid are flagged and get no implied volatility
    nobid = t[t["flag"] == "no bid"]
    assert len(nobid) > 0 and nobid["iv"].isna().all()


def test_bad_quotes_are_flagged_not_priced():
    # Hand-built: 7600 call crossed (bid > ask), 7680 put with no bid, 7700 call priced below
    # intrinsic value is impossible here, so use 7600 put quoted above its upper bound instead.
    raw = small_file([
        (7600, 81.0, 80.0, 1.0, 1.2),        # crossed call quote
        (7640, 45.0, 45.6, 5.0, 5.4),
        (7680, 20.0, 20.6, 0.0, 0.05),       # put with no bid
        (7720, 6.0, 6.4, 45.0, 45.6),
    ])
    c = build_chain(read_cboe(raw), r=0.0375)
    t = c.table.set_index(["kind", "strike"])
    assert t.loc[("call", 7600), "flag"] == "crossed quote"
    assert t.loc[("put", 7680), "flag"] == "no bid"
    assert np.isnan(t.loc[("call", 7600), "iv"]) and np.isnan(t.loc[("put", 7680), "iv"])
    assert np.isfinite(t.loc[("call", 7640), "iv"])


# ---- Session hours and duplicate rows (critic findings, Dec 2) -------------------------------

def test_rejects_a_date_line_without_a_time():
    # Without a time the app cannot know how many minutes are left, so it must not assume 390
    raw = small_file([(7680, 10, 10.4, 9.6, 10)], when="November 5, 2026")
    with pytest.raises(QuoteFileError, match="no time of day"):
        read_cboe(raw)


def test_rejects_quotes_taken_before_the_open():
    raw = small_file([(7680, 10, 10.4, 9.6, 10)], when="November 5, 2026 at 8:00 AM EST")
    with pytest.raises(QuoteFileError, match="before the 9:30 AM open"):
        chain.same_day_quotes(read_cboe(raw))


def test_rejects_an_early_close_day():
    # NYSE's published calendar: Friday, November 27, 2026 closes at 1:00 PM. At noon that day only
    # 60 minutes are left, not the 240 a 4:00 PM close would give, so the file is refused.
    raw = (small_file([(7680, 10, 10.4, 9.6, 10)], when="November 27, 2026 at 12:00 PM EST")
           .replace(b"Thu Nov 05 2026", b"Fri Nov 27 2026").replace(b"261105", b"261127"))
    with pytest.raises(QuoteFileError, match="early-close day"):
        chain.same_day_quotes(read_cboe(raw))


def test_exact_duplicate_rows_are_dropped_and_conflicting_ones_refused():
    rows = [(7670, 15, 15.4, 5.6, 6.0), (7680, 10, 10.4, 9.6, 10), (7690, 6, 6.4, 15.6, 16)]
    same = small_file(rows + [rows[1]])
    q = chain.same_day_quotes(read_cboe(same))
    assert len(q) == 6                                   # 3 strikes x call and put, no repeats
    clash = small_file(rows + [(7680, 11, 11.4, 9.6, 10)])
    with pytest.raises(QuoteFileError, match="7,680 call"):
        chain.same_day_quotes(read_cboe(clash))


# ---- Real Cboe downloads (layout of a file downloaded Dec 2, 2026) ----------------------------

def real_layout_file(rows, when="December 2, 2026, 1:45 PM EST", spot="7417.78"):
    """A hand-built file in the layout of a real Cboe download (Dec 2, 2026): every field in
    quotes, and a comma, not 'at', before the time. The real file itself is not committed
    (Cboe's terms); its layout is typed here by hand."""
    q = lambda *xs: ",".join(f'"{x}"' for x in xs)
    lines = [q("S&P 500 INDEX (^SPX)", f"Last: {spot}", "Change: 13.58"),
             q(f"Date: {when}", "Bid: 7416.44", "Ask: 7418.97", "Size: 1*1", "Volume: 0"),
             q(*HEADER.split(","))]
    for K, cb, ca, pb, pa in rows:
        lines.append(q("Wed Dec 02 2026", f"SPXW261202C0{K}000", "0", "0", f"{cb:.2f}", f"{ca:.2f}",
                       "0", "0", "0", "0", "0", f"{K}.00", f"SPXW261202P0{K}000", "0", "0",
                       f"{pb:.2f}", f"{pa:.2f}", "0", "0", "0", "0", "0"))
    return "\n".join(lines).encode()


def test_reads_the_layout_of_a_real_cboe_download():
    s = read_cboe(real_layout_file([(7420, 5.80, 5.90, 7.90, 8.00)]))
    assert s.spot == 7417.78
    assert s.quote_time == datetime(2026, 12, 2, 13, 45)     # 135 minutes before the close
    assert not s.is_pseudo
    q = chain.same_day_quotes(s)
    assert set(q["strike"]) == {7420.0} and set(q["root"]) == {"SPXW"}


def test_smile_follows_a_steep_same_day_skew():
    # Known input: a same-day smile shaped like the real Dec 2, 2026 file's (about 6.5% at the
    # money, over 20% 150 points below, with a kink at the money that no quadratic can follow).
    # Quotes are priced from it with tight spreads; the fitted smile must price at least 90% of
    # them inside their spreads and stay close to the true smile near the money.
    S, F, minutes = 7418.0, 7418.0, 135
    T = minutes / 98_280

    def true_vol(K):
        k = np.log(K / F)
        return np.where(k < 0, 0.065 - 6 * k + 100 * k**2, 0.065 + 2.5 * k + 300 * k**2)

    rows = []
    for K in range(7250, 7525, 5):
        v = float(true_vol(K))
        c, p = (price(kind, S, K, T, v) for kind in ("call", "put"))
        hc, hp = max(0.025, 0.02 * c), max(0.025, 0.02 * p)
        rows.append((K, c - hc, c + hc, p - hp, p + hp))
    ch = build_chain(read_cboe(real_layout_file(rows, spot=f"{S:.2f}")), r=0.0)
    inside = ch.table["inside_spread"].dropna()
    assert inside.mean() >= 0.9
    near = np.arange(7380, 7460, 5.0)
    assert np.max(np.abs(ch.smile_vol(near) - true_vol(near))) < 0.01
