# Data sources

_Real output only. Every number below comes from a run on Windows 11 recorded in PROJECT_STATUS.md._

## 1. Nifty 50 constituents (D40, M1b)

- **Source:** NSE Indices' official `ind_nifty50list.csv`. The nsearchives copy is the fallback URL.
- **Snapshot 1:** retrieved 2026-11-10T22:36:14+05:30, SHA-256 `f5ba4027…44b3`, 50 rows.
- **Limitation:** the file has no effective date, so `as_of_date` is the retrieval date. These are current constituents only (D2, survivorship limitation).

## 2. Daily prices: Yahoo Finance via yfinance (M1c)

### 2.1 Request settings (fixed in `src/atrp/data/providers/yfinance_provider.py`)

| Option | Value | Why |
|---|---|---|
| Library | yfinance **1.8.0**, `Ticker.history` | Version recorded in every `download` row |
| `interval` | `1d` | Daily bars only (schema) |
| `auto_adjust` | `False` | Keep `Close` and `Adj Close` separately (§2.3) |
| `actions` | `True` | `Dividends` and `Stock Splits` columns are returned |
| `repair` | `False` | yfinance's repair heuristics are off; nothing is changed silently |
| `keepna` | `True` | Rows with missing values are kept for validation (never filled) |
| `end` | inclusive end + 1 day | yfinance treats `end` as exclusive |

Values are stored exactly as served. Only the column labels are normalised (`Adj Close` → `adj_close`, etc.), and the index becomes the session date in IST.

### 2.2 Full download (2026-11-10)

- **Range:** requested 2014-01-01 → 2026-11-09 inclusive. This is `study_period.warmup_start` to yesterday (IST). The current day is never included, because its bar may be incomplete.
- **Result:** **51/51 `ok`** (download ids 1–51), 0 empty, 0 errors.
  - RELIANCE.NS was the single acceptance download (id 1). The other 50 came from the resumable run, which skipped RELIANCE.
- **Storage:** 51 Parquet files, 7,094,262 bytes in total, under `data/raw/prices/<id>_<ticker>/`. Each file's SHA-256 is in its `download` row, and reads verify it.
- **Served index:** tz-aware `Asia/Kolkata` for all 51 downloads. The Phase 0 `yf.download` call returned a tz-naive index; `Ticker.history` does not.

**History depth** (first served session; stocks with a full history start 2014-01-01):

| Ticker | First session | Rows |
|---|---|---|
| INDIGO.NS | 2015-11-10 | 2,715 |
| BSE.NS | 2017-02-03 | 2,412 |
| SBILIFE.NS | 2017-10-03 | 2,249 |
| HDFCLIFE.NS | 2017-11-17 | 2,217 |
| MAXHEALTH.NS | 2020-08-21 | 1,539 |
| ETERNAL.NS | 2021-07-23 | 1,310 |
| JIOFIN.NS | 2023-08-21 | 795 |
| ^NSEI | 2014-01-02 | 3,172 |
| Other 43 stocks | 2014-01-01 | 3,173 each |

- All 7 late listings enter from their first valid session (D41 condition 3).
- D41 condition 2 (≥ 252 valid sessions after the 200-session warm-up) is **not applied here**. It needs valid-session counts after calendar validation and corporate-action exclusions (M1d/M1e).
- On raw row counts alone, every stock has more than 452 rows; the shortest is JIOFIN with 795.

**TMPV.NS (Tata Motors Passenger Vehicles):** Yahoo serves history under `TMPV.NS` from 2014-01-01 (3,173 rows, 6 dividends, 0 splits). This is presumably the pre-rename Tata Motors series; the ISIN (`INE155A01022`) is the old Tata Motors ISIN. How the 2025 demerger appears in this series was **not examined** here. It belongs to the M1d corporate-action and demerger list (D30: affected stock-periods excluded by default).

### 2.3 Adjustment behaviour of yfinance 1.8.0 (`auto_adjust=False`)

Run: `.\.venv\Scripts\python.exe scripts\investigate_adjustment.py`, offline on the 51 SHA-256-verified downloads.

**Finding 1: `Close` (and OHLC) is split-adjusted.**

- Method: for each of the **43** split/bonus events in the data (`stock_splits = k ≠ 0`), compute close(ex-date) / close(previous session).
  - An unadjusted series would show a ratio near 1/k (e.g. 0.5 for a 2-for-1 split).
  - A split-adjusted series would show an ordinary daily move near 1.
- Result: **43 of 43** ratios are near 1 (range 0.947–1.052), none near 1/k. Examples:
  - RELIANCE 2017-09-07, k = 2: ratio 0.994.
  - EICHERMOT 2020-08-24, k = 10: ratio 1.003.
  - SHRIRAMFIN 2025-01-10, k = 5: ratio 0.947 (an ordinary price move, far from 0.2).
- Bonus issues appear as splits. For example, RELIANCE's 1:1 bonus is k = 2, BEL 2017-09-28 is k = 1.1 (a 1:10 bonus), and NTPC 2019-03-19 is k = 1.2. This matches PLANNING §6.2.4's convention, k = new shares per old share.
- Volume: on ex-dates, volume does not jump by a factor of k in most events. That is *consistent with* split-adjusted volume, but not proven by this test. It is checked again in the M1d reconstruction tests ("volume is reconstructed with the inverse factor").

**Finding 2: `Adj Close` is additionally dividend-adjusted; `Close` is not.**

- Method: find every session where the ratio `adj_close / close` changes (relative change > 1e-6).
- Result: **869** change points, all **869** on dividend ex-dates. All **869** dividend ex-dates show a change point, and there are **0** change points on any other date.
- So `Adj Close` differs from `Close` only through dividends: it is not split-adjusted a second time, and there are no other hidden adjustments.
- ^NSEI: no dividends; the ratio is exactly 1.000000 throughout.

**Consequence for PLANNING §6.2.4 (confirmed, no change needed):**
- `split_adj` = served OHLC with `auto_adjust=False`.
- `total_return_adj` = served `Adj Close`, for validation only, never for P&L.
- `unadj` must be **reconstructed** (M1d) as `split_adj × F_t` from the served `stock_splits` events, because Yahoo does not serve unadjusted prices.
- **Not verified here:** the absolute level of the reconstructed unadjusted prices against NSE's official bhavcopy closes. That is the M1d sample check (≥ 5 events), or it is documented as unverified.

### 2.4 Observations passed to validation (M1e). Recorded, not acted on

**Rows with missing values.** These rows are kept, not filled or deleted:

| Date | Weekday | Affected |
|---|---|---|
| 2014-03-22 | Sat | 43 stocks + ^NSEI |
| 2015-02-28 | Sat | 43 stocks + ^NSEI |

`^NSEI` has 12 more rows with missing values, 14 in total:
- **Weekend dates (4):** 2014-03-22 (Sat), 2015-02-28 (Sat), 2019-10-27 (Sun), 2020-11-14 (Sat).
  - 2019-10-27 and 2020-11-14 may be Diwali Muhurat sessions; this is unverified.
- **Weekday dates (10):** 2014-02-17, 2014-04-24, 2014-10-15, 2015-01-01, 2015-04-15, 2016-01-01, 2016-08-12, 2018-01-01, 2019-01-01, 2026-01-15.
  - On these dates the stocks have complete rows; only the index row has missing values.

Whether a date is a holiday, a special session or missing data is decided against the calendar (D35) in M1e, as `UNEXPECTED_SESSION`, `SPECIAL_SESSION` or `MISSING_VALUE`.

**Other observations:**
- **First session:** the stocks start on 2014-01-01, but ^NSEI starts on 2014-01-02.
- **Zero volume:** most stocks have zero-volume rows (2–12 each); ^NSEI has 42, and index volume may not be meaningful. These will be recorded as `ZERO_VOLUME`.
- **Duplicates:** there are no duplicate session dates in any download.

Raw logs (M1c): `data/manifests/price_download_20261109_run1.log` and `data/manifests/adjustment_investigation_20261109.log`. These are git-ignored local evidence; the key output is reproduced above.

## 3. Trading calendar (D35, option d)

### 3.1 Design
- **Reference:** the XBOM (BSE) calendar from `exchange_calendars` 4.13.2. Provenance is recorded as `data_source` id 3, `exchange_calendars 4.13.2 XBOM (BSE) calendar`, kind `calendar`.
- **Cross-check:** `scripts/reconcile_calendar.py` compares XBOM with the downloaded data. A date counts as traded if at least 50% of the stocks listed at the time have a valid close.
- **Reconciliation file:** every disagreement is recorded in `config/calendar_reconciliation.yaml` with its resolution, evidence and evidence grade.
- **Rules (enforced by `load_reconciliation` and tests):**
  - **Changes need NSE primary evidence:** a change to XBOM (`special_session`, `regular_session`, `holiday`) needs an NSE primary source.
  - **`xbom_confirmed`:** keeps XBOM; the data is wrong and goes to M1e anomalies.
  - **`unresolved`:** keeps XBOM and is reported as an open item.
  - **No silent replacement:** the data-derived consensus is a check, never a replacement calendar.
- **No schema change:** the `market_holiday` table stays unused.

### 3.2 Result (2026-11-10)
- **Range:** 2014-01-01..2026-11-09.
- **Sessions:** XBOM has 3,161; the data has 3,173 stock-row dates.
- **14 disagreements:**
  - **12 dates XBOM marks closed where the data has rows.**
    - 9 are NSE special sessions confirmed by NSE circulars: Muhurat 2017-10-19, 2018-11-07, 2019-10-27, 2020-11-14, 2021-11-04, 2022-10-24, 2024-11-01 and 2025-10-21, and Budget Saturday 2025-02-01.
    - 3 are **Yahoo placeholder rows**. On these dates every stock's OHLC equals the previous close, volume is 0 and the ^NSEI row is NaN.
      - 2026-01-15 is confirmed as an NSE holiday by an NSE primary source.
      - 2014-04-24 is supported by press evidence only.
      - 2014-10-15 has no source and stays unresolved; XBOM is kept.
  - **2 dates XBOM marks as sessions with no stock rows:** 2019-02-13 and 2019-03-29. Neither appears in NSE's 2019 holiday circular, so these are Yahoo data gaps.
