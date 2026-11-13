"""M1g: news entity mapping (config/news.yaml) — alias matching for the 49 research stocks.

Rules (documented in config/news.yaml):
- Case-insensitive, whole-word matching. Overlapping spans: the longest alias wins, so "sbi life" (SBILIFE)
  never also counts as "sbi" (SBIN), and "hdfc life" never counts as "hdfc bank".
- Strong aliases count wherever they appear; weak aliases count only if the caller says the record has an
  India location. Strong/weak is reported per match so precision can be measured separately.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml


class NewsConfigError(ValueError):
    """Invalid config/news.yaml."""


@dataclass(frozen=True)
class EntityMatch:
    ticker: str
    alias: str
    strength: str          # 'strong' | 'weak'
    start: int
    end: int


@dataclass(frozen=True)
class NewsConfig:
    aliases: dict[str, tuple[tuple[str, ...], tuple[str, ...]]]   # ticker -> (strong, weak)
    india_code: str
    source: dict


def load_news_config(path: Path | str, research_tickers: set[str] | None = None) -> NewsConfig:
    """Load and validate config/news.yaml. With ``research_tickers``, the entity set must equal it exactly."""
    p = Path(path)
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or set(raw) != {"source", "india_location_country_code", "entities"}:
        raise NewsConfigError(f"{p}: expected keys source, india_location_country_code, entities")
    aliases: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {}
    owner: dict[str, str] = {}
    for t, e in (raw["entities"] or {}).items():
        if not isinstance(e, dict) or set(e) != {"strong", "weak"}:
            raise NewsConfigError(f"{p}: {t}: expected exactly 'strong' and 'weak'")
        strong = tuple(str(a).strip().lower() for a in e["strong"] or [])
        weak = tuple(str(a).strip().lower() for a in e["weak"] or [])
        if not strong:
            raise NewsConfigError(f"{p}: {t}: at least one strong alias is required")
        for a in strong + weak:
            if not a:
                raise NewsConfigError(f"{p}: {t}: empty alias")
            if a in owner and owner[a] != t:
                raise NewsConfigError(f"{p}: alias {a!r} used by both {owner[a]} and {t}")
            owner[a] = t
        aliases[str(t)] = (strong, weak)
    if research_tickers is not None and set(aliases) != set(research_tickers):
        missing, extra = sorted(set(research_tickers) - set(aliases)), sorted(set(aliases) - set(research_tickers))
        raise NewsConfigError(f"{p}: entity set differs from the research universe: missing {missing}, extra {extra}")
    return NewsConfig(aliases, str(raw["india_location_country_code"]), dict(raw["source"]))


class EntityMatcher:
    """Finds research-stock aliases in text with whole-word, longest-span-wins semantics."""

    def __init__(self, cfg: NewsConfig):
        entries = []
        for t, (strong, weak) in cfg.aliases.items():
            entries += [(a, t, "strong") for a in strong] + [(a, t, "weak") for a in weak]
        entries.sort(key=lambda x: -len(x[0]))                          # longest first in the alternation
        self._info = {a: (t, s) for a, t, s in entries}
        alt = "|".join(re.escape(a) for a, _, _ in entries)
        # whole word: not preceded/followed by a letter, digit or '&' (keeps "m&m", "l&t" intact)
        self._rx = re.compile(rf"(?<![\w&])(?:{alt})(?![\w&])", re.IGNORECASE)

    def find(self, text: str, *, india: bool) -> list[EntityMatch]:
        """All non-overlapping alias matches in ``text``; weak aliases only if ``india``."""
        out = []
        for m in self._rx.finditer(text or ""):
            t, s = self._info[m.group(0).lower()]
            if s == "weak" and not india:
                continue
            out.append(EntityMatch(t, m.group(0).lower(), s, m.start(), m.end()))
        return out

    def match_org(self, org_name: str, *, india: bool) -> EntityMatch | None:
        """Exact match of a whole GKG organization name against an alias (weak only if ``india``)."""
        key = (org_name or "").strip().lower()
        if key not in self._info:
            return None
        t, s = self._info[key]
        if s == "weak" and not india:
            return None
        return EntityMatch(t, key, s, 0, len(key))


def match_record(matcher: EntityMatcher, title: str | None, organizations: tuple[str, ...], *,
                 india: bool) -> dict[str, tuple[str, str, str]]:
    """Research stocks mentioned by one GKG record: ticker -> (alias, strength, field).

    Title matches first, then exact organization names; the first hit per ticker is kept (field 'title' or
    'organization'). Shared by the raw-file feasibility analysis and the BigQuery path, so both apply identical rules.
    """
    found: dict[str, tuple[str, str, str]] = {}
    for m in matcher.find(title or "", india=india):
        found.setdefault(m.ticker, (m.alias, m.strength, "title"))
    for org in organizations:
        m = matcher.match_org(org, india=india)
        if m:
            found.setdefault(m.ticker, (m.alias, m.strength, "organization"))
    return found
