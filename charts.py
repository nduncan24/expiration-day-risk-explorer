"""Plotly figures in the app's visual style. Display only: every number plotted comes from
scenarios.py, chain.py or checks.py. No Streamlit code.

Color meaning, the same on every chart:
    navy   the position now (observed quotes)          amber  the scenario (modeled)
    gray   at the 4:00 PM close / reference lines     green / red  profit / loss only
"""
from __future__ import annotations

from datetime import date, datetime

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import clock

NAVY, NAVY_2, AMBER, GREEN, RED = "#0b2d72", "#4f7cc4", "#a3650a", "#1f7a46", "#b3261e"
GRAY, LIGHT, INK, INK_2 = "#64748b", "#e2e8f0", "#1e293b", "#475569"
FONT = ('-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif')
TIME_STOPS = ["#b4c6e7", "#4f7cc4", "#0b2d72", "#06173d"]   # early (light) to late (dark)


def time_colors(n: int) -> list[str]:
    """n shades of navy from light (now) to near-black (latest clock time), one per line."""
    if n <= 1:
        return [NAVY]
    rgb = [tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)) for h in TIME_STOPS]
    out = []
    for i in range(n):
        x = i / (n - 1) * (len(rgb) - 1)
        j = min(int(x), len(rgb) - 2)
        f = x - j
        r, g, b = (round(a + (z - a) * f) for a, z in zip(rgb[j], rgb[j + 1]))
        out.append(f"#{r:02x}{g:02x}{b:02x}")
    return out


def _layout(fig: go.Figure, height: int = 420, title: str | None = None, **kw) -> go.Figure:
    settings = dict(
        template="plotly_white", height=height, font=dict(family=FONT, size=13, color=INK),
        margin=dict(l=10, r=10, t=48 if title else 16, b=10), hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.05, xanchor="left", x=0,
                    bgcolor="rgba(0,0,0,0)", font=dict(size=12)),
        hoverlabel=dict(font=dict(family=FONT, size=12)))
    if title:
        settings["title"] = dict(text=title, x=0, xanchor="left", font=dict(size=15, color=INK))
    settings.update(kw)                 # chart-specific settings win over the defaults
    fig.update_layout(**settings)
    fig.update_xaxes(showgrid=True, gridcolor="#f1f5f9", zeroline=False, linecolor=LIGHT,
                     ticks="outside", tickcolor=LIGHT)
    fig.update_yaxes(showgrid=True, gridcolor="#f1f5f9", zeroline=False, linecolor=LIGHT)
    return fig


def _vline(fig, x, text, color=GRAY, dash="dot", row=None, col=None, position="top"):
    kw = dict(row=row, col=col) if row else {}
    fig.add_vline(x=x, line=dict(color=color, width=1.2, dash=dash), **kw)
    fig.add_annotation(x=x, y=1.0 if position == "top" else 0.0, yref="paper", text=text,
                       showarrow=False, yanchor="top" if position == "top" else "bottom",
                       xanchor="left", xshift=4, yshift=-3 if position == "top" else 3,
                       font=dict(size=11, color=color),
                       bgcolor="rgba(255,255,255,0.85)")


def _label_spot(fig, spot, xs, ys_list, text, color=NAVY):
    """Reference line at the index now, labeled at the top of the plot unless a curve passes
    there, in which case the label goes to the bottom."""
    ys = np.concatenate([np.asarray(y, dtype=float) for y in ys_list])
    lo, hi = float(np.nanmin(ys)), float(np.nanmax(ys))
    at = max(float(np.interp(spot, xs, np.asarray(y, dtype=float))) for y in ys_list)
    high = hi > lo and (at - lo) / (hi - lo) > 0.7
    _vline(fig, spot, text, color, position="bottom" if high else "top")


def _zero(fig, row=None, col=None):
    kw = dict(row=row, col=col) if row else {}
    fig.add_hline(y=0, line=dict(color="#94a3b8", width=1), **kw)


def clock_axis(day: date, minutes_left) -> list[datetime]:
    """Datetimes on the quote date for minutes-left values, so time axes read like a clock."""
    return [datetime.combine(day, clock.clock_time(m)) for m in np.atleast_1d(minutes_left)]


