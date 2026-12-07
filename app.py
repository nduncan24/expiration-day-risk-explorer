"""Expiration-Day Risk Explorer: what a same-day S&P 500 option is worth, how sensitive it is,
and how that changes as the index moves and the clock runs to the 4:00 PM close.

Run:  streamlit run app.py
This file is the page only. Every number comes from pricing.py, chain.py, scenarios.py and
checks.py, which the tests in tests/ verify. See docs/streamlit.md for how a Streamlit app works.
"""
from __future__ import annotations

from math import ceil
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

import charts
import checks
import clock
import scenarios as sc
from chain import QuoteFileError, build_chain, read_cboe
from pricing import d1_d2, N

HERE = Path(__file__).parent
SAMPLE = HERE / "data" / "spx_pseudo_0dte_quotes_2026-11-05.csv"
KEY_TIMES = [240, 120, 60, 30, 15, 5]          # 12:00, 2:00, 3:00, 3:30, 3:45, 3:55 PM


def hourglass_svg(size: int, frame: str = "#0b2d72") -> str:
    """The app's mark: an hourglass, mostly full (navy, time on hand) with one amber drop
    collected below (the scenario color) -- the same two colors the charts already use.
    `frame` is the glass/caps color -- pass a light color on a dark background."""
    return f'''<svg width="{size}" height="{round(size * 1.3)}" viewBox="0 0 40 52"
        xmlns="http://www.w3.org/2000/svg" role="img" aria-hidden="true" style="flex:none">
      <rect x="6" y="3" width="28" height="4" rx="2" fill="{frame}"/>
      <rect x="6" y="45" width="28" height="4" rx="2" fill="{frame}"/>
      <path d="M 9,7 L 31,7 C 31,15 22,19 20,25 C 18,19 9,15 9,7 Z" fill="{frame}"/>
      <path d="M 20,27 C 22,32 23,34 23,38 C 23,41.5 21.8,43 20,43
               C 18.2,43 17,41.5 17,38 C 17,34 18,32 20,27 Z" fill="#a3650a"/>
      <path d="M 9,7 C 9,16 18,19.5 20,26 C 22,19.5 31,16 31,7"
            fill="none" stroke="{frame}" stroke-width="1.1"/>
      <path d="M 9,45 C 9,36 18,32.5 20,26 C 22,32.5 31,36 31,45"
            fill="none" stroke="{frame}" stroke-width="1.1"/>
      <circle cx="20" cy="28.5" r="0.9" fill="#a3650a"/>
      <circle cx="20" cy="31.5" r="0.7" fill="#a3650a" opacity="0.7"/>
    </svg>'''

st.set_page_config(page_title="Expiration-Day Risk Explorer", page_icon="⏳", layout="wide",
                   initial_sidebar_state="expanded")
