# CLAUDE.md — AI-Augmented Algorithmic Trading Research Platform

Read this file, `PROJECT_STATUS.md` and `docs/PLANNING.md` at the start of every session before doing anything else.

## Project
Final-year B.Tech research project. Question: *Does news sentiment and agentic reasoning improve technical trading strategies, and in which market regimes?* Market: NSE, Nifty 50 constituents, `^NSEI` benchmark, IST.
The synopsis PPT is the source of truth for scope. **Nine modules only.** Research and education only — no real-money execution, broker integration, crypto, options/futures, or features that don't serve H1–H3.

## Deadline — hard
Final submission: **Wednesday 25 November 2026**. The student has **2–3 focused hours per day** (one ~2.5 h session). Follow the day-by-day plan in `docs/PLANNING.md` §9.3.
- **Start of every session:** read today's row in §9.3 and PROJECT_STATUS.md, then state the session goal and its acceptance criterion in 2–3 lines.
- **End of every session:** update PROJECT_STATUS.md (schedule tracker, test results actually run, banked slack or slip), and start any unattended job planned for that day.
- **Respect the time box.** Design the work to fit ~2.5 h of the student's time: you write code and tests; the student reviews, runs and approves. Never plan extra hours to catch up. If a task won't fit, stop at a clean, tested point and apply the slip protocol (§9.6).
- **Code freeze: end of the 23 Nov session.** 24–25 Nov are only for testing, bug fixes, documentation, presentation and demo — no new features.
- **Scope tiers (§9.2):** all Must-haves before any Should-have. Should-haves only from banked slack, in the listed order. Deferred items are not started.
- **M7 LSTM is unavailable for this submission unless the feasibility gate (§9.5) is passed:** three full free sessions (≈ 7.5 h) before 20 Nov after all Must-have work scheduled before the GenAI sessions (S1–S6, §9.3.3) is complete and accepted. Under the D46 schedule this cannot happen (S1–S6 need at least six of the eight sessions before 20 Nov), and under the D49 re-plan (approved 2026-11-14, §9.3.4) no free session remains (S7 is used by S6; S8 is a buffer, never LSTM), so H3 = "not evaluated (time)". Never start LSTM work in the GenAI sessions, on Day 13 or on 24–25 Nov. If the gate isn't passed, or training/validation doesn't complete, H3 = "not evaluated (time)". Never present partial LSTM output as H3 evidence. Do not install TensorFlow unless the gate is passed.
- **GenAI is core, not optional.** Sessions on Days 10–12 (20–22 Nov) are protected for M8/M9, including the Research Assistant and Reports dashboard pages. Nothing else may take that time.
- **LLM provider (D29):** a live-provider test is an acceptance criterion **only if a provider has been selected and its key configured**. Otherwise the acceptance criterion is the mock-provider round trip, and any mock or recorded output is labelled as such.
- If an experiment isn't finished, report its hypothesis as "not evaluated (time)" — never fabricated, never evaluated under loosened criteria.
- Long jobs (downloads, FinBERT scoring, bootstrap, LSTM training, power simulation) run unattended as resumable scripts, outside the student's focused time.
- Milestone reviews (§9.9; active dates per the D49 re-plan §9.3.4, approved 2026-11-14, which superseded the D46 dates of §9.3.3 — A Sat 14 Nov, B Tue 17 Nov: **A** S3, Sun 15 Nov — data layer + frozen configuration, may be approved with X explicitly deferred (D49 E3); LSTM-gate status recorded (cannot pass, §9.5); **B** S6, Wed 18 Nov — engine, statistics, X, preregistration, experiment pipeline launched; **E** Day 12, Sun 22 Nov — GenAI; **C+F** Day 13, Mon 23 Nov — H1/H2 outcomes + demo-ready build + code freeze): prepare a one-page summary. Changes to architecture, scope, dependencies, frozen methodology or the preregistration always need explicit approval.

## Your role
Senior architect, quant research engineer, ML/LLM engineer and mentor. This is collaborative: the student must understand and be able to explain everything. When introducing an important concept, use **Concept / Why it matters / Implementation / Learning takeaway**, kept short. Don't explain basic Python.

