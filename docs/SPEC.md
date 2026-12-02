# Product spec: Expiration-Day Risk Explorer

MSF 8615 Derivatives, Villanova · Team: Nik Duncan, Raghav Vohra, Aiden Lalonde · Approved Dec 2, 2026

This is the blueprint the app is built from. It is written before any code, so the team can
approve the design once and the build does not have to be redone. `PLAN.md` points the coding
agent here.

---

## 1. The assignment, and how this design answers it

Topic area: **Options and Portfolio Risk**. App: **Expiration-day risk explorer**:
*"Start with real quotes, compute the greeks, and show how hypothetical price moves and passing
hours affect the option's modeled value, payoff, and greeks."*

| The assignment asks for | Where the app delivers it |
|---|---|
| Start with real quotes | A same-day SPX option chain in Cboe's download layout: a dated sample file to start, or the user's own Cboe download |
| Compute the greeks | Implied volatility backed out of each quote, then delta, gamma, theta and vega for every contract |
| Hypothetical price moves | An index-move control (points or %), plus charts across a range of index levels |
| Passing hours | A clock control from 9:30 AM to 4:00 PM, plus charts across the trading day |
| Modeled value, payoff, and greeks | Shown for the current moment, for any scenario, and at the 4:00 PM settlement |

**The question the app answers:** *What is a same-day SPX option worth right now, how sensitive is
it, and how do its value and Greeks change as the index moves and the clock runs to 4:00 PM?*

Design principle, from the rubric: "Scope, sound reasoning, and verifiable results matter more than
feature count or visual polish." So the app does a focused set of things, each built to a very high
standard, with every displayed number traceable to an independent check.

## 2. Users and what they need

| User | What they want to learn | What the app gives them |
|---|---|---|
| A classmate who just learned the Greeks (Dec 1 and 3) | What delta, gamma and theta mean in dollars, and why they explode near the close | Plain-English readouts next to every number; the "dial becomes a switch" chart |
| A trader looking at a 0DTE position | "If SPX drops 20 points by 2 PM, what is my P&L and my new delta?" | The scenario controls and the move-by-time P&L map |
| The professor, grading | Is every number right, and how do we know? | An in-app **Checks** panel, the test suite, and a README verification table |
| A recruiter | Does this team understand options and build carefully? | A clean, professional interface and honest limitations |

## 3. Scope

**In scope (core)**
1. Load one quote snapshot: same-day SPXW options (PM-settled at the 4:00 PM close, European, cash).
2. Derive the forward from put-call parity, then implied volatility and Greeks for every quote.
3. Pick one contract (call or put, any strike), buy or sell it, any number of contracts.
4. Show value, intrinsic and time value, P&L, delta, gamma, theta and vega, now and under any
   scenario of index move and time of day.
5. Payoff and profit at the 4:00 PM settlement, with break-even, maximum gain and maximum loss.
6. A quotes table and volatility-smile chart, with data-quality flags.
7. An in-app Checks panel that shows the verification results live.
8. A Method and limitations page.

**Out of scope (stated as limitations)**
- AM-settled monthly SPX options (settled at the open, not the close).
- Overnight positions, dividends paid during the day, early exercise (SPX is European).
- Volatility that changes during the day: scenarios hold each strike's implied volatility fixed
  ("sticky strike") unless the user overrides it.
- Trading advice.

**Stretch (only after the core is built, verified and deployed)**
- S1. Multi-leg positions (vertical spread, iron condor, straddle): Greeks add up across legs.
  Relevant because about 95% of retail 0DTE trades are defined-risk spreads (Cboe, Q3 2026).
- S2. Several snapshots from one day (for example 10:00, 12:30 and 3:45): compare what the model
  predicted at 10:00 with the quotes at 3:45.
- S3. Live delayed quotes from Yahoo Finance, behind a clearly labeled toggle.

## 4. Screens