# ---------------------------------------------------------------------------------------------

def pnl_vs_level(now: pd.DataFrame, scen: pd.DataFrame | None, close: pd.DataFrame, spot: float,
                 scenario_level: float, breakevens, scenario_label: str) -> go.Figure:
    """P&L across index levels: now (navy), at the scenario time (amber), at the close (gray)."""
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=close["level"], y=close["profit"], name="At the 4:00 PM close",
                             line=dict(color=GRAY, width=2, dash="dash"),
                             hovertemplate="%{y:$,.0f}"))
    if scen is not None:
        fig.add_trace(go.Scatter(x=scen["level"], y=scen["pnl"], name=scenario_label,
                                 line=dict(color=AMBER, width=3), hovertemplate="%{y:$,.0f}"))
    fig.add_trace(go.Scatter(x=now["level"], y=now["pnl"], name="Now (from the quotes)",
                             line=dict(color=NAVY, width=3), hovertemplate="%{y:$,.0f}"))
    _zero(fig)
    ys = [close["profit"], now["pnl"]] + ([scen["pnl"]] if scen is not None else [])
    _label_spot(fig, spot, now["level"], ys, f"index now {spot:,.0f}")
    if abs(scenario_level - spot) > 1e-9:
        _vline(fig, scenario_level, f"scenario {scenario_level:,.0f}", AMBER, position="bottom")
    for be in breakevens:
        if now["level"].min() <= be <= now["level"].max():
            fig.add_trace(go.Scatter(x=[be], y=[0], mode="markers", showlegend=False,
                                     marker=dict(color=GRAY, size=8, symbol="diamond"),
                                     hovertemplate=f"break-even at the close {be:,.1f}<extra></extra>"))
    _layout(fig, 430, yaxis_title="Profit or loss ($)", xaxis_title="S&P 500 index level")
    fig.update_yaxes(tickformat="$,.0f")
    fig.update_xaxes(tickformat=",.0f")
    return fig


def greek_vs_level(curves: pd.DataFrame, field: str, ylabel: str, spot: float, strikes,
                   fmt: str) -> go.Figure:
    """One Greek across index levels, one line per clock time (light = early, dark = late)."""
    fig = go.Figure()
    times = list(dict.fromkeys(curves["clock"]))
    colors = time_colors(len(times))
    for i, t in enumerate(times):
        d = curves[curves["clock"] == t]
        fig.add_trace(go.Scatter(x=d["level"], y=d[field], name=t,
                                 line=dict(width=3 if i == len(times) - 1 else 2, color=colors[i]),
                                 hovertemplate="%{y:" + fmt + "}"))
    _zero(fig)
    _vline(fig, spot, f"index now {spot:,.0f}", NAVY)
    for k in strikes:
        fig.add_vline(x=k, line=dict(color=LIGHT, width=1, dash="dash"))
    _layout(fig, 400, yaxis_title=ylabel, xaxis_title="S&P 500 index level",
            legend_title_text="Clock time  ")
    fig.update_xaxes(tickformat=",.0f")
    fig.update_yaxes(tickformat=fmt)
    return fig


