# Demo script: Tuesday, Dec 8

About 8 minutes plus questions; adjust to the time you are given. Every member presents (rubric
criterion 6). The numbers below are from the sample snapshot at commit `ee8b11c` and were unchanged by the
critic-review fixes; re-check them on screen before the demo.

Live app: https://expiration-day-risk-explorer.streamlit.app
Backup: the same app run locally (`streamlit run app.py`), then the screenshots of each tab in
`docs/screenshots/` (taken Dec 6 from the live app).

What the rubric asks us to show, and where it happens below:

| Rubric asks us to... | Where |
|---|---|
| Explain the method, input units and what a selected output means | Parts 1 and 2 |
| Trace that output to a check | Part 2 |
| Reason through a changed input or a failure case | Part 3 |
| Explain a limitation and our own decisions | Part 3 and the close |

---

## Part 1 (Nik, about 3 minutes): the question and a tour

1. **The question.** "On expiration day, what is an S&P 500 option worth right now, how sensitive
   is it, and how fast does that change as the index moves and the clock runs to 4:00 PM?" It is
   the app half of our 0DTE presentation.
2. **The badges.** Point at *SAMPLE DATA*: made-up quotes in Cboe's exact download layout, so the
   tests can check the app against known inputs. Real Cboe files can be uploaded; they are never
   saved. SPXW options are European and cash-settled at the 4:00 PM close.
3. **The position.** Buy one 7,680 call at the mid-quote, 29.70 points. One contract is $100 times
   the index, so it costs **$2,970**.
4. **The cards, in plain English** (read the box under them):
   - Delta **+$50.27 per point**: the position gains about $50 if the S&P rises 1 point.
   - Gamma **+$5.37 per 10 points**: after a 10-point rise, that $50 becomes about $55.
   - Theta: time is costing **$4.14 a minute** right now; by 3:55 PM that rate is **$34.93 a
     minute** if nothing moves (a rate at that instant: the next minute costs a bit more still).
   - The quotes imply a one-standard-deviation move of **±74 points** by the close.
5. **Price moves tab.** "Delta turns from a dial into a switch": 20 points either side of the
   strike, delta goes from 0.40 to 0.61 at 10:00 AM, but from 0.01 to 0.99 at 3:55 PM.
6. **Passing hours tab.** With a quarter of the time left (2:30 PM), the option keeps about half its
   value ($2,970 → $1,483) while theta doubles (−$4.14 → −$8.25 a minute): value scales with
   √time, gamma and theta with 1/√time.

## Part 2 (Raghav, about 2.5 minutes): one number, traced to its evidence

Pick **delta = +$50.27** (or the position value) and walk it back:

1. **Observed:** bid 29.50, ask 29.90 → mid 29.70 (Now tab, "What you hold").
2. **Implied volatility:** the app solves Black-Scholes-Merton (with a dividend yield) for the
   volatility that gives back 29.70: **15.98%**. Time is measured in trading minutes:
   T = 360 / (390 × 252).
