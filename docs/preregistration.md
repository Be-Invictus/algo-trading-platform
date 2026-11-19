# Preregistration — AI-Augmented Algorithmic Trading Research Platform (ATRP)

> **STATUS: DRAFT FOR OWNER REVIEW (prepared 2026-11-19). NOT COMMITTED. NOT FROZEN.**
> This document becomes the preregistration only when the project owner approves it and it is committed. It must be
> committed **before the first experiment run** (PLANNING §6.6.7 freeze rule; D59 order: 2-stock dry run →
> preregistration commit → pipeline). Draft base: `main` at `7c8e8d8`, with the uncommitted S8 documentation
> (PLANNING v0.5.33) and the D59 runner accepted by the owner on 2026-11-19.
>
> Owner decisions on this draft (2026-11-19): (1) cost scale 1× only, 0× and 2× recorded as not run; (2) cost-provenance
> labels added to the result tables (§8.2); (3) the freeze-rule sentences in §6.3 and §12 approved (§12 in the narrow
> wording of decision 3B); (4) hypothesis criteria frozen by reference (§2). Nothing in this draft was decided by its
> author.

---

## 1. Purpose and status of this document

**Research question (project scope):** *Does news sentiment and agentic reasoning improve technical trading strategies,
and in which market regimes?* Market: NSE, Nifty 50 constituents, `^NSEI` benchmark, IST.

**What this document fixes, before any experiment runs:** the experiment that will be executed for this submission
(D59 baseline), its universe, evaluation period, strategies, benchmark, execution and cost assumptions, regime
definition, metrics, reporting rules and the exact frozen inputs; and the status of the three hypotheses.

**What it does not contain:** no results. The 2-stock dry run of 2026-11-19 (§13) was a script check; its outputs are
not results and are not reported here. **The full D59 baseline (48 stocks × 4 = 192 runs) has not been executed.**

**Submission path — Path B (owner decision 2026-11-18, D49 E3).** The full historical GDELT extraction and the full
FinBERT scoring are not authorised for this submission; the news-coverage threshold X is not calculated. Consequently
no sentiment hypothesis can be evaluated, and the only experiment is the descriptive technical baseline (D59).

**Authority.** Decisions are cited by their register IDs (`docs/PLANNING.md` §0 and §10.1; `PROJECT_STATUS.md`
decision register). The referenced methodology is **`docs/PLANNING.md` (Planning Document — AI-Augmented Algorithmic
Trading Research Platform), version v0.5.33**, as contained in the **same commit as this file**; this document and
that version are frozen together by that commit. That version also records the owner's decision to run Schedule A at
1× only, with the 0× and 2× sensitivity runs not run (PLANNING §6.1 note and §9.2 M4 row; §8.4 here). Where this
document summarises PLANNING, the PLANNING text in that commit governs. This document introduces no new rule.

---

## 2. Hypotheses and their pre-declared status

| Hypothesis | Pre-declared outcome for this submission | Reason (decision) |
|---|---|---|
| **H1** — the hybrid beats its technical parent in trending regimes | **Not evaluated (time)** | Path B (D49 E3, owner 2026-11-18): no full GDELT extraction, no full FinBERT scoring, X not calculated |
| **H2** — the sentiment advantage is smaller in sideways regimes | **Not evaluated (time)** | As H1 |
| **H3** — the LSTM does not consistently outperform simple technical rules | **Not evaluated (time)** | LSTM feasibility gate not passed (D46/D49 schedule arithmetic); M7 not implemented in this submission (D51, 2026-11-14) |

Rules that follow from this (CLAUDE.md research-integrity rules; PLANNING §6.6.2, §9.6):

1. **No hypothesis test is run.** No Wilcoxon test, no bootstrap bound, no Holm/Bonferroni adjustment and no power
   simulation is computed on real data. No random seed is selected or used (D59).
2. No baseline output is presented as evidence for or against H1, H2 or H3, and no hypothesis is evaluated under
   loosened criteria.
3. **Hypothesis criteria — frozen by reference, not applied.** The pre-specified criteria are incorporated by reference,
   without paraphrase or change, from **`docs/PLANNING.md` version v0.5.33, in the same commit as this file**:
   - §6.6.1 Common setup (strategies and hybrid rule, primary runs, statistic, cell eligibility, universe, evaluation
     start, exclusion windows, minimum sample, inference, including the Wilcoxon implementation decisions and edge
     cases);
   - §6.6.2 Outcome categories;
   - §6.6.3 H1 — hybrid beats technical in trending markets;
   - §6.6.4 H2 — the sentiment advantage is smaller in sideways markets;
   - §6.6.5 H3 — LSTM does not consistently outperform simple technical rules (revised), with δ = 0.20 (D22);
   - §6.6.5a H3 aggregation rule (the only H3 decision rule);
   - §6.6.6 Assumptions and limitations;
   - §6.6.7 Bootstrap and power simulation (D24), including the S6-B1–S6-B12 implementation decisions and the freeze
     rule.

   The text of those sections in that commit is authoritative; this list only locates it. The criteria would apply
   unchanged to any future evaluation; they are not applied in this submission.