- **Blind spot found by the NSE check:** NSE special sessions that **both** XBOM and Yahoo lack.
  - **Added, with primary evidence:** 2023-11-12 (Muhurat, NSE/CMTR/54757), 2024-03-02 (NSE/MSD/60677) and 2024-05-18 (NSE/MSD/61893). Yahoo has no bars for them, so M1e records `MISSING_EXPECTED_SESSION`.
  - **Left open, secondary evidence only:** 2014-10-23, 2015-02-28, 2015-11-11, 2016-10-30 and 2020-02-01 (Muhurat and Budget days).
- **Final calendar:** 3,173 sessions (3,161 + 12 evidenced special sessions).
- **Resolutions:** 12 special sessions, 4 `xbom_confirmed`, 6 unresolved. The open items are 2014-10-15, 2014-10-23, 2015-02-28, 2015-11-11, 2016-10-30 and 2020-02-01.
- **Not decided here** (for M1e / M3, recorded as open points):
  - How validation and the backtest treat an expected session with no bar for any stock. Values are never filled.
  - Whether 1-hour Muhurat sessions are used as trading sessions for signals and fills.

### 3.3 NSE check (time box 20 min; 2026-11-10 23:37:53–23:43 IST)
- **Method:** searched NSE archives and read circular PDFs in full.
- **Primary NSE circulars read:**
  - Holiday lists: NSE/CMTR/39612, NSE/CMTR/36475, NSE/FAOP/33750, NSE/CMTR/54757.
  - Special sessions: NSE/CMTR/50050, NSE/CMTR/64628, NSE/CMTR/65729, NSE/CMTR/70319, NSE/FAOP/54024, NSE/MSD/60677, NSE/MSD/61893.
  - NSE Clearing: NCL/CMPT/46255, NCL/CMPT/72278.
- **Secondary evidence:** Business Standard, Groww, ICICI Direct and Zerodha. These are used only for `xbom_confirmed` or `unresolved`, never to change the calendar.
- **Limits:**
  - Later amendments to the annual holiday circulars were not checked.
  - The NSE check was targeted (Muhurat, Budget, DR-drill and election dates), not a full year-by-year comparison of all holiday lists. That full comparison is the Should-have item "full holiday-list cross-check" (PLANNING §9.2).

## 4. Corporate actions and reconstructed unadjusted prices (M1d, D42)

### 4.1 Method
- **Rebuild:**
  - Unadjusted prices = split-adjusted prices × F_t, where F_t is the product of the served `stock_splits` ratios with an ex-date after t.
  - Unadjusted volume = split-adjusted volume ÷ F_t.
  - Unadjusted dividend = dividend × F_t. This assumes Yahoo's dividends are on the split-adjusted share basis (decision D42).
  - Calculations use float64 with no rounding. Ratios are used exactly as served; fractions are only for validation.
- **Inputs:** the downloaded raw Parquet files are only read, never modified.
- **Outputs** (new files, never overwritten):
  - `data/processed/prices/<id>_<ticker>/<stamp>IST.parquet`;
  - the corporate-action table `data/processed/corporate_actions/<stamp>IST.parquet`;
  - the manifest `data/manifests/m1d_unadjusted_20261111T000259IST.json`, which records input download ids and SHA-256s, output SHA-256s and the git commit. The worktree was marked dirty because M1d code was uncommitted at run time.
- **Review file:** `config/corporate_actions_review.yaml`.

### 4.2 Results (2026-11-11)
- **Events:** 51 instruments, **43 split/bonus events**, **0 automatic-check issues**. Every ratio is a simple fraction (denominator ≤ 20), every ex-date is a D35 session, and the history is adjusted at every event. The largest factor is F = 99.0 (BEL).
- **Dividends:** 869, all consistent with `adj_close` to within 1% (largest difference 0.077%). External verification of dividend amounts was **not performed**; this is an open item.
- **Possible unrecorded splits:** 32 flags, recorded only and never applied.
  - Almost all fall on market-wide crash days: 2020-03-23, 2024-06-04 and January–February 2023 for the Adani stocks.
  - The exception is TRENT on 2026-01-01; see §4.4.

### 4.3 NSE bhavcopy sample check (tolerance 0.5% on the close)
- **Files:** 28 of 28 NSE archive files retrieved and parsed. Before 2024-07-08 they are in the legacy `cm…bhav.csv` format, from then on in UDiFF. Raw files are kept in `data/raw/bhavcopy/`.
- **Coverage:** 13 focus events, the session before each, plus 2014-01-02 and 2026-11-09.
- **Matching:**
  - Rows are matched by ISIN, falling back to the NSE symbol. A face-value split changes a stock's ISIN, so files from before the split carry the old ISIN.
- **Outputs:** `data/manifests/m1d_bhavcopy_20261111T000536IST.json` and `.csv`, with one row per comparison.
- **Overall:** 1,326 comparisons; **1,207 have a close within 0.5%**, with a median difference of 2×10⁻⁸.
- **Volume** is reported separately: median difference 0, and 1,207 of 1,326 within 1%. Volume failures coincide with close failures because the same factor applies.
- **39 of the 49 research stocks match the official prices on every sampled date from 2014-01-02 to 2026-11-09.** This includes BEL at F = 99 (3,343.15 exactly) and EICHERMOT at F = 10.
- **Sampled split and bonus events:** checked by comparing the official before/after close ratio with the rebuilt one, which is not affected by any constant level difference.
  - Confirmed (6): RELIANCE 2017-09-07, BEL 2015-09-14, BEL 2017-09-28, POWERGRID 2023-09-12, EICHERMOT 2020-08-24, HDFCBANK 2025-08-26.
  - Mismatch (1): **BAJFINANCE 2025-06-16**. Yahoo records k = 2, but the official prices imply k = 10.

### 4.4 Yahoo input problems found (not repaired; decisions needed)
Each problem below shows as a constant level difference up to some boundary date, with an exact match after it. The true change date lies somewhere between the sampled dates.

| Instrument | Rebuilt close vs official | Exact from | Likely cause (not verified with NSE sources) |
|---|---|---|---|
| RELIANCE | −8.567% (to 2017-09-28), −7.700% (2020-08-21..2023-07-19) | 2023-07-20 | Unrecorded adjustments: a rights issue and the Jio Financial demerger |
| ITC | −3.708% (to 2025-01-03) | 2025-01-06 | ITC Hotels demerger |
| BHARTIARTL | −9.874%, −1.843% (to 2020-08-24) | 2023-07-19 | Rights issues |
| ADANIENT | −84.672% (≤ 2015-06-02), −45.510% (to 2017-09-28) | 2020-08-21 | Demergers |
| GRASIM | −22.848% (to 2015-09-14) | 2017-09-06 | Unknown |
| TATASTEEL | −4.726% (to 2017-09-28) | 2020-08-21 | Rights issue (presumed) |
| TECHM | −50% (2014-01-02 only) | 2015-06-02 | Unrecorded k = 2-like adjustment |
| BAJFINANCE | −90% / −80% (to 2025-06-13) | 2025-06-16 | Recorded k = 2, implied k = 10 |
| BAJAJFINSV | −50% (to 2020-08-24) | 2023-07-19 | Recorded k = 5 on 2022-09-13, suspected true k = 10 |
| TRENT | +50% (to 2025-12-31) | 2026-01-01 | k = 1.5 recorded on 2026-06-04 but applied only back to 2026-01-01, creating an artificial −33% split-adjusted return on 2026-01-01 |
| TMPV | −1.061% (2014-01-02 only) | 2015-06-02 | Already excluded (option C) |

**What this means:**
- **Where the rebuilt prices are wrong:** for these instruments and periods, the rebuilt unadjusted prices are **not** the prices actually traded. A constant factor is off, so percentage returns inside a period are unaffected; absolute prices, share counts and rupee costs are affected.
- **Hidden adjustments:** these remove demerger and rights-issue price drops from the split-adjusted series.
- **TRENT:** it has a false 33% return.

Nothing has been corrected. Any change needs NSE primary evidence and your approval (D42 rule 5).

### 4.5 Tata Motors demerger (TMPV), decision: option C
- **NSE evidence** (primary circulars, all quoted in `config/universe_exclusions.yaml` and the review file):
  - demerger ex-date 2025-10-14 (NSE/FAOP/70615);
  - TATAMOTORS → TMPV, renamed Tata Motors Passenger Vehicles Ltd, effective 2025-10-24 (NSE/FAOP/70882);
  - the resulting company is named "Tata Motors Limited (formerly TML Commercial Vehicles)" (NSE/CML/71208, 71209).
- **Data evidence:**
  - TMPV.NS keeps the old ISIN INE155A01022 and Tata Motors' history back to 2014.
  - It falls −40.2% on 2025-10-14 with no adjustment.
  - Its closes equal the official TATAMOTORS closes before the rename.
  - `TATAMOTORS.NS` is not served by Yahoo (download 52, error). `TMCV.NS` has 246 rows from 2025-11-12 (download 53, investigation only).
  - The new company's equity ISIN (INE1TAE01010) comes from secondary sources only.
- **Treatment:**
  - TMPV is excluded from the research universe through `config/universe_exclusions.yaml` (reason `corporate_action_excluded`), so the research universe has **49 stocks**.
  - No combined Tata Motors history is attributed to TMPV, and no synthetic series is built.

