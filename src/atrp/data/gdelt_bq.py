"""M1g / D47 (A4): GDELT GKG extraction through BigQuery — monthly, resumable, byte-capped, with provenance.

Design (PLANNING §0 D47; docs/data_sources.md §8):
- One query per calendar month of the headline window (``config/gdelt_bigquery.yaml``) on
  ``gdelt-bq.gdeltv2.gkg_partitioned``. Columns read: GKGRECORDID, DATE, SourceCommonName, DocumentIdentifier,
  Organizations, Locations, Extras — the same seven columns as the SQL prepared for the console check on 2026-11-11.
  No verified byte figure exists (D48): 0.33 TB / 4.1 GB are user-reported with unverified provenance, and
  0.29–0.39 TB / 3–5 GB are sample-file estimates; the first verified figure comes from this module's dry run
  (BigQuery bills scanned columns × partitions; WHERE clauses do not change the bytes).
- **D47 pilot gate** (:func:`pilot_gate_status`, :func:`execution_gate`): only ``pilot_month`` may be dry-run or
  executed until the gate state is 'authorised': pilot extracted and verified; a comparison report whose evidence
  hashes still match every input (pilot, reference, code, configuration) with verdict EXACT_MATCH or
  EXPLAINED_DIFFERENCES (every difference explained by the catalogue; D47); the student's hand-written approval
  record bound to that report's SHA-256 (accepting explained differences and authorising full extraction are
  separate fields); and ``full_extraction_authorised: true``. No verdict authorises anything by itself.
- **Execution permit:** login (:func:`load_user_credentials`) and every runner (:class:`EnforcingRunner`, e.g.
  :class:`GoogleBigQueryRunner`) need an :class:`ExecutionPermit` issued by :func:`authorise_execution` (which runs
  the gate) and still registered; the runner accepts only the exact SQL generated for the permitted months.
- **Raw-content pilot comparison:** the result also carries the raw ``Locations`` and ``Extras`` columns (already
  scanned: no extra billed bytes); the pilot derives title and India flag from them in Python, exactly as for the raw
  files. The SQL-derived ``page_title_raw`` / ``india`` serve the pre-filter and diagnostics only.
- Ingestion-time DAY partitions are padded by ``partition_padding_days`` on both sides; the exact ``DATE`` filter is
  kept, so months never overlap. ``_PARTITIONTIME`` is returned so the pilot can measure the real ingestion lag.
- A **recall-safe pre-filter** generated from ``config/news.yaml`` runs in BigQuery; the exact matching rules stay
  local (``news_entities.match_record``). Recall-safe means: every record the local matcher would match also passes
  the pre-filter (strong aliases anywhere; any alias when the record has an India location). The title is
  normalized in SQL the way ``gdelt.clean_title`` does locally (HTML entities, whitespace), and the word boundaries
  in SQL are looser than the local ones.
- Cost enforcement is in the runner (:class:`EnforcingRunner`), so every supported execution path gets it: a dry run
  (free) of the same SQL before execution; refusal if the estimate exceeds the per-query cap or would push the
  cumulative billed bytes (job log) past the cumulative cap; ``maximum_bytes_billed`` computed by the runner (a caller
  value can only lower it), so BigQuery itself enforces the limit.
- Append-only, fsync'd JSONL job log: a 'submitted' entry before submission and a 'completed' entry after; a
  submission without completion counts at its full ``maximum_bytes_billed`` (conservative after a crash).
- Output: one Parquet + one JSON manifest per month, each created exclusively (``.partial`` then rename; never
  overwritten). A month is done when its manifest exists and the Parquet SHA-256 matches. All months must share one
  pre-filter (same ``config/news.yaml`` aliases); a change is refused rather than mixed. No database schema change
  (D34 deferred).
- Translated records (A5) are kept in the raw extract and counted; they are excluded from the primary analysis later.

The ``google`` packages are imported lazily, only by :class:`GoogleBigQueryRunner` and :func:`load_user_credentials`,
so everything else (and every unit test) runs offline with a fake runner.
"""
from __future__ import annotations

import json
import os
import re
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import MappingProxyType

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from atrp.common.config import PROJECT_ROOT, file_sha256
from atrp.data.gdelt import location_countries, page_title, parse_organizations, record_language_stream
from atrp.data.news_entities import NewsConfig

BQ_SCOPES = ("https://www.googleapis.com/auth/bigquery",)
TITLE_START = date(2019, 9, 22)          # GDELT blog "GKG 2.0 Now Includes Page Titles" (docs/data_sources.md §8.2)
# page_title_raw and india are SQL-derived (used by the pre-filter and for diagnostics only); Locations and Extras are
# the raw columns (already scanned, so no extra billed bytes) from which the pilot derives title and India flag in
# Python, exactly as for the raw files.
OUTPUT_COLUMNS = ("GKGRECORDID", "DATE", "SourceCommonName", "DocumentIdentifier", "Organizations",
                  "page_title_raw", "india", "partition_time", "Locations", "Extras")
RAW_FIELDS = ("Organizations", "Locations", "Extras")     # raw GKG columns the local matcher's inputs come from
TEXT_EVIDENCE_SUFFIXES = {".py", ".yaml", ".yml", ".json", ".jsonl", ".csv", ".md", ".txt"}
SCANNED_COLUMNS = ("GKGRECORDID", "DATE", "SourceCommonName", "DocumentIdentifier", "Organizations", "Locations",
                   "Extras")
_ALIAS_OK = re.compile(r"^[a-z0-9 &'.\-]+$")
_MONTH = re.compile(r"^(\d{4})-(\d{2})$")


class GdeltBqError(RuntimeError):
    """Refusal or failure of the BigQuery extraction (never silently worked around)."""


# ---------------------------------------------------------------------------------------------------- settings

@dataclass(frozen=True)
class BqSettings:
    table: str
    window_start: date
    window_end: date                 # inclusive
    partition_padding_days: int
    per_query_max_bytes: int
    cumulative_max_bytes: int
    pilot_month: str
    full_extraction_authorised: bool
    output_dir: Path
    job_log: Path
    source_path: Path


_BQ_KEYS = {"table", "window_start", "window_end", "partition_padding_days", "per_query_max_bytes",
            "cumulative_max_bytes", "pilot_month", "full_extraction_authorised", "output_dir", "job_log"}


def _project_path(value: object, name: str, root: Path) -> Path:
    if not isinstance(value, str) or not value or Path(value).is_absolute() or ".." in Path(value).parts:
        raise GdeltBqError(f"{name}: must be a relative path inside the project, got {value!r}")
    return root / Path(value)


def load_bq_settings(path: Path | str | None = None, root: Path | None = None) -> BqSettings:
    """Load and strictly validate ``config/gdelt_bigquery.yaml``."""
    root = root or PROJECT_ROOT
    p = Path(path) if path else root / "config" / "gdelt_bigquery.yaml"
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise GdeltBqError(f"{p}: expected a mapping")
    if set(raw) != _BQ_KEYS:
        raise GdeltBqError(f"{p}: missing {sorted(_BQ_KEYS - set(raw))}, unknown {sorted(set(raw) - _BQ_KEYS)}")
    for k in ("window_start", "window_end"):
        if type(raw[k]) is not date:
            raise GdeltBqError(f"{p}: {k} must be a date (YYYY-MM-DD)")
    for k in ("partition_padding_days", "per_query_max_bytes", "cumulative_max_bytes"):
        if type(raw[k]) is not int or raw[k] < 0:
            raise GdeltBqError(f"{p}: {k} must be a non-negative integer")
    if type(raw["full_extraction_authorised"]) is not bool:
        raise GdeltBqError(f"{p}: full_extraction_authorised must be true or false")
    if not isinstance(raw["table"], str) or not re.fullmatch(r"[a-z0-9\-]+\.[A-Za-z0-9_]+\.[A-Za-z0-9_]+", raw["table"]):
        raise GdeltBqError(f"{p}: table must be project.dataset.table")
    s = BqSettings(raw["table"], raw["window_start"], raw["window_end"], raw["partition_padding_days"],
                   raw["per_query_max_bytes"], raw["cumulative_max_bytes"], str(raw["pilot_month"]),
                   raw["full_extraction_authorised"], _project_path(raw["output_dir"], "output_dir", root),
                   _project_path(raw["job_log"], "job_log", root), p)
    if s.window_start < TITLE_START:
        raise GdeltBqError(f"{p}: window_start {s.window_start} is before page titles exist ({TITLE_START})")
    if s.window_end < s.window_start:
        raise GdeltBqError(f"{p}: window_end before window_start")
    if s.partition_padding_days < 1:
        raise GdeltBqError(f"{p}: partition_padding_days must be >= 1 (ingestion-time partitions)")
    if not 0 < s.per_query_max_bytes <= s.cumulative_max_bytes:
        raise GdeltBqError(f"{p}: need 0 < per_query_max_bytes <= cumulative_max_bytes")
    if s.pilot_month not in {m.label for m in month_chunks(s.window_start, s.window_end)}:
        raise GdeltBqError(f"{p}: pilot_month {s.pilot_month} is not inside the window")
    return s