4. **H3 qualified-support logic (audit C6)** is recorded as **unresolved and not applicable to this submission**: no H3
   statistic is computed (D51; PLANNING §10.2). It has not been fixed.
5. **News-coverage threshold X:** not calculated (Path B). The H1/H2 cell-eligibility rule (≥ 60 sessions and news
   coverage ≥ X%) is unchanged and no X value is set (PLANNING §6.6.1).
6. **No-news handling (D38 option (a), owner 2026-11-18):** with no sentiment available, the hybrid follows its
   technical parent, the session is marked `sentiment_missing`, and the share of hybrid decisions taken without
   sentiment is reported. Missing news is never treated as neutral sentiment. Recorded here as the frozen rule; it is
   not exercised on real data in this submission.
7. **Hybrid (D58, owner 2026-11-18):** sentiment aggregation and the hybrid rule (PLANNING §6.6.1: enter only if the
   technical signal is long and the 5-session mean sentiment ≥ 0; force exit if it is ≤ −0.3; mean over the headlines
   actually available; D38 option (a) for sessions without news) are to be implemented and tested **on synthetic
   data only** (not yet implemented when this document was prepared). No real-data sentiment or hybrid result is
   produced. Synthetic tests verify the implementation only and are
   not evidence of real-market performance.

---

## 3. The experiment: D59 baseline (descriptive only)

Source: PLANNING §0 D59 (owner decision 2026-11-18).

| Factor | Pre-registered value |
|---|---|
| Strategies | MA 50/200 (`ma_50_200`), RSI(14) (`rsi_14`), Bollinger(20, 2σ) (`bollinger_20_2`) — frozen `config/strategies.yaml` (§5) |
| Benchmark | **"buy-and-hold with mandatory corporate-action exclusion windows"** (D43): target 1 on every evaluated session, executed by the same engine with the same rules (PLANNING §6.2.4: identical treatment) |
| Universe | The **48 D41-eligible** stocks of the 49-stock research universe (§4) |
| Evaluation period | Per stock, from its **D57 evaluation start** (§6) to the common run end (§6.3) |
| Costs | **Schedule A (standardized), scale 1× only**, reference broker Zerodha (equity delivery), brokerage ₹0 (§8); 0× and 2× sensitivity runs **not run** (§8.4) |
| Regime labels | **Primary** (trailing, unsmoothed) from the frozen classifier artifact (§9) |
| Statistic | Descriptive metrics per (stock, strategy) from one continuous backtest, for the whole run and per regime cell (§10) |
| Runs | 48 stocks × (3 strategies + 1 benchmark) = **192** backtests, run identifiers `(standardized, 1.0, primary)` |
| Hypothesis tests | **None** (§2) |
| Random seeds | **None needed or used**: the backtests are deterministic and use only frozen configuration (D59) |

---

## 4. Universe (D41, D42, D43 Option C, D55)

**4.1 Rule (D41, approved 2026-11-10; copied verbatim from PLANNING §6.6.1, bullet "Universe (D41)", as required
there).**

> **Universe (D41):** all 50 snapshot-1 constituents by default. A stock is excluded only if the provider has no usable data for it, or it has < 252 valid sessions after the 200-session indicator warm-up (excluded corporate-action periods are not valid sessions). Later-listed stocks enter from their first valid session. A runtime reduction is allowed only on a measured runtime estimate, in the steps 50 → 40 → 30 → 20 (never below 20), taking the first N non-excluded stocks of the frozen order in `config/universe_order.yaml`. The same universe is used for every strategy and hypothesis, and any reduction is reported as a deviation with its reason, selected and excluded stocks, and runtime estimate. The full rule is copied into `preregistration.md`.

**CLAUDE.md research-integrity rule (not part of the copied text above):** Stocks are never selected by performance or
any result (CLAUDE.md, Universe (D41): "never select stocks by performance or any result").

**4.2 Outcome under the frozen inputs.**

