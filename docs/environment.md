# Environment record — Phase 0

Recorded **2026-11-10** on the student's Windows 11 machine, in PowerShell (run via Claude Code). Every value below was copied from real command output in that session. Exact package versions are in `requirements-lock.txt`; the approved direct dependencies are in `requirements.txt`.

## 1. Toolchain (PLANNING §4 step 2)

| Item | Value | Command |
|---|---|---|
| OS | Microsoft Windows 11 Home Single Language, version 10.0.26300, build 26300, 64-bit | `Get-CimInstance Win32_OperatingSystem` |
| PowerShell | 5.1.26100.9711 (Desktop) | `$PSVersionTable` |
| Python | 3.11.9 (tags/v3.11.9:de54cf5, Apr 2 2024) [MSC v.1938 64 bit (AMD64)] | `py -3.11 -c ...` |
| Python installs seen by `py -0p` | 3.11 (`...\Python311\python.exe`), 3.13 (not used) | `py -0p` |
| Git for Windows | 2.54.0.windows.1 | `git --version` |
| VS Code | 1.145.2 (x64) | `code --version` |
| pip in `.venv` | 24.0 → upgraded to **26.3** | `python -m pip install --upgrade pip` |
| SQLite library bundled with Python | **3.45.1** | `sqlite3.sqlite_version` |

## 2. Setup steps (PLANNING §4)

| # | Step | Outcome |
|---|---|---|
| 1 | Inspect folder and git state | Folder contained `CLAUDE.md`, `PROJECT_STATUS.md`, `docs/` and an existing `.venv` (Python 3.11.9, only pip 24.0 + setuptools 65.5.0). No git repository. Nothing overwritten |
| 2 | Verify toolchain | All present (table above) |
| 3 | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` | **Not applied.** The Claude Code permission classifier blocked it. CurrentUser policy remains `Undefined`; the Claude Code session runs with Process scope `Bypass`, so activation worked there. **Superseded by D39 (2026-11-10):** the policy is deliberately left unchanged; commands call `.\.venv\Scripts\python.exe` directly |
| 4 | Windows long-path support | **Not enabled** (`LongPathsEnabled = 0`). Needs admin, so not done without asking. All Stage A/B/E installs and the FinBERT download succeeded without it |
| 5 | `git init`, line endings | Repository initialised; line endings normalised by `.gitattributes` (`* text=auto`, CRLF for `.ps1/.bat/.cmd`, binary markers) |
| 6 | `.venv` | **Existing Python 3.11.9 venv reused** (not recreated, to overwrite nothing); activated with `.\.venv\Scripts\Activate.ps1`; pip upgraded to 26.3 |
| 7 | Stages A, B, E | All passed (§3) |
| 8 | Versions recorded; `requirements.txt` and `requirements-lock.txt` written | `pip check`: "No broken requirements found." 91 packages in the venv (incl. pip, setuptools and the editable `atrp`) |

TensorFlow (Stages C–D) and `exchange_calendars` (D35 b) were **not** installed (checked: neither is in `pip freeze`).

## 3. Smoke tests (PLANNING §5)

### Stage A — core: PASS
Script: `scripts/smoke/smoke_stage_a.py`

```
python          3.11.9 (64bit) C:\Users\Shaurya\Documents\algo-trading-platform\.venv\Scripts\python.exe
platform        Windows-10-10.0.26300-SP0
sqlite3 library 3.45.1
import pandas     3.1.1
import numpy      2.4.6
import pyarrow    26.0.1
import yaml       6.0.3
import dotenv     ?          (module has no __version__; python-dotenv==1.2.4 per pip freeze)
import pytest     9.2.0
import sklearn    1.9.1
import scipy      1.17.1
import yfinance   1.8.0
import matplotlib 3.11.2
import plotly     7.1.0
parquet         round trip OK (index tz preserved: Asia/Kolkata)
scipy wilcoxon  OK (p=0.0625 on fixed toy data)
```

**Small real download** (`yf.download(..., interval="1d", auto_adjust=False, actions=True)`, requested `[2026-10-01, 2026-11-10)`; yfinance treats `end` as exclusive):

| Symbol | Rows | Returned range | Index dtype / tz | Columns | Missing values |
|---|---|---|---|---|---|
| RELIANCE.NS | 26 | 2026-10-01 → 2026-11-09 | `datetime64[s]` / **tz=None** | Adj Close, Close, Dividends, High, Low, Open, Stock Splits, Volume | 0 in every column |
| ^NSEI | 26 | 2026-10-01 → 2026-11-09 | `datetime64[s]` / **tz=None** | same 8 columns | 0 in every column |

```
--- RELIANCE.NS (last 3 rows)
            Adj Close   Close  Dividends    High     Low    Open  Stock Splits    Volume
