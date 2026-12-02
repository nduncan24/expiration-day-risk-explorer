# PLAN.md

The team's working plan. Agents read and update this file, so a new session can pick up where
the last one stopped. Keep it short; replace old content instead of adding to it.

## Current goal
Ship the Expiration-Day Risk Explorer described in `docs/SPEC.md` for the Dec 8 demo: core built
and tested; next, deploy, review the live app by screenshot, then the critic review.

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

## Next steps
1. Push to GitHub (needs the Claude GitHub app on this repo) and confirm the Actions tests pass.
2. Deploy on share.streamlit.io (repo `nduncan24/expiration-day-risk-explorer`, branch `main`,
   file `app.py`); add the link to the README.
3. Review every tab of the deployed app by screenshot; fix layout issues.
4. Critic review in a fresh session (Nik, in VS Code); log findings and fixes in `AI_LOG.md`.
5. Teammates' own commits (see `docs/SPEC.md` section 11); examiner practice; demo script; backup
   screenshots.
6. Stretch, if time allows: live delayed quotes (S3), several snapshots in one day (S2).

## Open questions
- Should the demo also show a real Cboe download from a trading day (taken by a teammate)?
