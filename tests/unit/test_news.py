"""M1g: news alignment (PLANNING §6.4), entity matching (config/news.yaml) and GKG parsing. Synthetic only; no network."""
from __future__ import annotations

import io
import zipfile
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
import yaml

from atrp.common.config import PROJECT_ROOT
from atrp.data.calendar import Reconciliation, TradingCalendar
from atrp.data.gdelt import GKG_FIELDS, GkgFormatError, iter_zip, location_countries, page_title, parse_line
from atrp.data.news_alignment import AlignmentError, effective_session
from atrp.data.news_entities import EntityMatcher, NewsConfigError, load_news_config

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc
# Calendar Mon 2024-01-01 .. Fri 2024-01-12; Wed 01-03 holiday; Sat 01-06 special session.
BASE = [date(2024, 1, d) for d in (1, 2, 4, 5, 8, 9, 10, 11, 12)]
CAL = TradingCalendar(BASE, [Reconciliation(date(2024, 1, 6), "closed", "", "special_session", "NSE x",
                                            evidence_grade="nse_primary")],
                      start=date(2024, 1, 1), end=date(2024, 1, 12))


def ist(y, m, d, hh, mm, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=IST)


# ---------------------------------------------------------------- alignment (§6.4)

@pytest.mark.parametrize("ts,expected", [
    (ist(2024, 1, 2, 9, 15), date(2024, 1, 2)),             # during the session
    (ist(2024, 1, 2, 15, 30, 0), date(2024, 1, 2)),         # exactly at the cut-off counts
    (ist(2024, 1, 2, 15, 30, 1), date(2024, 1, 4)),         # after the cut-off -> next session (01-03 is a holiday)
    (ist(2024, 1, 2, 23, 59), date(2024, 1, 4)),
    (ist(2024, 1, 3, 10, 0), date(2024, 1, 4)),             # holiday -> next session
    (ist(2024, 1, 6, 10, 0), date(2024, 1, 6)),             # special session counts as a session
    (ist(2024, 1, 7, 10, 0), date(2024, 1, 8)),             # Sunday -> Monday
    (ist(2024, 1, 1, 0, 0), date(2024, 1, 1)),              # just after midnight on a session
])
def test_datetime_rules(ts, expected):
    assert effective_session(CAL, published_at=ts, precision="datetime") == expected


@pytest.mark.parametrize("utc,expected", [
    (datetime(2024, 1, 2, 9, 0, tzinfo=UTC), date(2024, 1, 2)),     # 14:30 IST -> same session
    (datetime(2024, 1, 2, 10, 0, tzinfo=UTC), date(2024, 1, 2)),    # 15:30 IST exactly -> same session
    (datetime(2024, 1, 2, 10, 1, tzinfo=UTC), date(2024, 1, 4)),    # 15:31 IST -> next session
    (datetime(2024, 1, 1, 20, 0, tzinfo=UTC), date(2024, 1, 2)),    # 01:30 IST on 01-02 -> that session
])
def test_utc_converted_to_ist(utc, expected):
    assert effective_session(CAL, published_at=utc, precision="datetime") == expected


@pytest.mark.parametrize("d,expected", [
    (date(2024, 1, 2), date(2024, 1, 4)),     # date-only on a session -> NEXT session (conservative)
    (date(2024, 1, 3), date(2024, 1, 4)),     # date-only on a holiday
    (date(2024, 1, 5), date(2024, 1, 6)),     # next session is the special Saturday
    (date(2024, 1, 7), date(2024, 1, 8)),
])
def test_date_only_goes_to_next_session(d, expected):
    assert effective_session(CAL, published_date=d, precision="date") == expected


def test_never_before_availability():
    t = ist(2024, 1, 1, 0, 0)
    while t < ist(2024, 1, 11, 23, 59):
        eff = effective_session(CAL, published_at=t, precision="datetime")
        close = datetime.combine(eff, time(15, 30), tzinfo=IST)
        assert close >= t                                    # the decision is never before the item exists
        t += timedelta(minutes=37)


def test_alignment_input_errors():
    with pytest.raises(AlignmentError):
        effective_session(CAL, published_at=datetime(2024, 1, 2, 10, 0), precision="datetime")   # naive
    with pytest.raises(AlignmentError):
        effective_session(CAL, published_date=date(2024, 1, 2), precision="datetime")
    with pytest.raises(AlignmentError):
        effective_session(CAL, published_at=ist(2024, 1, 2, 10, 0), precision="date")
    with pytest.raises(AlignmentError):
        effective_session(CAL, published_at=ist(2024, 1, 2, 10, 0), precision="minute")


# ---------------------------------------------------------------- entity matching

