# PLAN.md

The team's working plan. Agents read and update this file, so a new session can pick up where
the last one stopped. Keep it short; replace old content instead of adding to it.

## Current goal
Ship the Expiration-Day Risk Explorer described in `docs/SPEC.md` for the Dec 8 demo. Built,
tested, deployed (https://expiration-day-risk-explorer.streamlit.app), reviewed by screenshot and by
the critic (Dec 2, all 7 findings fixed with tests); next, the team's own commits.

## Decisions so far
- 2026-12-02: Topic from the instructor: expiration-day risk explorer (real quotes → Greeks →
  hypothetical price moves and passing hours → value, payoff, Greeks).
- 2026-12-02: Same-day SPXW options only (PM-settled, European, cash). Sample data is made-up quotes
  in Cboe's layout (public); real Cboe files are uploaded at run time and never saved.
- 2026-12-02: Time: volatility on the trading clock (T = minutes / 98,280); rates restated per trading
  year before they meet T (`clock.rate_in_trading_time`).
- 2026-12-02: Scenarios hold each strike's implied volatility ("sticky strike"), optionally shifted.
- 2026-12-02: Plotly charts; light Villanova-navy theme; no web fonts (privacy).
- 2026-12-02: Strategies: single, vertical, straddle, strangle, iron condor, butterfly (stretch S1 done).
- 2026-12-02: Probabilities shown are risk-neutral, read off the smile (labeled "not a forecast").
  Past the quoted strikes the smile continues in a straight line (a quadratic implied P > 1).
- 2026-12-02 (real Cboe file, 1:45 PM): the smile is a spread-weighted smoothing spline; a
  quadratic could not follow a real same-day skew. The reader handles the real file's layout.
- 2026-12-02 (critic review): vega and the volatility slider are labeled "trading-time", with the
  calendar-time equivalent shown; files are refused on early-close days (NYSE calendar), before the
  open, with no time on the Date line, or with conflicting repeated rows; a stale index level warns.

## Next steps
1. Nik's own commit: the critic findings and their fixes in `AI_LOG.md` section 2.
2. Teammates' own commits (see `docs/SPEC.md` section 11); examiner practice; rehearse
   `docs/demo-script.md`; backup screenshots of each tab are in `docs/screenshots/` (Dec 6).
3. Stretch, if time allows: live delayed quotes (S3), several snapshots in one day (S2).

## Open questions
- Should the demo also show a real Cboe download from a trading day (taken by a teammate)?
