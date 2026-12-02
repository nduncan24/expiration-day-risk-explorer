# AI log

Three records in one file: how you used AI, what the critic found, and your examiner practice. Add
rows as you go; the rubric (criterion 5) looks for this file.

## 1. AI use
One row per meaningful use, as the syllabus requires. It also shows which parts you need to be able
to explain at the demo.

| Date | Who | Tool and model | What we asked | What we kept or changed | How we checked it |
|---|---|---|---|---|---|
| 2026-12-02 | (team to confirm) | Claude (Anthropic), Claude Opus 5.5, claude.ai coding session | Read the template, rubric, the course's demo apps and our topic; draft a product spec (`docs/SPEC.md`) | Team chose Plotly charts, a light navy theme, multi-leg strategies as the first stretch feature, and the proposed sample-data inputs | Nik reviewed the spec section by section before any code |
| 2026-12-02 | (team to confirm) | Claude Opus 5.5 | M1: `pricing.py` (prices, Greeks, implied volatility with a dividend yield) and `clock.py` | Kept the template's functions; DerivaGem test first failed by 0.00007: traced to Hull rounding T to 0.3846 (DerivaGem uses 20/52), documented tolerance | 57 tests against Hull Examples 15.6, 17.1, 19.1–19.6, DerivaGem, parity, finite differences |
| 2026-12-02 | (team to confirm) | Claude Opus 5.5 | M2: sample-data generator and Cboe reader (`chain.py`) | A test caught a convention error: interest was charged over trading-time T (5.3× too much). Fixed by restating rates per trading year; rule added to `AGENTS.md` | Recovers the generator's forward and smile; hand-built edge-case files |
| 2026-12-02 | (team to confirm) | Claude Opus 5.5 | M3: multi-leg positions, scenarios, exact payoff statistics, live checks with Monte Carlo | Nothing material changed | The professor's payoff and strategy numbers; identities; Monte Carlo within 4 standard errors |
| 2026-12-02 | (team to confirm) | Claude Opus 5.5 | M4: Streamlit interface (`app.py`, `charts.py`, theme) | A full run with stand-in modules (196 input combinations) found a chart bug (duplicate `hovermode`); fixed. No web fonts, to avoid sending viewers' IP addresses to a third party | Page runs for every strategy; app smoke tests added for GitHub Actions; visual review of the deployed app still to do |
| 2026-12-02 | (team to confirm) | Claude Opus 5.5 | Deploy on Streamlit Community Cloud, review every tab of the live app by screenshot, fix what it found; add the risk-neutral chance of a profit | Review found: a stray backslash before dollar amounts, uneven KPI cards, rainbow line colors, a label on top of the legend, "$-546" style numbers, a theta line that jumped back to 0 at 4:00 PM, a scenario map so wide most cells were identical, a 3-D chart that captured page scrolling. All fixed. Adding the probability exposed that the fitted smile, extrapolated as a quadratic past the quoted strikes, implied probabilities above 1; it now continues in a straight line | Probability: N(d2) with a flat smile; on the sample smile, area under P(above) = forward and = call price grown at r; 240 app runs with stand-in modules; live app re-checked by screenshot |
| 2026-12-02 | (team to confirm) | Claude Opus 5.5 | Verify the critic's 7 findings (fresh-session review of commit `842540c`) and fix each with a test | All 7 confirmed by rerunning them. Kept the fixes the critic proposed, except: early closes use NYSE's published calendar (checked against the press releases, not the critic's suggestion of Cboe's); pre-open files are refused rather than warned; the stale-index check warns at a 2-point gap | Price and vega reproduced under both time conventions (ratio 2.3126); 111 tests plus app tests in GitHub Actions; live app re-checked |

## 2. Critic review
Run the critic agent in a **new chat session**, before each milestone and before the demo. Log every
finding, including the ones you decide not to fix, and say why. Check each finding yourself: a
second agent's opinion is not proof.

| Date | Commit reviewed | Finding | Severity (high/med/low) | What we did | Test added |
|---|---|---|---|---|---|
| | | | | | |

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
