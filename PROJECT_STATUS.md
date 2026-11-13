# PROJECT_STATUS.md

_Last updated: 2026-11-13 — by: Claude Code (Windows session) — Current phase: **Module 1 in progress — M1a and M1b (instruments + constituent snapshot, `data/atrp.sqlite` created) complete and **approved by the student (2026-11-10)**; universe-reduction fallback rule approved as **D41** and implemented (config + frozen order). **M1c complete (2026-11-10): provider, Parquet cache, provenance, full download 51/51 ok, adjustment investigation. **Approved by the student (2026-11-10).** **D35 approved (option d) and implemented: XBOM + NSE cross-check, 57 calendar tests pass. **M1d complete (2026-11-11):** unadjusted reconstruction, corporate-action table, bhavcopy check (28/28 files), TMPV excluded (option C, D42); 334 tests pass. **M1d approved by the student (2026-11-11).** **D43 (Yahoo hidden adjustments: Option B with C fallback) implemented 2026-11-11:** The 3 individual approvals (BAJFINANCE and BAJAJFINSV k = 10, ADANIENT 2025-11-17 rights) were applied 2026-11-11: 58/66 periods verified, 7 windows, D41 48/49, 395 tests pass. ADANIENT: student decided 2026-11-11 to keep it out under Option C. It stays in the 49-stock research universe, D41-ineligible (`config/d41_eligibility.yaml`): **D41-eligible pool = 48**. Verification-rule consistency re-checked on all 66 stock-periods; 404 tests pass. **M1e complete (2026-11-11):** 51 validation runs + 1,086 anomalies recorded in SQLite after a dry run and the student's approval; `docs/validation_report.md`; 456 tests pass. **M1e approved.** **M1f (symbol-history investigation, student label) complete 2026-11-11:** `config/symbol_history.yaml`; ETERNAL and HDFCBANK equal official closes on every file; **SHRIRAMFIN outcome C2** — unrecorded Yahoo rights adjustment (ex-date 2020-07-09) found; the four D43 changes were **approved and applied 2026-11-11** (67 periods / 59 verified, 8 windows, D41 49/48 unchanged); 484 tests pass. **D45 (four M2 rule decisions) and D46 (schedule revision) recorded 2026-11-11 — documentation only; P1–P6 pending.** **S1 (M1g news) in progress, paused at a decision point (2026-11-11):** raw GDELT bulk download NO-GO (student decision); BigQuery route **not yet validated** — 0.33 TB (full window) and 4.1 GB (July 2020) are user-reported figures with unverified provenance, and no BigQuery dry run, API call, OAuth authentication or query has been verified (**D48**, corrected 2026-11-11); 514 tests pass; S1 code committed (`c96e357`). **D47 approved 2026-11-11:** conditional GO for GDELT via BigQuery (2019-09-22..2026-11-09), gated by the July 2020 pilot; A3–A6 approved; remaining news work in the Thu 12 Nov S1 session (student chose to work ahead on Wed 11 Nov evening). **A4 extractor implemented and tested offline, uncommitted; A3 (option a) installed and verified 2026-11-11** (python-dateutil 4.0.0 → 2.9.0.post0 approved; `pip check` clean; 663 tests pass); no Google authentication, no BigQuery query; pilot not run. **2026-11-13:** D48 committed (`574d5f4`). A4 pilot gate hardened: D47 acceptance is an exact match or every difference explained; the comparison report is hash-bound; the student writes the approval record by hand; login and the runner need an execution permit. Final safety corrections: caps and job log enforced in the runner; C1 compares raw columns; registry-checked permits; isolated tests; line-ending-stable hashes; a fix for a crash in the comparison script; strict job-log validation; a cross-process budget lock; a line-ending-stable `news.yaml` check. 753 tests pass. Pilot not run; M1g **not complete**. **S1 overran; M2 was then implemented and verified later on Fri 13 Nov (U0–U8: D50, `src/atrp/strategies/`, `atrp.data.signals`; all mandatory criteria M2-A1–M2-A11 met; 1087 tests pass; student acceptance pending; not committed). The D49 re-plan proposal (RESUME HERE) predates this and is not approved.** **2026-11-14:** Google Cloud project `atrp-gdelt-sandbox` (user-reported: created 2026-11-13, no billing account); November query usage 0 (user-reported Console check); `.env` configured and OAuth sign-in completed (token outside the project). Duplicate-aware, English-stream-scoped pilot comparison implemented (strict duplicate rule; `docs/data_sources.md` §8.6); 1102 tests pass. **BigQuery dry run and July 2020 pilot extraction still pending; full extraction not authorised.**_
**Hard deadline: Wed 25 Nov 2026** · Availability: **2–3 focused h/day (one ~2.5 h session)** · Code freeze: end of 23 Nov session · Reserved: 24–25 Nov
**Extra capacity approved (2026-11-10):** overrun of ≈ 3.5 h absorbed; **up to 5 additional hours**, used first for Module 1 and the freeze (Days 2–6) · **Banked slack so far:** 0.0 h; **slip (2026-11-13): S1 overran by one session and S2 did not run; the proposed re-plan uses both buffer sessions (RESUME HERE, awaiting approval)** (updated after every session; the LSTM gate cannot pass under D46 (S1–S6 need at least 6 of the 8 pre-GenAI sessions); status recorded at Milestone A, S3)

## Schedule tracker (Days 0–4: original PLANNING §9.3.2 plan, completed; from S1: revised schedule PLANNING §9.3.3, D46. Assumes D31, D35 (d), D36, D37)

| Day | Date | Session task | Planned h | Milestone | Status | Hours used | Notes / slip |
|---|---|---|---|---|---|---|---|
| 0 | Tue 10 Nov | Plan sign-off; D31 research if approved | — | — | In progress | — | v0.5.2 drafted |
| 1 | Wed 11 Nov | **Phase 0:** setup, Stages A, B, E, skeleton, tests, first commit | 2.5 | Phase 0 go-ahead | **Complete** (run Tue 10 Nov) | student to record | Done a day early. Execution policy resolved by D39 (not changed); long paths still open (Known issue 15). Commit `71de27c` |
| 2 | Thu 12 Nov | M1a SQLite schema + DB tests; M1b instruments | 2.5 | — | **M1a complete** (run Tue 10 Nov); M1b done in a later session the same day (see Day 3) | student to record | Session scoped by the student to the database only, so "M1b start: instruments" moves to Day 3. One approved schema correction (date checks `=` → `IS`) |
| 3 | Fri 13 Nov | M1b constituent snapshot; M1c provider, adjustment investigation, cache, provenance; full download (unattended) | 2.5 | — | **Complete** (M1b + M1c run Tue 10 Nov evening) | student to record | M1b: snapshot 1 (50 + `^NSEI`), `data/atrp.sqlite` created. D41 recorded. M1c: full download 51/51 ok (2014-01-01 → 2026-11-09); adjustment investigation in `docs/data_sources.md`. 226 tests pass |
| 4 | Sat 14 Nov | M1d reconstruction + corporate actions; M1e calendar + validation + anomalies | 2.25 | — | **Complete** — M1d (Tue 10 – Wed 11 Nov), M1e (Wed 11 Nov) | student to record | M1e: 51 runs, 1,086 anomalies (holiday / missing session / missing value distinguished), report `docs/validation_report.md`. M1d: 43 events, 0 check issues; bhavcopy 1,207/1,326 within 0.5% (39/49 research stocks exact on all sampled dates); unrecorded Yahoo adjustments in 11 instruments (decision pending); TMPV excluded |
| S1 | Thu 12 Nov | **M1g news module:** GDELT feasibility → go/no-go; entity mapping; `effective_session`; manifest; FinBERT scorer; scoring (unattended) | 2.5 | — | **In progress** (run Wed 11 Nov): feasibility test, alignment, matcher and scorer done (committed `c96e357`); **D47: conditional GO, A3–A6 approved**; remaining work (BigQuery extractor, July 2020 pilot, report; then full extraction + scoring only after the pilot report) in the Thu 12 Nov S1 session (A6). **Worked ahead Wed 11 Nov evening:** A4 extractor + pilot-compare script + 149 offline tests done (663 pass); A3 installed + verified (option a; 663 pass); no authentication, pilot not run. **Thu 12 – Fri 13 Nov:** D48 review and commit; read-only audits; pilot-gate fix, hardening, final safety corrections and audit corrections (753 pass); no Google step. **Not complete:** pilot, full extraction, scoring | student to record | D46: was Day 5. Raw-file bulk route NO-GO; BigQuery 0.33 TB / 4.1 GB user-reported, provenance unverified (D48); S3 reserve and S7 not booked; see RESUME HERE |
| S2 | Fri 13 Nov | **M2 (standalone):** opening gate (P1–P5e decided; strategy part of `strategies.yaml` approved), then mandatory criteria M2-A1–M2-A11 | 2.5 | — | **Complete — all M2-A1–M2-A11 met; student acceptance pending (run Fri 13 Nov, after the S1 safety work):** opening gate D50; `config/strategies.yaml` approved; U1 contract, U2 indicators, U3 rules, U4 missing data, U5 config loader, U6 signal integrity, U7 signal loader + real-data contract check (incl. the reporting correction), U8 final run 1087 passed; not committed | | D46: was shared with the freeze on Day 6. Re-plan proposed (RESUME HERE), not yet approved |
| S3 | Sat 14 Nov | **Methodology freeze:** Schedule A, `y_bar`, primary regimes, final `strategies.yaml` (screener rule), X | 1.5 total (1.0 h unallocated) | **A** + LSTM-gate status | Not started | | D46 |
| S4 | Sun 15 Nov | M3 ledger, sizing, costs, fills, corporate actions; D44 rules; T9–T12; M3-7 test | 2.5 | — | Not started | | D46: was Day 7 |
| S5 | Mon 16 Nov | M4 metrics, regime slicing, one-stock backtest, statistics (start); 0.25 h carries into S6 by design | 2.5 | — | Not started | | D46: was Day 8 |
| S6 | Tue 17 Nov | Statistics finish; P6; hybrid; experiment scripts + dry run; **preregistration commit**; pipeline (unattended); **D29 decided** | 2.0 (+0.5) | **B** | Not started | | D46: was Day 9 |
| S7 | Wed 18 Nov | Buffer: carry-over only (not LSTM) | 0 planned | — | Not started | | D46 |
| S8 | Thu 19 Nov | Buffer: carry-over only (not LSTM) | 0 planned | — | Not started | | D46 |
| 10 | Fri 20 Nov | **GenAI 1 (protected):** LLM layer, mock, adapter (if D29), tools | 2.5 | — | Not started | | |
| 11 | Sat 21 Nov | **GenAI 2 (protected):** agent, consistency checker + tests, Research Assistant page | 2.5 | — | Not started | | |
| 12 | Sun 22 Nov | **GenAI 3 (protected):** LLM report, Reports page, 10-question evaluation | 2.5 | **E** | Not started | | |
| 13 | Mon 23 Nov | H1/H2 outcome review; dashboard core pages + M5; end-to-end; **code freeze** | 2.5 | **C+F** | Not started | | |
| 14 | Tue 24 Nov | Reserved: tests, fixes, documentation | — | — | Not started | | |
| 15 | Wed 25 Nov | Reserved: presentation, demo, **submission** | — | — | Not started | | |
| L1–L3 | Before 20 Nov only | M7 LSTM — needs three free sessions before 20 Nov after S1–S6; under D46 at most two (S7–S8) can be free, so the gate cannot pass | 7.5 | — | Expected not to run (D46 arithmetic) | | H3 = not evaluated (time) |

Status values: Not started · In progress · Blocked · Awaiting approval · Complete · Slipped (see notes) · Not run (gate failed).

## Modules and scope tiers (PLANNING §9.2)

| Module | Tier | Status | Tests (Windows) | Notes |
|---|---|---|---|---|
| M1 Data Layer | Must-have | In progress — M1a, M1b, M1c, D35, M1d, D43, M1e, M1f (symbol history) done; SHRIRAMFIN D43 correction applied; M1g news module in progress (S1: feasibility evidence recorded; source decision pending) | 514 tests pass (2026-11-11) | incl. SQLite metadata store (D32; design in `docs/database_design.md`); D33 triggers **implemented** (schema v1, DB-15/16 pass); D34 deferred; calendar per D35 (implemented); corporate actions per D42 (TMPV excluded); one historical news source; demerger periods excluded by default |
| M2 Strategy Engine | Must-have | Complete — all M2-A1–M2-A11 met; student acceptance pending (U0–U7 approved; U8 final run 1087 passed) | — | D45 and **D50** recorded; `config/strategies.yaml` approved; code `src/atrp/strategies/` (base, indicators, rules, config) and `src/atrp/data/signals.py`; 334 M2 tests; not committed |
| M3 Backtesting Engine | Must-have | Not started | — | Schedule A (Zerodha reference); Schedule B = Should-have |
| M4 Risk & Regime | Must-have | Not started | — | primary regimes; robustness = Should-have |
| M5 Screener | Must-have | Not started | — | table on the Overview page if D37 is approved |
| M6 Sentiment + Hybrid | Must-have | Not started | — | H1/H2 via the unattended pipeline launched on Day 9 |
| M7 LSTM Predictor | Should-have, gated | Not started | — | treated as unavailable; H3 = "not evaluated (time)" unless the gate passes |
| M8 GenAI Research Assistant | Must-have — core | Not started | — | protected Days 10–12; 4 tools if D36 is approved; mock acceptance if D29 is unresolved |
| M9 Dashboard + LLM Reports | Must-have — core | Not started | — | 5 core pages if D37 is approved |

### Should-have queue (from banked slack only, in order)
1. M7 LSTM + power simulation + H3 (gate) · 2. Regime threshold sensitivity · 3. Cost Schedule B · 4. Real dividend payment dates · 5. Block-length sensitivity; time-varying rf · 6. Retrospective smoothing · 7. Live news · 8. Bhavcopy / holiday-list checks · 9. Extended agent evaluation · 10. Extra GenAI tools (if D36)

### Deferred (future work)
Point-in-time constituents · multi-agent · deployment · hand-modelled demergers · hybrid sensitivity grid · PPT future-scope items.

## Hypothesis status
| H | Status | Outcome | Run ID |
|---|---|---|---|
| H1 | Not evaluated | — | — |
| H2 | Not evaluated | — | — |
| H3 | Not evaluated — expected "not evaluated (time)" (LSTM gate) | — | — |

Allowed outcomes: supported · supported (qualified) · contradicted · inconclusive · inconclusive (sample) · pre-declared inconclusive (power) · not evaluated (time).

## Test status
_Only results actually executed on Windows 11 in PowerShell are recorded here._