# ---------------------------------------------------------------------------------------------------- months

@dataclass(frozen=True)
class MonthChunk:
    label: str          # 'YYYY-MM'
    start: date         # inclusive (UTC day)
    end: date           # exclusive (UTC day)


def month_chunks(window_start: date, window_end: date) -> list[MonthChunk]:
    """Calendar-month chunks covering [window_start, window_end] exactly; first/last months may be partial."""
    out, cur, stop = [], window_start, window_end + timedelta(days=1)
    while cur < stop:
        nxt = date(cur.year + (cur.month == 12), cur.month % 12 + 1, 1)
        out.append(MonthChunk(f"{cur:%Y-%m}", cur, min(nxt, stop)))
        cur = nxt
    return out


def find_month(settings: BqSettings, label: str) -> MonthChunk:
    if not _MONTH.match(label or ""):
        raise GdeltBqError(f"month must be YYYY-MM, got {label!r}")
    for m in month_chunks(settings.window_start, settings.window_end):
        if m.label == label:
            return m
    raise GdeltBqError(f"month {label} is outside the window {settings.window_start}..{settings.window_end}")


# ---------------------------------------------------------------------------------------------------- pre-filter
# Patterns are written in RE2 syntax (BigQuery). Only constructs that Python `re` interprets identically are used,
# except `\x{HHHH}`, which `re2_to_python` rewrites; tests emulate the SQL with these exact strings.

def _ws_class() -> str:
    """RE2 character class of exactly the characters Python's str.split() treats as whitespace."""
    cps = [c for c in range(0x110000) if chr(c).isspace()]
    parts, i = [], 0
    while i < len(cps):
        j = i
        while j + 1 < len(cps) and cps[j + 1] == cps[j] + 1:
            j += 1
        a, b = cps[i], cps[j]
        parts.append(f"\\x{{{a:x}}}" if a == b else f"\\x{{{a:x}}}-\\x{{{b:x}}}")
        i = j + 1
    return "[" + "".join(parts) + "]"


WS_CLASS = _ws_class()
EXTRACT_TITLE_RE = r"(?s)<PAGE_TITLE>(.*?)</PAGE_TITLE>"
# Applied in order to LOWER(raw title), mirroring html.unescape + whitespace normalization (gdelt.clean_title):
TITLE_NORMALIZATION_STEPS: tuple[tuple[str, str], ...] = (
    (r"&(?:amp|#0*38|#x0*26);", "&"),
    (r"&(?:apos|#0*39|#x0*27);", "'"),
    (r"&#?[a-z0-9]+;", " "),          # any other entity -> a boundary character (looser than unescape)
    (WS_CLASS + "+", " "),
)


def _escape_alias(alias: str) -> str:
    if not _ALIAS_OK.match(alias):
        raise GdeltBqError(f"alias {alias!r} has characters the SQL pre-filter does not support")
    return alias.replace(".", r"\.")


def _alternation(aliases: list[str]) -> str:
    uniq = sorted(set(aliases), key=lambda a: (-len(a), a))
    return "|".join(_escape_alias(a) for a in uniq)


@dataclass(frozen=True)
class Prefilter:
    title_strong: str
    title_all: str
    org_strong: str
    org_all: str
    india_code: str

    def sha256(self) -> str:
        import hashlib
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode("utf-8")).hexdigest()


def build_prefilter(cfg: NewsConfig) -> Prefilter:
    """Pre-filter regexes from config/news.yaml: strong aliases anywhere; strong+weak with an India location."""
    strong = [a for s, _ in cfg.aliases.values() for a in s]
    weak = [a for _, w in cfg.aliases.values() for a in w]
    if not re.fullmatch(r"[A-Z]{2}", cfg.india_code):
        raise GdeltBqError(f"india_location_country_code must be two capital letters, got {cfg.india_code!r}")

    def title(alts: str) -> str:
        return rf"(?:^|[^a-z0-9&])(?:{alts})(?:[^a-z0-9&]|$)"

    def org(alts: str) -> str:
        return rf"(?:^|;){WS_CLASS}*(?:{alts}){WS_CLASS}*(?:;|$)"

    return Prefilter(title(_alternation(strong)), title(_alternation(strong + weak)),
                     org(_alternation(strong)), org(_alternation(strong + weak)), cfg.india_code)


def re2_to_python(pattern: str) -> str:
    r"""Rewrite RE2 ``\x{HHHH}`` escapes as Python ``\UHHHHHHHH`` (the only syntax difference used here)."""
    return re.sub(r"\\x\{([0-9a-fA-F]+)\}", lambda m: f"\\U{int(m.group(1), 16):08x}", pattern)


class PythonPrefilter:
    """Python emulation of the SQL pre-filter, built from the same pattern strings (tests and pilot diagnostics)."""

    def __init__(self, pf: Prefilter):
        self._steps = [(re.compile(re2_to_python(p)), r) for p, r in TITLE_NORMALIZATION_STEPS]
        self._extract = re.compile(re2_to_python(EXTRACT_TITLE_RE))
        self._ts, self._ta = re.compile(re2_to_python(pf.title_strong)), re.compile(re2_to_python(pf.title_all))
        self._os, self._oa = re.compile(re2_to_python(pf.org_strong)), re.compile(re2_to_python(pf.org_all))
        self.india_code = pf.india_code

    def extract_title(self, extras: str | None) -> str | None:
        m = self._extract.search(extras or "")
        return m.group(1) if m else None

    def normalize_title(self, raw_title: str | None) -> str:
        t = (raw_title or "").lower()
        for rx, rep in self._steps:
            t = rx.sub(rep, t)
        return t

    def passes(self, raw_title: str | None, organizations: str | None, india: bool) -> bool:
        t, o = self.normalize_title(raw_title), (organizations or "").lower()
        if self._ts.search(t) or self._os.search(o):
            return True
        return bool(india and (self._ta.search(t) or self._oa.search(o)))


def _sql_str(pattern: str) -> str:
    if '"' in pattern or "\n" in pattern:
        raise GdeltBqError("pattern cannot be embedded in a raw SQL string")
    return f'r"{pattern}"'


def build_sql(settings: BqSettings, month: MonthChunk, pf: Prefilter) -> str:
    """The exact SQL text for one month (deterministic; its SHA-256 goes into the manifest)."""
    pad = timedelta(days=settings.partition_padding_days)
    p_lo, p_hi = month.start - pad, month.end + pad
    d_lo, d_hi = f"{month.start:%Y%m%d}000000", f"{month.end:%Y%m%d}000000"
    norm = "LOWER(IFNULL(page_title_raw, ''))"
    for pat, rep in TITLE_NORMALIZATION_STEPS:
        norm = f"REGEXP_REPLACE({norm}, {_sql_str(pat)}, {_sql_str(rep)})"
    return f"""-- atrp D47 GDELT extraction, month {month.label} (generated by atrp.data.gdelt_bq.build_sql)
WITH base AS (
  SELECT
    GKGRECORDID, DATE, SourceCommonName, DocumentIdentifier, Organizations, Locations, Extras,
    REGEXP_EXTRACT(Extras, {_sql_str(EXTRACT_TITLE_RE)}) AS page_title_raw,
    EXISTS(SELECT 1 FROM UNNEST(SPLIT(Locations, ';')) AS b
           WHERE SPLIT(b, '#')[SAFE_OFFSET(2)] = '{pf.india_code}') AS india,
    _PARTITIONTIME AS partition_time
  FROM `{settings.table}`
  WHERE _PARTITIONTIME >= TIMESTAMP('{p_lo:%Y-%m-%d} 00:00:00+00')
    AND _PARTITIONTIME <  TIMESTAMP('{p_hi:%Y-%m-%d} 00:00:00+00')
    AND DATE >= {d_lo} AND DATE < {d_hi}
),
norm AS (
  SELECT *, {norm} AS title_norm, LOWER(IFNULL(Organizations, '')) AS orgs_lower
  FROM base
)
SELECT {", ".join(OUTPUT_COLUMNS)}
FROM norm
WHERE REGEXP_CONTAINS(title_norm, {_sql_str(pf.title_strong)})
   OR REGEXP_CONTAINS(orgs_lower, {_sql_str(pf.org_strong)})
   OR (india AND (REGEXP_CONTAINS(title_norm, {_sql_str(pf.title_all)})
                  OR REGEXP_CONTAINS(orgs_lower, {_sql_str(pf.org_all)})))
ORDER BY DATE, GKGRECORDID
"""