| Step | Count | Stocks | Decision |
|---|---|---|---|
| Snapshot-1 constituents (NSE Indices official list, D40) | 50 | — | — |
| Excluded by decision | 1 | TMPV (demerger; reason `corporate_action_excluded`) | D42 option C, `config/universe_exclusions.yaml` |
| **Research universe** | **49** | — | — |
| D41-ineligible | 1 | ADANIENT (43 valid sessions after warm-up < 252; reason `insufficient_valid_sessions`; verified history starts 2025-11-17 under D43 Option C) | D41 rule 2, `config/d41_eligibility.yaml` |
| **D41-eligible (experiment universe)** | **48** | all other research stocks | — |

ADANIENT stays listed in every universe table but is never backtested. Every report states 49 research and
48 eligible stocks, with the reasons.

**4.3 No runtime reduction.** The selection uses D41 step 50 (no reduction); none is planned. Any reduction would be a
recorded deviation under §4.1.

**4.4 D55 shortened histories (Option C, owner 2026-11-16).** BHARTIARTL, GRASIM, ITC, RELIANCE, SHRIRAMFIN, TATASTEEL
and TRENT are evaluated only from the ex-date E of their latest D43 window, with a fresh ₹10 lakh ledger at E (flat, no
receivable); verified prices before E are used for indicator warm-up only; 12,570 verified stock-sessions are
excluded; **TRENT has only 210 evaluated sessions** (known issue 19). D55 exclusions are reported separately from D41
(D41 unchanged). BAJFINANCE is unaffected.

---

## 5. Strategies (frozen `config/strategies.yaml`, SHA-256 `323a6857…456f47c1`)

Contract (PLANNING §3, D45, D50): each strategy returns an integer target in {0, 1} for every session, decided with
data up to and including close *t*; no internal shift; long/flat only; input = split-adjusted `signal_close` only
(D50 P5c); unverified or missing closes are missing rows, never forward-filled, and a missing close holds the previous
target (D44 M3-4, D50 C4); exact float comparisons (D50 P5d); target 0 before readiness (D50 P4).

| Strategy | Rule (D45, D50) | Warm-up (valid closes) | At readiness |
|---|---|---|---|
| `ma_50_200` | Level-based: long when SMA50 > SMA200, flat when SMA50 < SMA200; SMA50 = SMA200 → 0 (P1) | 200 | Level rule applies immediately (P4) |
| `rsi_14` | Wilder RSI(14), seeded with the simple mean of the first 14 changes then α = 1/14 (P5a); enter when RSI < 30, exit when RSI > 70 (strict); average gain = average loss = 0 → RSI 50, no signal (M2-D3); average loss = 0 < average gain → RSI 100 (P5b) | 15 | Flat until a fresh entry trigger on or after readiness (P4) |
| `bollinger_20_2` | Bands = SMA20 ± 2σ, population σ (ddof = 0, P2); enter when close < lower band, exit when close ≥ middle band (P3); σ = 0 has no special case (P5e) | 20 | Flat until a fresh trigger (P4) |
| Buy-and-hold benchmark | Target 1 on every evaluated session | — | First target at the start close (D57) |

The hybrid rule is not run (§2.7). The screener section of the same file (M5, display only) feeds no experiment; the
file hash is the strategy-config hash in every run manifest.

---

## 6. Evaluation period

**6.1 Evaluation start (D57, owner 2026-11-18; copied verbatim from PLANNING §6.6.1, bullet "Evaluation start (D57)",
as required there).**

> **Evaluation start (D57):** one common start per stock for every strategy, the benchmark and every statistic: start(s) = the later of the first TradingCalendar session on or after 2015-01-01 and R(s), the session of the stock's 200th valid `signal_close` (M2 signal loader: verified rows on D35 sessions only; non-session and unverified rows excluded; no forward-fill). The first target is at the close of start(s), the first fill at the next open; the 15 / 20-close RSI and Bollinger warm-ups do not move it. D55 stocks start at their ex-date E. Result: 32 stocks 2015-01-01, 9 later, 7 at E; ADANIENT D41-ineligible. Copied into `preregistration.md`.

**From the D57 record (PLANNING §0, row D57; quoted, not part of the copied text above):** the start is
"used identically by every strategy (MA 50/200, RSI(14), Bollinger(20, 2σ)), by the buy-and-hold benchmark, and by every metric and statistic"; R(s) is the 200th valid `signal_close` "as counted by the M2 signal loader (`atrp.data.signals`)"; "D41's placeholder-inclusive count is not used for readiness."; and, for the seven D55 stocks, "E is after R(s) for all seven".

**6.2 Resulting start table** (recomputed 2026-11-18 for D57 and reproduced exactly by
`tests/integration/test_d57_starts_real_data.py`, 2026-11-19):