| Date | Command | Passed | Failed | Skipped | Notes |
|---|---|---|---|---|---|
| 2026-11-10 | `python -m pytest` (Windows 11 build 26300, Python 3.11.9, pytest 9.2.0) | 46 | 0 | 0 | `tests/unit/test_config.py`: config loader. Output: "46 passed in 1.25s" |
| 2026-11-10 | `.\.venv\Scripts\python.exe -m pytest tests\unit\test_db.py -v` (first run) | 52 | 3 | 0 | DB-09: invalid dates accepted by the approved `date(x) = x` checks (NULL CHECK result passes). Schema correction approved; not weakened |
| 2026-11-10 | `.\.venv\Scripts\python.exe -m pytest -v -p no:cacheprovider` (after the approved fix) | 107 | 0 | 0 | 46 config + 61 DB (DB-01–DB-16 + transaction/rollback/surface checks). Output: "107 passed in 1.88s" |
| 2026-11-10 | `.\.venv\Scripts\python.exe -m pytest -q` (M1b, first run) | 159 | 1 | 0 | Test bug, not a code bug: the "wrong ISIN" used was Infosys's real ISIN, so UNIQUE(isin) fired first. Test corrected; the ISIN-collision case (renamed symbol) added as its own test |
| 2026-11-10 | `.\.venv\Scripts\python.exe -m pytest -q` (M1b, after fix) | 160 | 0 | 0 | 46 config + 61 DB + 53 constituents (`tests/unit/test_constituents.py`: ISIN check digit, ticker mapping, 49/51 rejected, every problem reported, fetch fallback/no-overwrite/IST, atomic load, idempotent reload, no silent instrument update). Output: "160 passed in 2.01s" |
| 2026-11-10 | `.\.venv\Scripts\python.exe scripts\fetch_constituents.py` (real run) | pass | — | — | niftyindices.com HTTP OK; SHA-256 `f5ba4027…44b3` (same as fixture); 50 validated; `data/atrp.sqlite` created (v1, `integrity_check` ok, `foreign_key_check` empty); snapshot 1 = 50 members; instruments equity 50 + index 1 |
| 2026-11-10 | `.\.venv\Scripts\python.exe scripts\freeze_universe_order.py --snapshot-id 1` | pass | — | — | D41: `config/universe_order.yaml` written from snapshot 1 (50 ISINs, seed 20261111), verified on reload |
| 2026-11-10 | `.\.venv\Scripts\python.exe -m pytest -q` (D41) | 197 | 0 | 0 | +37 in `tests/unit/test_universe.py`: frozen D41 config values, order reproducible/hand-checkable/seed-dependent, fixed steps and floor 20, exclusions skipped, nested subsets, hand-edit detection, committed order = recomputation from the fixture. Output: "197 passed in 3.27s" |
| 2026-11-10 | `.\.venv\Scripts\python.exe -m pytest -q` (M1c) | 226 | 0 | 0 | 46 config + 61 DB + 53 constituents + 43 universe (+6: skipped-stock record with rank and reason, predefined reasons only, nested universes with exclusions) + 23 prices (`tests/unit/test_prices.py`, mocked yfinance: fixed options, inclusive end, IST session dates, values unchanged, NaN/duplicates kept, empty/error recorded without file, exact Parquet round trip, no overwrite, SHA-256 tamper and missing-file detection, resume helper, append-only). Output: "226 passed in 3.21s" |
| 2026-11-10 | `scripts\download_prices.py --end 2026-11-09 --only RELIANCE.NS` (acceptance) | pass | — | — | Download id 1: 3,173 rows 2014-01-01..2026-11-09, served tz Asia/Kolkata, yfinance 1.8.0 |
| 2026-11-10 | `scripts\download_prices.py --end 2026-11-09` (full) | 50 ok + 1 skipped | 0 | — | 51/51 `ok` rows (ids 1–51), 0 empty, 0 error; 51 Parquet files, 7,094,262 bytes; `integrity_check` ok. The first background attempt never started: the log folder `data\manifests` didn't exist yet. Created, then re-run |
| 2026-11-10 | `scripts\investigate_adjustment.py` (offline, SHA-256-verified) | pass | — | — | 43/43 split/bonus events show Close already split-adjusted; 869/869 `adj_close/close` change points on dividend ex-dates and none elsewhere. Details in `docs/data_sources.md` §2.3 |
| 2026-11-10 | D35 smoke: `pip install exchange_calendars==4.13.2` + XBOM probe on pandas 3.1.1 | pass | — | — | 3,161 XBOM sessions 2014-01-01..2026-11-09; weekends/holidays closed; XBOM has no special sessions (Muhurat/Budget/DR Saturdays all closed) — limitation handled by reconciliation; one library-internal `Pandas4Warning` |
| 2026-11-10 | `scripts\reconcile_calendar.py` | pass (exit 0) | — | — | 14 disagreements, all reconciled; 8 NSE-check findings; calendar 3,173 sessions (3,161 + 12 evidenced special); 6 open items; calendar registered as `data_source` id 3 |
| 2026-11-10 | `.\.venv\Scripts\python.exe -m pytest -q` (D35) | 283 | 0 | 0 | +57 `tests/unit/test_calendar.py` (weekends, NSE holidays from circulars, Muhurat + special sessions, closures, open items unchanged, reconciliation rules: evidence required, only NSE primary changes the calendar, XBOM-status consistency, consensus cross-check). First run: all passed. Output: "283 passed in 4.89s" |
| 2026-11-11 | `.\.venv\Scripts\python.exe -m pytest -q` (S1, M1g) | 514 | 0 | 0 | +27 `tests/unit/test_news.py` (effective_session: ≤15:30 / after 15:30 / holiday / weekend / special session / date-only / UTC→IST / never before availability; entity matcher: whole words, longest alias wins, weak aliases only with India location, config rules, committed config = 49 research stocks; GKG 2.1 parsing incl. malformed-line counting) + 3 `tests/integration/test_finbert_scorer.py` (3 fixed sentences: labels positive/negative/neutral, bit-identical re-run, Phase 0 values within 5e-4; batch = single within 1e-5; empty text rejected, never scored neutral). Each new file passed on its first run (27 in 1.02s; 3 in 36.98s). Output: "514 passed in 29.38s" |
| 2026-11-11 | A3 option (a): `pip install "google-cloud-bigquery==3.47.0" "google-auth-oauthlib==1.5.0" "python-dateutil==2.9.0.post0"`; `pip check` before/after | pass | — | — | Before: "No broken requirements found.", lock = freeze (93). Installed 18 new packages + python-dateutil 4.0.0 → 2.9.0.post0 (approved); freeze diff exactly these; after: "No broken requirements found." (111); imports OK; lock regenerated, 0 differences. No authentication, no BigQuery call |
| 2026-11-11 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (after A3 install) | 663 | 0 | 0 | Same count as before the install; 0 fix cycles. Output: "663 passed in 43.33s" |
| 2026-11-11 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (D47 A4 extractor) | 663 | 0 | 0 | +146 `tests/unit/test_gdelt_bq.py` (strict config; 87 month chunks, contiguous; SQL bounds + ±1-day partition padding + exact DATE filter; only the 7 dry-run columns read; deterministic SQL SHA; whitespace class = Python `isspace` over all code points; pre-filter recall on title/organization variants for every alias of all 49 stocks; per-query and cumulative cap refusals before execution; `maximum_bytes_billed`; job log append-only and written before download; failed job logged, nothing written; invalid schema/types/DATE/NULL refused; resume skips done months with no BigQuery call; tamper, orphan, partial and changed-pre-filter refusals; no overwrite; A5 stream classification; CLI `--all` refused offline) + 3 `tests/integration/test_gdelt_bq_prefilter_recall.py` (real raw records: 2020-07-15 828/828 and 2025-07-15 316/316 locally matched records pass the emulated SQL pre-filter; pre-filter would return 828 and 316 rows = 0.43% / 0.21% of records). Fix cycle 1: test-code bug (parametrize built a string-typed table at collection). New tests 149 passed in 29.53s; full suite "663 passed in 43.17s" |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider -rs` (M2 U8: final M2 verification, M2-A11; current working tree, HEAD `2a271fd`) | 1087 | 0 | 0 | Output "1087 passed in 107.00s (0:01:47)"; wall clock 108.1 s; no skips. M2 tests 334 = 38 contract + 36 indicators + 50 rules + 35 missing data + 103 config + 32 integrity + 34 signal loader + 6 real data (753 before M2 + 334 = 1087). Checks: all 49 execution files match their manifest; the reference-fixture SHA-256 is pinned and matches; nothing under `data/` written on 13 Nov; frozen/protected files untouched; `config/strategies.yaml` as approved; the fixture generator is not collected as a test; no temporary helper scripts left |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (M2 U7 reporting correction, student-approved) | 1087 | 0 | 0 | The U7 report summed `unverified_rows_blanked` (all SOURCE rows, incl. 4 unverified non-session rows) with session counts, giving 3,177 instead of 3,173 for RELIANCE and BAJFINANCE. The data and the loader output were correct.<br>Correction in `src/atrp/data/signals.py`:<br>• `unverified_rows_blanked` kept and documented as a source-row count;<br>• new `unverified_sessions` and `verified_sessions_without_valid_close`;<br>• the identity calendar sessions = valid closes + unverified sessions + verified sessions without valid close + sessions without source bar is enforced (a violation raises);<br>• blanking moved into `_blank_unverified` (same behaviour) so a test can prove the identity catches an unverified-price leak.<br>Real-data reconciliation repeated (each 3,173 sessions): ADANIPORTS 3,168 + 0 + 0 + 5; RELIANCE 1,609 + 1,559 + 0 + 5 (source unverified 1,563); BAJFINANCE 2,511 + 657 + 0 + 5 (source unverified 661).<br>The strategy-facing frames are **bit-identical** to before (SHA-256 fingerprints of all three equal).<br>Tests: +2 synthetic (every category incl. unverified and verified non-session rows: 15 = 10 + 3 + 1 + 1; the guard fires when blanking is disabled); the real-data test now recomputes the counts from the raw files. Fix cycle 1: my first guard test (a calendar listing a session twice) could not break the identity. Targeted "40 passed in 4.01s" (0 skipped); full suite "1087 passed in 111.27s"; 0 skipped |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (M2 U7: `atrp.data.signals` loader + real-signal contract check, M2-A10) | 1085 | 0 | 0 | +32 `tests/unit/test_signals_loader.py` (synthetic temporary roots) and +6 `tests/integration/test_signals_real_data.py` (**ran, not skipped**). Real data, local only: build `d43_execution_20261111T105517IST` named by `config/d41_eligibility.yaml` (manifest SHA-256 checked).<br>Loader counts, each 3,173 rows → 3,173 calendar sessions with 5 non-session rows excluded and 5 sessions without a bar inserted as NaN:<br>• ADANIPORTS: 0 unverified rows blanked;<br>• RELIANCE: 1,563 blanked;<br>• BAJFINANCE: 661 blanked.<br>Contract only (no returns or metrics): exactly the 5 `signal_*` columns; index = D35 sessions; verified values identical to the file; unverified rows NaN; all 3 strategies × 3 stocks produce validated int64 positions, 0 before the 200th / 15th / 20th valid close, unchanged on sessions without a close.<br>Synthetic tests: only signal columns, values untouched; unverified rows blanked including garbage; non-session rows excluded and missing sessions inserted (never filled); empty file; default manifest from the eligibility file; strategies run on loader output; refused: missing or malformed eligibility, manifest-hash mismatch, missing or unreadable manifest, 0 or 2 entries for a ticker, missing path or hash, absolute or `..` path, missing data file, file-hash mismatch, corrupt Parquet, missing columns, wrong index name, datetime or string index, duplicate or unordered dates, non-boolean or incomplete `verified`, non-float signal columns, non-positive or infinite prices or negative volume on verified rows.<br>Targeted "38 passed in 5.13s" (first run, 0 fix cycles); full suite "1085 passed in 112.57s"; 0 skipped |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (M2 U6: signal integrity, M2-A3..A7) | 1047 | 0 | 0 | +32 `tests/unit/test_strategy_integrity.py`, run through the **unchanged** `atrp.data.signal_integrity` harness with the approved config (strategies built by the U5 loader; the adapter passes only a `signal_close` frame).<br>Fixture: 340 sessions (60-session sine + LCG noise, 7 missing, 25 flat). Entries/exits: MA 2/2, RSI 6/5, Bollinger 5/5.<br>• A3: a jump at t changes target[t], not target[t+1] (all three); integer, same index, no NaN;<br>• A4/A5: `depends_only_on_past` at **every** session of the fixture and of the reference series, plus 3 extra seeds at every 5th session;<br>• A6: `is_scale_invariant` at 0.1 / 3 / 99 on both series;<br>• A7: `positions_match_point_in_time` at every session with splits/bonuses k = 2, 5, 10, 1.5;<br>• margin check: no non-flat decision within 1e-9 of a threshold; exact equalities only on flat windows;<br>• negative controls: a look-ahead strategy, an absolute-level strategy and a shifted strategy are still caught through the adapter.<br>Fix cycle 1: the fixture check found the MA strategy had only 1 exit (90-session cycle too long after its 200-close warm-up), so the sine cycle was shortened to 60 sessions; no source change. Targeted "32 passed in 26.90s"; full suite "1047 passed in 141.58s"; 0 skipped |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (M2 U5: strict strategy config loader, M2-A9) | 1015 | 0 | 0 | +103 `tests/unit/test_strategies_config.py` for the new `src/atrp/strategies/config.py`:<br>• the approved file loads unchanged (SHA-256 recorded, file order, read-only); loading is deterministic; `build_strategies` maps each name to its U3 class with identical positions;<br>• parameter values come from the file (a variant with other values loads; int `num_std` kept as int, not coerced);<br>• refused: missing file, invalid YAML, empty or non-mapping file; unknown top-level keys (incl. `screener`) and missing ones; `schema_version` 2 / "1" / 1.0 / true; `price_input` other than `signal_close`; unsupported, missing or non-mapping strategies;<br>• duplicate keys at top, strategy and parameter level (incl. `long_when`);<br>• every one of the 25 strategy keys required; unknown keys; name bound to its kind;<br>• only implemented semantics: `long_when` (other value, case, bool, null), `tie_target` 1 / "0" / 0.0 / false, `at_readiness`, `seed`, `std_ddof` 1 / 0.0, `entry`, `exit`, `zero_std`;<br>• invalid numbers with the key path in the message: float or string or bool where an int is required, values ≤ 0, fast ≥ slow, warm-up mismatches, RSI bounds, entry ≥ exit, NaN, inf, `num_std` ≤ 0; YAML `'14'`, `.nan` and `no` not coerced.<br>No change to `config/strategies.yaml` (no defect found). Targeted "103 passed in 2.33s" (first run, 0 fix cycles); full suite "1015 passed in 116.58s"; 0 skipped |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (M2 U4: missing data and warm-up, M2-A8) | 912 | 0 | 0 | +35 `tests/unit/test_strategy_missing_data.py`; verification only, **no source change** (the U2/U3 behaviour already met D44 M3-4 / D50 C4):<br>• hand cases for MA, RSI and Bollinger: leading, at-readiness, after-entry, consecutive and trailing gaps; the exit session missing; the first valid session after a gap;<br>• a check that the forward-filled series gives a **different** answer in the three key cases, so the tests can catch a forward-fill bug;<br>• all-missing gives all 0;<br>• approved parameters: first long exactly at the 200th / 15th / 20th **valid** close with no gaps, gaps before, a gap at the would-be readiness session, and consecutive gaps (12 cases);<br>• compaction property on the reference series with 6 seeded random gap masks (10 % + a 6-session run), a gap at each readiness session, and gaps right after every entry and exit: gapped positions equal the compacted positions mapped back with holds; contract validated;<br>• indicators after gaps bit-identical to the gap-free computation, with NaN at missing sessions.<br>Targeted: first run "31 passed"; after adding the discrimination check, 1 failure (my test comment wrongly claimed one RSI case discriminated) → fix cycle 1 (comment corrected, a discriminating RSI case added) → "35 passed in 0.61s". Full suite "912 passed in 83.84s"; 0 skipped |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (M2 U3: trading rules, M2-A2) | 877 | 0 | 0 | +50 `tests/unit/test_strategy_rules.py` (values worked out by hand):<br>• MA level: >, <, == → tie 0 (P1, stateless, not hold); level rule at readiness (P4); missing closes hold and readiness counts valid rows;<br>• RSI: entry on the readiness session; exactly 30 → no entry, exactly 70 → no exit (strict); flat 50 and zero-loss 100 with no effect while flat; repeated entry triggers while long; a fresh trigger needed for re-entry; held through gaps;<br>• Bollinger: close == lower → no entry; close == middle → exit (P3); σ = 0 → no entry, exit while long (P5e); repeated triggers; re-entry; held through gaps;<br>• approved config: 0 before the 200th / 15th / 20th valid close; positions equal a test-side recomputation from the **independent** U2 reference indicators on 2 series (boundary-distance safeguard; both states exercised);<br>• contract: validated output; other `signal_*` columns ignored; deterministic; `exec_close` and `stock_return` refused; a jump at t changes the target at t (no internal shift);<br>• unsupported or inconsistent config values and missing parameters refused.<br>Targeted "50 passed in 0.53s" (0 fix cycles; three hand-calculated expectations corrected in the test before the first run); full suite "877 passed in 83.66s"; 0 skipped |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (M2 U2: indicators, M2-A1) | 827 | 0 | 0 | +36 `tests/unit/test_indicators.py`:<br>• SMA(3/50/200), Wilder RSI(2/14) and Bollinger(20, 2σ, ddof 0) match the **independent** reference `tests/fixtures/m2/indicator_reference.csv` to ≤ 1e-9 on 3 series (358 rows, 7 missing sessions). The reference uses exact Fraction / 60-digit Decimal arithmetic; its generator imports nothing from atrp, numpy or pandas. The CSV SHA-256 is pinned and the generator is re-run in memory to confirm the CSV;<br>• exact checks: flat window gives σ = 0 and lower = middle = upper = close; RSI exactly 50 (flat), 100 (zero loss), 0 (zero gain);<br>• hand-calculated SMA, Bollinger (ddof 0 vs 1) and RSI, including the P5a seed and a missing session;<br>• warm-up at the 200th / 50th / 15th / 20th **valid** close with gaps; never forward-filled;<br>• bit-identical values on truncated history; RSI scale-invariant and SMA scales linearly;<br>• input not modified; invalid input and parameters refused.<br>Targeted "36 passed in 0.57s" (first run, 0 fix cycles); full suite "827 passed in 83.51s"; 0 skipped |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (M2 U1: Strategy contract) | 791 | 0 | 0 | +38 `tests/unit/test_strategy_contract.py`:<br>• valid outputs (any NumPy integer dtype, empty input, datetime index, missing closes allowed as input);<br>• refused outputs: list, ndarray, DataFrame, float, bool, nullable `Int64`, strings, NaN, values 2 and −1;<br>• mismatched index: short, long, shifted by one session, reordered, positional, same days with another dtype;<br>• refused inputs (checked before the strategy body runs): `exec_close`, `stock_return`, `factor_F`, `level_g`, `verified`, `close`; missing `signal_close`; non-DataFrame; duplicate or decreasing index; non-string column;<br>• the strategy works on a private deep copy, so the caller's data is unchanged;<br>• deterministic validation; abstract class; name and params checks; read-only params copy.<br>Targeted "38 passed in 1.40s" (first run, 0 fix cycles); full suite "791 passed in 127.64s"; 0 skipped |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (A3/A4 audit corrections: job-log validation, budget lock, `news.yaml` check, doc wording) | 753 | 0 | 0 | `tests/unit/test_gdelt_bq.py` 235 passed (+18). Covered:<br>• the −1 GB test rewritten to a valid 396 GB entry;<br>• 11 malformed-entry refusals (negative, float, string, bool, missing byte fields, unknown event, missing `submit_id`, orphan completion);<br>• duplicate submission and double completion refused; a null `bytes_billed` falls back to the estimate;<br>• a malformed log blocks execution before any reservation;<br>• a second **real** Python process holding the budget lock → refused before reservation; killing the holder releases the lock; the lock file is kept;<br>• a reservation from an interrupted runner (counted at the full cap) makes the next runner's cumulative check refuse;<br>• `recorded_hash_matches`: LF/CRLF equivalent, content change refused, binary byte-exact;<br>• the comparison script's `_load_reference` accepts a CRLF-converted `news.yaml` with the same content and refuses changed content;<br>• the report's `entity_config` evidence equals the canonical hash and survives a CRLF conversion, while a content change gives `report_invalid`.<br>0 fix cycles. Targeted "235 passed in 12.47s"; full suite "753 passed in 96.83s"; 0 skipped |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (A3/A4 final safety corrections, findings 1–5 + partial report) | 735 | 0 | 0 | `tests/unit/test_gdelt_bq.py` 217 passed. Covered: runner-level enforcement (execute needs a prior dry run of the same SQL, one execution per dry run; an "unlimited" caller cap is clamped to 10 GB and a caller value can only lower it; per-query and cumulative caps refused directly at the runner; the `submitted` log entry is written before execution; a crashed submission counts at its full cap; `extract_month` refuses a non-enforcing runner or a permit for other settings); permit registry (`dataclasses.replace`, `copy.copy` and reconstruction rejected, `deepcopy` impossible, alteration after issue detected, modified SQL and other months' SQL rejected; the Google runner clamps the cap and logs, with a fake client); C1 on raw columns only (raw-column equivalence required; derived-only differences and stored inputs inconsistent with the raw fields not explained); LF/CRLF-equivalent text hashes and byte-exact Parquet hashes; a CRLF checkout keeps authorisation; leftover partial report refused without deletion; command-line tests isolated in temporary roots (refusals at 4 stages × 4 commands; pilot extraction then authorised non-pilot extraction end to end with fakes). `tests/integration/test_gdelt_bq_pilot_compare_offline.py` 2 passed (33.16s; the real comparison script on a pilot stand-in built from the real 2020-07-15 raw files: EXACT_MATCH 828/828 with all raw columns identical for 828 records, 0 SQL-derivation mismatches; one altered raw title → EXPLAINED_DIFFERENCES via C1). Fix cycles: 1 (test code: missing temp folder; deepcopy expectation), 2 (**real bug in `scripts/gdelt_bq_pilot_compare.py` since 2026-11-11**: `Counter.update` on a dict of tuples would have crashed on the first real pilot; fixed). Targeted: "217 passed in 10.40s", "2 passed in 33.16s". Full suite "735 passed in 84.92s" |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (A3/A4 safety hardening) | 706 | 0 | 0 | `tests/unit/test_gdelt_bq.py` now 190 tests (previous gate tests replaced). Offline, using a fake runner and a fake Google client, no network. Covered: exact match; fully explained differences (catalogue C1); unexplained and missing differences → FAILED; hand-edited explanation or verdict → `report_invalid`; acceptance required for explained differences; separate authorisation; approval without the config switch and the switch without approval both refused; modified pilot manifest, pilot Parquet, reference Parquet and manifest, fetch manifest, comparison script, library code, `news.yaml` and BigQuery config each refused; the authorisation switch alone does not invalidate the evidence; report modified after approval; missing evidence; stale report of another extract; missing or malformed approval; approval hash of another report; direct `GoogleBigQueryRunner` / `load_user_credentials` without a permit (no client, no login); a permit cannot be forged through its constructor; `authorise_execution` refuses non-pilot and all-months requests; the pilot permit runner refuses other SQL; the authorised permit covers non-pilot months; CLI refusals before login; CLI pilot path; offline `pilot-status`; the template has both decisions false; no approval record in the repository; caps still apply when authorised. Targeted first run: 1 failed (test-fixture bug: missing `config/` folder), fix cycle 1 → "190 passed in 12.25s". Full suite "706 passed in 109.93s" |
| 2026-11-13 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (A4 D47 pilot-only gate fix) | 682 | 0 | 0 | +19 `tests/unit/test_gdelt_bq.py` gate tests (fake runner, no network): pilot month executes without authorisation; non-pilot refused (dry run and execute) before pilot extraction, after extraction without a comparison report, with a non-PASS report (verdict, 827/829 counts, reference ≠ 828), when a later report is not PASS or the PASS belongs to another extract, and after PASS without `full_extraction_authorised`; every refusal asserts zero dry-run/query/fetch calls; authorised path extracts and caps still apply; CLI `extract --month 2023-05 --execute`, `dry-run --month 2023-05`, `dry-run --all`, `extract --all --execute` refused before login; CLI pilot month reaches `extract_month`. Targeted: first run 1 failed (test-code bug: missing temp subfolder), fix cycle 1 → "23 passed" (19 new + 4 existing matched by `-k`). Full suite "682 passed in 111.85s" |
| 2026-11-14 | `.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` (duplicate-aware pilot comparison, English-stream scope) | 1102 | 0 | 0 | Targeted `tests\unit\test_gdelt_bq.py` + `tests\integration\test_gdelt_bq_pilot_compare_offline.py`: "252 passed in 80.79s" (integration tests ran on the real 2020-07-15 raw files, none skipped). Full suite: "1102 passed in 156.38s". +15 tests over 1087: identical and different-content duplicates, pilot-only matched duplicate, unmatched diagnostic duplicate, raw-side duplicate, C1 refusal for duplicated ids, unchanged non-duplicate verdicts, hand-edited/malformed duplicates sections (4 cases), translated-only duplicate diagnostic, English duplicate blocking; integration: duplicated reference record → FAILED (exit 3), synthetic unmatched duplicate → diagnostic, EXACT_MATCH. One fix cycle (my test expected `approval_invalid`; the existing gate order correctly gives `failed`). Reference SHA-256 unchanged; July 2020 `sql_sha256 32c953f6…2f181` unchanged. No Google or BigQuery call |
| 2026-11-14 | Read-only duplicate audit of the 2020-07-15 reference and raw files (scratch script) | report only | — | — | Reference: 1,104 rows, 828 unique ids, no repeated (id, ticker) pair, all English. Raw: 193,955 records, 193,871 unique ids; 84 ids occur twice, each within one file with different content; none in the 828 reference; none pass the pre-filter emulation (stand-in pilot = 828 rows, 0 duplicates) |
| 2026-11-11 | Offline script smoke (`gdelt_bq_extract.py status`, `extract --all --execute`, `sql --month 2020-07`; `gdelt_bq_pilot_compare.py`) | pass | — | — | status: 0/87 months, 0 bytes billed; `--all` refused (not authorised, exit 1); compare refused (pilot not extracted, exit 1); July 2020 `sql_sha256 50b6acdf…37d3`, `prefilter_sha256 ba0997ef…f489`; no `data/raw/gdelt_bq` or job log created. **No BigQuery call made** |
| 2026-11-11 | `pip install --dry-run` google-cloud-bigquery + google-auth-oauthlib (nothing installed) | report only | — | — | Resolves google-cloud-bigquery 3.47.0, google-auth-oauthlib 1.5.0 + 17 transitive packages, **and downgrades python-dateutil 4.0.0 → 2.9.0.post0** (bigquery 3.47.0 requires `python-dateutil<3`). Keeping dateutil 4.0.0 resolves only to bigquery 2.6.1 + protobuf 7.36.2 → 3.20.3 (worse). Install held for the student's decision |
| 2026-11-11 | `scripts\gdelt_feasibility.py fetch` (unattended) | 288/288 files | 0 | — | 3 UTC days (2015-07-15, 2020-07-15, 2025-07-15), 2,703.8 MB, 639.3 s, 0 errors; files exclusive-created under `data/raw/gdelt_feasibility/`; manifest `gdelt_feasibility_fetch_20261111T123038IST.json` |
| 2026-11-11 | `scripts\gdelt_feasibility.py analyze` (offline) | pass | — | — | Per day: records 356,704 / 193,955 / 148,656; titled 0.0% / 99.8% / 99.9%; V2.1DATE = batch time 100%; matched records 433 / 828 / 316; stocks matched 21 / 38 / 37 of 49; malformed lines 32 / 0 / 0 (counted). Extrapolation (raw files, 4,282 days): ≈ 3.86 TB zipped, ≈ 254 h download. Manifest `gdelt_feasibility_20261111T123047IST.json`; matches Parquet; 50-row precision sample (unlabelled) |
| 2026-11-11 | ~~BigQuery console **dry run** (by the student; sandbox, no billing)~~ **Not a verified run — user-reported figures (D48, corrected 2026-11-11)** | unverified | — | — | As reported in two student messages (07:50:59 and 07:52:32 UTC): full window 2019-09-22..2026-11-09 **0.33 TB**; July 2020 **4.1 GB**; DATE INTEGER, six columns STRING; DAY ingestion-time partitioning on `_PARTITIONTIME`; sandbox, no billing. **Provenance unverified:** Claude made no BigQuery or Google Cloud call; the student does not recall a console dry run; no project ID, job ID or screenshot. Kept here as conversation evidence only; it is not a Windows test result. The 0.29–0.39 TB / 3–5 GB ranges are Claude's sample-file estimates |
| 2026-11-11 | `.\.venv\Scripts\python.exe -m pytest -q` (D43 SHRIRAMFIN correction) | 484 | 0 | 0 | First run after the rebuild: 3 failed, as expected (window table had 7 rows; the independent official-close lookup could not see SRTRANSFIN rows, so the rule re-check and T6 failed). Fixed by using the same strict symbol-history matching in the test lookup (stricter, not looser) and the approved 8th window; + new `test_shriramfin_2020_rights_correction`. Fix cycle 1: my new test wrongly expected no other NaN `stock_return` dates (pre-existing NaN rows exist; covered by `test_stock_return_nan_only_where_required`). Output: "484 passed in 20.79s" |
| 2026-11-11 | D43 SHRIRAMFIN correction: `write_level_reconciliation.py --compare` then `--replace`; `build_execution_prices.py`; `write_d41_eligibility.py --replace` | pass | — | — | Compare: no status change outside SHRIRAMFIN (stop rule not triggered); other stocks only gained samples; g 1e-8 rounding moves for BHARTIARTL and GRASIM. 67 periods (59 verified, 8 excluded). Build `d43_execution_20261111T105517IST.json`: 8 windows; 46 stocks byte-identical; signals/verified/F identical for all 49. D41: SHRIRAMFIN 3,171 → 3,170; 49/48 unchanged. SHA-256: of 501 pre-existing data/config files only the 2 approved config files changed; 51 added; none missing |
| 2026-11-11 | `.\.venv\Scripts\python.exe -m pytest -q` (M1f symbol history) | 483 | 0 | 0 | +21 `tests/unit/test_symbol_history.py` (inclusive contiguous ranges, gap/overlap/open-end rules, symbol AND ISIN required, NSE-primary-only evidence, secondary evidence never matches, strict `match_row` option with default unchanged, committed file) + 6 `tests/integration/test_m1f_symbol_history_real_data.py` (every file matched; ETERNAL/HDFCBANK g = 1; ETERNAL ISIN continuity; HDFCBANK around the amalgamation; SHRIRAMFIN single step at 2020-07-09 = theoretical rights factor; symbol boundaries per circulars). All passed on first run (0 fix cycles). Output: "483 passed in 21.05s" |
| 2026-11-11 | `scripts\check_symbol_history.py fetch` (2 runs) + `check` | pass | — | — | 20 new official files (cap 20), 0 errors, 129 existing reused; 149 files matched for SHRIRAMFIN/HDFCBANK, 64 for ETERNAL; manifests `m1f_bhavcopy_fetch_20261111T095707IST.json`, `…T095930IST.json`, `m1f_symbol_history_check_20261111T095933IST.json`. Preservation: 436 earlier data files unchanged (SHA-256); 27 added (20 bhavcopy, 7 circular PDFs); no D43 config/output touched |
| 2026-11-11 | `.\.venv\Scripts\python.exe -m pytest -q` (M1e, after `--write`) | 456 | 0 | 0 | +44 `tests/unit/test_validation.py` (holiday vs missing session vs missing value, placeholder/weekend/open-item reasons, late listings, special sessions, field checks, duplicates, timezone, ticker, frequency, jumps incl. NaN gaps and explanations, config loader, atomic recording, append-only) + 8 `tests/integration/test_m1e_real_data.py` (every documented M1c/D35 observation; data unchanged; recorded anomalies = recomputation). Before the write: 455 passed, 1 skipped (the recorded-run test). Fix cycles: 2, both in my test code (tuple `**kwargs` helper; download fixture missing `returned_*`; one wrong test expectation). Output: "456 passed in 49.01s" |
| 2026-11-11 | `scripts\validate_prices.py --report docs\validation_report.md --write` | pass | — | — | Runs 1–51, 1,086 anomalies (error 45, warning 596, info 445), all `flagged`; integrity ok, FK check empty; manifest `m1e_validation_20261111T093535IST.json`. Before: dry run + scratch-copy checks (atomic rollback at injected failure 30/51 → 0 rows; second write refused; 436 data files unchanged). After: same 436 SHA-256s; a second `--write` on the real DB was refused (exit 1), counts unchanged. One script bug found by the scratch check and fixed before the real write: the manifest was built after the DB commit and crashed for a report path outside the project |
| 2026-11-11 | `.\.venv\Scripts\python.exe -m pytest -q` (ADANIENT decision + rule consistency) | 404 | 0 | 0 | +5 D41-eligibility unit tests (lists every stock, threshold 252 boundary, reason/flag consistency, coverage), +4 integration (T6 now the approved 0.5% rule only; separate precision monitor with exact-set equality; independent re-check of the verification rule on all 66 stock-periods from raw NSE files; eligibility file = build recount, declared counts 50/1/49 and 48 eligible). First run: all passed. Output: "404 passed in 11.22s"; integration 13/13 ran (none skipped) |
| 2026-11-11 | `scripts\write_d41_eligibility.py` | pass | — | — | `config/d41_eligibility.yaml`: source 50, excluded by decision 1, research 49, D41-eligible 48, ineligible 1 (ADANIENT 243 / 43) |
| 2026-11-11 | `.\.venv\Scripts\python.exe -m pytest -q` (D43 follow-up) | 395 | 0 | 0 | +4 override unit tests (served-ratio match required, no new events, factor change before ex-date only, evidence + approval required), +1 integration test (approved overrides, Option C outcomes). First run: 1 failed — T6's extra "exact within 0.01%" check (stricter than the approved 0.5%) caught JSWSTEEL 2022-09-12 (−0.058%); handled by listing it explicitly as a known deviation rather than loosening the check (fix 1/3). Output: "395 passed in 11.17s" |
| 2026-11-11 | D43 follow-up rebuild | pass | — | — | `build_unadjusted.py` with overrides (43 events, 0 issues; reconstruction changed only for BAJFINANCE/BAJAJFINSV); `write_level_reconciliation.py --replace` using all 129 official files (5,992 observations); `build_execution_prices.py` → `d43_execution_20261111T012018IST.json`: 58/66 verified, 7 windows, D41 48/49; 5 extra NSE files for the ADANIENT check (101/120); all earlier outputs and raw downloads unchanged (SHA-256) |
| 2026-11-11 | `.\.venv\Scripts\python.exe -m pytest -q` (D43) | 390 | 0 | 0 | +29 `test_price_levels.py` (boundary search, T7 windows, reconciliation rules, T8 separation), +20 `test_signal_integrity.py` (T1 point-in-time equivalence for MA/RSI/Bollinger, T2 scale invariance, T3 no look-ahead; harness rejects absolute-level and peeking indicators), +7 `tests/integration/test_d43_real_data.py` (T4 continuity identity, T5 TRENT, T6 exec = official on ≥ 100 out-of-sample stock-dates, T8 on real outputs, window table, SHA-256s). All passed on first run. Output: "390 passed in 8.87s" |
| 2026-11-11 | `scripts\locate_boundaries.py` (2 runs) | 16/16 located | — | — | 82 + 14 = 96 new NSE files (cap 120), 0 errors; ADANIENT bracket contained 2 boundaries (intermediate g detected, follow-up search) |
| 2026-11-11 | `scripts\write_level_reconciliation.py` | pass (2nd run) | — | — | 1st run refused: TRENT latest period had 2 samples (my script ignored the 2026-06-03/04 checks); fixed; 65 periods, 56 verified / 7 excluded_unverified / 2 excluded_pending_approval; every period's g constant within 0.05% |
| 2026-11-11 | `scripts\build_execution_prices.py` | pass | — | — | 49 research stocks, 7 windows, D41 preview 48/49 (BAJFINANCE fails pending approval); manifest `d43_execution_20261111T010656IST.json` |
| 2026-11-11 | Preservation check | pass | — | — | raw downloads 52/52 and M1d outputs 51/51 + corporate-action table unchanged (SHA-256); DB integrity ok |
| 2026-11-11 | `.\.venv\Scripts\python.exe -m pytest -q` (M1d) | 334 | 0 | 0 | +30 corporate actions, +9 bhavcopy, +10 universe (TMPV exclusion in every step, 49-stock universe, invalid exclusions), +2 integration on the real cache (51 rebuilt, 43 events, F only changes on ex-dates, NaN not filled, source untouched, all ex-dates D35 sessions). Fix cycles: (1) fraction check too permissive (denominator 100 → 20); (2) bhavcopy matching by ISIN missed pre-split files (face-value splits change the ISIN) → symbol fallback. Output: "334 passed in 7.16s" |
| 2026-11-11 | `scripts\build_unadjusted.py` | pass | — | — | 51 instruments, 43 split/bonus events, 0 check issues, 869 dividends (all within 1% of the Adj Close-implied value; max 0.077%), 32 possible-split flags (crash days + TRENT 2026-01-01), max F = 99.0 (BEL); manifest `m1d_unadjusted_20261111T000259IST.json` |
| 2026-11-11 | `scripts\bhavcopy_check.py` (2 runs; the second after fix 2, files reused) | 1,207 / 1,326 within 0.5% | 119 | — | 28/28 NSE files; 39/49 research stocks exact on all sampled dates; 6/7 sampled split/bonus events confirmed, BAJFINANCE 2025-06-16 mismatch (k=2 recorded, 10 implied); level mismatches in 11 instruments = unrecorded Yahoo adjustments (decision pending). Volume reported separately (1,207/1,326 within 1%) |
| 2026-11-10 | Investigation downloads | TMCV ok / TATAMOTORS error | — | — | `TATAMOTORS.NS`: not served by Yahoo (download 52, error recorded); `TMCV.NS`: 246 rows from 2025-11-12 (download 53); neither in the snapshot |
| 2026-11-10 | Integration check: `init_db` on a scratch file via the installed package | pass | — | — | 9 tables, 5 indexes, 2 views, 10 triggers; `user_version` 1; `foreign_keys` 1; `integrity_check` ok; `foreign_key_check` empty; `data/` untouched |
| 2026-11-10 | `python scripts\smoke\smoke_stage_a.py` | Stage A pass | — | — | Imports, Parquet round trip, scipy Wilcoxon, real RELIANCE.NS + ^NSEI download (26 rows each, 0 missing) — `docs/environment.md` §3 |
| 2026-11-10 | `python scripts\smoke\smoke_stage_b.py` (run twice) | Stage B pass | — | — | FinBERT loads on CPU; 3 fixed sentences → positive 0.9438 / negative 0.9720 / neutral 0.9215; identical on re-run |
| 2026-11-10 | streamlit headless start + `/_stcore/health` | Stage E pass | — | — | HTTP 200 "ok"; root page HTTP 200; process stopped |

## Environment
| Item | Value | Verified on |
|---|---|---|
| Windows build | Windows 11 Home Single Language 10.0.26300 (64-bit) | 2026-11-10 |
| PowerShell | 5.1.26100.9711 Desktop | 2026-11-10 |
| Python | 3.11.9 64-bit (AMD64), existing `.venv` reused | 2026-11-10 |
| Git / VS Code | Git 2.54.0.windows.1 / VS Code 1.145.2 x64 | 2026-11-10 |
| pip | 26.3 (upgraded from 24.0) | 2026-11-10 |
| Key packages | pandas 3.1.1, numpy 2.4.6, pyarrow 26.0.1, scipy 1.17.1, scikit-learn 1.9.1, yfinance 1.8.0, torch 2.15.0+cpu, transformers 5.22.2, streamlit 1.67.0 (full list: `requirements-lock.txt`) | 2026-11-10 |
| Stages verified | **A, B, E pass**; C–D not run (LSTM gate) | 2026-11-10 |
| SQLite version (bundled with Python) | 3.45.1 | 2026-11-10 |
| CurrentUser execution policy | Undefined — **left unchanged by decision (D39)**; commands use `.\.venv\Scripts\python.exe` directly | 2026-11-10 |
| Windows long paths | Disabled (needs admin; not changed) | 2026-11-10 |
| LLM provider | not chosen (D29, by Day 9; mock acceptance otherwise) | — |
| Unattended runs possible | unconfirmed | — |
| BigQuery client (D47 A3, option a) | google-cloud-bigquery 3.47.0, google-auth-oauthlib 1.5.0, python-dateutil **2.9.0.post0** (downgraded from 4.0.0, approved) + 17 transitive; pinned in `requirements.txt` + lock (111 packages); `pip check` clean; 663 tests pass | 2026-11-11 |
| exchange_calendars (D35) | 4.13.2 (+ korean_lunar_calendar 0.4.0, pyluach 2.3.0, toolz 1.2.0); pinned in `requirements.txt` + lock; `pip freeze` diff = these 4 additions only; one `Pandas4Warning` deprecation inside the library (sessions unaffected) | 2026-11-10 |
| Git remote (backup) | `origin` = private GitHub repo `Be-Invictus/algo-trading-platform`; `main` tracks `origin/main`. Verified: remote `main` = local HEAD; anonymous API request → HTTP 404 (private) | 2026-11-10 |

## Decision register (full detail: `docs/PLANNING.md` §0, §10)
| ID | Decision | Status |
|---|---|---|
| D1–D16, D12-impl | Scope, data, positions, runtimes, LLM interface, agent evaluation, execution, regimes, criteria principle, deadline, Windows-only workflow, cost schedules, ledger, risk-free rate, regimes | Approved |
| D17 | Both tests; δ = 0.20; H3 aggregation; regime wording; power sufficiency rule | Conditional; H3 qualified-support logic open |
| D18, D19, D20, D22, D25, D26, D27 | Dependencies; packaging; 0% cash interest; δ; time-varying rf (Should-have); GenAI core; milestone gates | Approved |
| D21 | Dividend receivable model; splits; 30-day modelling assumption | Conditional; buy-and-hold test design open |
| D23 | Schedule B substitution reporting | Approved with conditions |
| D24 | Stationary bootstrap; power simulation | Conditional |
| D28 | Pooled walk-forward LSTM | Design conditional; **revised gate awaiting approval** |
| D29 | LLM provider and budget | **Unresolved** — by Day 9 |
| D30 | Scope tiers and schedule (revised v0.5.2); overrun absorbed; up to +5 h | **Approved 2026-11-10** |
| D31 | Pre-implementation research | **Completed** — findings in PLANNING §8.1; coverage not yet measured |
| D38 | No-news handling (missing news ≠ neutral) | **Open** — decide before Day 9; options in PLANNING §6.6.1 |
| D32 | Hybrid storage (SQLite metadata + Parquet) | Approved (architecture) |
| D33 | Append-only triggers blocking UPDATE/DELETE on `download`, `constituent_snapshot`, `snapshot_member`, `validation_run`, `anomaly` (schema change) | **Approved and implemented 2026-11-10 (M1a)** — schema v1; DB-15/DB-16 pass |
| D34 | `dataset_file` provenance table (schema change) | **Deferred** — JSON manifests first; no schema change |
| D35 | Calendar: option (d) — `exchange_calendars==4.13.2` XBOM reference + NSE cross-check; disagreements/findings with resolution + evidence in `config/calendar_reconciliation.yaml`; only NSE primary evidence changes the calendar; provenance `data_source` id 3 | **Approved 2026-11-10** — implemented and tested (57 tests) |
| D36 | 4 initial GenAI tools | Planned scope — awaiting explicit confirmation |
| D37 | 5 core dashboard pages | Planned scope — awaiting explicit confirmation |
| D39 | Python environment: use `.venv\Scripts\python.exe` directly; do not change the PowerShell execution policy | **Approved 2026-11-10** |
| D40 | Nifty 50 constituent source: NSE Indices official `ind_nifty50list.csv` (nsearchives copy as fallback URL); scripted fetch into `data/raw/` with URL, IST time, SHA-256; `as_of_date` = retrieval date (file has no effective date) | **Approved 2026-11-10** — implemented in M1b |
| D41 | Universe-reduction fallback: keep all 50; exclude only for no usable data or < 252 valid sessions after the 200-session warm-up (excluded corporate-action periods don't count); later listings enter from their first valid session; runtime reduction only on a measured runtime estimate, steps 50/40/30/20 (never < 20), first N non-excluded stocks of the frozen order `config/universe_order.yaml` (sorted ISINs, SHA-256 with seed 20261111), skipped stocks recorded with rank and predefined reason; same universe for all strategies and hypotheses; each reduction is a recorded deviation; eligible-stock counts reported per hypothesis and test | **Approved 2026-11-10** — config, order and tests done; check (2) applied in Module 1 validation |
| D43 | Yahoo hidden adjustments: Option B (bhavcopy boundary search ≤ 120 files, NSE primary evidence, 4-part verification rule, 75-min time box) with automatic Option C fallback; exclusion windows (E−2 forced target 0 → exit at open E−1; own target at E−1; stock return on E NaN; equity from actual fills); D30 extended to rights issues; signal/execution separation with scale-invariance + no-look-ahead tests; TRENT 2026-01-01 invalid; benchmark labelled "buy-and-hold with mandatory corporate-action exclusion windows"; window-table SHA-256 in run manifests | **Approved 2026-11-11** — implemented; 2 ratio corrections + 1 new event await individual approval |
| D44 | M3 engine decisions: **M3-1** portfolio returns only from the equity ledger (never position × `stock_return`); **M3-2** T9–T12 defined (re-entry on own target at E−1 with finite ledger return on E; no re-entry if target 0; forced exit doesn't alter targets/signals; identical windows, no position across close E−1 → open E); **M3-3** option B: execution open/close rounded to the nearest paisa at point of use, stored files unchanged, error if `abs(stored_price − rounded_price) ≥ ₹0.005` (absolute residual), 6 TATACONSUM prices checked against official files in M3; **M3-4** no-bar sessions: deferred fill to the first subsequent valid open, **at most one outstanding deferred order per instrument, executed once, no duplication or silent replacement**; stale mark at the last valid close (0% return); previous target held; indicators skip missing rows; counts reported; **M3-5** engine reads D35 sessions only (non-session rows excluded from view, never deleted); **M3-6** option A: special sessions incl. Muhurat are normal, fill counts reported; **M3-7** buy-and-hold vs `Adj Close`: independent reconstruction **starting from one share, share quantity adjusted for splits/bonuses on ex-dates**, exact price + dividend components, `Adj Close` diagnostic only, separate windowed-stock test | **Approved 2026-11-11** — recorded only; implemented in M3 (Day 7) |
| D45 | M2 rule semantics, exactly the student's four decisions: **M2-D1** MA 50/200 level-based (long when SMA50 > SMA200, flat when SMA50 < SMA200; tie not decided, P1); **M2-D2** RSI(14), Wilder's smoothing, entry strictly < 30, exit strictly > 70; **M2-D3** completely flat RSI window (average gain and loss both 0) → RSI = 50, neutral, no signal, distinct from insufficient data; **M2-D4** individual warm-up 200 / 15 / 20 valid closes (valid observations, no forward-fill, no unverified data; D41/D43 verified start unchanged and a separate concept; no initial-position rule approved, P4). Bollinger (20, 2σ, lower-band entry, middle-band exit) stays a D17 proposal | **Approved 2026-11-11** — recorded only; P1–P6 pending; nothing implemented |
| D46 | Schedule revision: M2 standalone 2.5 h session (S2); methodology freeze separate (S3, 1.5 h, Milestone A + LSTM-gate status); M3 not bundled; S1 news Thu 12, S2 Fri 13, S3 Sat 14, S4 M3 Sun 15, S5 M4 Mon 16, S6 Tue 17 (Milestone B); buffers S7–S8 Wed 18–Thu 19; GenAI 20–22 Nov, code freeze 23 Nov and 24–25 Nov unchanged; M2 mandatory criteria M2-A1–A11 + carry-over rule (PLANNING §9.3.3); LSTM gate cannot pass under this schedule; H3 = not evaluated (time) | **Approved 2026-11-11** — documentation only |
| D47 | News source: **R1 conditional GO** for GDELT via BigQuery (intended route: sandbox without billing; account state not verified, see D48) over 2019-09-22..2026-11-09; **pilot gate:** July 2020 English-stream matches for 2020-07-15 = the 828-record raw-file reference, or every difference explained; pilot reported to the student before any full extraction; failed pilot → stop and return. **A3** `google-cloud-bigquery` + `google-auth-oauthlib`, pinned, installed at pilot implementation. **A4** monthly resumable Parquet under `data/raw/gdelt_bq/`, per-month dry run + cumulative-bytes cap, ±1-day partition padding with exact `DATE` filter, JSON manifest per month (SQL SHA-256, job ID, bytes, rows, file SHA-256), no schema change. **A5** translated records excluded from primary, counted separately. **A6** Thu 12 Nov S1 session; S3 reserve and S7 untouched. 2017–2019 gap kept explicit; H1/H2 methodology, eligibility, X and preregistration unchanged | **Approved 2026-11-11** — decision unchanged; size evidence restated by D48; A4 implemented and A3 installed 2026-11-11; pilot gate hardened 2026-11-13 (both D47 acceptance routes, hash-bound report, hand-written approval record, execution permit; `docs/data_sources.md` §8.6); nothing queried |
| D48 | Provenance correction (transcript review): **0.33 TB / 4.1 GB = user-reported figures with unverified provenance**, not verified dry-run results; **0.29–0.39 TB / 3–5 GB = Claude's sample-file estimates**, not BigQuery measurements; column types, DAY ingestion-time partitioning, sandbox indicator and no-billing status = user-reported, not independently verified; **no BigQuery dry run, API call, OAuth authentication or query verified**; existence of a Google Cloud project or billing account unknown. Conversation evidence preserved and labelled. D47 conditional GO, pilot gate and byte caps unchanged. Full extraction is not authorised. | **Approved 2026-11-11** — documentation only |
| D50 | M2 opening gate (student, 2026-11-13; all recommendations accepted): **P1** SMA50 = SMA200 → 0; **P2** Bollinger ddof = 0; **P3** entry close < lower, exit close ≥ middle; **P4** target 0 before readiness, MA level rule at readiness, RSI/Bollinger flat until a fresh trigger; **P5a** Wilder seeded with the simple mean of the first 14 changes, then α = 1/14; **P5b** RSI = 100 when avg loss = 0 < avg gain; **P5c** `signal_close` only; **P5d** exact comparisons; **P5e** no σ = 0 special case. **C1** Bollinger(20, 2σ) base rule confirmed; **C2** `config/strategies.yaml` strategy section only (screener at S3); **C3** `atrp.data.signals` loader: `session_date` + `signal_*` only, unverified rows blanked; **C4** unverified mid-series sessions = missing rows (D44 M3-4). P6 pending (S6). D49 reserved for the schedule decision | **Approved 2026-11-13** — recorded; strategies.yaml drafted for review |
| D42 | M1d: processed Parquet + manifests + `config/corporate_actions_review.yaml` (no schema change); bhavcopy sample with 0.5% close tolerance, close and volume reported separately; **TMPV excluded (option C)** via `config/universe_exclusions.yaml` → research universe 49; investigation downloads TATAMOTORS.NS (not served) and TMCV.NS; corporate-action changes only with NSE primary source + approval; dividend split-basis assumption, internal check vs Adj Close, external check sample-only | **Approved 2026-11-10** — implemented in M1d |

## Frozen methodology (changes require approval + dated amendment)
- Regime thresholds: _not frozen (Day 6)_
- Cost Schedule A (Zerodha reference): _not frozen (Day 6)_ · Schedule B: _Should-have_
- Risk-free value: _not computed (Day 6)_
- `docs/preregistration.md`: _not committed (Day 9)_
- Database schema v1: **implemented** in `src/atrp/data/schema.sql` (+ `seed_v1.sql`), incl. D33 triggers and the approved `date(x) IS x` correction (2026-11-10); the production database `data/atrp.sqlite` was **created by M1b on 2026-11-10** (holds snapshot 1); D34 deferred
- Universe-reduction rule (D41): **fixed 2026-11-10** in `config/settings.yaml` (`universe_reduction`) and `config/universe_order.yaml` (frozen; never hand-edited); copied into `preregistration.md` on Day 9
- Power simulation: _only if the LSTM gate passes_

## Slips and fallbacks used
_Every use of the slip protocol (PLANNING §9.6) is recorded here with date, reason and effect._
- 2026-11-10 — Not a slip, a scope note: the Day 2 session was limited by the student to the database portion. "M1b start: instruments" moves to Day 3 (Day 3 already holds the M1b finish). Phase 0 and M1a were both done on 10 Nov, ahead of their planned days.
_Known planning risk: without D31, D35 (b), D36 and D37 the schedule is ≈ 3 h over budget (PLANNING §9.3.1)._

## Known issues / risks (PLANNING §9.8)
1. **R1** Free historical news coverage unverified — main risk to H1/H2.
2. **R2** Ledger logic may overrun Day 7. **R2b** Module 1 may overrun Days 2–5. **R2c** The overnight H1/H2 pipeline may fail.
3. **R3** About 1 h of slack in total: any lost day cuts Should-haves, then dashboard scope.
4. **R4** LLM provider not chosen (D29).
5. **R5** torch install on Windows unverified.
6. **R6** Unattended PC runs unconfirmed.
7. **R7** Milestone reviews consume session time.
8. **R8** Dashboard compressed into Day 13.
9. H3 expected "not evaluated (time)" — a stated research gap.
10. Survivorship bias (D2) — documented limitation; investigation deferred.
11. Open methodology items: ~~universe-reduction fallback~~ (resolved by D41, 2026-11-10), ~~buy-and-hold test design~~ (decided as D44 M3-7, 2026-11-11), H3 qualified-support logic and **D38 no-news handling** (before Day 9). The NSE charge rule is resolved (official NSE rate on the freeze date).
13. **News feasibility (measured 2026-11-11, S1; see `docs/data_sources.md` §8):** GDELT page titles exist only from **2019-09-22**; the raw-file route is infeasible (≈ 3.86 TB, NO-GO); BigQuery size **unverified** (D48): the user-reported 0.33 TB (provenance unverified) and Claude's sample-file estimate 0.29–0.39 TB both suggest the full window fits the 1 TiB monthly sandbox quota, but no dry run has been verified; **D47: conditional GO, pilot not yet run**. No free source found for 2017-01..2019-09-21 (gap kept explicit). Per-stock, per-session coverage and entity precision are **not yet measured**; H1/H2 may still become "inconclusive (sample)" under the unchanged eligibility rules.
12. College presentation dates and written-report requirement unknown; report-writing time not scheduled.
14. ~~**Execution policy (Phase 0)**~~ — **Resolved by D39 (2026-11-10):** the policy stays unchanged; all commands call `.\.venv\Scripts\python.exe` directly, so `Activate.ps1` is not needed.
15. **Long paths (Phase 0):** `LongPathsEnabled = 0`. Enabling needs admin, so it wasn't done. Not needed so far: every install and the FinBERT download succeeded.
16. **For Module 1 (observed in the Stage A smoke test):** `yf.download` (yfinance 1.8.0) returns a tz-naive session-date index; `^NSEI` reports non-zero volume. Both are handled in the M1c investigation.

## Experiments run
| Run ID | Experiment | Cost schedule / scale | Regime variant | Config hash | Data hash | Result location |
|---|---|---|---|---|---|---|
| — | — | — | — | — | — | None yet |

## Next recommended task

### ▶ RESUME HERE (2026-11-14: duplicate-aware pilot comparison committed; OAuth done; July 2020 dry run awaiting the student's approval)

**Checkpoint (2026-11-14).** Supersedes the git and Google Cloud lines of the 2026-11-13 checkpoint below; the D49 re-plan there is still not approved.
- **Google Cloud (user-reported, student's Console inspection):** project `atrp-gdelt-sandbox` created 2026-11-13, "not linked to a billing account". November 2026 usage audit: Jobs Explorer no jobs; "Query usage per day" 0 MiB / 0%; Metrics Explorer inconclusive (no scanned-bytes metric). Safe November budget = 1 TiB − 0 − 20% reserve ≈ 0.88 TB; the 0.40 TB extraction cap fits.
- **Local configuration (verified):** `.env` sets `GDELT_BQ_PROJECT` and `GDELT_BQ_CLIENT_SECRETS` (client JSON outside the repository; `.env` git-ignored and untracked). OAuth sign-in via `gdelt_bq_extract.py auth` completed; token at `%LOCALAPPDATA%\atrp\gdelt_bq_token.json` (outside the project; Testing mode, refresh token valid about 7 days, re-login around 20 Nov).
- **Pilot comparison (committed):** duplicate-aware and English-stream scoped (`docs/data_sources.md` §8.6): English-stream duplicates taking part in the comparison and raw-side duplicates among compared ids → FAILED, never explained by C1; translated-only duplicates outside the comparison → diagnostic. The approval-gate limitation (internal-consistency check only, no recount from the pilot Parquet) is documented. Reference scope clarified: 828 = UTC day 2020-07-15 only (D47 unchanged).
- **Pending, each needing the student's explicit approval:** July 2020 dry run (`.\.venv\Scripts\python.exe scripts\gdelt_bq_extract.py dry-run --month 2020-07`, free; re-check the Console usage first; record the printed byte figure here as measured); executed pilot; comparison and review; full extraction (**not authorised**: `full_extraction_authorised: false`, no approval record).
- **No BigQuery dry run, query, job or extraction has been run.**

**Checkpoint (2026-11-13, end of session).** Commit state is a snapshot; check `git log`.
- Git (inspected 2026-11-13): local `main` at **`574d5f4d460537415c21ca41ee9f808195919de2`** ("docs: correct BigQuery provenance records (D48)"; 3 files, +54/−34). It is **3 commits ahead of `origin/main` (`88ac7c2`)** and not pushed: `c96e357` (S1 code), `2ce5d69` (D47 docs), `574d5f4` (D48 docs). Nothing staged. The A3/A4 work is not committed: 10 modified and 7 untracked files (the 6 listed below, plus `tests/integration/test_gdelt_bq_pilot_compare_offline.py`), including today's changes.
- **Pilot gate (approved scope, two steps the same day):**
  1. The read-only audit found that `extract --month <non-pilot> --execute` was not gated. The first fix gated it, but accepted an exact match only, which is narrower than D47.
  2. Hardening (approved): D47 acceptance restored (exact match **or** every difference explained by the evidence-only catalogue, otherwise FAILED); the comparison report bound to SHA-256 hashes of every input, recomputed by the gate; the student's hand-written approval record bound to the report hash (accepting explained differences and authorising full extraction are separate fields; both it and `full_extraction_authorised` are required); login and the runner require an `ExecutionPermit` from the gate, and the runner accepts only the permitted months' exact SQL.

  3. Final safety corrections (approved after the pre-commit review):
     - caps, `maximum_bytes_billed` and the `submitted`/`completed` job log are enforced inside the runner (`EnforcingRunner`) for every supported path;
     - C1 compares raw `Locations`/`Extras`/`Organizations` (now returned by the query; no extra billed bytes) and needs byte-identical raw columns on all records matched by both sides;
     - permits are checked against a registry of issued objects with a content fingerprint;
     - the command-line tests are isolated from the live repository;
     - text evidence hashes are CRLF/LF-stable (Parquet byte-exact);
     - a leftover partial report causes a controlled refusal.

     A real crash in the comparison script (since 2026-11-11) was found by the new end-to-end test and fixed.

  Caps (10 GB / 0.40 TB), ±1-day padding, exact DATE filter, the 828 reference, manifests, resume and A5 handling are unchanged. Details and the approval procedure: `docs/data_sources.md` §8.5–§8.6.
- The stale "console dry run" wording is corrected in the config comment, the module docstring and a test comment (D48-consistent).
- Audit corrections (approved after the final read-only audit):
  - `cumulative_billed` strictly validates the job log, so malformed entries are refused and can never lower the total;
  - the budget check and the `submitted` reservation run under a cross-process lock (`msvcrt` byte-range lock on `gdelt_bq_jobs.jsonl.lock`; released by the operating system on exit or crash; never deleted);
  - the comparison script's `news.yaml` check is line-ending-stable but content-strict;
  - the `authorisation_incomplete` wording now matches the code.
- Tests (Windows, latest run): full suite **753 passed in 96.83s**, 0 skipped (the previous run of 735 passed in 84.92s is superseded).
  - `tests/unit/test_gdelt_bq.py`: 217 passed.
  - The offline end-to-end comparison on the real 2020-07-15 raw files: 2 passed, giving EXACT_MATCH 828/828 with identical raw columns.
  - Offline smoke runs: the comparison script refused (pilot not extracted, exit 1); `pilot-status` reported `pilot_not_extracted`; `extract --month 2023-05 --execute` was refused before login (exit 1); `status` showed 0 jobs and 0 bytes.
  - Nothing was created under `data/` and no approval record exists.
  - Documentation was edited after the test runs; no test reads these documents (assumed).
- **No Google authentication, no BigQuery dry run or query, no extraction.**

**Schedule slip (recorded 2026-11-13) and proposed re-plan (NOT approved; needs the student's decision, §9.6):**
- Actual: S1 ran Wed 11 Nov (worked ahead) and continued Thu 12 and Fri 13 Nov (D48 provenance correction and commit, audits, pilot-gate safety work). The pilot is not run, so M1g is not complete. **S2 (M2) did not run on Fri 13 Nov.** Slip: one session; banked slack 0.0 h.
- Constraint: the Must-have work (S2 M2, S3 freeze + Milestone A, S4 M3, S5 M4, S6 statistics/hybrid/preregistration/pipeline + Milestone B) cannot be dropped. GenAI Fri 20 – Sun 22 Nov (M8/M9, Milestone E), Day 13 Mon 23 Nov (code freeze, C+F) and 24–25 Nov stay protected.
- **Proposal:**

  | Session | Date | Work |
  |---|---|---|
  | S1-completion | Sat 14 Nov | Student Google Cloud check + OAuth, free dry run, July 2020 pilot, comparison, review. If approved, full extraction and FinBERT scoring run **unattended** afterwards. The session's remaining time goes to the M2 opening gate (P1–P5e decisions) |
  | S2 M2 | Sun 15 Nov | |
  | S3 freeze + Milestone A | Mon 16 Nov | |
  | S4 M3 | Tue 17 Nov | |
  | S5 M4 | Wed 18 Nov | uses buffer S7 |
  | S6 + Milestone B | Thu 19 Nov | uses buffer S8 |

  Result: **no buffer left** before the GenAI sessions.
- Risks: any further overrun reaches the protected GenAI sessions, which is not allowed, so S5/S6 scope would then follow the slip protocol. If the pilot FAILS, or news extraction or scoring is not finished by S6, H1/H2 sentiment work is affected. Under the unchanged rules it becomes "not evaluated (time)" or "inconclusive (sample)", never loosened. M7/H3 remains "not evaluated (time)".

**D48 provenance correction (2026-11-11, documentation only):** no BigQuery dry run, API call, OAuth authentication or query has been verified. 0.33 TB / 4.1 GB are user-reported with unverified provenance; 0.29–0.39 TB / 3–5 GB are Claude's sample-file estimates. Whether a Google Cloud project or billing account exists in the student's account is **unknown**; no project ID is recorded (`atrp-gdelt-sandbox` was only an example). D47 (conditional GO, pilot gate) is unchanged. Full extraction is not authorised. Details: `docs/data_sources.md` §8.3.

**Checkpoint (2026-11-11, after A3 option a) — superseded by the 2026-11-13 checkpoint above:**
- Git then: local `main` at `2ce5d69` (D47 documentation commit), 2 commits ahead of `origin/main` (`88ac7c2`), not pushed. (Now `574d5f4`, 3 ahead — see above.)
- **Working tree NOT clean (deliberately):** uncommitted A4 extractor — modified `.env.example`, `PROJECT_STATUS.md`, `docs/data_sources.md`, `scripts/gdelt_feasibility_analyze.py`, `src/atrp/data/gdelt.py`, `src/atrp/data/news_entities.py`; new `config/gdelt_bigquery.yaml`, `scripts/gdelt_bq_extract.py`, `scripts/gdelt_bq_pilot_compare.py`, `src/atrp/data/gdelt_bq.py`, `tests/unit/test_gdelt_bq.py`, `tests/integration/test_gdelt_bq_prefilter_recall.py` — plus the uncommitted A3 changes `requirements.txt`, `requirements-lock.txt`, `docs/environment.md`.
- **A3 option (a) approved by the student and done (2026-11-11):** google-cloud-bigquery 3.47.0, google-auth-oauthlib 1.5.0, python-dateutil 2.9.0.post0 (downgraded from 4.0.0) + 17 other new transitive packages; `pip check` "No broken requirements found." before and after; `pip freeze` diff = exactly those 18 additions + the dateutil change; lock regenerated (111 packages, 0 differences from `pip freeze`). Full suite after install: **663 passed in 43.33s** (0 fix cycles). Details: `docs/environment.md`.
- **BigQuery pilot not executed:** no Google authentication, no BigQuery dry run or query from code, no quota used. Full extraction, FinBERT scoring and M2 not started.
- **Next planned session: Thu 12 Nov, S1** (A6).

**Next required step (student, read-only):** in the Google Cloud console, without creating anything, check (a) whether any project exists (project picker → "All") and its Project ID, and (b) whether any billing account exists (Billing → Manage billing accounts). **Then the next approval:** creating the sandbox project if none exists (within A1: no billing, no card), the Google authentication step (OAuth "Desktop app" client, then `auth`) and the free July 2020 dry run (steps 2–4 below). The executed pilot query needs a separate approval after the dry-run figure is shown.

**Next-session starting point (Thu 12 Nov, S1):**
1. Re-read CLAUDE.md, this file, PLANNING §0 D47, `docs/data_sources.md` §8.4–§8.5, `docs/environment.md` (D47 A3).
2. Verify: `git status` shows exactly the files above; `main` at `574d5f4`, 3 ahead of `origin/main` unless pushed; `.\.venv\Scripts\python.exe -m pip check` clean; `.\.venv\Scripts\python.exe -m pytest -q` → 753 passed; `gdelt_bq_extract.py pilot-status` → `pilot_not_extracted`.
3. Student reviews the A4 + A3 diffs; decide whether to commit (and whether to push).
4. Continue with the steps below (step 1 is done).

**Done (worked ahead, Wed 11 Nov evening):** D47 docs committed (`2ce5d69`); A4 extractor `src/atrp/data/gdelt_bq.py`, `config/gdelt_bigquery.yaml`, `scripts/gdelt_bq_extract.py`, `scripts/gdelt_bq_pilot_compare.py`, shared helpers (`gdelt.clean_title`, `parse_organizations`, `record_language_stream`, `split_line`; `news_entities.match_record`, now also used by the feasibility analysis), `.env.example` names; 149 new offline tests; **663 pass**. Details: `docs/data_sources.md` §8.5. A3 installed (above). **Not done:** OAuth login, any BigQuery dry run or query, the pilot. Nothing of this committed (awaiting review).

**Steps, in order (each step reported; stop after 7):**
1. ~~Install A3 (pinned); record the `pip freeze` diff; update `requirements.txt` + lock; full suite must still pass.~~ **Done 2026-11-11** (663 passed).
2. Student checks for an existing project and billing account (read-only, see above); if no project exists and the student approves, creates a BigQuery sandbox project (no billing, no card; stop on any billing prompt). Then creates an OAuth "Desktop app" client in that project (consent screen: External, Testing, own account as test user), saves the JSON **outside** the project; sets `GDELT_BQ_PROJECT` and `GDELT_BQ_CLIENT_SECRETS` in `.env`.
3. `.\.venv\Scripts\python.exe scripts\gdelt_bq_extract.py auth` (browser login; token cached in `%LOCALAPPDATA%\atrp\`).
4. `...gdelt_bq_extract.py dry-run --month 2020-07` (free; this will be the **first verified** byte figure). Unverified reference values only: Claude's sample-file estimate ≈ 3.2–5.3 GB padded (3–5 GB × 33/31) and the user-reported 4.1 GB ≈ 4.4 GB padded (D48). Record the figure with date and project; the 10 GB per-month cap applies regardless.
5. Show the student the dry-run figure; only on approval: `...gdelt_bq_extract.py extract --month 2020-07 --execute`.
6. `...gdelt_bq_pilot_compare.py` (offline). Verdict EXACT_MATCH (the English-stream matched set for 2020-07-15 equals the 828-record reference), EXPLAINED_DIFFERENCES (every difference explained by the evidence-only catalogue) or FAILED (any difference unexplained, D47: stop and return). The report lists every difference, translated counts and the month's partition-lag distribution, and is hash-bound to its inputs. Then `...gdelt_bq_extract.py pilot-status` for review; any approval record is written by the student by hand (`docs/data_sources.md` §8.6).
7. **Stop and report.** Full extraction (`full_extraction_authorised` stays false; enforced by `execution_gate`, which also requires the PASS report), FinBERT full-period scoring and M2 only after the student's decision.
**Acceptance:** pilot comparison reported (D47: exact match, or every difference explained); tests pass on Windows; nothing claimed beyond what was executed. Full extraction needs the gate state `authorised`, which only the student's approval record and config switch can give.

_The S1 checkpoint below is kept for context; its "Pending" decisions R1 and A3–A6 are now decided as D47._
**Where we are:**
- Done: Phase 0, M1a–M1d, D35, D43, M1e (approved), M1f (symbol history), the four approved D43 changes for SHRIRAMFIN (`docs/data_sources.md` §5.7), D44–D46 (documentation).
- **S1 (M1g news module) in progress, paused at a decision point.** Evidence in `docs/data_sources.md` §8.
- 514 tests pass on Windows (2026-11-11). M2 not started (needs the core M1 price-data dependency accepted, P1–P5e decided and separate authorization).
- **S1 code is uncommitted** (awaiting the student's approval to commit): `config/news.yaml`, `scripts/gdelt_feasibility.py`, `scripts/gdelt_feasibility_analyze.py`, `src/atrp/data/gdelt.py`, `src/atrp/data/news_alignment.py`, `src/atrp/data/news_entities.py`, `src/atrp/sentiment/` (`__init__.py`, `finbert.py`), `tests/unit/test_news.py`, `tests/integration/test_finbert_scorer.py`. Raw and processed feasibility data are under the git-ignored `data/`.

**S1 checkpoint: verified GDELT evidence (2026-11-11):**
- **Raw-file route: NO-GO** (student decision): one UTC day of GKG files is 0.61–1.30 GB zipped; the full period would be ≈ 3.86 TB and ≈ 254 h of download.
- **Headline titles begin 2019-09-22** (GDELT blog "GKG 2.0 Now Includes Page Titles", 2019-09-22); measured 0.0% titled in the 2015 sample, 99.8–99.9% in 2020 and 2025.
- **Timestamp:** GKG `V2.1DATE` is the 15-minute batch time, identical for all rows of a file (codebook; 100% of sample rows), used as a conservative availability time, never as publication time.
- **BigQuery sandbox (A1, A2 approved):** [Corrected 2026-11-11 by D48: everything in this bullet is **user-reported in the session, provenance unverified**; no BigQuery dry run, API call, OAuth authentication or query has been verified.] As originally recorded: "console dry run only — full window 2019-09-22..2026-11-09 **0.33 TB**, July 2020 **4.1 GB**; neither query executed, no data downloaded. All seven required columns confirmed: `DATE` INTEGER; `GKGRECORDID`, `SourceCommonName`, `DocumentIdentifier`, `Organizations`, `Locations`, `Extras` STRING. Partitioning: DAY, ingestion-time, `_PARTITIONTIME`. Sandbox indicator visible, no billing account, no credit card requested."
- **Pending:** the final GDELT feasibility decision (assessment presented: technically feasible for 2019-09-22..2026-11-09, adequacy to be measured), **A3** (dependencies `google-cloud-bigquery`, `google-auth-oauthlib`), **A4** (ingestion route, no schema change; incl. ±1-day partition-bound padding), **A5** (translated headlines), **A6** (schedule: S3 spare 1.0 h then buffer S7); the student's labels on the 50-row precision sample (no precision figure exists); H-NW methodology proposal (H1/H2 over the news window, identical sessions; not adopted); syndicated duplicates; D38; sentiment-score formula (S6).

**D43 state now:** `config/price_level_reconciliation.yaml` 67 periods (59 verified, 8 excluded_unverified); build `d43_execution_20261111T105517IST.json` (previous build `…T012018IST` kept); **8 windows** incl. SHRIRAMFIN 2020-07-07 / 07-08 / 07-09; `config/d41_eligibility.yaml`: research 49, eligible 48 (SHRIRAMFIN 3,170 valid sessions).

**M3 decisions: approved 2026-11-11 as D44 (M3-1…M3-7), recorded only — not implemented** (PLANNING §0 D44; nothing in code, schema, data or execution outputs changed).

**M2 decisions and schedule (2026-11-11, documentation only):** D45 records the four approved M2 rule decisions; P1–P6 remain pending (PLANNING §10.2). D46 revises the schedule (PLANNING §9.3.3): S1 M1g news Thu 12 → S2 M2 Fri 13 → S3 freeze + Milestone A Sat 14 → S4 M3 → S5 M4 → S6 Milestone B Tue 17 → buffers S7–S8 → GenAI 20–22 Nov → code freeze 23 Nov.

**First steps next session:**
1. Re-read CLAUDE.md, this file, PLANNING §9.3.3 and `docs/data_sources.md` §8.
2. Check `git status` (expected: only the uncommitted S1 files listed above, plus this checkpoint's documentation if not yet committed) and `.\.venv\Scripts\python.exe -m pytest -q` gives **514 passed**.
3. **Exact next action:** present the final GDELT feasibility assessment and obtain the student's decisions: the final GO/NO-GO for the BigQuery route (R1) and A3, A4, A5, A6 individually. Nothing is implemented, installed or executed before those approvals. If approved, the next step is a one-month pilot (July 2020, ≈ 4.1 GB scan [user-reported, unverified — D48]) cross-checked against the 2020-07-15 raw-file results.

**Re-validation:** the validation tables are append-only. A new validation (after any data or calendar change) needs a new validator version (code version or `config/validation.yaml`); the script refuses to write a second run for the same version.

**Decisions still open:**
- **S1 / M1g (now):** the July 2020 pilot result (D47 gate); precision labels (student); H-NW adoption; syndicated duplicates; D38 and the sentiment-score formula (S6). The raw-file GDELT route is NO-GO; the source decision and A3–A6 are decided (D47).
- **Before M2 (S2):** the core M1 price-data dependency complete and accepted (M2 does not depend on M1g, which is needed only for the hybrid strategy, M6); P1–P5e decided (P1–P4 best before S2; P5a, P5c before S2 or at the opening gate; P5b, P5d, P5e at the opening gate) and the strategy part of `config/strategies.yaml` approved. P6 is decided at S6.
- **Before M3 (S4 under D46):** no engine decision left open — no-bar sessions, non-session rows, Muhurat sessions, T9–T12, paisa rounding and the buy-and-hold test were decided as D44 (2026-11-11). Prerequisites still open: Schedule A rates and cost rounding (S3 freeze); the M2 indicator interface (M2, S2).
- **Before Milestone A (Day 6):**
  - D35 open calendar dates;
  - an inventory of rights issues and demergers that Yahoo did not adjust;
  - external verification of dividend amounts;
  - the unverified D43 boundaries (RELIANCE 2020, GRASIM 2017, ADANIENT 2015/2018, TECHM 2015, BAJFINANCE 2016), which can only be revisited with NSE primary circulars and individual approval.
- **Later:** D36/D37 confirmation, the revised D28 gate, R6 (unattended PC runs), and D29 (LLM provider) by S6 (Tue 17 Nov under D46).
- **Student actions:** record session hours in the schedule tracker; decide on enabling long paths (admin).

---
**History of this section (most recent first):**

**M1e (2026-11-11):** see the summary above and the change log. Previous resume block (paused after `b14fc6a`, M1e inputs and known observations) is superseded; its observations are all accounted for in `docs/data_sources.md` §6.

**D43 was implemented on 2026-11-11 and reviewed by the student; M1e is not started.**

**Applied 2026-11-11 (approved individually):**
- BAJFINANCE k = 10 on 2025-06-16; verified from 2016-09-08.
- BAJAJFINSV k = 10 on 2022-09-13; verified from 2014.
- ADANIENT 2025-11-17 rights issue recorded (NSE/FAOP/71284, read in full).

**ADANIENT, decided 2026-11-11:** kept out under Option C, with no TRENT-style reconstruction.
- It stays in the source (50) and research (49) universe, listed as D41-ineligible (243 valid sessions, 43 after warm-up).
- The rights-issue evidence and the partial-adjustment finding are kept.

**D41 (exact):** research 49, **eligible 48**, ineligible 1. Every test's eligible pool starts at 48; the denominators are reported explicitly.

**H1/H2 implications:**
- Eligibility is per (stock, regime): at least 60 sessions in the regime, plus news coverage ≥ X%.
- Regime thresholds are fixed on Day 6 and X on Day 5, so exact H1/H2 counts can't be calculated yet. The upper bound is 48 stocks; the minimum sample is 10.
- The late-starting stocks (JIOFIN 595, ETERNAL 1,110, MAXHEALTH 1,339 and RELIANCE 1,409 sessions after warm-up) are the most likely to fall short of 60 sessions in some regimes.

**JSWSTEEL:** passes the approved four-part rule (129 observations within 0.5%, largest −0.058%) with no exception. The stricter 0.01% check is a separate precision monitor applied to all verified periods; it requires the observed set to equal the documented one ({JSWSTEEL 2022-09-12}).

**Open D43 items:**
- Unverified boundaries (Option C applied) could be verified later with NSE primary circulars: RELIANCE 2020-05-13, GRASIM 2017-07-19, ADANIENT 2015/2018, TECHM 2015-03-19, BAJFINANCE 2016-09-08.
- Rights issues and demergers that Yahoo did **not** adjust aren't detected by the level check, so there is no complete inventory yet.
- Engine tests T9–T12 belong to M3.

**Other open M1d items:**
- external verification of dividend amounts (not performed);
- exact boundary dates of the hidden adjustments (only bracketed by the sample);
- the symbol and merger history of ETERNAL, SHRIRAMFIN and HDFCBANK (not examined).

**Previously:** M1c was approved (2026-11-10), and D35 was approved and implemented (the calendar is XBOM plus a documented NSE reconciliation).

**D35 open points, for the student and Milestone A:**
- **Six unresolved calendar dates.** XBOM is kept for all of them:
  - 2014-10-15 has no source;
  - 2014-10-23, 2015-02-28, 2015-11-11, 2016-10-30 and 2020-02-01 have press or broker evidence only.
- **Sessions with no bars.** Five expected sessions have no Yahoo bars for any stock: 2019-02-13, 2019-03-29, 2023-11-12, 2024-03-02 and 2024-05-18. M1e records them as `MISSING_EXPECTED_SESSION`. How the backtest treats a session with no bar is a design point for M3, and values are never filled.
- **Muhurat sessions.** Whether 1-hour Muhurat sessions are used as normal sessions for signals and fills is still to be decided.

(Historical note from before M1e: M1d and D43 were done and M1e was next. Current state: see "RESUME HERE" above.)

**History measured:** seven stocks start after 2014-01-01: INDIGO 2015-11-10, BSE 2017-02-03, SBILIFE 2017-10-03, HDFCLIFE 2017-11-17, MAXHEALTH 2020-08-21, ETERNAL 2021-07-23, JIOFIN 2023-08-21. They enter from their first valid session (D41).

**Resume a download:** `.\.venv\Scripts\python.exe scripts\download_prices.py --end 2026-11-09`. The study end is fixed at 2026-11-09 by the recorded download range.
Still open: D36/D37 confirmation, revised D28 gate, unattended PC runs (R6).
Student actions: decide whether to enable long paths (admin); record the actual Phase 0 time in the schedule tracker.

## Change log
- 2026-11-10 — Planning v0.1 drafted.
- 2026-11-10 — Architecture Review: D1–D12 approved; v0.2 with CLAUDE.md and PROJECT_STATUS.md.
- 2026-11-10 — Final Methodology Review: D12-impl, D13–D16 approved, D17 in principle; v0.3.
- 2026-11-10 — Deadline (25 Nov) and GenAI-core requirement; v0.4 with 15-day plan.
- 2026-11-10 — Availability corrected to 2–3 h/day; v0.5 (tiers, LSTM gate, slip protocol, methodology corrections; D18–D20, D22, D25–D27 approved; D30, D31 new).
- 2026-11-10 — v0.5.1: D32 approved (SQLite metadata store + Parquet). `docs/database_design.md` and `docs/report_evidence/er_diagram.png` created; DDL parsed without errors in the planning environment only — **not** a Windows test.
- 2026-11-10 — v0.5.3: D31 research findings recorded (GDELT primary candidate with feasibility test; IIT Roorkee supplementary; IN-FINews pending verification; official NSE cost sources; RBI auction-wise yield); JSON manifest format specified; NSE charge rule resolved; D38 opened (missing news ≠ neutral). No install, schema change or implementation.
- 2026-11-10 — Decisions recorded: D30 approved (overrun absorbed, up to +5 h); D34 deferred (JSON manifests first); D33 and D35 still awaiting approval; D36/D37 planned scope, awaiting explicit confirmation. Phase 0 approved by the student but **not yet started**: it must run in Claude Code on the student's Windows machine.
- 2026-11-10 — v0.5.2: Module 1 re-estimated (≈ 3.4–4.2 sessions) and schedule rebuilt (minimum viable path, ≈ 1 h slack); milestones A Day 6, B Day 9, E Day 12, C+F Day 13; LSTM gate corrected to three free sessions by end of Day 6 (M7 treated as unavailable); live-provider tests only if configured; normalization claims corrected; append-only claim corrected; D33–D37 recorded as proposals; missing PLANNING sections restored. No approved architecture, schema or frozen methodology changed.

- 2026-11-10 — **Phase 0 complete** (Claude Code, Windows 11, PowerShell). Commands run:
  - toolchain checks (`Get-CimInstance`, `$PSVersionTable`, `py -0p`, `py -3.11`, `git --version`, `code --version`, `pip --version`);
  - `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (**blocked**);
  - `.\.venv\Scripts\Activate.ps1`; `python -m pip install --upgrade pip`;
  - Stage A, B and E installs (torch from the CPU index);
  - `scripts\smoke\smoke_stage_a.py`, `scripts\smoke\smoke_stage_b.py` (×2), streamlit headless health check;
  - `pip check`; `pip freeze --exclude-editable` → lock file; `pip install -e .`; `python -m pytest` (46 passed);
  - `git init -b main`, `git check-ignore`, first commit `71de27c`.

  Deviations:
  - the existing `.venv` (Python 3.11.9) was reused instead of recreated, so nothing was overwritten;
  - execution policy and long paths not changed (Known issues 14–15).

  Time spent: not measured by Claude; student to record.