## 5. Verified execution prices (D43: Option B with Option C fallback)

### 5.1 Boundary search (bhavcopy)
- **Method:** g = official close ÷ M1d rebuilt close. g is constant between Yahoo's hidden adjustments, to about 1e-5. Each boundary was located by binary search over D35 sessions until it fell between two consecutive sessions.
- **Rule:** every probe had to equal the constant on one side or the other.
- **Files:** **96 new NSE files** (cap 120), 124 in total. Manifests: `data/manifests/d43_boundaries_20261111T005826IST.json` and `…T005902IST.json`.
- **ADANIENT:** its 2017–2020 bracket contained two boundaries (an intermediate g = 1.5586), which a follow-up search separated.
- **Located boundaries:**

| Stock | Boundary (first session after) |
|---|---|
| RELIANCE | 2020-05-13, 2023-07-20 |
| ITC | 2025-01-06 |
| BHARTIARTL | 2019-04-23, 2021-09-27 |
| ADANIENT | 2015-06-03, 2018-04-05, 2018-09-06 |
| GRASIM | 2017-07-19, 2024-01-10 |
| TATASTEEL | 2018-01-31 |
| TECHM | 2015-03-19 |
| BAJFINANCE | 2016-09-08, 2025-06-16 |
| BAJAJFINSV | 2022-09-13 |
| TRENT | 2026-01-01 (Yahoo error) |

- **TRENT's recorded bonus:** the real bonus on 2026-06-04 is confirmed by the official step 4,257.60 → 2,837.60.

### 5.2 NSE evidence (time box 75 min; clock 00:59:17–01:04:33 IST)
**Verified** (NSE primary circular; ex-date equals the boundary):

| Boundary | Event | Source | Factor check |
|---|---|---|---|
| RELIANCE 2023-07-20 | Demerger | NSE/FAOP/57525 | — |
| ITC 2025-01-06 | Demerger | NSE/FAOP/65846 | — |
| BHARTIARTL 2019-04-23 | Rights | NSE/FAOP/40799 | NSE factor 0.918179 = measured 1/1.08912 |
| BHARTIARTL 2021-09-27 | Rights | NSE/FAOP/49720 | 0.981571 = measured |
| TATASTEEL 2018-01-31 | Rights | NSE/FAOP/36811 | NSE's example factor uses an indicative price, so not comparable |
| GRASIM 2024-01-10 | Rights | NSE/FAOP/60154 | 0.995989 ≈ measured 0.996036 |
| TRENT 2026-01-01 | Yahoo data error | Official prices continuous; real bonus NSE/FAOP/74527 (1:2, factor 1.5, ex 2026-06-04) | — |

**Ratio corrections with NSE primary evidence, awaiting individual approval** (D42 rule 5):
- BAJFINANCE 2025-06-16: k = 10 (NSE/FAOP/68462: 2:1 split + 4:1 bonus); Yahoo has 2.
- BAJAJFINSV 2022-09-13: k = 10 (NSE/FAOP/53548: 5:1 split + 1:1 bonus); Yahoo has 5.

**Not verified → Option C:**
- RELIANCE 2020-05-13: a rights issue confirmed by NSE/CML/44409, but the ex-date comes only from an MSEI circular.
- ADANIENT 2015-06-03, 2018-04-05 and 2018-09-06. NSE/FAOP/37426 confirms a corporate-action ex-date on 2018-04-05 but not its type.
- GRASIM 2017-07-19.
- TECHM 2015-03-19: press reports a bonus plus split, i.e. k = 4.
- BAJFINANCE 2016-09-08: k = 10 implied.

### 5.3 Results (`config/price_level_reconciliation.yaml`; build manifest `d43_execution_20261111T010656IST.json`)
- **Periods:** 65 periods for 49 research stocks; 56 verified, 7 excluded as unverified, 2 excluded pending approval. Every period's g is constant within 0.05% across all of its observations.
- **Outputs** under `data/processed/execution/` (new files):
  - `signal_*`: Yahoo split-adjusted prices, or for TRENT the execution price ÷ F;
  - `exec_*`: official-level prices, NaN outside verified data;
  - `stock_return`: NaN outside verified data and on window ex-dates.
- **Exclusion windows (7):**
  - BHARTIARTL 2019-04-23 and 2021-09-27 (rights);
  - TATASTEEL 2018-01-31 (rights);
  - GRASIM 2024-01-10 (rights);
  - RELIANCE 2023-07-20 (demerger);
  - ITC 2025-01-06 (demerger);
  - TRENT 2026-01-01 (Yahoo error).

  The window table's SHA-256 is in the manifest (D43 decision 8).
- **Verified start dates, which restart warm-up:**
  - RELIANCE 2020-05-13;
  - ADANIENT 2018-09-06;
  - GRASIM 2017-07-19;
  - TECHM 2015-03-19;
  - BAJAJFINSV 2022-09-13 (pending approval);
  - BAJFINANCE 2025-06-16 (pending approval);
  - all others from their first data date.
- **D41 preview:** 48 of 49 research stocks have at least 252 valid sessions after a 200-session warm-up. **BAJFINANCE fails (148)** while its ratio correction is pending. With approval it would be verified from 2016-09-08.
- **Checks:**
  - **T6:** execution closes equal official closes (within 1e-4) on ≥ 100 out-of-sample stock-dates.
  - **Preserved:** raw downloads (52/52) and M1d outputs (51/51 plus the corporate-action table) are unchanged.

### 5.4 Open items
1. **Approvals needed:** BAJFINANCE k = 10 on 2025-06-16 and BAJAJFINSV k = 10 on 2022-09-13.
2. **Newly found, not added:** an ADANIENT rights issue on 2025-11-17 (NSE/FAOP/71284, seen in a search result only). Yahoo did **not** adjust it (g = 1 on both sides), so it can't be seen by the level check. Adding it to the window table needs the circular read in full and your approval.
3. **Coverage gap:** rights issues and demergers that Yahoo did not adjust are not detected by this method. A complete inventory for the 49 stocks has not been made.
4. **Unverified events:** these could be verified later if NSE primary circulars are found: RELIANCE 2020, GRASIM 2017, ADANIENT 2015/2018, TECHM 2015, BAJFINANCE 2016.

### 5.5 Follow-up: approved changes (2026-11-11) and new findings
**Approved individually and applied** (`config/corporate_action_overrides.yaml`; new reconstruction `m1d_unadjusted_20261111T011733IST.json`; the original outputs are kept):
- **BAJFINANCE 2025-06-16: k 2 → 10.** The official/rebuilt ratio becomes exactly 1 for 2016-09-08..2025-06-15. Verified from 2016-09-08; the 2016 boundary is still unverified.
- **BAJAJFINSV 2022-09-13: k 5 → 10.** The ratio is exactly 1 over the whole history. Verified from 2014-01-01.
- **ADANIENT 2025-11-17 rights issue (3:25 at ₹1,800):** NSE/FAOP/71284, read in full, recorded as a rights-issue event for the exclusion window. The circular's Annexure value C = 73.34 is inconsistent with its own inputs ((2,488.20 − 1,800) × 3 = 2,064.60), which looks like a typo; it isn't used.
- **Side effect:** unadjusted dividends for these two stocks change by ×5 and ×2 for dividends before the corrected dates, because F changed. No other instrument's reconstruction changed.

**Verification now uses every official file on disk** (129 dates; 5,992 stock-date observations), not only the original samples.

**New findings:**
1. **ADANIENT has a partial Yahoo adjustment.** The official closes on 2025-11-12/13/14 (2,484.50, 2,488.20, 2,516.80) are 3.1475% above the reconstruction, while 2025-10-24 and earlier match exactly.
   - Yahoo applied the rights factor (0.969485) only to a recent stretch before the ex-date, the same kind of error as TRENT. This also explains why the 2025-11-17 close shows no drop.
   - Under D43, a non-constant period is not verified, so Option C applies: **ADANIENT is verified only from 2025-11-17** (243 sessions, 43 after warm-up). It **fails D41**.
   - No window is emitted, because there is no verified ADANIENT data before the ex-date.
2. **JSWSTEEL 2022-09-12:** Yahoo's close is ₹686.95 against NSE's official ₹686.55 (−0.058%). This is within the approved 0.5%, so the period stays verified. It is the only deviation above 0.01% in any verified period, and it is listed explicitly in the T6 test.
3. **A correction to my implementation:** the constancy check had used the boundary search's internal 0.05% tolerance instead of the approved 0.5% (D43 decision 1). At 0.05% it would have excluded JSWSTEEL's whole history because of finding 2. It now uses the approved 0.5%.

**Final status:**
- **Periods:** 66; 58 verified, 8 excluded as unverified.
- **Windows:** 7 (unchanged).
- **D41:** 48 of 49 pass (ADANIENT fails).
- **Execution manifest:** `d43_execution_20261111T012018IST.json`.
- **NSE files:** 129 on disk; D43 used 101 of 120.

### 5.6 ADANIENT decision, verification-rule consistency, and D41 eligibility (2026-11-11)
**ADANIENT, student decision:** keep it out under Option C; no TRENT-style reconstruction.
- It stays in the source universe (50) and the research universe (49), listed in `config/d41_eligibility.yaml` as **ineligible for backtesting and statistical inference**: reason `insufficient_valid_sessions`, 243 valid sessions, 43 after warm-up.
- **Evidence kept** (`config/corporate_actions_review.yaml`, `config/price_level_reconciliation.yaml`, §5.5):
  - the rights-issue circular NSE/FAOP/71284;
  - the partial Yahoo adjustment finding (official closes 2025-11-12/13/14 are 3.1475% above the reconstruction).
- **Not done:** no prices inferred, no unverified factor applied, no download modified.