| Basis | Count | Stocks and starts |
|---|---|---|
| 2015-01-01 (study start) | 32 | ADANIPORTS, APOLLOHOSP, ASIANPAINT, AXISBANK, BAJAJ-AUTO, BAJAJFINSV, BEL, CIPLA, COALINDIA, DRREDDY, EICHERMOT, HCLTECH, HDFCBANK, HINDALCO, HINDUNILVR, ICICIBANK, INFY, JSWSTEEL, KOTAKBANK, LT, M&M, MARUTI, NESTLEIND, NTPC, ONGC, POWERGRID, SBIN, SUNPHARMA, TATACONSUM, TCS, TITAN, ULTRACEMCO |
| Readiness R(s) later than 2015-01-01 | 9 | TECHM 2016-01-08, INDIGO 2016-09-01, BAJFINANCE 2017-06-30, BSE 2017-11-23, SBILIFE 2018-07-19, HDFCLIFE 2018-09-05, MAXHEALTH 2021-06-10, ETERNAL 2022-05-13, JIOFIN 2024-06-14 |
| D55 clean start E | 7 | TATASTEEL 2018-01-31, SHRIRAMFIN 2020-07-09, BHARTIARTL 2021-09-27, RELIANCE 2023-07-20, GRASIM 2024-01-10, ITC 2025-01-06, TRENT 2026-01-01 |
| D41-ineligible (no start) | 1 | ADANIENT |

**6.3 Run end.** One common end session for all stocks: the latest TradingCalendar session on or before D, the
earliest inclusive `requested_end` of the research universe's current price downloads, after checking that the D43
execution build was made from exactly those downloads (the D52 `latest_common_session` rule, reused). With the frozen
data inputs of §12 this is **2026-11-09**. No later data is added after this commit without a dated amendment.

**6.4 Calendar (D35).** `atrp.data.calendar.TradingCalendar` = `exchange_calendars==4.13.2` XBOM plus
`config/calendar_reconciliation.yaml`; only NSE primary evidence changes a session. Because XBOM records holidays only
to 2026-12-31, the calendar used by the runner extends at most to that date; this only serves to resolve assumed
dividend payment sessions after the run end (§7.4).

---

## 7. Data, execution and ledger

**7.1 Price data (D43, D44, D56).** Signals use split-adjusted `signal_*` prices only; fills and the ledger use
reconstructed unadjusted `exec_*` prices only, from the D43 execution build `d43_execution_20261116T135933IST`
(§12). Unverified stock-periods are never used, not even for warm-up. TATACONSUM 2024-07-18..25 uses the official NSE
values (D56, `config/price_corrections.yaml`). Yahoo `Adj Close` is diagnostic only and never used for P&L.

**7.2 Execution (PLANNING §6.2, D44, D53, D54).**
- One `BacktestEngine` and one `ExecutionConfig` for every run; comparison code refuses runs whose execution, cost,
  regime or D43 window identifiers differ (PLANNING §2 principle 2; `check_comparable`).
- Target decided at close *t*, filled at the open of *t+1*; the open is the execution open rounded to the nearest
  paisa at the point of use, with an error if the stored price differs from the rounded one by ≥ ₹0.005 (D44 M3-3).
- No valid open on the fill session → the order is deferred to the first subsequent valid open; at most one
  outstanding deferred order per instrument; a session without a close is marked at the last valid close (0% return)
  and the previous target is held (D44 M3-4). The engine reads D35 sessions only (M3-5); special sessions, including
  Muhurat, are normal sessions (M3-6).
- Buy fill = open × (1 + s), sell fill = open × (1 − s), s = slippage (§8).
- Sizing (D54): initial quantity floor(cash / fill price), reduced by one share while q × p + total cost > cash;
  q = 0 → `unaffordable`. Cost total (D53): components at full precision (Decimal), aggregated, rounded once to ₹0.01,
  ROUND_HALF_UP; the same total in sizing and ledger.

**7.3 Ledger (PLANNING §6.2, D14, D20).** Initial capital ₹10,00,000 per (stock, strategy) run; integer shares only;
no leverage; idle cash earns 0%; order sizing uses cash only. Equity_t = cash + shares × unadjusted close + dividend
receivable. Invariants (cash ≥ 0, integer shares ≥ 0, receivable ≥ 0, equity identity) are asserted after every event;
a violation raises an error and is never clamped. Daily return = equity_t / equity_{t−1} − 1 from the ledger only
(D44 M3-1).

