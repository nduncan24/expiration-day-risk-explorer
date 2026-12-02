# PLAN.md

The team's working plan. Agents read and update this file, so a new session can pick up where
the last one stopped. Keep it short; replace old content instead of adding to it.

## Current goal
Ship the Expiration-Day Risk Explorer described in `docs/SPEC.md` for the Dec 8 demo. Built,
tested, deployed (https://expiration-day-risk-explorer.streamlit.app) and reviewed by screenshot;
next, the critic review and the team's own commits.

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

## Next steps
1. Critic review in a fresh session (Nik, in VS Code); log findings and fixes in `AI_LOG.md`.
2. Teammates' own commits (see `docs/SPEC.md` section 11); examiner practice; rehearse
   `docs/demo-script.md`; backup screenshots of each tab just before the demo.
3. Stretch, if time allows: live delayed quotes (S3), several snapshots in one day (S2).

## Open questions
- Should the demo also show a real Cboe download from a trading day (taken by a teammate)?
