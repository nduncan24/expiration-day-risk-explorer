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

st.set_page_config(page_title="Expiration-Day Risk Explorer", page_icon="⏳", layout="wide",
                   initial_sidebar_state="expanded")
st.markdown("""
<style>
.block-container {padding-top: 1.4rem; max-width: 1440px;}
.erx-kicker {color:#1d4590; font-weight:700; letter-spacing:.08em; font-size:.76rem;
             text-transform:uppercase; margin-bottom:-.4rem;}
.erx-badges {margin:.2rem 0 .6rem 0;}
.erx-badge {display:inline-block; padding:3px 11px; border-radius:999px; font-size:.8rem;
            font-weight:600; margin:0 6px 6px 0; border:1px solid transparent;}
.erx-badge.warn {background:#fbefe7; color:#a3471c; border-color:#f1d3c2;}
.erx-badge.ok {background:#e6f4ea; color:#1f7a46; border-color:#c9e6d2;}
.erx-badge.info {background:#eaf1fa; color:#0b2d72; border-color:#d3e0f3;}
.erx-badge.scen {background:#fdf3dc; color:#8a5d00; border-color:#f3dfae;}
.erx-legs {font-size:1rem; color:#1e252d; margin:.2rem 0 .8rem 0;}
.erx-muted {color:#4f5965; font-size:.92rem;}
h3 {margin-top:.6rem;}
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


def badge(text: str, kind: str = "info") -> str:
    return f'<span class="erx-badge {kind}">{text}</span>'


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
    st.markdown("### ⏳ Expiration-Day Risk Explorer")
    st.caption("Same-day S&P 500 options (SPXW), from quotes to Greeks to the 4:00 PM close.")

    st.markdown("**1 · Quotes**")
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
    st.markdown("**2 · Position**")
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

    st.markdown("**3 · Scenario** · modeled")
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
        vol_shift = st.slider("Shift every strike's implied volatility (points)", -10.0, 10.0, 0.0,
                              0.5, key="vol_shift",
                              help="0 keeps each strike's volatility from the quotes ('sticky "
                                   "strike'). +2 means 16% becomes 18%.") / 100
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

st.markdown('<div class="erx-kicker">MSF 8615 Derivatives · Options and portfolio risk</div>',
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
    badge(f"{clock.minutes_label(c.minutes_left)} to the close"),
    badge("SPXW · European · cash-settled at the 4:00 PM close"),
]
if is_scenario:
    badges.append(badge(f"SCENARIO · {scen_desc}", "scen"))
st.markdown(f'<div class="erx-badges">{"".join(badges)}</div>', unsafe_allow_html=True)

legs_txt = " · ".join(f"{leg.label()} at {usd(leg.entry, 2)}" for leg in pos.legs)
paid = pos.net_premium
st.markdown(md(f'<div class="erx-legs"><b>{pos.name}:</b> {legs_txt}. '
               f'{"Net premium paid" if paid >= 0 else "Net premium received"}: '
               f"<b>{usd(abs(paid))}</b>.</div>"), unsafe_allow_html=True)

# ---- KPI cards -----------------------------------------------------------------------------
day_curve = sc.across_time(pos, mkt, level=scen_level if is_scenario else None, step=5,
                           vol_shift=vol_shift)
st.caption(md(f"**Showing: {'the scenario (' + scen_desc + '), modeled' if is_scenario else 'now, from the quotes'}.** "
              "Arrows show the change from now."))
show = scen if is_scenario else now


def metric_usd(x: float, d: int = 0, sign: bool = False) -> str:
    """Dollar text for st.metric, with an ASCII minus (st.metric colors a delta by its "-")."""
    return usd(x, d, sign).replace("−", "-")


def delta_txt(key, d=0, scale=1.0):
    if not is_scenario:
        return None
    diff = (scen[key] - now[key]) * scale
    return metric_usd(diff, d, sign=True) if abs(diff) >= 0.5 * 10**-d else None


k = st.columns(6)
k[0].metric("Position value", metric_usd(show["value"]), delta_txt("value"), border=True,
            chart_data=day_curve["value"].round(2).tolist(), chart_type="area",
            delta_color="normal" if pos.net_premium >= 0 else "inverse",
            help="What the position is worth (positive = an asset, negative = a liability). The "
                 "sparkline shows it through the rest of the day if the index stays put.")
k[1].metric("Profit or loss", metric_usd(show["pnl"], sign=True), delta_txt("pnl"), border=True,
            help="Value minus the premium paid (or plus the premium received).")
k[2].metric("Delta · $ per point", metric_usd(show["delta"], 2, sign=True), delta_txt("delta", 2),
            border=True, delta_color="off",
            help="How much the position gains if the S&P 500 rises 1 point. One contract's delta "
                 "of 0.50 means about $50 per point.")
k[3].metric("Gamma · Δ per 10 pts", metric_usd(show["gamma"] * 10, 2, sign=True),
            delta_txt("gamma", 2, 10), border=True, delta_color="off",
            help="How much the dollar delta itself changes if the index moves 10 points. Large "
                 "gamma means the position's risk changes quickly.")
k[4].metric("Theta · $ per minute", metric_usd(show["theta_per_min"], 2, sign=True),
            delta_txt("theta_per_min", 2), border=True, delta_color="off",
            chart_data=day_curve["theta_per_min"].round(4).tolist(), chart_type="area",
            help="What one minute of time passing does to the position if nothing else changes. "
                 "The sparkline shows how it grows toward the close.")
k[5].metric("Vega · $ per vol point", metric_usd(show["vega_per_pt"], 0, sign=True),
            delta_txt("vega_per_pt"), border=True, delta_color="off",
            help="How much the position gains if implied volatility rises by one point "
                 "(e.g. 16% to 17%).")

# ---- Plain-English read-out ---------------------------------------------------------------
late = sc.evaluate(pos, mkt, S=scen_level, minutes=min(5, scen_minutes), vol_shift=vol_shift)
with st.container(border=True):
    g = show
    lines = [
        f"**Direction.** If the S&P 500 rises 1 point, the position "
        f"{'gains' if g['delta'] >= 0 else 'loses'} about {usd(abs(g['delta']), 2)}. "
        f"After a 10-point rise that sensitivity would change by about {usd(abs(g['gamma']) * 10, 2)} "
        f"({'gamma works for you' if g['gamma'] > 0 else 'gamma works against you' if g['gamma'] < 0 else 'no gamma'}).",
        f"**Time.** If nothing moves, one minute "
        f"{'costs' if g['theta_per_min'] < 0 else 'earns'} about {usd(abs(g['theta_per_min']), 2)}"
        + (f"; at 3:55 PM it would be {usd(abs(late['theta_per_min']), 2)} a minute."
           if scen_minutes > 5 else "."),
        f"**Volatility.** One point more implied volatility is worth "
        f"{usd(g['vega_per_pt'], 0, sign=True)}.",
        f"**The market's range.** The quotes imply a one-standard-deviation move of "
        f"±{em_now:,.0f} points (±{em_now / spot:.2%}) by the close: about "
        f"{spot - em_now:,.0f} to {spot + em_now:,.0f}.",
    ]
    st.markdown(md("  \n".join(lines)))

# ---------------------------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------------------------

tabs = st.tabs(["Now", "Price moves", "Passing hours", "Scenario map", "At 4 PM",
                "Quotes & checks", "Method"])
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
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", column_config={
            "Bid": st.column_config.NumberColumn(format="%.2f"),
            "Ask": st.column_config.NumberColumn(format="%.2f"),
            "Mid": st.column_config.NumberColumn(format="%.2f"),
            "Entry": st.column_config.NumberColumn(format="%.2f", help="Premium per index point"),
            "Implied vol": st.column_config.NumberColumn(format="%.2f%%",
                                                         help="Backed out of the leg's mid-quote"),
            "Delta $/pt": st.column_config.NumberColumn(format="$%.2f"),
            "Value now": st.column_config.NumberColumn(format="$%,.0f")})
        st.caption("Bid, ask and mid are observed quotes (per index point; one contract is 100×). "
                   "Implied volatility and delta are computed from them with Black-Scholes.")
    with right:
        st.subheader("Where the value comes from")
        st.plotly_chart(charts.value_split_bar(split["intrinsic"], split["time_value"]),
                        config={"displayModeBar": False})
        st.markdown(md(
            f"Value now **{usd(split['value'])}** = intrinsic value **{usd(split['intrinsic'])}** "
            f"(what it would pay if the index settled where it is now) + time value "
            f"**{usd(split['time_value'])}** (what the market pays for the chance of a move "
            f"in the {clock.minutes_label(c.minutes_left)} left). At 4:00 PM the time value is zero."))
        if len(pos.legs) == 1:
            leg = pos.legs[0]
            _, d2 = d1_d2(spot, leg.strike, clock.years(c.minutes_left), leg.iv, mkt.r_eff, mkt.q_eff)
            p_itm = float(N(d2) if leg.kind == "call" else N(-d2))
            st.markdown(md(f"Risk-neutral chance the {leg.kind} finishes in the money: "
                           f"**{p_itm:.0%}** (N(d₂), Hull Ch. 15). It mixes likelihood with how much "
                           "investors pay to insure against moves, so it is not a forecast."))

# ---- Price moves ---------------------------------------------------------------------------
with tabs[1]:
    st.subheader("Profit or loss across index levels")
    now_curve = sc.across_levels(pos, mkt, levels, c.minutes_left)
    scen_curve = (sc.across_levels(pos, mkt, levels, scen_minutes, vol_shift)
                  if (scen_minutes != c.minutes_left or vol_shift) else None)
    close_curve = pd.DataFrame({"level": levels, **sc.payoff(pos, levels)})
    st.plotly_chart(charts.pnl_vs_level(now_curve, scen_curve, close_curve, spot, scen_level,
                                        stats.breakevens,
                                        f"At {clock.label(scen_minutes)} (scenario)"))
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
    st.plotly_chart(charts.greek_vs_level(curves, field, ylabel, spot, pos.strikes, fmt))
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
    st.plotly_chart(charts.through_the_day(td, day, c.minutes_left, scen_minutes))
    pick = td[td["minutes_left"].isin([c.minutes_left, *later, 1])]
    st.dataframe(pd.DataFrame({
        "Clock": pick["clock"], "Value": pick["value"], "P&L": pick["pnl"],
        "Delta $/pt": pick["delta"], "Gamma $Δ/10 pts": pick["gamma"] * 10,
        "Theta $/min": pick["theta_per_min"]}), hide_index=True, width="stretch",
        column_config={c_: st.column_config.NumberColumn(format=f) for c_, f in [
            ("Value", "$%,.0f"), ("P&L", "$%,.0f"), ("Delta $/pt", "$%.2f"),
            ("Gamma $Δ/10 pts", "$%.2f"), ("Theta $/min", "$%.2f")]})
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
    step = nice_step(span / 6)
    moves = np.arange(-6 * step, 6 * step + 1, step)
    grid = sc.scenario_grid(pos, mkt, moves, time_list, vol_shift)
    st.plotly_chart(charts.scenario_heatmap(grid, spot), config={"displayModeBar": False})
    st.caption(md("Each cell: profit or loss (in $) if the index has moved that far by that time, "
                  "holding each strike's implied volatility"
                  + (f" shifted by {vol_shift * 100:+.1f} points" if vol_shift else "")
                  + ". The same move is worth very different amounts depending on when it happens."))
    with st.expander("3-D view: how a Greek rises toward the close", expanded=False):
        what = st.segmented_control("Surface", ["Gamma", "Theta", "Delta"], default="Gamma",
                                    required=True, label_visibility="collapsed")
        mins = np.unique(np.linspace(c.minutes_left, 2, 40).round().astype(int))[::-1]
        lv = sc.level_grid(spot, half_width, 61)
        fld = {"Gamma": "gamma", "Theta": "theta_per_min", "Delta": "delta"}[what]
        Z = sc.surface(pos, mkt, lv, mins, fld, vol_shift) * (10 if what == "Gamma" else 1)
        zl = {"Gamma": "$Δ per 10 pts", "Theta": "$ per min", "Delta": "$ per pt"}[what]
        st.plotly_chart(charts.surface3d(lv, mins, Z, day, zl, "$,.2f"))

# ---- At 4 PM --------------------------------------------------------------------------------
with tabs[4]:
    st.subheader("The verdict at the 4:00 PM close")
    pay = pd.DataFrame({"level": levels, **sc.payoff(pos, levels)})
    st.plotly_chart(charts.payoff_chart(pay, pos.net_premium, stats.breakevens, spot, scen_level))
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Net premium", metric_usd(abs(pos.net_premium)),
              "paid" if pos.net_premium >= 0 else "received", delta_color="off", border=True)
    m2.metric("Maximum profit", metric_usd(stats.max_profit), border=True)
    m3.metric("Maximum loss", metric_usd(stats.max_loss), border=True)
    m4.metric("Break-even at the close",
              " / ".join(f"{b:,.2f}" for b in stats.breakevens) or "none", border=True)
    st.caption("Exact, not read off the chart: profit at the close is a straight line between "
               "strikes, so it is evaluated at every strike and its slope beyond the last one. "
               "Settlement is in cash: payoff = max(S − K, 0) for a call, max(K − S, 0) for a put, "
               "× 100 per contract.")

# ---- Quotes & checks ------------------------------------------------------------------------
with tabs[5]:
    st.subheader("Checks on this file and this position")
    icon = {checks.PASS: "✅", checks.WARN: "⚠️", checks.FAIL: "❌", checks.NA: "➖"}
    legs_key = tuple((l.kind, l.side, l.strike, l.contracts, l.entry, l.iv) for l in pos.legs)
    for chk in monte_carlo_checks(raw, rate, name, legs_key):
        with st.container(border=True):
            st.markdown(md(f"{icon[chk.status]} **{chk.name}.** {chk.result}"))
            st.caption(md(f"Compared with: {chk.reference}"))

    st.subheader("The volatility smile")
    st.plotly_chart(charts.smile_chart(c.table, c.forward.value, c.smile_vol, pos.strikes))
    st.caption(md(
        f"Dots: implied volatility of each out-of-the-money mid-quote; bars: half the bid-ask spread "
        f"in volatility terms. Line: the fitted smile. Forward from put-call parity: "
        f"{c.forward.value:,.2f} ({c.forward.n_strikes} strikes). Volatilities use trading time "
        f"(390 minutes a day, 252 days a year); see Method."))

    st.subheader("Same-day option chain")
    t = c.table
    view = t[["strike", "kind", "bid", "ask", "mid", "iv", "delta", "gamma", "cboe_delta",
              "cboe_gamma", "time_value", "flag"]].copy()
    view["iv"] *= 100
    st.dataframe(view, hide_index=True, width="stretch", height=380, column_config={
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

**Time.** Volatility runs on the trading clock: T = minutes to the close ÷ (390 × 252). Interest runs on the calendar clock, so rates are restated per trading year (× 98,280 / 525,600). Prices and Greeks do not depend on this choice, because each quote's volatility is backed out with the same T; only the annualized volatility figure does, and it is labeled "trading-time".

**Scenarios (modeled).** Each strike keeps its own implied volatility as the index moves and time passes ("sticky strike", Hull Ch. 20), shifted only if you set a volatility scenario. Risk-free rate: {rate:.2%} a year (an assumption you can change).

**Checks.** Tests in `tests/` compare every formula with an independent reference: Hull Examples 15.6, 17.1 and 19.1–19.6, DerivaGem output, the course's payoff examples, put-call parity, finite differences and Monte Carlo simulation. The Checks section of the previous tab runs data checks on whatever file is loaded.

**Limitations.**
- Black-Scholes assumes constant volatility and a lognormal index; real same-day volatility shifts during the day, and jumps (news, data releases) are not modeled.
- One snapshot: scenarios show what the model implies, not what the market will quote later.
- Delayed quotes can be stale; the risk-free rate is an assumption.
- Monthly AM-settled SPX options, early-close days and positions held overnight are out of scope.
- For teaching, not trading advice.

**AI use.** Built with Claude (Anthropic) as a coding agent under the team's supervision; see `AI_LOG.md` in the repository.
"""))