def through_the_day_animated(df: pd.DataFrame, day: date, now_minutes: int,
                             scenario_minutes: int, n_frames: int = 70) -> go.Figure:
    """Index held still: position value (top) and theta in $ per minute (bottom) until the close,
    with a Plotly play button and a scrub slider. It opens fully drawn (slider at 4:00 PM), so the
    chart is readable before anyone touches it; Play redraws it from now to the close, frame by
    frame, and the slider's first stop is the quote time itself."""
    x = clock_axis(day, df["minutes_left"])
    n = len(df)
    reveal_at = sorted(set(np.linspace(1, n, min(n_frames, n), dtype=int)))
    value = df["value"].to_numpy()
    theta = df["theta_per_min"].where(df["minutes_left"] > 0).to_numpy()
    theta_neg = bool(df["theta_per_min"].iloc[0] < 0)
    theta_color = RED if theta_neg else GREEN
    theta_fill = "rgba(179,38,30,0.08)" if theta_neg else "rgba(31,122,70,0.08)"

    frames = [go.Frame(name=clock.label(df["minutes_left"].iloc[k - 1]), traces=[0, 1],
                       data=[go.Scatter(x=x[:k], y=value[:k]), go.Scatter(x=x[:k], y=theta[:k])])
              for k in reveal_at]

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.1,
                        subplot_titles=("Position value ($)", "Theta: $ per minute of time passing"),
                        row_heights=[0.55, 0.45])
    k0 = reveal_at[-1]                 # open on the whole day
    fig.add_trace(go.Scatter(x=x[:k0], y=value[:k0], name="Value", line=dict(color=NAVY, width=3),
                             hovertemplate="%{y:$,.0f}"), row=1, col=1)
    fig.add_trace(go.Scatter(x=x[:k0], y=theta[:k0], name="Theta per minute",
                             line=dict(color=theta_color, width=2.5), fill="tozeroy",
                             fillcolor=theta_fill, hovertemplate="%{y:$,.2f} per min"), row=2, col=1)
    for r in (1, 2):
        _zero(fig, row=r, col=1)
    if scenario_minutes != now_minutes:
        fig.add_vline(x=clock_axis(day, [scenario_minutes])[0],
                      line=dict(color=AMBER, width=1.5, dash="dot"))
    fig.frames = frames

    pad1 = 0.06 * (np.nanmax(value) - np.nanmin(value) or 1.0)
    pad2 = 0.06 * (np.nanmax(theta) - np.nanmin(theta) or 1.0)
    _layout(fig, 560, showlegend=False, margin=dict(l=10, r=10, t=76, b=10),
            updatemenus=[dict(
                type="buttons", direction="left", x=0, y=1.16, xanchor="left", yanchor="bottom",
                buttons=[
                    dict(label="▶  Play", method="animate",
                         args=[None, {"frame": {"duration": 70, "redraw": True},
                                      "fromcurrent": False, "transition": {"duration": 0}}]),
                    dict(label="Reset", method="animate",
                         args=[[frames[0].name], {"frame": {"duration": 0, "redraw": True},
                                                  "mode": "immediate"}]),
                ])],
            sliders=[dict(
                active=len(frames) - 1, x=0, y=-0.06, len=1.0, pad=dict(t=30),
                currentvalue=dict(prefix="Clock time: ", font=dict(size=12, color=INK_2)),
                steps=[dict(method="animate", label=f.name,
                           args=[[f.name], {"frame": {"duration": 0, "redraw": True},
                                            "mode": "immediate"}])
                       for f in frames])])
    fig.update_xaxes(range=[x[0], x[-1]], row=1, col=1)
    fig.update_xaxes(range=[x[0], x[-1]], tickformat="%-I:%M %p", row=2, col=1)
    fig.update_yaxes(range=[np.nanmin(value) - pad1, np.nanmax(value) + pad1],
                     tickformat="$,.0f", row=1, col=1)
    fig.update_yaxes(range=[np.nanmin(theta) - pad2, np.nanmax(theta) + pad2],
                     tickformat="$,.0f", row=2, col=1)
    fig.update_annotations(font=dict(size=13, color=INK_2), x=0, xanchor="left")
    return fig


def signed_usd(v: float, d: int = 0) -> str:
    """-$1,234 / $1,234 / $0 with a true minus sign, for chart text."""
    if round(abs(v), d) == 0:
        return "$0"
    return ("−$" if v < 0 else "$") + f"{abs(v):,.{d}f}"


def _pnl_colorscale(lo: float, hi: float) -> tuple[list, float, float]:
    """Red for losses, green for profits, near-white at exactly $0, each side scaled to its own
    largest amount (so a capped loss still reads as red next to a large profit)."""
    pale = "#f8fafc"
    if lo < 0 < hi:
        return [[0, RED], [-lo / (hi - lo), pale], [1, GREEN]], lo, hi
    if hi > 0:
        return [[0, pale], [1, GREEN]], 0.0, hi
    if lo < 0:
        return [[0, RED], [1, pale]], lo, 0.0
    return [[0, pale], [1, pale]], -1.0, 1.0