st.markdown("""
<style>
.block-container {padding-top: 4.4rem; max-width: 1440px;}
.erx-kicker {color:#1d4590; font-weight:700; letter-spacing:.08em; font-size:.76rem;
             text-transform:uppercase; margin-bottom:-.4rem;}
.erx-badges {margin:.2rem 0 .6rem 0;}
.erx-badge {display:inline-block; padding:3px 11px; border-radius:999px; font-size:.8rem;
            font-weight:600; margin:0 6px 6px 0; border:1px solid transparent;}
.erx-badge.warn {background:#fbefe7; color:#a3471c; border-color:#f1d3c2;}
.erx-badge.ok {background:#e6f4ea; color:#1f7a46; border-color:#c9e6d2;}
.erx-badge.info {background:#eaf1fa; color:#0b2d72; border-color:#d3e0f3;}
.erx-badge.scen {background:#fdf3dc; color:#8a5d00; border-color:#f3dfae;}
.erx-legs {font-size:1rem; color:#1e293b; margin:.2rem 0 .8rem 0;}
.erx-muted {color:#475569; font-size:.92rem;}
h3 {margin-top:.6rem;}

.erx-brand {display:flex; align-items:center; gap:.5rem; margin:0 0 .1rem 0;}
.erx-brand span {font-size:1.2rem; font-weight:700; color:#f1f5f9; line-height:1.15;}
.erx-accent {height:4px; width:56px; border-radius:2px; margin-bottom:.5rem;
             background:linear-gradient(90deg,#0b2d72,#a3650a);}

/* Financial figures in one tabular, monospaced face -- distinct from the sans body text,
   so numbers read as data (like a trading screen) rather than ordinary prose. */
[data-testid="stMetricValue"] {
    font-family: "Courier New", Courier, monospace;
    font-variant-numeric: tabular-nums;
    letter-spacing: -.01em;
}

/* Cards (KPI metrics and bordered containers) sit on a soft page tint, so they read as
   cards rather than blending into a flat white page. */
[data-testid="stMetric"], [class*="st-key-erx-readout"], [class*="st-key-erx-check-"] {
    background:#ffffff;
    box-shadow: 0 1px 2px rgba(15,23,42,.05), 0 1px 6px rgba(15,23,42,.04);
}

/* Columns (KPI row, Now tab, At-4-PM row) reflow instead of truncating labels and values
   on a narrower screen. */
[data-testid="stHorizontalBlock"] {flex-wrap: wrap !important; row-gap: 1rem;}
[data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
    flex: 1 1 210px !important; min-width: 0 !important;
}
</style>""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------------------------
# Formatting helpers (display only)
# ---------------------------------------------------------------------------------------------

def usd(x: float, d: int = 0, sign: bool = False) -> str:
    """Dollar amount with a true minus sign: -$1,234 or +$12.50."""
    if x is None or not np.isfinite(x):
        return "unlimited" if x == float("inf") else ("unlimited loss" if x == float("-inf") else "–")
    s = f"${abs(x):,.{d}f}"
    if x < 0 and round(abs(x), d) > 0:
        return "−" + s
    return ("+" + s) if sign and round(x, d) > 0 else s


def md(text: str) -> str:
    """Escape $ for Markdown (Streamlit reads text between two $ signs as math)."""
    return text.replace("$", "\\$")


def html_usd(x: float, d: int = 0) -> str:
    """usd() for raw HTML blocks, where a Markdown escape would show as a backslash."""
    return usd(x, d).replace("$", "&#36;")


def badge(text: str, kind: str = "info") -> str:
    return f'<span class="erx-badge {kind}">{text}</span>'


def styled(df: pd.DataFrame, formats: dict, highlight=None):
    """A table with display formats (dollar columns get a true minus sign: −$546, not $-546).
    formats maps column -> format string such as "{:.2f}" or a function of the value.
    highlight: optional function of a row giving a CSS background for the whole row, or ""."""
    sty = df.style.format(formats, na_rep="–")
    if highlight is not None:
        sty = sty.apply(lambda r: [highlight(r)] * len(r), axis=1)
    return sty


PLOT = {"displaylogo": False,
        "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d", "toggleSpikelines"]}


def nice_step(x: float) -> int:
    for s in (5, 10, 20, 25, 50, 100, 200, 250, 500):
        if x <= s:
            return s
    return 1000


# ---------------------------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------------------------

@st.cache_data(show_spinner=False)
def load_chain(raw: bytes, rate: float, name: str):
    """Read and enrich a quote file once per (file, rate); later reruns reuse the result."""
    snap = read_cboe(raw)
    snap.source = name
    return build_chain(snap, r=rate)


@st.cache_data(show_spinner=False)
def monte_carlo_checks(raw: bytes, rate: float, name: str, legs: tuple):
    """The live checks (checks.run_checks) for a file and position, cached: the Monte Carlo run
    takes a moment, and a rerun with the same inputs reuses it."""
    c = load_chain(raw, rate, name)
    pos = sc.Position([sc.Leg(*leg) for leg in legs])
    return checks.run_checks(c, pos)


# ---------------------------------------------------------------------------------------------
# Sidebar: quotes, position, scenario
# ---------------------------------------------------------------------------------------------

SIDE_LABELS = {
    "Single option": ("Buy", "Sell (write)"),
    "Vertical spread": ("Buy the spread (debit)", "Sell the spread (credit)"),
    "Straddle": ("Buy (long straddle)", "Sell (short straddle)"),
    "Strangle": ("Buy (long strangle)", "Sell (short strangle)"),
    "Iron condor": ("Sell the condor (collect premium)", "Buy the condor (reverse)"),
    "Butterfly": ("Buy (long butterfly)", "Sell (short butterfly)"),
}
NEEDS_TYPE = {"Single option", "Vertical spread", "Butterfly"}
NEEDS_WIDTH = {"Vertical spread", "Strangle", "Iron condor", "Butterfly"}


def reset_scenario():
    """Drop the scenario widgets' saved values so they return to their defaults (now)."""
    for key in list(st.session_state):
        if key.startswith(("move_", "scen_minutes_", "vol_shift")):
            del st.session_state[key]


with st.sidebar:
    st.markdown(f'<div class="erx-brand">{hourglass_svg(26, frame="#f1f5f9")}'
                '<span>Expiration-Day Risk Explorer</span></div>', unsafe_allow_html=True)
    st.caption("Same-day S&P 500 options (SPXW), from quotes to Greeks to the 4:00 PM close.")

    st.markdown("**:material/query_stats: 1 · Quotes**")
    source = st.segmented_control("Quote source", ["Sample snapshot", "Upload a Cboe file"],
                                  default="Sample snapshot", required=True,
                                  label_visibility="collapsed")
    if source == "Upload a Cboe file":
        up = st.file_uploader(
            "Cboe delayed-quotes download (CSV)", type=["csv"],
            help="On cboe.com: SPX → delayed quotes → option chain → show all strikes for today's "
                 "expiration → Download CSV. Upload it unopened (Excel can change the format). "
                 "The file stays in memory for this session and is never saved.")
        if up is None:
            st.info("Upload a file to continue, or switch back to the sample snapshot.")
            st.stop()
        raw, name = up.getvalue(), up.name
    else:
        raw, name = SAMPLE.read_bytes(), SAMPLE.name
    rate = st.number_input(
        "Risk-free rate (% a year)", min_value=0.0, max_value=15.0, value=3.75, step=0.05,
        help="An assumption, not read from the file. Within one trading day it barely matters: "
             "interest for six hours at 3.75% is about 0.003% of the strike.") / 100

try:
    c = load_chain(raw, rate, name)
except QuoteFileError as exc:
    st.error(f"**This file can't be used.** {exc}")
    st.stop()

mkt = sc.Market.from_chain(c)
spot = c.spot
strikes = c.strikes()
atm = min(strikes, key=lambda k: abs(k - c.forward.value))
atm_iv = float(c.smile_vol(atm))
em_now = sc.expected_move(spot, atm_iv, c.minutes_left)

with st.sidebar:
    st.markdown("**:material/tune: 2 · Position**")
    strategy = st.selectbox("Strategy", list(sc.STRATEGIES), help="Hull Ch. 12 strategies.")
    st.caption(sc.STRATEGIES[strategy])
    kind = "call"
    if strategy in NEEDS_TYPE:
        kind = st.segmented_control("Option type", ["call", "put"], default="call", required=True,
                                    format_func=str.title)
    buy_lbl, sell_lbl = SIDE_LABELS[strategy]
    side = st.radio("Side", ["long", "short"], horizontal=False,
                    format_func=lambda s: buy_lbl if s == "long" else sell_lbl)
    center = st.selectbox(
        "Strike" if strategy == "Single option" else "Center strike", strikes,
        index=strikes.index(atm),
        format_func=lambda k: f"{k:,.0f}" + ("   · at the money" if k == atm else ""))
    width = 20.0
    if strategy in NEEDS_WIDTH:
        width = float(st.select_slider("Distance between strikes (points)",
                                       [5, 10, 15, 20, 25, 30, 40, 50], value=20))
    contracts = int(st.number_input("Contracts", min_value=1, max_value=100, value=1, step=1))
    fill = st.segmented_control(
        "Entry price", ["mid", "market"], default="mid", required=True,
        format_func=lambda f: "Mid-quote" if f == "mid" else "Pay the spread",
        help="Mid-quote: the average of bid and ask. Pay the spread: buy at the ask and sell at the "
             "bid, what a market order would typically get (Hull problem 10.27).")

    st.markdown("**:material/timeline: 3 · Scenario** · modeled")
    span = max(50, int(ceil(3 * em_now / 10.0) * 10))
    move = st.slider("Index move from now (points)", -span, span, 0, 5, key=f"move_{span}",
                     help="A hypothetical move in the S&P 500 from its level in the quotes.")
    st.caption(md(f"Index at **{spot + move:,.2f}** ({move / spot:+.2%}). "
                  f"One standard deviation to the close: ±{em_now:,.0f} points."))
    minute_opts = sorted({c.minutes_left, *range(0, c.minutes_left, 5)}, reverse=True)
    scen_minutes = st.select_slider("Clock time", options=minute_opts, value=c.minutes_left,
                                    format_func=clock.label, key=f"scen_minutes_{c.minutes_left}",
                                    help="Let the clock run to any time before the 4:00 PM close.")
    with st.expander("Volatility scenario"):
        vol_shift = st.slider("Shift every strike's trading-time implied volatility (points)",
                              -10.0, 10.0, 0.0, 0.5, key="vol_shift",
                              help="0 keeps each strike's volatility from the quotes ('sticky "
                                   "strike'). +2 means 16% becomes 18% on the trading-time basis "
                                   "the app uses, about +4.6 points of the usual calendar-time "
                                   "volatility.") / 100
    st.button("Reset scenario", on_click=reset_scenario, width="stretch")

# ---------------------------------------------------------------------------------------------
# Build the position
# ---------------------------------------------------------------------------------------------

try:
    pos = sc.build_strategy(c, strategy, kind=kind, side=side, center=center, width=width,
                            contracts=contracts, fill=fill)
except (ValueError, KeyError) as exc:
    st.warning(f"**This position can't be priced from the quotes.** {exc} Try another strike or "
               "a smaller distance between strikes.")
    st.stop()

now = sc.evaluate(pos, mkt)
scen_level = spot + move
is_scenario = move != 0 or scen_minutes != c.minutes_left or vol_shift != 0
scen = sc.evaluate(pos, mkt, S=scen_level, minutes=scen_minutes, vol_shift=vol_shift)
day = c.expiration
stats = sc.payoff_stats(pos)
split = sc.value_split(pos, mkt)
scen_desc = (f"index {scen_level:,.0f} ({move:+,} pts) at {clock.label(scen_minutes)}"
             + (f", volatility {vol_shift * 100:+.1f} pts" if vol_shift else ""))

# ---------------------------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------------------------

st.markdown('<div class="erx-accent"></div>'
            '<div class="erx-kicker">MSF 8615 Derivatives · Options and portfolio risk</div>',
            unsafe_allow_html=True)
st.title("Expiration-Day Risk Explorer")
st.markdown("What is a same-day S&P 500 option worth right now, how sensitive is it, and how fast "
            "does that change as the index moves and the clock runs to the **4:00 PM close**?")
snap = c.snapshot
badges = [
    badge("SAMPLE DATA · made-up quotes in Cboe's layout", "warn") if snap.is_pseudo
    else badge(f"UPLOADED · {snap.source}", "ok"),
    badge(f"SPX {spot:,.2f} · {snap.quote_time:%a %b} {snap.quote_time.day}, "
          f"{snap.quote_time:%Y} {clock.label(c.minutes_left)} ET"),
    badge(f"{clock.minutes_label(c.minutes_left)} to the close".replace(" ", "&nbsp;")),
    badge("SPXW · European · cash-settled at the 4:00 PM close"),
]
if is_scenario:
    badges.append(badge(f"SCENARIO · {scen_desc}", "scen"))
st.markdown(f'<div class="erx-badges">{"".join(badges)}</div>', unsafe_allow_html=True)

legs_txt = " · ".join(f"{leg.label()} at {html_usd(leg.entry, 2)}" for leg in pos.legs)
paid = pos.net_premium
st.markdown(f'<div class="erx-legs"><b>{pos.name}:</b> {legs_txt}. '
            f'{"Net premium paid" if paid >= 0 else "Net premium received"}: '
            f"<b>{html_usd(abs(paid))}</b>.</div>", unsafe_allow_html=True)

# ---- KPI cards -----------------------------------------------------------------------------
day_curve = sc.across_time(pos, mkt, level=scen_level if is_scenario else None, step=5,
                           vol_shift=vol_shift)
spark = day_curve[day_curve["minutes_left"] > 0]        # Greeks are not defined at 4:00 PM itself
held_txt = f"the index held at {scen_level:,.0f}" if is_scenario else "the index held still"
st.caption(md(f"**Showing: {'the scenario (' + scen_desc + '), modeled' if is_scenario else 'now, from the quotes'}.** "
              + ("Arrows show the change from now. " if is_scenario else "")
              + f"Lines in the cards: from now to 4:00 PM with {held_txt}."))
show = scen if is_scenario else now


def metric_usd(x: float, d: int = 0, sign: bool = False) -> str:
    """Dollar text for st.metric, with an ASCII minus (st.metric colors a delta by its "-")."""
    return usd(x, d, sign).replace("−", "-")


def delta_txt(key, d=0, scale=1.0):
    if not is_scenario:
        return None
    diff = (scen[key] - now[key]) * scale
    return metric_usd(diff, d, sign=True) if abs(diff) >= 0.5 * 10**-d else None


def line(col: str, scale: float = 1.0) -> list[float]:
    return [float(v) for v in (spark[col] * scale).round(4)]


k = st.columns(6)
k[0].metric("Position value", usd(show["value"]), delta_txt("value"), border=True,
            chart_data=line("value"), chart_type="area",
            help="What the position is worth (positive = an asset, negative = a liability). A "
                 "rise is a gain whether you are long or short.")
k[1].metric("Profit or loss", usd(show["pnl"], sign=True), delta_txt("pnl"), border=True,
            chart_data=line("pnl"), chart_type="area",
            help="Value minus the premium paid (or plus the premium received).")
k[2].metric("Delta · $ per point", usd(show["delta"], 2, sign=True), delta_txt("delta", 2),
            border=True, delta_color="off", chart_data=line("delta"), chart_type="line",
            help="How much the position gains if the S&P 500 rises 1 point. One contract's delta "
                 "of 0.50 means about $50 per point.")
k[3].metric("Gamma · Δ per 10 pts", usd(show["gamma"] * 10, 2, sign=True),
            delta_txt("gamma", 2, 10), border=True, delta_color="off",
            chart_data=line("gamma", 10), chart_type="line",
            help="How much the dollar delta itself changes if the index moves 10 points. Large "
                 "gamma means the position's risk changes quickly.")
k[4].metric("Theta · $ per minute", usd(show["theta_per_min"], 2, sign=True),
            delta_txt("theta_per_min", 2), border=True, delta_color="off",
            chart_data=line("theta_per_min"), chart_type="line",
            help="What one minute of time passing does to the position if nothing else changes.")
k[5].metric("Vega · $ per vol point", usd(show["vega_per_pt"], 0, sign=True),
            delta_txt("vega_per_pt"), border=True, delta_color="off",
            chart_data=line("vega_per_pt"), chart_type="line",
            help="How much the position gains if trading-time implied volatility rises by one "
                 "point (e.g. 16% to 17%). One trading-time point is about 2.3 points of the usual "
                 "calendar-time volatility, so per calendar point vega is about 2.3 times smaller.")

# ---- Plain-English read-out ---------------------------------------------------------------
late = sc.evaluate(pos, mkt, S=scen_level, minutes=min(5, scen_minutes), vol_shift=vol_shift)
with st.container(border=True, key="erx-readout"):
    g = show
    lines = [
        f"**Direction.** If the S&P 500 rises 1 point, the position "
        f"{'gains' if g['delta'] >= 0 else 'loses'} about {usd(abs(g['delta']), 2)}. "
        f"After a 10-point rise that sensitivity would change by about {usd(abs(g['gamma']) * 10, 2)} "
        f"({'gamma works for you' if g['gamma'] > 0 else 'gamma works against you' if g['gamma'] < 0 else 'no gamma'}).",
        f"**Time.** If nothing moves, time is "
        f"{'costing' if g['theta_per_min'] < 0 else 'earning'} the position about "
        f"{usd(abs(g['theta_per_min']), 2)} a minute right now"
        + (f"; by 3:55 PM that rate would be {usd(abs(late['theta_per_min']), 2)} a minute, and "
           "it keeps rising minute by minute."
           if scen_minutes > 5 else ", and the rate keeps rising minute by minute."),
        f"**Volatility.** One point more trading-time implied volatility is worth "
        f"{usd(g['vega_per_pt'], 0, sign=True)}; per point of the usual calendar-time volatility, "
        f"{usd(g['vega_per_pt'] / clock.VOL_TO_CALENDAR, 0, sign=True)} (at the money, "
        f"{atm_iv:.1%} trading-time is {clock.calendar_vol(atm_iv):.1%} calendar-time).",
        f"**The market's range.** The quotes imply a one-standard-deviation move of "
        f"±{em_now:,.0f} points (±{em_now / spot:.2%}) by the close: about "
        f"{spot - em_now:,.0f} to {spot + em_now:,.0f}.",
    ]
    st.markdown(md("  \n".join(lines)))

# ---------------------------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------------------------

tabs = st.tabs([":material/schedule: Now", ":material/show_chart: Price moves",
                ":material/hourglass_bottom: Passing hours", ":material/grid_view: Scenario map",
                ":material/flag: At 4 PM", ":material/fact_check: Quotes & checks",
                ":material/functions: Method"])
half_width = max(2.5 * em_now, 3 * width, 60, abs(move) + 30)
levels = sc.level_grid(spot, half_width)
later = [m for m in KEY_TIMES if m < c.minutes_left]
time_list = [c.minutes_left] + later

# ---- Now -----------------------------------------------------------------------------------
with tabs[0]:
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.subheader("What you hold")
        rows = []
        for leg in pos.legs:
            q = c.row(leg.kind, leg.strike)
            one = sc.evaluate(sc.Position([leg]), mkt)
            rows.append({"Leg": leg.label(), "Bid": q["bid"], "Ask": q["ask"], "Mid": q["mid"],
                         "Entry": leg.entry, "Implied vol": leg.iv * 100,
                         "Delta $/pt": one["delta"], "Value now": one["value"]})
        st.dataframe(styled(pd.DataFrame(rows), {
            "Bid": "{:.2f}", "Ask": "{:.2f}", "Mid": "{:.2f}", "Entry": "{:.2f}",
            "Implied vol": "{:.2f}%", "Delta $/pt": lambda v: usd(v, 2, sign=True),
            "Value now": lambda v: usd(v)}), hide_index=True, width="stretch", column_config={
            "Entry": st.column_config.Column(help="Premium per index point"),
            "Implied vol": st.column_config.Column(help="Backed out of the leg's mid-quote")})
        st.caption("Bid, ask and mid are observed quotes (per index point; one contract is 100×). "
                   "Implied volatility and delta are computed from them with Black-Scholes.")
    with right:
        st.subheader("Where the value comes from")
        st.plotly_chart(charts.value_split_bar(split["intrinsic"], split["time_value"]),
                        config={**PLOT, "displayModeBar": False})
        st.markdown(md(
            f"Value now **{usd(split['value'])}** = intrinsic value **{usd(split['intrinsic'])}** "
            f"(what it would pay if the index settled where it is now) + time value "
            f"**{usd(split['time_value'])}** (what the market pays for the chance of a move "
            f"in the {clock.minutes_label(c.minutes_left).replace(' ', chr(160))} left). At "
            "4:00 PM the time value is zero."))
        if len(pos.legs) == 1:
            leg = pos.legs[0]
            _, d2 = d1_d2(spot, leg.strike, clock.years(c.minutes_left), leg.iv, mkt.r_eff, mkt.q_eff)
            p_bs = float(N(d2) if leg.kind == "call" else N(-d2))
            above = float(sc.prob_above([leg.strike], spot, c.minutes_left, mkt.r_eff, mkt.q_eff,
                                        c.smile_vol)[0])
            p_smile = above if leg.kind == "call" else 1 - above
            st.markdown(md(
                f"Risk-neutral chance the {leg.kind} finishes in the money: **{p_smile:.0%}** read "
                f"off the whole smile (Hull Ch. 20), {p_bs:.0%} from N(d₂) with this strike's "
                "volatility alone (Hull Ch. 15). The gap is the skew. Both also price how much "
                "investors pay to insure against moves, so neither is a forecast."))

# ---- Price moves ---------------------------------------------------------------------------
with tabs[1]:
    st.subheader("Profit or loss across index levels")
    now_curve = sc.across_levels(pos, mkt, levels, c.minutes_left)
    scen_curve = (sc.across_levels(pos, mkt, levels, scen_minutes, vol_shift)
                  if (scen_minutes != c.minutes_left or vol_shift) else None)
    close_curve = pd.DataFrame({"level": levels, **sc.payoff(pos, levels)})
    st.plotly_chart(charts.pnl_vs_level(now_curve, scen_curve, close_curve, spot, scen_level,
                                        stats.breakevens,
                                        f"At {clock.label(scen_minutes)} (scenario)"), config=PLOT)
    st.caption("Navy: now. Amber: at the scenario's clock time. Dashed gray: at the 4:00 PM close. "
               "As time runs out, the curve bends into the sharp shape of the payoff.")

    st.subheader("Delta turns from a dial into a switch")
    greek = st.segmented_control("Greek", ["Delta", "Gamma", "Theta"], default="Delta",
                                 required=True, label_visibility="collapsed")
    field, ylabel, fmt = {
        "Delta": ("delta", "Delta ($ per index point)", "$,.2f"),
        "Gamma": ("gamma10", "Gamma (change in $ delta per 10 points)", "$,.2f"),
        "Theta": ("theta_per_min", "Theta ($ per minute)", "$,.2f")}[greek]
    curves = pd.concat([sc.across_levels(pos, mkt, levels, m, vol_shift) for m in time_list])
    curves["gamma10"] = curves["gamma"] * 10
    st.plotly_chart(charts.greek_vs_level(curves, field, ylabel, spot, pos.strikes, fmt),
                    config=PLOT)
    st.caption("One line per clock time, light (now) to dark (latest). Dashed lines: the "
               "position's strikes.")
    if len(pos.legs) == 1 and time_list[-1] < c.minutes_left:
        K = pos.legs[0].strike
        a = sc.evaluate(pos, mkt, S=np.array([K - 20, K + 20]), minutes=c.minutes_left)["delta"]
        b = sc.evaluate(pos, mkt, S=np.array([K - 20, K + 20]), minutes=time_list[-1])["delta"]
        per = 100 * pos.legs[0].contracts
        st.markdown(md(
            f"From 20 points below the strike to 20 above, delta moves from "
            f"**{a[0] / per:+.2f}** to **{a[1] / per:+.2f}** per contract at "
            f"{clock.label(c.minutes_left)}, but from **{b[0] / per:+.2f}** to **{b[1] / per:+.2f}** "
            f"at {clock.label(time_list[-1])}. Near the close, a small move decides whether the "
            "option finishes worth something or nothing."))

# ---- Passing hours -------------------------------------------------------------------------
with tabs[2]:
    st.subheader("Hold the index still and let the clock run")
    hold = st.segmented_control("Index held at", ["now", "scenario"], default="now", required=True,
                                format_func=lambda h: f"Today's level ({spot:,.0f})" if h == "now"
                                else f"Scenario level ({scen_level:,.0f})")
    level_held = spot if hold == "now" else scen_level
    td = sc.across_time(pos, mkt, level=level_held, step=1, vol_shift=vol_shift)
    st.plotly_chart(charts.through_the_day_animated(td, day, c.minutes_left, scen_minutes),
                    config=PLOT)
    st.caption("Press ▶ Play to watch value and theta trace out from now to the close, index held "
               "still, or drag the slider to jump straight to a time.")
    pick = td[td["minutes_left"].isin([c.minutes_left, *later, 1])]
    st.dataframe(styled(pd.DataFrame({
        "Clock": pick["clock"], "Value": pick["value"], "P&L": pick["pnl"],
        "Delta $/pt": pick["delta"], "Gamma $Δ/10 pts": pick["gamma"] * 10,
        "Theta $/min": pick["theta_per_min"]}), {
            "Value": lambda v: usd(v), "P&L": lambda v: usd(v, sign=True),
            "Delta $/pt": lambda v: usd(v, 2, sign=True),
            "Gamma $Δ/10 pts": lambda v: usd(v, 2, sign=True),
            "Theta $/min": lambda v: usd(v, 2, sign=True)}), hide_index=True, width="stretch")
    if len(pos.legs) == 1 and c.minutes_left >= 8:
        quarter = sc.evaluate(pos, mkt, S=pos.legs[0].strike, minutes=c.minutes_left / 4)
        full = sc.evaluate(pos, mkt, S=pos.legs[0].strike, minutes=c.minutes_left)
        st.info(md(
            f"**Rule of thumb, at the money:** value grows with √time, gamma and theta with "
            f"1/√time. With a quarter of the time left ({clock.label(c.minutes_left / 4)}), an "
            f"at-the-money option keeps about half its value ({usd(full['value'])} → "
            f"{usd(quarter['value'])}) while its gamma and theta double "
            f"(theta {usd(full['theta_per_min'], 2)} → {usd(quarter['theta_per_min'], 2)} a minute)."))

# ---- Scenario map --------------------------------------------------------------------------
with tabs[3]:
    st.subheader("Profit or loss by move and by time")
    step = nice_step(max(2 * em_now, abs(move)) / 6)          # ±2 standard deviations, 13 rows
    moves = np.arange(-6 * step, 6 * step + 1, step)
    map_times = clock.even_times(c.minutes_left)
    grid = sc.scenario_grid(pos, mkt, moves, map_times, vol_shift)
    grid.columns = ([f"{clock.label(map_times[0])} (now)"] + list(grid.columns[1:-1])
                    + ["4:00 PM close"] if len(map_times) > 1 else [f"{clock.label(map_times[0])} (now)"])
    gap = map_times[1] - map_times[2] if len(map_times) > 2 else 0
    every = {60: "every hour", 30: "every 30 minutes", 15: "every 15 minutes", 5: "every 5 minutes"}
    st.plotly_chart(charts.scenario_heatmap(grid, spot), config={**PLOT, "displayModeBar": False})
    st.caption(md("Columns run from now to the close, "
                  + (every.get(int(round(gap)), "evenly spaced") + " on the clock. " if gap else "")
                  + "Each cell: profit or loss (in $) if the index has moved that far by that time, "
                  "holding each strike's implied volatility"
                  + (f" shifted by {vol_shift * 100:+.1f} points" if vol_shift else "")
                  + f". Rows span about ±2 standard deviations of the move to the close (±{em_now:,.0f} "
                  "points). Green: profit, red: loss; the deepest shade on each side is that side's "
                  "largest amount. The same move is worth very different amounts depending on when "
                  "it happens."))
    with st.expander("3-D view: how a Greek rises toward the close", expanded=False):
        what = st.segmented_control("Surface", ["Gamma", "Theta", "Delta"], default="Gamma",
                                    required=True, label_visibility="collapsed")
        mins = np.unique(np.geomspace(max(c.minutes_left, 1), 1, 48).round().astype(int))[::-1]
        lv = sc.level_grid(spot, half_width, 61)
        fld = {"Gamma": "gamma", "Theta": "theta_per_min", "Delta": "delta"}[what]
        Z = sc.surface(pos, mkt, lv, mins, fld, vol_shift) * (10 if what == "Gamma" else 1)
        zl = {"Gamma": "$Δ per 10 pts", "Theta": "$ per min", "Delta": "$ per pt"}[what]
        st.plotly_chart(charts.surface3d(lv, mins, Z, zl, "$,.2f"),
                        config={**PLOT, "scrollZoom": False})
        st.caption("Drag to turn the surface. The time axis gives each step an equal share of the "
                   "remaining time on a log scale, so the final minutes, where gamma and theta "
                   "explode, are not squeezed into a sliver.")

# ---- At 4 PM --------------------------------------------------------------------------------
with tabs[4]:
    st.subheader("The verdict at the 4:00 PM close")
    pay = pd.DataFrame({"level": levels, **sc.payoff(pos, levels)})
    st.plotly_chart(charts.payoff_chart(pay, pos.net_premium, stats.breakevens, spot, scen_level),
                    config=PLOT)
    p_win = sc.prob_profit(pos, spot, c.minutes_left, mkt.r_eff, mkt.q_eff, c.smile_vol)
    m1, m2, m3, m4, m5 = st.columns([1, 1, 1, 1.45, 1])
    m1.metric("Net premium " + ("paid" if pos.net_premium >= 0 else "received"),
              usd(abs(pos.net_premium)), border=True)
    m2.metric("Maximum profit", usd(stats.max_profit, sign=True), border=True)
    m3.metric("Maximum loss", usd(stats.max_loss), border=True)
    bes = stats.breakevens
    m4.metric("Break-even" + ("s" if len(bes) > 1 else "") + " at the close",
              " – ".join(f"{b:,.{1 if len(bes) > 1 else 2}f}" for b in bes) or "none", border=True,
              help="Exact closing levels where profit is \\$0: " +
                   (", ".join(f"{b:,.2f}" for b in bes) or "none") + ".")
    m5.metric("Chance of a profit", f"{p_win:.0%}", border=True,
              help="Risk-neutral probability, read off the volatility smile (Hull Ch. 20), that "
                   "the index closes where this position makes money. It also prices how much "
                   "investors pay to insure against moves, so it is not a forecast.")
    st.caption("Exact, not read off the chart: profit at the close is a straight line between "
               "strikes, so it is evaluated at every strike and its slope beyond the last one. "
               "Settlement is in cash: payoff = max(S − K, 0) for a call, max(K − S, 0) for a put, "
               "× 100 per contract. Chance of a profit: the risk-neutral probability of closing "
               "on the profitable side of the break-evens, from the quotes now.")

# ---- Quotes & checks ------------------------------------------------------------------------
with tabs[5]:
    st.subheader("Checks on this file and this position")
    icon = {checks.PASS: "✅", checks.WARN: "⚠️", checks.FAIL: "❌", checks.NA: "➖"}
    legs_key = tuple((l.kind, l.side, l.strike, l.contracts, l.entry, l.iv) for l in pos.legs)
    results = monte_carlo_checks(raw, rate, name, legs_key)
    count = {s_: sum(r.status == s_ for r in results) for s_ in icon}
    summary = [badge(f"{count[checks.PASS]} passed", "ok")]
    if count[checks.WARN]:
        summary.append(badge(f"{count[checks.WARN]} warning{'s' * (count[checks.WARN] > 1)}", "scen"))
    if count[checks.FAIL]:
        summary.append(badge(f"{count[checks.FAIL]} failed", "warn"))
    if count[checks.NA]:
        summary.append(badge(f"{count[checks.NA]} not applicable"))
    st.markdown(f'<div class="erx-badges">{"".join(summary)}</div>', unsafe_allow_html=True)
    for chk in results:
        with st.container(border=True, key=f"erx-check-{chk.name}"):
            st.markdown(md(f"{icon[chk.status]} **{chk.name}.** {chk.result}"))
            st.caption(md(f"Compared with: {chk.reference}"))

    st.subheader("The volatility smile")
    st.plotly_chart(charts.smile_chart(c.table, c.forward.value, c.smile_vol, pos.strikes),
                    config=PLOT)
    st.caption(md(
        f"Dots: implied volatility of each out-of-the-money mid-quote; bars: half the bid-ask spread "
        f"in volatility terms. Line: the fitted smile. Forward from put-call parity: "
        f"{c.forward.value:,.2f} ({c.forward.n_strikes} strikes). Volatilities use trading time "
        f"(390 minutes a day, 252 days a year); see Method."))

    st.subheader("Same-day option chain")
    t = c.table
    full = st.toggle("Show every strike and every column", value=False)
    if not full:
        win = max(em_now, 50.0)
        calls = t[t["kind"] == "call"].set_index("strike")
        puts = t[t["kind"] == "put"].set_index("strike")
        ks = [k_ for k_ in strikes if abs(k_ - spot) <= win]
        wide = pd.DataFrame({
            "Call bid": calls["bid"].reindex(ks).values, "Call ask": calls["ask"].reindex(ks).values,
            "Call IV": calls["iv"].reindex(ks).values * 100,
            "Call Δ": calls["delta"].reindex(ks).values,
            "Strike": ks,
            "Put bid": puts["bid"].reindex(ks).values, "Put ask": puts["ask"].reindex(ks).values,
            "Put IV": puts["iv"].reindex(ks).values * 100,
            "Put Δ": puts["delta"].reindex(ks).values})
        held = set(pos.strikes)

        def shade(r):
            if r["Strike"] in held:
                return "background-color: #fdf3dc; font-weight: 600"
            return "background-color: #eaf1fa" if r["Strike"] == atm else ""

        st.dataframe(styled(wide, {
            "Call bid": "{:.2f}", "Call ask": "{:.2f}", "Call IV": "{:.2f}%", "Call Δ": "{:+.3f}",
            "Strike": "{:,.0f}", "Put bid": "{:.2f}", "Put ask": "{:.2f}", "Put IV": "{:.2f}%",
            "Put Δ": "{:+.3f}"}, highlight=shade), hide_index=True, width="stretch",
            height=38 + 35 * len(wide))
        st.caption(md(
            f"Calls on the left, puts on the right, strikes within ±{win:,.0f} points of the index "
            "(one standard deviation of the move to the close). Amber rows: your position's "
            "strikes; blue: at the "
            "money. Bid and ask are observed; IV (trading-time) and Δ are ours, backed out of each "
            "mid-quote. A dash: no usable quote."))
    else:
        view = t[["strike", "kind", "bid", "ask", "mid", "iv", "delta", "gamma", "cboe_delta",
                  "cboe_gamma", "time_value", "flag"]].copy()
        view["iv"] *= 100
        st.dataframe(view, hide_index=True, width="stretch", height=420, column_config={
            "strike": st.column_config.NumberColumn("Strike", format="%,.0f"),
            "kind": "Type", "bid": st.column_config.NumberColumn("Bid", format="%.2f"),
            "ask": st.column_config.NumberColumn("Ask", format="%.2f"),
            "mid": st.column_config.NumberColumn("Mid", format="%.2f"),
            "iv": st.column_config.NumberColumn("Implied vol", format="%.2f%%"),
            "delta": st.column_config.NumberColumn("Delta", format="%.4f"),
            "gamma": st.column_config.NumberColumn("Gamma", format="%.5f"),
            "cboe_delta": st.column_config.NumberColumn("File's delta", format="%.4f"),
            "cboe_gamma": st.column_config.NumberColumn("File's gamma", format="%.5f"),
            "time_value": st.column_config.NumberColumn("Time value", format="%.2f"),
            "flag": "Data flag"})
    st.download_button("Download this chain with our implied volatilities and Greeks (CSV)",
                       t.drop(columns=["symbol"], errors="ignore").to_csv(index=False).encode(),
                       file_name=f"chain_with_greeks_{day:%Y-%m-%d}.csv", mime="text/csv")

# ---- Method ---------------------------------------------------------------------------------
with tabs[6]:
    st.subheader("How the numbers are made")
    st.markdown(md(f"""
**Data.** {"The sample snapshot is **made-up data** in Cboe's download layout, written by `data/make_pseudo_quotes.py` from known inputs (index 7,680.00, 16% at-the-money volatility with a skew, r = 3.75%, q = 1.20%), so the app can be checked against them. It is not market data." if snap.is_pseudo else f"Uploaded file `{snap.source}`, read in memory only."}
Only SPXW options that expire on the quote date are used: European, cash-settled at the 4:00 PM close.

**Forward.** Put-call parity on the ten strikes nearest the index, F = K + e^(rT)(c − p) (Hull eq. 17.3), median of the estimates. The dividend yield is backed out of F.

**Implied volatility and Greeks.** Black-Scholes-Merton with a dividend yield (Hull eqs. 17.4–17.5); implied volatility solved from each mid-quote; Greeks from Hull Table 19.6. Quotes with no bid, crossed quotes or prices outside no-arbitrage bounds are flagged and never priced.

**Time.** Volatility runs on the trading clock: T = minutes to the close ÷ (390 × 252). Interest runs on the calendar clock, so rates are restated per trading year (× 98,280 / 525,600). Price, delta, gamma and theta do not depend on this choice, because each quote's volatility is backed out with the same T. Two things do: the annualized volatility figure and vega, which is per point of it. One trading-time point is √(525,600 / 98,280) ≈ 2.31 points of the usual calendar-time volatility, so both are labeled "trading-time".

**Scenarios (modeled).** Each strike keeps its own implied volatility as the index moves and time passes ("sticky strike", Hull Ch. 20), shifted only if you set a volatility scenario. Risk-free rate: {rate:.2%} a year (an assumption you can change).

**Chances (risk-neutral).** The chance of closing above a level is read off the smile: a narrow call spread around that level, grown at the risk-free rate, pays about $1 if the index closes above it, so its price is that probability (Breeden-Litzenberger; Hull Ch. 20). With a flat smile it equals N(d₂). The chance of a profit adds up the stretches between the exact break-evens where the position makes money. The smile is a smoothing spline through the out-of-the-money quotes, weighted by how tight each quote is; beyond the quoted strikes it continues in a straight line. Risk-neutral probabilities also price how much investors pay to insure against moves, so they are not forecasts.

**Checks.** Tests in `tests/` compare every formula with an independent reference: Hull Examples 15.6, 17.1 and 19.1–19.6, DerivaGem output, the course's payoff examples, put-call parity, finite differences and Monte Carlo simulation. The Checks section of the previous tab runs data checks on whatever file is loaded.

**Limitations.**
- Black-Scholes assumes constant volatility and a lognormal index; real same-day volatility shifts during the day, and jumps (news, data releases) are not modeled.
- One snapshot: scenarios show what the model implies, not what the market will quote later.
- Delayed quotes can be stale; the risk-free rate is an assumption.
- Monthly AM-settled SPX options, early-close days and positions held overnight are out of scope.
- For teaching, not trading advice.

**AI use.** Built with Claude (Anthropic) as a coding agent under the team's supervision; see `AI_LOG.md` in the repository.
"""))