**How verification works for every stock-period** (one code path, `scripts/write_level_reconciliation.py`, independently re-checked by `test_verification_rule_applied_identically_to_every_period`). A period is verified only if:
1. it ends at a boundary located between two consecutive sessions (or it is the final period);
2. any event ending it has NSE primary evidence, and every later period is verified;
3. the official/rebuilt ratio is constant **within the approved 0.5%** on ≥ 3 dates, including ≥ 1 out-of-sample date. Every cached official file is used: 129 dates, 5,992 stock-date observations;
4. a theoretical factor is reported where one can be calculated.

Otherwise the period is excluded (Option C). The test confirms that every verified period meets all conditions, and that no excluded period meets all of them.

**JSWSTEEL:**
- **Periods:** it has no boundaries, so it is a single period from 2014-01-01; conditions 1, 2 and 4 don't apply.
- **Constancy:** condition 3 holds. All 129 official observations (all out-of-sample for JSWSTEEL) lie within 0.5% of the period ratio (1.0); the largest deviation is −0.058% on 2022-09-12 (Yahoo ₹686.95, NSE ₹686.55).
- **Result:** JSWSTEEL **passes the approved four-part rule with no exception of any kind.**

**The stricter 0.01% check is a separate precision monitor, not part of the rule:**
- It collects every observation in a verified period whose execution close differs from the official close by more than 0.01%, applying the same test to all verified stock-periods.
- It requires the collected set to equal the documented set exactly: currently {JSWSTEEL 2022-09-12}.
- It can't exempt anything from the 0.5% rule, which is a separate test (T6). Its only job is to make any new small discrepancy, or the disappearance of a known one, fail visibly.
- The earlier constancy setting of 0.05% was my implementation error and has been corrected to the approved 0.5% (§5.5).

**D41 eligibility (exact; `config/d41_eligibility.yaml`, from build `d43_execution_20261111T012018IST.json`):**
- **Valid sessions** = verified rows with an execution close, excluding window ex-dates. Warm-up restarts at the verified start.
- **Counts:** source universe 50 → excluded by decision 1 (TMPV, D42) → research universe **49** → D41-eligible **48**, ineligible **1** (ADANIENT).
- **Full-history stocks:** 37 have 3,171 valid sessions (2,971 after warm-up). The six with windows lose 1–2 ex-date sessions each, e.g. BHARTIARTL 3,169.
- **Shorter histories (after warm-up):** BAJFINANCE 2,312, BSE 2,212, GRASIM 2,099, HDFCLIFE 2,017, SBILIFE 2,049, INDIGO 2,515, TECHM 2,675, RELIANCE 1,409, MAXHEALTH 1,339, ETERNAL 1,110, JIOFIN 595 (lowest eligible).
- **Denominators:** reports must state 49 research stocks and 48 D41-eligible, and list ADANIENT with its reason (D41 condition 9). The eligible pool for every test starts at 48.

### 5.7 SHRIRAMFIN 2020 rights issue: D43 correction (approved 2026-11-11, applied 2026-11-11)

The M1f finding (§7) was approved individually by the student after reviewing the execution treatment (window dates, the stock-level NaN versus the portfolio return, a paisa-exact ledger example). The four approved changes:

1. **Reconciliation.** `scripts/write_level_reconciliation.py` uses strict symbol-history matching (symbol AND ISIN) for the instruments in `config/symbol_history.yaml`; every other stock keeps the original matching. It adds the verified boundary (SHRIRAMFIN, 2020-07-09, rights_issue, NSE/FAOP/44945) and labels the M1f targeted files as probes, so they don't count as out-of-sample.
   - **Compare mode.** A new `--compare` mode lists every difference first. `--replace` stops if a period status changes for any instrument other than SHRIRAMFIN; **none did**.
   - **Other stocks.** They only gained samples from the 20 new official files. Two g values moved by 1e-8 through the 8-decimal rounding of the median: BHARTIARTL 2021-09-27.. 1.00000001 → 1.0, and GRASIM 2017-07-19..2024-01-09 1.00397621 → 1.00397622.
   - **Result:** 67 periods (59 verified, 8 excluded_unverified). SHRIRAMFIN: ..2020-07-08 g 1.026322 (80 samples, 79 out-of-sample); 2020-07-09.. g 1.0 (69 samples, 60 out-of-sample).
2. **Execution prices.** Build `d43_execution_20261111T105517IST.json` writes new files; the previous build `…T012018IST` is kept.
   - **Unchanged:** 46 stocks are byte-identical. Signals, `verified` and `factor_F` are identical for all 49.
   - **SHRIRAMFIN:** execution prices before 2020-07-09 are now at the official level. On 2020-07-08 the open is 730.000024 and the close 757.900022, against official 730.00 and 757.90. Its `stock_return` is newly NaN only on 2020-07-09.
   - **BHARTIARTL / GRASIM:** execution prices changed by ≤ 1.0e-8 relative; `stock_return` by ≤ 3.3e-16 (floating point).
   - **Windows:** there are **8** (`windows_20261111T105517IST.parquet`). The new one is SHRIRAMFIN: forced decision 2020-07-07, exit fill 2020-07-08, ex-date and NaN stock return 2020-07-09.
3. **D41 eligibility.** `config/d41_eligibility.yaml` is regenerated. SHRIRAMFIN's valid sessions go from 3,171 to 3,170 (the window ex-date isn't counted); it stays eligible. Research 49, eligible 48, ADANIENT ineligible: unchanged.
4. **Tests.** `tests/integration/test_d43_real_data.py`:
   - its independent official-close lookup uses the same strict symbol-history matching;
   - the window table has 8 rows;
   - a new test pins the SHRIRAMFIN periods, official-level prices, window dates, the NaN on E and the untouched signal.

**Execution treatment (confirmed with the student, recorded for M3):** the factor 1.026322 only restates historical price levels; it is never a share count, entitlement or free share. The stock-level `stock_return` on E is NaN, but portfolio returns always come from the equity ledger (fills, cash, shares and costs). So a position re-entered at the open of E on the previous close's own target bears the full open-to-close move. In the worked example that move is 748.00 → 721.40, −3.5554% of equity. Proposals not yet approved (M3): T9–T12 test specifications and paisa rounding of fill prices.

## 6. Price validation and anomalies (M1e, 2026-11-11)