- 2026-11-10 — Decisions recorded (documentation only; nothing implemented, no database created, no installs or tests):
  - **D33 approved:** append-only triggers on the five provenance tables, folded into schema v1, with DB-15/DB-16.
  - **D39 approved (new):** use `.venv\Scripts\python.exe` directly; the execution policy is not changed. Known issue 14 resolved.
  - Registers updated in PLANNING.md (v0.5.4), CLAUDE.md and here; status lines updated in `docs/database_design.md`.
- 2026-11-10 — **M1a complete** (Claude Code, Windows 11, PowerShell, `.venv\Scripts\python.exe` per D39; no installs).
  - New files:
    - `src/atrp/data/schema.sql`: the §4 DDL + 10 D33 triggers + `user_version = 1`.
    - `src/atrp/data/seed_v1.sql`.
    - `src/atrp/data/db.py`: `connect`, `transaction`, `init_db`, `user_version`, insert-only helpers, `current_download`.
    - `src/atrp/data/__init__.py`, `tests/unit/test_db.py`.
  - `pyproject.toml`: `package-data` for the `.sql` files.
  - **Schema correction (approved by the student):** the first test run had 52 passed and 3 failed. DB-09 found that `CHECK (date(x) = x)` accepts invalid dates, because SQLite passes a NULL CHECK result. All 7 date checks changed to `date(x) IS x` in `schema.sql` and the §4 DDL in `docs/database_design.md`, recorded with a date. The `LIKE` timestamp checks were left unchanged by decision.
  - **Seed data (approved):** only the yfinance price source; 13 anomaly types with proposed descriptions and severities.
  - **`init_db` design detail:** it also refuses a `user_version = 0` file that already contains objects.
  - Results: 107 passed (`pytest -v`); integration check on a scratch database passed. Production `data/atrp.sqlite` not created.
  - Note: the deferred D34 proposal DDL (`dataset_file`, §9.2) still uses `= x` date checks. Fix it if D34 is ever revived.
  - Time spent: not measured by Claude; student to record.
  - **Commit issue found and fixed:** commit `77a70f9` left out `src/atrp/data/` (`db.py`, `schema.sql`, `seed_v1.sql`, `__init__.py`). The Phase 0 `.gitignore` pattern `data/` was unanchored and matched the package directory too. Fixed by anchoring it to `/data/` (root `data/` and `*.sqlite` remain ignored, verified with `git check-ignore`). The files were added in a follow-up commit, and the suite was re-run from a fresh clone to prove the commit is complete.