3. **Delta:** e^(−qT) N(d1) = 0.5027 per unit, × 100 = **$50.27** per index point (Hull Table 19.6).
4. **How we know the formula is right** (Method tab and `tests/`):
   - Hull Example 19.1 (delta 0.522) and Examples 15.6, 17.1, 19.2–19.6.
   - DerivaGem output to six decimals (price 2.400534, delta 0.521605, gamma 0.065544).
   - DerivaGem on a same-day index option (Raghav's run, Dec 6): 7,680 call and put, 16%, 360
     trading minutes left, annual r = 3.75% and q = 1.2%. All twelve numbers match to every decimal
     DerivaGem shows (call price 30.0267042, delta 0.5057573). It checks the formula, not the
     sample's quote: the app restates rates per trading year, so its call is 29.70. Screenshots in
     `docs/derivagem-call.png` and `docs/derivagem-put.png`.
   - Finite differences of the price function (another method), put-call parity.
5. **The live check on this position** (Quotes & checks tab): Monte Carlo with 200,000 paths gives
   **$2,980.51 ± $9.77** against the formula's **$2,970**, 1.1 standard errors apart. An error in
   the pricing formula would show up here. It shares the inputs (rates, each leg's volatility), so
   an error in those would not; the Hull and DerivaGem tests cover them.
6. **What the tests cannot prove:** that Black-Scholes is the right model for a real 0DTE option.
   They show the code implements it correctly and reads the data correctly.

## Part 3 (Aiden, about 2.5 minutes): change the inputs, break it, and its limits

1. **A scenario** (sidebar, labeled *modeled*): move the index **+25 points** and the clock to
   **3:30 PM**. The call is worth **$2,631**, a **−$339** loss even though the index rose: time
   decay outran the move. Delta is now **+$87.83**. Press *Reset scenario* after.
2. **A different position:** *Iron condor*, sell, center 7,680, 20 points apart. At 4 PM tab:
   premium received **$1,340**, maximum profit **+$1,340**, maximum loss **−$660**, break-evens
   **7,646.6 and 7,713.4** (exact, not read off a chart), risk-neutral chance of a profit **36%**.
3. **A failure case the app refuses:** strike **7,880** (single option). It has no bid, so the app
   says it cannot price it instead of showing a number. (Or upload a file that is not a Cboe
   download: the app says what is wrong.)
4. **Limitations:**
   - Black-Scholes assumes constant volatility and no jumps; real same-day volatility moves with
     news.
   - One snapshot: scenarios show what the model implies, not what the market will quote later.
     Each strike keeps its own volatility ("sticky strike").
   - The probabilities are risk-neutral: they include what investors pay for protection, so they
     are not forecasts.

## Close (Nik, 30 seconds): our decisions and AI use

- Decisions: same-day SPXW only; trading-time clock for volatility, calendar clock for interest;
  sample data public, real data uploaded at run time only.
- AI: built with Claude as a coding agent from a spec we approved; a separate critic review in a
  fresh session; everything logged in `AI_LOG.md`.

---

## Questions to expect, with short answers

**Why does theta explode near the close?** Time value of an at-the-money option is roughly
proportional to √(time left). Its rate of decay is proportional to 1/√(time left), so it grows
without bound as time runs out.

**Why "trading-time" volatility?** Volatility happens while the market is open, so T counts trading
minutes (390 a day, 252 days a year). Interest accrues on the calendar, so the rate is restated per
trading year before it meets T. Price, delta, gamma and theta do not depend on the convention,
because each quote's volatility is backed out with the same T. The annualized volatility and vega
do: one trading-time point is √(525,600 / 98,280) ≈ 2.31 calendar-time points, so the app labels
both "trading-time" and shows the calendar-time vega next to it. (Our own critic review caught that
we had first claimed *all* Greeks were unaffected; we fixed the claim and added a test.)

**16% looks low for a same-day option.** That is trading-time. On the usual calendar-time basis,
like VIX1D, the same quote is 37.0%.

**Why is the chance the call finishes in the money 54%, not 50%?** N(d2) with this strike's own
volatility gives 50%. Reading the probability off the whole smile adds the skew: lower strikes have
higher implied volatility, so the risk-neutral distribution leans left, with a fat tail of large
drops balanced by a higher chance of finishing modestly above the strike.

**Why the mid-quote?** It is the fairest single estimate of value. "Pay the spread" shows what a
market order would cost: buy at the ask, sell at the bid.

**How do you get the forward and the dividend yield?** Put-call parity on the ten strikes nearest
the index: F = K + e^(rT)(c − p), median of the estimates (Hull eq. 17.3).

**Why European and cash-settled matters.** No early exercise, so Black-Scholes applies; at 4:00 PM
the option pays max(S − K, 0) × 100 in cash, and the app checks that the Black-Scholes value
converges to that payoff just before the close.

**What would change with real data?** We ran a real Cboe download (Dec 2, 2026, 1:45 PM). It
showed two layout differences the reader now handles, and a same-day skew far steeper than our
first smile (a quadratic) could follow, so the smile became a spread-weighted spline: 97% of quotes
priced inside their spreads. Our Greeks matched Cboe's own deltas within 0.02 for 96% of quotes,
and our volatility, converted to calendar time, matched Cboe's IV column (14.6% vs. 14% at the
money). The Quotes & checks tab is built for that: parity forward, smile fit inside the spread, our Greeks
against the file's, and data-quality flags.

**What does the app refuse, and why?** Files with no time on the Date line (it would not know
the time left), quotes from before the 9:30 AM open or after the 4:00 PM close, early-close days
such as the day after Thanksgiving (NYSE's calendar: the market closes at 1:00 PM, and the clock
assumes 4:00 PM), the same option quoted twice at different prices, and monthly AM-settled SPX.
It warns, without refusing, when the index level on line 1 is more than 2 points from the
quotes' forward.

**Is the sample data real?** No. It is labeled as made-up everywhere; it exists so the tests can
check the app against known inputs.