**7.4 Corporate actions (PLANNING §6.2.4, D21, D42, D55).** Splits and bonuses change the share quantity on the
ex-date (fractional entitlement credited as cash). Dividends become a receivable on the ex-date and cash on the payment
date; payment dates are a **modelling assumption: payment assumed 30 days after ex-date** (rolled forward to the next
session; tagged `payment_date_assumed`) — not the Companies Act rule, whose 30 days run from the declaration date.
Dividend amounts = served dividend × F (D42 assumption) and are **unverified** (D51). Dividend taxation is ignored
(gross dividends).

**7.5 Corporate-action exclusion windows (D43; copied as required by PLANNING §6.6.1).** For each verified demerger or
rights issue (and TRENT 2026-01-01), the engine forces the target to 0 at close E−2 (sale at open E−1). The strategy's
own target at close E−1 may fill at open E, and the stock-level return on E is excluded. Equity always comes from
actual fills, cash, shares and costs. The rule applies identically to all strategies and to the benchmark, which is
labelled "buy-and-hold with mandatory corporate-action exclusion windows". Forced exits, re-entry costs and missed
exposure are reported. Unverified stock-periods are excluded entirely, including from indicator warm-up.
**Check against the frozen inputs (2026-11-19):** all 8 windows in the window table (SHA-256 `0f0b23f9…`) belong to
the seven D55 stocks and have their forced decision (E−2) before the stock's evaluation start (the latest window of
each is its D55 start E). No window therefore acts inside any D59 evaluation period, so window-related forced exits,
re-entry costs and missed exposure are zero by construction; the runner counts forced-exit cycles and reports them as
observed. (A separate missed-exposure measure is not implemented — D43 (7), deferred to M4/M9 reporting.)

---

## 8. Transaction costs (frozen Schedule A; `config/costs/standardized.yaml`, SHA-256 `4dcc7dc3…cdb4808`)

**8.1 Components (status `frozen`, C3, owner 2026-11-14; NSE equity delivery; reference broker Zerodha).**

| Component | Category | Value | Side | Provenance label |
|---|---|---|---|---|
| Brokerage | broker-dependent | 0 (₹0, Zerodha delivery) | buy & sell | `primary_verified` (Zerodha page fetched by Claude Code; verifier accepted by the owner, C2) |
| STT | statutory, universal | 0.1% of turnover | buy & sell | `secondary_only` |
| Stamp duty | statutory, universal | 0.015% of turnover | buy | `secondary_only` |
| NSE transaction charge (incl. IPFT ₹0.01/crore) | exchange, universal | 0.00307% (₹307 per crore) | buy & sell | `primary_verified` (owner, NSE/FA/73061, effective 2026-03-01; no later-circular check) |
| SEBI turnover fee | regulatory, universal | ₹10 per crore | buy & sell | `secondary_only` |
| GST | statutory, universal | 18% of (brokerage + NSE transaction charge + SEBI fee) | buy & sell | `secondary_only` |
| DP charge | broker/depository-dependent | ₹15.34 per scrip per sell day (GST-inclusive; no further GST) | sell | `primary_verified` (as brokerage) |
| Slippage | — | 10 bps per side (price adjustment, reported separately) | buy & sell | `modelling_assumption` (approved 2026-11-14) |

**8.2 Standardized schedule.** One rate per component applied to every trade from 2015 to the run end, so that cost
differences between periods do not come from changing tax rates (PLANNING §6.1). Every results table states
"Schedule A (standardized), scale 1×; reference broker: Zerodha (delivery), brokerage ₹0" — a reference-broker
assumption, not a universal one — and reports each component's provenance label, with the `secondary_only`
components listed as a limitation (PLANNING §6.1; C1 closed with this limitation, D51). Implementation: every row of
`summary.csv` carries `cost_provenance` (component = label, copied from the frozen schedule, slippage included) and
`secondary_only_components` (currently `stt;stamp_duty;sebi_fee;gst`); the run manifest records the same labels.

**8.3 Not run.** Cost Schedule B (historical) is a Should-have and is not part of this experiment.