def sha256_text(s: str) -> str:
    import hashlib
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------------------------------- runner

@dataclass(frozen=True)
class JobInfo:
    job_id: str
    location: str | None
    state: str
    bytes_processed: int | None
    bytes_billed: int | None
    cache_hit: bool | None
    created: str | None
    ended: str | None
    error: str | None


def _iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).isoformat() if dt else None


class EnforcingRunner:
    """The single execution boundary. Every supported runner subclasses this and implements only the raw calls
    (``_raw_dry_run``, ``_raw_execute``, ``_raw_fetch``); the policy lives here and cannot be bypassed through the
    public methods:

    - an issued :class:`ExecutionPermit` (registry-checked) is required at construction, before any client exists;
    - only SQL whose SHA-256 is in the permit is accepted (the exact SQL generated for the gate-approved months);
    - ``execute`` needs a dry run of the same SQL in this runner, refuses above the per-query cap or past the
      cumulative cap (from the job log), computes ``maximum_bytes_billed`` itself (a caller value can only lower it),
      appends an fsync'd 'submitted' entry to the job log BEFORE submission and a 'completed' entry after it; a
      submission without a completion counts at its full ``maximum_bytes_billed`` (conservative after a crash);
    - reading the cumulative total and writing the 'submitted' reservation happen under a cross-process lock
      (:class:`_BudgetLock`), so concurrent extraction processes cannot both spend the same remaining budget.
    """

    def __init__(self, permit: ExecutionPermit):
        self._permit = _require_permit(permit)
        self._estimates: dict[str, int] = {}
        self.last_maximum_bytes_billed: int | None = None
        self.budget_lock_timeout_s = BUDGET_LOCK_TIMEOUT_S

    @property
    def permit(self) -> ExecutionPermit:
        return _require_permit(self._permit)

    def _month_of(self, sql: str) -> tuple[str, str]:
        sha = sha256_text(sql)
        label = self.permit.sql_months.get(sha)
        if label is None:
            raise GdeltBqError(f"REFUSED: SQL not covered by the execution permit (months {self.permit.months})")
        return sha, label

    def dry_run(self, sql: str) -> int:
        sha, _ = self._month_of(sql)
        est = int(self._raw_dry_run(sql))
        if est < 0:
            raise GdeltBqError("dry run returned a negative byte count")
        self._estimates[sha] = est
        return est

    def execute(self, sql: str, maximum_bytes_billed: int | None = None) -> JobInfo:
        sha, label = self._month_of(sql)
        s = self.permit.settings
        est = self._estimates.pop(sha, None)
        if est is None:
            raise GdeltBqError(f"REFUSED: {label}: execute needs a dry run of the same SQL in this runner first")
        if est > s.per_query_max_bytes:
            raise GdeltBqError(f"{label}: dry run {est:,} bytes > per-query cap {s.per_query_max_bytes:,}")
        if maximum_bytes_billed is not None and int(maximum_bytes_billed) <= 0:
            raise GdeltBqError("maximum_bytes_billed must be positive")
        # Budget check and reservation are atomic across processes: the 'submitted' entry (counted at its full cap
        # until completion) is written before the lock is released, so a concurrent run always sees it.
        with _BudgetLock(s.job_log, self.budget_lock_timeout_s):
            spent = cumulative_billed(read_job_log(s.job_log))
            if spent + est > s.cumulative_max_bytes:
                raise GdeltBqError(f"{label}: cumulative {spent:,} + {est:,} bytes > cap {s.cumulative_max_bytes:,}")
            cap = min(s.per_query_max_bytes, s.cumulative_max_bytes - spent)
            if maximum_bytes_billed is not None:
                cap = min(cap, int(maximum_bytes_billed))
            submit_id = f"{label}:{sha[:16]}:{datetime.now(timezone.utc).isoformat()}:{os.getpid()}"
            append_job_log(s.job_log, {"event": "submitted", "submit_id": submit_id, "month": label,
                                       "sql_sha256": sha, "dry_run_bytes": est, "maximum_bytes_billed": cap,
                                       "logged_at": datetime.now(timezone.utc).isoformat()})
        self.last_maximum_bytes_billed = cap
        try:
            job = self._raw_execute(sql, cap)
        except Exception as exc:
            raise GdeltBqError(f"{label}: submission failed ({type(exc).__name__}: {exc}); counted at its full "
                               f"maximum_bytes_billed in the job log") from exc
        append_job_log(s.job_log, {"event": "completed", "submit_id": submit_id, "month": label, "sql_sha256": sha,
                                   "dry_run_bytes": est, "maximum_bytes_billed": cap,
                                   "logged_at": datetime.now(timezone.utc).isoformat(), **asdict(job)})
        return job

    def fetch(self, job: JobInfo) -> pa.Table:
        _require_permit(self._permit)
        return self._raw_fetch(job)

    def _raw_dry_run(self, sql: str) -> int:
        raise NotImplementedError

    def _raw_execute(self, sql: str, maximum_bytes_billed: int) -> JobInfo:
        raise NotImplementedError

    def _raw_fetch(self, job: JobInfo) -> pa.Table:
        raise NotImplementedError


class GoogleBigQueryRunner(EnforcingRunner):
    """Real runner (google-cloud-bigquery); all policy is in :class:`EnforcingRunner`. The permit is checked before
    the Google library is imported or a client is created. Results are read through the REST API into Arrow
    (``create_bqstorage_client=False``: no BigQuery Storage dependency)."""

    def __init__(self, project: str, credentials: object, permit: ExecutionPermit):
        super().__init__(permit)
        from google.cloud import bigquery
        self._bq = bigquery
        self._client = bigquery.Client(project=project, credentials=credentials)
        self._jobs: dict[str, object] = {}

    def _raw_dry_run(self, sql: str) -> int:
        cfg = self._bq.QueryJobConfig(dry_run=True, use_query_cache=False)
        return int(self._client.query(sql, job_config=cfg).total_bytes_processed)

    def _raw_execute(self, sql: str, maximum_bytes_billed: int) -> JobInfo:
        cfg = self._bq.QueryJobConfig(maximum_bytes_billed=int(maximum_bytes_billed))
        job = self._client.query(sql, job_config=cfg)
        err = None
        try:
            job.result()
        except Exception as exc:          # recorded in the job log, then raised by the caller
            err = f"{type(exc).__name__}: {exc}"
        self._jobs[job.job_id] = job
        return JobInfo(job.job_id, job.location, str(job.state), job.total_bytes_processed, job.total_bytes_billed,
                       job.cache_hit, _iso(job.created), _iso(job.ended), err)

    def _raw_fetch(self, job: JobInfo) -> pa.Table:
        return self._jobs[job.job_id].result().to_arrow(create_bqstorage_client=False)


def default_token_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "atrp" / "gdelt_bq_token.json"


def _outside_project(p: Path, what: str) -> Path:
    rp = p.resolve()
    if rp == PROJECT_ROOT.resolve() or PROJECT_ROOT.resolve() in rp.parents:
        raise GdeltBqError(f"{what} must be outside the project folder (never committed): {p}")
    return rp


def load_user_credentials(client_secrets: Path, permit: ExecutionPermit, token_path: Path | None = None) -> object:
    """OAuth user credentials for BigQuery (google-auth-oauthlib installed-app flow; browser login once).

    Needs an :class:`ExecutionPermit` (checked before any Google import or login). Both the OAuth client file and the
    cached token must live outside the project folder.
    """
    _require_permit(permit)
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    token_path = _outside_project(token_path or default_token_path(), "token cache")
    client_secrets = _outside_project(Path(client_secrets), "OAuth client file")
    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), list(BQ_SCOPES))
        if creds.valid:
            return creds
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
    if creds is None or not creds.valid:
        if not client_secrets.exists():
            raise GdeltBqError(f"OAuth client file not found: {client_secrets}")
        creds = InstalledAppFlow.from_client_secrets_file(str(client_secrets), list(BQ_SCOPES)).run_local_server(port=0)
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds


