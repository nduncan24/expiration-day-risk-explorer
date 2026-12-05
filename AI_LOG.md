# AI log

Three records in one file: how you used AI, what the critic found, and your examiner practice. Add
rows as you go; the rubric (criterion 5) looks for this file.

## 1. AI use
One row per meaningful use, as the syllabus requires. It also shows which parts you need to be able
to explain at the demo.

| Date | Who | Tool and model | What we asked | What we kept or changed | How we checked it |
|---|---|---|---|---|---|
| 2026-12-02 | Nik Duncan | Claude Code / Claude Opus 5.5 (critic agent, fresh session) | Adversarial review of the app and tests per `.github/agents/critic.agent.md` | Report only, no files changed; 7 findings for the team to triage | pytest (108 passed); independent recompute of the default screen with stdlib Black-76; headless AppTest run for a short position |
| 2026-12-02 | Nik Duncan | Claude (Anthropic), Claude Opus 5.5, claude.ai coding session | Read the template, rubric, the course's demo apps and our topic; draft a product spec (`docs/SPEC.md`) | Team chose Plotly charts, a light navy theme, multi-leg strategies as the first stretch feature, and the proposed sample-data inputs | Nik reviewed the spec section by section before any code |
| 2026-12-02 | Nik Duncan | Claude Opus 5.5 | M1: `pricing.py` (prices, Greeks, implied volatility with a dividend yield) and `clock.py` | Kept the template's functions; DerivaGem test first failed by 0.00007: traced to Hull rounding T to 0.3846 (DerivaGem uses 20/52), documented tolerance | 57 tests against Hull Examples 15.6, 17.1, 19.1–19.6, DerivaGem, parity, finite differences |
| 2026-12-02 | Nik Duncan | Claude Opus 5.5 | M2: sample-data generator and Cboe reader (`chain.py`) | A test caught a convention error: interest was charged over trading-time T (5.3× too much). Fixed by restating rates per trading year; rule added to `AGENTS.md` | Recovers the generator's forward and smile; hand-built edge-case files |
| 2026-12-02 | Nik Duncan | Claude Opus 5.5 | M3: multi-leg positions, scenarios, exact payoff statistics, live checks with Monte Carlo | Nothing material changed | The professor's payoff and strategy numbers; identities; Monte Carlo within 4 standard errors |
| 2026-12-02 | Nik Duncan | Claude Opus 5.5 | M4: Streamlit interface (`app.py`, `charts.py`, theme) | A full run with stand-in modules (196 input combinations) found a chart bug (duplicate `hovermode`); fixed. No web fonts, to avoid sending viewers' IP addresses to a third party | Page runs for every strategy; app smoke tests added for GitHub Actions; visual review of the deployed app still to do |
| 2026-12-02 | Nik Duncan | Claude Opus 5.5 | Deploy on Streamlit Community Cloud, review every tab of the live app by screenshot, fix what it found; add the risk-neutral chance of a profit | Review found: a stray backslash before dollar amounts, uneven KPI cards, rainbow line colors, a label on top of the legend, "$-546" style numbers, a theta line that jumped back to 0 at 4:00 PM, a scenario map so wide most cells were identical, a 3-D chart that captured page scrolling. All fixed. Adding the probability exposed that the fitted smile, extrapolated as a quadratic past the quoted strikes, implied probabilities above 1; it now continues in a straight line | Probability: N(d2) with a flat smile; on the sample smile, area under P(above) = forward and = call price grown at r; 240 app runs with stand-in modules; live app re-checked by screenshot |
| 2026-12-02 | Nik Duncan | Claude Opus 5.5 | Verify the critic's 7 findings (fresh-session review of commit `842540c`) and fix each with a test | All 7 confirmed by rerunning them. Kept the fixes the critic proposed, except: early closes use NYSE's published calendar (checked against the press releases, not the critic's suggestion of Cboe's); pre-open files are refused rather than warned; the stale-index check warns at a 2-point gap | Price and vega reproduced under both time conventions (ratio 2.3126); 111 tests plus app tests in GitHub Actions; live app re-checked |
| 2026-12-02 | Nik Duncan | Claude Opus 5.5 | Run a real Cboe download (SPXW, Dec 2, 2026, 1:45 PM, taken by Nik; not committed) through the app and fix what it shows | The reader refused the file (the fix from the critic review caught a date format it would otherwise have read as 9:30 AM): taught it the real layout. The quadratic smile priced only 7% of out-of-the-money quotes inside their spreads; replaced with a spread-weighted smoothing spline (97%) | Probabilities on the real file: decreasing, within [0, 1], area = forward within 0.003 points; our Greeks vs. Cboe's deltas within 0.02 for 96% of quotes; our IV in calendar time vs. Cboe's IV column (14.6% vs. 14% at the money); new tests on the real layout and a steep skew (the old quadratic fails it) |
| 2026-12-05 | Aiden Lalonde | Claude Code / Sonnet 5 | Visual theme pass on `charts.py`, `app.py`, `.streamlit/config.toml`; validate against accessibility checks before shipping colors | Darkened the scenario amber for contrast (2.95:1 → 4.75:1 against white), unified the neutral grays/gridlines/font stack to one consistent scale across charts, theme and page CSS. Chart color grammar (navy = observed/now, amber = scenario, gray = reference, green/red = profit/loss) left unchanged | A colorblind-safe palette validator (lightness, chroma, CVD separation, contrast); 120/120 pytest; app launched locally with Playwright and screenshotted (Now and Price moves tabs) to confirm it rendered |
| 2026-12-05 | Aiden Lalonde | Claude Code / Sonnet 5 | A screenshot at a smaller laptop width showed the 6-metric KPI row truncating to "$..." and a table scrolling off-screen; asked for a real fix, not just a palette tweak | Added `flex-wrap` so `st.columns` rows (KPI metrics, Now/At-4-PM layouts) reflow instead of truncating; gave bordered cards (`st.metric`, two `st.container(border=True, key=...)` call sites) a white surface + shadow against a soft slate page background, instead of blending flat into it | 120/120 pytest; app launched locally and driven with Playwright at 1440px and 1024px (reproduced the original truncation at 1024px before the fix, confirmed it gone after); screenshotted Now, Price moves and Quotes & checks tabs |
| 2026-12-05 | Aiden Lalonde | Claude Code / Sonnet 5 | Said it still looked "extremely boring"; asked for a custom SVG, not just a palette/layout fix | Hand-drew a small hourglass mark (navy top, one amber drop) for the sidebar and header, in the app's own two brand colors; gave KPI figures a monospace/tabular-numeral treatment for a trading-screen feel; added a navy-to-amber accent bar above the kicker. No web font added; no new dependency; chart color grammar untouched | 120/120 pytest; icon prototyped and screenshotted standalone before embedding, then the full app re-screenshotted at 1440px and 1024px |
| 2026-12-05 | Aiden Lalonde | Claude Code / Sonnet 5 | Asked to "add some more stuff" | Added one Material icon per tab (schedule, show_chart, hourglass_bottom, grid_view, flag, fact_check, functions) and per sidebar section header (query_stats, tune, timeline) -- Streamlit's built-in `:material/name:` icon font, not a new asset or font load | Verified each icon name resolves (no blank/fallback glyphs) in a standalone test app before adding them to `app.py`; 120/120 pytest; full app re-screenshotted |
| 2026-12-05 | Aiden Lalonde | Claude Code / Sonnet 5 | Said it was "so so so so boring", asked to plug in an alternative template | Reskinned with Streamlit's own `[theme.sidebar]` tokens: a dark-navy sidebar (the app's own brand navy, not a new color) against the existing light content area, and swapped `primaryColor` from navy to the amber already used for "scenario" -- now the one live accent (selected states, slider handle, tab underline) throughout. No new dependency; made a light-frame variant of the hourglass mark for the dark sidebar | 120/120 pytest; screenshotted at 1440px, 1024px and on the Quotes & checks tab to check widget legibility against the dark background before pushing |

