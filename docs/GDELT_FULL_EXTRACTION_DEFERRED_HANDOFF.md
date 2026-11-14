# GDELT full historical extraction — deferred handoff

_Created 2026-11-14 by Claude Code (Windows session) at the student's request. Status as of 2026-11-14._

> **Status: full historical extraction has NOT been performed and is NOT authorised.**
> Only the July 2020 pilot month has been extracted. The pilot was accepted by the student on 2026-11-14 as satisfying
> the D47 record-level criterion; that acceptance does not authorise any other month. The D47 gate state is
> `exact_match_reviewed_not_authorised`. Any further extraction needs a separate, explicit student decision (§8).
> **D49 E2 (student decision, 2026-11-14):** full historical extraction is formally **deferred** pending a separate
> feasibility review and explicit approval; caps and both authorisation switches unchanged. Under D49 E3, the
> news-coverage threshold X can be fixed only from actual coverage before the preregistration commit (S6, Wed 18 Nov);
> otherwise the affected sentiment hypotheses are recorded "not evaluated (time)".

Detailed sources: `docs/data_sources.md` §8.5–§8.6, `PROJECT_STATUS.md` (RESUME HERE, test table, change log),
PLANNING §0 D47/D48.

## 1. Project and source
| Item | Value |
|---|---|
| Project | ATRP — AI-Augmented Algorithmic Trading Research Platform (final-year B.Tech research project; NSE, Nifty 50 constituents) |
| Purpose of the news data | Stock-level news headlines for the sentiment work in M1g (H1/H2); research only |
| Source | GDELT 2.0 GKG 2.1 via Google BigQuery, table `gdelt-bq.gdeltv2.gkg_partitioned` (ingestion-time DAY partitions on `_PARTITIONTIME`) |
| Decision | D47 (approved 2026-11-11): conditional GO for GDELT via the BigQuery sandbox, gated by the July 2020 pilot; D48 provenance correction |
| Google Cloud project | `atrp-gdelt-sandbox` (sandbox; "not linked to a billing account" is user-reported from the Console, not independently verified) |
| Authentication | OAuth installed-app flow; scope `https://www.googleapis.com/auth/bigquery` only; token cached outside the project at `%LOCALAPPDATA%\atrp\gdelt_bq_token.json`; client JSON outside the repository; `.env` git-ignored |
| Code | `src/atrp/data/gdelt_bq.py`, `scripts/gdelt_bq_extract.py`, `scripts/gdelt_bq_pilot_compare.py`; configuration `config/gdelt_bigquery.yaml`, entity aliases `config/news.yaml` |

## 2. Intended historical window
- **2019-09-22 through 2026-11-09** (UTC days, inclusive), split into **87 monthly chunks**. GDELT page titles exist
  only from 2019-09-22; the 2017-01-01..2019-09-21 gap has no free source and stays explicit (D47).
- Per month: partition window padded ±1 day (`partition_padding_days: 1`) with an exact `DATE` filter, so months never
  overlap; a recall-safe pre-filter in SQL; exact entity matching is done locally (`atrp.data.news_entities`).
- Done so far: **1 of 87 months (2020-07, the pilot)**. Remaining: 86 months, none authorised.

## 3. July 2020 pilot — extraction evidence (2026-11-14, student-approved, executed once)
| Item | Value |
|---|---|
| Dry run (free) | `dry_run_only`, estimate **8,366,394,178 bytes** |
| BigQuery job | `e0d97cae-7476-4cdf-bc4b-6fd9276712c8` (location US, `DONE`, no error, no cache hit) |
| Bytes processed / billed | 8,366,394,178 / **8,366,587,904** (`maximum_bytes_billed` 10,000,000,000) |
| Rows | **15,164** (15,164 distinct record ids; English 13,226, translated 1,938; partition lag 0 days for all rows) |
| Output | `data/raw/gdelt_bq/gdelt_bq_2020-07_20261114T100001IST.parquet`, SHA-256 `b3a03a2ac8953081e7d59690cf9755e47e309c08f7b543f5295c570816105ca9` |
| Manifest | `data/manifests/gdelt_bq_2020-07_20261114T100001IST.json` |
| SQL | `sql_sha256 32c953f6622a77a02477e9452b9e85640fa431547032885185414d1feea2f181`; `prefilter_sha256 ba0997ef71748fcbc40de10310a228bc658002b7c31666bd48fb4103b082f489` |
| Job log | `data/manifests/gdelt_bq_jobs.jsonl`: one `submitted` and one `completed` entry; cumulative billed **8,366,587,904 bytes** |

