# Planning Document — AI-Augmented Algorithmic Trading Research Platform

_Current version: v0.5.35 (see the version lines below)._

Status: **In execution.** Phase 0 and M1a are complete on Windows (see PROJECT_STATUS.md for real test results); later sections remain the approved plan.
**v0.5.35 (2026-11-20):** status record — **Milestone B approved by the owner 2026-11-20** on the Path B basis (§9.9): engine (M3, accepted 2026-11-16), statistics (implemented, tested on synthetic data and accepted, S6 Task 1), X "not calculated (Path B)", preregistration frozen (`84fa739`), D59 baseline launched and validated (`baseline_20261120T010255IST`, 192/192 runs). H1, H2 and H3 not evaluated (time). No methodology, preregistration or configuration change.
**v0.5.34 (2026-11-20):** owner decision **D60** recorded — D58 (hybrid) implementation deferred until after the 25 Nov 2026 submission; approved scope (synthetic-only) unchanged; actual status not implemented (only `finbert.py`); four design questions left open (§0 D60). Scheduling/scope decision under §9.6, not a methodological amendment; the preregistration, frozen configuration and §6.6 are unchanged.
**v0.5.33 (2026-11-19):** owner decision recorded (preregistration review, decision 1, option (a)): the D59 baseline runs **Schedule A at 1× only**; the 0× and 2× cost-sensitivity runs planned in §6.1 and in the §9.2 M4 Must-have row are **not run** in this submission. Recorded as dated notes in §6.1 and §9.2; the original plan text is kept. Schedule A values, cost arithmetic, `config/costs/standardized.yaml` (frozen, including its slippage rationale text) and the primary 1× assumptions are unchanged. No other methodology, configuration or criterion change.
**v0.5.32 (2026-11-19):** owner decisions recorded: **D36** and **D37 confirmed with the Path B scope** (4 GenAI tools and 5 core pages kept; `get_sentiment` returns an explicit "not available (Path B)" result; `compare_strategies` and the Comparison page serve the D59 descriptive baseline results and show H1–H3 as "not evaluated (time)"); **Day 13 / Milestone C+F reworded** for Path B (review of the D59 descriptive baseline results and explicit record that H1–H3 were not evaluated (time)); stale status cells for D17, D45, D50 and the §10.2 pre-Phase-0 row corrected from existing records. No methodology, configuration, criterion or code change.
**v0.5.31 (2026-11-18):** owner decisions recorded: **D29** decided — mock-only (`MockLLMClient`) for this submission; **D38** decided — option (a); new **D58** (hybrid: synthetic-only implementation and tests under Path B) and **D59** (baseline-only experiments under Path B); R6 unattended runs owner-confirmed (capability only); S6 tasks 4–7 and 9 carried to S8 under §9.6. Recorded in §0, §6.6.1, §7 (preregistration timing), §9.3.4, §9.6 (H1/H2 pipeline-failure row marked not applicable under Path B), §9.8 (R2c marked not applicable under Path B, D59 baseline dry run carried to S8; R4, R6), §9.9 (Milestone B review basis), §10.1 and §10.2 (incl. H3 qualified-support status). No configuration, seed, code or data change; no other methodology change.
**v0.5.30 (2026-11-18):** **D57** recorded (owner decision on P6, evaluation start): option (a), one common start per stock = the later of the first TradingCalendar session on or after 2015-01-01 and the session of the 200th valid `signal_close` (M2 signal loader); D55 stocks at E; ADANIENT D41-ineligible. Recorded in §0, §3 (interface comment), §6.6.1 (new bullet and strategy note), §10.1 and §10.2. No configuration, seed, code, data or other methodology change.
**v0.5.29 (2026-11-18):** documentation correction (owner-authorized): the owner's E3 outcome of 2026-11-18 (**Path B**: X not calculated for this submission; full GDELT extraction and full FinBERT scoring not authorised; H1 and H2 "not evaluated (time)") recorded in §0 and §10.1 D49, §6.6.1 (eligibility), §9.3.4 (E3) and §10.2 (X); stale "X fixed at the end of Phase 0" wording in §6.6.1 corrected; header version line corrected. Hypothesis definitions, eligibility rules and the X methodology are unchanged; no X value is set. No other change.
**v0.5.28 (2026-11-18):** §6.6.7 replicate statistic and percentile bounds implemented under owner decisions S6-B1–S6-B12 (implementation note in §6.6.7; `atrp.analytics.bootstrap_bounds`, synthetic tests only under Path B). The > 1 % affected-replicate rule stays "flagged as a limitation" (S6-B1). The H2 combined replicate statistic is not defined or implemented (S6-B9). L, B and seeds remain required inputs; no seed selected, no statistics config created. D24 remains Conditional. No other change.
**v0.5.27 (2026-11-18):** §6.6.1 Wilcoxon edge cases recorded (owner-approved): all-zero differences → p = 1.0 with status `all_differences_zero`; incomplete Holm family keeps 3 comparisons, missing p-values enter the adjustment as 1.0 only. No other change.
**v0.5.26 (2026-11-18):** §6.6.1 Wilcoxon implementation decisions recorded (owner-approved: SciPy 1.17.1 direct dependency, Pratt zeros with exact-zero rule, average ranks, seeded sign-flip permutation with 99,999 resamples, no continuity correction, H1/H2 directions). Permutation seed not selected. No change to hypotheses, eligibility, Holm family, bootstrap or frozen configuration.
**v0.5.25 (2026-11-18):** §6.6.6 (4) Sharpe standard error clarified (owner-approved): SR is the annualized Sharpe and the formula is √((1 + SR²/(2P))/T_years), P = `sessions_per_year` (252). Implemented in `atrp.analytics.metrics` (S5 T1). No other methodology, configuration or preregistration change.
**v0.5.24 (2026-11-16):** status record: **S4 (M3) formally accepted by the project owner 2026-11-16** (40 acceptance-criterion tests passed individually; fresh full suite 1496 passed, 0 failed, 0 skipped). No decision, methodology, configuration or schedule change.
**v0.5.23 (2026-11-16):** D56 recorded and implemented (TATACONSUM 2024-07-18..25 official NSE price and volume correction; D43 re-check test exception, option a; sample-based D43 verification limitation). D41, D42, D43, D44, D51, D53, D54, D55 wording, frozen configuration and the preregistration unchanged.
**v0.5.22 (2026-11-16):** D55 recorded (Option C dividend-basis exclusion for seven stocks, BAJFINANCE unaffected, D41 unchanged; with the test-scope clarification for engine-accounting validation tests) and implemented in M3. No change to D41, D42, D43, D44, D51, D53, D54, frozen configuration or the preregistration.
**v0.5.21 (2026-11-16):** M3 implementation status (no decision or methodology change): `BacktestEngine` implemented with the D44 M3-1/M3-3/M3-4/M3-5 rules and the D43 windows; T9–T12 and the D44 M3-7 test pass (PROJECT_STATUS 2026-11-16). Open, for the student: dividend basis for 72 dividends in 8 stocks in verified periods before a hidden Yahoo adjustment (the loader refuses them until decided); TATACONSUM six-price NSE check (D44 M3-3).
**v0.5.20 (2026-11-16):** D53 (M3 cost rounding: total only, ₹0.01, ROUND_HALF_UP) and D54 (sizing start floor(cash / price)) recorded and implemented (§0, §6.2.2 note, §10.1). No Schedule A, configuration, hypothesis or preregistration change.
**v0.5.19 (2026-11-14):** D52 recorded — M5 screener implementation decisions (strict common as-of session, verified data endpoint, ranked/unranked groups with reason codes, strategy-readiness definition, display only, screener section frozen once experiments begin).
**v0.5.18 (2026-11-14):** D51 recorded — S3 methodology-freeze decisions (costs C1–C3 and slippage, regimes R1/R4 and F1, screener rule, risk-free coverage D1/D2), the D28 gate outcome (LSTM gate not passed; M7 not implemented in this submission; H3 = not evaluated (time)) and F3 (outstanding pre-Milestone-A items accepted as known limitations with M3 restrictions). Milestone A approval itself remains pending. No methodology, configuration or hypothesis change.
**v0.5.17 (2026-11-14):** D49 recorded — modified re-plan approved (E1): S3 Sun 15, S4 Mon 16, S5 Tue 17, S6 Wed 18 (uses S7), S8 Thu 19 the only buffer; GenAI 20–22 Nov, code freeze 23 Nov and 24–25 Nov unchanged (§9.3.4). E2: full historical GDELT extraction deferred (not authorised). E3: Milestone A may be approved without X; X from actual coverage statistics before the preregistration commit. No methodology, scope or deliverable change.
**v0.5.16 (2026-11-13):** D50 recorded: M2 opening-gate decisions P1–P5e (all recommendations accepted), the Bollinger(20, 2σ) base rule confirmed, `config/strategies.yaml` strategy section approved for creation (screener rule left for S3), the `atrp.data.signals` loader approved, and unverified mid-series sessions treated as missing rows (D44 M3-4) (§0, §3 contract comment, §6 strategy note, §10.1, §10.2 P rows). D49 reserved for the pending schedule decision. No hypothesis, eligibility, statistics or preregistration change.
**v0.5.15 (2026-11-13):** D47 status cell only. Implementation status of A3/A4 and the pilot-gate hardening: both D47 acceptance routes (exact match, or every difference explained), hash-bound comparison report, the student's hand-written approval record, and an execution permit for login and the runner. D47 itself is unchanged; no methodology change. The proposed schedule re-plan after the S1 overrun is in PROJECT_STATUS.md and is **not approved**; §9.3.3 is unchanged.
**v0.5.14 (2026-11-11):** D48 recorded — provenance correction: the BigQuery figures 0.33 TB / 4.1 GB are user-reported with unverified provenance; 0.29–0.39 TB / 3–5 GB are Claude's sample-file estimates; no BigQuery dry run, API call, OAuth authentication or query has been verified (§0, §8.1 note, §10.1, §10.2). D47 (conditional GO, pilot gate) unchanged. Documentation only; no methodology change.
**v0.5.13 (2026-11-11):** D47 recorded (news source: conditional GO for GDELT via BigQuery, gated by the July 2020 pilot; A3–A6 approved). Documentation only; nothing installed, queried or implemented; no methodology, preregistration or schema change.
**v0.5.12 (2026-11-11):** S1 GDELT feasibility evidence recorded (§6.4 note, §8.1 note, §10.2 rows); raw-file route NO-GO; BigQuery dry-run estimates recorded (reclassified by D48 in v0.5.14 as user-reported, provenance unverified); final source decision pending. Documentation only; no methodology change.
**v0.5.11 (2026-11-11):** D45 recorded (four approved M2 rule-semantics decisions; P1–P6 pending) and D46 recorded (schedule revision: M2 standalone 2.5 h session, separate methodology freeze, sessions re-dated from actual progress, two buffer sessions; §9.3.3); stale title corrected; LSTM-gate wording corrected by schedule arithmetic (cannot pass under D46; H3 = "not evaluated (time)"). Documentation only.
**v0.5.10 (2026-11-11):** D44 recorded — seven M3 backtest-engine decisions (ledger-based returns, T9–T12, paisa rounding at point of use, sessions with no bar, non-session rows, special sessions, buy-and-hold test design); recorded only, not implemented (§0, §6.2, §10).
**v0.5.9 (2026-11-11):** D43 recorded and implemented (verified execution prices, exclusion windows, D30 extended to rights issues; §0, §6.6.1, §10).
**v0.5.8 (2026-11-11):** D42 recorded (M1d corporate-action decisions; TMPV excluded, option C).
**v0.5.7 (2026-11-10):** D35 approved and implemented (calendar option d: XBOM + NSE cross-check; `exchange_calendars==4.13.2`).
**v0.5.6 (2026-11-10):** D41 recorded (universe-reduction fallback rule, §0, §6.6.1); closes the audit-C3 open item.
**v0.5.5 (2026-11-10):** D33 marked implemented (M1a); D40 recorded (constituent-list source). Documentation only.
**v0.5.4 (2026-11-10):** records D33 approval (append-only triggers, folded into schema v1, tests DB-15/DB-16; not yet implemented) and D39 (venv interpreter used directly; execution policy unchanged). Documentation only.
**v0.5.3 (2026-11-10):** records D30 approval, D34 deferral, the D31 research findings (§8.1), the NSE charge rule, and opens D38 (missing news is not neutral). Documentation only.
**v0.5.2 (2026-11-10):** realistic Module 1 schedule; LSTM gate corrected; phase/acceptance wording made consistent; missing setup and interface sections restored; database normalization claims corrected; schema proposals D33/D34 and scope proposals D35–D37 recorded **as proposals only**. No approved architecture, schema or frozen methodology was changed.
**v0.5.1 (2026-11-10):** adds the approved hybrid storage decision D32 (SQLite metadata store + Parquet time series).
Supersedes: v0.4. Incorporates: the corrected availability (**2–3 focused hours/day**, 11–25 Nov 2026) and the targeted methodology corrections for D17, D21, D24, the cost model, LSTM scope and GenAI grounding (2026-11-10).

**Hard deadline:** final college submission on **Wednesday 25 November 2026**. The execution plan is in §9.

Labels:
- **[PPT]** — requirement from the approved synopsis.
- **[Approved]** — decided by the student.
- **[Proposal]** — my recommendation, not yet approved. Every open proposal is listed in §10.

---

## 0. Decision register

