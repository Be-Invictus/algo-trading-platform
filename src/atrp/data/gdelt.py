"""M1g: GDELT 2.0 GKG 2.1 parsing helpers (no network). Column layout per the GKG 2.1 codebook (27 tab-separated fields).

Timestamp semantics (codebook V2.1DATE): the date "will be the same for all rows in a file", i.e. the UTC time of the
15-minute update batch, at or after publication. It is used as the availability time (PLANNING §6.4), never earlier.
"""
from __future__ import annotations

import html
import io
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone

GKG_FIELDS = ("GKGRECORDID", "DATE", "SourceCollectionIdentifier", "SourceCommonName", "DocumentIdentifier",
              "V1Counts", "V21Counts", "V1Themes", "V2EnhancedThemes", "V1Locations", "V2EnhancedLocations",
              "V1Persons", "V2EnhancedPersons", "V1Organizations", "V2EnhancedOrganizations", "V15Tone",
              "V21EnhancedDates", "V2GCAM", "V21SharingImage", "V21RelatedImages", "V21SocialImageEmbeds",
              "V21SocialVideoEmbeds", "V21Quotations", "V21AllNames", "V21Amounts", "V21TranslationInfo",
              "V2ExtrasXML")
_IDX = {f: i for i, f in enumerate(GKG_FIELDS)}
_TITLE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>", re.DOTALL)


class GkgFormatError(ValueError):
    """A GKG line or file does not have the documented 27-field layout."""


@dataclass(frozen=True)
class GkgRecord:
    record_id: str
    date_utc: datetime
    source: str
    url: str
    organizations: tuple[str, ...]
    location_countries: frozenset[str]
    title: str | None


def parse_gkg_date(s: str) -> datetime:
    """'YYYYMMDDHHMMSS' (UTC) -> tz-aware UTC datetime."""
    if len(s) != 14 or not s.isdigit():
        raise GkgFormatError(f"bad GKG DATE {s!r}")
    return datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)


def clean_title(raw: str | None) -> str | None:
    """A raw <PAGE_TITLE> body, HTML-unescaped and whitespace-normalized; None if absent or empty."""
    if raw is None:
        return None
    t = " ".join(html.unescape(raw).split())
    return t or None


def page_title(extras: str) -> str | None:
    """The <PAGE_TITLE> from V2ExtrasXML, HTML-unescaped and whitespace-normalized; None if absent or empty."""
    m = _TITLE.search(extras or "")
    return clean_title(m.group(1)) if m else None


def parse_organizations(v1_organizations: str | None) -> tuple[str, ...]:
    """V1Organizations ('name;name;...') -> stripped, lower-cased names; empty entries dropped."""
    return tuple(o.strip().lower() for o in (v1_organizations or "").split(";") if o.strip())


_RID = re.compile(r"^\d{14}-(T?)\d+$")


def record_language_stream(record_id: str) -> str:
    """'english' or 'translated' from the GKGRECORDID form (YYYYMMDDHHMMSS-N vs YYYYMMDDHHMMSS-TN, GKG 2.1
    codebook); 'unknown' for any other form (counted, never guessed)."""
    m = _RID.match(record_id or "")
    if not m:
        return "unknown"
    return "translated" if m.group(1) else "english"


def split_line(line: str) -> list[str]:
    """The 27 raw tab-separated fields of one GKG 2.1 line."""
    f = line.rstrip("\r\n").split("\t")
    if len(f) != len(GKG_FIELDS):
        raise GkgFormatError(f"expected {len(GKG_FIELDS)} fields, got {len(f)}")
    return f


def location_countries(v1_locations: str) -> frozenset[str]:
    """Country codes in V1Locations ('type#name#countrycode#adm1#lat#long#featureid' blocks separated by ';')."""
    out = set()
    for block in (v1_locations or "").split(";"):
        parts = block.split("#")
        if len(parts) >= 3 and parts[2]:
            out.add(parts[2])
    return frozenset(out)


def parse_line(line: str) -> GkgRecord:
    f = split_line(line)
    orgs = parse_organizations(f[_IDX["V1Organizations"]])
    return GkgRecord(f[_IDX["GKGRECORDID"]], parse_gkg_date(f[_IDX["DATE"]]), f[_IDX["SourceCommonName"]],
                     f[_IDX["DocumentIdentifier"]], orgs, location_countries(f[_IDX["V1Locations"]]),
                     page_title(f[_IDX["V2ExtrasXML"]]))


def iter_zip(data: bytes) -> Iterator[GkgRecord | GkgFormatError]:
    """Records of one zipped GKG file; malformed lines are yielded as GkgFormatError (counted, never dropped silently)."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = zf.namelist()
        if len(names) != 1:
            raise GkgFormatError(f"expected one member, got {names}")
        with zf.open(names[0]) as fh:
            for raw in io.TextIOWrapper(fh, encoding="utf-8", errors="replace"):
                try:
                    yield parse_line(raw)
                except GkgFormatError as exc:
                    yield exc