**Method** (`src/atrp/data/validation.py`, `scripts/validate_prices.py`, `config/validation.yaml`; validator version `atrp.data.validation 1.0 (jump_threshold=0.2)`):
- All 51 current downloads (50 snapshot-1 constituents + `^NSEI`) are checked against the D35 calendar (XBOM + `config/calendar_reconciliation.yaml`, `data_source` id 3) with every PLANNING §8 price check.
- Validation only **flags**. Every flag is one `anomaly` row with `action = 'flagged'`; nothing was deleted, filled or changed. How flagged data is used by the engine is an M3 decision.
- **Holiday vs missing session vs missing value** (approved treatment, student 2026-11-11):
  - a row on a date that is not a calendar session → `UNEXPECTED_SESSION`, one per row, with the calendar reason (weekend, XBOM holiday, confirmed holiday, open item) and the row content (all NaN, placeholder, values). Field checks are not run on these rows, so they get no additional `MISSING_VALUE` flags;
  - a calendar session (from the instrument's first row) without a row → `MISSING_EXPECTED_SESSION`;
  - a calendar session with a NaN field → `MISSING_VALUE` per field.
- Special sessions with a row → `SPECIAL_SESSION` (severity **info**), then checked like any session.
- **Jumps:** |close-to-close return| > 20% on Yahoo's split-adjusted close between consecutive session rows with a valid close (NaN closes are skipped, never filled). A jump on a date with a recorded corporate action — split/bonus in the download, a located D43 level boundary, or a D42 demerger confirmed by an NSE primary source — is *explained* and listed in the report only.

**Recorded 2026-11-11 09:35 IST** (after a dry run and the student's approval): validation runs **1–51** (one per download), **1,086 anomalies**. Manifest `data/manifests/m1e_validation_20261111T093535IST.json`; report `docs/validation_report.md` (generated; not edited by hand).

| Code | Severity | All 51 | 49 research stocks |
|---|---|---:|---:|
| `MISSING_VALUE` | error | 45 | 0 |
| `LARGE_UNEXPLAINED_JUMP` | warning | 15 | 14 |
| `MISSING_EXPECTED_SESSION` | warning | 249 | 239 |
| `UNEXPECTED_SESSION` | warning | 227 | 217 |
| `ZERO_VOLUME` | warning | 105 | 67 |
| `SPECIAL_SESSION` | info | 445 | 427 |
| All other codes (duplicates, OHLC order, price ≤ 0, volume, ticker, frequency, timezone) | error | 0 | 0 |

**Findings (all match §2.4 and §3):**
- Non-session rows on exactly 5 dates: 2014-03-22, 2014-04-24, 2014-10-15, 2015-02-28, 2026-01-15.
- Missing sessions are exactly the 5 sessions on which no stock has a bar: 2019-02-13, 2019-03-29, 2023-11-12, 2024-03-02, 2024-05-18.
- `MISSING_VALUE` only in `^NSEI`: 9 sessions × 5 price fields. The other 5 of its 14 NaN rows are non-session rows. The research stocks have no missing values on any session.
- `^NSEI` zero volume: 37 sessions + 5 non-session rows = the 42 counted in M1c.
- **15 unexplained large jumps** (warnings, not exclusions): ADANIENT ×8 (2014-04-10, 2017-04-26, 2019-05-20, 2020-08-25, 2023-02-01, 2023-02-02, 2023-02-08, 2024-11-21), ADANIPORTS 2024-06-04, AXISBANK / BAJAJFINSV / BAJFINANCE / SHRIRAMFIN 2020-03-23, SBIN 2017-10-25, TMPV 2021-10-13. They coincide with known market events (COVID crash, Feb-2023 Adani sell-off, 2024 election day, 2017 PSU-bank recapitalisation); this attribution is my reading and is not verified.
- **4 explained jumps:** ADANIENT 2015-06-03 and 2018-09-06 (D43 boundaries), TMPV 2025-10-14 (D42 demerger), TRENT 2026-01-01 (D43 Yahoo data error).

**Safeguards (verified):** one transaction for all 51 runs (a failure injected at run 30 of 51 on a scratch copy rolled back to 0 rows); the script refuses to write if this validator version has already recorded runs (tested on a scratch copy and on the real database after recording); 436 files under `data/` had identical SHA-256 before and after the write; the integration test checks that the recorded anomalies equal a fresh recomputation.

**Kept as open items (student decision 2026-11-11):**
- JSWSTEEL 2022-09-12 −0.058%: a D43 precision-monitor observation (§5.6), reported only, with no new anomaly code.
- Symbol history (ETERNAL, SHRIRAMFIN, HDFCBANK): not examined.
- Engine treatment (M3) of missing sessions, non-session rows and Muhurat sessions.

## 7. Symbol history: ETERNAL, SHRIRAMFIN, HDFCBANK (M1f, 2026-11-11)

**Scope and labels.** The student labelled this investigation **M1f** (2026-11-11). The Day 5 news module in PLANNING §9.3 is labelled **M1g** (student-confirmed 2026-11-11); its work is unchanged and not started.

**Method** (`config/symbol_history.yaml`, `src/atrp/data/symbol_history.py`, `scripts/check_symbol_history.py`):
- **Listings.** Each instrument has explicit, inclusive calendar-date listing ranges. They are contiguous, with no overlaps and no silent gaps; anything unknown is an explicit `unresolved` listing.
- **Verified listings** name both the NSE symbol and the ISIN, and cite NSE primary evidence only: circulars (`NSE/…`, `NCL/…`) or official bhavcopy files.
- **Secondary evidence** is kept in a separate list and never establishes a listing or a match.
- **Matching** an official row on date d requires the symbol **and** ISIN valid on d. The optional strict mode is `bhavcopy.match_row(..., require_symbol_and_isin=True)`; the default behaviour is unchanged.
- **Measure.** g = official close / M1d reconstructed close, using the reconstruction with approved overrides (SHA-256 verified).
- **Files.** 129 cached official files, plus 20 new ones (cap 20; manifests `m1f_bhavcopy_fetch_20261111T095707IST.json` and `…T095930IST.json`), so 149 in total. Existing files were reused and never overwritten.
- **Circulars.** PDFs are kept in `data/raw/nse_circulars/` (git-ignored). Their text was extracted locally. CML57423 uses an obfuscated font: its letters were decoded but its digits weren't readable.
- **Evidence time box.** 45 min allowed; clock 09:49:59–09:55:32 IST (plus the rights-issue search afterwards).
- **Final run.** Check manifest `m1f_symbol_history_check_20261111T095933IST.json`.

| Ticker | Listings (inclusive calendar dates) | Primary evidence | Official files matched | g = official / reconstructed |
|---|---|---|---:|---|
| **ETERNAL** | unresolved (not listed) 2014-01-01..2021-07-22 · ZOMATO / INE758T01015 2021-07-23..2025-04-08 · ETERNAL / INE758T01015 from 2025-04-09 | NSE/CML/67420 (2025-04-03; w.e.f. 2025-04-09), NCL/CMPT/67495; bhavcopy: no row 2021-07-22, first row 2021-07-23 | 64 (2021-07-23..2026-11-09) | 1.0000000 (±5e-8) on every file; **ISIN unchanged across the rename** |
| **HDFCBANK** | HDFCBANK / INE040A01026 2014-01-01..2019-09-19 · HDFCBANK / INE040A01034 from 2019-09-20 | NSE/CML/42099 (ISIN change, sub-division); NSE/CML/57584 (amalgamation shares listed 2023-07-17, same ISIN); NSE/CML/57423 (HDFC Ltd EQ suspended, Scheme of Amalgamation) | 149 (2014-01-02..2026-11-09) | 1.0000000 on every file, including 2023-07-12/13/17 around the amalgamation |
| **SHRIRAMFIN** | SRTRANSFIN / INE721A01013 2014-01-01..2022-12-19 · SHRIRAMFIN / INE721A01013 2022-12-20..2025-01-09 · SHRIRAMFIN / INE721A01047 from 2025-01-10 | NSE/CML/54812 (rename w.e.f. 2022-12-20); NSE/CML/65934 (ISIN change from the split ex-date 2025-01-10); bhavcopy on both sides of each boundary | 149 (2014-01-02..2026-11-09) | **1.026322 on 80 dates 2014-01-02..2020-07-08; 1.000000 on 69 dates 2020-07-09..2026-11-09** |

**Findings:**
- **HDFCBANK 2019 ISIN date.** NSE/CML/42099 states two dates: the header says "w.e.f. September 20, 2019", and the body says the change applies to "trades … on and from the Ex-Date i.e. September 19, 2019". The official file for 2019-09-19 already shows the post-split price (1101.05; it was 2187.75 on 2019-09-18) but still the **old** ISIN. The new ISIN first appears on 2019-09-20. The listing boundary follows the official files. The split ex-date used for prices (2019-09-19, M1d) is unchanged.
- **Amalgamations (acquirer side).**
  - *Shriram City Union Finance → Shriram Transport Finance.* The last SHRIRAMCIT official row is 2022-11-28. SRTRANSFIN closed at 1264.75 on 2022-11-28 and 1270.30 on 2022-11-29: no step.
  - *HDFC Ltd → HDFC Bank.* The last HDFC row is 2023-07-12, and HDFCBANK is unchanged.

  Under D43 decision 3, acquirer-side mergers need no action. No HDFC Ltd or SCUF history is attributed to any research stock.
- **SHRIRAMFIN outcome C2: a level change.** It is an unrecorded Yahoo adjustment for the **rights issue 3:26 at ₹570, ex-date 2020-07-09** (NSE/FAOP/44945, 2020-07-07; NCL/CMPT/44947). It meets every part of the approved D43 verification rule:
  1. The boundary lies between the consecutive sessions 2020-07-08 (g 1.02632197) and 2020-07-09 (g 1.00000001).
  2. NSE primary evidence states exactly that ex-date.
  3. g is constant on 80 dates before (spread 1.0e-7) and 69 after (spread 1.1e-7).
  4. The theoretical factor from the official cum-rights close of 757.90 is (26 × 757.90 + 3 × 570) / (29 × 757.90) = 0.974353, so 1/factor = 1.026322, which equals the measured step.
- **Why D43 missed it.** D43 matched official rows by the *current* ISIN (INE721A01047, which exists only from 2025) and then by the current symbol (SHRIRAMFIN, which exists only from 2022-12-20). So it had no official sample before 2023-07-19, and the period from 2014 was "verified" on post-2023 samples only. This is the coverage gap noted on 2026-11-11. The student deferred any change to the D43 rule.
- **Consequence while uncorrected.** The current D43 execution prices for SHRIRAMFIN before 2020-07-09 are 2.63% below the official prices. There is also no exclusion window for the 2020-07-09 rights ex-date, which D43 requires for rights issues. The D43 correction was applied on 2026-11-11 after the student's approval; see §5.7.

**Open gaps:**
- **Shriram merger documents.** No NSE primary document was found for the SCUF suspension or the 155:100 swap ratio (secondary only). The official files show the last SHRIRAMCIT row.
- **CML57423 date.** The suspension date's digits can't be read in the PDF. The last HDFC row (2023-07-12) comes from the official files.
- **ETERNAL listing circular.** The listing date (2021-07-23) comes from the official files, not from a listing circular.
- **Other stocks.** Only these three instruments are in `symbol_history.yaml`. Every other research stock's D43 samples start within a year of its period start (checked 2026-11-11).

## 8. News: GDELT feasibility (M1g, S1, 2026-11-11) — checkpoint, full-extraction decision pending (see §8.4)

**Status.** The raw-file bulk route is **NO-GO** (student decision). The BigQuery route (R1) is **not yet validated**: no BigQuery dry run, API call, OAuth authentication or query has been verified (D48, §8.3). **D47 (2026-11-11): conditional GO** for BigQuery over 2019-09-22..2026-11-09, gated by a July 2020 pilot compared with the 828-record 2020-07-15 raw-file reference; full extraction starts only after the pilot comparison is reported to the student. Nothing has been extracted from BigQuery yet.

### 8.1 Feasibility test on raw GKG files (PLANNING §8.1)
- **Scope:** 3 UTC days, all 96 15-minute GKG 2.1 files each (288 files, 2,703.8 MB, 639.3 s, 0 errors). Files exclusive-created under `data/raw/gdelt_feasibility/` (git-ignored). Manifests `data/manifests/gdelt_feasibility_fetch_20261111T123038IST.json` (fetch) and `gdelt_feasibility_20261111T123047IST.json` (analysis).
- **Code:** `scripts/gdelt_feasibility.py`, `scripts/gdelt_feasibility_analyze.py`, `src/atrp/data/gdelt.py`, `src/atrp/data/news_entities.py`, `config/news.yaml` (draft entity aliases for the 49 research stocks; reviewed at Milestone A).

| | 2015-07-15 | 2020-07-15 | 2025-07-15 |
|---|---:|---:|---:|
| Zipped size | 1.30 GB | 0.80 GB | 0.61 GB |
| GKG records | 356,704 | 193,955 | 148,656 |
| Malformed lines (counted, not dropped) | 32 | 0 | 0 |
| India-located records | 18,991 | 13,412 | 10,619 |
| Records with a page title | **0 (0.0%)** | 193,529 (99.8%) | 148,470 (99.9%) |
| `V2.1DATE` equals the file's batch time | 100% | 100% | 100% |
| Records matched to a research stock | 433 (0 titled) | 828 (all titled) | 316 (all titled) |
| Stocks with ≥ 1 match | 21 / 49 | 38 / 49 | 37 / 49 |
| Processing time | 33.6 s | 23.7 s | 17.9 s |

- **Concentration:** matches are concentrated in large names (e.g. RELIANCE 499 and INFY 238 on 2020-07-15). ADANIPORTS, JSWSTEEL, MAXHEALTH and SBILIFE had no match on any of the 3 days. Some matches are multi-stock market roundups.
- **Entity precision: not measured.** A seeded 50-row sample (`data/processed/news/gdelt_feasibility/precision_sample_20261111T123047IST.csv`) awaits the student's manual labels. No precision figure is recorded.
- **Extrapolation (raw files, 4,282 days, mean of the 3 days):** ≈ 3.86 TB zipped, ≈ 254 h download, ≈ 30 h processing → **raw-file route NO-GO**.

### 8.2 Verified source facts
| Fact | Evidence |
|---|---|
| GKG `V2.1DATE` is the date "on which the news media used to construct this GKG file was published" and "will be the same for all rows in a file": the 15-minute batch time (UTC), at or after publication | GDELT GKG 2.1 codebook (`http://data.gdeltproject.org/documentation/GDELT-Global_Knowledge_Graph_Codebook-V2.1.pdf`, SHA-256 `64062c01…281f`); 100% of sample rows |
| Page titles (`<PAGE_TITLE>` in `Extras`) exist only for articles processed after noon EST on **2019-09-22** | GDELT blog "GKG 2.0 Now Includes Page Titles", 2019-09-22 (`https://blog.gdeltproject.org/?p=7791`); consistent with 0% titled in the 2015 sample |
| Terms: unlimited and unrestricted use for academic, commercial or governmental purposes; any use must cite the GDELT Project and link to `https://www.gdeltproject.org/` | `https://www.gdeltproject.org/about.html` |
| DOC 2.0 API searches from 2017-01-01, but article-list modes cover only the last 3 months → no historical headlines | GDELT blog, 2018-05-18 |
| IN-FINews: Feb–Aug 2025 only, 3,348 articles, CC-BY 4.0; fields undocumented | Zenodo record 16991843 |
| IIT Roorkee collection: Jan 2014–Dec 2016, ≈ 12.5M headlines, first/last **observed** timestamps, CC-BY 2.5 IN | `https://sites.google.com/view/headlinedataset/home` |
| **No free source found for 2017-01-01..2019-09-21** | Time-boxed check, 2026-11-11 |

### 8.3 BigQuery figures reported in the session (R1; A1 and A2 approved) — provenance unverified (corrected 2026-11-11, D48)
**Correction (D48).** This section originally recorded a "console dry run performed by the student". A review of the Claude Code session transcripts (2026-11-11) found:
- **Claude never contacted BigQuery or Google Cloud.** Its only Google-related actions were reading public documentation (BigQuery pricing and sandbox pages, the GDELT partitioned-tables blog). At 07:34 and 07:37 UTC it stated that it could not run the dry run.
- The figures below entered the record **only as text in two student messages** (07:50:59 and 07:52:32 UTC; 13:20 and 13:22 IST), about 5 minutes after Claude first sent the console instructions (07:46:02 UTC) and 1 min 36 s after it repeated them (07:49:23 UTC). The student does not recall performing a console dry run. No screenshot, job ID or project ID was recorded.
- **No project ID** appears anywhere; `atrp-gdelt-sandbox` was only an example name in Claude's instructions.
- This PC has no `.env`, OAuth client file, token cache, gcloud configuration or BigQuery output.

**Verified status (2026-11-11): no BigQuery dry run, API call, OAuth authentication or query has been verified.** Whether a Google Cloud project or a billing account exists is unknown.

| Item | Value as recorded | Provenance |
|---|---|---|
| Table | `gdelt-bq.gdeltv2.gkg_partitioned` | Public GDELT documentation (blog, 2016-08-15) read by Claude; existence not inspected |
| Partitioning | DAY, ingestion time, `_PARTITIONTIME` | **User-reported**, not independently verified; `_PARTITIONTIME` is consistent with the GDELT blog |
| Required columns | `DATE` INTEGER; `GKGRECORDID`, `SourceCommonName`, `DocumentIdentifier`, `Organizations`, `Locations`, `Extras` STRING | **User-reported**, not independently verified |
| Full window 2019-09-22..2026-11-09 | **0.33 TB** | **User-reported, provenance unverified** — not a verified BigQuery dry-run result |
| July 2020 | **4.1 GB** | **User-reported, provenance unverified** |
| Full window / July 2020 | 0.29–0.39 TB / 3–5 GB | **Claude's estimate from the downloaded sample files** (07:37 UTC), not a BigQuery measurement. The user-reported figures lie inside these ranges |
| Scaling | 0.132 vs 0.127 GB/day | Claude's arithmetic on the user-reported figures; **not evidence** of partition pruning |
| Sandbox / billing | "Indicator visible; no billing account; no credit card requested" | **User-reported, not independently verified** |
| Quota | Sandbox limit 1 TiB per month | Google documentation (read by Claude). Whether one pass plus one re-run fits is **unverified**; both the user-reported figure and Claude's estimate suggest it would. _Note 2026-11-14: superseded by the measured July 2020 figure and the ≈ 0.73 TB full-window estimate (an estimate, not measured), under which one pass plus one re-run would exceed 1 TiB; see §8.5._ |

The SQL that the student was asked to validate (recall-safe pre-filter generated from `config/news.yaml`) was written to a scratch file and is reproduced in the session record. A ±1-day padding of the partition bounds, with the exact `DATE` filter kept, was adopted in A4. The first verified figures will come from the extractor's free dry run, recorded with the date and project.

### 8.4 Limitations and pending decisions
- **Not verified (D48, as recorded 2026-11-11):** bytes processed, schema, partitioning, sandbox and billing status (§8.3); regex behaviour in BigQuery; returned row counts; result size; export route.
  - **Current status (2026-11-14), July 2020 only:** bytes processed and billed, the returned row count (15,164), the result's columns and types (`validate_result`), the `_PARTITIONTIME` lag (0 days for all rows) and the pre-filter's behaviour on 2020-07-15 (828/828 reference records returned and matched) are now measured for the pilot month (§8.5, §8.6). Still not verified: sandbox and billing status (user-reported only), the remaining Sandbox allowance, and every other month.
- **Research:** headline window 2019-09-22..2026-11-09 only (≈ 60% of the study period); the 2017–2019 gap stays documented; IIT Roorkee is not combined with GDELT in the primary analysis; per-stock, per-session coverage is not yet measured; H1/H2 eligibility rules and the preregistration draft are unchanged.
- **Decided (D47, 2026-11-11):** conditional GO (pilot gate); A3 dependencies pinned at pilot implementation; A4 monthly resumable Parquet extraction with manifests and a cumulative-bytes cap, no schema change; A5 translated records excluded from the primary analysis and counted separately; A6 remaining work in the Thu 12 Nov S1 session.
- **Pending (updated 2026-11-14):** full historical extraction — **deferred by student decision D49 E2 (2026-11-14)** pending a separate feasibility review and explicit approval (the ≈ 0.73 TB estimate exceeds the 0.40 TB cumulative cap; `docs/GDELT_FULL_EXTRACTION_DEFERRED_HANDOFF.md`); not performed, not authorised; news-coverage threshold X deferred to S6 and computable only from actual coverage (D49 E3); precision labels; H-NW proposal (H1/H2 over the news window on identical sessions; not adopted); syndicated duplicates; D38; sentiment-score formula (S6).

### 8.5 BigQuery extractor (D47 A4; implemented 2026-11-11, tested offline; July 2020 pilot executed and accepted by the student 2026-11-14, full extraction not authorised — see §8.6)
- **Code:** `src/atrp/data/gdelt_bq.py`, `config/gdelt_bigquery.yaml`, `scripts/gdelt_bq_extract.py` (`sql`, `status`, `pilot-status`, `auth`, `dry-run`, `extract`), `scripts/gdelt_bq_pilot_compare.py` (offline pilot comparison report).
- **Query:** one per calendar month (87 chunks, 2019-09-22..2026-11-09). It reads only the 7 columns of the SQL prepared for the console check (`GKGRECORDID`, `DATE`, `SourceCommonName`, `DocumentIdentifier`, `Organizations`, `Locations`, `Extras`). **Measured (2026-11-14), July 2020 only:** dry-run estimate 8,366,394,178 bytes; the pilot job processed 8,366,394,178 and billed 8,366,587,904 bytes. **Full window: no measured figure exists.** Linear extrapolation from July (87 × ≈ 8.4 GB ≈ 0.73 TB) is an estimate only, and it does **not** agree with the earlier unverified values below (0.29–0.42 TB, 0.35 TB padded); the measured July figure is also ≈ 1.6–2.6× the sample-file July estimate and ≈ 1.9× the user-reported July figure. The discrepancy is not reconciled. Earlier reference values, recorded before the measurement (D48; unverified): Claude's sample-file estimate 3–5 GB for July 2020 (≈ 3.2–5.3 GB with the ±1-day padding, about 33/31) and 0.29–0.39 TB for the full window (≈ 0.31–0.42 TB padded); the user-reported 4.1 GB (≈ 4.4 GB padded) and 0.33 TB (≈ 0.35 TB padded). The per-month 10 GB and cumulative 0.40 TB caps apply whatever the true figure is. `_PARTITIONTIME` is returned (no extra bytes) to measure ingestion lag. The result also carries the raw `Locations` and `Extras` columns (corrected 2026-11-13). They are already scanned, so billed bytes do not change; the result download is larger (estimated, not measured).
- **Pre-filter (recall-safe):** strong aliases anywhere, any alias with an India location; titles are normalized in SQL the way `clean_title` normalizes them locally (`&amp;`, `&#39;`, other entities, Python whitespace). Exact matching stays local (`news_entities.match_record`). Offline evidence: on the real raw files every locally matched record passes the emulated pre-filter (2020-07-15: 828/828; 2025-07-15: 316/316), and the pre-filter returns no extra rows on those days. BigQuery's RE2 engine itself is tested only by the pilot.
- **Cost safety: enforced in the runner (`EnforcingRunner`, corrected 2026-11-13), so it applies to every supported execution path, not only `extract_month`.**
  - `execute` needs a dry run of the same permitted SQL in the same runner, and one dry run allows one execution.
  - It refuses above 10 GB per query or past 0.40 TB cumulative, where billed bytes come from the append-only, fsync'd job log `data/manifests/gdelt_bq_jobs.jsonl`.
  - It computes `maximum_bytes_billed` itself; a caller's value can only lower it.
  - It writes a `submitted` log entry **before** submission and a `completed` entry after. A submission without a completion (crash, network failure) counts at its full `maximum_bytes_billed`.
  - `extract_month` accepts only an `EnforcingRunner` whose permit was issued for the same settings. Previously, direct use of the runner bypassed the caps and the log.
- **Job-log validation (2026-11-13):** `cumulative_billed` refuses any malformed entry, so a corrupted or hand-edited log can never lower the total. Refused:
  - unknown `event` values;
  - a missing `submit_id` or required byte field;
  - byte values that are not non-negative integers (negatives, floats, strings, booleans);
  - duplicate submissions;
  - completions without exactly one earlier submission.

  Earlier-format entries (no `event`) remain valid if they carry `bytes_billed` or `dry_run_bytes`.
- **Concurrent runs (2026-11-13):** reading the cumulative total and writing the `submitted` reservation happen under a cross-process lock on `data/manifests/gdelt_bq_jobs.jsonl.lock` (a Windows `msvcrt` byte-range lock; POSIX `flock` elsewhere). A second process therefore always sees the first one's reservation, counted at its full cap, and cannot spend the same remaining budget.
  - A run that cannot get the lock within 30 s is refused before anything is reserved or submitted.
  - The operating system releases the lock when a process exits or crashes. The lock file is never deleted, and lock handling never touches the job log.
  - A crash before the reservation means nothing was submitted; a crash after it stays counted at the full cap.
- **D47 pilot gate (hardened 2026-11-13; details §8.6):** only the pilot month (`pilot_month: 2020-07`) may be dry-run or extracted until the gate state is `authorised`. Any other month — `--month` or `--all`, dry run or execution, CLI or direct use of the module — is refused **before any login or BigQuery call**. History: an earlier version gated only `--all` (found in the 2026-11-13 audit; fixed the same day), and the first fix required an exact match only, narrower than D47 (corrected the same day as below). No extraction had been run when the gate was hardened; the only extraction since is the July 2020 pilot (2026-11-14). Full historical extraction has not been performed and is not authorised.
- **Execution permit:** `load_user_credentials` (login) and every runner require an `ExecutionPermit` issued by `authorise_execution`, which runs the gate first. Since 2026-11-13 a permit is checked against an internal registry: it must be the very object that was issued, checked by identity, and its content must still match the fingerprint taken at issue. Copies (`dataclasses.replace`, `copy.copy`), reconstructions and permits altered after issue are rejected; `copy.deepcopy` fails outright. The runner accepts only SQL whose SHA-256 equals the SQL generated for the permitted months, so the permit cannot be used for other months or modified SQL. The CLI and direct runner use go through the same checks. **Boundary:** this governs the project's supported code paths. It is **not** a defence against arbitrary code running in the same Python process, which can reach any module internals, or against using the Google SDK outside the project.
- **Provenance:** per month a Parquet under `data/raw/gdelt_bq/` and a manifest `data/manifests/gdelt_bq_<YYYY-MM>_<stamp>IST.json` (SQL text + SHA-256, pre-filter SHA-256, config SHA-256s, job ID, bytes processed/billed, row and stream counts, partition-lag distribution, package versions). Written exclusively; resume verifies SHA-256 and refuses a changed pre-filter. No schema change.
- **Credentials:** OAuth installed-app flow (google-auth-oauthlib). The client JSON and the token cache must be outside the project folder (enforced); the project ID and the client path come from `.env`.
- **A3 installed (option a, 2026-11-11):** google-cloud-bigquery 3.47.0 requires `python-dateutil<3`, so the installed 4.0.0 was downgraded to 2.9.0.post0 with the student's approval; `pip check` clean; 663 tests passed then (`docs/environment.md`). No Google authentication or BigQuery call has been made.
- **D48 wording in the implementation files (corrected 2026-11-13):** the `config/gdelt_bigquery.yaml` comment, the `src/atrp/data/gdelt_bq.py` module docstring and the test comment no longer call 0.33 TB / 4.1 GB a "console dry run"; they state that no verified byte figure exists.
- **Tests (2026-11-13, Windows, offline; no network):** full suite **753 passed** (latest run).
  - `tests/unit/test_gdelt_bq.py`: 235 passed, including job-log validation, the cross-process budget lock (a second real Python process holds the lock, and a killed holder releases it) and the line-ending-stable `news.yaml` check. Fake raw calls behind the real `EnforcingRunner`, and a fake Google client.
  - `tests/integration/test_gdelt_bq_pilot_compare_offline.py`: 2 passed. It runs the real comparison script on a pilot stand-in built from the **real** 2020-07-15 raw files with the Python pre-filter emulation. Results: `EXACT_MATCH` (828 = 828; all three raw columns identical for all 828 records; no SQL-derivation mismatches); and one record's raw title altered → `EXPLAINED_DIFFERENCES` via C1.
  - That integration test found a crash in the comparison script, present since 2026-11-11 (`Counter.update` on a ticker dict); fixed.
  - The command-line tests use temporary settings, manifests and roots, never the live repository state.
  - Real BigQuery, OAuth and RE2 behaviour are **not tested**.

### 8.6 D47 pilot acceptance, evidence binding and approval record (2026-11-13)
**Acceptance (D47, unchanged):** the July 2020 pilot passes if the English-stream matches for UTC day 2020-07-15 equal the 828-record raw-file reference, **or** every difference is explained. A failed pilot stops the route and returns to the student. The report goes to the student before any full extraction.

**Reference scope (clarified 2026-11-14; D47 unchanged).** The 828-record reference covers **UTC day 2020-07-15 only**: 828 unique English-stream record ids matched to any research stock (1,104 record–stock rows, no repeated pair), from the 96 raw files of that day. No full-month reference exists and D47 does not require one. The other July 2020 days of the pilot extract receive the structural checks only (`validate_result`: exact columns and types, every `DATE` inside the month, no NULL ids or dates), plus the partition-lag and language-stream counts in the manifest.

**Duplicate record ids (strict rule, approved by the student 2026-11-14).** The raw GDELT source contains duplicated record ids: the 2020-07-15 raw files hold 193,955 records but 193,871 unique ids; 84 ids occur twice, each within one 15-minute file with different content, none of them in the 828 reference (measured 2026-11-14). The comparison keeps every pilot row of the day with its own evidence, including its language stream (report section `duplicates`; nothing is overwritten), and counts raw-file rows per compared id. Language-stream scope (approved by the student 2026-11-14):
- **English-stream duplicates taking part in the comparison → FAILED:** a duplicated id that is in the reference, or that is matched in any of its English-stream pilot copies.
- **Translated (and unknown-form) duplicates outside the English comparison → diagnostic only:** a duplicated id matched only in translated copies, and not in the reference, is listed with all its copies and matches but does not affect the verdict (A5: translated records are counted apart).
- **Raw-side duplicates among the compared ids → FAILED:** any compared id (English-stream pilot match or reference record) that occurs more than once in the raw files. The 2020-07-15 raw files contain English-stream records only (measured 2026-11-14).

A blocking duplicate is never explained by C1. Pilot duplicates that match nothing and are not in the reference are reported as diagnostics only. A stored copy without a language stream makes the section malformed (report invalid), never "outside the comparison". This rule applies to the pilot comparison only; duplicate handling in coverage and sentiment calculations is a separate open item (syndicated duplicates, §8.4) and is not decided here.

**Limitation of the duplicate check at the gate (documented 2026-11-14).** When the gate re-verifies a report (`verify_pilot_report`), it checks only the **internal consistency** of the stored duplicate evidence: the section must be present and well-formed, each stored count must equal the number of stored copies, and the blocking ids and the verdict must follow from the stored copies. It does **not** reconstruct the duplicate section from the pilot Parquet file, so it does not prove that the stored evidence is authentic or complete. A deliberate, coordinated edit (for example, removing a duplicated id from the section together with the occurrence counts on its difference entry, or marking it as outside the reference with no match) would pass this check. The controls against that are the SHA-256 of the pilot Parquet and of every other input recorded in the report (the source file itself cannot be altered unnoticed), the student's review of the comparison report, and the approval record bound to the report's SHA-256. This is the same trust boundary as for the listed differences and their explanations. An independent recount from the Parquet file was considered and not implemented.

**Verdicts** (`scripts/gdelt_bq_pilot_compare.py`; logic in `atrp.data.gdelt_bq.pilot_verdict`):
| Verdict | Meaning |
|---|---|
| `EXACT_MATCH` | the two record sets are equal (828 = 828, no differences) |
| `EXPLAINED_DIFFERENCES` | every difference is listed and explained by a rule of the explanation catalogue, from the evidence recorded for it |
| `FAILED` | any difference unexplained or not listed, a reference count other than 828, or a blocking duplicate record id (below) → D47: stop and return to the student |

**Raw-content comparison (corrected 2026-11-13).** The pilot side derives the matcher inputs (title from `Extras`, organizations, India flag from `Locations`) in Python from the **raw** BigQuery columns. It uses the same function (`matcher_inputs`) as for the raw-file rows, never the SQL-derived `page_title_raw` / `india`. Differences between the SQL-derived and Python-derived values are reported as `sql_derivation_mismatches`, a diagnostic only.

**Observed in the July 2020 pilot (2026-11-14).** The BigQuery API/Parquet result holds `NULL` for GKG text fields that are empty in the raw files (zero-length field between tabs); the July 2020 extract contains no empty strings in `Organizations`, `Locations` or `Extras`. Whether BigQuery itself stores `NULL` or the API/client conversion introduced it is not independently established. Because `raw_field_equivalence` compares values byte-for-byte, these cells count as not identical (pilot: `Organizations` 41, `Locations` 127 of 828; all `NULL` versus `""`, no non-empty differences, verified read-only for the 828 compared records of 2020-07-15 only). The comparison is deliberately not normalised: `EXACT_MATCH` depends on record-set equality only, and C1 stays unavailable whenever any raw field is not byte-identical. The local matcher treats `NULL` and `""` identically (`matcher_inputs`), so matching is unaffected. Any change to this rule needs a reviewed code change and the student's approval, and invalidates existing reports (the comparison code is hash-bound).

**Explanation catalogue** (`EXPLANATION_CATALOGUE`, deterministic, evidence-only): `C1_CONTENT_DIFFERS` applies only if **all** of these hold:
1. **Column equivalence:** for every record matched on both sides, the raw `Organizations`, `Locations` and `Extras` are byte-identical between BigQuery and the raw files (`raw_field_equivalence`). This is evidence that the BigQuery columns are the same raw fields.
2. The record is present on both sides, with its raw fields recorded.
3. The stored matcher inputs equal those re-derived from the stored raw fields.
4. A raw field differs, so a matcher input differs and the matcher result differs.

Anything else is unexplained, so the verdict is FAILED; no explanation is guessed. A difference produced only by our own SQL can therefore never be explained away. A new rule needs a reviewed code change and the student's approval, and changes the code hashes, so the comparison must be re-run.

**Gate states** (`gdelt_bq_extract.py pilot-status`, offline):
| State | Meaning |
|---|---|
| `pilot_not_extracted`, `no_report` | nothing to review yet |
| `report_invalid` | the evidence hashes or the verdict no longer match the report |
| `failed` | unexplained differences or blocking duplicate record ids (D47 failed pilot) |
| `exact_match_pending_review` | exact match; no approval record |
| `explained_differences_pending_review` | explained differences, not yet accepted by the student |
| `exact_match_reviewed_not_authorised`, `explained_differences_accepted_not_authorised` | reviewed (and accepted); full extraction not authorised |
| `authorisation_incomplete` | the approval record authorises full extraction, but `full_extraction_authorised` is false in the config. (If the config switch is true but the approval does not authorise, the state stays `exact_match_reviewed_not_authorised` / `explained_differences_accepted_not_authorised`; with no approval record, `*_pending_review`.) |
| `approval_invalid` | the approval record is malformed, names a missing or stale report, or its hash or verdict does not match |
| `authorised` | the only state that lets a non-pilot month run |

**Evidence binding:** the report records SHA-256 hashes of:
- the pilot manifest and Parquet file;
- the reference manifest and Parquet file;
- the raw-file fetch manifest;
- the comparison code: `scripts/gdelt_bq_pilot_compare.py`, `scripts/gdelt_bq_extract.py`, `src/atrp/data/gdelt_bq.py`, `gdelt.py`, `news_entities.py`;
- `config/news.yaml`;
- a fingerprint of `config/gdelt_bigquery.yaml` that excludes `full_extraction_authorised`, so setting that switch after review does not invalidate the report.

It also records, for information only, the Git commit and each file's clean, modified or untracked status (uncommitted code is identified by its content hash). The comparison refuses to run if the reference was built with a different `news.yaml`. Since 2026-11-13 that check (`recorded_hash_matches`) accepts the recorded SHA-256 byte-exact, or after CRLF→LF normalisation, so a Git checkout's line-ending conversion of the same content no longer blocks the pilot comparison. Any content change is still refused. The gate recomputes every hash and the verdict before trusting a report, and rejects modified inputs, modified code or configuration, reports belonging to another pilot extract, and missing evidence. Text evidence (`.py`, `.yaml`, `.json`, `.csv`, `.md`, …) is hashed with CRLF normalised to LF, so a Git checkout's line-ending conversion (`core.autocrlf=true`, `* text=auto`) does not invalidate a report; Parquet and other binary files are hashed byte-exact. The approval record's `report_sha256` uses the same function, and `pilot-status` prints it. A leftover `.partial` report from an interrupted run causes a controlled refusal naming the file; it is never deleted or overwritten automatically. **Limitation:** these are local content hashes, not signatures. They detect changed or mixed inputs. They do not prevent someone from deliberately regenerating the whole local evidence chain. The report and manifests are under the git-ignored `data/`.

**Approval record** `config/gdelt_bq_pilot_approval.yaml` — written **by the student by hand**; no code writes it:
```yaml
report_dataset_id: gdelt_bq_pilot_compare_<stamp>IST
report_sha256: <64 hex: as printed by pilot-status (SHA-256, CRLF normalised to LF)>
report_verdict: EXACT_MATCH            # or EXPLAINED_DIFFERENCES (a FAILED report cannot be approved)
accept_explained_differences: false   # must be true for EXPLAINED_DIFFERENCES, false for EXACT_MATCH
authorise_full_extraction: false      # separate decision
approved_by: "<name>"
approved_on: YYYY-MM-DD
note: ""
```
The keys are strict. Full extraction needs `authorise_full_extraction: true` here **and** `full_extraction_authorised: true` in `config/gdelt_bigquery.yaml`; neither alone is enough.

**Provenance of the July 2020 record (2026-11-14):** the approval decision was made by the student (Shaurya Mehra) on 2026-11-14, and Claude Code wrote `config/gdelt_bq_pilot_approval.yaml` at the student's explicit instruction using the values the student specified; the decision itself is the student's.

**Manual procedure:**
1. Run the pilot (dry run first, then `extract --month 2020-07 --execute` after approval).
2. `gdelt_bq_pilot_compare.py`.
3. `gdelt_bq_extract.py pilot-status`: shows the state, the report hash, every difference with its explanation, and prints a template with both decisions `false`.
4. Read the report file in full.
5. If acceptable, the student writes the approval record by hand. Accepting explained differences and authorising full extraction are separate decisions.
6. Only to authorise, also set `full_extraction_authorised: true`.
7. `pilot-status` must show `authorised` before `--all` is used.

## 9. Risk-free rate: RBI 91-day Treasury Bill auctions (S3-2, 2026-11-14)

- **Source:** RBI *Handbook of Statistics on Indian Economy*, table "Auctions of 91-Day Government of India Treasury Bills", annual editions 2016–2026 (official XLSX, saved unchanged under `data/raw/rbi/` with CSV exports; download manifest `data/manifests/rbi_tbill91_handbook_20261114T134131IST.json`). Field used: "Implicit Yield at Cut-off Price (percent)", which RBI states is on an **actual/365** day-count basis. The 2015 edition (PDF only) and the 2026 weekly press releases were also saved (`data/manifests/rbi_tbill91_gapsources_20261114T134755IST.json`) but not extracted.
- **Method (PLANNING §6.3; decisions 2026-11-14):** `y_bar` = arithmetic mean of the numeric auction yields dated in the approved window 2015-01-01..2026-11-09 (inclusive); `rf_daily` = (1 + y_bar)^(1/252) − 1. Computed by `scripts/build_risk_free.py` → `config/risk_free.yaml` (frozen) and `data/manifests/risk_free_20261114T140358IST.json`. Result: `y_bar` = 0.05731281028368795 (5.7313%), `rf_daily` = 0.00022117764949491914.
- **Counts (D1 correction):** **569 unique auction dates = 564 numeric-yield observations + 5 published auction dates without a yield** (2016-01-27, 2016-02-24, 2023-03-29, 2025-02-20, 2026-03-25, shown as "-"). The denominator of `y_bar` is **564**; the five are excluded, never treated as zero or interpolated. In the computation manifest, `combined.unique_auctions: 564` is mislabelled — it counts numeric-yield dates, not all unique auction dates; the manifest is left unchanged as historical provenance.
- **Coverage limitation:** observed sample 2015-07-02..2026-06-24. **Not covered** (no official machine-readable data obtained; not filled): 2015-01-01..2015-07-01 (about 26 weekly auctions; the 2015 edition is published as PDF only) and 2026-06-25..2026-11-09 (about 19; after the latest Handbook edition). The series used is **not complete** for the approved window.
- **Sensitivity (D2):** primary, m = 45 (the 26 + 19 uncovered weekly periods; frozen in the config): **5.5242%–5.8664%** if every missing auction took the lowest (2.9292%) or highest (7.5602%) observed yield. Expanded, m = 50 (additionally treating the five no-yield auction dates as unavailable observations; documented here only): **5.5031%–5.8802%**. The distinction: an uncovered period is a span for which no official data was obtained; a no-yield date is a known auction whose published row shows "-" (RBI gives no reason, so none is assumed). The ranges are disclosures, never data.
- **Audit (2026-11-14, read-only):** an independent recount from the CSV exports reproduced 569 / 564 / 5, `y_bar` and `rf_daily` exactly, the round trip (1 + rf_daily)^252 − 1 to within 2.6 × 10⁻¹⁴, and the m = 45 bounds to within 8.3 × 10⁻¹⁷ (summation order); the CSV, YAML and manifest agree.
