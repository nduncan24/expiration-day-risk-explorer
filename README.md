# Expiration-Day Risk Explorer

MSF 8615 Derivatives, Villanova University · Team: Nik Duncan, Raghav Vohra, Aiden Lalonde

**Live app:** https://expiration-day-risk-explorer.streamlit.app

What is a same-day S&P 500 option worth right now, how sensitive is it, and how fast does that
change as the index moves and the clock runs to the 4:00 PM close? This app starts from option
quotes, backs out implied volatilities and the Greeks, and shows how hypothetical index moves and
passing hours change a position's modeled value, payoff and Greeks. It is the app half of our
group's topic, **same-day (0DTE) options**, in the course's *Options and Portfolio Risk* list.

## The question

Why do delta, gamma and theta change so violently in an option's final hours, and what does that
mean in dollars for a position held on expiration day? The app answers it for one option or a
multi-leg strategy, from real-format quotes, minute by minute until the close.

## Inputs and outputs

**Inputs**
- **Quotes:** the sample snapshot (default), or your own Cboe delayed-quotes download (CSV).
- **Position:** single option, vertical spread, straddle, strangle, iron condor or butterfly;
  call or put; buy or sell; strike; distance between strikes; contracts; entry at the mid-quote
  or paying the spread.
- **Scenario (modeled):** an index move in points, a clock time before 4:00 PM, and an optional
  shift in implied volatility.
- **Assumption:** the risk-free rate (default 3.75% a year).

**Outputs**
- Value, profit or loss, and the Greeks in dollars: delta ($ per index point), gamma (change in
  $ delta per 10 points), theta ($ per minute), vega ($ per volatility point), now and under the
  scenario, with a plain-English read-out.
- **Now:** intrinsic vs. time value, the legs' quotes and implied volatilities, the risk-neutral
  chance of finishing in the money (from the smile, and from N(d2) for comparison), the market's
  expected range to the close.
- **Price moves:** profit or loss across index levels now, at the scenario time and at the close;
  delta, gamma or theta across levels at several clock times ("a dial becomes a switch").
- **Passing hours:** value and theta per minute from now to 4:00 PM with the index held still.
- **Scenario map:** profit or loss by index move (about ±2 standard deviations) and clock time,
  through the 4:00 PM close; optional 3-D view of a Greek.
- **At 4 PM:** payoff and profit at settlement, exact break-evens, maximum profit and loss, and the
  risk-neutral chance of a profit.
- **Quotes & checks:** live checks on the loaded file and position, the volatility smile, the chain
  near the money (calls and puts side by side) or in full, with our implied volatilities and
  Greeks (downloadable).

Every quote is labeled *observed*; every scenario number is labeled *modeled*.

## Data

| File in `data/` | Source | Date and time | Can it be public? |
|---|---|---|---|
| `spx_pseudo_0dte_quotes_2026-11-05.csv` | **Made-up (pseudo) data** written by `data/make_pseudo_quotes.py` in the layout of Cboe's SPX delayed-quotes download | Labeled Thu Nov 5, 2026, 10:00 AM ET | Yes: not market data |

The generator's inputs are known, so the tests can check that the app recovers them:

| Input | Value |
|---|---|
| Index level | 7,680.00 |
| Expirations | SPXW Nov 5, 2026 (same day, 360 trading minutes left) and Nov 6 (to test the filter) |
| Rates | r = 3.75%, q = 1.20% a year, continuously compounded |
| Smile | 16% at the money (trading-time), skew −0.10 and curvature 0.03 in standardized moneyness |
| Strikes | 7,480 to 7,880, every 5 points |
| Bid and ask | A spread that widens with price, noise from a fixed seed (8615), Cboe's ticks (0.05 below \$3, 0.10 above); far calls have no bid |

**Real quotes.** Upload a Cboe download (cboe.com → SPX → delayed quotes → option chain, today's
expiration, all strikes → Download CSV) without opening it in Excel. The file is read in memory
and never saved or committed. Licensed data (Bloomberg, FactSet, WRDS) does not go into this
repository or into AI tools.