def scenario_heatmap(grid: pd.DataFrame, spot: float) -> go.Figure:
    """P&L by index move (rows) and clock time (columns); green = profit, red = loss."""
    z = grid.to_numpy(dtype=float)
    scale, zmin, zmax = _pnl_colorscale(float(np.nanmin(z)), float(np.nanmax(z)))
    ylab = [("0 pts" if m == 0 else f"{'+' if m > 0 else '−'}{abs(m):,.0f} pts") +
            f"  →  {spot + m:,.0f}" for m in grid.index]
    text = [[signed_usd(v) for v in row] for row in z]
    fig = go.Figure(go.Heatmap(
        z=z, x=list(grid.columns), y=ylab, text=text, texttemplate="%{text}",
        textfont=dict(size=11), zmin=zmin, zmax=zmax, xgap=2, ygap=2,
        colorscale=scale, showscale=False,
        hovertemplate="move %{y}<br>by %{x}<br>P&L %{text}<extra></extra>"))
    _layout(fig, 60 + 32 * len(ylab), hovermode="closest",
            xaxis_title="If the move has happened by…", yaxis_title="Index move from now")
    fig.update_xaxes(side="top", showgrid=False, ticks="")
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return fig


def surface3d(levels, minutes, Z, zlabel: str, fmt: str) -> go.Figure:
    """3-D view of one output over index level and clock time.

    `minutes` should be spaced more tightly near the close (e.g. geometric), and they are plotted
    at equal steps, so the last minutes, where gamma and theta explode, get room on the axis.
    """
    tlabels = [clock.label(m) for m in minutes]
    n = len(minutes)
    ticks = sorted({int(round(i)) for i in np.linspace(0, n - 1, 6)})
    fig = go.Figure(go.Surface(
        x=np.asarray(levels), y=np.arange(n), z=Z, colorscale="Blues", showscale=False,
        hovertemplate="index %{x:,.0f}<br>%{customdata}<br>" + zlabel + " %{z:" + fmt + "}<extra></extra>",
        customdata=np.array([[t] * len(levels) for t in tlabels]),
        contours=dict(z=dict(show=True, usecolormap=True, project_z=True, width=1))))
    axis = dict(backgroundcolor="#ffffff", gridcolor="#e2e8f0", showspikes=False)
    fig.update_layout(
        template="plotly_white", height=600, font=dict(family=FONT, size=12, color=INK),
        margin=dict(l=0, r=0, t=0, b=0),
        scene=dict(xaxis=dict(title="Index level", tickformat=",.0f", **axis),
                   yaxis=dict(title="Clock time (stretched near the close)", tickvals=ticks,
                              ticktext=[tlabels[i] for i in ticks], **axis),
                   zaxis=dict(title=zlabel, tickformat=fmt, **axis),
                   aspectmode="manual", aspectratio=dict(x=1.45, y=1.45, z=0.8),
                   camera=dict(eye=dict(x=1.5, y=-1.6, z=0.85), center=dict(x=0, y=0, z=-0.12))))
    return fig


def payoff_chart(pay: pd.DataFrame, net_premium: float, breakevens, spot: float,
                 scenario_level: float) -> go.Figure:
    """Profit at the 4:00 PM settlement, green above zero and red below."""
    y = pay["profit"].to_numpy()
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=pay["level"], y=np.where(y >= 0, y, 0), fill="tozeroy",
                             line=dict(width=0), fillcolor="rgba(31,122,70,0.15)",
                             hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=pay["level"], y=np.where(y < 0, y, 0), fill="tozeroy",
                             line=dict(width=0), fillcolor="rgba(179,38,30,0.12)",
                             hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=pay["level"], y=y, name="Profit at the close",
                             line=dict(color=NAVY, width=3), hovertemplate="%{y:$,.0f}"))
    fig.add_trace(go.Scatter(x=pay["level"], y=pay["payoff"], name="Payoff (before premium)",
                             line=dict(color=GRAY, width=1.5, dash="dot"), hovertemplate="%{y:$,.0f}"))
    _zero(fig)
    _label_spot(fig, spot, pay["level"], [y, pay["payoff"]], f"index now {spot:,.0f}")
    if abs(scenario_level - spot) > 1e-9:
        _vline(fig, scenario_level, f"scenario {scenario_level:,.0f}", AMBER, position="bottom")
    for be in breakevens:
        if pay["level"].min() <= be <= pay["level"].max():
            rising = np.interp(be + 1, pay["level"], y) > np.interp(be - 1, pay["level"], y)
            fig.add_trace(go.Scatter(x=[be], y=[0], mode="markers+text", text=[f"{be:,.1f}"],
                                     textposition="top left" if rising else "top right",
                                     showlegend=False,
                                     marker=dict(color=INK, size=8, symbol="diamond"),
                                     hovertemplate="break-even %{x:,.2f}<extra></extra>"))
    _layout(fig, 430, yaxis_title="Profit or loss at the close ($)", xaxis_title="Closing index level")
    fig.update_yaxes(tickformat="$,.0f")
    fig.update_xaxes(tickformat=",.0f")
    return fig