2026-11-05     1313.4  1313.4        0.0  1325.0  1303.7  1324.0           0.0  19479324
2026-11-06     1320.0  1320.0        0.0  1320.0  1295.0  1295.0           0.0  22768301
2026-11-09     1324.4  1324.4        0.0  1330.2  1305.5  1317.0           0.0  19734153
--- ^NSEI (last 3 rows)
            Adj Close     Close  Dividends      High       Low      Open  Stock Splits  Volume
2026-11-05   24536.60  24536.60        0.0  24579.90  24296.30  24378.05           0.0  534600
2026-11-06   25030.35  25030.35        0.0  25030.35  24388.05  24538.20           0.0  491000
2026-11-09   25044.65  25044.65        0.0  25084.05  24838.75  25076.40           0.0  406200
```

Observations for Module 1 (facts, not yet investigated):
- `yf.download` returns a **timezone-naive** session-date index in yfinance 1.8.0. The provider must attach the session-date convention explicitly (CLAUDE.md: session dates as dates, timestamps tz-aware IST).
- `^NSEI` reports a non-zero `Volume`; its meaning for an index is to be checked before any volume-based validation of the index.
- `Adj Close == Close` in this window (no dividend or split inside it); the adjustment behaviour over the full history is the Day 3 investigation (M1c).

### Stage B — FinBERT: PASS
Script: `scripts/smoke/smoke_stage_b.py` (model `ProsusAI/finbert`, CPU, `torch.no_grad()`, seed 0)

```
torch           2.15.0+cpu (cuda available: False)
transformers    5.22.2
model load      68.3s (first run, includes download); 4.5s on the cached re-run
labels          {0: 'positive', 1: 'negative', 2: 'neutral'}
inference       0.05s for 3 sentences
- Reliance Industries reports record quarterly profit, beating analyst estimates.
    positive=0.9438  negative=0.0317  neutral=0.0245  -> positive
- Shares of the bank fell sharply after it disclosed a rise in bad loans.
    positive=0.0077  negative=0.9720  neutral=0.0204  -> negative
- The company will hold its annual general meeting on Thursday.
    positive=0.0177  negative=0.0608  neutral=0.9215  -> neutral
```
The cached re-run gave identical probabilities to 4 decimal places.

Warnings seen (harmless, recorded):
- "You are sending unauthenticated requests to the HF Hub": no `HF_TOKEN` set; optional (`.env.example`).
- "cache-system uses symlinks by default … your machine does not support them": Windows without Developer Mode; the Hugging Face cache stores file copies instead (more disk, same behaviour). Silence with `HF_HUB_DISABLE_SYMLINKS_WARNING=1`.

Install command for torch: `python -m pip install torch --index-url https://download.pytorch.org/whl/cpu` (CPU-only wheel).

### Stage E — UI: PASS
App: `scripts/smoke/streamlit_hello.py`; started headless on port 8599, checked, then stopped.

```
streamlit 1.67.0
health after ~1 s: 200 ok          (GET /_stcore/health)
root page: HTTP 200, 7863 bytes    (GET /)
process stopped: True
```

### Stages C–D: not run
TensorFlow is installed only if the LSTM gate passes (PLANNING §9.5).