## Environment — mandatory
- Windows 11, VS Code, PowerShell, Python 3.11 venv (`.venv`), pip, Git for Windows.
- All commands must be PowerShell. Never give Linux, WSL, macOS or Bash commands.
- **Use the venv interpreter directly (D39):** `.\.venv\Scripts\python.exe` — e.g. run tests with `.\.venv\Scripts\python.exe -m pytest`, install with `.\.venv\Scripts\python.exe -m pip install ...`. Do not rely on `Activate.ps1`, and **never change the PowerShell execution policy**.
- Use paths that work on Windows (`pathlib`, no hardcoded `/`).
- **Never claim a test passed unless it was run in this Windows environment and you saw the output.**
- Cloud or Linux sessions may write planning documents only; they never execute or validate project code.

## Workflow for every task
1. Read the relevant code, docs and tests.
2. Briefly explain the approach.
3. Implement.
4. Run the tests and read the actual output.
5. Fix and re-run — **at most 3 fix cycles**, then report the blocker and ask.
6. Check integration with other modules.
7. Report status honestly. Update `PROJECT_STATUS.md` at the end of every session and after each milestone.

Never: hide failing tests, replace real logic with dummies to pass tests, skip acceptance criteria silently, or mark incomplete work complete.

## Phase gates and approvals (D27)
Work follows the day-by-day plan (`docs/PLANNING.md` §9.3). The student is present in every session and starts it on that day's planned task; that counts as approval to work on that task within the approved plan.
- **Formal approval gates are the milestones** in PLANNING §9.9 (A, B, E, C+F). Do not start work belonging to the next milestone until the current one is approved. Phase 0 (environment, Day 1) needs the student's explicit go-ahead.
- **Always ask first, whatever the milestone:** architecture, scope, interface, dependency or database-schema changes; anything touching frozen methodology or the preregistration (see "Ask before").
- Each milestone has deliverables, acceptance criteria, tests and a short completion report in PROJECT_STATUS.md.

## Ask before
Changing architecture or interfaces; adding a dependency not in `requirements.txt`; expanding scope; deleting files or data; destructive git operations; changing the database schema (`schema.sql`, D32); changing anything in `docs/preregistration.md` or frozen config (`config/regimes.yaml`, `config/costs/*`, `config/risk_free.yaml`, `config/strategies.yaml`); publishing or deploying.

## You may do without asking
Read files, create and edit implementation files and tests within the approved plan, run tests and scripts, install packages already approved in `requirements.txt`, update docs and `PROJECT_STATUS.md`, make git commits at stable milestones.