def smile_chart(table: pd.DataFrame, forward: float, smile_vol, held_strikes) -> go.Figure:
    """Implied volatility by strike: out-of-the-money quotes (dots, with bid-ask range as error
    bars) and the fitted smile (line)."""
    otm = table[((table["kind"] == "put") & (table["strike"] < forward)) |
                ((table["kind"] == "call") & (table["strike"] >= forward))].dropna(subset=["iv"])
    half = ((otm["ask"] - otm["bid"]) / 2 / otm["vega"]).clip(upper=0.2)
    fig = go.Figure()
    for kind, color in (("put", NAVY_2), ("call", NAVY)):
        d = otm[otm["kind"] == kind]
        fig.add_trace(go.Scatter(
            x=d["strike"], y=d["iv"] * 100, mode="markers", name=f"Out-of-the-money {kind}s",
            marker=dict(color=color, size=6),
            error_y=dict(type="data", array=half[d.index] * 100, color=LIGHT, thickness=1, width=0),
            hovertemplate="strike %{x:,.0f}<br>implied vol %{y:.2f}%<extra></extra>"))
    # Draw the smile where there are quotes to fit (plus a margin and the held strikes). Real files
    # list strikes thousands of points away with no usable quote; across them the straight-line
    # continuation would dwarf the smile itself.
    lo = min([otm["strike"].min(), *held_strikes]) if len(otm) else table["strike"].min()
    hi = max([otm["strike"].max(), *held_strikes]) if len(otm) else table["strike"].max()
    pad = 0.1 * max(hi - lo, 10.0)
    K = np.linspace(lo - pad, hi + pad, 300)
    fig.add_trace(go.Scatter(x=K, y=smile_vol(K) * 100, name="Fitted smile",
                             line=dict(color=AMBER, width=2.5), hoverinfo="skip"))
    _vline(fig, forward, f"forward {forward:,.1f}", GRAY)
    for k in held_strikes:
        fig.add_vline(x=k, line=dict(color=AMBER, width=1, dash="dash"))
    _layout(fig, 380, hovermode="closest", yaxis_title="Implied volatility (%, trading-time)",
            xaxis_title="Strike")
    fig.update_xaxes(tickformat=",.0f", range=[lo - pad, hi + pad])
    return fig


def value_split_bar(intrinsic: float, time_value: float) -> go.Figure:
    """One horizontal bar: intrinsic value plus time value = the position's value now."""
    fig = go.Figure()
    fig.add_trace(go.Bar(y=[""], x=[intrinsic], orientation="h", name="Intrinsic value",
                         marker_color=NAVY, hovertemplate="intrinsic %{x:$,.0f}<extra></extra>"))
    fig.add_trace(go.Bar(y=[""], x=[time_value], orientation="h", name="Time value",
                         marker_color=AMBER, hovertemplate="time value %{x:$,.0f}<extra></extra>"))
    _layout(fig, 140, barmode="relative", hovermode="closest")
    fig.update_xaxes(tickformat="$,.0f")
    fig.update_yaxes(showgrid=False, showticklabels=False)
    return fig
