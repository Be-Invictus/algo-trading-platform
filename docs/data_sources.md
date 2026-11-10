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

Raw logs: `data/manifests/price_download_20261109_run1.log` and `data/manifests/adjustment_investigation_20261109.log`. These are git-ignored local evidence; the key output is reproduced above.