| ID | Decision | Status |
|---|---|---|
| D1 | 2015-01-01 → latest available data; 50 current Nifty 50 constituents + `^NSEI` | Approved |
| D2 | Current constituents for v1; survivorship limitation documented; point-in-time constituents investigated as improvement | Approved |
| D3 | Historical news (backtests) separate from live news (screener/agent); free sources only; licence/depth/timestamps/quality investigated first | Approved |
| D4 | Long/flat positions only | Approved |
| D5 | PyTorch CPU (FinBERT) + TensorFlow/Keras (LSTM), subject to Windows compatibility tests; **Python 3.11 (64-bit) mandatory** | Approved — PyTorch conditional on Stage B (Day 1); TensorFlow (Stages C–D) installed **only if the LSTM gate passes** (§9.5) |
| D6 | No LLM provider yet; provider-independent `LLMClient`; mock / deterministic fixtures | Approved |
| D7 | Agent evaluated as research assistant; no backtesting of LLM trading decisions | Approved |
| D8 | Signal at close *t*, execute at open *t+1*; component-wise configurable cost model with rates, effective dates and sources | Approved |
| D9 | Nifty 50 rolling return + 200-DMA regimes; identical labels across all comparisons | Approved |
| D10 | Measurable criteria frozen before experiments; appropriate for sample size | Approved |
| D11 | Hard deadline **25 Nov 2026**; **2–3 focused hours/day from 11 Nov** (~30–45 h total, of which ~26–39 h before the reserved days); 24–25 Nov reserved for testing, documentation, presentation and demo; plan in §9 | Approved (availability corrected 2026-11-10) |
| D12 | **All development and validation on Windows 11 / VS Code / Claude Code / PowerShell / venv / pip / Git for Windows**; no Linux-based test execution; no unexecuted test claims | Approved — mandatory |
| D12-impl | Implementation runs in Claude Code inside VS Code on the student's Windows 11 machine; cloud sessions for planning only | Approved |
| D13 | Two cost configurations: (A) standardized, primary; (B) historical, effective-dated, no fabricated rates. 0×/1×/2× sensitivity. **Reference broker for Schedule A: Zerodha** (§6.1). Under the 2–3 h/day schedule, Schedule B rate research is Should-have (§9.2) | Approved |
| D14 | ₹10,00,000 initial capital; whole shares; no leverage; idle capital kept as cash; costs included in sizing | Approved |
| D15 | Period-average RBI 91-day T-bill yield; fully specified; configurable | Approved |
| D16 | ±10% R126 + 200-DMA; primary labels trailing and unsmoothed; retrospective smoothing and ±7.5/12.5% as robustness | Approved |
| D17 | Both the Holm-corrected Wilcoxon test (median-type estimand) **and** the date-block bootstrap bound (mean estimand) required for any directional claim; δ = 0.20 frozen; H3 aggregation §6.6.5a; regime-consistency wording corrected; underpowered ⇒ pre-declared inconclusive | **Conditionally approved — conditional on v0.5 corrections (§6.6.5–6.6.7)** |
| D18 | Supporting deps: pyarrow, pyyaml, python-dotenv, pytest, scikit-learn (+ scipy) | **Approved** |
| D19 | `pyproject.toml` src layout, `pip install -e .` | **Approved** |
| D20 | Idle cash earns 0% | **Approved** |
| D21 | Dividend receivable on ex-date, included in equity, spendable only on payment date; corrected equity formula; Companies Act 30-day rule runs from **declaration**; ex-date + 30 days is a **modelling assumption** only; explicit split handling; no double counting | **Conditionally approved — conditional on v0.5 corrections (§6.2.1, §6.2.4)** |
| D22 | δ = 0.20 annualized Sharpe, fixed before any actual result | **Approved** |
| D23 | Schedule A substitution for unavailable historical rates; tagged; historical vs substitution coverage reported separately; substituted cost contribution quantified; never called fully historical | Approved with reporting conditions |
| D24 | Stationary bootstrap; identical circular date blocks across stocks; NaN rules; percentile bounds with Bonferroni; Holm on Wilcoxon; power simulation for mean and median estimands with Monte Carlo uncertainty | **Conditionally approved — conditional on v0.5 corrections (§6.6.7)** |
| D25 | Time-varying T-bill robustness check | **Approved** (Should-have under §9.2) |
| D26 | GenAI is core: single tool-calling research assistant, grounded and cited answers, LLM research reports, provider-independent interface + mock, dashboard integration; multi-agent deferred | **Approved** |
| D27 | Approval gates at milestones rather than every sub-phase | **Approved** |
| D28 | Pooled LSTM, expanding-window walk-forward, annual retraining — **only if the revised feasibility gate in §9.5 passes** (≈ 7.5 h active work in three full free sessions before Fri 20 Nov, after all pre-GenAI Must-have work is complete and accepted. Under D46 the S1–S6 Must-have work is 13.5 h planned (14.0 h with S6's 0.5 h in-session buffer) and needs at least six of the eight sessions before 20 Nov, leaving at most two free: **the gate cannot pass under the planned schedule**, so M7 is unavailable and H3 = "not evaluated (time)". Originally: all work through Day 9 finished by the end of Day 6.); otherwise H3 = "not evaluated (time)" | Design conditionally approved; revised gate awaiting approval (v0.5.2). **Gate outcome approved 2026-11-14 (D51): LSTM gate not passed (D46/D49 schedule arithmetic); M7 not implemented in this submission; H3 = "not evaluated (time)".** An unpassed gate, not an implementation |
| D29 | LLM provider and budget | **Decided 2026-11-18 (owner): mock-only for this submission.** `MockLLMClient` is the selected provider; no external LLM provider integration, API key or new dependency is authorised by this decision. GenAI (M8/M9) remains a Must-have, built and accepted against `MockLLMClient` (mock round trip as the acceptance criterion, §9.4, §9.6); the provider-independent `LLMClient` architecture is unchanged; mock output is always labelled as mock. (Earlier status: unresolved, needed by S6.) |
| D30 | Scope tiers and schedule for 2–3 h/day (§9.2, §9.3, §9.7) — **revised in v0.5.2**. The student approved absorbing the ≈ 3.5 h overrun and allocating **up to 5 additional hours** (2026-11-10); used first for Module 1 and the freeze (Days 2–6) as overruns occur, otherwise banked. Deadline, code freeze, reserved days, protected GenAI sessions and the LSTM gate are unchanged | **Approved 2026-11-10** |
| D31 | Pre-implementation research: news-source shortlist, official cost sources, RBI risk-free source | **Completed 2026-11-10** — findings recorded as the student's research (§8.1, §6.1, §6.3). Coverage is **not yet measured**; several items are still to be verified (§10.2) |
| D38 | Handling of sessions with **no news** in the hybrid strategy and in H1/H2. The student's instruction (2026-11-10): missing news must **not** be treated as neutral sentiment. This replaces the draft rule "no news counts as neutral" (§6.6.1), which was not yet frozen | **Decided 2026-11-18 (owner): option (a)** (§6.6.1, verbatim): "Fall back to the technical signal, flagged. With no sentiment available, the hybrid follows its technical parent, and the session is marked `sentiment_missing`. The share of hybrid decisions taken without sentiment is reported. H1/H2 eligibility already requires news coverage ≥ X%." Missing news is never neutral sentiment. Under Path B, X is not calculated and H1/H2 are "not evaluated (time)", so the eligibility sentence is not applied in this submission; the rule is implemented and tested on synthetic data only (D58). |
| D32 | **Hybrid storage:** SQLite (Python built-in `sqlite3`, no new dependency, no ORM) for normalized metadata (instruments, data sources, constituent snapshots and memberships, download records and provenance, validation runs and anomalies; exchange holidays if calendar option (a) is chosen); Parquet for OHLCV and price time series. Schema, ER diagram, normalization and tests in `docs/database_design.md`. Implemented in Module 1 | **Approved (2026-11-10)** — also provides database-design evidence for college Presentation 3 |
| D33 | **Schema change:** SQLite triggers enforcing append-only provenance (no UPDATE/DELETE on `download`, `constituent_snapshot`, `snapshot_member`, `validation_run`, `anomaly`) — `docs/database_design.md` §9.1 | **Approved and implemented (2026-11-10, M1a)** — in schema v1; tests DB-15 and DB-16 pass on Windows |
| D34 | **Schema change:** `dataset_file` provenance table for news datasets and RBI T-bill files, plus `'risk_free'` added to `data_source.kind` — `docs/database_design.md` §9.2 | **Deferred (2026-11-10)** — no schema change. JSON manifests in `data/manifests/` are evaluated first for news and RBI provenance |
| D35 | **Trading-calendar source — option (d): `exchange_calendars` XBOM + NSE cross-check.** XBOM (BSE) is the reference calendar; `exchange_calendars==4.13.2` pinned. Every disagreement between XBOM and the downloaded data, and every NSE-sourced finding, is recorded in `config/calendar_reconciliation.yaml` with resolution and evidence. Only an NSE primary source may change the calendar; otherwise XBOM is kept (`xbom_confirmed` / `unresolved`, reported as open). Never silently overridden; the data-derived consensus is a check, never a replacement. Calendar provenance: `data_source` row with library + version. `market_holiday` unused (no schema change). Options (a) hand-compiled list, (b) XBOM alone, (c) data-derived were not chosen | **Approved (2026-11-10)** — implemented: install + smoke test on pandas 3.1.1 passed; 14 disagreements + 8 NSE-check findings reconciled (12 special sessions added with NSE primary evidence, 4 XBOM-confirmed, 6 open); 57 calendar tests pass (`docs/data_sources.md` §3) |
| D36 | GenAI initial tool set of **4 tools**: backtest summary, strategy comparison (incl. H1/H2 outcomes), regime analysis, sentiment. Market data, signals and screener tools move to Should-have. The Research Assistant and Reports pages are built inside the protected GenAI sessions | **Planned scope (2026-11-10) — awaiting explicit confirmation.** **Confirmed by the owner 2026-11-19 with the Path B scope (option (a)):** the 4 tools stay; `get_sentiment` returns an explicit "not available (Path B)" result (no real-data sentiment exists, D58) and serves as a missing-data test; `compare_strategies` serves the D59 descriptive baseline tables and reports H1–H3 as "not evaluated (time)" (no H1/H2 outcomes exist); the 10-question evaluation keeps its categories, with the sentiment and H1/H2 questions scored as missing-data / "not evaluated" checks; market data, signals and screener tools stay Should-have. No other change (§9.4) |
| D37 | Dashboard reduced to **5 core pages**: Overview (incl. M5 screener table), Stock & Backtest, Strategy & Regime Comparison (incl. sentiment, H1/H2, LSTM status), Research Assistant, Reports | **Planned scope (2026-11-10) — awaiting explicit confirmation.** **Confirmed by the owner 2026-11-19 with the Path B scope (option (a)):** the 5 pages stay; Strategy & Regime Comparison shows the D59 descriptive baseline results, sentiment as "not available (Path B)", and H1, H2 and H3 (incl. the LSTM/M7 status) as "not evaluated (time)". No other change |
| D39 | **Python environment:** every command uses the venv interpreter directly (`.\.venv\Scripts\python.exe`, e.g. `-m pytest`, `-m pip`). The PowerShell execution policy is **not** changed; `Activate.ps1` is not relied on. Replaces §4 step 3 | **Approved (2026-11-10)** |
| D40 | **Nifty 50 constituent-list source (M1b):** NSE Indices' official `ind_nifty50list.csv` (`https://niftyindices.com/IndexConstituent/ind_nifty50list.csv`). The `nsearchives.nseindia.com` copy is recorded as the fallback URL. Fetched by script into `data/raw/`, with URL, IST retrieval time and SHA-256 recorded. The file carries no effective date, so the snapshot's `as_of_date` = retrieval date (IST), documented as such. Feasibility probe 2026-11-10: both URLs HTTP 200, identical SHA-256, 50 rows (Company Name, Industry, Symbol, Series, ISIN Code) | **Approved (2026-11-10)** — implemented in M1b |
| D43 | **Yahoo hidden adjustments (Option B, automatic Option C fallback):** (1) locate each boundary exactly with ≤ 120 targeted bhavcopy files; verify a period only if [boundary between two consecutive sessions] + [NSE primary evidence of a corporate action with exactly that ex-date] + [official/recon ratio constant within 0.5% on ≥ 3 dates incl. ≥ 1 out-of-sample] (+ theoretical factor reported where computable); 75-min evidence time box; unverified → all earlier sessions excluded (no inferred prices, not even for warm-up). (2) **Exclusion window** for an ex-date E: target forced to 0 at close E−2 (sale fills at open E−1); the strategy's own target at close E−1 (may fill at open E); stock-level return on E = NaN; equity always from actual fills, cash, shares and costs; execution contract unchanged; applied identically to all strategies and the benchmark; preregistered. (3) Window applies to **demergers, rights issues (D30 extension)** and TRENT 2026-01-01 (Yahoo error); splits/bonuses/dividends use the existing model; acquirer-side mergers and renames need no action. (4) Signal integrity: indicators scale-invariant; strategies receive only `signal_*`; TRENT signal rebuilt from verified execution prices; tests T1–T8 now, T9–T12 at M3. (5) Unverified data never used. (6) Verified split/bonus ratio corrections only with the student's individual approval of the NSE evidence. (7) Benchmark labelled "buy-and-hold with mandatory corporate-action exclusion windows"; forced exits, re-entry costs and missed exposure reported. (8) Run manifests record the window-table SHA-256; comparisons refuse mismatches | **Approved (2026-11-11)** — implemented; results in `docs/data_sources.md` §5 (56/65 periods verified, 7 windows; 2 ratio corrections and 1 new event await individual approval). **2026-11-11 (M1f, approved individually):** SHRIRAMFIN rights 2020-07-09 (NSE/FAOP/44945) added via strict symbol-history matching → 67 periods, 59 verified, **8 windows** (`docs/data_sources.md` §5.7) |
| D44 | **M3 backtest-engine decisions (approved 2026-11-11; recorded only — implemented in M3, Day 7).** **(M3-1) Portfolio returns only from the equity ledger:** daily return = equity_t / equity_{t−1} − 1, with equity = cash + shares × execution close (paisa-rounded per M3-3) + dividend receivable, built only from actual fills, cash, shares and costs; never `position[t−1] × stock_return[t]`; `stock_return` is stock-level data only and is never read by strategy-return, metric or statistics code. **(M3-2) D43 engine tests:** T9 — a strategy whose own target at close E−1 is 1 buys at open E; its portfolio return on E is finite and equals (cash + shares × close_E) / equity_{E−1} − 1, including the open-to-close move and buy costs; plus an assertion that no strategy-return code reads `stock_return`. T10 — own target 0 at close E−1 → flat at open E, no fill, 0% from that stock. T11 — the forced exit changes only the executed target at close E−2; the strategy's own target and signal series are identical with and without windows. T12 — identical window dates for every strategy and the benchmark; no position in a windowed stock is held across close E−1 → open E. **(M3-3) Paisa rounding, option B:** the engine rounds the reference execution open and close to the nearest paisa at the point of use; stored execution files are unchanged (the float64, no-rounding storage rule stands); an error is raised if `abs(stored_price − rounded_price) ≥ ₹0.005` (absolute residual, so negative residuals are caught too); slippage and costs are applied to the rounded price (cost rounding rules belong to the Schedule A freeze, Day 6). Measured 2026-11-11 on all 280,208 verified execution opens/closes: max residual ₹0.0048; the six TATACONSUM prices with residuals up to ₹0.0048 are checked against official NSE files during M3. **(M3-4) Calendar sessions with no bar:** (1) an order due at a missing open is deferred to the first subsequent valid open (`deferred_fill`); never cancelled, never filled at an invented price; at most **one outstanding deferred order per instrument**, executed exactly once at the first subsequent valid open — no duplication and no silent replacement (a conflicting new target while an order is outstanding raises an error); (2) valuation on the missing session = cash + shares × last valid close, flagged `stale_mark`, 0% return that day; never used as a fill price; (3) no new strategy decision at a session without a close — the previous target is held; indicators skip missing rows and never forward-fill prices or treat missing values as 0 (binds M2's indicator interface); (4) counts of deferred fills and stale marks reported per run. **(M3-5) Non-session rows:** the engine and strategies read D35 calendar sessions only; rows on other dates are excluded from the engine's view, never deleted, and never used for signals, fills or valuation; the calendar changes only through `config/calendar_reconciliation.yaml`. **(M3-6) Special sessions, option A:** every evidenced special session (incl. one-hour Muhurat sessions) is a normal trading session for signals and fills; special-session fill counts are reported per run. **(M3-7) Buy-and-hold vs `Adj Close` acceptance test (audit C5) by independent reconstruction:** (i) price component — start with exactly **one share**, dividends off, 0× costs, on a stock with split/bonus events and no exclusion window; the share quantity is adjusted for each split/bonus on its ex-date (shares = floor(shares × k), §6.2.4; a stock with integer ratios, so no fractional entitlement arises — fractional handling is tested separately); ledger equity ratio = split-adjusted close ratio, to the paisa; (ii) dividend component — independent recomputation (dividend × shares held → receivable on the ex-date → cash on the payment date); ledger equity = price component + dividends, to the paisa; (iii) `Adj Close` total return used **only as a diagnostic** (gap reported and explained by the absence of reinvestment within a stated bound), never as the pass criterion; (iv) a separate exact test on a windowed stock (SHRIRAMFIN or BHARTIARTL) | **Approved (2026-11-11)** — M3 implementation completed 2026-11-16 (T9–T12 and M3-7 tests pass; the M3-3 TATACONSUM price check was contradicted by official NSE evidence and the stored values corrected under D56). Resolves the §10.2 buy-and-hold test-design item (D21) and defines D43 tests T9–T12 |
| D45 | **M2 rule semantics: four decisions approved by the student (2026-11-11); recorded only, not implemented.** **(M2-D1) MA 50/200, level-based:** a level-based rule, not crossover-event-only logic; the target is long (1) when SMA50 is above SMA200 and flat (0) when SMA50 is below SMA200. The equality case SMA50 = SMA200 is **not** decided by D45 (pending P1). **(M2-D2) RSI calculation:** period 14; Wilder's smoothing method; entry when RSI is strictly below 30; exit when RSI is strictly above 70; the strict inequalities are part of the decision. **(M2-D3) Flat-price RSI:** when average gain and average loss are both zero over a completely flat RSI window, RSI is defined as 50, a neutral reading; an undefined numerical value must not accidentally generate an entry or exit signal; this special case is distinct from insufficient data for RSI calculation. **(M2-D4) Individual indicator warm-up:** MA 50/200 needs 200 valid closes; RSI(14) needs 15 valid closes (14 price changes); Bollinger(20) needs 20 valid closes. Valid observations are counted, not calendar days; missing prices are never forward-filled to satisfy warm-up; unverified observations before the verified start are never used; the existing D41/D43 verified-start requirements are unchanged; indicator warm-up and the verified-data start are separate concepts. Approval of individual warm-up does **not** approve any initial-position rule (pending P4). The Bollinger rule (20-period window, 2 standard deviations, lower-band entry, middle-band exit) remains the D17 proposal and is not part of D45. Pending details P1–P6: §10.2 | **Approved (2026-11-11)** — recorded only; `config/strategies.yaml` not created; nothing implemented |
| D46 | **Schedule revision (approved 2026-11-11):** M2 gets its own 2.5 h session; the methodology freeze is scheduled separately; M3 is not bundled into M2. Revised sessions from actual progress (§9.3.3): **S1** Thu 12 Nov M1g news module; **S2** Fri 13 Nov M2 (standalone); **S3** Sat 14 Nov methodology freeze (1.5 h total within the session) + Milestone A + LSTM-gate status; **S4** Sun 15 Nov M3; **S5** Mon 16 Nov M4; **S6** Tue 17 Nov statistics finish, hybrid, experiment scripts, preregistration commit, pipeline launch, D29 decision, Milestone B; **S7–S8** Wed 18–Thu 19 Nov buffer (carry-over only, not LSTM); GenAI 1–3 Fri 20–Sun 22 Nov (protected, unchanged; Milestone E Sun 22 Nov); Day 13 Mon 23 Nov (code freeze, Milestone C+F, unchanged); 24–25 Nov reserved (unchanged). 10 Must-have sessions + 2 buffers = 12 available sessions; 24.0 planned Must-have hours; no unrecorded or extra hours assumed. M2 mandatory acceptance criteria M2-A1–M2-A11 and the carry-over rule are in §9.3.3; M2 is complete only when all mandatory criteria pass. LSTM gate criterion unchanged; under this schedule it cannot pass (S1–S6 need at least 6 of the 8 pre-GenAI sessions; at most 2 free), so M7 is unavailable and H3 = 'not evaluated (time)' | **Approved (2026-11-11)** — documentation only |
| D47 | **Historical news source (approved by the student 2026-11-11):** **R1 — conditional GO** for GDELT GKG via BigQuery (`gdelt-bq.gdeltv2.gkg_partitioned`; intended route: BigQuery sandbox without billing — account state not verified, see D48) over the headline window **2019-09-22..2026-11-09**. **Pilot gate:** July 2020 is extracted first; the English-stream (non-translated) records matched to research stocks for UTC day 2020-07-15 must equal the 828-record raw-file reference (`gdelt_feasibility_20261111T123047IST.json`; the raw run used English `*.gkg.csv.zip` files only), or every difference must be explained. The pilot comparison is reported to the student and **full extraction starts only after that report**; a failed pilot stops the route and returns to the student. **A3:** `google-cloud-bigquery` and `google-auth-oauthlib`, pinned in `requirements.txt` + lock file, installed only when pilot implementation starts. **A4:** monthly, resumable extraction to Parquet under `data/raw/gdelt_bq/`; a dry run before each month and a cumulative-bytes cap that refuses to run past it; day partitions padded ±1 day with the exact `DATE` filter kept; one JSON manifest per month (SQL SHA-256, job ID, bytes processed, row count, file SHA-256); exact entity matching stays local in Python; **no schema change** (D34 stays deferred). **A5:** translated (non-English) records are excluded from the primary analysis; their counts are reported separately (whether the BigQuery table contains them, and the language of their titles, is checked in the pilot). **A6:** the remaining news work uses Thursday's S1 session (Thu 12 Nov); S3's 1.0 h reserve and buffer S7 are **not** booked. **Unchanged:** the 2017-01-01..2019-09-21 news gap stays explicit (no free source found; IIT Roorkee not combined with GDELT in the primary analysis); H1/H2 methodology, eligibility rules, X and the preregistration draft are not changed (H-NW stays an un-adopted proposal) | **Approved (2026-11-11)** — decision unchanged; its BigQuery size evidence restated by D48 (user-reported, unverified). A4 implemented and A3 installed 2026-11-11; pilot gate hardened 2026-11-13 (both D47 acceptance routes; hash-bound report; the student's hand-written approval record; execution permit; `docs/data_sources.md` §8.6); nothing queried |
| D48 | **Provenance correction of the BigQuery feasibility evidence (approved by the student 2026-11-11; documentation only).** A transcript review found that Claude never contacted BigQuery or Google Cloud (it read only public documentation) and that the BigQuery figures entered the record only as text in two student messages (2026-11-11 07:50:59 and 07:52:32 UTC); the student does not recall performing a console dry run, and no project ID, job ID or screenshot exists. Therefore: (1) **0.33 TB** (full window) and **4.1 GB** (July 2020) are **user-reported figures with unverified provenance**, not verified dry-run results; (2) **0.29–0.39 TB** and **3–5 GB** are **Claude's estimates from the downloaded sample files**, not BigQuery measurements; (3) the column types, DAY ingestion-time partitioning, sandbox indicator and no-billing status are **user-reported, not independently verified**; (4) **no BigQuery dry run, API call, OAuth authentication or query has been verified**; whether a Google Cloud project or billing account exists is unknown. The conversation evidence is preserved and labelled. **D47 is unchanged:** conditional GO, the July 2020 pilot gate and the byte caps. Full extraction is not authorised. The first verified figures will come from the extractor's free dry run. No methodology, architecture or preregistration change | **Approved (2026-11-11)** — documentation only |
| D49 | **Re-plan from actual progress (approved by the student 2026-11-14, modified version; §9.3.4).** The proposal recorded 2026-11-13 (S2 Sun 15 … S6 Thu 19, no buffer) was superseded because M2 was completed on Fri 13 Nov. **E1:** S3 methodology freeze + Milestone A Sun 15; S4 M3 Mon 16; S5 M4 Tue 17; S6 + Milestone B Wed 18 (uses S7); S8 Thu 19 the only buffer; GenAI 1–3 Fri 20 – Sun 22 (protected); Day 13 Mon 23 code freeze; Tue 24 tests/fixes/docs; Wed 25 presentation, demo, submission. **E2:** full historical GDELT extraction deferred pending a separate feasibility review and explicit approval; no query or extraction; caps (10,000,000,000 / 400,000,000,000 bytes) and both authorisation switches (`false`) unchanged; the July 2020 pilot acceptance stands. **E3:** Milestone A may be approved with X explicitly deferred; X is computed from actual news-coverage statistics before the preregistration commit (S6); never invented or estimated from incomplete coverage; if the full extraction is unavailable, the affected sentiment hypotheses are recorded "not evaluated (time)" (§9.6); M3/M4 eligibility and methodology unchanged. No deliverable removed or reduced. | **Approved 2026-11-14**. E3 outcome (owner, 2026-11-18): **Path B** — X not calculated; full extraction and full FinBERT scoring not authorised; H1/H2 "not evaluated (time)" |
| D50 | **M2 opening-gate decisions (approved by the student 2026-11-13; all nine §10.2 recommendations accepted, plus four confirmations).** **(P1)** MA tie SMA50 = SMA200 → target 0 (flat; stateless). **(P2)** Bollinger standard deviation = population, ddof = 0. **(P3)** Bollinger entry when `signal_close` < lower band (strict); exit when `signal_close` ≥ middle band. **(P4)** Initial position: target 0 before an indicator is ready; at readiness the MA rule applies its level rule immediately; RSI and Bollinger start flat and need a fresh trigger on or after the readiness session. **(P5a)** Wilder initialisation: the first average gain/loss is the simple mean of the first 14 price changes, then recursive smoothing with α = 1/14. **(P5b)** RSI = 100 when the average loss is 0 and the average gain > 0 (D45 M2-D3 still gives RSI = 50 when both are 0). **(P5c)** Price input: `signal_close` only, for all three strategies. **(P5d)** Exact float comparisons, no epsilon. **(P5e)** Bollinger σ = 0: no special case (lower = middle = close; the strict entry cannot trigger). **Confirmations:** (C1) the Bollinger base rule is approved: Bollinger(20, 2σ), entry below the lower band, exit at or above the middle band (previously "the D17 proposal" in D45); (C2) `config/strategies.yaml` is created with the **strategy section only**; the screener rule is added at the S3 freeze and is not created or frozen here; (C3) a new public loader `atrp.data.signals` exposes only `session_date` and `signal_*` columns, with rows where `verified` is false blanked (never `exec_*`, `stock_return`, `factor_F`, `level_g` or `verified` itself); (C4) unverified sessions in the middle of a series are treated as missing rows: indicators use verified observations only, and a missing close holds the previous target (D44 M3-4). P6 (evaluation start) is unchanged and still decided at S6. Long/flat only; no shorts, leverage or strategy-specific execution; strategies never shift signals (M3 executes at open t+1). Number D49 is reserved for the pending schedule decision | **Approved (2026-11-13)** — recorded; `config/strategies.yaml` drafted for the student's review (U0); nothing implemented |
| D51 | **S3 methodology-freeze and Milestone A decisions (approved by the student 2026-11-14).** **Costs:** C1 closed with limitations (STT, stamp duty, SEBI fee, GST `secondary_only` — official NSE sources unreachable; NSE later-circular check not done); C2 Zerodha verifier (`claude_code_webfetch`) accepted; C3 Schedule A frozen; slippage 10 bps per side, `modelling_assumption`. **Regimes:** R1 missing-close rule (valid closes only; no label on a missing close; nothing filled); R4 `config/regimes.yaml` frozen; **F1:** the stale comment "PROPOSED (pending approval)" on `missing_close` stays in the frozen file (hash and generated labels preserved; no re-run) and the approval is recorded in documentation. **Screener (M5, display only):** `signal_consensus` rule frozen in `config/strategies.yaml`. **Risk-free (S3-2):** the 564 available official RBI auction yields are used; uncovered 2015-01-01..2015-07-01 and 2026-06-25..2026-11-09 documented; D1 count correction (569 auction dates = 564 numeric + 5 published without a yield); D2 sensitivity m = 45 primary, m = 50 documented. **LSTM (D28 gate outcome):** "LSTM gate not passed (D46/D49 schedule arithmetic); M7 not implemented in this submission; H3 = not evaluated (time)". **F3:** the outstanding pre-Milestone-A items (D35 unresolved calendar dates; inventory of rights issues/demergers Yahoo did not adjust; external verification of dividend amounts; unverified D43 boundaries; GDELT coverage) are accepted as known limitations / carry-overs — **not resolved** — with restrictions on M3: unverified dividend amounts are never represented as verified; rights issues and demergers are handled explicitly or the affected stocks are excluded from the affected backtests until reliable treatment exists; unresolved calendar dates are never silently assumed; unverified D43 boundaries stay labelled unverified; GDELT per-stock/per-session coverage remains unestablished (the accepted July 2020 pilot validates record extraction for 2020-07-15 only; full extraction deferred, E2). **Milestone A approval itself is a separate decision, pending.** | **Approved 2026-11-14** — Milestone A approved by the student 2026-11-14 (X deferred, E3; F3 limitations open) |
| D52 | **M5 screener implementation decisions (approved by the student 2026-11-14; M5 core implemented ahead of its Day 13 slot and before Milestone A approval at the student's explicit instruction).** **(1) `latest_common_session` strict:** D = the earliest requested data-end date across the research universe's current price downloads; as-of = the latest TradingCalendar session ≤ D; every stock is evaluated at that one session; a stock's own latest session is never substituted and no data after as-of is used. **(2) Endpoint verified (2026-11-14):** `requested_end` is inclusive (`atrp.data.providers.base`; the yfinance provider requests end + 1 day because yfinance's `end` is exclusive); all 49 research stocks' current downloads have `requested_end` = `returned_end` = 2026-11-09 (a calendar session), so D = as-of = 2026-11-09; the D43 execution build was made from exactly these downloads (download_id and content SHA-256 checked through the M1d unadjusted manifest; any mismatch is refused); recorded in `data/manifests/screener_<stamp>IST.json`. **(3) Groups:** ranked only if a valid (verified, non-missing) `signal_close` exists at as-of and every strategy is ready; unranked stocks stay listed after the ranked ones with reason codes `no_row_at_as_of`, `no_valid_close_at_as_of`, `warmup_incomplete:<strategy>(n/required)`; nothing is imputed, forward-filled or shifted. **(4) Strategy ready** = at least the strategy's `warmup_valid_closes` valid closes up to and including as-of (the unchanged M2 rule, D45 M2-D4, D50 P4); for RSI and Bollinger (`flat_until_trigger`) a 0 target at a ready session is a flat signal, not "not ready", and the stock is ranked. **(5) Display only:** no effect on strategy signals, backtests, H1–H3, eligibility or the research universe. **(6) Freeze:** the `screener:` section of `config/strategies.yaml` (file SHA-256 `323a6857…456f47c1`) is frozen once experiments begin — the file hash is the strategy config hash in run manifests, so any later screener edit would change run identity. The Overview-page table remains M9 work (Day 13). **Review corrections (student decisions A–E, 2026-11-14):** (A) every screener CSV row carries `as_of_session`, `data_end` and `data_status` = "cached historical data, not live", and the console summary and manifest state "…not live market data"; (B) D41-ineligible rows carry `d41_note` = "D41-ineligible — excluded from backtests and inference." (informational; ranking and eligibility unchanged); (C) open limitation (PROJECT_STATUS known issue 17): the 2026-11-09 as-of lies outside all eight D43 exclusion windows, but M5 does not flag an as-of inside a future window — that needs a separate scope decision; (D) open limitation (known issue 18): D41 `valid_sessions` differs from the loader's valid-close count for 47 of 49 stocks (+1 to +3), partly from the 2026-01-15 placeholder rows, remaining dates unidentified, no eligibility outcome changes; (E) +9 screener tests. Neither limitation is resolved. | **Approved (2026-11-14)** — M5 accepted by the student 2026-11-14 (not Milestone A approval; Milestone A approved separately on 2026-11-14) |
| D53 | **M3 transaction-cost rounding (approved by the student 2026-11-16; supplements the D44 M3-3 deferral — D44 left cost rounding to the Schedule A freeze, which defined none; D44 wording unchanged).** Each cost component (brokerage, STT, stamp duty, NSE transaction charge, SEBI fee, GST, DP charge, after `cost_scale`) is calculated at full precision with decimal arithmetic; the components are aggregated; **only the final aggregate transaction cost is rounded**, once, to the nearest paisa (₹0.01) with `ROUND_HALF_UP`; individual components are never rounded separately. The same rounded total is used for sizing and for the ledger debit/credit. Engine calculation convention only: Schedule A rates, `config/costs/standardized.yaml` and its hash are unchanged | **Approved 2026-11-16** — implemented in `src/atrp/backtest/costs.py` (`CostModel`) |
| D54 | **M3 cost-aware sizing start value (approved by the student 2026-11-16; supplements §6.2.2).** Initial candidate quantity = floor(available cash / execution fill price) (cash only, never the dividend receivable); compute the cost-inclusive expenditure q × p + total cost (D53) for that quantity; while it exceeds available cash, reduce q by one share and recalculate; q = 0 → no trade (`unaffordable`). Integer shares and non-negative cash preserved. Replaces the §6.2.2 initial guess floor(cash / (p × (1 + c_buy))), which could stop one share below the largest affordable quantity; the affordability rule itself is unchanged | **Approved 2026-11-16** — implemented in `src/atrp/backtest/sizing.py` (`max_affordable_quantity`) |
| D55 | **Dividend-basis exclusion, Option C (approved by the student 2026-11-16).** Yahoo-served dividends in verified periods before a hidden Yahoo adjustment (D43) have an unestablished basis. **Scope:** the seven stocks with D43 exclusion windows — BHARTIARTL, GRASIM, ITC, RELIANCE, SHRIRAMFIN, TATASTEEL, TRENT. **Rule:** every session before the ex-date E of the stock's latest D43 window (derived from the hash-checked window table) is excluded from M3 research/backtest runs, trading, returns, performance metrics, regime-conditional results and inference; evaluation starts at E with a fresh ₹10 lakh ledger, flat, no dividend receivable (BHARTIARTL 2021-09-27, GRASIM 2024-01-10, ITC 2025-01-06, RELIANCE 2023-07-20, SHRIRAMFIN 2020-07-09, TATASTEEL 2018-01-31, TRENT 2026-01-01; 12,570 verified stock-sessions excluded). Verified price observations before E may be used solely for indicator warm-up; they never enter the research ledger, trading, returns or inference. **BAJFINANCE not affected** (level_g 1.00000001 vs 1.0 is measurement-level; its boundary is a recorded split/bonus; no D43 window); full history and its 10 dividends retained under the D42 assumption. **D41:** definition, counting and `config/d41_eligibility.yaml` unchanged; D55 exclusions are not D41 exclusions and are reported separately. No dividend scaling factor; no dividend set to zero or represented as verified (dividends remain unverified under D42). Run provenance records per stock the D55 range, clean start, excluded sessions and window-table SHA-256. D41, D42, D43, D51, D53, D54 unchanged. Limitations: 7 histories shortened (TRENT 210 evaluated sessions); dividends used remain unverified (D42). **Clarification (2026-11-16, approved by the student; test scope only):** D55 applies to research/backtest runs and research inference. It does not prohibit isolated engine-accounting validation tests that exercise corporate-action execution mechanics on hash-checked historical inputs (prices and D43 windows, without dividends), provided they produce and claim no research results. The D44 M3-7 part (iv) forced-exit/re-entry test on SHRIRAMFIN 2020 is such a test. D55 and D44 are otherwise unchanged. | **Approved 2026-11-16** — implemented in `src/atrp/backtest/inputs.py`; tests `tests/unit/test_inputs_d55.py`, `tests/integration/test_d55_real_data.py` |
| D56 | **TATACONSUM July 2024 official NSE price and volume correction (approved by the student 2026-11-16; implementation approved 2026-11-16).** Evidence: D44 M3-3 check and boundary audit (manifests `d44_m33_tataconsum_bhavcopy_20261116T132616IST.json`, `d44_tataconsum_boundary_20261116T133922IST.json`; 8 official UDiFF bhavcopy files, SHA-256 recorded): on the six sessions 2024-07-18, 19, 22, 23, 24, 25 all 24 stored OHLC values = official ÷ 1.0124297 and all 6 volumes = official `TtlTradgVol` × 1.0124297 (raw Yahoo values, carried unchanged into M1d, execution and signal series); 2024-07-16 and 2024-07-26 match exactly; cause unknown; the D43 sample dates skipped this window. **(A1)** the 24 OHLC values replaced by the official NSE values in `exec_*` and `signal_*`; **(A2)** the 6 volumes replaced by official `TtlTradgVol` in `exec_volume` and `signal_volume` (never from trade count, turnover or a multiplier); **(A3)** raw Yahoo downloads and M1d outputs unchanged; correction applied as a validated overlay in the D43 build (`config/price_corrections.yaml`, `atrp.data.price_corrections`), after `build_series` and before `stock_return`; exact official values, no scaling factor; signal = official ÷ F, signal volume = official × F, only where `level_g` = 1 (existing conventions); fail-closed validation of config, source hashes, D44 manifests, trade dates, ISIN rows, official and expected-original values before any output is written; **(A4)** no other security, date, factor or observation corrected; D41 eligibility methodology, D43 corporate-action policy and labels, D55 exclusion policy, frozen configurations and hypotheses unchanged. Rebuild: new D43 build `d43_execution_20261116T135933IST.json` (earlier builds kept); `config/d41_eligibility.yaml` regenerated (source manifest and hash only; counts unchanged). **Test-scope clarification (option a, 2026-11-16):** the D43 re-check test leaves the D56-corrected sessions (derived from the hash-bound correction config, scope-guarded) out of the 0.5% ratio-constancy check against the uncorrected M1d reconstruction; all other dates and periods are checked unchanged. **Limitation:** D43 verifies price levels only at bhavcopy sample dates; transient source errors between samples are not detected (this case was found by the D44 M3-3 check); verified status does not mean every session was checked against an official file | **Approved 2026-11-16** — implemented; full suite 1496 passed |
| D57 | **P6 — evaluation start (owner decision, 2026-11-18).** Option (a): one common evaluation start per stock, used identically by every strategy (MA 50/200, RSI(14), Bollinger(20, 2σ)), by the buy-and-hold benchmark, and by every metric and statistic. **Rule:** start(s) = max(first TradingCalendar session on or after 2015-01-01, R(s)); R(s) is the session of the stock's 200th valid `signal_close` as counted by the M2 signal loader (`atrp.data.signals`): verified rows on D35 TradingCalendar sessions only; non-session and unverified rows excluded; no forward-fill. D41's placeholder-inclusive count is not used for readiness. **Timing:** evaluation begins at start(s); the first target is computed at that session's close; the first fill is at the next session's open; the shorter RSI and Bollinger warm-ups (15 / 20 valid closes) do not move the start. **D55:** BHARTIARTL 2021-09-27, GRASIM 2024-01-10, ITC 2025-01-06, RELIANCE 2023-07-20, SHRIRAMFIN 2020-07-09, TATASTEEL 2018-01-31, TRENT 2026-01-01 start at their approved D55 ex-date E, with a fresh ₹10 lakh ledger at E and earlier verified prices used for warm-up only; E is after R(s) for all seven; D55 unchanged. **ADANIENT** remains D41-ineligible (43 valid sessions after warm-up, below the D41 minimum of 252; its verified history starts 2025-11-17 under D43 Option C); it remains listed but is never backtested. **Evidence:** read-only recomputation 2026-11-18 (build `d43_execution_20261116T135933IST`) reproduced the 17 Nov check exactly: 32 stocks 2015-01-01; 9 later (TECHM 2016-01-08, INDIGO 2016-09-01, BAJFINANCE 2017-06-30, BSE 2017-11-23, SBILIFE 2018-07-19, HDFCLIFE 2018-09-05, MAXHEALTH 2021-06-10, ETERNAL 2022-05-13, JIOFIN 2024-06-14); 7 at E; 1 ineligible. Every eligible start is a trading session; 0 unverified sessions after any eligible start; the D41-style count changes no start. **Unchanged:** configuration, seeds, code, data, D41 and `config/d41_eligibility.yaml`, D45, D50, D55 and all other methodology. | **Approved 2026-11-18** — documentation only; applied by the S6 experiment scripts, whose tests must reproduce the 49-stock table |
| D58 | **Hybrid scope under Path B (owner decision, 2026-11-18).** Sentiment aggregation and the hybrid rule (§6.6.1, with D38 option (a)) are implemented and tested on **synthetic data only**. No real-data sentiment or hybrid result is produced: full GDELT extraction and full FinBERT scoring remain unauthorised (D49 E2/E3, Path B). Synthetic tests verify the implementation only and are not evidence of real-market performance. H1 and H2 remain "not evaluated (time)". | **Approved 2026-11-18** — not implemented; **implementation deferred until after 25 Nov 2026 (D60)** (earlier status: "not yet implemented (carried to S8)") |
| D59 | **Experiment scope under Path B (owner decision, 2026-11-18): baseline only.** The three technical strategies (MA 50/200, RSI(14), Bollinger(20, 2σ)) and the buy-and-hold benchmark ("buy-and-hold with mandatory corporate-action exclusion windows", D43) on the 48 D41-eligible stocks of the 49-stock research universe (ADANIENT D41-ineligible; TMPV excluded, D42), each from its D57 evaluation start (the seven D55 stocks from E; TRENT has 210 evaluated sessions, a recorded D55 limitation); cost Schedule A at 1×; primary regime labels; descriptive metrics per regime (§6.6.1 statistic, T1 metrics). No H1/H2/H3 hypothesis test is run; baseline results are descriptive only and are never presented as evidence for or against any hypothesis. Deterministic backtests: they use only the existing frozen configuration (strategies, Schedule A, regimes, risk-free, settings, D57 starts) and need no random seed; bootstrap and permutation seeds are needed only for hypothesis tests, none of which is run, so none is selected and no statistics configuration is created. Every run writes `results/<run_id>/manifest.json`. Order as planned (§9.3.2 Day 9, §9.3.4 S6): 2-stock dry run (a script check; its outputs are labelled dry run and are not results) → preregistration commit → pipeline launch; the preregistration is committed before the first experiment run (§6.6.7 freeze rule). | **Approved 2026-11-18** — not yet implemented (carried to S8) |
| D60 | **D58 deferred (owner, 2026-11-20).** D58 (hybrid technical + news-sentiment strategy) is deferred until after the 25 Nov 2026 academic submission deadline. It is not cancelled or abandoned. **Approved D58 scope (unchanged):** the hybrid strategy is intended to be implemented and tested using synthetic data only, unless changed by separate explicit approval. **Actual status: not implemented** — only `src/atrp/sentiment/finbert.py` (FinBERT scorer) exists; no sentiment aggregation, hybrid strategy, integration or hybrid tests exist. **Decision:** no D58 implementation, integration or testing before the deadline; D58 must not delay D59, GenAI M8/M9, dashboard integration, final validation, documentation, presentation or submission; it is not on the submission critical path and is never represented as completed. This is a scheduling and scope-prioritization decision under §9.6, not a methodological amendment: the preregistration, `config/strategies.yaml` and all frozen inputs are unchanged. **Unresolved design questions for any future resumption (not decided):** (1) the formula turning FinBERT's positive, negative and neutral probabilities into one sentiment score; (2) the configuration location for hybrid parameters without modifying the frozen `config/strategies.yaml`; (3) how sentiment enters the existing strategy interface without an unapproved interface change; (4) the exact five-session sentiment-window semantics and their interaction with the D38 missing-news rule and technical exits. Resumption requires a separate implementation plan and explicit owner approval. | **Approved 2026-11-20** — documentation only |
| D42 | **M1d corporate-action decisions:** (1) processed Parquet + JSON manifests + committed `config/corporate_actions_review.yaml`; no schema change. (2) Scripted NSE bhavcopy sample (≈ 20–30 files), close tolerance 0.5% relative; close and volume differences reported separately; blocked retrieval reported as unverified. (3) **Tata Motors demerger — option C:** TMPV excluded completely from the research universe (`config/universe_exclusions.yaml`, reason `corporate_action_excluded`); no pre-demerger history attributed to TMPV; no synthetic series. (4) Investigation-only downloads of `TATAMOTORS.NS` (not served by Yahoo) and `TMCV.NS`; not in the snapshot. (5) Missing or changed corporate actions only with an NSE primary source **and** explicit student approval; otherwise flagged, reconstruction unchanged. (6) Dividends: Yahoo amounts assumed split-adjusted; internal consistency vs `Adj Close` checked; external amount verification sample-only (limitation) | **Approved (2026-11-10)** — implemented in M1d; findings in `docs/data_sources.md` §4 (incl. unrecorded Yahoo adjustments in 11 instruments — decision pending) |
| D41 | **Universe-reduction fallback rule (audit C3):** (1) all 50 constituents are kept by default. (2) A stock is excluded only if the provider has no usable data for it, or it has < 252 valid sessions after the 200-session indicator warm-up; excluded corporate-action periods don't count as valid. (3) Later-listed stocks enter from their first valid session; identical date coverage is not required (pre-listing sessions stay `NaN`, §6.6.7). (4) Runtime reduction only when a **measured runtime estimate** shows the full universe can't reasonably be processed in the available time. (5) Fixed steps 50 → 40 → 30 → 20, never below 20. (6) Selection order fixed now: sorted ISINs of snapshot 1, ordered by SHA-256(`"20261111:<ISIN>"`) (seed = `seeds.global`), frozen in `config/universe_order.yaml`. The selected universe is the first N stocks of that order not excluded by (2). Never selected by performance, Sharpe or any other result. (7) The same selected universe for every strategy and hypothesis. (8) Every reduction is a methodological deviation (§9.7) recording the reason, selected and excluded stocks, and the runtime estimate. (9) The number of eligible stocks is reported separately for each hypothesis and test; if eligibility isn't met, the outcome is inconclusive (§6.6.1). Values in `config/settings.yaml` → `universe_reduction`, enforced by the config loader | **Approved (2026-11-10)** — config, frozen order and tests implemented; data-rule check (2) applied in Module 1 validation once data exists |

---

## 1. Finalized architecture

```
┌────────────────────────── INPUTS ──────────────────────────┐
│ yfinance (OHLCV, splits, dividends, ^NSEI)                  │
│ Historical news dataset   Live news   RBI 91-day T-bill data │
└──────────────┬────────────────────┬────────────────┬────────┘
               ▼                    ▼                ▼
┌─────────────────────────── M1 DATA LAYER ───────────────────────────┐
│ PriceProvider | CorporateActions | NewsProvider | TradingCalendar   │
│ RiskFreeProvider | validation → cleaning → Parquet cache → manifest │
│ SQLite metadata store (D32): instruments, snapshots, downloads,     │
│   provenance, validation anomalies — prices stay in Parquet         │
└──────┬──────────────────┬────────────────────┬──────────────────────┘
       ▼                  ▼                    ▼
┌──────────── SIGNAL LAYER (target positions ∈ {0,1}) ────────────────┐
│ M2 Technical: MA, RSI, Bollinger                                     │
│ M6 FinBERT scorer → daily aggregates → HybridStrategy                │
│ M7 features → walk-forward LSTM → LSTMStrategy                       │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌──────── M3 BACKTEST ENGINE (single engine) ─────────────────────────┐
│ ExecutionConfig + CostSchedule (standardized | historical) × scale   │
│ Portfolio ledger: integer shares, cash, no leverage, corporate acts  │
└──────────────────────────────┬──────────────────────────────────────┘
                               ▼
┌──────── M4 RISK & REGIME ANALYTICS ─────────────────────────────────┐
│ metrics | RegimeClassifier (primary trailing; robustness variants)   │
│ per-regime slicing | paired tests | date-block bootstrap             │
└──────┬──────────────────────────────────────────┬───────────────────┘
       ▼                                          ▼
 experiments/ (H1–H3) → results/<run_id>/manifest.json + outputs
       ├──► M5 Screener
       ├──► M8 Agent (LLMClient + tool registry over M1–M6)
       └──► M9 Streamlit dashboard + LLM report (reads saved results)
```

Architectural rules:

1. **Position contract.** Every strategy returns target positions (0 = cash, 1 = fully invested, subject to whole-share sizing) indexed by session. The value at *t* is decided after the close of *t*. Only the engine executes, at open *t+1*.
2. **One engine.** All strategies use the same `BacktestEngine` and `ExecutionConfig`. A run is identified by `(cost_schedule_id, cost_scale, regime_variant)`. Comparison code refuses to compare runs whose execution, cost or regime identifiers differ. *(Req. B)*
3. **Standardized vs historical costs are never mixed.** Every result table states which cost schedule produced it. Hypothesis tests use the standardized schedule (§6.1).
4. **Reproducibility.** `results/<run_id>/manifest.json` records git commit, config hashes, data-snapshot hash, seeds, package versions, Python version and Windows build. *(Req. C)*
5. **Configuration over constants.** *(Req. A)*
6. **The dashboard reads saved results**; it never silently re-runs experiments.
7. **Hybrid storage (D32).** Metadata and provenance live in a normalized SQLite database accessed only through `src/atrp/data/db.py` (plain `sqlite3`, parameterized SQL, `PRAGMA foreign_keys = ON` on every connection). Price time series live only in Parquet; SQLite references each file by path and SHA-256. Provenance rows are append-only. Design: `docs/database_design.md`.

---

## 2. Final project folder structure

As v0.2, with these changes to `config/`:

```
config/
├── settings.yaml             # universe, dates, paths, seeds, capital, annualization
├── costs/
│   ├── standardized.yaml     # schedule A — one verified rate per component
│   └── historical.yaml       # schedule B — effective-dated rates, gaps marked
├── risk_free.yaml            # source, mode, computed value + provenance
├── regimes.yaml              # thresholds, primary + robustness variants
├── strategies.yaml
└── news.yaml
```

The rest of the tree is unchanged:

```
algo-trading-platform/
├── README.md  CLAUDE.md  PROJECT_STATUS.md  pyproject.toml
├── requirements.txt  requirements-lock.txt  .env.example  .gitignore  .gitattributes
├── config/ (above)
├── data/ {raw, processed, manifests, atrp.sqlite}   # git-ignored (atrp.sqlite = D32 metadata DB)
├── src/atrp/
│   ├── common/   data/ {providers/, calendar.py, validation.py, cache.py,
│   │                    news_alignment.py, corporate_actions.py, risk_free.py,
│   │                    db.py, schema.sql}            # db.py + schema.sql: D32
│   ├── strategies/ {base, ma, rsi, bollinger, hybrid}.py
│   ├── backtest/ {engine, ledger, sizing, costs, execution}.py
│   ├── analytics/ {metrics, regimes, stats}.py
│   ├── screener/  sentiment/  models/lstm/  llm/  agent/  reporting/
├── app/  experiments/  results/  scripts/  notebooks/
├── tests/ {unit, integration, fixtures}
└── docs/ {PLANNING, architecture, methodology, preregistration, data_sources,
           cost_sources, environment, experiments, dev_log, database_design}.md
           + docs/report_evidence/ (college presentation evidence; er_diagram.png)
```

New in v0.3:
- `backtest/ledger.py` and `backtest/sizing.py` (D14).
- `data/corporate_actions.py` (D21).
- `data/risk_free.py` (D15).
- `docs/cost_sources.md` (D13).

---

## 3. Module interfaces and dependencies

Signatures are indicative and refined during implementation. Dates are trading-session dates; timestamps are timezone-aware `Asia/Kolkata`. (v0.5.2 restores the base interfaces that earlier versions only referenced.)

### Base interfaces (restored)
```python
class PriceProvider(Protocol):
    def get_ohlcv(self, symbol: str, start: date, end: date) -> tuple[pd.DataFrame, DownloadMeta]:
        """Index: session date. Columns: open, high, low, close, volume (+ adj_close if returned),
        exactly as served; series are separated later (§6.2.4)."""

class NewsProvider(Protocol):          # Module 1: interface + schema only
    def get_headlines(self, symbols: list[str], start: date, end: date) -> pd.DataFrame:
        """Columns: headline_id, symbol, title, source, url, provider,
        published_at (tz-aware IST or NaT), published_date, time_precision ('datetime' | 'date')."""

class TradingCalendar:
    def sessions(self, start: date, end: date) -> pd.DatetimeIndex
    def is_session(self, d: date) -> bool
    def next_session(self, d: date) -> date

def effective_decision_session(published_at, time_precision, calendar, cutoff="15:30") -> date
def validate_prices(df, calendar) -> ValidationReport      # flags only; never deletes or fills

class Strategy(ABC):                   # M2; hybrid (M6) and LSTM (M7) implement the same contract
    name: str
    params: dict                       # from config/strategies.yaml only (once approved); never hard-coded
    def generate_positions(self, signals) -> pd.Series
        # signals: D35 calendar sessions only (D44 M3-5); signal_* columns only, never exec_*, stock_return
        #          or exclusion windows (D43 decision 4; D44 T11).
        # returns: target in {0, 1} (integer) for every input session; index identical to the input; no NaN;
        #          decided with data up to and including close t; no internal shift (M3 executes at open t+1).
        # missing close at t: no new decision, previous target held; indicators use valid rows only (D44 M3-4).
        # rule semantics: D45 and D50 (P1–P5e decided 2026-11-13); P6 (evaluation start) decided as D57 (2026-11-18).
        # input: signals from atrp.data.signals (session_date + signal_* only; unverified rows blanked, D50 C3/C4).

class LLMClient(ABC):                  # shared by M8 and M9 (D6)
    def complete(self, messages, tools=None) -> LLMResponse  # text, tool_calls, usage, model
class MockLLMClient(LLMClient)         # replays fixtures from tests/fixtures/llm/
```

### M1 additions
```python
class CorporateActions:
    def splits(self, symbol) -> pd.Series        # ex-date → ratio (incl. bonus issues)
    def dividends(self, symbol) -> pd.Series     # ex-date → ₹ per share (unadjusted)
def to_unadjusted(split_adjusted_ohlc, splits) -> pd.DataFrame  # see §6.2.4

class RiskFreeProvider:
    def auction_yields(self, start, end) -> pd.Series  # auction date → annualized yield (decimal)

# D32 — src/atrp/data/db.py (plain sqlite3, no ORM)
def connect(path: Path) -> sqlite3.Connection   # always PRAGMA foreign_keys = ON
def init_db(path: Path) -> int                  # applies schema.sql if user_version == 0; idempotent; returns version
```

### M3 (revised for D13, D14)
```python
@dataclass(frozen=True)
class ExecutionConfig:
    fill: Literal["next_open"]
    initial_capital: float              # 1_000_000.0 INR
    slippage_bps: float
    cost_schedule_id: Literal["standardized", "historical"]
    cost_scale: float                   # 0.0 | 1.0 | 2.0
    allow_fractional: Literal[False]    # enforced
    allow_leverage: Literal[False]      # enforced

class CostSchedule:
    def rates_on(self, trade_date: date) -> RateSet   # RateSet also carries provenance per component
class CostModel:
    def cost(self, side, quantity: int, price: float, trade_date) -> CostBreakdown
    # CostBreakdown: brokerage, stt, stamp_duty, exchange_txn, sebi_fee, gst, dp_charge,
    #                total, provenance: dict[component, "primary_verified" | "secondary_only"
    #                                                   | "substituted_schedule_a"]   (labels defined in §6.1)

def max_affordable_quantity(cash, fill_price, cost_model, trade_date) -> int   # uses cash only
class Ledger:  # cash: float, shares: int, dividend_receivable: float; asserts invariants (§6.2.5) after every event
class BacktestEngine:
    def run(self, prices_unadj, corporate_actions, positions) -> BacktestResult
    # BacktestResult: equity, daily_returns, trades, cash_series, share_series,
    #                 cost_breakdown, slippage_cost, provenance_summary, run identifiers
```

### M4 (revised for D16, D17)
```python
class RegimeClassifier:
    def label(self, index_close, variant: Literal["primary", "smoothed_retro"],
              threshold: float = 0.10) -> pd.Series
def paired_superiority_test(diffs_by_stock) -> TestResult                  # one-sided Wilcoxon
def date_block_bootstrap_ci(returns_panel_a, returns_panel_b, stat, level) -> CI
def non_superiority_test(ci_upper, margin) -> bool
def classify_outcome(...) -> Literal["supported", "supported_qualified", "contradicted",
                                     "inconclusive", "inconclusive_sample",
                                     "predeclared_inconclusive_power", "not_evaluated_time"]
```

The dependency order is unchanged: `common → M1 → M2 → M3 → M4 → {M6, M7} → {M5, llm} → M8 → M9`.

---

## 4. Windows 11 development setup — mandatory

(Restored in v0.5.2; earlier versions referenced v0.2 text that no longer existed.) All steps run in **PowerShell on the student's Windows 11 machine** during Phase 0 (Day 1), each explained before it runs. Actual output is recorded in `docs/environment.md`. **Nothing has been executed yet.**

| # | Step | Purpose | Needs admin? |
|---|---|---|---|
| 1 | Inspect the project folder and git state; overwrite nothing | Don't destroy existing work | No |
| 2 | Verify Windows 11 build, PowerShell version, **Python 3.11 64-bit** via the `py` launcher, Git for Windows, VS Code | Mandatory toolchain (D5, D12). If anything is missing: stop and ask before any system-level install | No |
| 3 | ~~Allow local script execution for the current user only (`RemoteSigned`)~~ **Withdrawn (D39):** the execution policy is not changed; commands call `.\.venv\Scripts\python.exe` directly | No activation script needed | No |
| 4 | Enable Windows long-path support | Hugging Face model cache paths can exceed the default limit | **Yes** — ask first |
| 5 | `git init` if no repository exists; set line-ending normalization (`core.autocrlf`, `.gitattributes`) | Clean diffs on Windows | No |
| 6 | Create `.venv` with the Python 3.11 launcher, activate it, upgrade pip | Isolated, reproducible environment | No |
| 7 | Install and smoke-test dependency stages A, B, E (§5) | Verified toolchain | No |
| 8 | Record versions (including `sqlite3.sqlite_version`), write `requirements.txt` and the lock file | Reproducibility | No |

## 5. Dependency compatibility plan

(Restored in v0.5.2.) Each stage is installed and smoke-tested on Windows before the next starts; results go into `docs/environment.md`.

| Stage | When | Packages | Smoke test | If it fails |
|---|---|---|---|---|
| **A — core** | Day 1 | pandas, numpy, pyarrow, pyyaml, python-dotenv, pytest, scikit-learn (brings scipy for the Wilcoxon test), yfinance, matplotlib, plotly; **+ `exchange_calendars==4.13.2` (D35 option d, approved and installed 2026-11-10)** | Imports; Parquet write/read; small real download of `RELIANCE.NS` and `^NSEI` (date range, timestamp, columns, missing values recorded); `sqlite3.sqlite_version` printed | Pin versions; at most 3 fix attempts, then document |
| **B — FinBERT** | Day 1 | torch (CPU build), transformers | Load `ProsusAI/finbert`; score 3 fixed sentences; record probabilities | At most 3 attempts; then document and carry into Day 2 as a recorded slip |
| C — LSTM | **Only if the LSTM gate passes (§9.5)** | tensorflow | One-layer LSTM, 1 epoch on random data, fixed seed | Stop LSTM work; H3 = "not evaluated (time)" |
| D — coexistence | **Only if Stage C runs** | B + C together | Import torch and tensorflow in one process | Run FinBERT scoring as a separate offline step |
| **E — UI** | Day 1 | streamlit | Trivial app starts and serves; stopped again | Pin version |

**TensorFlow is not installed in Phase 0.**

---

## 6. Methodology

### 6.1 Transaction costs — two schedules (D13)

**Components** (both schedules): brokerage, STT, stamp duty, NSE transaction charge, SEBI turnover fee, GST, DP charge, plus slippage (modelled as a price adjustment, reported separately).

**Schedule A — standardized (primary).**
- One rate per component, verified against a primary source, applied to every trade from 2015 to the present.
- Purpose: an identical cost burden for every period, so differences between strategies and regimes come from the strategies, not from changing tax rates.
- **All H1–H3 tests use Schedule A at 1×.**

**Schedule B — historical (realism estimate).**
- Each component is a list of `{rate, basis, side, effective_from, effective_to, source, verified_on}`.
- A period with no reliable primary-source rate is recorded as `status: unavailable` with a note on what was searched. **No rate is invented.**
- **D23 — gap policy (approved with conditions).** For an unavailable component-period, the engine uses the Schedule A rate and tags it `substituted_schedule_a`. Every Schedule B result reports three separate things:
  1. **Historical-rate coverage:** the share of (trade × component) cost calculations that used a verified historical rate, per component and overall.
  2. **Substitution coverage:** the share that used a Schedule A substitute, per component and overall. Items 1 and 2 sum to 100%.
  3. **Substituted cost contribution:** ₹ amount, and % of total costs, that came from substituted rates.
- **Naming rule:** if any substitution occurred, the run is named **"Schedule B — historical with Schedule A substitutions"** in every table, chart, report and LLM output. It is never called "historically accurate". Only a run with 0% substitution may be called "Schedule B — historical".
- Known example: before 1 July 2020, stamp duty was set by each state and depended on the investor's state, so no single historical rate exists. It will very likely be `unavailable` → fallback.
- Schedule B results are reported as "estimated historically realistic costs". They are **not** used to accept or reject hypotheses.

**Sensitivity:** Schedule A at 0×, 1× and 2×.
- **Owner decision 2026-11-19 (v0.5.33; preregistration review, decision 1, option (a)):** for this submission the D59 baseline is run at **Schedule A 1× only**; the 0× (frictionless) and 2× sensitivity runs described here are **not run**, and no result is reported or implied for them. Scope: the accepted deviation concerns only which cost scales are executed; it records no result. Rationale on record: D59 fixes the experiment at Schedule A 1×, and the owner chose not to amend D59 or add sensitivity runs (preregistration §8.4). Schedule A values, the cost arithmetic (D53, D54) and the primary 1× assumption are unchanged. The planned sensitivity requirement above is kept as the original plan.
- The scale multiplies **every** cost component (brokerage, STT, stamp duty, NSE transaction charge, SEBI fee, GST, DP charge) **and** slippage. 0× is therefore fully frictionless. (v0.5.2 clarification: the earlier wording omitted some components but already defined 0× as frictionless.)
- Schedule B runs at 1× only.

**Reference broker for Schedule A: Zerodha** (equity delivery, NSE).
- Zerodha is used because it publishes a complete, itemized delivery charge list and is a widely used discount broker in India.
- **Zero-brokerage assumption:** Zerodha charges ₹0 brokerage on equity delivery. Schedule A therefore uses brokerage = ₹0. This is **specific to the reference broker, not universal**: a full-service broker would charge a percentage fee. Brokerage stays configurable, and the 2× sensitivity run partly covers higher-cost brokers. Every results table states "reference broker: Zerodha (delivery), brokerage ₹0".

**Charge categories** (who sets each charge determines whether it is universal):

| Category | Component | Applies to | Current delivery rate (secondary source, checked 2026-11-10; to be verified against a primary source) | Side | Primary source to verify |
|---|---|---|---|---|---|
| Statutory (Government) — **universal** | STT | every broker | 0.1% of turnover | buy & sell | Finance Act / Income Tax Dept. notification |
| Statutory (Government) — **universal** | Stamp duty | every broker | 0.015% | buy | Indian Stamp Act amendment (effective 1 Jul 2020) |
| Statutory (Government) — **universal** | GST | every broker | 18% on (brokerage + exchange charge + SEBI fee) | both | GST rate notification |
| Regulatory — **universal** | SEBI turnover fee | every broker | ₹10 per crore | both | SEBI fee notification |
| Exchange-levied — **universal rate set by NSE**; brokers pass it through | NSE transaction charge | every broker (pass-through) | 0.00297% from 1 Oct 2024 (broker bulletin); Zerodha's current page shows **0.00307%** — difference unexplained until checked against NSE circulars | both | NSE circular |
| **Broker-dependent** | Brokerage | reference broker only | ₹0 (Zerodha delivery) | both | Zerodha charges page |
| **Broker/depository-dependent** | DP charge | reference broker + CDSL | ₹15.34 per scrip per sell day (₹3.50 CDSL + ₹9.50 Zerodha + GST) | sell | Zerodha charges page; CDSL tariff |

The universal charges are the core of the cost model. The broker-dependent ones are labelled as reference-broker assumptions in every output. Provenance for every rate goes in `docs/cost_sources.md`.

**Provenance labels** (one per rate; used in `config/costs/*.yaml`, `CostBreakdown` and every results table):

| Label | Meaning |
|---|---|
| `primary_verified` | Checked against the primary source in the table above; URL and date recorded |
| `secondary_only` | Only a secondary source (e.g. a broker page) could be found in the time-boxed check. Still allowed in Schedule A, but **reported as such** in every results table, and listed as a limitation |
| `substituted_schedule_a` | Schedule B only: a Schedule A rate used because no historical rate is available (D23) |

Schedule A's aim remains `primary_verified` for every component. Because of the time box, `secondary_only` is permitted, but never silently.

**GST base (avoids double-counting GST):** GST is computed as 18% × (brokerage + NSE transaction charge + SEBI fee) only. The DP charge (₹15.34) is **already GST-inclusive** and gets no further GST. STT and stamp duty are never in the GST base.

**Source policy (D31, 2026-11-10):**
- **NSE transaction charge, STT, stamp duty and SEBI fee:** official NSE sources (circulars and published charge schedules). Government notifications are recorded too where NSE cites them.
- **Zerodha:** used **only** for its broker-specific assumptions — delivery brokerage (₹0) and the DP charge.

**NSE transaction-charge discrepancy — rule:** Schedule A uses the rate in the **official NSE source in force on the freeze date (Day 6)**, labelled `primary_verified`. The Zerodha page value (0.00307% on 2026-11-10) is recorded alongside, for comparison only. If no official NSE source can be found within the time box, the rate is labelled `secondary_only` and reported as a limitation.

### 6.2 Position sizing and cash accounting (D14)

**6.2.1 Ledger state.** The ledger holds three quantities:
- `cash` (₹, float, rounded to paise on each event) — the **only** spendable balance.
- `shares` (int ≥ 0).
- `dividend_receivable` (₹ ≥ 0) — dividends past their ex-date but not yet paid.

**Equity at the close of *t*:**

> **Equity_t = Cash_t + Shares_t × UnadjustedClose_t + DividendReceivable_t**

Receivables count towards equity, so returns and drawdowns are correct, but they are **never** available for sizing an order until they are moved to cash on the payment date (§6.2.4).

**6.2.2 Entry (target 0 → 1 decided at close *t*).**
- Buy fill price: `p = open_{t+1} × (1 + slippage)`. (D44 M3-3: `open_{t+1}` is the execution open rounded to the nearest paisa at the point of use; D44 M3-4: if that open is missing, the order is deferred to the first subsequent valid open.)
- Quantity: `q = floor(cash / (p × (1 + c_buy)))`, where `c_buy` is the combined percentage buy-side cost rate. Then the exact `CostModel.cost("buy", q, p)` is computed, and `q` is reduced by 1 while `q·p + cost > cash`. *(D54, 2026-11-16: the initial candidate is now `q = floor(cash / p)`; the reduction rule is unchanged. D53: `cost` is the total rounded once to the paisa, ROUND_HALF_UP.)*
- If `q = 0`, no trade happens and the event is logged as `unaffordable`. This can't happen at ₹10 lakh for current Nifty 50 prices, but the engine handles it.
- Leftover cash stays in the ledger.

**6.2.3 Exit (target 1 → 0).**
- Sell fill price: `p = open_{t+1} × (1 − slippage)`. (Same D44 M3-3 / M3-4 rules.)
- All shares are sold. `cash += q·p − cost("sell", q, p)`.

**6.2.4 Corporate actions and price series (D21).**

*Three price series, one source of truth.*

| Series | Definition | Used for |
|---|---|---|
| `split_adj` | yfinance OHLC with `auto_adjust=False` (split-adjusted, not dividend-adjusted) | Signals and indicators — this is what a trader's chart shows, with no artificial jumps at splits |
| `unadj` | `split_adj × F_t`, where `F_t` = product of all split/bonus ratios with ex-date **after** *t* | Fills, quantities, ledger, mark-to-market |
| `total_return_adj` | yfinance `Adj Close` | **Validation only** — never used for P&L |

*Reconstruction consistency checks* (Module 1 tests):
- `unadj / split_adj` is piecewise constant and changes only on split/bonus ex-dates.
- Volume is reconstructed with the inverse factor.
- Sample check against NSE's official unadjusted bhavcopy closes for at least 5 split/bonus events, if the archive is reachable from Windows; if not, documented as unverified.

*Splits and bonus issues (explicit share-quantity change).* With ratio `k` = new shares per old share (2-for-1 split → k = 2; 1:1 bonus → k = 2):
- Before the open on the ex-date: `shares_new = floor(shares × k)`.
- Any fractional entitlement is credited as cash at `fraction × unadj_open_exdate`, tagged `fractional_entitlement`. This approximates the Indian practice of selling aggregated fractions and paying out the proceeds.
- No cash moves otherwise, and equity is unchanged except for the rounding of the fractional part. A test asserts this.
- An order filling on an ex-date is sized at fill time using that day's unadjusted open, so it can't be mis-sized.

*Dividends (no double counting).*
- On the ex-date (holder of record at the previous close): `dividend_receivable += shares × DPS_unadj`. The receivable is part of **equity**, because the stock price drops by about the dividend on the ex-date and the receivable offsets that drop. It is **not** spendable cash.
- On the payment date: the receivable is moved to `cash` (`dividend_receivable −= amount; cash += amount`), and only then can it be used for sizing. If the position is sold between the ex-date and the payment date, the receivable stays; the entitlement belongs to whoever held the shares at the record date.
- **Order sizing uses `cash` only.** A test asserts that an order placed between the ex-date and the payment date can't use the receivable.
- **Payment dates.** yfinance provides only ex-dates and amounts.
  - *Legal background (stated accurately):* the Companies Act, 2013 requires a declared dividend to be paid within 30 days of the **date of declaration**. That date is when the shareholders approve a final dividend at the AGM, or the board declares an interim dividend. It is **not** the ex-date, and it can fall before or after it. The exact provision is to be confirmed against the Act's text in Phase 0.
  - *Preferred:* use actual payment dates (or declaration dates, with the legal maximum) from NSE corporate-action announcements, if they can be collected reliably in the time available.
  - *Fallback — a modelling assumption, not a legal rule:* payment date = ex-date + 30 calendar days, rolled forward to the next session. It is labelled in all documentation as "**modelling assumption: payment assumed 30 days after ex-date**", and every such dividend is tagged `payment_date_assumed`. It doesn't claim to reproduce the legal deadline.
  - The assumption changes only **when** cash becomes spendable; equity is unaffected. Given the 2–3 h/day schedule, the fallback is the expected implementation, and collecting real payment dates is Should-have (§9.2).
- Dividend taxation is ignored (gross dividends) and documented.

*Double-counting guard.* P&L comes **only** from `unadj` prices plus explicit corporate-action cash flows. The dividend-adjusted series is never used for P&L, so a dividend can't be counted twice (once in the price, once as cash).

*Integration test:* a buy-and-hold run through the ledger at 0× cost must match the `total_return_adj` return over the same period, within a small tolerance from timing differences and fractional rounding. A larger gap means dividends were counted twice or missed.

*Other corporate actions* (demergers such as Tata Motors, mergers, symbol changes): **not modelled automatically.** Module 1 lists every such event since 2015. Under the proposed scope (D30), affected stock-periods are **excluded by default**, and the list is presented at Milestone A. Hand-modelling a case needs explicit approval.

Buy-and-hold benchmarks go through the same engine and get identical treatment.

**6.2.5 Invariants** (checked after every event; a violation **raises an error**, it is never silently clamped):
- `cash ≥ 0`
- `shares ≥ 0` and an integer
- `dividend_receivable ≥ 0`, and never used in order sizing
- equity identity: `equity = cash + shares × unadj_close + dividend_receivable` on every session
- no position larger than what cash could buy
- `shares > 0` only when the target is 1 (apart from the one-session execution delay)

**6.2.6 Cash interest.** *[Proposal] D20.* Uninvested cash earns **0%**, as in a typical broker account. This is conservative and identical for every strategy. Sharpe and Sortino still subtract the risk-free rate (§6.3), so holding cash counts as underperformance, which is the standard interpretation.

**6.2.7 Returns.** Daily return = `equity_t / equity_{t−1} − 1`, taken from the ledger. This replaces the v0.2 return-attribution formulas: entry-day, holding and exit-day effects all come out of the mark-to-market automatically.

**6.2.8 Tests** (Phase 3 acceptance):
- Hand-computed two-trade example matches to the paisa.
- Cash never negative under randomized position series (property test).
- Costs at 0× reproduce the frictionless result.
- A 1:2 split mid-position leaves equity unchanged.
- Lookahead test: changing prices after *t* doesn't change decisions at or before *t*.

### 6.3 Risk-free rate (D15)

| Item | Specification |
|---|---|
| Primary source (confirmed by D31) | RBI **auction-wise** 91-day T-bill implicit yield at cut-off price, i.e. one observation per auction, not a monthly or averaged series |
| Official source | RBI — *Weekly Statistical Supplement*, Table 10 "Auctions of 91-day Government of India Treasury Bills" (implicit yield at cut-off price). The same series in RBI's Database on Indian Economy (DBIE) is checked as a cross-reference. Exact table/series ID and download date recorded in Phase 0 |
| Observation frequency | Weekly primary auctions (normally Wednesdays); occasional skipped weeks are documented |
| Published quantity | Implicit yield at the cut-off price, annualized by RBI. The exact RBI formula and day-count convention (expected to be about `(100 − P)/P × 365/91`) are **confirmed from RBI documentation in Phase 0, not assumed** |
| Calculation (primary) | `y_bar` = arithmetic mean of all weekly cut-off yields whose auction date falls inside the backtest evaluation window. Recorded in `config/risk_free.yaml` with the number of observations and the date range |
| Annualization convention | The platform uses **252 sessions per year** for all annualization (Sharpe, Sortino, volatility, risk-free conversion). Documented in methodology, with the average actual NSE sessions per year reported for reference |
| Daily conversion | `rf_daily = (1 + y_bar)^(1/252) − 1` (geometric, so compounding 252 daily rates reproduces `y_bar`) |
| Use | Excess returns `r_t − rf_daily` for Sharpe and Sortino; also the minimum acceptable return in Sortino |
| Configurability | `mode: period_average` (primary) or `mode: fixed` (user-supplied value) |
| [Proposal] robustness | `mode: time_varying` — each session uses the most recent auction yield on or before that date. Reported as a robustness check only |
| Limitation | The period average uses yields from the whole window, i.e. after the fact. This is acceptable because the risk-free rate is a benchmark for evaluation, not a trading input, and is documented |

### 6.4 News availability

| Headline timestamp | Effective decision session |
|---|---|
| Datetime ≤ 15:30 IST on a trading session | That session (decision at its close) |
| Datetime > 15:30 IST, or on a non-trading day | Next trading session |
| Date only (no time) | **Next trading session** (conservative) |
| UTC or unknown timezone | Converted to IST if the source documents its timezone; otherwise treated as date-only |

Each headline keeps both `published_at` and `effective_session`; tests assert that no headline contributes to a decision before its `effective_session`. (Table restored in v0.5.2.)

**Source-specific timestamp semantics (D31).** The rule above uses the most conservative timestamp each source offers:

| Source | Timestamp available | What it means | How it's used |
|---|---|---|---|
| GDELT 2.0 | `DATEADDED` (as reported in D31) | When GDELT **first observed** the article, in UTC. Not the publication time; the article may have been published earlier | Treated as the availability time: converted UTC → IST, then the table above applies. Using the *later* observation time can only delay information, never create lookahead. **To confirm in the feasibility test:** `DATEADDED` is the field name in GDELT's *Events* table; the GKG uses a `DATE` field, so which field is used must be checked against GDELT's documentation. **Verified 2026-11-11 (S1):** the GKG 2.1 field is `V2.1DATE`, the UTC time of the 15-minute update batch, identical for all rows of a file (codebook; 100% of sample rows); used as the availability time (`docs/data_sources.md` §8) |
| IIT Roorkee News Headline Collection | First and last **observed** occurrence | When the headline was first and last seen, not when it was published | First-observed time is the availability time. If only a date is available → next session |
| IN-FINews (2025) | Unverified | — | Not used until timestamp metadata is verified |

### 6.5 Regime classification (D16)

**Primary — trailing, unsmoothed.**
- Inputs: `R126` (126-session trailing return) and `MA200` (200-session SMA), both on `^NSEI` close, using only data up to and including session *t*.
- **Bull:** `R126 > +10%` and `close > MA200`.
- **Bear:** `R126 < −10%` and `close < MA200`.
- **Sideways:** all other cases.
- No smoothing. Every label can be computed in real time.
- Warm-up: index data fetched from 2014 so labels start on 2015-01-01.

**Robustness R1 — threshold sensitivity:** ±7.5% and ±12.5%, otherwise identical to the primary method.

**Robustness R2 — retrospective smoothing:** primary labels, then any run shorter than 20 sessions is merged into the preceding regime. **This uses later observations**: you only know a run was short after it has ended. It is labelled `smoothed_retro`, used only for slicing results (never as a strategy input), and always reported separately from the primary results.

**Reported for each variant:** sessions per regime, number of episodes, median episode length, and a timeline chart. Phase 0 computes these for the index only (no strategy results exist yet). If the primary labels produce very short, flickering episodes, I'll report that fact. **The primary method is not changed in response.**

### 6.6 Hypothesis evaluation criteria (D17) — draft for `preregistration.md`

#### 6.6.1 Common setup

- **Strategies and parameters fixed in advance:** MA 50/200; RSI(14) entry < 30, exit > 70; Bollinger(20, 2σ) entry at lower band, exit at middle band. Hybrid rule: enter only if the technical signal is long and the 5-session mean sentiment ≥ 0; force exit if it is ≤ −0.3. The mean is taken over the headlines that are actually available in the window.
  - **Sessions with no news in the window — decided: option (a) (D38, owner 2026-11-18).** The earlier draft ("no news counts as neutral") is **withdrawn** per the student's instruction: missing news is not neutral sentiment.
  - A replacement rule had to be approved before the preregistration commit; **option (a) was approved on 2026-11-18 (D38)**. Options considered:
    - **(a) Fall back to the technical signal, flagged.** With no sentiment available, the hybrid follows its technical parent, and the session is marked `sentiment_missing`. The share of hybrid decisions taken without sentiment is reported. H1/H2 eligibility already requires news coverage ≥ X%.
    - **(b) Stay flat.** No new entry without sentiment. This confounds the effect of sentiment with the effect of news coverage, so it is not recommended.
    - **(c) Evaluate covered sessions only.** Hybrid-vs-technical comparisons use only sessions where the hybrid had sentiment, which changes the H1/H2 sample definition.
  - **My recommendation is (a).** It changes no number by imputation, keeps the backtest continuous, and makes the missing information visible.
  - Exact rules are written in `config/strategies.yaml` before the preregistration commit. **D45 (2026-11-11)** records the four approved M2 semantics (M2-D1–M2-D4); **D50 (2026-11-13)** records the approved details P1–P5e and the Bollinger base rule. The strategy section of `strategies.yaml` follows from D45/D50; the screener rule is added at the S3 freeze; P6 is decided as D57 (2026-11-18).
- **Primary runs:** cost Schedule A at 1×, primary regime labels, ₹10 lakh capital, `rf` from §6.3.
- **Statistic:** annualized Sharpe of daily excess returns from one continuous backtest per (stock, strategy), sliced by regime label.
- **Eligibility of a (stock, regime) cell:** at least 60 sessions in that regime; for H1/H2 also news coverage ≥ X% of those sessions (X fixed from actual coverage statistics alone, before the preregistration commit — D49 E3; the original plan fixed it at the end of Phase 0). **Path B (owner decision 2026-11-18, E3):** X is not calculated for this submission, because the full GDELT extraction and full FinBERT scoring are not authorised; H1 and H2 are therefore "not evaluated (time)". This eligibility rule is unchanged and no X value is set.
- **Universe (D41):** all 50 snapshot-1 constituents by default. A stock is excluded only if the provider has no usable data for it, or it has < 252 valid sessions after the 200-session indicator warm-up (excluded corporate-action periods are not valid sessions). Later-listed stocks enter from their first valid session. A runtime reduction is allowed only on a measured runtime estimate, in the steps 50 → 40 → 30 → 20 (never below 20), taking the first N non-excluded stocks of the frozen order in `config/universe_order.yaml`. The same universe is used for every strategy and hypothesis, and any reduction is reported as a deviation with its reason, selected and excluded stocks, and runtime estimate. The full rule is copied into `preregistration.md`.
- **Evaluation start (D57):** one common start per stock for every strategy, the benchmark and every statistic: start(s) = the later of the first TradingCalendar session on or after 2015-01-01 and R(s), the session of the stock's 200th valid `signal_close` (M2 signal loader: verified rows on D35 sessions only; non-session and unverified rows excluded; no forward-fill). The first target is at the close of start(s), the first fill at the next open; the 15 / 20-close RSI and Bollinger warm-ups do not move it. D55 stocks start at their ex-date E. Result: 32 stocks 2015-01-01, 9 later, 7 at E; ADANIENT D41-ineligible. Copied into `preregistration.md`.
- **Corporate-action exclusion windows (D43):** for each verified demerger or rights issue (and TRENT 2026-01-01), the engine forces the target to 0 at close E−2 (sale at open E−1). The strategy's own target at close E−1 may fill at open E, and the stock-level return on E is excluded. Equity always comes from actual fills, cash, shares and costs. The rule applies identically to all strategies and to the benchmark, which is labelled "buy-and-hold with mandatory corporate-action exclusion windows". Forced exits, re-entry costs and missed exposure are reported. Unverified stock-periods are excluded entirely, including from indicator warm-up. Copied into `preregistration.md`.
- **Minimum sample:** if fewer than 10 stocks are eligible for a test, that test's outcome is **inconclusive**, and no p-value interpretation is made. The number of eligible stocks is reported separately for every hypothesis and test (D41).
- **Inference — both conditions are required for any directional claim** (superiority, contradiction or non-superiority). If only one condition holds, the comparison is **inconclusive**:
  1. **Stock-level paired test:** one-sided Wilcoxon signed-rank across eligible stocks on the per-stock Sharpe differences, Holm-corrected across the 3 technical-strategy comparisons within each hypothesis (family-wise α = 0.05).
     - *Implementation decisions (owner-approved 2026-11-18; `atrp.analytics.wilcoxon`):* `scipy.stats.wilcoxon` (SciPy 1.17.1, direct dependency); `zero_method="pratt"`, a difference is zero only if exactly 0.0, and zero-difference stocks count toward the 10-stock minimum; average ranks for tied |d|; p-value by seeded sign-flip permutation (`PermutationMethod`, 99,999 resamples; all 2^n sign patterns when 2^n ≤ 99,999), never `auto`/`exact`/asymptotic; no continuity correction. Directions: H1 supported `greater` / contradicted `less` on Δ; H2 supported `less` / contradicted `greater` on D. The experiment permutation seed is **not yet selected**.
     - *Edge cases (owner-approved 2026-11-18, v0.5.27):* if every eligible difference is exactly 0.0, the result keeps status `all_differences_zero` with p = 1.0 (absence of directional evidence — not support, contradiction or equivalence). A Holm family always keeps its 3 planned comparisons: a comparison without a p-value (e.g. inconclusive sample) enters the adjustment with the placeholder 1.0 only, while its own result keeps its status and missing raw p-value; it is never dropped and the remaining comparisons are never adjusted as a smaller family.
  2. **Dependence-robust confidence bound:** the stationary date-block bootstrap of §6.6.7, giving a one-sided bound for the cross-stock mean Sharpe difference at the Bonferroni-adjusted level 1 − 0.05/3.

#### 6.6.2 Outcome categories

Applied consistently to H1–H3, replacing v0.2's "rejected if median ≤ 0", which repeated the same error as H3:

| Outcome | Meaning |
|---|---|
| Supported | The pre-defined evidence condition for the hypothesis is met |
| Supported (qualified) | Met only partially, in a pre-specified way described below |
| Contradicted | Statistically significant evidence in the opposite direction |
| Inconclusive | None of the above, or minimum sample not met. **Absence of significance is reported as inconclusive, never as support** |

#### 6.6.3 H1 — hybrid beats technical in trending markets

- `Δ_{s,k} = Sharpe(hybrid_k) − Sharpe(k)` for stock *s*, strategy *k*, computed on trending sessions (bull ∪ bear).
- **Supported:** for ≥ 2 of 3 strategies, Holm-adjusted Wilcoxon p < 0.05 (Δ > 0) **and** the bootstrap CI lower bound > 0.
- **Contradicted:** for ≥ 2 of 3 strategies, the same two conditions hold in the opposite direction (Δ < 0).
- **Supported (qualified):** the conditions hold for exactly 1 strategy and no strategy is contradicted.
- **Otherwise:** inconclusive.
- Bull and bear are also reported separately, descriptively.

#### 6.6.4 H2 — the sentiment advantage is smaller in sideways markets

- `D_{s,k} = Δ_{s,k}(sideways) − Δ_{s,k}(trending)`, where Δ is as in H1, per stock.
- **Supported:** for ≥ 2 of 3 strategies, Holm-adjusted Wilcoxon p < 0.05 (D < 0) **and** the bootstrap CI upper bound < 0.
- **Contradicted:** significant evidence of D > 0 for ≥ 2 of 3 strategies.
- **Otherwise:** inconclusive.
- **Interpretation rule (pre-stated):** if H1 is not supported, an H2 "supported" result is reported as "the hybrid–technical gap is smaller in sideways regimes". It is not described as a shrinking *advantage*, because no advantage was established.

#### 6.6.5 H3 — LSTM does not consistently outperform simple technical rules (revised)

- Evaluated only on the LSTM's walk-forward out-of-sample sessions. The rules are evaluated on the **same sessions** with the same engine and costs.
- `Δ_{s,k} = Sharpe(LSTM) − Sharpe(rule_k)`.
- **Non-superiority margin D22 (provisionally approved, frozen):** δ = **0.20** annualized Sharpe.
  - Justification: at the 15–25% annualized volatility typical of a long/flat single-stock strategy, 0.20 Sharpe corresponds to about 3–5% excess return per year. A difference smaller than that would be practically negligible after the uncertainty in real trading. So "LSTM outperforms by less than δ" is a meaningful sense of "does not outperform".
  - δ is fixed before any LSTM result exists.
- **Non-superiority** is positive evidence that any LSTM advantage is smaller than δ. It is **not** the same as "p ≥ 0.05". The exact per-rule verdicts and the H3 outcome table are defined in §6.6.5a.
- **Classification metrics** (accuracy, balanced accuracy, ROC-AUC vs a majority-class baseline) are reported separately and are not part of the H3 decision.

#### 6.6.5a H3 aggregation rule (the only H3 decision rule)

**Step 1 — per stock, per rule.** For each eligible stock *s* and rule *k* ∈ {MA, RSI, BB}: `Δ_{s,k} = Sharpe(LSTM) − Sharpe(rule_k)`, computed on the LSTM's pooled out-of-sample sessions (all regimes together). A stock is eligible if it has ≥ 250 out-of-sample sessions and the LSTM produced predictions for it. Regime-specific `Δ_{s,k,r}` is computed for the consistency check only.

**Step 2 — per rule verdict.** Each of the 3 comparisons gets exactly one verdict:

| Verdict for rule *k* | Condition W — Wilcoxon signed-rank across stocks, Holm over 3 (estimand: **pseudo-median** θ_k) | Condition B — stationary date-block bootstrap (estimand: **cross-stock mean** μ_k), one-sided level 1 − 0.05/3 |
|---|---|---|
| **LSTM superior** | H0: θ_k ≤ 0 rejected (p_Holm < 0.05) | lower bound of μ_k > 0 |
| **Non-superior** (LSTM advantage < δ) | H0: θ_k ≥ δ rejected, tested on `Δ − δ` (p_Holm < 0.05) | upper bound of μ_k < δ |
| **Inconclusive** | W and B do not both hold for the same verdict | |

**Two conditions, two different estimands — both required.**
- **Condition W** is about the **typical stock**. The one-sample Wilcoxon signed-rank test on the per-stock differences `Δ_{s,k}` is a test of their **pseudo-median** θ_k (the Hodges–Lehmann location: the median of all pairwise averages of differences). This equals the median when the distribution of Δ across stocks is symmetric. It treats stocks as independent units and ignores how strongly stocks move together.
- **Condition B** is about the **average effect**. The bootstrap bound is for μ_k, the **mean** of `Δ_{s,k}` across eligible stocks. Its uncertainty comes from resampling dates jointly, which accounts for serial dependence and cross-stock correlation.
- With heterogeneous or skewed stock-level effects, θ_k and μ_k can differ. A few stocks with large Δ can move the mean but not the pseudo-median, and vice versa. Requiring both means a verdict holds for the typical stock **and** for the average, and is robust to cross-sectional dependence. If they disagree, the verdict is **inconclusive**, and the report shows both estimates side by side.
- The two tests are one-sided in opposite directions, so a rule can't receive both "superior" and "non-superior".

**Step 3 — regime pattern** (descriptive; only for rules with an "LSTM superior" verdict). A rule is labelled **"positive point estimates across sufficiently sampled regimes"** if the cross-stock mean `Δ_{s,k,r}` > 0 in every regime with ≥ 10 eligible stocks.
- These are **point estimates only**. No regime-level test is run, and none is implied. The wording must never say or suggest that superiority is statistically established within each regime.
- Regimes with fewer than 10 eligible stocks are listed as "insufficiently sampled" and excluded from this check.

**Step 4 — H3 outcome:**

| H3 outcome | Rule |
|---|---|
| **Pre-declared inconclusive (power)** | The power simulation (§6.6.7) fails the pre-registered sufficiency rule: the **lower** limit of the 95% Monte Carlo interval for the power to reach "non-superior" (W and B jointly) under the null scenario is below 0.80. Decided and committed **before** any LSTM result exists. The observed statistics are still reported, but descriptively only |
| **Inconclusive (sample)** | Fewer than 10 eligible stocks |
| **Supported** | ≥ 2 rules non-superior **and** 0 rules LSTM-superior |
| **Contradicted** — reported as "overall LSTM superiority with positive point estimates across sufficiently sampled regimes" | ≥ 2 rules LSTM-superior **and** each of those has positive point estimates in every sufficiently sampled regime (Step 3) |
| **Supported (qualified)** — reported as "overall LSTM superiority against some rules, without positive point estimates in every sufficiently sampled regime" | ≥ 1 rule LSTM-superior, and the Contradicted condition is not met |
| **Inconclusive** | All other cases |
| **Not evaluated (time)** | The LSTM feasibility gate (§9.5) was not passed, or walk-forward training/validation didn't complete. **No H3 statistics are computed or reported as an H3 result** |

δ = 0.20, the power sufficiency rule, the eligibility rules and this table are all committed in `preregistration.md` before training the final LSTM.

#### 6.6.6 Assumptions and limitations (go into `preregistration.md` and the report)

1. Wilcoxon assumes independent pairs, but stocks share a common market factor and are cross-sectionally correlated, so its p-values are likely too optimistic. That's why a directional claim also requires the date-block bootstrap, which keeps that correlation.
2. The Wilcoxon signed-rank test targets the **pseudo-median** of the per-stock differences, which equals the median only under symmetry. The bootstrap targets the **cross-stock mean**. They are different estimands. Both are required for a verdict, and both estimates are always reported.
3. The block bootstrap assumes rough stationarity within the sample and depends on block length (20 sessions, pre-set). A 10- and 40-session check is reported as sensitivity.
4. Sharpe estimates from 60+ sessions are noisy. **Standard error (owner-approved clarification, 2026-11-18):** SE ≈ √((1 + SR²/(2P))/T_years), where SR is the **annualized** Sharpe, P = `sessions_per_year` from `config/risk_free.yaml` (252), N = number of valid daily return observations and T_years = N/P. This is the daily-frequency approximation √((1 + SR_daily²/2)/N) expressed in annual units (SR_daily = SR/√P, SE scaled by √P). The earlier wording "√((1 + SR²/2)/T_years)" did not state the frequency of SR; read with the annualized SR it overstated the SE. Per-stock Sharpes are reported with this standard error.
5. Regime-sliced Sharpe uses non-contiguous sessions. Volatility clustering and the transitions between regimes are not modelled.
6. Holm controls family-wise error within each hypothesis (3 tests), not across H1–H3 together. That is documented as a deliberate choice.
7. Long/flat strategies can't profit in bear regimes. "Outperformance" there means losing less.
8. Survivorship bias (D2) may inflate all strategies, including buy-and-hold. It affects the levels more than the paired differences, and is documented.
9. Robustness runs (R1, R2, cost sensitivity, Schedule B, time-varying `rf`) are descriptive. They never change a primary outcome.

#### 6.6.7 Bootstrap and power simulation (D24)

**Method: stationary bootstrap** (Politis & Romano, 1994), chosen over the moving-block bootstrap.
- Block lengths are random (geometric) with mean L = 20 sessions. This makes the resampled series stationary and less sensitive to the exact block length than fixed blocks.
- L = 10 and L = 40 are reported as sensitivity.

**Identical blocks across stocks.**
- Each replicate draws **one** sequence of session indices from the common trading calendar for the hypothesis's evaluation window.
- That **same index sequence** is applied to every stock and to both strategies being compared. This preserves cross-sectional correlation and the pairing.
- Regime labels travel with the sampled dates. A resampled session keeps its original primary regime label, so regime-sliced statistics are computed inside each replicate.

**Incomplete blocks.**
- Indices wrap circularly: a block starting near the end continues at the beginning. Every block is therefore complete, and edge sessions aren't under-sampled.
- Each replicate is truncated to exactly T sessions (the original length), so only the final block is cut short.

**Missing observations.**
- All series are aligned to the common NSE session calendar.
- A stock's sessions with no valid return (before listing, suspension, excluded corporate-action period) are `NaN` and stay `NaN` when resampled. They are never filled with zero or forward-filled.
- A stock's Sharpe in a replicate is computed from its non-`NaN` resampled sessions within the relevant regime.
- Eligibility is decided **once** on the original sample, and the eligible set is fixed across replicates.
- If an eligible stock has fewer than 20 valid sessions in the relevant regime within a replicate, it's dropped from **that** replicate's mean. The number of affected replicates is reported, and if it exceeds 1%, that's flagged as a limitation.

**Statistic, confidence bounds, multiplicity.**
- Replicate statistic: the mean across eligible stocks of `Sharpe_A − Sharpe_B` (excess returns, 252-session annualization).
- B = 10,000 replicates, fixed seed recorded in the manifest.
- Bounds: **percentile** method; one-sided at level 1 − α/m with α = 0.05 and m = 3 (Bonferroni across the 3 technical-strategy comparisons in each hypothesis).
- Holm is applied to the Wilcoxon p-values. For bounds, Bonferroni is used because Holm has no simple confidence-interval counterpart; it is slightly more conservative.
- Multiplicity is controlled **within** each hypothesis (family of 3), not across H1–H3. Robustness analyses are descriptive and not corrected.
- Percentile intervals can under-cover with small or skewed samples; documented as a limitation.
- *Implementation decisions (owner-approved 2026-11-18, S6-B1–S6-B12; `atrp.analytics.bootstrap_bounds`, v0.5.28):* single regime set only (e.g. trending = bull ∪ bear); the H2 combined statistic D is not defined at replicate level (S6-B9). One index row per replicate is applied unchanged to both strategies' returns, their share positions at close t−1 and t, and the labels; one index matrix per L is shared by all comparisons of a run, and L = 10 / 20 / 40 are separate draws (S6-B10). Per eligible stock, observations = sampled positions in the relevant regime set where **both** strategies have a valid return (common mask, S6-B4); repeated positions count separately (S6-B3). A stock is dropped from a replicate if it has < 20 such observations or either Sharpe is undefined under the unchanged T1 rules (`metrics.sharpe`; `flat_cell` from the carried share positions, `zero_std`), with stock and reason recorded (S6-B5, S6-B8). T_b = mean of Sharpe_A − Sharpe_B over the usable stocks; NaN if none (S6-B6). A replicate is affected if ≥ 1 eligible stock is dropped; affected fraction = affected / B per comparison; strictly > 1 % → flagged as a limitation, never by itself inconclusive (S6-B1, S6-B2). Bounds: `numpy.quantile(…, method="linear")` (type 7) at p = 0.05/3 (lower) and 1 − 0.05/3 (upper) (S6-B7); if any replicate is NaN the bounds are invalid (`replicate_without_usable_stocks`), NaN is never dropped or imputed (S6-B6). The original-sample point estimate uses the same rules. 20, 1 %, α = 0.05, m = 3 and `linear` are module constants; L, B and seed are required arguments (S6-B12). Synthetic-test scope only under Path B (S6-B11); no experiment seed selected.

**Power simulation** (**only if the LSTM gate passes** (§9.5); **synthetic data only**; it must not see any strategy or LSTM result).
- *Generating model.* A one-factor panel: `r_{s,t} = β_s m_t + e_{s,t}`.
  - Market factor `m_t`: AR(1) with GARCH(1,1)-type volatility clustering, giving serial dependence.
  - Idiosyncratic terms: AR(1), with fat tails (Student-t, ν ≈ 5).
  - Cross-sectional dependence comes from the common factor. The average pairwise correlation is matched to the empirical Nifty 50 correlation.
  - Calibration uses **raw stock and index returns only** (no strategy output).
- *Strategy pairs.* Two long/flat strategies are simulated as Markov on/off exposure processes (exposure ~50–60%) applied to the same stock paths. Their correlation is set to a plausible range (0.3–0.7) and also varied as sensitivity.
- *Stock-level effects, mean vs median calibrated separately.* Each stock *s* gets a true Sharpe difference `Δ*_s`, injected as a small drift difference between the two strategies. The `Δ*_s` are drawn from a distribution with a controlled **mean** μ* and **pseudo-median** θ*:
  - **symmetric** (normal): μ* = θ*;
  - **right-skewed** (shifted log-normal): μ* > θ*;
  - **left-skewed**: μ* < θ*.

  The realised μ* and θ* of each design are computed from the drawn values and reported, so it's clear which estimand each scenario pins down.
- *Scenarios (each run for the three shapes):*
  - **Null, no difference:** μ* = θ* = 0, or the skewed pair closest to 0 → power to declare non-superiority.
  - **At the margin:** μ* = δ (and separately θ* = δ) → false non-superiority rate, which should be ≤ ~5%.
  - **Clear superiority:** μ* = θ* = 0.4 → power to declare superiority.
- *Reported separately for each scenario:* the rejection rate of **Condition W alone**, **Condition B alone**, and **W and B jointly** (the actual decision rule). This shows which estimand limits power.
- *Dimensions:* the planned number of stocks and out-of-sample sessions from the LSTM fold design.
- *Number of simulated datasets — 200 is not enough.*
  - With N datasets, the Monte Carlo standard error of a power estimate p̂ is √(p̂(1 − p̂)/N).
  - At p̂ = 0.80 and N = 200: SE ≈ 0.028, so the 95% interval is about ±0.055 (0.745–0.855). That interval spans the 0.80 threshold, so the sufficiency decision could flip from simulation noise alone.
  - **N = 1,000** gives SE ≈ 0.013 (±0.025), which is enough to separate, say, 0.85 from 0.80.
  - Plan: N = 1,000 datasets for the null scenario (the one that decides sufficiency) and ≥ 500 for the others.
  - Inner bootstrap B = 499 per dataset. The Monte Carlo error this inner resampling adds to each bound is documented; a sensitivity check with B = 999 on a 100-dataset subset is reported.
  - If CPU time is still prohibitive, use the "warp-speed" method (Giacomini, Politis & White, 2013; one bootstrap resample per simulated dataset) for the bootstrap part, documented as an approximation.
- *Reporting:* every power figure is reported as **p̂ ± 1.96·SE**, with N and B stated. The calibration inputs (factor correlation, volatility, exposure, strategy correlation) and their sensitivity ranges are also reported, because power depends on them; the Monte Carlo interval doesn't capture that model uncertainty.
- *Sufficiency rule (pre-registered):* H3 is evaluated only if the **lower 95% Monte Carlo limit** of the joint (W and B) non-superiority power under the symmetric null scenario is ≥ 0.80. Otherwise H3 is pre-declared inconclusive (power) (§6.6.5a). Results for the skewed scenarios are reported as robustness.
- *When:* only if the LSTM feasibility gate (§9.5) passes. The simulation then runs unattended before LSTM training, and its result is committed to `preregistration.md` before any LSTM output exists.

**Freeze rule:** `preregistration.md` is committed before the first experiment runs. Any later change is a dated amendment with a reason, and the original-criteria outcome is always reported next to the amended one.

---

## 7. Phase 0, Module 1 and methodology-freeze checklists (v0.5.2; days refer to §9.3)

Terminology: **Phase 0** = environment and skeleton (Day 1). **Module 1** = data layer, including D32 (Days 2–5). **Methodology freeze** = Day 6, closing with Milestone A. The preregistration is to be committed in S8 (Thu 19 Nov 2026; carried from S6 under the owner's S6 carry-over decision of 2026-11-18 and §9.6; not yet committed; original plan: S6, Wed 18 Nov under D49; originally Day 9).

**Phase 0 — environment and skeleton (Day 1; needs the student's explicit go-ahead)**
- [ ] §4 setup steps run in PowerShell; actual output captured.
- [ ] Stages **A, B, E** smoke tests on Windows (§5). Stages C–D are **not** run.
- [ ] `requirements.txt`, lock file, `docs/environment.md` (incl. `sqlite3.sqlite_version`).
- [ ] Folder structure (§2), `pyproject.toml`, `.gitignore`, `.gitattributes`, `.env.example`, `docs/report_evidence/`.
- [ ] Config loader + meaningful unit tests passing in PowerShell; first commit.

**Module 1 — data layer (Days 2–5)**
- [ ] SQLite schema v1 including the D33 append-only triggers (approved), `init_db`, tests DB-01–DB-16 (D34 deferred, so no DB-17–18).
- [ ] Instruments and constituent snapshot: loader, validation (exactly 50), provenance.
- [ ] yfinance provider, investigation of the installed version's adjustment behaviour, Parquet cache, download provenance; full download (unattended).
- [ ] Reconstructed-unadjusted series, corporate-action table, calendar (D35), validation report and anomalies recorded in SQLite.
- [ ] News: source chosen (with D31 shortlist), ingestion, entity mapping, `effective_session` alignment, provenance (D34 or manifests).

**Methodology freeze (Day 6 → Milestone A)**
- [ ] Schedule A rates checked and labelled (`primary_verified` / `secondary_only`) → `config/costs/standardized.yaml`, `docs/cost_sources.md`. Schedule B: Should-have only.
- [ ] RBI 91-day T-bill series downloaded; formula and day-count confirmed from RBI documentation; `y_bar` → `config/risk_free.yaml`.
- [ ] **Primary** regime distribution (index only) → `config/regimes.yaml`. R1/R2 distributions: Should-have.
- [ ] News coverage threshold X fixed from coverage statistics only. **D49 E3 (2026-11-14): deferred** — Milestone A may be approved with X explicitly deferred; X is fixed from actual coverage statistics in S6, before the preregistration commit, never invented or estimated from incomplete coverage; if the full extraction is unavailable, the affected sentiment hypotheses are "not evaluated (time)".
- [ ] `config/strategies.yaml` written.

**Not in these checklists:** the H3 power simulation (only if the LSTM gate passes) and the preregistration commit (carried from S6 to S8, Thu 19 Nov 2026, under the owner's S6 carry-over decision of 2026-11-18 and §9.6; still future work; original plan: S6, Wed 18 Nov under D49; originally Day 9).

**Acceptance:** every item completed with real Windows output; tests pass in PowerShell; reports built from actual downloads; no strategy results exist before Milestone A. **Deliverable:** Milestone A summary → student approval (D27). **D49 E3 / D51 note (2026-11-14):** "every item completed" applies to all items except X, which is explicitly deferred; the F3 items are accepted as open limitations (not completed) with M3 restrictions; the M5 screener (accepted 2026-11-14, D52) shows current target positions only — no backtest or performance result exists. **Milestone A approved by the student 2026-11-14** on this basis (X deferred; F3 items open, not resolved). Checkboxes in this section are not maintained; status is in PROJECT_STATUS.md.

---

## 8. Data availability validation plan

(Restored and condensed in v0.5.2.)

**Prices (yfinance):** for each of the 50 `.NS` tickers and `^NSEI` (from 2014-01-01):

| Check | Flag |
|---|---|
| History depth | starts after 2015-01-01 |
| Completeness vs. calendar (D35) | expected sessions missing |
| Extra rows | data on a non-trading day |
| OHLC sanity | low ≤ open, close ≤ high; prices > 0; no NaN |
| Volume | NaN, negative or zero |
| Duplicates | repeated session dates |
| Jumps | \|adjusted return\| > 20% not explained by a corporate action |
| Adjustments | unexplained change in the reconstructed-unadjusted / split-adjusted ratio |
| Symbol history | renamed, merged or demerged constituents (e.g. HDFC 2023, Tata Motors demerger) |

Every flag is recorded as an anomaly (`docs/database_design.md`); nothing is silently deleted or filled.

**Corporate actions:** list every split, bonus, demerger and symbol change since 2015 per constituent. Check yfinance split ratios against NSE announcements for at least 5 events (Should-have if time is short).

**News (free sources only, D3):** each candidate is scored on licence, date range, headlines per stock per year after entity mapping, % of sessions covered, % of headlines with a time of day, documented timezone, coverage per regime, and quality (duplicates, irrelevant matches on a 100-headline manual sample). The D31 candidates and the GDELT feasibility test are in §8.1.

**Risk-free data:** completeness of weekly auctions over the window; missing weeks documented.

**Provenance:** price downloads in `download` (D32). News datasets and RBI files in **JSON manifests** in `data/manifests/` (D34 deferred; see §8.2).

### 8.1 D31 research findings — news, costs, risk-free (student research, recorded 2026-11-10)

These findings come from the student's research. I haven't independently verified the dataset descriptions or licences. Everything marked *to verify* is checked in Module 1 before the data is used. **No claim of complete 2015–2026 stock-level news coverage is made until coverage has been measured.**

| Candidate | Role | Coverage (as reported) | Licence / terms | Timestamp | Caveats and open questions |
|---|---|---|---|---|---|
| **GDELT 2.0** | **Primary historical candidate** | February 2015 onward | GDELT's open-use terms — *to verify and record the exact terms text* | `DATEADDED` / observation time, conservative (§6.4) | (1) India / Nifty 50 constituent coverage is unmeasured. (2) **Headline text:** FinBERT needs text. The GKG mainly provides URLs, themes, entities and GDELT's own tone score, and **GDELT tone is not FinBERT sentiment**. Whether page titles are available for the whole period must be confirmed; if not, an alternative text source is needed. (3) Field naming: `DATEADDED` (Events) vs `DATE` (GKG) — to confirm. (4) **No full GKG archive download** before a filtered feasibility test |
| **IIT Roorkee News Headline Collection** | Supplementary, 2015–2016 | 2015–2016 | **CC-BY 2.5 IN** (attribution required) | First / last **observed** occurrence, not publication time | Not exclusively financial, so entity-mapping precision must be measured; observed-time semantics (§6.4) |
| **IN-FINews (2025)** | Supplementary **only after verification** | *to verify* | **Unverified** | **Unverified** | Not used until licence and timestamp metadata are verified |

**GDELT feasibility test** (Module 1, Day 5, before any bulk download):
1. Pick **3 sample days** spread across the period, e.g. one in 2015, one in 2020 and one in 2025.
2. Fetch only those days' files and filter to India-related records and to mentions of the 50 constituents' names and aliases (`config/news.yaml`).
3. Measure:
   - matched records per day;
   - the share with usable headline or title text;
   - timestamp field semantics;
   - entity-matching precision on a manual sample of 50 matches;
   - file size and processing time per day.
4. Extrapolate download size and time for the full period. **Decide go/no-go before any full download.**

Results go into `docs/data_sources.md` and are presented at Milestone A.

**S1 results (2026-11-11; details and sources in `docs/data_sources.md` §8).** Feasibility test run on 2015-07-15, 2020-07-15 and 2025-07-15 (all 288 files). Page titles exist only from **2019-09-22** (0% titled in the 2015 sample); the raw-file route for the full period (≈ 3.86 TB) is **NO-GO** (student decision). For BigQuery, Claude's sample-file estimate is 0.29–0.39 TB for 2019-09-22..2026-11-09, and 0.33 TB was reported in the session as a console dry-run figure; **its provenance is unverified, and no BigQuery dry run, API call, OAuth authentication or query has been verified (D48, corrected 2026-11-11)**. No free source was found for 2017-01..2019-09-21. The final source decision and approvals A3–A6 are pending; coverage adequacy and entity precision are not yet measured. No methodology, eligibility or preregistration text is changed by these results.

**Costs:** official NSE sources for the NSE transaction charge, STT, stamp duty and SEBI fee; Zerodha only for delivery brokerage and the DP charge (§6.1).

**Risk-free rate:** RBI auction-wise 91-day T-bill implicit yield (§6.3).

**Missing news:** sessions without news are **not** treated as neutral sentiment; the handling rule is D38 (§6.6.1).

### 8.2 JSON manifests for news and RBI provenance (D34 deferred — no schema change)

One manifest per acquired dataset: `data/manifests/<dataset_id>.json`. Manifests are written by code at acquisition time, are append-only by convention (a refresh writes a new manifest with a new `dataset_id`), and are validated by a small hand-written check, with no new dependency. Fields:

| Field | Content |
|---|---|
| `dataset_id` | Unique ID, e.g. `gdelt_feasibility_2026-11-15` |
| `source_name`, `kind` | e.g. "GDELT 2.0", `news` / `risk_free` |
| `retrieval_urls` | Exact URLs or queries used |
| `retrieved_at` | ISO timestamp with `+05:30` |
| `licence_terms`, `licence_verified` | Terms text or link; `true`/`false` |
| `timestamp_semantics` | e.g. "first observed by GDELT, UTC; not publication time" |
| `filters` | Date range, country filter, entity list hash (`config/news.yaml`) |
| `files` | List of `{path, sha256, rows}` |
| `coverage_start`, `coverage_end` | Dates actually present in the data |
| `limitations` | Free text, e.g. "not exclusively financial" |

**Evaluation criteria for manifests vs D34:** if manifests prove awkward in Module 1 (e.g. provenance needs to be joined with prices in SQL), D34 can be re-proposed. It needs explicit approval either way.

---

## 9. Deadline-aware execution plan (2–3 focused hours/day; hard deadline 25 Nov 2026)

### 9.1 Budget and principles

**Time budget.**

| Period | Days | Hours (at 2–3 h/day) | Planning basis |
|---|---|---|---|
| Development, 11–23 Nov | 13 | 26–39 h | **2.5 h per day = one "session"**; 13 sessions ≈ 32.5 h |
| Reserved, 24–25 Nov | 2 | 4–6 h | testing, documentation, presentation, demo, submission |
| **Total** | 15 | **30–45 h** | |

**Principles.**
1. **The plan assumes 2.5 h/day and never relies on longer days.** A day that runs to 3 h banks the extra time as slack. A day that runs short or is missed triggers the slip protocol (§9.6), not catch-up hours.
2. **Working end-to-end first, completeness second.** Data → strategies → backtest → analytics → sentiment → GenAI → dashboard must all work at a basic level before any Should-have work starts.
3. **Research integrity is not scaled down. Scope is.** Anything that doesn't fit is reported as "not evaluated (time)" or listed as future work — never approximated quietly, never fabricated, never evaluated under loosened criteria.
4. **GenAI is core.** Three protected sessions (Days 10–12), including the Research Assistant and Reports pages. The LLM provider should be chosen by Day 9 (S6, Wed 18 Nov under D49, §9.3.4); if it isn't, GenAI is built and accepted against the mock (§9.4).
5. **Your 2.5 h is the bottleneck, so:**
   - Claude Code writes code and tests; your session time goes on reviewing, running, checking outputs and approving.
   - Long jobs (downloads, FinBERT scoring, bootstrap runs, LSTM training, power simulation) are started at the end of a session and run **unattended** on your PC, so they don't consume focused hours. *This assumes you can leave the PC running.* If not, tell me, because FinBERT scoring and any LSTM work then need re-planning.
   - Milestone reviews (D27) are short, built into the day's session, and use a one-page summary I prepare.
6. **Windows 11 / VS Code / Claude Code / PowerShell only.**

### 9.2 Scope tiers

**Must-have — minimum working, end-to-end prototype**

| Module | Must-have deliverable | Simplified vs v0.4 |
|---|---|---|
| M1 Data | **SQLite metadata store (D32): schema v1 incl. D33 append-only triggers (approved; D34 deferred), initializer, DB tests DB-01–DB-16;** instruments and constituent snapshot; yfinance OHLCV for 50 stocks + `^NSEI` (2014→), Parquet cache, download provenance; split-adjusted / reconstructed-unadjusted series, split and dividend event table; trading calendar from the source chosen in D35 (independent of `^NSEI`); validation report with anomalies in SQLite; **one** historical free news source with entity mapping, availability alignment and provenance | Holiday-list cross-check beyond D35, NSE bhavcopy check and live news → Should-have. Demerger/merger stock-periods **excluded** by default (documented) instead of hand-modelled |
| M2 Strategies | MA, RSI, Bollinger with pre-declared parameters | — |
| M3 Backtester | Ledger (cash, integer shares, dividend receivable), cost-aware sizing, next-open fills, **Schedule A** (Zerodha reference), 0×/1×/2× scaling, splits and dividends per §6.2.4 with the **30-day modelling assumption**, invariant, lookahead and total-return tests | Schedule B and collection of real payment dates → Should-have |
| M4 Analytics | Sharpe, Sortino, max drawdown, win rate, CAGR, exposure, trade count; primary trailing regimes; Wilcoxon + stationary bootstrap; baseline regime table (Schedule A at 0/1/2×). **Owner decision 2026-11-19 (v0.5.33):** the baseline regime table is produced at Schedule A 1× only; the 0× and 2× tables are **not run** in this submission (§6.1 note; preregistration §8.4) | Threshold sensitivity, retrospective smoothing, block-length sensitivity, time-varying rf → Should-have |
| M5 Screener | Current signals and indicators for 50 stocks, ranked by one documented rule (rule to be fixed in `config/strategies.yaml` on Day 6); shown as a table on the Overview page (D37) | Separate screener page → part of Overview (if D37 approved) |
| M6 Sentiment | FinBERT batch scoring (titles), daily aggregation, hybrid strategy, **H1/H2 under the pre-registered rules** (may be "inconclusive (sample)" if coverage is thin) | Hybrid sensitivity grid → Deferred |
| M7 LSTM | **Module defined in the architecture; implementation and H3 conditional on the feasibility gate (§9.5).** If the gate fails: H3 = "not evaluated (time)" and the dashboard says so | Moved from Must-have to Should-have (conditional) |
| M8 GenAI assistant | `LLMClient` + `MockLLMClient` + one real-provider adapter **if D29 is resolved**; single tool-calling agent; **4 tools if D36 is approved** (backtest summary, strategy comparison incl. H1/H2 outcomes, regime analysis, sentiment), otherwise 8; grounded, cited answers; numerical and citation consistency checker with its full test suite (§9.4); **10-question** evaluation set. **D36 confirmed 2026-11-19 with the Path B scope** (4 tools; sentiment "not available (Path B)"; strategy comparison serves D59 baseline results, H1–H3 "not evaluated (time)"; §0 D36) | Evaluation reduced from ~20 to 10 questions; tool set reduced (D36) |
| M9 Dashboard + reports | **5 core pages if D37 is approved:** Overview (incl. M5 screener table); Stock & Backtest; Strategy & Regime Comparison (incl. sentiment, H1/H2 outcomes, LSTM status); **Research Assistant** (chat + tool trace + checker badge); **Reports** (LLM research report from real results). Mock mode for offline demo. The Research Assistant and Reports pages are built inside the protected GenAI sessions. **D37 confirmed 2026-11-19 with the Path B scope** (Comparison page: D59 descriptive baseline results; sentiment "not available (Path B)"; H1–H3 incl. LSTM status "not evaluated (time)"; §0 D37) | Functional layout only; separate Sentiment and LSTM pages merged into Comparison (D37) |
| Integrity and docs | `preregistration.md` committed before experiments; run manifests; Windows test record; README, methodology, results, limitations | — |

**Should-have — only from banked slack, in this priority order**
1. **M7 LSTM + power simulation + H3** — only through the feasibility gate (§9.5), which in practice requires finishing three sessions early; expected outcome: H3 = "not evaluated (time)".
2. Regime threshold sensitivity (±7.5% / ±12.5%) — cheap: re-slices existing backtests.
3. Cost Schedule B (historical with Schedule A substitutions) + coverage report.
4. Real dividend payment dates from NSE announcements.
5. Bootstrap block-length sensitivity (L = 10, 40); time-varying T-bill robustness (D25).
6. Retrospective smoothing robustness (R2).
7. Live news source for the assistant (otherwise cached news, labelled with its date).
8. NSE bhavcopy validation of unadjusted prices; full holiday-list cross-check.
9. Agent evaluation extended to ~20 questions.
10. GenAI tools beyond the initial four (market data, signals, screener), if D36 is approved.

**Deferred — documented as future work in the report**
- Point-in-time Nifty 50 constituents (survivorship correction); D2's "investigate" step also moves here.
- Multi-agent orchestration; long-term conversation memory.
- External deployment / hosting.
- Hand-modelled demergers and mergers (excluded periods are listed instead).
- Pre-declared hybrid-rule sensitivity grid.
- PPT future-scope items (paper-trading bot, portfolio tracker) — outside the nine modules.

### 9.3 Workload and day-by-day schedule (revised v0.5.2)

#### 9.3.1 Workload re-estimate (v0.5.2)

Hours are the **student's focused time** (Claude Code writes the code and tests; the student reviews, runs and approves). They are planning estimates, not measurements.

| Work package | Hours | Notes |
|---|---|---|
| Phase 0: environment + skeleton | 2.5 | Stages A, B, E only |
| M1a: SQLite schema v1, `init_db`, DB-01–DB-14 | 1.75 | +0.25 for D33 (approved; DB-15–16) |
| M1b: instruments + constituent snapshot (loader, validation, provenance) | 1.0 | |
| M1c: yfinance provider, adjustment-behaviour investigation, Parquet cache, download provenance | 2.0 | full download runs unattended |
| M1d: reconstructed-unadjusted series + corporate-action table | 1.0 | |
| M1e: calendar + validation report + anomalies in SQLite | 1.25 | **+0.75 if D35 (a)** (compiling 2014–2026 holiday lists) |
| M1g: news evaluation, ingestion, entity mapping, alignment, provenance | 1.5 | **+0.75 without D31**; +0.3 if D34 approved |
| **Module 1 total** | **8.5–10.5** | **≈ 3.4–4.2 sessions**; v0.5 allocated 2 |
| Methodology freeze (costs, rf, regimes, strategies, X) | 1.25 | **+0.75 without D31** (finding primary sources). **D46:** own session (S3), 1.5 h total incl. the Milestone A review |
| M2 strategies | 1.0 | **D46: own 2.5 h session (S2)**, including hand-calculated fixtures and the look-ahead, integrity and missing-data tests (§9.3.3) |
| M3 core + corporate actions in the ledger | 2.5 | |
| M4 metrics, regime slicing, one-stock backtest, statistics | 2.75 | |
| M6 FinBERT scorer, aggregation, hybrid strategy, H1/H2 experiment pipeline | 2.0 | scoring and experiments run unattended |
| Preregistration commit + pipeline launch | 0.5 | |
| GenAI (protected) | 7.5 | fits only with 4 tools (D36) and pages built inside these sessions |
| H1/H2 outcome review | 0.5 | |
| Dashboard core pages + M5 screener + end-to-end smoke + freeze | 2.0 | **+0.75 without D37** (two extra pages) |
| **Total, minimum viable path** (D31, D35 (b), D36, D37 approved; D33, D34 included) | **≈ 31.5** | budget 32.5 h → **≈ 1 h slack** |
| **Total if none of D31, D35 (b), D36, D37 is approved** | **≈ 35.5** | **≈ 3 h over budget** (about 1.2 sessions) |

**Trade-offs.** The minimum viable path keeps every hypothesis test, every approved methodology rule, every acceptance test and all three protected GenAI sessions. It removes time only from:
- **research effort** — D31, done today in the planning session;
- **a dependency choice** — D35 (b), a library calendar instead of a hand-compiled one;
- **GenAI breadth** — D36, four tools instead of eight;
- **dashboard breadth** — D37, five pages instead of seven.

If those proposals aren't approved, the slip protocol (§9.6) applies from about Day 5 onward. In order, it would remove all Should-haves, then merge Stock & Backtest into Comparison, then reduce the agent evaluation from 10 to 6 questions. Even then, about 1–1.5 h would remain uncovered, most likely surfacing as an incomplete dashboard page at code freeze, recorded honestly.

#### 9.3.2 Day-by-day schedule (minimum viable path; one ~2.5 h session per day)

_Baseline v0.5.2. Superseded for all remaining work by §9.3.3 (D46, 2026-11-11); kept as the original plan._

"Unattended" = a job started at the end of a session that runs while the student is away from the PC (requires the PC to stay on — unconfirmed, R6).

| Day | Date | Session task | Hours | Depends on | Deliverable | Acceptance criterion |
|---|---|---|---|---|---|---|
| 1 | Wed 11 Nov | **Phase 0:** §4 setup; Stages **A, B, E** (§5); skeleton; config loader + tests; first commit | 2.5 | Student's go-ahead | `docs/environment.md`, lock file, first commit | Smoke tests for A, B, E pass in PowerShell with real output recorded (incl. a small real download of `RELIANCE.NS` and `^NSEI`); `python -m pytest` passes; `.venv`, `.env`, `data/` excluded from git |
| 2 | Thu 12 Nov | **M1a:** `schema.sql` v1 incl. D33 triggers (approved), `db.py`, DB-01–DB-16; **M1b** start: instruments | 2.5 | Day 1; D33 approved, D34 deferred | Database module + tests | All DB tests pass on Windows; `init_db` idempotent; foreign keys on |
| 3 | Fri 13 Nov | **M1b** finish: constituent snapshot loader + validation; **M1c:** yfinance provider, adjustment-behaviour investigation, Parquet cache, download provenance. *Unattended:* full download (51 symbols) | 2.5 | Day 2 | Snapshot in SQLite; investigation write-up in `docs/data_sources.md`; download rows | Snapshot tests pass (exactly 50; 49/51 rejected); provider tests pass with mocked network; one real download recorded with provenance |
| 4 | Sat 14 Nov | **M1d:** reconstructed-unadjusted series + corporate-action table; **M1e:** calendar (D35) + validation report + anomalies | 2.25 | Day 3 download; D35 | Validation report for 51 symbols; corporate-action and demerger/merger list | Reconstruction tests pass; every flag recorded as an anomaly, none deleted or filled; holiday vs missing-session vs missing-value distinguished |
| 5 | Sun 15 Nov | **M1g:** GDELT filtered feasibility test (§8.1; 3 sample days) → go/no-go decision; entity mapping, `effective_session` alignment with source-specific timestamp semantics (§6.4), JSON manifest (§8.2). If go: filtered download runs unattended. **M6 start:** FinBERT scorer. *May use the approved extra hours (D30)* | 2.5 (+ up to 1.5 from the extra hours) | Day 4; D31 findings; Stage B | Feasibility report with measured coverage; manifest; scorer | Coverage **measured**, not assumed; alignment tests pass (after-15:30, holiday, date-only, UTC→IST); scorer stable on 3 fixed sentences; go/no-go recorded |
| 6 | Mon 16 Nov | **Methodology freeze:** Schedule A rates (labelled `primary_verified` / `secondary_only`), RBI T-bill `y_bar`, primary regime distribution, `strategies.yaml` (incl. screener rule), threshold X; **M2:** three strategies | 2.25 | Days 2–5 | Frozen config files; strategies | Every rate has a source and label; indicator tests vs hand-calculated values pass; **Milestone A** review + **LSTM gate check** (§9.5) |
| 7 | Tue 17 Nov | **M3:** ledger (cash / shares / receivable), cost-aware sizing, cost model, next-open fills, splits and dividends | 2.5 | Day 6 | `backtest/` | Two-trade hand calculation matches to the paisa; randomized invariant test passes; split mid-position leaves equity unchanged; receivable never used for sizing; lookahead test passes |
| 8 | Wed 18 Nov | **M4:** metrics, regime slicing, one-stock end-to-end backtest; Wilcoxon + stationary bootstrap (start) | 2.5 | Day 7 | Working one-stock backtest with metrics by regime | Metric tests vs hand-calculated values; bootstrap tests (same index sequence across stocks, wrap-around, NaN preserved) |
| 9 | Thu 19 Nov | **M4** statistics finish; sentiment aggregation + hybrid strategy; baseline and H1/H2 experiment scripts (dry run on 2 stocks); **commit `preregistration.md`**; launch the unattended pipeline (baseline → hybrid backtests → H1/H2 tests). **D29 decided today** | 2.0 (+0.5 buffer) | Days 5–8 | Preregistration commit hash; pipeline running with manifest | Prereg committed **before** the pipeline starts; dry run produces outputs with manifest; **Milestone B** review |
| 10 | Fri 20 Nov | **GenAI 1 (protected):** `LLMClient`, `MockLLMClient`, real-provider adapter **if D29 is resolved**, tool registry (4 tools if D36) on saved results | 2.5 | Day 9 outputs | `llm/`, `agent/tools.py` + tests | Tool unit tests pass on saved results; **mock round trip passes**; *if a provider is selected and configured:* one live call succeeds |
| 11 | Sat 21 Nov | **GenAI 2 (protected):** agent loop (≤ 8 tool calls), grounding prompt, consistency checker + full test suite (§9.4), **Research Assistant page** | 2.5 | Day 10 | `agent/agent.py`, `agent/grounding.py`, assistant page | Checker test suite passes; 5 sample questions answered with valid citations **by the live provider if configured, otherwise by the mock** (labelled as mock) |
| 12 | Sun 22 Nov | **GenAI 3 (protected):** LLM research report (tables by code, narrative by LLM, checker applied), **Reports page**, 10-question evaluation | 2.5 | Day 11 | One report from actual results; `results/agent_eval/` | Report numbers trace to results files; evaluation saved. A mock-only evaluation is labelled as a pipeline test, **not** a measure of answer quality; **Milestone E** review |
| 13 | Mon 23 Nov | **H1/H2 outcome review** (pipeline results under the committed rules); dashboard: Overview (incl. M5 screener table), Stock & Backtest, Comparison (incl. sentiment, H1/H2, LSTM status); mock-mode switch; end-to-end smoke; full `pytest`; **code freeze** | 2.5 | Days 9–12 | Demo-ready dashboard; frozen commit | Outcomes recorded exactly per the preregistration; all pages load in `streamlit run` on Windows; full test run recorded; **Milestone C+F** |
| 14 | Tue 24 Nov | **Reserved:** full test suite, bug fixes only, documentation, final PROJECT_STATUS | — | Freeze | Final docs and test record | Results trace to manifests; test results as actually run |
| 15 | Wed 25 Nov | **Reserved:** presentation, demo rehearsal (live + mock fallback), viva prep, **submission** | — | Day 14 | Submission | Submitted |

**Critical path:** every development day. The longest dependency chain is Day 3 download → Day 4 validation → Day 5 news + FinBERT scoring → Day 9 pipeline launch → Day 13 H1/H2 review. If the Day 9 pipeline fails overnight, H1/H2 can only be re-run if the fix fits into Day 13, so the dry run on Day 9 is mandatory.

**Off the critical path:** TensorFlow (Stages C–D), the power simulation, M7, Schedule B, all robustness analyses.

#### 9.3.3 Revised schedule from actual progress (D46, approved 2026-11-11)

Supersedes §9.3.2 for all remaining work. The planned Days 1–4 (Phase 0, M1a–M1e) were completed on 10–11 Nov, together with M1f (symbol history), D43 and D44. **Assumptions:** one 2.5 h session per day; Wed 11 Nov counts as used; no unrecorded hours and no D30 extra hours are assumed; 24–25 Nov stay reserved and are not counted.

| Session | Date | Task | Planned h | Depends on | Type |
|---|---|---|---|---|---|
| S1 | Thu 12 Nov | **M1g news module:** GDELT filtered feasibility test → go/no-go; entity mapping; `effective_session` alignment; JSON manifest; FinBERT scorer. *Unattended:* scoring | 2.5 | M1 data (done) | Must-have |
| S2 | Fri 13 Nov | **M2 (standalone):** opening gate (P1–P5e confirmed; strategy part of `config/strategies.yaml` approved), then mandatory criteria M2-A1–M2-A11 | 2.5 | Core M1 price data complete and accepted; D45; P1–P5e decided (not M1g) | Must-have |
| S3 | Sat 14 Nov | **Methodology freeze:** Schedule A rates labelled `primary_verified` / `secondary_only`; RBI `y_bar`; primary regime distribution; final `strategies.yaml` (screener rule); news-coverage threshold X; **Milestone A** review + LSTM-gate status recorded (§9.5) | **1.5 total** (1.25 freeze + 0.25 review); the remaining 1.0 h of the session is unallocated and absorbs S2 carry-over | S1 (X needs coverage); S2 complete | Must-have |
| S4 | Sun 15 Nov | **M3:** ledger (cash, integer shares, receivable), cost-aware sizing, Schedule A cost model, next-open fills, D44 rules (paisa rounding, deferred fills, stale marks, calendar-only input), splits and dividends, T9–T12, M3-7 buy-and-hold test | 2.5 | S3 (Schedule A frozen); Milestone A approved | Must-have |
| S5 | Mon 16 Nov | **M4:** metrics (Sharpe, Sortino, max drawdown, win rate, CAGR, exposure, trade count); primary regime slicing; one-stock end-to-end backtest; Wilcoxon + stationary bootstrap (start). Acceptance: metric tests vs hand-calculated values; bootstrap tests (same index sequence across stocks, wrap-around, NaN preserved). Workload estimate 2.75 h, so 0.25 h carries into S6 by design | 2.5 | S4 engine; S3 regimes and `rf` | Must-have |
| S6 | Tue 17 Nov | Statistics finish (incl. S5's 0.25 h); P6 decided; sentiment aggregation + hybrid; experiment scripts + dry run on 2 stocks; **preregistration commit**; unattended pipeline launch; **D29 decided**; **Milestone B** | 2.0 + 0.5 in-session buffer = 2.5 | S5; S1 scoring finished | Must-have |
| S7 | Wed 18 Nov | **Buffer:** carry-over only (§9.6 row 1). Not LSTM | 0 planned (2.5 available) | — | Buffer |
| S8 | Thu 19 Nov | **Buffer:** carry-over only. Not LSTM | 0 planned (2.5 available) | — | Buffer |
| Day 10 | Fri 20 Nov | **GenAI 1 (protected):** `LLMClient`, mock, adapter (if D29), tools | 2.5 | S6 outputs | Must-have |
| Day 11 | Sat 21 Nov | **GenAI 2 (protected):** agent, consistency checker + tests, Research Assistant page | 2.5 | Day 10 | Must-have |
| Day 12 | Sun 22 Nov | **GenAI 3 (protected):** LLM report, Reports page, 10-question evaluation; **Milestone E** | 2.5 | Day 11 | Must-have |
| Day 13 | Mon 23 Nov | H1/H2 outcome review; dashboard core pages + M5; end-to-end; full `pytest`; **code freeze; Milestone C+F** | 2.5 | All earlier sessions; pipeline results | Must-have |
| Days 14–15 | Tue 24 – Wed 25 Nov | Reserved: tests, fixes, docs; presentation, demo, **submission** | — | Freeze | Reserved (not counted) |

**Reconciliation.**
- **Available:** 12 sessions, Thu 12 – Mon 23 Nov inclusive.
- **Must-have:** 10 sessions (S1–S6, GenAI 1–3, Day 13). **Buffers:** 2 (S7, S8). 10 + 2 = 12.
- **Planned Must-have hours:** 2.5 + 2.5 + 1.5 + 2.5 + 2.5 + 2.5 + 7.5 + 2.5 = **24.0 h** inside 10 sessions (25.0 h of capacity): 1.0 h unallocated in S3; S6's 0.5 h in-session buffer is already counted in its 2.5 h. Plus 2 buffer sessions (5.0 h).
- **S3 freeze:** 1.5 h total within its 2.5 h session, not an additional 1.5 h.
- **LSTM gate (§9.5):** S1–S6 Must-have work = 13.5 h planned (14.0 h with S6's buffer); five sessions give 12.5 h, so S1–S6 need at least six sessions and at most two (S7, S8) are free. The gate cannot pass; M7 is unavailable; H3 = 'not evaluated (time)'. Buffers are never LSTM time.

**What moved and why.** The M1g news module moves from Sun 15 to Thu 12 Nov: it is on the critical path (unattended FinBERT scoring; X needs coverage) and is the largest risk (R1). M2 gets its own session instead of sharing Day 6 with the freeze; the freeze gets its own session and keeps Milestone A. M3, M4 and the Day 9 work each move two calendar days earlier with unchanged durations and acceptance criteria. GenAI, the code freeze, the reserved days and the deadline do not move. M2 (S2) starts only after the core M1 price-data dependency is complete and accepted and P1–P5e are resolved. M2 does not depend on M1g (the news module), which is required only for the sentiment-augmented hybrid strategy (M6), not for the basic technical strategies. S1 and S2 may therefore be swapped, but only if the core M1 price-data dependency and the P1–P5e decisions are already satisfied.

**M2 mandatory acceptance criteria** (M2 cannot be marked complete until all pass on Windows):

| # | Criterion |
|---|---|
| M2-A1 | Hand-calculated indicator fixtures (SMA, Wilder RSI, Bollinger), derived independently in an exact-decimal worksheet and matched to about 1e-9 |
| M2-A2 | Rule and state tests: entry, hold, exit and every equality edge, as decided in D45 and P1–P5e |
| M2-A3 | Contract tests: integer {0,1}, identical index, no NaN, no internal shift (a jump at *t* changes `target[t]`, never `target[t+1]`) |
| M2-A4 | Truncation: `generate_positions(signals[:t])[t] == generate_positions(signals)[t]` for **every** *t* in the fixtures |
| M2-A5 | Perturbation / look-ahead: `depends_only_on_past` holds when all data after *t* is replaced |
| M2-A6 | Scale invariance: `is_scale_invariant` at factors 0.1, 3 and 99 |
| M2-A7 | Point-in-time equivalence: `positions_match_point_in_time` with synthetic split events |
| M2-A8 | Missing data (D44): NaN close → previous target held; indicators computed on valid rows only; no forward-fill; warm-up counted per D45 M2-D4 |
| M2-A9 | Strict config loader: unknown keys, missing parameters, wrong types and out-of-range values rejected; parameters come only from config |
| M2-A10 | Real-signal smoke on about 3 real stocks: contract only; **no returns, equity or metrics** |
| M2-A11 | Full Windows test suite passes, with the actual output recorded in PROJECT_STATUS |

**Polish (non-mandatory, may be deferred):** M2 methodology prose in docs, the §3 interface note, report-evidence entries, extra commentary beyond the required public-function docstrings.

**Carry-over rule if S2 overruns.**
1. At 2:30 the session stops at the last clean, tested point; mandatory tests are never weakened to finish. M2 stays **In progress**.
2. Unfinished mandatory items become the first task of the next session (S3); up to 1.0 h fits inside S3 without moving anything.
3. Beyond that, every later Must-have task shifts by one session, using buffer S7 first, then S8.
4. If both buffers are used up, the §9.6 slip protocol applies (Should-haves first, then the dashboard simplifications). GenAI sessions, the preregistration, tests and 24–25 Nov are never touched.
5. Milestone A can't be approved until M2 is complete; M3 (S4) can't start before Milestone A is approved (CLAUDE.md milestone gate).
6. If three fix cycles don't resolve a failure, work stops and the blocker is reported.

**When the pending M2 details (§10.2) must be decided.** All of P1–P5e block implementation: none can be settled partway through coding, and none is recorded, frozen or implemented until the student decides it. P1–P4 (substantive methodology) are best decided before S2, at the latest at the S2 opening gate; P5a and P5c (they change indicator values and `strategies.yaml`) before S2 or at the opening gate; P5b, P5d and P5e (technical conventions) at the opening gate. P6 is not M2 and is decided at S6, before the preregistration commit. The opening gate takes at most 20 minutes; if it does not complete, no code is written and M2 carries over.

#### 9.3.4 Re-plan from actual progress (D49, approved 2026-11-14)

Supersedes the dates of §9.3.3 from S3 onward. Tasks, planned hours, dependencies, acceptance criteria, the M2 criteria and the carry-over rules of §9.3.3 are unchanged. **Why:** S1 overran into Sat 14 Nov (July 2020 pilot executed and accepted, `docs/GDELT_FULL_EXTRACTION_DEFERRED_HANDOFF.md`); S2 (M2) was completed on Fri 13 Nov (`2b5de2c`), so the D49 proposal recorded on 2026-11-13 (S2 Sun 15 … S6 Thu 19, no buffer) was obsolete. The approved version shifts S3–S6 by one session and keeps one buffer.

| Session | Date | Task (as §9.3.3) | Depends on / gate | Contingency |
|---|---|---|---|---|
| S1 completion | Sat 14 Nov | July 2020 pilot: dry run, extraction, comparison, student acceptance | — | Done. Full extraction deferred (E2) |
| S3 | Sun 15 Nov | **Methodology freeze:** Schedule A rates (`primary_verified` / `secondary_only`), RBI `y_bar`, primary regime distribution, final `strategies.yaml` (screener rule), LSTM-gate status; **Milestone A** — with X explicitly deferred (E3) | M1 data (done); M2 (done) | 1.0 h of the session unallocated |
| S4 | Mon 16 Nov | **M3** (unchanged scope, §9.3.3) | Milestone A approved | Carry-over → S8 |
| S5 | Tue 17 Nov | **M4** (unchanged scope; 0.25 h carries into S6 by design) | S4 | Carry-over → S8 |
| S6 | Wed 18 Nov (uses buffer S7) | Statistics finish; P6; **X from actual coverage statistics** (E3); sentiment aggregation + hybrid; experiment scripts + dry run on 2 stocks; **preregistration commit**; unattended pipeline launch; **D29 decided**; **Milestone B** | S5; news extraction and scoring (see E2/E3 below) | Carry-over → S8 |
| S8 | Thu 19 Nov | **Buffer — the only one remaining:** carry-over only. Not LSTM | — | Beyond S8: §9.6 slip protocol |
| Day 10 | Fri 20 Nov | **GenAI 1 (protected)** | S6 outputs | Never used for carry-over |
| Day 11 | Sat 21 Nov | **GenAI 2 (protected)** | Day 10 | Never used for carry-over |
| Day 12 | Sun 22 Nov | **GenAI 3 (protected); Milestone E** | Day 11 | Never used for carry-over |
| Day 13 | Mon 23 Nov | H1/H2 outcome review; dashboard core pages + M5; end-to-end; full `pytest`; **code freeze; Milestone C+F**. **Path B (owner decision 2026-11-19):** the "H1/H2 outcome review" becomes a review of the D59 descriptive baseline results and an explicit record that H1, H2 and H3 were "not evaluated (time)" | All earlier sessions; pipeline results | §9.6 rows for pipeline failure |
| Day 14 | Tue 24 Nov | Reserved: tests, fixes, documentation (no new features) | Freeze | — |
| Day 15 | Wed 25 Nov | Reserved: presentation, demo, **submission — final deadline** | — | — |

**Reconciliation.** Sun 15 – Mon 23 Nov = 9 sessions: 8 Must-have (S3, S4, S5, S6, GenAI 1–3, Day 13) + 1 buffer (S8). S7 is absorbed by S6. No deliverable is removed or reduced. **LSTM gate (§9.5):** no free session remains (S8 is a buffer and never LSTM time), so the gate cannot pass; M7 is unavailable; H3 = "not evaluated (time)".

**E2 — full historical GDELT extraction deferred.** No BigQuery query, dry run or extraction; the per-query cap (10,000,000,000 bytes) and cumulative cap (400,000,000,000 bytes) unchanged; `authorise_full_extraction: false` and `full_extraction_authorised: false`. The ≈ 0.73 TB full-window figure is an estimate, not measured. Any extraction needs a separate feasibility review and explicit approval (`docs/GDELT_FULL_EXTRACTION_DEFERRED_HANDOFF.md` §11).

**E3 — Milestone A without X.** Milestone A may be approved on Sun 15 Nov with X explicitly deferred. X is fixed from actual news-coverage statistics before the preregistration commit in S6, with the approved coverage methodology; it is never invented or estimated from incomplete coverage. M3/M4 eligibility and methodology are not affected. **Interaction with E2:** coverage statistics need the full extraction and scoring. Unless a separate approval allows them to complete before S6, X cannot be computed, and the affected sentiment hypotheses are recorded "not evaluated (time)" under §9.6 — never evaluated under loosened criteria. The preregistration commit records this. **Outcome (owner decision 2026-11-18, Path B):** the full extraction and full FinBERT scoring are not authorised, X is not calculated for this submission, and H1 and H2 are "not evaluated (time)"; nothing is evaluated under loosened criteria.

**Carry-over.** Unfinished work goes to the next session and then S8. Beyond S8 the §9.6 slip protocol applies (Should-haves first, then the listed dashboard simplifications). GenAI sessions, the preregistration, tests and 24–25 Nov are never used for catch-up.

**S6 → S8 carry-over (owner decision 2026-11-18; §9.6 row 1).** S6 tasks 4 (sentiment aggregation + hybrid, synthetic only, D58), 5 (baseline experiment scripts + 2-stock dry run, D59), 6 (preregistration commit), 7 (pipeline launch) and 9 (Milestone B) move to S8 (Thu 19 Nov). Closed in S6: statistics finish (accepted), P6 (D57), X (not calculated, Path B), D29 (mock-only). The S8 budget stays one ~2.5 h session and acceptance criteria are unchanged; work not finished in S8 follows §9.6. GenAI days 20–22 Nov and 24–25 Nov are not used for catch-up.

### 9.4 GenAI design (M8 + M9 — core)

(Restored and updated in v0.5.2; earlier versions referenced v0.4 text that no longer existed.)

**LLM layer (`src/atrp/llm/`).** `LLMClient.complete(messages, tools) -> LLMResponse(text, tool_calls, usage, model)`. `MockLLMClient` replays scripted responses, including tool calls, from `tests/fixtures/llm/`, so tests are deterministic and offline. One real adapter is added **only if D29 is resolved**, with the key read from `.env`. Switching provider means writing one adapter file.

**Tools (`src/atrp/agent/tools.py`).** Thin wrappers over real platform functions and saved results. Each returns `{"source_id", "data", "provenance": {run_id, config_hash, as_of}}`.

| Tool | Wraps | Tier |
|---|---|---|
| `get_backtest_summary(symbol, strategy, cost_schedule, scale)` | Saved M3/M4 results | Must-have |
| `compare_strategies(symbol \| "universe", regime)` | Saved comparison tables incl. pre-registered H1/H2 outcomes. **Path B (D36 confirmed 2026-11-19):** serves the D59 descriptive baseline tables; H1, H2 and H3 are returned as "not evaluated (time)" (no outcomes exist) | Must-have |
| `get_regime_analysis(period)` | Regime labels and per-regime metrics | Must-have |
| `get_sentiment(symbol, window)` | M6 aggregates + top headlines with publication times. **Path B (D36 confirmed 2026-11-19):** returns an explicit "not available (Path B)" result with no numbers (no real-data sentiment, D58); used to test missing-data handling | Must-have |
| `get_market_data`, `get_technical_signals`, `screen_stocks` | M1, M2, M5 | Must-have if D36 is **not** approved; Should-have if it is |
| `get_lstm_results` | M7 | Only if M7 ships |

**Agent.** A single tool-calling loop, at most 8 tool calls per question. Rules:
- Market facts and metrics come only from this turn's tool results, cited as `[source_id]`.
- Missing data is stated plainly.
- No investment advice or price predictions.

**Report generator.** Tables and figures are produced by code from `results/`. The LLM writes the narrative from a structured JSON summary, and the narrative passes the consistency checker. The D23 naming rules are enforced in the template.

**Evaluation (D7).** 10 fixed questions covering lookup, comparison, regimes, sentiment, H1/H2 outcomes, an out-of-scope request ("should I buy X?") and missing data. Metrics: correct tool choice, numerical/citation consistency rate, citation validity, consistency with backtest results, and correct refusal.
- **If no live provider is configured,** the evaluation runs on the mock and is reported only as a pipeline test, not as answer quality.
- **Path B (D36 confirmed 2026-11-19):** the categories are unchanged; the sentiment and H1/H2-outcome questions are scored as missing-data / "not evaluated (time)" checks (correct answer = the agent states that the data or outcome is not available), never as substantive results.

**Live vs mock acceptance (all GenAI days).** A live-provider check is an acceptance criterion **only if a provider has been selected and its key configured**. Otherwise the mock round trip is the criterion, and every mock or recorded output is labelled as such in the UI and in documents.

**The grounding checker is a numerical and citation consistency checker, not a hallucination detector.**

What it **does** check:
- Every number in an answer or report (including percentages, ₹ amounts, counts, ratios and dates) matches a value in a tool output that the answer **cites**, within a stated rounding tolerance.
- Every cited `source_id` exists in this turn's tool trace.
- A metric isn't stated when the cited tool returned it as missing or `null`.

What it **cannot** check — stated in the UI help text and in the report:
- Whether a qualitative claim is true ("RSI performs better in sideways markets" with no number attached).
- Whether a correct number is attached to the wrong concept (e.g. the right value, but called Sortino instead of Sharpe), beyond checking that it appears in the cited source.
- Causal or explanatory reasoning; omissions; misleading emphasis.

So a passing check means "numbers and citations are consistent with tool outputs", not "the answer is correct".

**Checker test suite** (must-have, Day 11):

| Area | Test cases |
|---|---|
| Rounding | 1.23456 matches "1.23" and "1.2"; doesn't match "1.25"; tolerance follows the decimal places shown; negative values and the "−" sign; thousands separators and Indian grouping ("10,00,000") |
| Percentages | 0.1234 ↔ "12.34%" and "12.3%"; percentage points vs percent (a Sharpe difference isn't a percentage); "-5%" vs "−0.05" |
| Units and scale | "₹10 lakh" ↔ 1,000,000; "₹1.2 crore" ↔ 12,000,000; basis points |
| Dates | ISO "2020-03-23" ↔ "23 Mar 2020" ↔ "March 23, 2020"; a date not in any tool output is flagged; years mentioned as plain context ("since 2015") are handled by an explicit allow-list rule (e.g. the configured study period), not ignored |
| Missing data | Tool returns `null` / "not available" and the answer says so → pass; the answer gives a number instead → flagged; empty tool result → no numbers allowed |
| Citations | Cited `source_id` not in this turn's trace → flagged; number present only in an **uncited** tool output → flagged as uncited; number with no citation → flagged; multiple citations, matched against any of them |
| Robustness | Numbers inside the question echoed back; ranges ("between 0.4 and 0.6"); approximate language ("about 12%") within tolerance |

Flags are shown to the user with the answer; the answer is never silently altered. The evaluation reports the checker pass rate as **"numerical/citation consistency"**, not as accuracy.

### 9.5 LSTM feasibility gate (D28, conditional)

**v0.5.2 correction.** v0.5 estimated about 5 h of LSTM work but gated it on only 2.5 h of slack, and left out the power-simulation coding. Re-estimated, M7 needs **three full sessions (≈ 7.5 h) of active work**, plus unattended compute:
- **L1 (2.5 h):** TensorFlow Stages C–D install and smoke test (≤ 30 min), features, pooled model, walk-forward folds, leakage tests.
- **L2 (2.5 h):** power-simulation code (§6.6.7) + tests. *Unattended:* power simulation (N = 1,000 for the deciding scenario), then LSTM training. Training output is not inspected until the power result is committed.
- **L3 (2.5 h):** commit the power result to `preregistration.md` as a planned addendum; validation; LSTM strategy backtest; H3 per §6.6.5a.

**Where those sessions could come from.** The protected GenAI sessions (Days 10–12), Day 13 and Days 14–15 can **never** be used. The only possible window is Days 7–9, and only if the Must-have work scheduled for Days 7–9 has already been completed earlier. (D46: at most two sessions, S7–S8, can be free before 20 Nov, so the three-session window does not exist under the planned schedule.)

**Gate (status recorded at the Milestone A review, S3; confirmed at Milestone B), all required:**
1. **All Must-have work scheduled before the GenAI sessions (S1–S6 under D46; originally through Day 9) is complete and accepted, with three full sessions still free before 20 Nov.** Under D46: 13.5 h planned (14.0 h with S6's buffer) against 12.5 h in five sessions, so at least six of the eight pre-GenAI sessions are needed and at most two can be free. **The gate cannot pass under the planned schedule.** (Originally: by the end of Day 6, leaving Days 7–9.)
2. No unfinished Must-have work is carried over, and the Day 9 experiment pipeline has already been launched.
3. TensorFlow Stage C passes within the first 30 minutes of L1; if not, stop.
4. If L1–L3 aren't all complete and accepted by the end of Day 9 (Thu 19 Nov), stop. The remaining work is **not** continued in any later session.

**Practical meaning.** Passing requires finishing about three sessions ahead of a schedule that has about 1 h of slack. **M7 is therefore treated as unavailable for this submission** unless the gate is demonstrably met. The plan does not count on it.

**Outcomes:**
- **Gate fails:** M7 is not implemented in this submission. H3 = **"not evaluated (time)"**. The dashboard LSTM page and the report say so and describe the pre-registered design as future work. **No partial LSTM numbers are presented as H3 evidence.**
- **Gate passes but L1–L3 can't finish by the end of Day 9** (training or walk-forward validation incomplete, or failing tests): H3 = "not evaluated (time)". Any completed folds may be shown only as clearly labelled **exploratory diagnostics**, never as an H3 result or a strategy comparison.
- **Gate passes and L1–L3 complete:** H3 is evaluated exactly per §6.6.5a. That includes pre-declared inconclusive (power) if the simulation doesn't meet the sufficiency rule. The statistical requirements are unchanged.

**Honest expectation:** H3 will almost certainly be reported as **"not evaluated (time)"** in this submission. One of the three hypotheses, and one of the four approaches, then remain untested. That is a real gap in the research question; it is stated plainly in the report and presented as future work, with the pre-registered design already documented.

### 9.6 Slip protocol (applied in order, recorded in PROJECT_STATUS.md)

| Situation | Action | Never |
|---|---|---|
| A session's task isn't finished | Carry it into the next session; that day's planned task shifts. Drop Should-haves first | Plan extra hours to catch up |
| A whole day is lost | Remove one Should-have; if none remain, simplify in this order: merge Stock & Backtest into the Comparison page → agent evaluation from 10 to 6 questions. Each simplification is recorded in PROJECT_STATUS | Touch GenAI must-haves, preregistration, tests, or 24–25 Nov |
| News source inadequate (Day 5 time-box) | Use the best free source found; H1/H2 run under the pre-registered eligibility rules and may be "inconclusive (sample)" | Paid APIs (D3); loosen eligibility |
| FinBERT scoring too slow | Score titles only (already planned), larger batches, longer unattended run | Selectively sample headlines |
| H1/H2 bootstrap too slow | B = 10,000 runs unattended; if it can't finish, B = 2,000 with the Monte Carlo error of the bound reported (a pre-declared fallback written into the preregistration) | Report bounds without stating B |
| LLM provider not chosen by Day 9 (S6, Wed 18 Nov under D49) | Days 10–12 proceed against `MockLLMClient`, and the mock round trip is the acceptance criterion; the live adapter is added the day a provider is chosen; the demo uses mock mode if needed, labelled as such | Present mock output as live, or as an answer-quality result |
| H1/H2 pipeline fails overnight after the S6 launch (Wed 18 Nov under D49; originally Day 9). **Not applicable to this submission (Path B, owner decision 2026-11-18):** H1/H2 are already "not evaluated (time)" and no H1/H2 pipeline will be launched; the original contingency is kept for the record. The D59 baseline-only pipeline is carried to S8 (Thu 19 Nov 2026) under the S6 carry-over decision and this protocol, has not been launched, and has no separate failure rule in this table | Fix and re-run only if it fits into Day 13 alongside the dashboard; otherwise H1/H2 = "not evaluated (time)", recorded honestly | Use GenAI sessions or 24–25 Nov |
| Must-have still incomplete at code freeze | Ship what works; record the incomplete item honestly in docs and status | Use 24–25 Nov for new features |

### 9.7 Changes from v0.4 to fit 2–3 h/day

| Item | v0.4 | v0.5 | Effect on research |
|---|---|---|---|
| Time assumption | 8–10 h/day | 2.5 h/day nominal (2–3 h) | — |
| M7 LSTM / H3 | Tier 1 (with fallback ladder) | **Should-have, behind a feasibility gate**; "not evaluated (time)" if it fails | H3 likely untested in this submission; stated plainly |
| Power simulation | Must-have (Day 5) | Only if the LSTM gate passes; N raised to 1,000 | Needed only for H3 |
| Cost Schedule B | Tier 2 #1 | Should-have #3 | Standardized comparison unaffected; historical realism estimate may be absent |
| Robustness analyses (thresholds, smoothing, block length, time-varying rf) | Tier 2 | Should-have #2, #5, #6 | Primary results unaffected; robustness may be partial |
| Dividend payment dates | Investigate in Phase 0 | 30-day modelling assumption by default; real dates Should-have | Affects only when cash becomes spendable |
| Demergers/mergers | Per-case manual rule or exclusion | Exclusion by default | Slightly fewer stock-periods; listed |
| News | Historical + live | One historical source; live → Should-have | Assistant uses cached news, labelled with its date |
| Agent evaluation | ~20 questions | 10 questions | Smaller evaluation, reported as such |
| Dashboard | Full page set | Core pages, functional styling | — |
| GenAI time | Days 10–11 + groundwork + integration | 3 protected sessions (Days 10–12) + integration (Day 13) | Unchanged in substance |
| TensorFlow install | Day 1 | Only at the LSTM gate | Day 1 de-risked |
| Survivorship investigation | Improvement to investigate | Deferred | Limitation documented, as approved in D2 |

**Further changes in v0.5.2**

| Item | v0.5 / v0.5.1 | v0.5.2 | Effect |
|---|---|---|---|
| Module 1 time | 2 sessions (Days 2–3) | ≈ 3.4 sessions (Days 2–5), incl. SQLite | Methodology freeze moves to Day 6, M2 to Day 6, M3 to Day 7 |
| Milestones | A Day 4, B Day 7, C Day 9, E Day 12, F Day 13 | A Day 6, B Day 9, E Day 12, **C+F Day 13** | H1/H2 reviewed on Day 13 from an unattended pipeline launched on Day 9 |
| FinBERT | Day 8 | Scorer Day 5, scoring unattended; aggregation and hybrid Day 9 | Scoring runs while other work proceeds |
| Dashboard skeleton | Day 9 | Removed; Assistant and Reports pages built in GenAI sessions; other pages Day 13 (D37) | Fewer pages, built once |
| LSTM gate | 2.5 h slack at Day 9 | Three free sessions by end of Day 6 (≈ 7.5 h) | M7 treated as unavailable |
| Live LLM tests | Mandatory | Only if a provider is selected and configured | Mock round trip otherwise |

### 9.8 Critical-path risks

| # | Risk | Day | Impact | Mitigation |
|---|---|---|---|---|
| R1 | No adequate free historical news | 5 | H1/H2 inconclusive (sample) | D31 pre-shortlist; time-box; pre-registered eligibility |
| R2 | Ledger and corporate-action logic takes longer than one session | 7 | Pushes everything | Demergers excluded; 30-day assumption; tests focused on invariants first |
| R2b | Module 1 overruns its 3.4 sessions | 2–5 | Shifts the freeze and engine days | D31, D35 (b); slip protocol |
| R2c | Overnight H1/H2 pipeline fails. **Not applicable to this submission (Path B, owner decision 2026-11-18):** no H1/H2 pipeline will be launched; original risk kept for the record | 9–13 | H1/H2 may become "not evaluated (time)" (original impact; under Path B H1/H2 are already "not evaluated (time)") | Mandatory dry run in S6 (Wed 18 Nov under D49; originally Day 9); resumable scripts. **Under D59 the 2-stock dry run applies to the baseline-only pipeline and is carried to S8 (Thu 19 Nov 2026) under the owner's S6 carry-over decision of 2026-11-18 and §9.6; not yet run** |
| R3 | No slack anywhere in the schedule | all | Any lost day cuts Should-haves, then simplifies the dashboard | Slip protocol §9.6; banked slack tracked daily |
| R4 | LLM provider undecided by Day 9 (S6, Wed 18 Nov under D49) | 9–12 | Live GenAI demo and answer-quality evaluation at risk | Mock-first build and mock acceptance; **D29 decided 2026-11-18: mock-only** |
| R5 | torch install problems on Windows | 1 | Blocks FinBERT | Day 1 Stage B; pin versions; TensorFlow decoupled |
| R6 | PC can't run unattended jobs | 3–9 | Downloads, FinBERT scoring and the H1/H2 pipeline compete for focused hours | Confirm now; if not, the schedule must be re-planned. **Owner confirmed 2026-11-18 that the PC can run a job unattended** (capability only; no pipeline has been launched) |
| R7 | Milestone reviews eat session time | 6, 9, 12, 13 | Less build time | One-page review summaries; approvals inside the session |
| R8 | Dashboard compressed into Day 13 | 13 | Demo quality | D37 (5 pages); Assistant and Reports pages already built on Days 11–12 |

### 9.9 Approval gates (D27, approved; days revised in v0.5.2)

- **Phase 0 (Day 1)** needs the student's explicit go-ahead.
- **Milestone A** (S3, **Sun 15 Nov under D49**; Sat 14 Nov under D46; previously end of Day 6): data layer + frozen configuration; the LSTM-gate status is recorded here (§9.5; cannot pass). Under D49 E3 it may be approved with X explicitly deferred to S6. **Approved by the student 2026-11-14** (ahead of the Sun 15 slot), with X deferred and the D51 F3 limitations open.
- **Milestone B** (S6, **Wed 18 Nov under D49**; Tue 17 Nov under D46; previously end of Day 9; **review carried to S8, Thu 19 Nov, with the S6 carry-over — owner decision 2026-11-18, §9.3.4, §9.6**): engine, statistics, X, preregistration commit, pipeline launched. **Path B review basis (2026-11-18):** X is reviewed as "not calculated (Path B)"; statistics as "implemented, tested on synthetic data and accepted (S6 Task 1) — no real-data inference is run; H1/H2/H3 not evaluated (time)". The preregistration commit and a launched pipeline (D59 baseline) are still required; Milestone B is not achieved until both are done and reviewed. If it is not completed in S8 (normal ~2.5 h session), §9.6 applies; GenAI days 20–22 Nov remain protected. **Approved by the owner 2026-11-20** on this Path B basis, limited to these criteria: the D59 baseline execution and validation (`baseline_20261120T010255IST`, 192/192 runs, executed 2026-11-20 01:02 IST) is accepted as the launched pipeline; H1, H2 and H3 remain "not evaluated (time)"; no claim of news-sentiment improvement, strategy superiority, or completed D58 (deferred, D60) or LSTM (M7, D51) implementation is made.
- **Milestone E** (end of Day 12): GenAI.
- **Milestone C+F** (end of Day 13): H1/H2 outcomes + demo-ready build + code freeze. **Path B (owner decision 2026-11-19):** "H1/H2 outcomes" is reviewed as the D59 descriptive baseline results plus the explicit record that H1, H2 and H3 were "not evaluated (time)"; no hypothesis outcome is produced or claimed. Demo-ready build and code freeze unchanged.

Each is a short review of a one-page summary within that day's session. Within a milestone, the student starting each session on the planned task is approval to proceed (CLAUDE.md). Changes to architecture, scope, dependencies, the database schema, frozen methodology or the preregistration always require explicit approval.

---

## 10. Sign-off status and open items

### 10.1 Final decision register summary

| ID | Status after v0.5.2 |
|---|---|
| D1–D16, D12-impl, D18–D20, D22, D25–D27 | Approved |
| D17 | **Conditional** on the v0.5 corrections (estimands, regime wording, power sufficiency rule). H3 qualified-support logic still open (§10.2). **Status 2026-11-19:** not applicable to this submission (H3 "not evaluated (time)", D51); not fixed (§10.2) |
| D21 | **Conditional** on the v0.5 corrections. Buy-and-hold vs `Adj Close` test design **decided 2026-11-11 (D44 M3-7)**; Conditional; buy-and-hold test design decided under D44 M3-7 and implemented/passing in M3 (2026-11-16) |
| D23 | Approved with reporting conditions (§6.1) |
| D24 | **Conditional** on the v0.5 corrections (§6.6.7) |
| D28 | Design conditionally approved; revised gate (§9.5) awaiting approval. **Gate outcome approved 2026-11-14 (D51): not passed; M7 not implemented in this submission; H3 = "not evaluated (time)"** |
| D29 | **Decided (2026-11-18)** — mock-only: `MockLLMClient` for this submission; no external provider, API key or dependency authorised; GenAI remains Must-have, accepted by the mock round trip; architecture unchanged |
| D30 | **Approved** — revised scope tiers and schedule, with the overrun absorbed and up to 5 additional hours |
| D31 | **Completed** — findings recorded (§8.1); coverage not yet measured |
| D38 | **Decided (2026-11-18)** — option (a): with no sentiment the hybrid follows its technical parent, session marked `sentiment_missing`, share reported; missing news never neutral |
| D32 | **Approved** — hybrid storage (architecture level) |
| D33 | **Approved and implemented (2026-11-10, M1a)** — append-only triggers in schema v1; DB-15/DB-16 pass |
| D34 | **Deferred** — JSON manifests evaluated first; no schema change |
| D43 | **Approved (2026-11-11)** — Option B with C fallback; verification rule; exclusion windows (E−2 decision → E−1 exit; E stock return NaN); D30 extended to rights issues; signal/execution separation; labelled benchmark; window-table hash in manifests |
| D44 | **Approved (2026-11-11)** — M3 engine decisions M3-1…M3-7: returns only from the equity ledger; T9–T12 defined; paisa rounding of execution open/close at point of use (error if `abs(stored_price − rounded_price) ≥ ₹0.005`, storage unchanged); no-bar sessions → one deferred order per instrument, stale mark, previous target held; non-session rows excluded from the engine's view; special sessions normal; buy-and-hold test by independent one-share price + dividend reconstruction (`Adj Close` diagnostic only). M3 implementation completed 2026-11-16 (T9–T12 and M3-7 tests pass); M3-3 TATACONSUM price check contradicted by official NSE evidence, stored values corrected under D56 |
| D45 | **Approved (2026-11-11)** — M2 rule semantics M2-D1–M2-D4 exactly as decided: level-based MA (tie pending); Wilder RSI(14), strict < 30 / > 70; flat-window RSI = 50 (distinct from insufficient data); individual warm-up 200 / 15 / 20 valid closes, separate from the verified start, no initial-position rule. Recorded only; P1–P6 pending. **Update:** P1–P5e decided by D50 (2026-11-13) and implemented in M2 (`2b5de2c`); P6 decided by D57 (2026-11-18) |
| D46 | **Approved (2026-11-11)** — schedule revision: M2 standalone 2.5 h session (S2), methodology freeze separate (S3, 1.5 h, Milestone A), M3 not bundled; S1–S6 re-dated Thu 12 – Tue 17 Nov; buffers S7–S8; GenAI, code freeze and reserved days unchanged (§9.3.3). Documentation only |
| D47 | **Approved (2026-11-11)** — news source: conditional GO for GDELT via BigQuery (2019-09-22..2026-11-09), gated by the July 2020 pilot vs the 828-record reference, reported before any full extraction; A3 (pinned BigQuery + auth dependencies, at pilot implementation), A4 (monthly resumable Parquet + manifests + byte cap, no schema change), A5 (translated records excluded from primary, counted), A6 (Thu 12 Nov S1 session; S3 reserve and S7 untouched); 2017–2019 gap kept explicit. Recorded only; size evidence restated by D48 |
| D48 | **Approved (2026-11-11)** — provenance correction: 0.33 TB / 4.1 GB user-reported, provenance unverified; 0.29–0.39 TB / 3–5 GB are Claude's sample-file estimates; schema, partitioning, sandbox and no-billing status user-reported; no BigQuery dry run, API call, OAuth or query verified. D47 gate unchanged. Documentation only |
| D49 | **Approved (2026-11-14)** — modified re-plan (§9.3.4): S3 Sun 15, S4 Mon 16, S5 Tue 17, S6 Wed 18 (uses S7), S8 Thu 19 only buffer; GenAI 20–22, code freeze 23, 24–25 Nov unchanged (E1). Full GDELT extraction deferred, caps and switches unchanged (E2). Milestone A may be approved without X; X from actual coverage before the preregistration commit, otherwise affected sentiment hypotheses "not evaluated (time)" (E3). **E3 outcome (owner, 2026-11-18): Path B** — X not calculated; full extraction and full FinBERT scoring not authorised; H1/H2 "not evaluated (time)" |
| D50 | **Approved (2026-11-13)** — M2 opening gate: P1 tie → 0; P2 ddof = 0; P3 entry < lower, exit ≥ middle; P4 MA level rule at readiness, RSI/Bollinger flat until a fresh trigger; P5a SMA-seeded Wilder, α = 1/14; P5b RSI = 100 when loss = 0 < gain; P5c `signal_close` only; P5d exact comparisons; P5e no σ = 0 special case. Bollinger(20, 2σ) base rule confirmed; `strategies.yaml` strategy section only; `atrp.data.signals` loader (signal-only, unverified blanked); unverified gaps = missing rows (D44 M3-4). P6 still pending (S6). **Update:** P6 decided by D57 (2026-11-18); D50 implemented in M2 (`2b5de2c`) |
| D51 | **Approved (2026-11-14)** — S3 freeze decisions (costs C1–C3 + slippage; regimes R1/R4 + F1 documentation-only; screener rule; risk-free coverage D1/D2), D28 gate outcome (not passed; M7 not implemented; H3 = "not evaluated (time)"), F3 (outstanding items accepted as known limitations with M3 restrictions, not resolved). Milestone A approved by the student 2026-11-14 |
| D52 | **Approved (2026-11-14)** — M5 screener: strict `latest_common_session` (D = earliest requested data end, inclusive; as-of = latest session ≤ D; never per-stock), endpoint 2026-11-09 verified with provenance, ranked/unranked with reason codes, readiness = warm-up valid closes (a 0 target is not unready), display only; screener section frozen once experiments begin. Core implemented 2026-11-14 at the student's instruction; review corrections A–E applied (cached/not-live fields, D41 note, +9 tests); open limitations: corporate-action windows not flagged (known issue 17), D41 count differences for 47 of 49 stocks, cause not fully established (known issue 18); Overview table in M9 (Day 13). **M5 accepted by the student 2026-11-14 — not Milestone A approval** |
| D53 | **Approved (2026-11-16)** — M3 cost rounding: components at full precision (Decimal), aggregate, round only the total once to ₹0.01 with ROUND_HALF_UP; no per-component rounding; same total in sizing and ledger. Supplements D44 M3-3; Schedule A unchanged |
| D54 | **Approved (2026-11-16)** — M3 sizing: start at floor(cash / fill price), reduce by one share until q × p + rounded total cost (D53) ≤ cash; q = 0 → `unaffordable`. Supplements §6.2.2 (replaces its initial guess) |
| D55 | **Approved (2026-11-16)** — Option C: BHARTIARTL, GRASIM, ITC, RELIANCE, SHRIRAMFIN, TATASTEEL, TRENT evaluated only from the ex-date E of their latest D43 window (fresh ₹10 lakh ledger at E, flat, no receivable; pre-E verified prices for indicator warm-up only; 12,570 verified stock-sessions excluded; TRENT 210 evaluated sessions); BAJFINANCE unaffected; D41 unchanged, D55 exclusions reported separately; dividends remain unverified (D42). Clarification 2026-11-16: isolated engine-accounting validation tests (no dividends, no research results) may use pre-E hash-checked prices and D43 windows (D44 M3-7 (iv)); D55 and D44 otherwise unchanged |
| D56 | **Approved (2026-11-16)** — TATACONSUM 2024-07-18..25: 24 OHLC + 6 volumes replaced by official NSE values (exec and signal) through a hash-bound, fail-closed overlay in the D43 build; raw Yahoo and M1d unchanged; other 48 stocks bit-identical; windows, D41 counts and D55 boundaries unchanged; D43 re-check test excludes only the configured sessions (option a); limitation of sample-based D43 verification recorded |
| D57 | **Approved (2026-11-18)** — P6: option (a), one common evaluation start per stock = max(first session ≥ 2015-01-01, session of the 200th valid `signal_close` by the M2 signal loader); first target at that close, first fill at the next open; D55 stocks at E; ADANIENT D41-ineligible; 32 / 9 / 7 / 1 (recomputed 2026-11-18). Documentation only |
| D58 | **Approved (2026-11-18)** — hybrid under Path B: synthetic-only implementation and tests; no real-data sentiment or hybrid results; H1/H2 "not evaluated (time)" — **not implemented; implementation deferred until after 25 Nov 2026 (D60)** |
| D59 | **Approved (2026-11-18)** — baseline-only experiments under Path B: 3 technical strategies + buy-and-hold, 48 D41-eligible stocks from D57 starts, Schedule A 1×, primary regimes, descriptive metrics; no hypothesis test, no random seed needed |
| D60 | **Approved (2026-11-20)** — D58 implementation deferred until after 25 Nov 2026; approved scope (synthetic-only) unchanged; not implemented (only `finbert.py`); four design questions open (§0 D60); not a methodological amendment |
| D42 | **Approved (2026-11-10)** — M1d: storage/manifests/review file; bhavcopy 0.5%; TMPV excluded (option C); investigation downloads; corporate-action changes only with NSE primary source + approval; dividend assumption with limitation |
| D35 | **Approved (2026-11-10)** — option (d): `exchange_calendars==4.13.2` XBOM + documented NSE cross-check (`config/calendar_reconciliation.yaml`); only NSE primary evidence changes the calendar |
| D36 | **Planned scope — awaiting explicit confirmation** — 4 initial GenAI tools. **Confirmed 2026-11-19 (owner) with the Path B scope** (`get_sentiment` "not available (Path B)"; `compare_strategies` serves D59 baseline results, H1–H3 "not evaluated (time)"; §0 D36, §9.4) |
| D37 | **Planned scope — awaiting explicit confirmation** — 5 core dashboard pages. **Confirmed 2026-11-19 (owner) with the Path B scope** (Comparison page: D59 baseline results, sentiment "not available (Path B)", H1–H3 "not evaluated (time)"; §0 D37) |
| D39 | **Approved (2026-11-10)** — venv interpreter used directly; execution policy unchanged |
| D40 | **Approved (2026-11-10)** — constituent list from NSE Indices official CSV, scripted fetch; `as_of_date` = retrieval date |
| D41 | **Approved (2026-11-10)** — universe-reduction fallback: keep all 50; exclude only for no usable data or < 252 valid post-warm-up sessions; runtime reduction 50/40/30/20 by a frozen seeded order, only on a measured runtime estimate |

### 10.2 Unresolved — need information or a decision

| Item | Needed by | Notes |
|---|---|---|
| D31, D34, D36, D37, D30, revised D28 (D33, D35 approved 2026-11-10) | **Before Phase 0 (Day 1)** — D31 must be today to help | See register. **Status 2026-11-19:** D30 approved (2026-11-10); D31 completed (§8.1); D34 deferred; D28 gate outcome decided (D51, 2026-11-14); D36 and D37 confirmed with the Path B scope (2026-11-19). Nothing in this row remains open |
| ~~Universe-reduction fallback rule (audit C3)~~ | — | **Resolved by D41 (2026-11-10)**, decided before the full download |
| ~~Unrecorded Yahoo adjustments (M1d finding)~~ | — | **Resolved by D43 (2026-11-11)**; remaining items below |
| ~~D43 follow-ups: BAJFINANCE/BAJAJFINSV ratio corrections; ADANIENT 2025-11-17 rights event~~ | — | **Approved individually and applied 2026-11-11** (`config/corporate_action_overrides.yaml`; ADANIENT event recorded) |
| ~~ADANIENT partial Yahoo rights adjustment~~ | — | **Decided 2026-11-11:** kept out under Option C; retained in the 49-stock research universe but D41-ineligible (`config/d41_eligibility.yaml`); D41-eligible pool = 48 |
| Inventory of rights issues/demergers that Yahoo did not adjust | Before Milestone A → **carried over (D51 F3, 2026-11-14)** | Not detectable by the level check. **Not complete — accepted as a known limitation, not resolved.** M3 restriction (D51): rights issues and demergers are handled explicitly (D42/D43 rules and windows) or the affected stocks are excluded from the affected backtests |
| H3 qualified-support logic (audit C6) | Before the preregistration commit (S6, Wed 18 Nov under D49; originally Day 9) | "Supported (qualified)" can currently be reached partly from inconclusive comparisons; needs a fix before it's frozen, even though H3 will likely not be evaluated. **Status 2026-11-18:** H3 is "not evaluated (time)" (D51): no H3 statistic is computed, so this qualified-support rule is not applicable to this submission; the preregistration records H3 as "not evaluated (time)" and keeps §6.6.5a with this issue marked unresolved and not applicable (not fixed). D51 unchanged. |
| ~~Buy-and-hold vs `Adj Close` acceptance test (audit C5)~~ | — | **Decided 2026-11-11 (D44 M3-7):** independent one-share price + dividend reconstruction, exact to the paisa; `Adj Close` diagnostic only. Implemented in M3 |
| **D38 — decided 2026-11-18: option (a).** Handling of sessions with no news (missing news is not neutral) | Before the preregistration commit (S6, Wed 18 Nov under D49; originally Day 9) | Options (a)/(b)/(c) in §6.6.1; (a) recommended |
| GDELT: availability of headline/title text for FinBERT; timestamp field (`DATEADDED` vs `DATE`); exact open-use terms; India/constituent coverage | Day 5 feasibility test | **Partly resolved 2026-11-11 (S1):** titles only from 2019-09-22; field `V2.1DATE` (batch time); terms: unrestricted use with citation/link. India/constituent coverage measured on 3 days only; per-stock, per-session coverage not yet measured (`docs/data_sources.md` §8) |
| IIT Roorkee collection: confirm the CC-BY 2.5 IN attribution requirements and observed-time semantics | Day 5 | Supplementary 2015–2016 only |
| IN-FINews (2025): licence and timestamp metadata | Before any use | Not used until verified |
| **P1 (M2) — decided by D50 (2026-11-13): (a) target 0.** MA tie, SMA50 = SMA200 | Before S2, at the latest at the S2 opening gate | Options: (a) 0, flat; (b) hold the previous target; (c) 1. Recommendation (a): stateless and conservative. Not decided by D45 |
| **P2 (M2) — decided by D50 (2026-11-13): (a) ddof = 0; Bollinger base rule confirmed (D50 C1).** Bollinger standard deviation | Before S2, at the latest at the S2 opening gate | Options: (a) population, ddof = 0; (b) sample, ddof = 1. Recommendation (a), Bollinger's own definition. The Bollinger rule itself remains the D17 proposal |
| **P3 (M2) — decided by D50 (2026-11-13): entry close < lower; exit close ≥ middle.** Bollinger comparisons incl. equality at the lower and middle bands | Before S2, at the latest at the S2 opening gate | Entry: close < lower or close ≤ lower; exit: close ≥ middle or close > middle. Recommendation: entry close < lower (strict, consistent with RSI); exit close ≥ middle |
| **P4 (M2) — decided by D50 (2026-11-13): (a).** initial position before and at indicator readiness | Before S2, at the latest at the S2 opening gate | (a) target 0 before readiness; at readiness MA applies its level rule immediately, RSI and Bollinger start flat and need a fresh trigger on or after the readiness session; (b) all three start flat and need a trigger; (c) other. Recommendation (a). D45 M2-D4 approves warm-up counts only, not this rule |
| **P5a (M2) — decided by D50 (2026-11-13): (a).** Wilder initialisation | Before S2 or at the S2 opening gate | (a) first average = simple mean of the first 14 changes, then recursive with α = 1/14; (b) EMA-style seed. Recommendation (a) |
| **P5b (M2) — decided by D50 (2026-11-13): (a) RSI = 100.** RSI when average loss = 0 and average gain > 0 | S2 opening gate | (a) RSI = 100; (b) undefined. Recommendation (a). D45 M2-D3 covers only the case where both are 0 |
| **P5c (M2) — decided by D50 (2026-11-13): (a) `signal_close` only.** price input | Before S2 or at the S2 opening gate | (a) `signal_close` only for all three strategies; (b) typical price or high/low for Bollinger. Recommendation (a) |
| **P5d (M2) — decided by D50 (2026-11-13): (a) exact.** comparison tolerance | S2 opening gate | (a) exact float comparisons, no epsilon; (b) a tolerance. Recommendation (a) |
| **P5e (M2) — decided by D50 (2026-11-13): (a) no special case.** Bollinger with σ = 0 (flat window) | S2 opening gate | (a) no special case (lower = middle = close; a strict entry can't trigger); (b) explicit special case. Recommendation (a), provided P3 is strict |
| **P6 — decided by D57 (2026-11-18): option (a), readiness by the M2 signal-loader count (not the D41 count).** (M3/M4 and preregistration, not M2) evaluation start across strategies | S6, before the preregistration commit | D41 uses a 200-valid-session warm-up for eligibility; under D45 M2-D4, RSI and Bollinger can be ready before MA. (a) evaluate all strategies from the same session per stock (the later of 2015-01-01 and the end of the D41 warm-up); (b) separate windows. Recommendation (a) |
| **D29 — decided 2026-11-18: mock-only (`MockLLMClient`).** LLM provider and budget | **S6, Wed 18 Nov under D49** (§9.3.4; originally Day 9, 19 Nov) | Tool calling + Windows Python; commercial API, free tier or local model |
| Unattended PC runs — **owner-confirmed 2026-11-18** (capability only) | Day 1 | Required by the schedule (R6) |
| College presentation dates (Presentations 2–5) and whether a written report is required | As soon as possible | Report-writing time isn't in the schedule |
| Historical news source (GDELT go/no-go) | S1 (D46) | Raw-file route **NO-GO** (2026-11-11). BigQuery route (R1, from 2019-09-22) **not yet validated**: size figures user-reported or estimated from sample files, no verified dry run (D48). **Decided as D47 (2026-11-11): conditional GO**, gated by the July 2020 pilot; full extraction only after the pilot comparison is reported. **Update 2026-11-14:** July 2020 pilot executed and accepted by the student (record-level 828/828 for 2020-07-15 only; not full historical coverage); per-stock/per-session coverage not established; full historical extraction deferred (D49 E2) and not authorised (`authorise_full_extraction: false`, `full_extraction_authorised: false`) |
| News coverage threshold X | Day 6 → **S6, before the preregistration commit (D49 E3)** → **not calculated for this submission (Path B, owner decision 2026-11-18)** | Coverage statistics only. Deferred at Milestone A; never invented or estimated from incomplete coverage; if the full extraction is unavailable, the affected sentiment hypotheses are "not evaluated (time)". **Path B:** full extraction and full FinBERT scoring not authorised, so X is not calculated and H1/H2 are "not evaluated (time)" (to be recorded in the preregistration commit, E3) |
| Demerger/merger stock-periods to exclude | Day 4 → Milestone A → **carried over (D51 F3)** | Excluded by default. Open limitation: the inventory is not complete (row above); M3 handles them explicitly or excludes the affected stocks from the affected backtests (D51) |
| ~~LSTM gate~~ | Milestone A (status) — **decided (D51, 2026-11-14)** | §9.5: cannot pass under D46 (S1–S6 need at least 6 of the 8 pre-GenAI sessions); H3 = 'not evaluated (time)'. **Outcome approved (D51):** LSTM gate not passed (D46/D49 schedule arithmetic); M7 not implemented in this submission; H3 = "not evaluated (time)" — an unpassed gate, not an implementation |

## 11. Change log

- **v0.1 (2026-11-10)** — Initial architecture and planning document.
- **v0.2 (2026-11-10)** — Architecture Review incorporated: D1–D12 decided; Windows-only workflow; component cost model; provider-independent LLM layer; draft regime thresholds and hypothesis criteria; Phase 0 checklist.
- **v0.3 (2026-11-10)** — Final Methodology Review incorporated:
  - D13: standardized (primary) + historical (effective-dated, no fabricated rates) cost schedules.
  - D14: integer-share ledger with cash accounting, cost-aware sizing, no leverage, enforced invariants; return calculation now from ledger equity.
  - D15: RBI 91-day T-bill specification (source, frequency, calculation, 252-session annualization, geometric daily conversion).
  - D16: primary regimes trailing and unsmoothed; smoothing moved to a retrospective robustness variant.
  - D17: outcome categories (supported / qualified / contradicted / inconclusive) applied to all hypotheses; H3 rebuilt as superiority vs non-superiority with a pre-defined margin; directional claims require Wilcoxon + dependence-robust bootstrap; assumptions and limitations listed.
  - New proposals D20–D25.
- **v0.4 (2026-11-10)** — Deadline and final methodology clarifications:
  - Hard deadline 25 Nov 2026: 15-day plan, scope tiers, fallback ladder, milestone approval gates (§9). Final 2 days reserved.
  - GenAI made core (D26): single tool-calling conversational assistant, grounded and cited answers, deterministic grounding checker, LLM report generation, provider-independent interface with mock, dashboard integration, protected schedule days; multi-agent deferred.
  - D17: both tests required for every directional claim; H3 aggregation across rules, stocks and regimes defined (§6.6.5a); underpowered ⇒ pre-declared inconclusive.
  - D21: dividend receivable/payment-date model, three-series price reconstruction, explicit split handling, double-counting guard (§6.2.4).
  - D23: separate historical vs substitution coverage, substituted cost contribution, naming rule.
  - D24: stationary bootstrap specification and dependence-aware power simulation (§6.6.7).
  - D22, D25 provisionally approved. New proposals D27–D29.
- **v0.5 (2026-11-10)** — Availability corrected to 2–3 focused hours/day (30–45 h total) plus targeted methodology corrections:
  - §9 rewritten: 2.5 h sessions, Must-have / Should-have / Deferred tiers, day-by-day tasks with acceptance criteria, slip protocol, critical-path risks, and a list of changes from v0.4 (D30).
  - M7 LSTM moved behind a feasibility gate; H3 = "not evaluated (time)" if it fails; never forced (D28 conditional). TensorFlow install moved off the critical path.
  - D21: equity = cash + shares × unadjusted close + dividend receivable; receivables not spendable before payment; Companies Act 30-day rule correctly tied to the declaration date; ex-date + 30 days labelled strictly as a modelling assumption.
  - D17: Wilcoxon (pseudo-median) and bootstrap (mean) estimands distinguished; regime wording changed to "overall LSTM superiority with positive point estimates across sufficiently sampled regimes".
  - D24: power simulation calibrated for mean and pseudo-median under symmetric and skewed effects; W-only, B-only and joint rates; N raised from 200 to 1,000 with Monte Carlo intervals; sufficiency rule uses the lower Monte Carlo limit.
  - Cost model: Zerodha named as reference broker; zero-brokerage assumption explicit; universal statutory/regulatory/exchange charges separated from broker-dependent ones.
  - GenAI checker described as a numerical and citation consistency checker, not a hallucination detector; test suite specified.
  - Register: D18, D19, D20, D22, D25, D26, D27 approved; D17, D21, D24 conditional; D23 approved with conditions; D28 conditional; D29 unresolved; new D30, D31.
- **v0.5.1 (2026-11-10)** — D32 approved and recorded: hybrid storage (SQLite for normalized metadata and provenance via built-in `sqlite3`, no ORM, no new dependency; Parquet for price time series). Added architecture rule 7, folder entries (`db.py`, `schema.sql`, `data/atrp.sqlite`, `docs/database_design.md`, `docs/report_evidence/`), `db.py` interface, and the M1 must-have line. New design document `docs/database_design.md` (ER diagram, DDL, normalization, schema management, tests DB-01–DB-14). Schedule effect: about +30–45 min in Module 1. No other methodology or scope change.
- **v0.5.2 (2026-11-10)** — Planning corrections; no approved architecture, schema or frozen methodology changed:
  - **Schedule:** Module 1 re-estimated at ≈ 3.4–4.2 sessions (was 2); new day-by-day plan (§9.3) with Module 1 on Days 2–5, freeze + M2 on Day 6, M3 on Day 7, M4 on Day 8, pipeline + preregistration on Day 9, protected GenAI Days 10–12, H1/H2 review + dashboard + freeze Day 13. Workload table and trade-offs added; the minimum viable path depends on D31, D35 (b), D36 and D37.
  - **Milestones:** A Day 6, B Day 9, E Day 12, C+F Day 13.
  - **LSTM gate:** re-estimated at three sessions (≈ 7.5 h, incl. power-simulation coding); possible only if work through Day 9 is done by the end of Day 6; M7 treated as unavailable unless demonstrated. Statistical rules unchanged.
  - **Consistency:** Phase 0 = Stages A, B, E; Stages C–D and the power simulation conditional on the gate; live-provider acceptance only if a provider is configured, otherwise mock round trip; D31 added to §0; D5 says Python 3.11 mandatory; §7 rewritten (Phase 0 / Module 1 / freeze); demerger wording aligned with default exclusion.
  - **Restored sections:** §3 base interfaces, §4 setup, §5 dependency stages, §8 validation plan, §9.4 GenAI design (all previously referenced but missing).
  - **Cost model clarifications:** provenance labels (`primary_verified`, `secondary_only`, `substituted_schedule_a`); GST base excludes the GST-inclusive DP charge; cost scale covers every component. NSE rate rule left open.
  - **Interface fixes:** ledger includes `dividend_receivable`; outcome labels match §6.6.
  - **Database design (`docs/database_design.md`):** append-only claim corrected to "intended, not enforced by v1"; BCNF section corrected (nullable `isin` and `parquet_path` are nullable unique identifiers, not candidate keys); derived-attribute wording corrected; D33 (triggers) and D34 (`dataset_file`) documented as proposals only.
  - **New decision IDs:** D33–D37 (proposals); D30 and the D28 gate revised.
- **v0.5.3 (2026-11-10)** — Decisions and D31 findings recorded; documentation only (no install, no schema change, no implementation):
  - D30 approved (overrun absorbed, up to +5 h); D34 deferred (JSON manifests first, §8.2); D33 and D35 still awaiting approval; D36/D37 planned scope awaiting explicit confirmation.
  - D31 completed: GDELT 2.0 as the primary historical news candidate (from Feb 2015; observation timestamps; filtered feasibility test before any bulk download); IIT Roorkee collection as a supplementary 2015–2016 source (CC-BY 2.5 IN; observed-time semantics; not exclusively financial); IN-FINews (2025) only after verification; official NSE sources for exchange and statutory charges, Zerodha only for broker-specific items; RBI auction-wise 91-day T-bill yield (§8.1, §6.1, §6.3, §6.4).
  - NSE transaction-charge rule resolved: the official NSE rate in force on the freeze date.
  - **D38 opened:** missing news is not neutral sentiment. The draft rule "no news counts as neutral" is withdrawn from §6.6.1; a replacement rule must be approved before Day 9.
  - Day 5 now contains the GDELT feasibility test with a go/no-go decision; coverage must be measured, not assumed.
- **v0.5.4 (2026-11-10)** — Decisions recorded; documentation only (no implementation, no database created, no installs or tests):
  - **D33 approved:** SQLite triggers blocking UPDATE and DELETE on `download`, `constituent_snapshot`, `snapshot_member`, `validation_run` and `anomaly`. Folded into schema v1 (no database exists yet), with tests DB-15 and DB-16. Implemented in M1a only when authorised. Updated in §0, §7, §9.2, §9.3.1, §9.3.2, §10.
  - **D39 approved (new):** commands use `.\.venv\Scripts\python.exe` directly; the PowerShell execution policy is not changed. §4 step 3 withdrawn.
- **v0.5.5 (2026-11-10)** — Documentation only:
  - D33 status changed to implemented (M1a; DB-15/DB-16 pass).
  - Header status line updated: execution has started.
  - **D40 approved (new):** constituent-list source and acquisition method for M1b (§0).
- **v0.5.6 (2026-11-10)** — **D41 approved (new):** the universe-reduction fallback rule (audit C3), decided before the full price download and before any results (§0, §6.6.1, §10). The `universe_reduction` section was added to `config/settings.yaml`, and the selection order was frozen in `config/universe_order.yaml`. No other methodology changed.
- **v0.5.7 (2026-11-10)** — **D35 approved: option (d).**
  - **Dependency:** `exchange_calendars==4.13.2` installed after explicit approval, pinned, and smoke-tested on pandas 3.1.1.
  - **Reference:** XBOM, cross-checked against the downloaded data and NSE circulars within a 20-minute time box.
  - **Records:** every disagreement and finding, with its resolution and evidence, is in `config/calendar_reconciliation.yaml`. Only NSE primary evidence changes the calendar.
  - **Unchanged:** no schema change, and `market_holiday` stays unused. §0, §5 (Stage A row), §10.1 and §10.2 were updated.
- **v0.5.8 (2026-11-11)** — **D42 recorded** (M1d decisions, §0, §10.1).
  - TMPV is excluded from the research universe through a committed exclusions file; the research universe is 49 stocks.
  - The bhavcopy check found unrecorded Yahoo adjustments in 11 instruments (`docs/data_sources.md` §4.4). How to treat them is an open decision (§10.2). No methodology was changed.
- **v0.5.9 (2026-11-11)** — **D43 approved and implemented** (§0, §6.6.1 draft, §10.1, §10.2).
  - **Boundaries:** located with 96 NSE files.
  - **Evidence:** 7 boundaries verified with NSE primary circulars; the others excluded by Option C.
  - **Outputs:** verified execution prices plus separate signal prices; 7 exclusion windows.
  - **D30 extended** to rights issues (approved).
  - **Pending individual approval:** two split/bonus ratio corrections and one newly found rights issue (ADANIENT 2025-11-17).
  - **Follow-up (2026-11-11):** the three were approved individually and applied.
    - Verification now uses all 129 official files.
    - New finding: ADANIENT has a partial Yahoo rights adjustment → Option C → ADANIENT fails D41 (decision pending).
    - The constancy tolerance was corrected to the approved 0.5%.
    - D41 preview: 48 of 49.
- 2026-11-11 — v0.5.10: **D44** recorded (M3 engine decisions M3-1…M3-7, approved by the student; recorded only, not implemented). §0 row, §6.2.2/§6.2.3 cross-references, §10.1 row, D21 note, §10.2 buy-and-hold item resolved. No code, schema, data or execution output changed.
- 2026-11-11 — Label decision (student-confirmed): **M1g — news module** (previously labelled M1f here), **M1f — symbol-history investigation**. Updated the §9.3.1 workload row and the §9.3.2 Day 5 row. Label only: no change to scope, schedule, dates or any pending decision.
- 2026-11-11 — v0.5.11: **D45** recorded (the student's four M2 decisions M2-D1–M2-D4, unchanged in meaning) and **D46** recorded (schedule revision, new §9.3.3 with the M2 mandatory criteria M2-A1–M2-A11 and the carry-over rule; §9.3.2 kept as the baseline). §0, §3 contract comments, §6.6.1 pointer, §9.3.1 notes, §9.5 and §9.9 re-dated references, §10.1 rows, §10.2 pending P1–P6, stale title corrected. Documentation only: no code, tests, config (no `strategies.yaml`), schema, data or execution output changed.
- 2026-11-11 — v0.5.11 (continued): LSTM-gate wording corrected after the student found two contradictions in earlier drafts. Schedule arithmetic: S1–S6 Must-have work = 13.5 h (14.0 h with S6's buffer) > 12.5 h in five sessions, so at most two pre-GenAI sessions (S7–S8) can be free; the gate cannot pass under D46, M7 is unavailable and H3 = "not evaluated (time)" (approved by the student). Updated: D28 row, D46 row, §9.3.3 S3 row and LSTM bullet, §9.5 note, heading and criteria 1 and 4, §9.9 Milestone A, §10.2 LSTM-gate row. No acceptance criterion, GenAI session, code-freeze or submission date changed.
- 2026-11-11 — v0.5.12: S1 GDELT feasibility checkpoint (documentation only): verified timestamp field, title start date 2019-09-22, raw-file NO-GO, BigQuery dry-run estimates (0.33 TB / 4.1 GB, not executed) [reclassified by D48 (v0.5.14): user-reported, provenance unverified]; final source decision and A3–A6 pending. No preregistration, hypothesis, eligibility, strategy or schema change.
- 2026-11-11 — v0.5.13: **D47** recorded (§0, §10.1, §10.2 news-source row): R1 conditional GO for GDELT via BigQuery gated by the July 2020 pilot; A3–A6 approved; 2017–2019 gap kept explicit. Documentation only: nothing installed, queried or implemented; no preregistration, hypothesis, eligibility, strategy or schema change.
- 2026-11-11 — v0.5.14: **D48** recorded (§0, §8.1 S1-results note, §10.1, §10.2 news-source row, D47 status cell and sandbox/no-billing wording; correction notes on the v0.5.12 lines): provenance correction after a transcript review — 0.33 TB / 4.1 GB are user-reported with unverified provenance; 0.29–0.39 TB / 3–5 GB are Claude's sample-file estimates; schema, partitioning, sandbox and no-billing status are user-reported; no BigQuery dry run, API call, OAuth authentication or query has been verified. D47 (conditional GO, pilot gate) unchanged. Full extraction is not authorised. Documentation only: no methodology, architecture, preregistration, code or config change.
- 2026-11-14 — v0.5.19 (status record): **Milestone A approved by the student** (D27 gate; S3, ahead of its Sun 15 slot under D49), with X deferred (E3) and the D51 F3 limitations open. Recorded in §0 D51/D52 status cells, §7 acceptance note, §9.9 and §10.1 D51; decision texts unchanged. The S4/M3 prerequisite is met; commit remains a separate student decision. No methodology, configuration or scope change.
- 2026-11-14 — v0.5.19 (documentation correction, student-approved after the read-only Day 9 audit): current Day 9 references aligned with D49's S6 date (Wed 18 Nov; originally Day 9, Thu 19 Nov) — preregistration commit (§7 terminology and checklist note), pipeline launch and dry run (§9.6, §9.8 R2c), and the D38 and H3 qualified-support deadlines, which still mean "before the preregistration commit" (§0 D38 row, §6.6.1, §10.1 D38, §10.2 H3 logic and D38). §9.3.2, §9.3.3, §9.5, §9.7, the §9.8 Day column, decision records and change-log history unchanged. No decision, rule, methodology or configuration change.
- 2026-11-14 — v0.5.19 (documentation correction, student instruction): current D29 timing references aligned with the approved D49 schedule (§9.3.4: D29 decided in S6, Wed 18 Nov) in §0 D29 row, §9.1 item 4, §9.6 LLM-provider row, §9.8 R4, §10.1 and §10.2; the original "Day 9 (19 Nov)" is kept in each as history; §9.3.2 and §9.3.3 (superseded schedules) unchanged. No decision, methodology or configuration change.
- 2026-11-18 — v0.5.31: owner decisions recorded — D29 mock-only, D38 option (a), D58 (hybrid synthetic-only under Path B), D59 (baseline-only experiments under Path B); R6 owner-confirmed; S6 → S8 carry-over (§9.3.4, §9.6); Milestone B Path B review basis (§9.9) and H3 qualified-support status (§10.2: not applicable to this submission); preregistration timing moved to S8 in §7; §9.6 H1/H2 pipeline-failure row and §9.8 R2c marked not applicable to this submission under Path B, with the D59 baseline-only dry run and pipeline carried to S8 (original S6 wording kept as history). §6.6.1 option texts kept verbatim. No configuration, seed, code or data change.
- 2026-11-20 — v0.5.35 (status record): **Milestone B approved by the owner** (D27 gate; carried from S6 to S8; reviewed 2026-11-20 on the Path B basis from a one-page summary). Recorded in the §9.9 Milestone B bullet and the version line. Documentation only: no change to the preregistration, frozen configuration, §6.6, code, tests or interfaces; D58/D60 unchanged.
- 2026-11-20 — v0.5.34: owner decision **D60** (D58 deferred until after the 25 Nov 2026 submission) recorded in §0 (new row; D58 status cell, earlier status kept) and §10.1 (D58 note; new D60 row). D58 decision text unchanged. Documentation only: no change to the preregistration, frozen configuration, §6.6, code, tests or interfaces.
- 2026-11-19 — v0.5.33: owner decision (preregistration review, decision 1, option (a)) recorded — D59 baseline at **Schedule A 1× only**; 0× and 2× cost-sensitivity runs **not run** in this submission. Dated notes added to §6.1 (Sensitivity) and §9.2 (M4 row); the original 0×/1×/2× plan text is kept. No change to Schedule A values, cost arithmetic, frozen configuration or other methodology.
- 2026-11-19 — v0.5.32: owner decisions of 2026-11-19 recorded — **D36 and D37 confirmed with the Path B scope** (option (a)) in §0, §9.2 (M8, M9 rows), §9.4 (tool table, evaluation) and §10.1; **Day 13 / Milestone C+F** Path B wording added in §9.3.4 and §9.9 (original wording kept). Status corrections from existing records: §10.1 D17 (H3 qualified-support logic not applicable, D51), D45 (P1–P5e by D50, implemented `2b5de2c`; P6 by D57), D50 (P6 by D57), §10.2 pre-Phase-0 row (nothing open). No methodology, configuration, criterion, preregistration or code change.
- 2026-11-18 — v0.5.30: **D57** (P6 evaluation start, owner decision) recorded in §0, §6.6.1, §10.1 and §10.2, with current-state notes in §3 (interface comment) and the §6.6.1 strategy note; based on the read-only 49-stock recomputation of 2026-11-18, which matched the 17 Nov check. The original P6 option text in §10.2 is kept as history. No configuration, seed, code, data or other methodology change.
- 2026-11-18 — v0.5.29 (documentation correction, owner-authorized): Path B (E3 outcome, owner decision 2026-11-18) recorded in §0/§10.1 D49, §6.6.1, §9.3.4 E3 and §10.2 X; §6.6.1 "X fixed at the end of Phase 0" corrected to the D49 E3 timing (original timing kept as history); header version corrected (it still read v0.5.24). No hypothesis definition, eligibility rule, X value, methodology or configuration change.
- 2026-11-18 — v0.5.28: §6.6.7 implementation note (replicate statistic and percentile bounds, owner decisions S6-B1–S6-B12; `atrp.analytics.bootstrap_bounds`, synthetic tests only under Path B). > 1 % affected replicates stays "flagged as a limitation". No seed, no configuration; D24 Conditional. (Entry added with v0.5.29; the v0.5.28 version line was written on the same day.)
- 2026-11-18 — v0.5.27: §6.6.1 Wilcoxon edge-case rules (all-zero p = 1.0 with special status; Holm placeholder 1.0 for missing p-values, family of 3 kept) recorded and implemented.
- 2026-11-18 — v0.5.26: §6.6.1 Wilcoxon implementation decisions recorded (owner-approved); implemented in `atrp.analytics.wilcoxon`; `scipy==1.17.1` added to `requirements.txt`. Experiment permutation seed not selected.
- 2026-11-18 — v0.5.25: §6.6.6 (4) Sharpe SE formula clarified as the converted annualized form √((1 + SR²/(2P))/T_years) (owner-approved; earlier wording did not state the frequency of SR). Implemented with S5 T1.
- 2026-11-16 — v0.5.24 (status record): S4 (M3) formally accepted by the project owner (verification: 40 acceptance-criterion tests; full suite 1496 passed). Decision wording unchanged.
- 2026-11-16 — v0.5.23: **D56** recorded (§0, §10.1) and implemented (`config/price_corrections.yaml`, `atrp.data.price_corrections`, `scripts/build_execution_prices.py`; new D43 build `d43_execution_20261116T135933IST.json`). Earlier decision wording unchanged.
- 2026-11-16 — v0.5.22: **D55** recorded (§0, §10.1) and implemented (`src/atrp/backtest/inputs.py`); clarification that D55 does not prohibit isolated engine-accounting validation tests (D44 M3-7 (iv)). D41, D42, D43, D44, D51, D53, D54 wording unchanged.
- 2026-11-16 — v0.5.21: M3 implementation status recorded (BacktestEngine, T9–T12, M3-7 implemented and passing; dividend-basis question and TATACONSUM check open). D43, D44, D51, D53, D54 wording unchanged.
- 2026-11-16 — v0.5.20: **D53** (M3 cost rounding) and **D54** (sizing initial candidate) recorded as approved by the student; §0 rows, §6.2.2 cross-reference (original wording kept), §10.1 rows. D44 wording unchanged. No change to Schedule A, frozen configuration, hypotheses or preregistration.
- 2026-11-14 — v0.5.19: **D52** recorded (M5 screener implementation decisions) in §0 and §10.1; same day, D52 updated with the M5 review corrections A–E and open limitations (PROJECT_STATUS known issues 17–18); same day, after the final read-only Milestone A audit (documentation only): D52 status cells record M5 acceptance (not Milestone A approval), the §9 Milestone A checklist notes X deferred under D49 E3, and the stale §10.2 rows (rights/demerger inventory, X, demerger periods, LSTM gate, news source) are updated without removing their history. No decision, methodology or configuration change.
- 2026-11-14 — v0.5.18: **D51** recorded (S3 freeze decisions, D28 gate outcome, F1, F3 with M3 restrictions) in §0 and §10; D28 status cells updated. Milestone A approval pending. No change to methodology, configuration, tasks or acceptance criteria.
- 2026-11-14 — v0.5.17: **D49** recorded (student decisions E1–E3 on the re-plan assessment): §0 and §10 register rows, new §9.3.4 (approved dates, reconciliation, E2/E3, carry-over), §9.9 milestone dates. §9.3.3 kept as the previous schedule. No change to tasks, hours, acceptance criteria, methodology, hypotheses or the preregistration plan.
- 2026-11-13 — v0.5.16: **D50** recorded (student decisions at the M2 opening gate): P1–P5e as recommended; Bollinger(20, 2σ) entry below lower / exit at or above middle confirmed; `config/strategies.yaml` strategy section only (screener rule at S3); new `atrp.data.signals` loader (signal-only, unverified blanked); unverified gaps = missing rows (D44 M3-4). Updated §0, §3 contract comment, §6 strategy note, §10.1, §10.2 P1–P5e rows. P6 stays pending (S6). D49 reserved for the schedule decision. Documentation and config draft only; no code.
- 2026-11-13 — v0.5.15: D47 status cell in §0 updated to record the A3 install, the A4 implementation and the pilot-gate hardening (`docs/data_sources.md` §8.6). D47's decision text, acceptance criterion (exact match or every difference explained), caps, window and preregistration are unchanged. Schedule: the S1 overrun is recorded in PROJECT_STATUS.md with a proposed re-plan awaiting the student's approval; §9.3.3 is not changed.