## 2. Critic review
Run the critic agent in a **new chat session**, before each milestone and before the demo. Log every
finding, including the ones you decide not to fix, and say why. Check each finding yourself: a
second agent's opinion is not proof.

| Date | Commit reviewed | Finding | Severity (high/med/low) | What we did | Test added |
|---|---|---|---|---|---|
| 2026-12-02 | `842540c` | Vega and the volatility slider are per trading-time vol point (1 point = 2.31 calendar points), but README, app and demo script said no Greek depends on the time convention | high | Confirmed by repricing under both conventions (price equal, vega ratio 2.3126). Corrected the claim everywhere; vega readout and slider now say "trading-time" and show the calendar-time figure. Fixed in `9595182` | `test_price_delta_gamma_theta_do_not_depend_on_the_time_convention_but_vega_does` |
| 2026-12-02 | `842540c` | Position value card showed a short position's gains in red (delta_color "inverse") | med | Confirmed: the value is already signed, so a rise is a gain long or short. Same color rule as the P&L card (`9595182`) | `test_a_short_position_colors_its_gains_the_same_on_both_cards` |
| 2026-12-02 | `842540c` | Session hours never checked: early-close days got 240 min instead of 60; a Date line with no time and pre-open files were treated as a full 390-minute day | med | Confirmed. Files are refused on early-close days (NYSE's published calendar, 2025–2028, checked against the press releases), before the 9:30 AM open, or with no time of day (`9595182`) | `test_rejects_an_early_close_day`, `test_rejects_quotes_taken_before_the_open`, `test_rejects_a_date_line_without_a_time` |
| 2026-12-02 | `842540c` | A stale "Last:" index level turns silently into an absurd dividend yield (286% a year for a 5-point gap) and skews intrinsic value and scenarios | med | Confirmed. New live check warns when the index is more than 2 points from the quotes' forward and shows the gap and implied yield (`9595182`) | `test_live_checks_warn_when_the_index_level_is_stale` |
| 2026-12-02 | `842540c` | "Value = payoff at 4:00 PM" check and test compared the payoff rule with itself; Monte Carlo and README wording overstated independence | med | Confirmed. The check now evaluates the formula a millionth of a minute before the close; Monte Carlo wording says it shares the inputs; README says the sample's Greeks columns come from our own generator (`9595182`) | `test_value_just_before_the_close_converges_to_the_payoff` |
| 2026-12-02 | `842540c` | Theta per minute read as "one minute costs", but near the close the next minute costs more (17% more with 2 minutes left) | low | Confirmed. Readout now says it is the rate right now and that it keeps rising (`9595182`) | Wording only; theta itself was already tested against Hull and finite differences |
| 2026-12-02 | `842540c` | No tests for value_split, the warn/fail paths of the live checks or no-arbitrage bound values; repeated rows accepted; SPEC said Brent's method | low | Confirmed. Tests added; exact repeated rows dropped and conflicting ones refused; SPEC corrected to bisection with Newton steps (`9595182`) | `test_value_split_into_intrinsic_and_time_value`, `test_live_checks_fail_when_the_model_does_not_return_the_quotes`, `test_no_arbitrage_bound_values_match_hull`, `test_exact_duplicate_rows_are_dropped_and_conflicting_ones_refused` |

## 3. Examiner practice
Before the demo, run the examiner agent with `RUBRIC.md` and paste its report here. Practice scores
do not determine grades.

- Date and commit reviewed:
- Team members (3-5), GitHub usernames, and own-commit links:
- Evidence inspected and evidence it could not see:

| Criterion | Level | Maximum | Awarded | Evidence and next step |
|---|---|---|---|---|
| 1. Finance | | 25 | | |
| 2. Verification | | 25 | | |
| 3. Working app | | 10 | | |
| 4. Data and privacy | | 10 | | |
| 5. Agent supervision | | 10 | | |
| 6. Group presentation and demo (practice) | | 15 | | |

| Student | GitHub username | Own-account commit link | Criterion 7 (5 or 0) |
|---|---|---|---|
| | | | |

Use the level conversion in `RUBRIC.md`. Mark evidence the examiner could not see "not assessed",
and report a complete total only when every criterion is assessed.