# ---------------------------------------------------------------------------------------------------- job log

def read_job_log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise GdeltBqError(f"{path}: line {i} is not valid JSON ({exc}); the log is never repaired silently")
    return out


def _byte_count(e: dict, key: str, i: int, *, optional: bool = False) -> int | None:
    """A required (or optional) non-negative integer byte field of job-log entry ``i``; anything else is refused."""
    if key not in e or e[key] is None:
        if optional:
            return None
        raise GdeltBqError(f"job log entry {i}: '{key}' missing; the log is never repaired or guessed")
    v = e[key]
    if type(v) is not int or v < 0:
        raise GdeltBqError(f"job log entry {i}: '{key}' must be a non-negative integer, got {v!r}")
    return v


def cumulative_billed(entries: list[dict]) -> int:
    """Total bytes billed, conservatively, from a strictly validated job log (malformed entries are refused, so an
    invalid entry can never lower the total).

    - 'submitted' (needs submit_id, maximum_bytes_billed, dry_run_bytes): counts its full maximum_bytes_billed unless
      a matching 'completed' entry exists (crash or network failure → conservative).
    - 'completed' (needs submit_id matching an earlier 'submitted', dry_run_bytes; bytes_billed may be null): counts
      bytes_billed, or the dry-run estimate if BigQuery reported none.
    - no 'event' (earlier format; needs bytes_billed or dry_run_bytes): counts bytes_billed or the estimate.
    Unknown events, duplicate submit_ids, orphan completions and non-integer or negative byte values are refused.
    """
    submitted: dict[str, int] = {}
    completed: set[str] = set()
    tot = 0
    for i, e in enumerate(entries, 1):
        if not isinstance(e, dict):
            raise GdeltBqError(f"job log entry {i}: not an object")
        ev = e.get("event")
        if ev not in (None, "submitted", "completed"):
            raise GdeltBqError(f"job log entry {i}: unknown event {ev!r}")
        if ev is None:
            b = _byte_count(e, "bytes_billed", i, optional=True)
            tot += b if b is not None else _byte_count(e, "dry_run_bytes", i)
            continue
        sid = e.get("submit_id")
        if not isinstance(sid, str) or not sid:
            raise GdeltBqError(f"job log entry {i}: submit_id missing")
        if ev == "submitted":
            if sid in submitted:
                raise GdeltBqError(f"job log entry {i}: duplicate submit_id {sid!r}")
            _byte_count(e, "dry_run_bytes", i)
            submitted[sid] = _byte_count(e, "maximum_bytes_billed", i)
        else:
            if sid not in submitted or sid in completed:
                raise GdeltBqError(f"job log entry {i}: completion {sid!r} without a single earlier submission")
            completed.add(sid)
            est = _byte_count(e, "dry_run_bytes", i)
            b = _byte_count(e, "bytes_billed", i, optional=True)
            tot += b if b is not None else est
    tot += sum(cap for sid, cap in submitted.items() if sid not in completed)
    return tot


BUDGET_LOCK_TIMEOUT_S = 30.0


class _BudgetLock:
    """Cross-process exclusive lock (Windows byte-range lock via msvcrt; POSIX flock elsewhere) on
    ``<job_log>.lock``. Held only while the cumulative budget is read and the 'submitted' entry is written, so two
    processes can never both rely on the same total. The operating system releases it when the process exits or
    crashes; the lock file is never deleted and the job log is never touched by the lock handling."""

    def __init__(self, job_log: Path, timeout_s: float):
        self.path = job_log.with_name(job_log.name + ".lock")
        self.timeout_s = timeout_s
        self._fd: int | None = None

    def __enter__(self) -> "_BudgetLock":
        import time
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        deadline = time.monotonic() + self.timeout_s
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self._fd = fd
                return self
            except OSError:
                if time.monotonic() >= deadline:
                    os.close(fd)
                    raise GdeltBqError(f"REFUSED: budget lock {self.path.name} is held by another extraction process "
                                       f"(waited {self.timeout_s:.0f} s); nothing was submitted") from None
                time.sleep(0.1)

    def __exit__(self, *exc) -> None:
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def recorded_hash_matches(path: Path, recorded: str) -> bool:
    """True if ``path`` has the recorded SHA-256 byte-exact, or — for text evidence — after CRLF→LF normalisation
    (i.e. a file recorded with LF endings and since converted to CRLF by a Git checkout). Any content change fails."""
    return recorded in {file_sha256(path), evidence_sha256(path)}