def _cfg(tmp_path, entities, research=None):
    p = tmp_path / "news.yaml"
    p.write_text(yaml.safe_dump({"source": {"terms": "t", "timestamp_semantics": "s"},
                                 "india_location_country_code": "IN", "entities": entities}), encoding="utf-8")
    return load_news_config(p, research)


ENT = {"SBIN.NS": {"strong": ["state bank of india"], "weak": ["sbi"]},
       "SBILIFE.NS": {"strong": ["sbi life"], "weak": []},
       "M&M.NS": {"strong": ["mahindra & mahindra"], "weak": ["m&m"]},
       "TITAN.NS": {"strong": ["titan company"], "weak": ["titan"]}}


def test_longest_alias_wins_and_whole_words(tmp_path):
    m = EntityMatcher(_cfg(tmp_path, ENT))
    assert [(x.ticker, x.alias) for x in m.find("SBI Life shares rise", india=True)] == [("SBILIFE.NS", "sbi life")]
    assert [x.ticker for x in m.find("SBI raises rates", india=True)] == ["SBIN.NS"]
    assert m.find("SBIx and xsbi", india=True) == []
    assert [x.alias for x in m.find("M&M sales up", india=True)] == ["m&m"]
    assert m.find("MM&M", india=True) == []


def test_weak_aliases_need_india(tmp_path):
    m = EntityMatcher(_cfg(tmp_path, ENT))
    assert m.find("Titan launches", india=False) == []
    assert [x.strength for x in m.find("Titan launches", india=True)] == ["weak"]
    assert [x.strength for x in m.find("Titan Company results", india=False)] == ["strong"]
    assert m.match_org("titan", india=False) is None and m.match_org("titan", india=True).ticker == "TITAN.NS"
    assert m.match_org("state bank of india", india=False).strength == "strong"


@pytest.mark.parametrize("bad", [
    {"X.NS": {"strong": [], "weak": []}},
    {"X.NS": {"strong": ["a"], "weak": []}, "Y.NS": {"strong": ["a"], "weak": []}},   # alias owned twice
    {"X.NS": {"strong": ["a"]}},
])
def test_config_rejects(tmp_path, bad):
    with pytest.raises(NewsConfigError):
        _cfg(tmp_path, bad)


def test_committed_news_config_covers_exactly_the_research_universe():
    from atrp.common.config import load_settings
    from atrp.data.universe import exclusion_map, load_exclusions, load_order_file
    s = load_settings()
    order = load_order_file(s.universe_reduction.order_file, expected_seed=s.seeds["global"],
                            expected_size=s.universe.expected_constituents)
    ex = exclusion_map(load_exclusions(PROJECT_ROOT / "config" / "universe_exclusions.yaml", order.isins))
    research = {e.yahoo_ticker for e in order.entries if e.isin not in ex}
    cfg = load_news_config(PROJECT_ROOT / "config" / "news.yaml", research)
    assert len(cfg.aliases) == 49 and "TMPV.NS" not in cfg.aliases


# ---------------------------------------------------------------- GKG parsing

def _line(**over):
    f = {k: "" for k in GKG_FIELDS}
    f.update({"GKGRECORDID": "20200715000000-1", "DATE": "20200715000000", "SourceCommonName": "x.in",
              "DocumentIdentifier": "https://x.in/a", "V1Organizations": "Infosys;State Bank Of India",
              "V1Locations": "4#Mumbai, Maharashtra, India#IN#IN16#18.97#72.83#-2097130;1#United States#US#US#39#-98#US",
              "V2ExtrasXML": "<PAGE_TITLE>Infosys &amp; SBI  rally</PAGE_TITLE>"})
    f.update(over)
    return "\t".join(f[k] for k in GKG_FIELDS)


def test_parse_line_fields():
    r = parse_line(_line())
    assert r.date_utc == datetime(2020, 7, 15, tzinfo=UTC)
    assert r.organizations == ("infosys", "state bank of india")
    assert r.location_countries == frozenset({"IN", "US"})
    assert r.title == "Infosys & SBI rally"


def test_missing_title_and_bad_lines():
    assert parse_line(_line(V2ExtrasXML="")).title is None
    assert page_title("<PAGE_TITLE>   </PAGE_TITLE>") is None
    assert location_countries("") == frozenset()
    with pytest.raises(GkgFormatError):
        parse_line("a\tb")
    with pytest.raises(GkgFormatError):
        parse_line(_line(DATE="2020"))


def test_iter_zip_counts_malformed_lines():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("x.gkg.csv", _line() + "\n" + "broken line\n" + _line(GKGRECORDID="20200715000000-2") + "\n")
    out = list(iter_zip(buf.getvalue()))
    assert sum(isinstance(x, GkgFormatError) for x in out) == 1 and len(out) == 3