**8.4 Cost-scale sensitivity (0× and 2×): NOT RUN** (owner decision 2026-11-19, option (a)). D59 fixes the experiment at
Schedule A **1× only**, and D59 is not amended. The 0× (frictionless) and 2× sensitivity runs described in PLANNING §6.1
("Sensitivity: Schedule A at 0×, 1× and 2×"), in PLANNING §9.2 (M4: "baseline regime table (Schedule A at 0/1/2×)")
and in the slippage rationale of the frozen `config/costs/standardized.yaml` ("Bracketed by the 0x (frictionless) and
2x (20 bps) sensitivity runs") are **not run in this submission**. No result is reported or implied for them; the
frozen files are unchanged. This decision is recorded in PLANNING v0.5.33 (§6.1 note; §9.2 M4 row), where the original
0×/1×/2× plan text is kept.

---

## 9. Market regimes (PLANNING §6.5, D16; frozen `config/regimes.yaml`, SHA-256 `471c9b17…d9ad8492`)

- **Primary — trailing, unsmoothed**, on `^NSEI` close using data up to and including session *t*: **bull** if
  R126 > +10% and close > MA200; **bear** if R126 < −10% and close < MA200; **sideways** otherwise; strict
  comparisons; labels from 2015-01-01. Missing-close rule (R1, owner 2026-11-14): valid closes only; no label on a
  missing close; nothing filled.
- Labels come from **one** classifier run, reused identically everywhere: manifest
  `regimes_primary_20261114T113310IST.json`, label file SHA-256 `ece22bc4…b9688f1` (§12).
- Attribution (descriptive, PLANNING §6.6.6 (5)): the return over interval *t* (close *t−1* → close *t*) belongs to the
  label of session *t*; the first session of a run has no return; return sessions before 2015-01-01 are ignored; an
  unlabelled session is counted and never filled, interpolated or given metrics; stale-mark zero returns stay in their
  cell. The number of **switch-day** returns (label *t* ≠ label *t−1*) is reported as an attribution limitation.
- Robustness variants (R1 thresholds ±7.5% / ±12.5%; R2 retrospective smoothing `smoothed_retro`) are Should-haves,
  not defined and **not run**. F1 (D51): the frozen file still carries a stale "PROPOSED" comment on the
  missing-close rule; the rule is approved and the file is unchanged so that its hash stays valid.

---

## 10. Metrics (M4 T1/T2, owner definitions 2026-11-18; `atrp.analytics.metrics`, `atrp.analytics.regime_slicing`)

Computed from the ledger equity of one continuous run per (stock, strategy); nothing is re-priced or re-costed.
Cells: **whole run**, **bull**, **bear**, **sideways**.

| Metric | Definition | Cells |
|---|---|---|
| Excess return | x_t = r_t − rf_daily, rf_daily from §11 | all |
| Sharpe (annualized) — the primary statistic of PLANNING §6.6.1 | mean(x) / std(x, ddof = 1) × √252; undefined (NaN with reason) with < 2 observations, a flat cell or zero standard deviation | all |
| Sortino | mean(x) / DD × √252, DD = √(mean(min(x, 0)²)) over all valid sessions; rf as the minimum acceptable return | all |
| Exposure | mean over return sessions of (shares held at close *t* > 0) | all |
| Flat cell | no return interval in the cell had a position at either end; Sharpe and Sortino undefined (`flat_cell`) | all |
| Sharpe standard error | √((1 + SR² / (2P)) / (N / P)), SR annualized, P = 252, N = valid return observations (PLANNING §6.6.6 (4)) | whole run |
| Maximum drawdown | max_t (1 − E_t / max_{s≤t} E_s) | whole run |
| CAGR | (E_N / E_0)^(P / N) − 1 | whole run |
| Completed cycles, win rate | cycle = buy fill to sell fill (forced exits included); win only if cycle P&L > 0; an open final position is reported separately and excluded from the win rate | whole run |
| Costs | total charges, slippage cost, number of fills, deferred fills, stale marks | whole run |

Also reported per run: number of return sessions per regime including `unlabelled`, switch days, evaluation start and
basis (§6.2), and the D55 flag.

**Cell sample sizes.** The ≥ 60-session cell-eligibility minimum of PLANNING §6.6.1 belongs to the hypothesis tests and
is not applied to these descriptive metrics; every cell is reported with its number of return sessions (n), and
undefined metrics are reported with their reason, never imputed.

---

## 11. Risk-free rate (PLANNING §6.3, D15; frozen `config/risk_free.yaml`, SHA-256 `8cc9c65a…2da859`)

`y_bar` = 0.05731281028368795 (5.7313% p.a.) = mean of the **564 numeric-yield observations** of the RBI 91-day
T-bill implicit yield at cut-off (actual/365) in the approved window 2015-01-01..2026-11-09 (observed sample
2015-07-02..2026-06-24). `rf_daily` = (1 + y_bar)^(1/252) − 1 = 0.00022117764949491914. 252 sessions per year
everywhere. Uncovered periods 2015-01-01..2015-07-01 and 2026-06-25..2026-11-09 and five published auction dates
without a yield are documented limitations, never filled (sensitivity 5.5242%–5.8664%; count correction of
2026-11-14 recorded in `PROJECT_STATUS.md`, frozen-methodology section; D51).
The period average uses the whole window after the fact; it is an evaluation benchmark, not a trading input.

---

## 12. Frozen inputs (SHA-256, verified 2026-11-19)

| Input | Path | SHA-256 |
|---|---|---|
| Settings | `config/settings.yaml` | `8654c16d737e4a4b3d10881071300bcef64ab5e7163db5477062c69237ce6280` |
| Strategies (frozen) | `config/strategies.yaml` | `323a6857df35dc440d529bc1669e27c25105bf2fbf790e7a286bbbfb456f47c1` |
| Cost Schedule A (frozen) | `config/costs/standardized.yaml` | `4dcc7dc3745acd2da021b3920097db903c8c7ec9adbcc2eca8ed578d7cdb4808` |
| Regimes (frozen) | `config/regimes.yaml` | `471c9b17464c59352feb12e3536758914484eb19b43bcef9ba0c1667d9ad8492` |
| Risk-free (frozen) | `config/risk_free.yaml` | `8cc9c65af6914d6621cae13a06032a178980fe98710e657e84a36ea97d2da859` |
| Calendar reconciliation | `config/calendar_reconciliation.yaml` | `d457c689c9293a21e271dc137642fe67bfa16dfa2226a1c64a90901bc53d4a3c` |
| D41 eligibility | `config/d41_eligibility.yaml` | `78a12801b68fea924c0f5393151e6a867150dc14fc9e6b6a4310105337411298` |
| Universe exclusions | `config/universe_exclusions.yaml` | `2e84cc18e18aca6d5557d5fa2122b1c998932684252ba88e636b741382d30439` |
| Universe order (frozen) | `config/universe_order.yaml` | `605a74e07f14a5e855874c02e08d872c627a791dbcae5d05cb7fa33fe9a2d407` |
| Price corrections (D56) | `config/price_corrections.yaml` | `48717c687f3ae918468cc5d9d39f4e501f0f81db0529b1aa0ef42619c455d9b9` |
| Corporate-action overrides (D43) | `config/corporate_action_overrides.yaml` | `83516034ddbbc44454897c7ca4c97c824126c32b8d14d1fcff8b0610ec2a3ff8` |
| D43 execution build manifest (named by the D41 file) | `data/manifests/d43_execution_20261116T135933IST.json` | `2565d4e2db5696e96657b851a79b4bc63531bf02fdf99240fe3f03ab0fa71065` |
| D43 window table (named by that manifest) | — | `0f0b23f991f02dab0a33849b99d86904b717c41887a14134ab6f65fdb53805cc` |
| Regime label manifest | `data/manifests/regimes_primary_20261114T113310IST.json` | `1b4ec222b0631b4991c9dc0a59ac9720104a87d2b77d61f1bdb3ede64969f1d7` |
| Regime label file (named by that manifest) | — | `ece22bc4c1a25e95998fbbc24e2fe65dbfe30d6384828fd78ac961876b9688f1` |
| Dependencies | `requirements.txt` | `c9d34ca92f6ec53ab964823a9580284fde9683dbc01c26efdb659a75c50c59fb` |

Files under `data/` are git-ignored; their hashes here and in each run manifest bind the results to them. Per-stock
execution, M1d and signal file hashes are checked by the loaders against the execution manifest and recorded in every
run manifest. A change to any input fixed in this table is a later change to this document and is made only as a
dated amendment (§16).

---

## 13. Implementation and execution (not methodology)

- **Code:** `experiments/run_baseline.py` (runner) and `src/atrp/experiments/baseline.py` (D57 start table, D55 clean
  start from the hash-checked window table cross-checked against the engine-input loader, benchmark targets, summary
  rows); M2–M4 modules unchanged. Task 5 (runner, tests, dry run) accepted by the owner 2026-11-19; the later
  cost-provenance label change and the runner's output-path fallback were accepted by the owner on 2026-11-19 with
  this document. Tests: `tests/unit/test_baseline.py` (synthetic),
  `tests/integration/test_d57_starts_real_data.py` (D57 table), `tests/integration/test_baseline_runner_manifest.py`
  (one-stock dry run written only to a temporary folder: cost-provenance labels in the manifest and in every summary
  row); full suite 1652 passed on 2026-11-19, then 1657 passed after the cost-provenance labels and the end-to-end
  check (owner decisions 2 and 3B review), then 1678 passed after the frozen-preregistration gate and its 21
  temporary-repository tests in `tests/unit/test_baseline.py`, all on the uncommitted working tree.
- **Outputs per run:** `results/<run_id>/manifest.json` (git commit and dirty flag, config and data hashes, seeds =
  not used, package versions, Python version, platform, calendar, universe, start counts, output hashes),
  `starts.csv` (all 49 research stocks), `summary.csv` (one row per stock × strategy × cell, each carrying the result
  label), `equity.parquet` (daily ledger series). The output directory is created only after every run succeeded.
- **Gate (owner decision 2026-11-19, option (b)):** the runner refuses a full run unless (1) this file is tracked and
  unmodified; (2) `git status --porcelain` is empty (untracked files included); the runner's own output folders
  `results/dryrun_baseline_*/` and `results/baseline_*/` are git-ignored by two anchored `.gitignore` rules (owner
  decision B2, 2026-11-19) and are bound by their manifests instead, while any other untracked file, including any
  other file under `results/`, keeps the gate closed; (3) the file carries exactly one status line in the approved
  frozen wording; (4) the date
  in that line equals the committer date of the latest commit touching this file (the freeze commit, read from Git
  metadata); and (5) that commit's parent holds the draft version, which differs only in the status block (approved
  two-commit sequence: draft commit, then freeze commit). Only `--dry-run` runs without the gate.