`data/` is git-ignored: the Parquet, manifests, job log and comparison report exist only on the student's machine.

## 4. Comparison result (record level)
- Report **`gdelt_bq_pilot_compare_20261114T100100IST`**, SHA-256
  **`15dead64ac679d206693b49e0d6b431baa5ff1748e9253f3fccd6efc03fb4e47`**
  (`data/manifests/gdelt_bq_pilot_compare_20261114T100100IST.json`).
- Verdict **`EXACT_MATCH`: 828/828** English-stream records matched on UTC day 2020-07-15 in both the pilot extract and
  the raw-file reference (`data/processed/news/gdelt_feasibility/matches_20261111T123047IST.parquet`, SHA-256
  `44254a0d…d010`, 828 unique ids).
- 0 records only in the pilot, 0 only in the reference, 0 unexplained differences, 0 per-stock differences, 0 duplicate
  record ids (pilot, raw, blocking). SQL-derived vs Python-derived title / India flag: 0 mismatches each.
- The report binds SHA-256 hashes of the pilot and reference files and manifests, the raw-file fetch manifest, the
  comparison code, `config/news.yaml` and a fingerprint of `config/gdelt_bigquery.yaml` (all keys except
  `full_extraction_authorised`).

## 5. Raw-field representation differences (disclosed separately)
- Byte-identical raw fields over the 828 compared records: `Organizations` 787/828, `Locations` 701/828, `Extras`
  828/828.
- A read-only check verified all **168** differences (Organizations 41, Locations 127) as `NULL` in the BigQuery
  API/Parquet result versus a zero-length string in the raw GKG file. No non-empty value differs; matcher inputs are
  identical for all 828 records.
- Whether BigQuery itself stores `NULL` or the API/client conversion introduced it is **not independently
  established**. Within the July extract, `Organizations` has 1,577 `NULL`, `Locations` 2,253, `Extras` 0, and no
  empty strings.
- The comparison is deliberately not normalised; the comparator was not changed.

## 6. C1 limitation
C1 (`C1_CONTENT_DIFFERS`) can explain a record-level difference only if every raw field is byte-identical for every
compared record. That is not satisfied (787/828, 701/828), so **C1 is unavailable for this report**. It was **not
needed**: there were zero record-level differences. Any later difference against this extract would therefore be
`FAILED`, not `EXPLAINED_DIFFERENCES`.

## 7. Scope limitation
Validation establishes the **828 compared English-stream records of 15 July 2020 only**. The other 30 July days
received only structural checks (columns, types, `DATE` inside the month, no NULL ids or dates). **Completeness across
all 31 days of July is not established**, and nothing is established for any other month.

## 8. Student acceptance and approval record
- **Decision:** the student (Shaurya Mehra) accepted the July 2020 pilot on **2026-11-14** as satisfying the D47
  record-level acceptance criterion, keeping full historical extraction unauthorised (Option A).
- **Record:** `config/gdelt_bq_pilot_approval.yaml`, written by Claude Code at the student's explicit instruction using
  the values the student specified; the decision is the student's. Strict schema (exactly eight keys), validated by
  `load_approval`:

  | Field | Value |
  |---|---|
  | `report_dataset_id` | `gdelt_bq_pilot_compare_20261114T100100IST` |
  | `report_sha256` | `15dead64ac679d206693b49e0d6b431baa5ff1748e9253f3fccd6efc03fb4e47` |
  | `report_verdict` | `EXACT_MATCH` |
  | `accept_explained_differences` | `false` |
  | `authorise_full_extraction` | **`false`** |
  | `approved_by` / `approved_on` | `Shaurya Mehra` / `2026-11-14` |
  | `note` | discloses the 828/828 match, zero differences and duplicates, the 168 `NULL`-versus-empty differences, C1 unavailable, the 15-July-only scope, and that no other month is authorised |