- 2026-11-10 — Session review (no code changes):
  - State verified: HEAD `e8b2612`, clean tree, `.\.venv\Scripts\python.exe -m pytest -q` → **107 passed in 1.71s**, `data/` empty.
  - Feasibility probe for the M1b source: both official URLs HTTP 200, identical SHA-256 `f5ba4027…44b3`, 50 rows; saved to the scratchpad only, not to `data/`.
  - **D40 approved:** NSE Indices CSV, scripted fetch.
  - Student chose to stop for today; M1b starts next session.
  - Stale "D33 not yet implemented" status text corrected in CLAUDE.md, PLANNING.md (v0.5.5), `database_design.md` and here.
- 2026-11-10 — Backup: the student created a private GitHub repo; `origin` added and `main` pushed (`6db0ece`).
  - History scanned before the push: no `.env` or key-like files, no API-key patterns. Only `.env.example` (no values).
  - Remote HEAD matches local; the repo is confirmed private (anonymous HTTP 404).
- 2026-11-10 — **M1b: instruments and constituent snapshot (D40)**. Started by the student ("Start the next session: M1b").
  - New files:
    - `src/atrp/data/constituents.py`: fetch (primary, then fallback URL; raw bytes saved, never overwritten; URL, IST time and SHA-256 recorded), strict validation (exact header, `EQ`, Indian ISIN with Luhn check digit, no duplicates, exactly `universe.expected_constituents`, every problem reported), the `.NS` mapping, and `load_snapshot` (one transaction; identical reload writes nothing; an existing instrument or source that disagrees raises, never silently updated).
    - `scripts/fetch_constituents.py`: CLI.
    - `tests/unit/test_constituents.py`: 53 tests.
    - `tests/fixtures/ind_nifty50list_20261110.csv`: the frozen probe file; `.gitattributes` marks `tests/fixtures/**` as `-text` so its SHA-256 stays stable.
  - `db.py`: read-only lookups `find_data_source`, `find_instrument`, `find_snapshot` were added. No update or delete helpers; the schema is unchanged.
  - Design notes:
    - Each URL is its own `data_source` row, so the snapshot's `source_id` records which URL actually served the file.
    - The source URLs are module constants citing D40 (provenance facts, not tunable parameters).
    - A renamed symbol with the same ISIN (e.g. ZOMATO → ETERNAL) is rejected by UNIQUE(isin) and rolled back; mapping it is a symbol-history decision, not a loader guess.
  - Real run: snapshot 1 (NIFTY 50, as_of 2026-11-10, 50 members) and 51 instruments in the new `data/atrp.sqlite`. Raw file: `data/raw/constituents/ind_nifty50list_20261110T223614IST.csv`. Results: 160 passed.