def append_job_log(path: Path, entry: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


# ---------------------------------------------------------------------------------------------------- months on disk

def _manifest_glob(manifests_dir: Path, label: str) -> list[Path]:
    return sorted(manifests_dir.glob(f"gdelt_bq_{label}_*IST.json"))


def month_state(settings: BqSettings, manifests_dir: Path, label: str, prefilter_sha: str) -> dict | None:
    """The verified manifest of a done month, or None if not started. Raises on any inconsistent state."""
    partials = sorted(settings.output_dir.glob(f"gdelt_bq_{label}_*.partial")) + \
        sorted(manifests_dir.glob(f"gdelt_bq_{label}_*.partial"))
    if partials:
        raise GdeltBqError(f"{label}: interrupted write found ({[p.name for p in partials]}); inspect before resuming")
    mans = _manifest_glob(manifests_dir, label)
    files = sorted(settings.output_dir.glob(f"gdelt_bq_{label}_*IST.parquet"))
    if len(mans) > 1:
        raise GdeltBqError(f"{label}: {len(mans)} manifests; expected at most one")
    if not mans:
        if files:
            raise GdeltBqError(f"{label}: Parquet without manifest ({[f.name for f in files]}); inspect before resuming")
        return None
    man = json.loads(mans[0].read_text(encoding="utf-8"))
    f = PROJECT_ROOT / man["files"][0]["path"] if not Path(man["files"][0]["path"]).is_absolute() \
        else Path(man["files"][0]["path"])
    if not f.exists():
        raise GdeltBqError(f"{label}: manifest {mans[0].name} names a missing file {f}")
    if file_sha256(f) != man["files"][0]["sha256"]:
        raise GdeltBqError(f"{label}: SHA-256 mismatch for {f.name}")
    if man["filters"]["prefilter_sha256"] != prefilter_sha:
        raise GdeltBqError(f"{label}: extracted with a different pre-filter (config/news.yaml changed); "
                           "months cannot be mixed — decision needed")
    return man


# ---------------------------------------------------------------------------------------------------- D47 pilot gate
# D47 acceptance: the July 2020 pilot passes if its English-stream matches for 2020-07-15 equal the 828-record raw-file
# reference, OR every difference is explained. Explanations come only from EXPLANATION_CATALOGUE (evidence-based,
# deterministic, reviewed code); a difference no catalogue rule explains makes the pilot FAILED (D47: stop and return
# to the student). Neither verdict authorises anything: the student writes the approval record by hand (accepting
# explained differences and authorising full extraction are separate fields), and full_extraction_authorised must
# also be true. Hashes give content integrity of the local evidence; they are not signatures and do not stop someone
# from deliberately rewriting the whole local evidence chain.

PILOT_REFERENCE_RECORDS = 828      # D47: matched English-stream records on 2020-07-15 in the raw-file analysis
PILOT_DAY_UTC = "2020-07-15"
PILOT_REPORT_GLOB = "gdelt_bq_pilot_compare_*IST.json"   # written by scripts/gdelt_bq_pilot_compare.py
REFERENCE_MANIFEST = "gdelt_feasibility_20261111T123047IST.json"
FETCH_MANIFEST = "gdelt_feasibility_fetch_20261111T123038IST.json"
APPROVAL_FILE_NAME = "gdelt_bq_pilot_approval.yaml"       # next to config/gdelt_bigquery.yaml; written by hand only
COMPARISON_CODE = ("scripts/gdelt_bq_pilot_compare.py", "scripts/gdelt_bq_extract.py", "src/atrp/data/gdelt_bq.py",
                   "src/atrp/data/gdelt.py", "src/atrp/data/news_entities.py")
ENTITY_CONFIG = "config/news.yaml"
VERDICT_EXACT, VERDICT_EXPLAINED, VERDICT_FAILED = "EXACT_MATCH", "EXPLAINED_DIFFERENCES", "FAILED"
EXPLANATION_CATALOGUE = {
    "C1_CONTENT_DIFFERS": "The BigQuery row and the raw-file row of this record differ in the fields the local matcher "
                          "reads (listed), and the matcher result differs accordingly.",
}
_APPROVAL_KEYS = {"report_dataset_id", "report_sha256", "report_verdict", "accept_explained_differences",
                  "authorise_full_extraction", "approved_by", "approved_on", "note"}
_EVIDENCE_KEYS = ("pilot_manifest", "pilot_files", "reference_manifest", "reference_files", "raw_fetch_manifest",
                  "comparison_code", "entity_config", "bq_config_fingerprint")


def _resolve(root: Path, path: str) -> Path:
    return Path(path) if Path(path).is_absolute() else root / path


def evidence_sha256(p: Path) -> str:
    """SHA-256 for evidence: text files (by suffix) with CRLF normalised to LF, so a Git checkout's line-ending
    conversion does not change the hash; every other file (Parquet etc.) byte-exact."""
    if p.suffix.lower() in TEXT_EVIDENCE_SUFFIXES:
        import hashlib
        return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    return file_sha256(p)


def _hashed(root: Path, path: str) -> dict:
    p = _resolve(root, path)
    if not p.exists():
        raise GdeltBqError(f"evidence file missing: {path}")
    return {"path": path, "sha256": evidence_sha256(p)}


def bq_config_fingerprint(settings: BqSettings) -> str:
    """SHA-256 of the parsed extraction config without ``full_extraction_authorised`` (so the authorisation switch can
    be set after review without invalidating the evidence, while every other setting stays bound)."""
    raw = yaml.safe_load(settings.source_path.read_text(encoding="utf-8"))
    raw.pop("full_extraction_authorised", None)
    return sha256_text(json.dumps(raw, sort_keys=True, default=str))


def git_provenance(root: Path, paths: tuple[str, ...]) -> dict:
    """HEAD commit and per-file working-tree status ('clean' / 'modified' / 'untracked' / 'unknown'). Recorded for
    information; integrity is checked on the content hashes, never on this."""
    import subprocess

    def git(*args: str) -> str | None:
        try:
            r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            return None
        return r.stdout if r.returncode == 0 else None

    head = git("rev-parse", "HEAD")
    files = {}
    for p in paths:
        st = git("status", "--porcelain", "--", p)
        files[p] = "unknown" if st is None or head is None else (
            "clean" if not st.strip() else "untracked" if st.startswith("??") else "modified")
    return {"commit": head.strip() if head else None, "files": files}


def build_pilot_evidence(settings: BqSettings, manifests_dir: Path, pilot_dataset_id: str,
                         root: Path | None = None) -> dict:
    """Content hashes of every input the pilot comparison depends on (recomputed by the gate)."""
    root = root or PROJECT_ROOT
    pman_path = manifests_dir / f"{pilot_dataset_id}.json"
    if not pman_path.exists():
        raise GdeltBqError(f"evidence: pilot manifest {pman_path.name} missing")
    pman = json.loads(pman_path.read_text(encoding="utf-8"))
    ref_path, fetch_path = manifests_dir / REFERENCE_MANIFEST, manifests_dir / FETCH_MANIFEST
    if not ref_path.exists() or not fetch_path.exists():
        raise GdeltBqError("evidence: reference or raw-file fetch manifest missing")
    ref = json.loads(ref_path.read_text(encoding="utf-8"))
    return {
        "pilot_manifest": {"dataset_id": pilot_dataset_id, "path": pman_path.name,
                           "sha256": evidence_sha256(pman_path)},
        "pilot_files": [_hashed(root, f["path"]) for f in pman["files"]],
        "reference_manifest": {"path": ref_path.name, "sha256": evidence_sha256(ref_path)},
        "reference_files": [_hashed(root, o["path"]) for o in ref["outputs"] if o["path"].endswith(".parquet")],
        "raw_fetch_manifest": {"path": fetch_path.name, "sha256": evidence_sha256(fetch_path)},
        "comparison_code": [_hashed(root, p) for p in COMPARISON_CODE],
        "entity_config": _hashed(root, ENTITY_CONFIG),
        "bq_config_fingerprint": bq_config_fingerprint(settings),
    }


def matcher_inputs(raw: dict, india_code: str) -> dict:
    """The local matcher's inputs derived in Python from the raw GKG columns — identical code for BigQuery rows and
    raw-file rows (never the SQL-derived page_title_raw / india)."""
    return {"title": page_title(raw.get("Extras") or ""),
            "organizations": list(parse_organizations(raw.get("Organizations"))),
            "india": india_code in location_countries(raw.get("Locations") or "")}


def raw_fields_equivalent(eq: dict | None) -> bool:
    """True only if, for every record matched on both sides, all RAW_FIELDS were byte-identical between the BigQuery
    row and the raw-file row — evidence that the BigQuery columns hold the same raw fields as the files."""
    if not isinstance(eq, dict) or not isinstance(eq.get("checked"), int) or eq["checked"] <= 0:
        return False
    ident = eq.get("identical") or {}
    return set(ident) == set(RAW_FIELDS) and all(ident[k] == eq["checked"] for k in RAW_FIELDS)


def explain_difference(d: dict, raw_equivalence: dict | None, india_code: str) -> dict | None:
    """Catalogue explanation for one difference, or None (unexplained). C1 applies only when the column equivalence
    holds, the record is present on both sides with all raw fields recorded, the stored matcher inputs equal those
    re-derived from the raw fields, at least one input differs, and the matcher result differs."""
    if not (raw_fields_equivalent(raw_equivalence) and d.get("in_pilot_extract") and d.get("in_raw")):
        return None
    if d.get("pilot_occurrences", 1) != 1 or d.get("raw_occurrences", 1) != 1:
        return None                                    # a duplicated record id is never explained (strict rule)
    b, f = d.get("bq_fields"), d.get("file_fields")
    if not (isinstance(b, dict) and isinstance(f, dict) and set(b) == set(f) == set(RAW_FIELDS)):
        return None
    db, df = matcher_inputs(b, india_code), matcher_inputs(f, india_code)
    if db != {k: d.get(f"pilot_{k}") for k in db} or df != {k: d.get(f"raw_{k}") for k in df}:
        return None
    fields = [k for k in db if db[k] != df[k]]
    if not fields or d.get("pilot_local_match") == d.get("raw_local_match"):
        return None
    raw_diff = [k for k in RAW_FIELDS if b[k] != f[k]]
    return {"code": "C1_CONTENT_DIFFERS", "raw_fields": raw_diff, "fields": fields,
            "text": f"{EXPLANATION_CATALOGUE['C1_CONTENT_DIFFERS']} Raw fields differing: {', '.join(raw_diff)}; "
                    f"matcher inputs differing: {', '.join(fields)}; matcher pilot {d.get('pilot_local_match')} vs "
                    f"raw {d.get('raw_local_match')}."}


def pilot_duplicates(pilot_occurrences: dict[str, list[dict]], reference_ids: set[str],
                     raw_occurrences: dict[str, int] | None = None) -> dict:
    """Duplicate record ids of the pilot comparison (strict rule, approved 2026-11-14).

    ``pilot_occurrences``: every pilot row on the reference day, grouped by GKGRECORDID (all language streams), each
    occurrence with its own evidence (``bq_fields``, matcher inputs, ``pilot_local_match``). ``raw_occurrences``:
    number of raw-file rows per record id compared. Only ids occurring more than once are listed. Blocking (the
    verdict is then FAILED): a pilot duplicate that is in the reference or matched in any of its English-stream copies
    (the copies that take part in the English comparison), and any raw duplicate among the compared ids. Pilot
    duplicates that match nothing, or match only in translated / unknown-form copies outside the English comparison,
    and are not in the reference, are diagnostics only. This rule applies to the D47 pilot comparison only; it decides nothing about duplicates in
    coverage or sentiment calculations."""
    pilot = {rid: {"count": len(occ), "in_reference": rid in reference_ids, "occurrences": list(occ)}
             for rid, occ in sorted(pilot_occurrences.items()) if len(occ) > 1}
    raw = {rid: {"count": int(n), "in_reference": rid in reference_ids}
           for rid, n in sorted((raw_occurrences or {}).items()) if n > 1}
    dups = {"pilot": pilot, "raw": raw}
    return {**dups, "blocking": blocking_duplicates(dups)}


def blocking_duplicates(duplicates: dict) -> list[str]:
    """Blocking duplicate ids, recomputed from the stored occurrences (never from a stored list). Raises on a
    malformed duplicates section."""
    if not isinstance(duplicates, dict) or not isinstance(duplicates.get("pilot"), dict) \
            or not isinstance(duplicates.get("raw"), dict):
        raise GdeltBqError("duplicates section missing or malformed")
    out = set()
    for rid, e in duplicates["pilot"].items():
        occ = e.get("occurrences") if isinstance(e, dict) else None
        if not isinstance(occ, list) or len(occ) < 2 or e.get("count") != len(occ) \
                or not isinstance(e.get("in_reference"), bool) \
                or not all(isinstance(o, dict) and isinstance(o.get("stream"), str) for o in occ):
            raise GdeltBqError(f"duplicates: malformed pilot entry {rid!r}")
        # Only English-stream copies take part in the D47 comparison; a matched translated / unknown-form copy is
        # outside it and stays diagnostic (approved 2026-11-14).
        if e["in_reference"] or any(o["stream"] == "english" and o.get("pilot_local_match") for o in occ):
            out.add(rid)
    for rid, e in duplicates["raw"].items():
        if not isinstance(e, dict) or not isinstance(e.get("count"), int) or e["count"] < 2:
            raise GdeltBqError(f"duplicates: malformed raw entry {rid!r}")
        out.add(rid)
    return sorted(out)


def pilot_verdict(comparison: dict, differences: list[dict], raw_equivalence: dict | None, india_code: str,
                  duplicates: dict | None = None) -> str:
    """EXACT_MATCH, EXPLAINED_DIFFERENCES (every difference explained by the catalogue) or FAILED. A blocking
    duplicate record id (:func:`pilot_duplicates`) or a malformed duplicates section is always FAILED."""
    c = comparison
    if c.get("reference") != PILOT_REFERENCE_RECORDS:
        return VERDICT_FAILED
    if duplicates is not None:
        try:
            if blocking_duplicates(duplicates):
                return VERDICT_FAILED
        except GdeltBqError:
            return VERDICT_FAILED
    if c.get("equal") is True and c.get("pilot") == c.get("both") == PILOT_REFERENCE_RECORDS and not differences:
        return VERDICT_EXACT
    n = len(c.get("only_pilot", [])) + len(c.get("only_reference", []))
    ids = sorted(d.get("record_id") for d in differences)
    if (c.get("equal") is False and n > 0 and len(differences) == n
            and ids == sorted(c.get("only_pilot", []) + c.get("only_reference", []))
            and all(d.get("explanation") is not None
                    and d["explanation"] == explain_difference(d, raw_equivalence, india_code)
                    for d in differences)):
        return VERDICT_EXPLAINED
    return VERDICT_FAILED


def assemble_pilot_report(settings: BqSettings, manifests_dir: Path, pilot_dataset_id: str, comparison: dict,
                          differences: list[dict], raw_equivalence: dict, india_code: str, details: dict, stamp: str,
                          created_at: str, root: Path | None = None, *, duplicates: dict) -> dict:
    """The pilot-comparison report: verdict, every difference with its explanation (or none), the raw-column
    equivalence evidence, every duplicate record id with all its occurrences, and evidence hashes of every input."""
    root = root or PROJECT_ROOT
    diffs = [{**d, "explanation": explain_difference(d, raw_equivalence, india_code)} for d in differences]
    verdict = pilot_verdict(comparison, diffs, raw_equivalence, india_code, duplicates)
    return {"dataset_id": f"gdelt_bq_pilot_compare_{stamp}IST", "decision": "D47 pilot gate", "verdict": verdict,
            "day_utc": PILOT_DAY_UTC, "pilot_manifest": pilot_dataset_id, "reference_manifest": REFERENCE_MANIFEST,
            "reference_expected": PILOT_REFERENCE_RECORDS, "india_code": india_code, "comparison": comparison,
            "raw_field_equivalence": raw_equivalence, "differences": diffs,
            "unexplained": sum(d["explanation"] is None for d in diffs), "duplicates": duplicates,
            "details": details,
            "evidence": build_pilot_evidence(settings, manifests_dir, pilot_dataset_id, root),
            "git": git_provenance(root, COMPARISON_CODE + (ENTITY_CONFIG,)),
            "note": "No verdict authorises anything. EXPLAINED_DIFFERENCES needs the student's acceptance and every "
                    "verdict needs the student's separate full-extraction authorisation (approval record, D47).",
            "created_at": created_at}


def write_pilot_report(report: dict, manifests_dir: Path) -> Path:
    """Write a report exclusively (never overwritten); returns its path. A leftover ``.partial`` report from an
    interrupted run is a controlled refusal: it is reported, never deleted or overwritten."""
    manifests_dir.mkdir(parents=True, exist_ok=True)
    partials = sorted(p.name for p in manifests_dir.glob("gdelt_bq_pilot_compare_*.partial"))
    if partials:
        raise GdeltBqError(f"interrupted pilot report write found in {manifests_dir}: {partials}. Inspect it; it is "
                           "never deleted or overwritten automatically (remove it by hand only with approval)")
    out = manifests_dir / f"{report['dataset_id']}.json"
    try:
        _exclusive_write(out, lambda fh: fh.write(json.dumps(report, indent=1).encode("utf-8")))
    except FileExistsError as exc:
        raise GdeltBqError(f"refusing to overwrite pilot report {out.name}") from exc
    return out


def latest_pilot_report(manifests_dir: Path, pilot_dataset_id: str) -> Path | None:
    """The most recent report file for this exact pilot extract (file names carry the IST stamp)."""
    hits = []
    for p in sorted(manifests_dir.glob(PILOT_REPORT_GLOB)):
        try:
            if json.loads(p.read_text(encoding="utf-8")).get("pilot_manifest") == pilot_dataset_id:
                hits.append(p)
        except json.JSONDecodeError:
            continue
    return hits[-1] if hits else None


def verify_pilot_report(settings: BqSettings, report: dict, manifests_dir: Path, pilot_dataset_id: str,
                        root: Path | None = None) -> None:
    """Recompute the evidence hashes and the verdict; raise on any mismatch, missing field or stale dataset."""
    if report.get("pilot_manifest") != pilot_dataset_id:
        raise GdeltBqError(f"report {report.get('dataset_id')} belongs to {report.get('pilot_manifest')}, "
                           f"not to the current pilot extract {pilot_dataset_id} (stale)")
    ev = report.get("evidence")
    if not isinstance(ev, dict) or set(ev) != set(_EVIDENCE_KEYS):
        raise GdeltBqError(f"report {report.get('dataset_id')}: evidence missing or incomplete")
    now = build_pilot_evidence(settings, manifests_dir, pilot_dataset_id, root)
    for k in _EVIDENCE_KEYS:
        if ev[k] != now[k]:
            raise GdeltBqError(f"report {report.get('dataset_id')}: evidence '{k}' no longer matches the files "
                               "(modified input, implementation or configuration)")
    if report.get("reference_expected") != PILOT_REFERENCE_RECORDS:
        raise GdeltBqError(f"report {report.get('dataset_id')}: reference_expected is not {PILOT_REFERENCE_RECORDS}")
    diffs = report.get("differences")
    if not isinstance(diffs, list) or not isinstance(report.get("comparison"), dict):
        raise GdeltBqError(f"report {report.get('dataset_id')}: comparison or differences missing")
    india_code = report.get("india_code")
    if not isinstance(india_code, str) or not re.fullmatch(r"[A-Z]{2}", india_code):
        raise GdeltBqError(f"report {report.get('dataset_id')}: india_code missing or invalid")
    dups = report.get("duplicates")
    try:
        blocking = blocking_duplicates(dups)
    except GdeltBqError as exc:
        raise GdeltBqError(f"report {report.get('dataset_id')}: {exc}") from None
    if dups.get("blocking") != blocking:
        raise GdeltBqError(f"report {report.get('dataset_id')}: blocking duplicates inconsistent with its own content")
    if (report.get("verdict") != pilot_verdict(report["comparison"], diffs, report.get("raw_field_equivalence"),
                                               india_code, dups)
            or report.get("unexplained") != sum(d.get("explanation") is None for d in diffs)):
        raise GdeltBqError(f"report {report.get('dataset_id')}: verdict or counts inconsistent with its own content")


def approval_path(settings: BqSettings) -> Path:
    return settings.source_path.parent / APPROVAL_FILE_NAME


def load_approval(settings: BqSettings) -> dict | None:
    """The student's hand-written approval record, strictly validated; None if absent."""
    p = approval_path(settings)
    if not p.exists():
        return None
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or set(raw) != _APPROVAL_KEYS:
        raise GdeltBqError(f"{p.name}: keys must be exactly {sorted(_APPROVAL_KEYS)}")
    for k in ("accept_explained_differences", "authorise_full_extraction"):
        if type(raw[k]) is not bool:
            raise GdeltBqError(f"{p.name}: {k} must be true or false")
    if not isinstance(raw["report_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", raw["report_sha256"]):
        raise GdeltBqError(f"{p.name}: report_sha256 must be 64 lower-case hex characters")
    if type(raw["approved_on"]) is not date:
        raise GdeltBqError(f"{p.name}: approved_on must be a date (YYYY-MM-DD)")
    if not isinstance(raw["approved_by"], str) or not raw["approved_by"].strip():
        raise GdeltBqError(f"{p.name}: approved_by must be filled in")
    if raw["report_verdict"] not in (VERDICT_EXACT, VERDICT_EXPLAINED):
        raise GdeltBqError(f"{p.name}: report_verdict must be {VERDICT_EXACT} or {VERDICT_EXPLAINED}")
    return raw


def pilot_gate_status(settings: BqSettings, manifests_dir: Path, prefilter_sha: str,
                      root: Path | None = None) -> dict:
    """Current D47 state. Only state 'authorised' lets a non-pilot month through. Other states:
    pilot_not_extracted, no_report, report_invalid, failed, exact_match_pending_review,
    explained_differences_pending_review, approval_invalid, exact_match_reviewed_not_authorised,
    explained_differences_accepted_not_authorised, authorisation_incomplete."""
    root = root or PROJECT_ROOT
    out = {"state": None, "detail": "", "report": None, "report_sha256": None, "verdict": None}
    pilot = month_state(settings, manifests_dir, settings.pilot_month, prefilter_sha)
    if pilot is None:
        return {**out, "state": "pilot_not_extracted", "detail": f"pilot month {settings.pilot_month} not extracted"}
    try:
        approval = load_approval(settings)
    except GdeltBqError as exc:
        return {**out, "state": "approval_invalid", "detail": str(exc)}
    if approval is not None:
        rpath = manifests_dir / f"{approval['report_dataset_id']}.json"
        if not rpath.exists():
            return {**out, "state": "approval_invalid",
                    "detail": f"approval names report {approval['report_dataset_id']}, which does not exist"}
    else:
        rpath = latest_pilot_report(manifests_dir, pilot["dataset_id"])
        if rpath is None:
            return {**out, "state": "no_report", "detail": f"no comparison report for {pilot['dataset_id']}"}
    rsha = evidence_sha256(rpath)
    report = json.loads(rpath.read_text(encoding="utf-8"))
    out = {**out, "report": report.get("dataset_id"), "report_sha256": rsha, "verdict": report.get("verdict")}
    try:
        verify_pilot_report(settings, report, manifests_dir, pilot["dataset_id"], root)
    except GdeltBqError as exc:
        state = "approval_invalid" if approval is not None and report.get("pilot_manifest") != pilot["dataset_id"] \
            else "report_invalid"
        return {**out, "state": state, "detail": str(exc)}
    verdict = report["verdict"]
    if verdict == VERDICT_FAILED:
        return {**out, "state": "failed", "detail": f"{report['unexplained']} unexplained difference(s), "
                                                    f"{len(report['duplicates']['blocking'])} blocking duplicate "
                                                    "record id(s); D47: stop and return to the student"}
    if approval is None:
        state = "exact_match_pending_review" if verdict == VERDICT_EXACT else "explained_differences_pending_review"
        return {**out, "state": state, "detail": "no approval record; the student reviews the report"}
    if approval["report_sha256"] != rsha:
        return {**out, "state": "approval_invalid", "detail": "approval report_sha256 does not match the report file"}
    if approval["report_verdict"] != verdict:
        return {**out, "state": "approval_invalid", "detail": "approval report_verdict does not match the report"}
    if verdict == VERDICT_EXACT and approval["accept_explained_differences"]:
        return {**out, "state": "approval_invalid",
                "detail": "accept_explained_differences must be false for an exact match"}
    if verdict == VERDICT_EXPLAINED and not approval["accept_explained_differences"]:
        return {**out, "state": "explained_differences_pending_review",
                "detail": "explained differences not accepted in the approval record"}
    if not approval["authorise_full_extraction"]:
        state = "exact_match_reviewed_not_authorised" if verdict == VERDICT_EXACT \
            else "explained_differences_accepted_not_authorised"
        return {**out, "state": state, "detail": "authorise_full_extraction is false"}
    if not settings.full_extraction_authorised:
        return {**out, "state": "authorisation_incomplete",
                "detail": "approval authorises full extraction but full_extraction_authorised is false in the config"}
    return {**out, "state": "authorised", "detail": "pilot reviewed and full extraction authorised by the student"}


def execution_gate(settings: BqSettings, label: str, manifests_dir: Path, prefilter_sha: str,
                   root: Path | None = None) -> None:
    """D47 gate, checked before any login or BigQuery call (dry run or query). The pilot month is always allowed;
    any other month needs :func:`pilot_gate_status` = 'authorised'. Raises :class:`GdeltBqError` on refusal."""
    if label == settings.pilot_month:
        return
    st = pilot_gate_status(settings, manifests_dir, prefilter_sha, root)
    if st["state"] != "authorised":
        raise GdeltBqError(f"REFUSED: {label} is not the pilot month; D47 gate state '{st['state']}': {st['detail']}")


# ---------------------------------------------------------------------------------------------------- execution permit
# Every supported route to Google (login and the query runner) needs an ExecutionPermit. A permit is valid only if it
# is the very object authorise_execution issued (identity check against an internal registry) AND its content still
# equals the fingerprint recorded at issue: copies (dataclasses.replace, copy.copy), newly constructed permits and
# permits altered after issue are rejected. The runner accepts only the exact SQL generated for the permitted months
# and enforces the byte caps and job log itself (EnforcingRunner).
# Boundary: this governs this project's supported code paths. It is not a defence against arbitrary code running in the
# same Python process (which can reach any module internals) or against using the Google SDK outside the project.

_ISSUED_PERMITS: dict[int, tuple[object, str]] = {}      # id -> (permit, content fingerprint); kept alive, never freed


@dataclass(frozen=True, eq=False)
class ExecutionPermit:
    months: tuple[str, ...]
    sql_months: MappingProxyType            # SQL SHA-256 -> month label
    settings: BqSettings


def _permit_fingerprint(p: ExecutionPermit) -> str:
    return sha256_text(json.dumps({"months": list(p.months), "sql_months": dict(sorted(p.sql_months.items())),
                                   "settings": asdict(p.settings)}, sort_keys=True, default=str))


def authorise_execution(settings: BqSettings, months: list[MonthChunk], news_cfg: NewsConfig, manifests_dir: Path,
                        root: Path | None = None) -> ExecutionPermit:
    """Run the D47 gate for every month and issue a registered permit bound to their exact SQL and to these settings
    (caps, job log). Raises on refusal; nothing is issued then."""
    if not months:
        raise GdeltBqError("no months requested")
    pf = build_prefilter(news_cfg)
    if any(m.label != settings.pilot_month for m in months):
        execution_gate(settings, next(m.label for m in months if m.label != settings.pilot_month), manifests_dir,
                       pf.sha256(), root)
    permit = ExecutionPermit(tuple(m.label for m in months),
                             MappingProxyType({sha256_text(build_sql(settings, m, pf)): m.label for m in months}),
                             settings)
    _ISSUED_PERMITS[id(permit)] = (permit, _permit_fingerprint(permit))
    return permit


def _require_permit(permit: object) -> ExecutionPermit:
    entry = _ISSUED_PERMITS.get(id(permit))
    if not isinstance(permit, ExecutionPermit) or entry is None or entry[0] is not permit:
        raise GdeltBqError("REFUSED: no valid ExecutionPermit (only permits issued by authorise_execution are "
                           "accepted; D47 gate)")
    if _permit_fingerprint(permit) != entry[1]:
        raise GdeltBqError("REFUSED: ExecutionPermit was altered after it was issued")
    return permit


# ---------------------------------------------------------------------------------------------------- extraction

EXPECTED_TYPES = {"GKGRECORDID": pa.string(), "DATE": pa.int64(), "SourceCommonName": pa.string(),
                  "DocumentIdentifier": pa.string(), "Organizations": pa.string(), "page_title_raw": pa.string(),
                  "india": pa.bool_(), "Locations": pa.string(), "Extras": pa.string()}


def validate_result(table: pa.Table, month: MonthChunk) -> None:
    """Exact columns and types; every DATE inside the month; no NULL ids or dates."""
    if tuple(table.column_names) != OUTPUT_COLUMNS:
        raise GdeltBqError(f"{month.label}: result columns {table.column_names} != {list(OUTPUT_COLUMNS)}")
    for c, t in EXPECTED_TYPES.items():
        if not table.schema.field(c).type.equals(t):
            raise GdeltBqError(f"{month.label}: column {c} has type {table.schema.field(c).type}, expected {t}")
    if not pa.types.is_timestamp(table.schema.field("partition_time").type):
        raise GdeltBqError(f"{month.label}: partition_time is not a timestamp")
    for c in ("GKGRECORDID", "DATE", "india"):
        if table.column(c).null_count:
            raise GdeltBqError(f"{month.label}: {table.column(c).null_count} NULL values in {c}")
    lo, hi = int(f"{month.start:%Y%m%d}000000"), int(f"{month.end:%Y%m%d}000000")
    d = table.column("DATE").to_pylist()
    bad = [x for x in d if not lo <= x < hi]
    if bad:
        raise GdeltBqError(f"{month.label}: {len(bad)} rows with DATE outside [{lo}, {hi}), e.g. {bad[:3]}")


def _gkg_day(x: int) -> date:
    s = str(x)
    return date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def result_stats(table: pa.Table) -> dict:
    """Counts recorded in the manifest (nothing is dropped)."""
    ids = table.column("GKGRECORDID").to_pylist()
    streams = Counter(record_language_stream(i) for i in ids)
    titles = table.column("page_title_raw").to_pylist()
    lags = Counter()
    for d, pt in zip(table.column("DATE").to_pylist(), table.column("partition_time").to_pylist()):
        lags[(pt.date() - _gkg_day(d)).days if pt is not None else "null"] += 1
    return {"rows": table.num_rows, "distinct_record_ids": len(set(ids)),
            "duplicate_record_id_rows": table.num_rows - len(set(ids)),
            "language_stream": {k: streams.get(k, 0) for k in ("english", "translated", "unknown")},
            "rows_with_title": sum(t is not None and t != "" for t in titles),
            "rows_india": sum(bool(x) for x in table.column("india").to_pylist()),
            "partition_lag_days": {str(k): v for k, v in sorted(lags.items(), key=lambda kv: str(kv[0]))}}


def _exclusive_write(final: Path, write) -> None:
    """Write to <final>.partial (exclusive), then rename to <final> (refuses if <final> exists)."""
    part = final.with_name(final.name + ".partial")
    with open(part, "xb") as fh:
        write(fh)
        fh.flush()
        os.fsync(fh.fileno())
    if final.exists():
        raise GdeltBqError(f"refusing to overwrite {final}")
    os.rename(part, final)


@dataclass(frozen=True)
class MonthResult:
    label: str
    status: str                     # 'done_before' | 'dry_run_only' | 'extracted'
    dry_run_bytes: int | None
    cumulative_billed_before: int
    manifest: Path | None
    stats: dict | None


def _rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return p.as_posix()


def extract_month(settings: BqSettings, month: MonthChunk, *, runner: EnforcingRunner, news_cfg: NewsConfig,
                  news_config_path: Path, manifests_dir: Path, execute: bool, stamp: str,
                  created_at: str, package_versions: dict | None = None, root: Path | None = None) -> MonthResult:
    """Dry-run one month and, with ``execute=True``, extract it. Refuses on the D47 gate, any cap or any
    consistency problem; the gate is checked before any BigQuery call. The runner must be an
    :class:`EnforcingRunner` whose permit was issued for these settings; it enforces the caps and writes the job log."""
    if not isinstance(runner, EnforcingRunner):
        raise GdeltBqError("REFUSED: runner must be an EnforcingRunner (permit, caps and job log enforced)")
    if runner.permit.settings != settings:
        raise GdeltBqError("REFUSED: the runner's permit was issued for different extraction settings")
    pf = build_prefilter(news_cfg)
    pf_sha = pf.sha256()
    execution_gate(settings, month.label, manifests_dir, pf_sha, root)
    done = month_state(settings, manifests_dir, month.label, pf_sha)
    log = read_job_log(settings.job_log)
    spent = cumulative_billed(log)
    if done is not None:
        return MonthResult(month.label, "done_before", None, spent, _manifest_glob(manifests_dir, month.label)[0],
                           done["stats"])
    sql = build_sql(settings, month, pf)
    sql_sha = sha256_text(sql)
    est = int(runner.dry_run(sql))           # the runner refuses SQL outside its permit
    if est > settings.per_query_max_bytes:
        raise GdeltBqError(f"{month.label}: dry run {est:,} bytes > per-query cap {settings.per_query_max_bytes:,}")
    if spent + est > settings.cumulative_max_bytes:
        raise GdeltBqError(f"{month.label}: cumulative {spent:,} + {est:,} bytes > cap {settings.cumulative_max_bytes:,}")
    if not execute:
        return MonthResult(month.label, "dry_run_only", est, spent, None, None)

    job = runner.execute(sql)                # caps re-checked, cap computed and job log written by the runner
    max_billed = runner.last_maximum_bytes_billed
    if job.error:
        raise GdeltBqError(f"{month.label}: job {job.job_id} failed: {job.error}")
    table = runner.fetch(job)
    validate_result(table, month)
    stats = result_stats(table)

    settings.output_dir.mkdir(parents=True, exist_ok=True)
    manifests_dir.mkdir(parents=True, exist_ok=True)
    dataset_id = f"gdelt_bq_{month.label}_{stamp}IST"
    out = settings.output_dir / f"{dataset_id}.parquet"
    _exclusive_write(out, lambda fh: pq.write_table(table, fh))
    pad = timedelta(days=settings.partition_padding_days)
    man = {
        "dataset_id": dataset_id, "source_name": "GDELT 2.0 GKG 2.1 via Google BigQuery", "kind": "news",
        "decision": "D47 (A4)", "retrieval": {"table": settings.table, "job": asdict(job), "dry_run_bytes": est,
                                              "maximum_bytes_billed": max_billed,
                                              "cumulative_billed_after": spent + int(job.bytes_billed or est)},
        "retrieved_at": job.ended or created_at, "licence_terms": news_cfg.source["terms"], "licence_verified": True,
        "timestamp_semantics": news_cfg.source["timestamp_semantics"],
        "filters": {"month": month.label, "date_from_utc": month.start.isoformat(),
                    "date_to_utc_exclusive": month.end.isoformat(),
                    "partition_from": (month.start - pad).isoformat(),
                    "partition_to_exclusive": (month.end + pad).isoformat(),
                    "partition_padding_days": settings.partition_padding_days,
                    "scanned_columns": list(SCANNED_COLUMNS), "output_columns": list(OUTPUT_COLUMNS),
                    "prefilter": "recall-safe: strong aliases anywhere; strong+weak with an India location; "
                                 "exact matching is done locally (atrp.data.news_entities.match_record)",
                    "prefilter_sha256": pf_sha, "sql_sha256": sql_sha, "sql": sql,
                    "entity_config": _rel(news_config_path), "entity_config_sha256": file_sha256(news_config_path),
                    "bq_config": _rel(settings.source_path), "bq_config_sha256": file_sha256(settings.source_path)},
        "files": [{"path": _rel(out), "sha256": file_sha256(out), "rows": table.num_rows,
                   "bytes": out.stat().st_size}],
        "coverage_start": month.start.isoformat(), "coverage_end": (month.end - timedelta(days=1)).isoformat(),
        "stats": stats, "package_versions": package_versions or {},
        "limitations": "pre-filtered rows only (not the full GKG); translated records kept and counted here, excluded "
                       "from the primary analysis (A5); V2.1DATE is the 15-minute batch time, not publication time; "
                       "no headlines before 2019-09-22 (2017-2019 gap explicit, D47)",
        "created_at": created_at}
    mpath = manifests_dir / f"{dataset_id}.json"
    _exclusive_write(mpath, lambda fh: fh.write(json.dumps(man, indent=1).encode("utf-8")))
    return MonthResult(month.label, "extracted", est, spent, mpath, stats)


# ---------------------------------------------------------------------------------------------------- pilot comparison

def compare_record_sets(pilot_ids: set[str], reference_ids: set[str]) -> dict:
    """Set comparison for the D47 pilot gate: pass only if equal (differences are reported, never hidden)."""
    only_p, only_r = sorted(pilot_ids - reference_ids), sorted(reference_ids - pilot_ids)
    return {"pilot": len(pilot_ids), "reference": len(reference_ids), "both": len(pilot_ids & reference_ids),
            "only_pilot": only_p, "only_reference": only_r, "equal": not only_p and not only_r}