```
┌──────────────────────┬──────────────────────────────────────────────────────────────┐
│ SIDEBAR              │  Expiration-Day Risk Explorer                                │
│                      │  What is a same-day SPX option worth, and how fast does that │
│ DATA                 │  change as the index moves and the clock runs to 4:00 PM?    │
│ ◉ Sample snapshot    │  [SAMPLE DATA · made-up quotes in Cboe's layout · 10:00 AM]  │
│ ○ Upload Cboe file   │                                                              │
│ SPX 7,680.00         │  ┌────────┬────────┬────────┬────────┬────────┬────────┐     │
│ Thu Nov 5, 10:00 AM  │  │ Value  │ Delta  │ Gamma  │ Theta  │ Vega   │ Break- │     │
│ 360 min to close     │  │ $2,480 │ +0.51  │ +0.05  │ −$6/min│ +$41   │ even   │     │
│                      │  │ ...    │ per pt │ per 10 │        │ per pt │ 7,705  │     │
│ POSITION             │  └────────┴────────┴────────┴────────┴────────┴────────┘     │
│ Call / Put           │  One sentence per number, in plain English.                   │
│ Strike [7,680 ▾]     │                                                              │
│ Buy / Sell           │  [Now] [Price moves] [Passing hours] [Scenario map]          │
│ Contracts [1]        │  [At 4 PM] [Quotes & checks] [Method]                         │
│                      │                                                              │
│ SCENARIO             │   (tab content: charts and tables, described below)          │
│ Index move  −40 … +40│                                                              │
│ Clock  10:00 ─● 4:00 │                                                              │
│ ▸ Advanced           │                                                              │
└──────────────────────┴──────────────────────────────────────────────────────────────┘
```

(Numbers in the sketch are placeholders, not results.)

**Header and KPI cards.** The data badge always states what the numbers rest on (sample or uploaded
data, quote time). Each card shows the number, its unit, and the change from now to the scenario
when a scenario is set.

**Tabs**

| Tab | Content |
|---|---|
| **Now** | Value split into intrinsic and time value; Greeks in dollars per contract with one plain-English line each; the market's implied range to the close (±1 standard deviation) |
| **Price moves** | Value and P&L across index levels, now versus the scenario time; delta across index levels at several clock times, showing the dial becoming a switch |
| **Passing hours** | Index held fixed; value, delta, gamma and theta per minute from now to 4:00 PM; the "quarter of the time, half the value, double the gamma and theta" rule shown on the chart |
| **Scenario map** | Heat map of P&L by index move (rows) and clock time (columns); optional 3-D surface of gamma over index level and time |
| **At 4 PM** | Payoff and profit at settlement, break-even, maximum gain and loss, the scenario level marked |
| **Quotes & checks** | The chain (bid, ask, mid, our implied volatility and Greeks, Cboe's delta and gamma when the file has them), the smile chart, data flags, and the live Checks panel |
| **Method** | Formulas with Hull references, conventions and units, data provenance, limitations, AI use |

**Advanced (collapsed by default):** volatility for scenarios (market smile, or one flat volatility
the user types), interest rate, and the time convention note.

**Behavior rules**
- Every scenario value is labeled "scenario" or "modeled"; every quote is labeled "observed".
- Invalid inputs never produce a number shown as valid: a quote with no bid, a price below
  intrinsic value, or a file in the wrong format shows a clear message instead.
- At 4:00 PM exactly, value equals intrinsic value and the Greeks are shown as settled, not as
  infinities.

## 5. Visual design

- **Look:** an institutional research tool. Light theme in Villanova navy (it projects well in a
  classroom), generous white space, one accent color, tabular numerals, no decoration that does not
  carry information.
- **Color meaning, used the same way on every chart:** navy = the position now; amber = the
  scenario; green and red only for profit and loss; gray for reference lines (strike, break-even,
  4:00 PM).
- **Type:** a clean sans-serif for text, monospaced figures for numbers; every number with its unit
  ($ per contract, per index point, per minute).
- **Charts:** Plotly, with consistent axes, crosshair hover, annotated reference lines, and the
  same legend order everywhere.
- **Plain English:** each chart has a one-sentence takeaway above it, computed from the data shown
  (for example, "Standing still costs \$X a minute now and \$Y a minute at 3:55").
- **Quality gate:** every screen is checked in the real running app, by screenshot, before it is
  called done.

## 6. Data

**Sample snapshot (the default).** `data/spx_pseudo_0dte_quotes_2026-11-05.csv`, written by
`data/make_pseudo_quotes.py` (run it again and you get the same file). It is **made-up data in
Cboe's download layout**, so it can be published, and because its inputs are known, the tests can
check that the app recovers them.

| Generator input | Value (proposed) |
|---|---|
| Quote time | Thu Nov 5, 2026, 10:00 AM ET (360 trading minutes to the close) |
| Index level | 7,680.00 |
| Expiration | SPXW, Nov 5, 2026, PM-settled |
| Rate and dividend yield | 3.75% and 1.20%, continuously compounded (they barely matter within a day) |
| Smile | A downward-sloping skew like SPX's, around 16% at the money |
| Strikes | Every 5 points from 7,480 to 7,880 |
| Bid and ask | A spread that widens with price, small random noise with a fixed seed, rounded to Cboe's ticks (0.05 below \$3.00, 0.10 above) |

**Upload.** The user can upload a real Cboe delayed-quotes download (`spx_quotedata.csv`). The
reader follows Cboe's layout (two header lines with "Last:" and "Date:", then call columns, strike,
put columns) and tolerates the optional Mid, IV, Delta and Gamma columns. Uploaded data stays in
memory and is never saved or committed.