- 2026-11-10 — The student approved M1b and asked for options for the fallback rule. Options were A (keep 50 with a minimal-data exclusion), B (balanced panel) and C (≥ 756-session threshold), plus a compute clause. **Approved: A plus the compute clause, as D41**, with nine conditions (PLANNING §0).
  - Files:
    - `config/settings.yaml`: new `universe_reduction` section; the loader enforces 200 / 252 / [50, 40, 30, 20].
    - `src/atrp/data/universe.py`: order and selection.
    - `scripts/freeze_universe_order.py`: run once; refuses to overwrite.
    - `config/universe_order.yaml`: frozen from snapshot 1.
    - `tests/unit/test_universe.py`: 37 tests.
  - Docs: PLANNING v0.5.6 (§0, §6.6.1 preregistration draft, §10.1, §10.2) and CLAUDE.md. No other methodology changed.
  - Implementation choice: the seeded order uses SHA-256(`"<seed>:<ISIN>"`) over the sorted ISINs rather than `random.shuffle`. The result depends only on the seed and the ISIN set (not on Python or NumPy versions) and can be recomputed by hand. The committed file is the authority.
  - Interpretation: with a reduction, stocks excluded by the data rule are skipped and the next stock in the order is taken.
  - Results: 197 passed. M1c not started.