- **Dry run (2026-11-19):** INFY and RELIANCE, 8 runs, `results/dryrun_baseline_20261119T193324IST`, labelled
  "DRY RUN - script check only (D59); these outputs are not results". It checked the pipeline mechanics (including an
  exact match of the INFY MA 50/200 run with the accepted G4 integration check); its figures are not results and are
  not used in any report.
- **Full run:** **not executed.** It is launched only after this document is frozen by the two-commit sequence, the
  gate above passes, and the owner separately authorises the launch.
- **Failure handling:** this document defines no failure or retry rule for the baseline pipeline. The general slip
  protocol (PLANNING §9.6) applies; the H1/H2 pipeline-failure row is not applicable under Path B (§9.6, R2c).

---

## 14. Reporting rules

1. Every baseline table and figure carries the label: "Descriptive baseline result (D59, Path B): not evidence for or
   against any hypothesis; H1, H2 and H3 not evaluated (time)", and states the cost schedule and scale, the reference
   broker assumption and the regime variant.
2. Per-regime figures are point estimates over non-contiguous sessions with their n; no regime-level significance is
   stated or implied.
3. Long/flat strategies cannot profit in bear regimes; "better" there means losing less (PLANNING §6.6.6 (7)).
4. Universe counts (49 research, 48 eligible, ADANIENT reason) and D55 exclusions are reported separately (§4).
5. Mock or recorded GenAI output that cites these results is labelled as such (D29 mock-only).
6. Robustness or sensitivity analyses, if any are run, are descriptive and never change a primary outcome.