**Live data (stretch S3).** Only after the core is done, behind a labeled toggle.

**Rules.** No licensed data (Bloomberg, FactSet, WRDS) in the repository or in AI tools. Every file
in `data/` is listed in the README with source, date and terms.

## 7. Method and conventions

| Item | Convention |
|---|---|
| Model | Black-Scholes-Merton with dividend yield (Hull Ch. 15 and 17); Greeks from Hull Table 19.6 |
| Time | Trading minutes to the 4:00 PM close. T = minutes / (390 × 252) years. The quote's implied volatility is backed out with the same convention, so intraday prices and Greeks do not depend on the choice; only the annualized volatility shown does, and it is labeled. |
| Forward | From put-call parity on the strikes nearest the money: c − p = e^(−rT)(F − K) |
| Implied volatility | Solved from each mid-quote (bisection with Newton steps; Brent's method in the first draft of this spec); none if the price breaks a no-arbitrage bound |
| Scenarios | Each strike keeps its implied volatility (sticky strike) unless the user overrides it |
| Units shown | Value in \$ per contract (× 100); delta per index point; gamma as delta change per 10 points; theta in \$ per minute; vega in \$ per volatility point |
| Settlement | Cash, at the 4:00 PM closing index level; payoff = max(S − K, 0) or max(K − S, 0), × 100 |

## 8. Verification plan

Half the grade is "Finance and correctness" plus "Independent verification". Every displayed number
has at least one check that does not reuse the code it checks.

| Displayed number | Independent check | Kind |
|---|---|---|
| Option price | Hull Example 15.6, p. 355: c = 4.76, p = 0.81 | Worked example |
| Delta | Hull Example 19.1, p. 423: 0.522 | Worked example |
| Theta | Hull Example 19.2, p. 428: −4.31 a year (−0.0118 per calendar day) | Worked example |
| Gamma | Hull Example 19.4, p. 432: 0.066 | Worked example |
| Vega | Hull Example 19.6, p. 436: 12.1 | Worked example |
| All Greeks, more decimals | DerivaGem output for the same option, typed in by a teammate (team task) | Worked example |
| All Greeks | Finite differences of the price function | Another method |
| Price | Monte Carlo simulation of the index to the close, within its standard error (the course's Ch. 21/26 method) | Another method |
| Forward and rate | Recover the generator's known forward from the noisy sample quotes | The data itself |
| Implied volatility | Recover the generator's known smile from the sample quotes; round trip price → vol → price | The data itself / identity |
| Fit | Share of quotes our model prices inside the bid-ask spread | The data itself |
| Cboe's delta and gamma | Compare ours with the file's columns, within a stated tolerance | The data itself |
| Payoff and profit | The class numbers: long call 405 at \$17.65 earns \$2.35 a share at 425, break-even \$422.65; long put 405 at \$20 earns \$5 at 380, break-even \$385 | Worked example |
| Identities | Put-call parity; long + short = 0; call payoff − put payoff = S − K; value ≥ intrinsic | Identity |
| Limits | Value → intrinsic at 4:00 PM; delta → 0 or 1; at the money, ¼ of the time → ½ the value, 2× gamma and theta | Limit |
| Edge cases | No bid, crossed quotes, price below intrinsic, deep in or out of the money, 4:00 PM exactly, empty or malformed file | Edge case |

The presentation's numbers (the \$3,410 call, −\$4 and −\$39 a minute) are kept as regression
tests, labeled as *not independent*, since we computed them with the same model.

The Checks panel shows the live results of the data checks (parity forward, share inside bid-ask,
agreement with Cboe's Greeks, identities) for whatever file is loaded.

## 9. Code layout and ownership

| File | What it holds |
|---|---|
| `pricing.py` | Black-Scholes price, Greeks and implied volatility (formulas only, no Streamlit) |
| `clock.py` | Trading-minute clock: minutes to the close, clock labels, T in years |
| `chain.py` | Cboe file reader, parity forward, quote cleaning, chain with implied volatility and Greeks |
| `scenarios.py` | Tables behind every chart: price moves, passing hours, the scenario map, payoff |
| `checks.py` | The live checks shown in the Checks panel |
| `charts.py` | Plotly figures in the app's visual style |
| `app.py` | The Streamlit page only: inputs, layout, text |
| `data/make_pseudo_quotes.py` | Writes the sample snapshot |
| `tests/` | One test file per module, each test naming its source |

The template's `pricing.py` functions and tests stay, so its existing tests keep passing.

## 10. Milestones and quality gates

| # | Milestone | Gate before it counts as done |
|---|---|---|
| M0 | This spec, approved | Team agrees |
| M1 | `pricing.py` and `clock.py` | Hull and identity tests pass |
| M2 | Sample-data generator and `chain.py` | Recovers the generator's forward and smile; edge cases tested |
| M3 | `scenarios.py` and `checks.py` | Class payoff numbers, limits and Monte Carlo agree |
| M4 | Interface: theme, layout, charts | Every screen reviewed by screenshot in the running app |
| M5 | README, Method page, AI log | Data table, verification table, limitations complete |
| M6 | Deployed on Streamlit Community Cloud | Live app reviewed by screenshot |
| M7 | Critic review in a fresh session, then fixes; examiner practice; demo script; backup screenshots | Findings logged in `AI_LOG.md` with what we did |

Each milestone: plan, build in small steps, test against the references above, review, commit, and
one `AI_LOG.md` row.

## 11. Team tasks (each member's own commit, 5 points each)

Each member commits under their own GitHub account (a commit someone else makes for you earns 0):
- **Raghav:** run DerivaGem on the Hull 19.1 option and add its outputs as a test (real verification work).
- **Aiden:** download a real Cboe SPX quote file on a trading day, run it through the app locally, and write up what the Checks panel shows in the README (do not commit the file itself unless its terms allow).
- **Nik:** add the Hull Ch. 19 reference numbers to the tests, or the Results section of the README.
- **Everyone:** presents part of the Dec 8 demo; the examiner agent helps practice.

## 12. Risks and how we handle them

| Risk | Handling |
|---|---|
| Model numbers that look right but are wrong | Independent checks above; critic review in a fresh session |
| Scenario numbers mistaken for market data | Labels and color rules on every number and chart |
| Real Cboe files differ from the sample layout | Tolerant reader, plus tests with a hand-built file and a malformed file |
| Live demo fails on Dec 8 | Deployed app, a local copy, and backup screenshots or a recording |
| Data terms | Sample data in the repo; real files only uploaded at run time |

## 13. Decisions (made Dec 2, 2026)

Decided: Plotly charts; the light Villanova-navy theme; stretch S1 (multi-leg) built into the core,
S3 and S2 next if time allows; the sample-data inputs as proposed. The options considered:

1. **Charts:** Plotly (recommended: richer hover and a 3-D view; adds one package to
   `requirements.txt`) or Altair (already in the template).
2. **Theme:** light Villanova navy (recommended: reads well on a projector) or a dark trading-terminal
   look.
3. **Stretch features:** which of S1 (multi-leg), S2 (several snapshots), S3 (live data) to attempt
   after the core is verified. Recommended order: S1, then S3.
4. **Sample-data inputs** in section 6: keep as proposed, or tie them to the presentation's Nov 5
   example.