- 2026-11-10 — The student approved both D41 implementation choices: SHA-256 order; excluded stocks skipped with the next usable stock taken. The student also required nested universes and a record of every skipped stock and its reason, then authorised **M1c only**.
  - **D41 selection record:** `select_universe` now returns `UniverseSelection`, which lists the selected stocks, the skipped stocks (rank, ISIN, reason) and all excluded stocks. Reasons must be one of the predefined `no_usable_data` or `insufficient_valid_sessions`; anything else, such as "low_sharpe", is rejected.
  - **M1c code:**
    - `src/atrp/data/providers/` (`base.py`: `PriceProvider`, `DownloadMeta`; `yfinance_provider.py`). Fixed options: `auto_adjust=False`, `actions=True`, `repair=False`, `keepna=True`, inclusive end. Values are unchanged; the index becomes the IST session date.
    - `src/atrp/data/cache.py`: immutable Parquet files (exclusive create), SHA-256 in the `download` row, verified reads; empty and error downloads are recorded without a file.
    - `db.find_ok_download`: read-only resume helper.
    - `scripts/download_prices.py`: resumable, one fixed end date.
    - `scripts/investigate_adjustment.py`.
  - **Results:**
    - Full download: 51/51 ok, 2014-01-01 → 2026-11-09.
    - Investigation (`docs/data_sources.md`, new): Close is split-adjusted (43/43 events) and Adj Close is additionally dividend-adjusted only (869/869). This confirms PLANNING §6.2.4 as written; no methodology change. Bonus issues are served as splits.
    - Observations for M1e are recorded, not acted on: missing-value rows on 2014-03-22 and 2015-02-28 (Saturdays), 14 `^NSEI` rows with missing values, and zero-volume rows.
    - 226 tests passed.
  - Schema unchanged; no M1d work started.