### D35 — `exchange_calendars` (installed 2026-11-10 with explicit approval): PASS
- **Install:**
  - Command: `.\.venv\Scripts\python.exe -m pip install "exchange_calendars==4.13.2"`.
  - Output: `Successfully installed exchange_calendars-4.13.2 korean_lunar_calendar-0.4.0 pyluach-2.3.0 toolz-1.2.0`.
  - `pip freeze` before and after differs **only** by these 4 additions, so pandas 3.1.1, numpy and everything else are unchanged.
- **Pinned:** `requirements.txt` (`exchange_calendars==4.13.2`) and `requirements-lock.txt`.
- **Compatibility smoke test (pandas 3.1.1):**
  - `get_calendar("XBOM", start="2014-01-01", end="2026-12-31")` works: tz `Asia/Kolkata`, 3,161 sessions in 2014-01-01..2026-11-09.
  - Known weekends and holidays are closed.
  - One warning is raised inside the library: `Pandas4Warning: Series.values returning an ndarray that drops timezone information for DatetimeTZDtype is deprecated`. It's a future deprecation and doesn't change the returned sessions. `atrp.data.calendar` suppresses it locally.
- **Library limitation found:** XBOM 4.13.2 contains **no special sessions** (Muhurat, Budget Saturdays, DR-drill Saturdays). These are handled by the documented reconciliation (`docs/data_sources.md` §3).
- **Tests:** `tests/unit/test_calendar.py`, 57 passed.

### D47 A3 — BigQuery client (installed 2026-11-11 with explicit approval, option a): PASS
- **Before:** `pip check` → "No broken requirements found."; `requirements-lock.txt` equal to `pip freeze` (93 packages). A pinned `pip install --dry-run` showed the exact set below.
- **Install:** `.\.venv\Scripts\python.exe -m pip install "google-cloud-bigquery==3.47.0" "google-auth-oauthlib==1.5.0" "python-dateutil==2.9.0.post0"`.
- **`pip freeze` diff (before → after, 93 → 111):** 18 added — cryptography 50.0.2, google-api-core 2.44.0, google-auth 2.62.2, google-auth-oauthlib 1.5.0, google-cloud-bigquery 3.47.0, google-cloud-core 2.8.0, google-crc32c 1.9.0, google-resumable-media 2.11.0, googleapis-common-protos 1.76.0, grpcio 1.85.1, grpcio-status 1.85.1, oauthlib 4.0.1, opentelemetry-api 1.45.2, proto-plus 1.29.0, pyasn1 0.6.5, pyasn1_modules 0.4.2, requests-oauthlib 2.0.0, six 1.17.0; 1 changed — **python-dateutil 4.0.0 → 2.9.0.post0** (google-cloud-bigquery 3.47.0 requires `python-dateutil<3`; approved downgrade). Nothing else changed (protobuf 7.36.2, pandas 3.1.1, matplotlib 3.11.2, pyarrow 26.0.1 unchanged). Keeping dateutil 4.0.0 would have forced google-cloud-bigquery 2.6.1 and protobuf 3.20.3.
- **After:** `pip check` → "No broken requirements found."; imports of `google.cloud.bigquery`, `google_auth_oauthlib.flow`, `google.oauth2.credentials` OK; pandas mixed-format date parsing OK. `.\.venv\Scripts\python.exe -m pytest -q` → **663 passed in 43.33s** (same count as before the install; 0 fix cycles).
- **Pinned:** `requirements.txt` (the three packages) and `requirements-lock.txt` (regenerated from `pip freeze`, 111 packages, 0 differences).
- **Not done:** no Google authentication, no BigQuery call.

## 4. Project package and tests

- `python -m pip install -e .` → `Successfully installed atrp-0.1.0` (src layout, D19).
- `python -m pytest` → **46 passed in 1.25s** (platform win32, Python 3.11.9, pytest 9.2.0). See PROJECT_STATUS.md.

## 5. How to recreate this environment

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest
```
(D39: the venv interpreter is called directly; no activation script, no execution-policy change.)