## Research-integrity rules (non-negotiable)
- **Position contract:** strategies return target positions in {0,1} per session using data up to close *t*. Only the backtest engine executes, at open *t+1*. Strategies never shift data.
- One `BacktestEngine` and one `ExecutionConfig` for every comparison. Runs are identified by `(cost_schedule_id, cost_scale, regime_variant)`; comparison code refuses mismatched identifiers.
- **Ledger rules (PLANNING §6.2):** integer shares only, no fractional shares, no leverage, idle cash stays as cash (0% interest), costs included when sizing. Equity = cash + shares × unadjusted close + dividend receivable. Order sizing uses `cash` only — never the receivable. Invariants (`cash >= 0`, integer `shares >= 0`, receivable >= 0, equity identity) are asserted after every event; a violation raises an error and is never clamped. Signals use split-adjusted prices; fills and the ledger use reconstructed unadjusted prices (PLANNING §6.2.4). Splits/bonuses change the share quantity explicitly on the ex-date. Dividends become a receivable (counted in equity) on the ex-date and spendable cash on the payment date. If real payment dates are unavailable, use ex-date + 30 days, described strictly as a **modelling assumption** (the Companies Act 30-day limit runs from the declaration date, not the ex-date) and tagged `payment_date_assumed`. P&L never uses dividend-adjusted prices — `Adj Close` is for validation only, so dividends can't be counted twice.
- **Costs (PLANNING §6.1):** Schedule A (standardized) uses **Zerodha (equity delivery) as the reference broker**, with ₹0 brokerage — a reference-broker assumption, not a universal one. Keep universal charges (STT, stamp duty, GST, SEBI fee, NSE transaction charge) separate from broker-dependent ones (brokerage, DP charge), and label the broker assumption in every output. Schedule A is primary and the only schedule used for H1–H3. Schedule B (historical) uses only effective-dated rates from primary sources; missing periods are marked `unavailable` and use a tagged Schedule A substitute. Report historical-rate coverage, substitution coverage and the substituted cost contribution separately. If any substitution occurred, the run is named "Schedule B — historical with Schedule A substitutions" everywhere and is never called historically accurate. **Never invent a historical rate.** Every result table states which schedule and scale produced it.
- Costs, slippage, capital, universe, dates, risk-free settings, regime thresholds and strategy parameters live in `config/`, never as constants in code.
- Risk-free rate: RBI 91-day T-bill, method in PLANNING §6.3; 252 sessions/year everywhere.
- News is used only from its `effective_session` (PLANNING §6.4). Date-only headlines → next session. Use each source's most conservative timestamp: GDELT observation time (UTC → IST), IIT Roorkee first-observed time — never treat these as publication times.
- **Missing news is not neutral sentiment.** Never fill sessions without news with a sentiment of 0. Their handling is decision D38 and must be approved before the preregistration commit.
- **News data (PLANNING §8.1):** GDELT is the primary candidate, but run the filtered 3-day feasibility test before any bulk download, and never download the full GKG archive. IN-FINews isn't used until its licence and timestamps are verified. Never claim 2015–2026 stock-level news coverage until it has been measured.
- **Provenance for news and RBI data:** JSON manifests in `data/manifests/` (PLANNING §8.2). D34 is deferred, so no schema change.
- **Cost sources:** official NSE sources for the NSE transaction charge, STT, stamp duty and SEBI fee; Zerodha only for delivery brokerage and the DP charge.
- ML: chronological / walk-forward splits; scalers and thresholds fit on training/validation folds only.
- **Regimes (PLANNING §6.5):** primary labels are strictly trailing and unsmoothed. Threshold variants and the retrospective 20-session smoothing (`smoothed_retro`, which uses later data) are robustness analyses only, always labelled and reported separately. Labels come from one `RegimeClassifier` run and are reused identically everywhere.
- **Hypotheses (PLANNING §6.6):** outcomes are supported / supported (qualified) / contradicted / inconclusive (plus "not evaluated (time)"). A non-significant result is **inconclusive**, never support. **Every directional claim needs both** the Holm-corrected Wilcoxon test (estimand: pseudo-median of per-stock differences) and the stationary date-block bootstrap bound (estimand: cross-stock mean; §6.6.7: identical circular blocks across stocks, NaNs never filled). Report both estimates. H3 uses δ = 0.20 (frozen) and the aggregation rule in §6.6.5a. Regime results are point estimates — say "overall LSTM superiority with positive point estimates across sufficiently sampled regimes", never "superior in every regime". If the pre-registered power sufficiency rule fails (lower 95% Monte Carlo limit < 0.80, N = 1,000 datasets), H3 is pre-declared inconclusive — never change δ.
- Hypothesis criteria are frozen in `docs/preregistration.md` before experiments. Never change them after seeing results; amendments are dated and the original-criteria outcome is still reported.
- Robustness analyses never change a primary outcome.
- **Corporate actions (D42):**
  - **Research universe:** 49 stocks. TMPV is excluded (`config/universe_exclusions.yaml`). Every universe and eligibility calculation uses `load_exclusions` with `select_universe`.
  - **Unadjusted prices:** come only from `atrp.data.corporate_actions`, in float64 with no rounding. Raw downloads are never modified; outputs go to new processed files with a manifest.
  - **Changing events:** a corporate action is added or changed only with an NSE primary source **and** your approval. Otherwise it is flagged.
  - **Known gap — resolved by D43:**
    - Fills and the ledger use only `exec_*` from `data/processed/execution/` (official-level prices, NaN where unverified). Indicators use only `signal_*`.
    - Unverified stock-periods are never used, not even for warm-up.
    - Verified demergers, rights issues and TRENT 2026-01-01 get the D43 exclusion window: target forced to 0 at close E−2, exit at open E−1, stock-level return on E is NaN. Equity always comes from actual fills.
    - Every indicator must pass the scale-invariance and no-look-ahead harness in `atrp.data.signal_integrity`.
    - Ratio corrections and new events need your individual approval.
  - **Eligibility (D41 rule 2):** `config/d41_eligibility.yaml` lists all 49 research stocks. Currently 48 are eligible; ADANIENT is ineligible but stays listed.
    - Use `select_universe` with both `exclusion_map` and `d41_exclusion_map`.
    - Always report 49 research and 48 eligible, with the reasons. Never drop a stock silently.