- 2026-11-10 — The student approved M1c and asked for D35 options: (a) hand-compiled NSE list, (b) XBOM, (c) data-derived, or (d) XBOM plus an NSE cross-check. The student chose **(d)** and approved installing `exchange_calendars==4.13.2`.
  - **Install:** 4 packages added, nothing else changed; pinned in `requirements.txt` and the lock file. The pandas 3.1.1 smoke test passed (one library-internal deprecation warning).
  - **Code:**
    - `src/atrp/data/calendar.py`: `TradingCalendar`, `load_reconciliation`, `data_consensus`, `disagreements`.
    - `scripts/reconcile_calendar.py`: registers calendar provenance and checks coverage.
    - `config/calendar_reconciliation.yaml`: 22 entries.
    - `tests/unit/test_calendar.py`: 57 tests.
  - **NSE check (23:37:53–23:43 IST, within 20 min):**
    - 13 primary NSE or NSE Clearing circulars were read.
    - 12 special sessions were added: 9 from data disagreements and 3 from the blind spot that neither XBOM nor Yahoo covers.
    - 4 dates are `xbom_confirmed`:
      - holidays with Yahoo placeholder rows: 2026-01-15 (NSE primary) and 2014-04-24 (secondary evidence);
      - Yahoo gaps on NSE sessions: 2019-02-13 and 2019-03-29.
    - 6 dates are unresolved, including 2014-10-15, which has placeholder rows but no source.
  - **Compatibility and validation:** no failures, so no fix cycles were needed. The data-derived calendar is **not** used as a replacement.
  - **Docs:** `docs/data_sources.md` §3, `docs/environment.md`, PLANNING v0.5.7 (§0, §5, §10.1, §10.2), CLAUDE.md.
  - **Results:** 283 tests pass. M1d not started.
- 2026-11-10/11 — The student approved the M1d plan and decisions (D42), choosing **option C** for TMPV.
  - **Code:**
    - `src/atrp/data/corporate_actions.py`, `src/atrp/data/bhavcopy.py`.
    - Universe exclusions in `src/atrp/data/universe.py`, plus `config/universe_exclusions.yaml`.
    - Scripts: `build_unadjusted.py`, `bhavcopy_check.py`, `download_investigation.py`, `write_corporate_actions_review.py`.
    - `config/corporate_actions_review.yaml`.
    - Tests: `test_corporate_actions.py`, `test_bhavcopy.py`, the integration test, and universe additions.
  - **Evidence:** NSE primary circulars for the Tata Motors demerger: NSE/FAOP/70615, NSE/FAOP/70882, NSE/CML/71208, NSE/CML/71209.
  - **Results:**
    - 43 events with 0 check issues; 869 dividends internally consistent.
    - Bhavcopy: 28 files, 1,207 of 1,326 within 0.5%. Unrecorded Yahoo adjustments found in 11 instruments; recorded, not repaired.
    - TMPV excluded, so the research universe is 49 stocks.
    - 334 tests pass.
  - **Fix cycles used:** 2 of 3.
  - **Docs:** `docs/data_sources.md` §4, PLANNING v0.5.8, CLAUDE.md.
  - **Unchanged:** schema, raw downloads, and the frozen order file. M1e not started.
- 2026-11-11 — M1d approved. After options and two rounds of clarification, the student **approved D43**: Option B with automatic C fallback.
  - **Code:**
    - `src/atrp/data/price_levels.py`: boundary search, exclusion windows, reconciliation loader, `build_series`.
    - `src/atrp/data/signal_integrity.py`: harness that will also gate M2.
    - `fetch_bhavcopy` moved into `bhavcopy.py`.
  - **Scripts:** `locate_boundaries.py`, `write_level_reconciliation.py`, `build_execution_prices.py`.
  - **Config:** `config/price_level_reconciliation.yaml`.
  - **Tests:** `test_price_levels.py`, `test_signal_integrity.py`, the D43 integration tests.
  - **Evidence:** 75-minute time box, clock 00:59:17–01:04:33 IST. 7 boundaries verified with NSE primary circulars; 2 ratio corrections with NSE evidence await individual approval; 7 boundaries unverified (Option C).
  - **Results:**
    - 96 NSE files.
    - 56 of 65 periods verified.
    - 7 exclusion windows.
    - Execution prices equal official closes out of sample.
    - 390 tests pass.
    - Raw and M1d outputs preserved.
  - **Docs:** `docs/data_sources.md` §5, PLANNING v0.5.9, CLAUDE.md. M1e not started.
- 2026-11-11 — The student individually approved: BAJFINANCE k = 10 (NSE/FAOP/68462), BAJAJFINSV k = 10 (NSE/FAOP/53548), and the ADANIENT 2025-11-17 rights issue for the window table (NSE/FAOP/71284).
  - **Implemented:**
    - `config/corporate_action_overrides.yaml` with `load_ratio_overrides` / `apply_overrides`. An override must match the served event exactly and can never create one.
    - A rebuilt reconstruction; original outputs kept.
    - A reconciliation regenerated against **all** official files.
  - **Results:** BAJFINANCE verified from 2016-09-08; BAJAJFINSV verified from 2014.
  - **New findings:**
    - (a) ADANIENT partial Yahoo rights adjustment → Option C → fails D41 (decision pending).
    - (b) JSWSTEEL 2022-09-12 −0.058% (within 0.5%).
    - (c) My constancy check had used 0.05% instead of the approved 0.5%; corrected.
  - **D41 (exact counts):**
    - 48 of 49 pass.
    - 37 stocks have 3,171 verified sessions (2,971 after warm-up).
    - The minimum among passing stocks is JIOFIN at 595.
    - ADANIENT has 43.
  - **Tests:** 395 pass. M1e not started.
- 2026-11-11 — The student decided to keep ADANIENT out under Option C (no TRENT-style reconstruction), retained in the universe but ineligible.
  - **D41 eligibility:**
    - Added `config/d41_eligibility.yaml` (generated by `scripts/write_d41_eligibility.py`), with `load_d41_eligibility` / `d41_exclusion_map` in `universe.py`. It lists all 49 research stocks.
    - Valid sessions now exclude window ex-dates.
    - Result: 48 eligible and 1 ineligible; declared counts unchanged.
  - **JSWSTEEL:** the stricter check was restructured into a precision monitor with exact-set equality, separate from the 0.5% rule (T6). An independent test re-checks the four-part rule on every stock-period.
  - **Docs:** `docs/data_sources.md` §5.6, PLANNING §10.2, CLAUDE.md.
  - **Unchanged:** schema, methodology, data and downloads. M1e not started.
- 2026-11-11 — The student paused work; M1e will start in a later session. Added a "RESUME HERE" guide to the next-task section, with state, first steps, M1e inputs and open decisions. No code or data changes.
- 2026-11-11 — **M1e: price validation and anomalies.** Started by the student ("Start the next session: M1e").
  - **Code:** `src/atrp/data/validation.py` (pure checks + one-transaction recording through `db.py`), `scripts/validate_prices.py` (dry run by default; `--write` refuses if the validator version already has runs), `config/validation.yaml` (jump threshold 0.20 from PLANNING §8; not frozen methodology). `db.py`: two read-only helpers (`find_validation_runs`, `anomaly_counts`). Schema unchanged; no new anomaly codes.
  - **Tests:** +44 unit, +8 integration → 456 pass. 2 fix cycles, both test-code mistakes.
  - **Review gate:** dry run shown; the student asked for the full report, the 15 jump warnings, the 1,086 breakdown and proof of atomicity / duplicate protection / data preservation before the irreversible write. Checked on scratch DB copies; this found a script bug (manifest built after the commit crashed for a report path outside the project), fixed before the real write.
  - **Student decisions:** record all 51 runs; holiday rows only `UNEXPECTED_SESSION`; JSWSTEEL −0.058% report-only; symbol history and M3 treatment stay open.
  - **Recorded:** runs 1–51, 1,086 anomalies, manifest `m1e_validation_20261111T093535IST.json`. 436 data files unchanged (SHA-256); real-DB duplicate write refused.
  - **Docs:** `docs/validation_report.md` (generated), `docs/data_sources.md` §6. M1f and M2 not started (need separate approval). [Here "M1f" meant the news module, relabelled M1g on 2026-11-11.]
- 2026-11-11 — **M1f: symbol-history investigation** (student label; approved plan with safeguards: explicit contiguous ranges, symbol AND ISIN required, secondary evidence never matches, ≤ 20 new official files, D43 coverage rule deferred, no change to D43 outputs).
  - **Code:** `src/atrp/data/symbol_history.py`, `config/symbol_history.yaml`, `scripts/check_symbol_history.py`; `bhavcopy.match_row` gains `require_symbol_and_isin` (default unchanged). No schema change.
  - **Evidence:** NSE/CML/54812, 65934, 67420, 42099, 57584, 57423; NCL/CMPT/67495, 44947; NSE/FAOP/44945 — PDFs in `data/raw/nse_circulars/`; 20 new official files.
  - **Results:** ETERNAL and HDFCBANK equal official closes everywhere; SHRIRAMFIN **C2**: rights-issue hidden adjustment at 2020-07-09, fully meeting the D43 rule. D43 missed it because it matched by the current ISIN/symbol only (coverage gap; rule change deferred by the student).
  - **Tests:** 483 pass (+27). **Not applied:** D43 corrections (proposal in RESUME HERE). M2 not started.
- 2026-11-11 — **D43 SHRIRAMFIN correction** (student approved the four changes after reviewing the window timing, the stock-level NaN versus the ledger-based portfolio return, and a paisa-exact ledger example).
  - **Step 1:** `write_level_reconciliation.py`: strict symbol-history matching for the instruments in `symbol_history.yaml`, the 2020-07-09 rights boundary, M1f files labelled as probes, and new `--compare` and stop-rule logic. Compare showed no status change outside SHRIRAMFIN, so it was written: 67 periods, 59 verified.
  - **Step 2:** new execution build `…T105517IST`, 8 windows; 46 stocks byte-identical; signals identical everywhere.
  - **Step 3:** D41 eligibility regenerated (SHRIRAMFIN 3,170; 49/48 unchanged).
  - **Step 4:** D43 integration tests updated (same strict matching, 8 windows, a new SHRIRAMFIN test); docs `data_sources.md` §5.7, PLANNING D43 row.
  - **Results:** 484 pass. SHA-256: only the two approved config files changed.
  - **Not done:** M3 decisions (T9–T12, paisa rounding) and M2.

- 2026-11-11 — **D44 recorded.** The student approved the seven M3 decisions with two additions: at most one outstanding deferred order per instrument, executed once at the first subsequent valid open, with no duplication or silent replacement (M3-4); and the M3-7 price test starts from one share with the share quantity adjusted for splits and bonuses. PLANNING v0.5.10 (§0, §6.2.2/§6.2.3, §10.1, D21 note, §10.2) and this file. Documentation only: no code, schema, data or execution output changed; M2 and M3 not started.
- 2026-11-11 — **Label decision (student-confirmed):** **M1g — news module**, **M1f — symbol-history investigation**. Updated: tracker Day 5 row, the M1 module-table row, RESUME HERE, and a bracketed note on the older M1e change-log entry. Label only; scope, schedule and every pending decision (D45/D46 documentation plan, P1–P6, CLAUDE.md wording) unchanged and still awaiting approval.

- 2026-11-11 — **D45 and D46 recorded** (documentation only, approved by the student). D45: the four M2 decisions M2-D1–M2-D4, unchanged in meaning; P1–P6 pending. D46: M2 standalone session, separate freeze, sessions re-dated from actual progress (S1 Thu 12 – S6 Tue 17 Nov, buffers S7–S8), GenAI/code freeze/reserved days unchanged; M2 mandatory criteria M2-A1–A11 and carry-over rule. Tracker re-dated from S1 (Days 0–4 kept); tracker header corrected to D35 (d). PLANNING v0.5.11; CLAUDE.md milestone and LSTM-gate wording. No code, tests, config (no `strategies.yaml`), schema, data or execution output changed; M2 not started.