- **Current gate** (offline `pilot-status`): **`exact_match_reviewed_not_authorised`** — "authorise_full_extraction is
  false". Offline `execution_gate` check: 2020-07 allowed (pilot month; already extracted, so a re-run is skipped as
  done); the other **86 months refused**. `config/gdelt_bigquery.yaml`: `full_extraction_authorised: false`.

## 9. Limits — configured caps versus the estimate
| Limit | Configured value | Meaning |
|---|---|---|
| `per_query_max_bytes` | **10,000,000,000 bytes (10 GB)** | Bytes **processed** by one monthly query; a month whose dry-run estimate is above this is refused; also sent to BigQuery as `maximum_bytes_billed`. It is not a storage limit. |
| `cumulative_max_bytes` | **400,000,000,000 bytes (0.40 TB)** | Total bytes **billed** across all extraction jobs (from the job log); a query that would push the total past this is refused. |
| Sandbox allowance | 1 TiB of query processing per month (Google documentation) | Remaining November allowance **unverified** (only a user-reported 13 Nov Console check exists). |

- Used so far (measured, job log): 8,366,587,904 bytes billed; remaining under the cumulative cap:
  391,633,412,096 bytes.
- **Full-window estimate ≈ 0.73 TB — an estimate, not measured usage:** 87 months × ≈ 8.4 GB, linearly extrapolated
  from the single measured month (July 2020). Monthly GDELT volume varies, so the true total may differ in either
  direction. At the July rate the 0.40 TB cap would stop extraction after roughly 46–47 months (also an estimate).
  Earlier figures (0.33 TB user-reported; 0.29–0.39 TB sample-file estimate) are unverified (D48).
- **Unreconciled estimates:** the ≈ 0.73 TB extrapolation does not agree with the earlier unverified full-window values
  (0.29–0.42 TB sample-file estimate incl. padding; 0.35 TB user-reported incl. padding), and the measured July figure
  is ≈ 1.6–2.6× the sample-file July estimate. No full-window measurement exists; the discrepancy needs a future
  feasibility review and is not resolved here.
- **The current estimate exceeds the current cumulative cap.** Feasibility, scope (for example the window or the month
  order) and any proposed cap change require a **separate student decision**. Neither limit has been changed.

## 10. Work remaining before any full extraction
1. **Student decision on feasibility and scope** given the ≈ 0.73 TB estimate versus the 0.40 TB cap (keep the cap and
   narrow the scope, change the cap, or another option) — not decided.
2. **Measured per-month estimates are not yet available.** The D47 gate refuses dry runs of non-pilot months until the
   state is `authorised`, so the estimate in §9 cannot be replaced by measured figures under the current gate without
   a further decision.
3. **Consequence of any config change:** `config/gdelt_bigquery.yaml` (every key except `full_extraction_authorised`,
   including both caps and the window) is hash-bound into the pilot report. Changing a cap or the window makes the
   current report `report_invalid`, and the approval with it. The offline comparison would then have to be re-run
   (`scripts\gdelt_bq_pilot_compare.py`; no BigQuery call), reviewed, and a new approval record bound to the new report
   hash. The same applies to changes in the comparison code or `config/news.yaml`.
4. **Sandbox allowance:** re-check usage in the Console before any further query (the remaining allowance is
   unverified).
5. **OAuth:** the consent screen is in Testing mode; the refresh token is expected to stop working about 7 days after
   the original sign-in (around 20 Nov 2026). A new browser sign-in (`gdelt_bq_extract.py auth`) would then be needed,
   with its own approval.
6. **Downstream:** FinBERT scoring and the news-coverage measurement depend on the extracted months; duplicate handling
   for coverage and sentiment is a separate open item (`docs/data_sources.md` §8.4/§8.6).