**The real file we tested with.** On Dec 2, 2026 at 1:45 PM ET, Nik downloaded Cboe's free delayed
quotes for SPX (same-day SPXW) and ran them through the app to test it on real data. Cboe asks for
prior approval before its data or other website content is used beyond viewing
([Use of Cboe Content](https://www.cboe.com/use-of-content)), so the file is not in this repository
and is not redistributed in any form; the README and demo script quote only summary results of our
checks on it (share of quotes inside their spreads, our deltas vs. Cboe's, one at-the-money
volatility). The file was read by Claude (Anthropic) in the coding session logged in `AI_LOG.md`,
to find what the app got wrong; nothing else from it was kept. It contains public market quotes
only, no personal data. Because the file is not shared, those results cannot be reproduced from
the repository; the tests check the same code paths on hand-built files in the same layout. We did not
ask Cboe whether that counts as use beyond viewing, and on reflection it may; we will not send Cboe files
to AI tools again without Cboe's approval.

## Method

| Step | What and why | Reference |
|---|---|---|
| Keep same-day SPXW options | PM-settled at the 4:00 PM close, European, cash. Monthly AM-settled SPX is left out | Cboe contract specifications |
| Forward | Put-call parity on the 10 strikes nearest the index: F = K + e^(rT)(c − p), median | Hull eq. 17.3 |
| Implied volatility | Solve Black-Scholes for each mid-quote (bisection with Newton steps); none if the price breaks a no-arbitrage bound | Hull Ch. 15, 17 |
| Greeks | Closed forms with a dividend yield | Hull Table 19.6 |
| Smile | Cubic smoothing spline in ln(K/F) through the out-of-the-money quotes, weight = 1 / half-spread in volatility, smoothed until the weighted residuals are about what mids scattered inside their spreads would give; beyond the quoted strikes it continues in a straight line. A quadratic (our first version) could not follow a real same-day skew: on a real Dec 2, 2026 file it priced 7% of out-of-the-money quotes inside their spreads, the spline 97% | Hull Ch. 20 |
| Scenarios | Each strike keeps its implied volatility ("sticky strike"), optionally shifted | Hull Ch. 20 |
| Payoff statistics | Exact: profit is linear between strikes, so it is evaluated at every strike plus the slope beyond the last | Hull Ch. 12 |
| Risk-neutral chances | P(close above K) = −e^(rT) dC/dK, from a narrow call spread priced off the smile (Breeden-Litzenberger); equals N(d2) with a flat smile. Chance of a profit: the probability of the stretches between break-evens where profit is positive. Not forecasts | Hull Ch. 15, 20 |
| Monte Carlo check | Simulated index at the close under the same model, discounted average payoff | Hull Ch. 21 |

**Time.** Volatility runs on the trading clock: T = minutes to the close / (390 × 252) years, so
"3:45 PM" means T = 15 / 98,280. Interest runs on the calendar clock, so annual rates are restated
per trading year (× 98,280 / 525,600) before they are combined with T. Price, delta, gamma and
theta do not depend on the convention, because each quote's volatility is backed out with the same
T. Two things do: the annualized volatility figure and vega, which is per point of it. One
trading-time point is √(525,600 / 98,280) ≈ 2.31 points of the usual calendar-time volatility (the
basis of VIX1D and most quote screens): the sample's at-the-money 16.0% is 37.0% calendar-time,
and vega per calendar point is 2.31 times smaller. The app labels both "trading-time" and shows the
calendar-time equivalent next to vega (`tests/test_greeks.py` checks all of this).

**Units on screen.** Prices per index point (one SPX contract = \$100 × the index); position values
in dollars; delta in \$ per index point; gamma as the change in \$ delta per 10 points; theta in
\$ per trading minute (a rate at that instant: near the close the next minute costs more, because
the rate keeps rising); vega in \$ per trading-time volatility point.

## Tests

Run `pytest`. Each test compares the code with a number checked independently: 122 tests where
Streamlit is installed, as in GitHub Actions (every push runs them; see the green check marks on
the [commit list](https://github.com/nduncan24/expiration-day-risk-explorer/commits/main)), or
114 where it is not and the app smoke tests are skipped.

| What is checked | Independent reference |
|---|---|
| Black-Scholes price | Hull Example 15.6, p. 355 (c = 4.76, p = 0.81); Example 17.1, p. 392 (index call with dividend yield, c = 51.83) |
| Delta, theta, gamma, vega | Hull Examples 19.1 (0.522), 19.2 (−4.31 a year), 19.4 (0.066), 19.6 (12.1), pp. 423–436 |
| All Greeks to six decimals | DerivaGem 4.00a output for the same option (from the course's Ch. 19 slides): price 2.400534, delta 0.521605, gamma 0.065544, vega 0.121055, rho 0.08907. DerivaGem uses T = 20/52 exactly; the price agrees within 0.00001, consistent with DerivaGem's approximation of N(x) |
| Greeks | Finite differences of the price function (another method) |
| Identities and limits | Put-call parity with a dividend yield; put delta = call delta − e^(−qT); the formula converges to the payoff just before 4:00 PM; ¼ of the time → ½ the value, 2× gamma and theta at the money |
| Time convention | Price, delta, gamma and theta per minute are the same under trading-time and calendar-time T; volatility and vega differ by exactly √(525,600 / 98,280) = 2.3126 (hand arithmetic) |
| No-arbitrage bounds | Hull Ch. 11 examples: call lower bound 3.71 (S0 = 20, K = 18, r = 10%, T = 1); put lower bound 2.01 (S0 = 37, K = 40, r = 5%, T = 0.5) |
| Implied volatility | Round trip price → volatility → price; refuses prices outside no-arbitrage bounds |
| Reading Cboe files | Values typed by hand from the sample file; the layout of a real Cboe download (Dec 2, 2026: every field quoted, a comma before the time); a hand-built file with Cboe's Mid column and PM times; malformed files, monthly SPX, quotes after the close or before the open, a date with no time, an early-close day (NYSE's published calendar), repeated rows |
| Forward | Recovers the generator's forward (7,680.13) within 0.05 points; exact on noise-free prices |
| Implied volatilities and smile | Within what each bid-ask spread allows of the generator's true smile; the fitted smile within 0.002 everywhere; 100% of quotes priced inside the spread. A steep same-day skew with a kink at the money (shaped like the real Dec 2 file's): at least 90% inside the spreads and within 0.01 of the true smile near the money (the old quadratic fails this test) |
| Greeks vs. the file | Agree with the file's Delta (within 0.01) and Gamma columns. On the sample those columns were written by our own generator with the same formulas, so this shows the app recovers the true Greeks from noisy bid-ask quotes; it does not check the formulas (the Hull and DerivaGem rows do) |
| Risk-neutral chances | N(d2) computed with Python's standard library when the smile is flat (above a strike; a long call's profit = above its break-even; a put's = below); on the sample's skewed smile, two identities of the risk-neutral distribution: the area under P(close above x) equals the forward, and from K upward equals the call price grown at r; long + short chances add to 1 |
| Payoffs and strategies | The professor's numbers: long call 405 at 17.65 → +\$235 at 425, break-even 422.65; long put 405 at 20 → +\$500 at 380, break-even 385; straddle, butterfly and iron condor maxima, minima and break-evens from the payoff-builder page |
| Positions | Long + short = 0 at any level and time; spread Greeks = sum of leg Greeks; paying the spread costs half the spread per leg (Hull problem 10.27) |
| Monte Carlo | Agrees with the closed form within 4 standard errors for a single option, an iron condor and a butterfly |
| Live checks | All pass on the sample (one expected warning: three far calls have no bid); a stale index level triggers a warning, and a wrong leg volatility fails the "value = mid-quotes" check |
| Intrinsic and time value | Hand arithmetic: index 7,700, long 7,680 call → intrinsic \$2,000; put → 0; short call → −\$2,000 |
| App | The page runs for every strategy and shows the sample's mid-quote value (`tests/test_app.py`) |
| Regression (not independent) | Our presentation's numbers (\$3,410 call at 9:30, theta −\$4 and −\$39 a minute, delta 0.41 → 0.59 vs. 0.08 → 0.92), computed with this same model |
| Same-day index option | DerivaGem 4.00a for S = K = 7,680, 16%, r = 3.75%, q = 1.2%, 360 trading minutes left: price and all Greeks, call and put, agree to every decimal DerivaGem shows (call 30.0267042, delta 0.5057573; put 29.3094066, delta −0.4941987) (run by Raghav, Dec 6, 2026, with Claude operating Excel). Rates are annual, as DerivaGem takes them (not the app's rates restated per trading year), so this checks the formula on a same-day index option, not the sample's 29.70 quote |

**What the tests cannot establish.** They confirm that the code implements Black-Scholes correctly
and reads the data correctly. They do not show that Black-Scholes is the right model for a real
same-day option (see Limitations), and tolerances reflect the precision of each reference
(Hull prints 2–3 digits; DerivaGem 6 decimals; quotes are rounded to 0.05).

## How to run

In a GitHub Codespace, or in VS Code on your laptop (first follow `docs/local-setup.md`):

```
pip install -r requirements.txt
pytest
streamlit run app.py
```

To rebuild the sample file: `python data/make_pseudo_quotes.py` (it writes the same file again).

## Limitations

- **Model.** Black-Scholes assumes constant volatility and a lognormal index. Real same-day
  volatility moves during the day and around news, and the index can jump; scenarios hold each
  strike's volatility fixed unless you shift it.
- **One snapshot.** Scenarios show what the model implies, not what the market will quote later.
- **Data.** The default file is made-up; its numbers illustrate the method and say nothing about the
  market. Delayed quotes can be stale. The risk-free rate is an assumption.
- **Scope.** Same-day SPXW options only: no monthly AM-settled SPX, no early-close days (files from
  them are refused, using NYSE's published calendar through 2028), no quotes from before the open, no
  positions held overnight, no early exercise (SPX is European).
- **Not advice.** For teaching, not trading.
- **Also.** Do keep in mind that for this scenario, values are at the model's mid-price and that closing a position means selling at the bid price.

## AI use

Built with Claude (Anthropic) as a coding agent, under the team's direction, from a product spec
the team approved (`docs/SPEC.md`). Details, the critic's review and examiner practice are in
`AI_LOG.md`.

## Team contributions

| Name | GitHub username | Main contributions |
|---|---|---|
| Nik Duncan | nduncan24 | Project lead: spec decisions, supervision of the build, review |
| Raghav Vohra | ragotm | DerivaGem check of the same-day index option (`tests/test_greeks.py`); demo Part 2 |
| Aiden Lalonde | MrMust-ache | Visual design (theme, sidebar, icons, responsive cards) and the animated Passing hours chart; demo Part 3 |

## Files in this repository

| File | What it is for |
|---|---|
| `app.py` | The Streamlit page: inputs, layout, text. No formulas |
| `pricing.py` | Black-Scholes prices, Greeks and implied volatility (with the template's original functions) |
| `clock.py` | The trading-day clock: minutes to the close, T in years, rate conversion |
| `chain.py` | Cboe file reader, same-day filter, parity forward, implied volatilities, Greeks, smile |
| `scenarios.py` | Positions and strategies, scenarios, exact payoff statistics |
| `checks.py` | The live checks shown in the app, including Monte Carlo |
| `charts.py` | Plotly figures in the app's style |
| `data/` | The sample file and the script that writes it |
| `tests/` | The checks listed above |
| `docs/SPEC.md` | The product spec the app was built from |
| `docs/demo-script.md` | Who presents what on Dec 8, with the numbers to show and likely questions |
| `docs/screenshots/` | Backup screenshots of every tab of the live app (Dec 6, sample data), in case the app is down at the demo |
| `AI_LOG.md`, `AGENTS.md`, `PLAN.md`, `RUBRIC.md`, `docs/` | From the course template: AI log, agent rules, working plan, rubric, guides |