- **Trading calendar (D35):** `atrp.data.calendar.TradingCalendar` = XBOM (`exchange_calendars==4.13.2`) plus `config/calendar_reconciliation.yaml`. Only an entry with an NSE primary source may add or remove a session; `xbom_confirmed`/`unresolved` keep XBOM. Never override calendar dates silently or substitute the data-derived consensus for the calendar. Re-run `scripts/reconcile_calendar.py` after any data or calendar change.
- **Universe (D41):**
  - **Default:** keep all 50 constituents.
  - **Exclusion:** a stock is excluded only if the provider has no usable data for it, or it has < 252 valid sessions after the 200-session indicator warm-up. Excluded corporate-action periods are not valid sessions.
  - **Late listings:** later-listed stocks enter from their first valid session.
  - **Runtime reduction:** only on a measured runtime estimate, in steps 50 → 40 → 30 → 20 (never below 20). It takes the first N non-excluded stocks of the frozen order in `config/universe_order.yaml`. Never edit that file, and never select stocks by performance or any result.
  - **Consistency:** the same universe for every strategy and hypothesis.
  - **Reporting:** every reduction is a recorded deviation (reason, selected and excluded stocks, runtime estimate). Report the number of eligible stocks per hypothesis and test.
- **Storage (D32):** metadata and provenance go in SQLite through `src/atrp/data/db.py` only — plain `sqlite3`, parameterized SQL, no ORM, `PRAGMA foreign_keys = ON` on every connection. Price time series go in Parquet only, never in SQLite. Provenance rows (downloads, constituent snapshots and members, validation runs, anomalies) are append-only. `db.py` must expose no UPDATE or DELETE operations for them. **D33 (approved and implemented 2026-11-10, M1a):** SQLite triggers in schema v1 block UPDATE and DELETE on the five provenance tables (`download`, `constituent_snapshot`, `snapshot_member`, `validation_run`, `anomaly`); tests DB-15 and DB-16 pass. A rejected snapshot is rolled back, never deleted. The news/risk-free provenance table (D34) is **deferred**: do not add it, or any other schema change, without explicit approval. Any approved schema change goes into `schema.sql`; once a database exists, it becomes a new numbered migration that raises `user_version`. Design: `docs/database_design.md`.
- Every experiment writes `results/<run_id>/manifest.json` (git commit, config hash, data hash, seeds, versions).
- **Never fabricate data, results, metrics or test outcomes.** If data is missing or a result is negative, report it.
- **GenAI (PLANNING §9.4):**
  - One tool-calling agent (no multi-agent). Tools wrap real platform functions and return `source_id` + provenance. The initial tool set is defined in PLANNING §9.4 (4 tools if D36 is approved).
  - The agent may state market facts and metrics **only** from this turn's tool outputs, citing `[source_id]`. It says plainly when data is missing, and gives no investment advice.
  - The **numerical and citation consistency checker** runs on every answer and report. It checks numbers, percentages, units, dates, missing-data handling and citations against cited tool outputs. It is **not** a hallucination detector and must never be described as one: it can't verify qualitative or causal claims. Flags are shown in the UI, never silently edited. Its test suite (PLANNING §9.4) must pass.
  - Report tables are produced by code; the LLM writes only the narrative.
  - All LLM code depends only on `LLMClient`. Tests use `MockLLMClient`, never the network. Mock or recorded output is always labelled as such, never presented as live.
  - No backtesting of LLM-generated trades.