---

## 15. Limitations recorded before any result

1. Survivorship bias: current constituents only (D2); affects levels more than differences.
2. Cost components `secondary_only` (STT, stamp duty, SEBI fee, GST); NSE transaction charge later-circular check and
   GST on IPFT not verified; slippage is a modelling assumption (§8).
3. Dividend amounts unverified (D42/D51); payment dates assumed (§7.4); dividend taxation ignored.
4. D55: seven shortened histories; TRENT 210 evaluated sessions (known issue 19).
5. D43 verification is sample-based: a transient source error between bhavcopy samples is not detected (known issue 20,
   D56 case).
6. Rights issues / demergers that Yahoo did not adjust: inventory not complete (D51 F3), accepted as a limitation.
7. D41 count differences versus the signal loader for 47 of 49 stocks, cause not fully established; no eligibility
   outcome changes (known issue 18).
8. Engine: split ex-date while flat combined with a buy fill and a missing close is not covered by any test (known
   issue 21; owner decision: deferred, not investigated).
9. Risk-free coverage gaps (§11).
10. Regime attribution of non-contiguous sessions; switch-day returns; possible short, flickering primary episodes
    (`docs/regime_distribution.md`); the primary method is not changed in response.
11. Sharpe estimates from short cells are noisy; standard errors are reported for whole runs.
12. No hypothesis is evaluated (§2): the baseline describes technical strategies only and cannot answer the sentiment
    or LSTM questions.

---

## 16. Freeze rule and amendments

This document is committed before the first experiment run (PLANNING §6.6.7). Any later change is a **dated
amendment** appended below, with its reason and the approving decision; the original-criteria outcome is always
reported next to the amended one. Robustness analyses never change a primary outcome.

### Amendments

_None._