7. **Schedule:** the protected GenAI sessions (20–22 Nov) and the code freeze (end of 23 Nov) must not be used for this
   work (CLAUDE.md, PLANNING §9.3). If extraction or scoring cannot finish in time, the affected hypotheses are reported
   as "not evaluated (time)" or "inconclusive", never under loosened criteria.

8. **Outdated wording left unchanged in evidence-bound files (known, deliberate).** Three implementation files still
   say that no verified byte figure exists, which is no longer true for July 2020:
   - `src/atrp/data/gdelt_bq.py` module docstring, line 7: "No verified byte figure exists (D48): 0.33 TB / 4.1 GB are
     user-reported with unverified provenance, …";
   - `config/gdelt_bigquery.yaml` comment, lines 16–18: "No verified byte figure exists yet (D48): … The first verified
     figure comes from the extractor's dry run.";
   - `tests/unit/test_gdelt_bq.py` comment, line 212: "(no verified dry run, D48)".

   `gdelt_bq.py` is one of the comparison-code files whose SHA-256 is bound into the pilot report, so editing even its
   docstring would make the report `report_invalid` and the approval record invalid with it. The config comment is not
   part of the fingerprint (the YAML is parsed and comments are ignored), and the test comment is not evidence, but
   both are code/config edits outside the documentation-only scope of 2026-11-14. The measured figures are recorded in
   `docs/data_sources.md` §8.4–§8.5, `PROJECT_STATUS.md` and this document. Updating these comments should be done
   together with any future change that already requires re-running the comparison and a new approval.

## 11. Requirements for a separate future approval
Full extraction can run only after **all** of the following, each a deliberate student action:
1. A recorded student decision on scope and caps (§10 items 1–3), with any config change followed by the offline
   re-comparison, review and a new approval record if the report is invalidated.
2. `authorise_full_extraction: true` in `config/gdelt_bq_pilot_approval.yaml` (bound to a valid report).
3. `full_extraction_authorised: true` in `config/gdelt_bigquery.yaml`.
4. Offline `pilot-status` reporting **`authorised`** — the only state that lets a non-pilot month run.
5. An explicit instruction to run the extraction (`extract --all --execute`), which is refused otherwise.

Neither switch alone is enough. No verdict authorises anything by itself.

## 12. Existing execution safeguards (unchanged)
- **Gate before any login or BigQuery call:** `authorise_execution` / `execution_gate` refuse every non-pilot month
  unless the state is `authorised`; this applies to dry runs as well as extraction, for `--month` and `--all`.
- **Execution permit:** login and the runner need a registered `ExecutionPermit` bound to the exact SQL of the permitted
  months; other SQL is refused.
- **Enforcing runner:** every execution needs a dry run of the same SQL first; refuses above the per-query cap or past
  the cumulative cap; computes `maximum_bytes_billed` itself (a caller can only lower it); writes an fsync'd
  `submitted` entry to the append-only job log before submission and a `completed` entry after; an interrupted
  submission counts at its full `maximum_bytes_billed`. Budget check and reservation run under a cross-process lock.
- **Results:** validated (exact columns and types, every `DATE` inside the month, no NULL ids or dates) before writing;
  files are written exclusively (`.partial` then rename; never overwritten); one manifest per month with job, bytes,
  SQL and file hashes; completed months are skipped (resumable).
- **Strict job-log validation:** malformed entries are refused and never lower the total.

## 13. Windows 11 / PowerShell requirements
- Windows 11, PowerShell only; Python 3.11 virtual environment used directly: `.\.venv\Scripts\python.exe`. Do not
  rely on `Activate.ps1` and never change the PowerShell execution policy.
- Offline status commands (no Google call):
  ```powershell
  .\.venv\Scripts\python.exe scripts\gdelt_bq_extract.py pilot-status
  .\.venv\Scripts\python.exe scripts\gdelt_bq_extract.py status
  .\.venv\Scripts\python.exe scripts\gdelt_bq_extract.py sql --month 2020-07
  ```
- Commands that contact Google (`auth`, `dry-run`, `extract`) each need the student's explicit approval; with the
  current gate, `dry-run` and `extract` are refused for every month except the already-extracted pilot.
- Secrets stay in `.env` and outside the repository; never print or commit them.