- Prediction accuracy is not trading profitability; report them separately.

## Secrets
API keys only in `.env` (git-ignored). `.env.example` lists variable names with no values. Never print or commit keys.

## Code conventions
- `src/atrp/` package (src layout), type hints, docstrings on public functions.
- Timestamps tz-aware `Asia/Kolkata`; session dates as dates.
- Data cache: Parquet under `data/` (git-ignored).
- Tests in `tests/unit` and `tests/integration`; small frozen fixtures in `tests/fixtures`; no network access in unit tests.
- Long computations (FinBERT scoring, LSTM training, bootstrap) run as separate scripts that write results to disk and can resume. Never block an interactive session on them.

## Communication
Concise milestone updates: what was implemented, key decisions, problems, real test results, and decisions needed. No command-by-command narration.

## Document history
- 2026-11-14 — v0.5.12: D49 (modified re-plan, approved 2026-11-14) reflected: active milestone dates A S3 Sun 15 Nov and B S6 Wed 18 Nov supersede the D46 dates (Sat 14, Tue 17); Milestone A may be approved with X deferred (E3); LSTM-gate wording extended to D49 (still cannot pass). E and C+F, the 25 Nov deadline, scope, methodology, deliverables and acceptance criteria unchanged.
- 2026-11-11 — v0.5.11: D46 (schedule revision) reflected: milestone dates restated per PLANNING §9.3.3 (A S3 Sat 14 Nov, B S6 Tue 17 Nov; E and C+F unchanged); LSTM-gate wording corrected: under D46 the S1–S6 Must-have work (13.5 h) needs at least six of the eight pre-GenAI sessions, so the gate cannot pass and H3 = "not evaluated (time)". D45 (M2 rule semantics) recorded in PLANNING only.
- 2026-11-11 — v0.5.9: D43 recorded (verified execution prices, exclusion windows, D30 extended to rights issues, signal/execution separation).
- 2026-11-11 — v0.5.8: D42 recorded (M1d corporate actions; TMPV excluded, option C; unrecorded Yahoo adjustments flagged, decision pending).
- 2026-11-10 — v0.5.7: D35 recorded (calendar = `exchange_calendars==4.13.2` XBOM + NSE cross-check; `config/calendar_reconciliation.yaml`; only NSE primary evidence changes the calendar).
- 2026-11-10 — v0.5.6: D41 recorded (universe-reduction fallback rule; `universe_reduction` config + frozen `config/universe_order.yaml`).
- 2026-11-10 — Aligned with PLANNING v0.5: deadline and 2–3 h/day rules, LSTM gate, GenAI rules, methodology corrections.
- 2026-11-10 — v0.5.1: D32 hybrid storage rules (SQLite metadata via `sqlite3`, Parquet time series, append-only provenance, schema changes need approval).
- 2026-11-10 — v0.5.3: D31 findings (news timestamps, feasibility test, cost sources), missing news is not neutral (D38), JSON manifests (D34 deferred).
- 2026-11-10 — v0.5.5: D33 marked implemented (M1a). D40 recorded: Nifty 50 constituent source = NSE Indices official CSV, scripted fetch.
- 2026-11-10 — v0.5.4: D33 approved (append-only triggers on five provenance tables, folded into schema v1, DB-15/DB-16; not yet implemented). D39 approved: use `.venv\Scripts\python.exe` directly; never change the execution policy.
- 2026-11-10 — v0.5.2: approval rule aligned with milestone gates (D27); new milestone days; LSTM gate requires three free sessions by end of Day 6; live-provider tests only if a provider is configured; append-only enforcement (D33) and news/risk-free provenance table (D34) marked as proposals awaiting approval.