- 2026-11-11 — **LSTM-gate wording corrected** (student-approved, documentation only). Schedule arithmetic under D46: S1–S6 Must-have work = 13.5 h (14.0 h with S6's buffer) > 12.5 h in five sessions, so at most two pre-GenAI sessions (S7–S8) can be free; **the gate cannot pass, M7 is unavailable and H3 = "not evaluated (time)"**. Updated here: line 5, tracker S3 and L1–L3 rows, D46 register row; also PLANNING (D28, D46, §9.3.3, §9.5, §9.9, §10.2, §11) and CLAUDE.md (gate line, Milestone A, history). Earlier drafts contained two contradictions ("through S6, by the end of S3"; "S1–S6 by Mon 16 Nov"), both found by the student and removed. No acceptance criterion, GenAI session, code-freeze or submission date changed; M2 not started.

- 2026-11-11 — **S1 checkpoint (documentation only).** S1 (M1g) run Wed 11 Nov: GDELT GKG 3-day feasibility test (288/288 files, 2.70 GB; titles 0% in 2015, 99.8–99.9% in 2020/2025; timestamps verified; raw-file route ≈ 3.86 TB → **NO-GO**, student decision); entity config, matcher, GKG parser, `effective_session` alignment and FinBERT scorer with tests (514 pass); alternative-source check (45-min box, no downloads): DOC 2.0 API article lists limited to 3 months, IN-FINews Feb–Aug 2025 only, IIT Roorkee 2014–2016 only, GDELT titles from 2019-09-22; **BigQuery sandbox console dry run by the student: 0.33 TB full window, 4.1 GB July 2020, schema and DAY ingestion-time partitioning confirmed, no billing; neither query executed** [corrected 2026-11-11 by D48: user-reported in the session, provenance unverified; not a verified dry run]. Final feasibility decision and A3–A6 pending. Docs: `docs/data_sources.md` §8, PLANNING §6.4 note, §8.1 note, §10.2 rows, §11. S1 code not committed. No preregistration, hypothesis, eligibility, strategy or schema change.

- 2026-11-11 — **S1 code committed** (`c96e357`, student-approved): 13 text files; staged diff checked for secrets, credentials, binaries and `data/` content (none). Suite before commit: 514 passed in 44.72s.
- 2026-11-11 — **D47 recorded** (student decisions): R1 conditional GO for GDELT via BigQuery gated by the July 2020 pilot (828-record reference; full extraction only after the pilot is reported); A3 pinned dependencies at pilot implementation; A4 monthly resumable Parquet + manifests + byte cap, no schema change; A5 translated records excluded from primary, counted; A6 Thu 12 Nov S1 session (S3 reserve and S7 untouched). 2017–2019 gap kept explicit. PLANNING v0.5.13 (§0, §10.1, §10.2), `docs/data_sources.md` §8, this file. Documentation only: nothing installed, queried or implemented; M2 not started.
- 2026-11-11 (evening, student working ahead) — D47 docs committed (`2ce5d69`). **A4 extractor implemented and tested offline:** `src/atrp/data/gdelt_bq.py` (monthly chunks; SQL generated from `config/news.yaml` reading only the 7 dry-run columns; ±1-day partition padding with exact DATE filter; recall-safe pre-filter with SQL title normalization mirroring `clean_title`; dry run + per-query 10 GB and cumulative 0.40 TB caps + `maximum_bytes_billed`; append-only job log written before download; `.partial`→rename exclusive writes; resume with SHA-256 and pre-filter checks; manifests per PLANNING §8.2; lazy Google imports), `config/gdelt_bigquery.yaml` (`full_extraction_authorised: false`), `scripts/gdelt_bq_extract.py`, `scripts/gdelt_bq_pilot_compare.py`, shared helpers in `gdelt.py`/`news_entities.py` (feasibility analysis now calls `match_record`; identical counts verified on real data), `.env.example`. Tests: 663 pass (+149; 1 fix cycle, test code). **A3 install held:** it would downgrade `python-dateutil` 4.0.0 → 2.9.0.post0 (decision needed). No BigQuery call, no OAuth, no pilot; schema, methodology, preregistration unchanged; M2 not started.
- 2026-11-11 (end of session) — Status checkpoint only, at the student's request: A4 kept uncommitted; `main` `2ce5d69` is 2 commits ahead of `origin/main` `88ac7c2` (not pushed); A3 decision and the pilot moved to the Thu 12 Nov S1 session. No other change.
- 2026-11-11 — **A3 option (a) installed and verified** (student-approved): google-cloud-bigquery 3.47.0, google-auth-oauthlib 1.5.0, python-dateutil 4.0.0 → 2.9.0.post0, + 17 transitive packages; `pip check` clean before and after; freeze diff exactly as approved; `requirements.txt` pinned; lock regenerated (111); `docs/environment.md`. Full suite 663 passed (0 fix cycles). Stopped before Google authentication; no BigQuery call; nothing committed or pushed.
- 2026-11-13 — **D48 committed** (`574d5f4`, student-approved; 3 documentation files, +54/−34; not pushed). **A4 D47 pilot-gate fix** (student-approved scope, after a read-only audit found that single non-pilot months could be executed): `execution_gate` in `src/atrp/data/gdelt_bq.py`, called by `extract_month` and by the CLI for every target month before login; non-pilot months need pilot extracted + latest comparison PASS (828) + `full_extraction_authorised: true`. Stale "console dry run" wording corrected in the config comment, module docstring and a test comment. 19 new tests; full suite 682 passed. Caps, padding, 828 reference, methodology, schema and preregistration unchanged. No Google authentication, BigQuery call or extraction; nothing staged, committed or pushed.
- 2026-11-13 — **A3/A4 safety hardening** (student-approved after the read-only pre-commit review). Changes:
  - D47 acceptance restored to exact match **or** every difference explained (evidence-only catalogue; anything unexplained → FAILED). The first gate fix had narrowed it to exact match.
  - The comparison report is bound to SHA-256 hashes of the pilot, reference, code and configuration, which the gate recomputes.
  - The student writes the approval record (`config/gdelt_bq_pilot_approval.yaml`) by hand, bound to the report hash, with acceptance and authorisation as separate fields. Both it and `full_extraction_authorised` are required.
  - Login and the runner require an `ExecutionPermit` (closes the direct-runner bypass within the project).
  - Offline `pilot-status` command.

  Docs: `docs/data_sources.md` §8.5–§8.6, PLANNING v0.5.15 (D47 status cell only), this file. The schedule slip is recorded and a re-plan proposed (not approved). Tests: 706 passed. No Google authentication, BigQuery call or extraction; caps, padding, the 828 reference, methodology, schema and preregistration unchanged; nothing staged, committed or pushed.
- 2026-11-13 — **A3/A4 final safety corrections** (student-approved after the read-only pre-commit review). Changes:
  1. Byte caps, `maximum_bytes_billed` and job logging moved into `EnforcingRunner`: execute needs a prior dry run of the same SQL; the runner computes the cap; `submitted` is logged before submission and `completed` after; a crash counts at its full cap.
  2. C1 option B: the query returns the raw `Locations`/`Extras`; matching and C1 use the raw columns through `matcher_inputs`; C1 requires byte-identical raw columns on all records matched by both sides; SQL-derived values are a diagnostic only.
  3. The permit is checked against a registry with a content fingerprint.
  4. The command-line tests are isolated.
  5. CRLF/LF-stable text hashes.
  6. Partial-report refusal.

  A new offline end-to-end test on the real 2020-07-15 raw files gave EXACT_MATCH 828/828. It found and fixed a crash in `scripts/gdelt_bq_pilot_compare.py` present since 2026-11-11. Tests: 735 passed. Docs: `docs/data_sources.md` §8.5–§8.6, this file. No Google authentication, BigQuery call or extraction; caps, padding, the 828 reference, D47 acceptance, methodology, schema and preregistration unchanged; nothing staged, committed or pushed.
- 2026-11-13 — **M2 U1–U8 implemented and verified** (each unit reviewed and approved by the student before the next; U8 final run). All mandatory criteria met:
  - A1 indicators against an independent exact-arithmetic reference;
  - A2 rule tables;
  - A3–A7 through the unchanged signal-integrity harness (truncation and perturbation at every session, scaling 0.1 / 3 / 99, point-in-time with k = 2 / 5 / 10 / 1.5);
  - A8 missing data and warm-up;
  - A9 strict config loader;
  - A10 `atrp.data.signals` + contract check on ADANIPORTS, RELIANCE and BAJFINANCE (contract only; no returns), including the student-approved reporting correction (session-accounting identity);
  - A11 1087 passed.

  New code: `src/atrp/strategies/{__init__,base,indicators,rules,config}.py`, `src/atrp/data/signals.py`. Tests: 334. `config/strategies.yaml` approved. No methodology, schema, preregistration, harness or data change. Not committed; student acceptance of M2 pending.
- 2026-11-13 — **M2 U0 (opening gate): D50 recorded and `config/strategies.yaml` drafted** (student decisions). Changes:
  - P1–P5e accepted as recommended, and the Bollinger(20, 2σ) base rule confirmed;
  - `config/strategies.yaml` created with the strategy section only (screener rule left for S3), **awaiting the student's review**;
  - the `atrp.data.signals` loader approved (signal-only, unverified blanked);
  - unverified mid-series sessions treated as missing rows (D44 M3-4).

  Docs: PLANNING v0.5.16 (§0, §3 contract comment, §6 strategy note, §10.1, §10.2), this file (tracker S2, module table, D50 row, change log). No code; no tests run (nothing executable changed). U1 (the `Strategy` contract) starts only after the student approves the U0 output. Nothing staged or committed.
- 2026-11-13 — **A3/A4 audit corrections** (student-approved after the final read-only pre-commit audit):
  1. `cumulative_billed` validates every job-log entry and refuses malformed ones: unknown event, missing fields, non-integer or negative bytes, duplicate or orphan entries. The test that relied on a −1 GB entry was rewritten.
  2. Cross-process budget lock (`_BudgetLock`) around the budget check and the `submitted` reservation; the investigation confirmed there was no concurrency guard before.
  3. The comparison script's `news.yaml` check uses `recorded_hash_matches`: byte-exact or LF-normalised, content-strict.
  4. The `authorisation_incomplete` wording in `docs/data_sources.md` §8.6 now matches the code.

  18 new or rewritten tests; full suite 753 passed. No Google authentication, BigQuery call or extraction; caps, padding, the 828 reference, D47 acceptance, D48, methodology, schema and preregistration unchanged; nothing staged, committed or pushed.
- 2026-11-11 — **D48: provenance correction of the BigQuery evidence** (student-requested, documentation only). A read-only review of the Claude Code transcripts, git history and this PC found:
  - Claude made no BigQuery or Google Cloud call (it only read public docs);
  - the 0.33 TB / 4.1 GB figures, schema, partitioning and sandbox/no-billing statements entered only as text in two student messages (07:50:59 and 07:52:32 UTC), and the student does not recall a console dry run;
  - no project ID, OAuth client, token, `.env`, gcloud configuration or BigQuery output exists.

  Reclassified everywhere as user-reported with unverified provenance; 0.29–0.39 TB / 3–5 GB relabelled as Claude's sample-file estimates; historical statements kept with correction notes. D47 (conditional GO, pilot gate) unchanged. Full extraction is not authorised. Files: this file (header, tracker S1, test-table row, D47/D48 register rows, Known issue 13, RESUME HERE, the historical S1 checkpoint, change log), PLANNING v0.5.14 (§0, §8.1 note, §10.1, §10.2, history), `docs/data_sources.md` §8 status, §8.3, §8.4. Wording in files outside these three documents is corrected separately, not in D48. No code, config, methodology or preregistration change; nothing created, authenticated or queried.

- 2026-11-14 — **Duplicate-aware, English-stream-scoped D47 pilot comparison** (student-approved after a read-only investigation, a read-only pre-commit review and two correction rounds). A read-only investigation found that the comparison used record-id sets, so a duplicated id could give a false `EXACT_MATCH`, and that the raw 2020-07-15 files contain 84 duplicated ids (none in the 828 reference). Changes:
  - `src/atrp/data/gdelt_bq.py`: `pilot_duplicates` / `blocking_duplicates`; `pilot_verdict` FAILED on any blocking duplicate or a malformed section; C1 refuses duplicated ids; reports carry a `duplicates` section that the gate re-checks for internal consistency; English-stream scope (translated-only duplicates diagnostic, approved).
  - `scripts/gdelt_bq_pilot_compare.py`: every pilot row's evidence kept per id (no overwriting); raw rows counted per compared id.
  - Tests: +15 (unit and real-data integration); the vacuous real-data duplicate assertion replaced with exact checks.
  - `docs/data_sources.md` §8.6: reference scope (2020-07-15 only; other July days structural checks only), duplicate rule with its three cases, approval-gate limitation.

  Full suite 1102 passed. Reference SHA-256, July SQL hash, caps, D47 acceptance, C1 conditions (apart from the duplicate refusal), methodology and preregistration unchanged. Duplicate handling for coverage and sentiment remains open. Also recorded (user-reported): Google Cloud project without billing, 0 November usage; `.env` and OAuth done. No BigQuery dry run, query, job or extraction; full extraction not authorised.

## Report evidence log
| Date | Evidence | Location | Presentation | Status |
|---|---|---|---|---|
| 2026-11-11 | M1f symbol history: strict (symbol, ISIN) matching through renames found a hidden Yahoo rights adjustment (SHRIRAMFIN 2020-07-09) that ISIN/current-symbol matching could not see; measured step = theoretical rights factor to 6 digits; HDFCBANK circular with two dates resolved by the official files. Strong "identifiers change over time" and "verify coverage, not just agreement" examples | `docs/data_sources.md` §7, `config/symbol_history.yaml`, `tests/integration/test_m1f_symbol_history_real_data.py` | 3 (Data) / 5 (Evaluation) | Real output |
| 2026-11-11 | M1e validation: 1,086 anomalies in append-only SQLite with holiday vs missing session vs missing value distinguished; dry run → scratch-copy proof of atomic rollback and duplicate-write refusal → approved write; recorded rows = recomputation (test). Good "flag, never fix" and "test the safeguard before the irreversible step" examples | `docs/validation_report.md`, `docs/data_sources.md` §6, `tests/integration/test_m1e_real_data.py` | 3 (Data) / 4 (Implementation) / 5 (Evaluation) | Real output |
| 2026-11-11 | D43: exact location of Yahoo's hidden adjustments by binary search on official prices; NSE-circular evidence with matching theoretical rights factors (BHARTIARTL, GRASIM); point-in-time proof + tests that back-adjusted signals cannot look ahead; exclusion-window accounting example | `docs/data_sources.md` §5, `config/price_level_reconciliation.yaml`, `tests/unit/test_signal_integrity.py` | 3 (Data) / 4 (Implementation) / 5 (Evaluation) | Real output |
| 2026-11-11 | Corporate actions verified against official NSE bhavcopy: reconstruction exact for 39/49 stocks, and discovery of unrecorded/misrecorded Yahoo adjustments (strong "never trust one data source" example); TMPV demerger evidence + exclusion decision | `docs/data_sources.md` §4, `config/corporate_actions_review.yaml`, `config/universe_exclusions.yaml` | 3 (Data) / 5 (Evaluation) | Real output |
| 2026-11-10 | Calendar cross-check: library calendar vs data vs NSE circulars; found XBOM lacks special sessions, Yahoo placeholder rows on holidays, and a blind spot where both sources miss NSE sessions (good "triangulate sources" example) | `docs/data_sources.md` §3, `config/calendar_reconciliation.yaml` | 3 (Data) / 5 (Evaluation) | Real output |
| 2026-11-10 | yfinance adjustment investigation: 43/43 split events and 869/869 dividend change points, from real downloads (good "verify the data provider, don't assume" example); full-download provenance (51 rows, SHA-256-verified Parquet) | `docs/data_sources.md` §2, `scripts/investigate_adjustment.py` | 3 (Data) / 4 (Implementation) | Real output |
| 2026-11-10 | Constituent snapshot provenance: official NSE Indices file, URL + IST time + SHA-256, validation (ISIN check digit, exactly 50), real load output; survivorship limitation (D2) stated in the source note | `src/atrp/data/constituents.py`, `tests/unit/test_constituents.py`, PROJECT_STATUS test table | 3 (Data) / 4 (Implementation) | Real output |
| 2026-11-10 | Database implementation: schema v1 with D33 triggers; DB-01–DB-16 test output (61 DB tests); NULL-CHECK defect found by testing and corrected with approval (good "testing finds design bugs" example) | `src/atrp/data/schema.sql`, `tests/unit/test_db.py`, `docs/database_design.md` §4 | 3 (Design) / 4 (Implementation) | Real output |
| 2026-11-10 | Windows environment record: toolchain versions, Stage A/B/E smoke-test output, real RELIANCE.NS / ^NSEI download, SQLite 3.45.1 | `docs/environment.md`, `requirements-lock.txt` | 2 (Setup) | Real output |
| 2026-11-10 | Database design: ER diagram, table definitions, normalization (1NF–BCNF, nullable-unique note), partial/full dependency examples, redundancy management, planned DB tests | `docs/database_design.md`, `docs/report_evidence/er_diagram.png` | 3 (Design) | Design — implemented in M1a (see the implementation row above) |
| 2026-11-10 | Deviation record: M7 LSTM / H3 likely not evaluated (time); dashboard reduced; GenAI tool set reduced (if D36/D37 approved) | `docs/PLANNING.md` §9.7 | 5 (Evaluation) | Planned deviation — to be confirmed |
