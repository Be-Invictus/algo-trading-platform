"""S3: Schedule A cost-config loader (PLANNING §6.1, D13, D31; slippage approved 2026-11-14). Offline."""
from __future__ import annotations

from datetime import date

import pytest

from atrp.backtest.costs import GST_BASE, load_cost_schedule
from atrp.common.config import PROJECT_ROOT, ConfigError

REAL = PROJECT_ROOT / "config" / "costs" / "standardized.yaml"


def test_real_schedule_loads_with_section_6_1_values():
    s = load_cost_schedule()
    v = {n: c.value for n, c in s.components.items()}
    assert v == {"brokerage": 0.0, "stt": 0.001, "stamp_duty": 0.00015, "exchange_txn": 0.0000307,
                 "sebi_fee": 10.0, "gst": 0.18, "dp_charge": 15.34}
    assert s.components["stamp_duty"].sides == ("buy",) and s.components["dp_charge"].sides == ("sell",)
    assert s.gst_base == GST_BASE and s.dp_gst_inclusive is True
    assert s.slippage_bps_per_side == 10.0 and s.slippage_label == "modelling_assumption"
    assert s.reference_broker == "zerodha" and s.schedule_id == "standardized" and len(s.sha256) == 64
    assert s.status == "frozen"                                    # C3, approved by the student 2026-11-14


def test_real_schedule_labels_are_honest():
    s = load_cost_schedule()
    prov = s.provenance()
    # Zerodha-sourced broker items (D31) and the NSE exchange charge (student-verified FA/73061, 2026-11-14)
    assert {n for n, l in prov.items() if l == "primary_verified"} == {"brokerage", "dp_charge", "exchange_txn"}
    assert sorted(s.unverified()) == ["gst", "sebi_fee", "stamp_duty", "stt"]
    ex = s.components["exchange_txn"]
    assert ex.verified_by == "student" and ex.url.endswith("/FA73061.pdf") and ex.value == 0.0000307
    assert "306.99" in ex.source and "0.01" in ex.source and "307.00" in ex.source and "NOT verified" in ex.source
    assert prov["slippage"] == "modelling_assumption"
    assert all(c.verified_by is None for c in s.components.values() if c.label == "secondary_only")


def _mutate(tmp_path, old, new, count=1):
    text = REAL.read_text(encoding="utf-8")
    assert old in text, old
    p = tmp_path / "standardized.yaml"
    p.write_text(text.replace(old, new, count), encoding="utf-8")
    return p


def test_copy_of_real_file_loads(tmp_path):
    assert load_cost_schedule(_mutate(tmp_path, "schema_version: 1", "schema_version: 1")).components["gst"].value == 0.18


@pytest.mark.parametrize("old,new", [
    ("schema_version: 1", "schema_version: 2"),
    ("schedule_id: standardized", "schedule_id: historical"),
    ("reference_broker: zerodha", "reference_broker: other"),
    ("status: frozen", "status: approved"),
    ("    value: 0.001\n", "    value: 0.2\n"),                                   # STT above 1% cap
    ("    value: 0.001\n", "    value: -0.001\n"),
    ("    value: 0.001\n", "    value: true\n"),
    ("    value: 0.00015\n    sides: [buy]", "    value: 0.00015\n    sides: [buy, sell]"),  # stamp duty buy only
    ("    sides: [sell]\n    gst_inclusive: true", "    sides: [buy, sell]\n    gst_inclusive: true"),
    ("gst_base: [brokerage, exchange_txn, sebi_fee]", "gst_base: [brokerage, exchange_txn, sebi_fee, stt]"),
    ("gst_base: [brokerage, exchange_txn, sebi_fee]", "gst_base: [brokerage, exchange_txn, sebi_fee, dp_charge]"),
    ("    gst_inclusive: true", "    gst_inclusive: false"),
    ("    basis: inr_per_crore_turnover", "    basis: fraction_of_turnover"),
    ("    category: broker_dependent\n    basis: fraction_of_turnover", "    category: statutory_universal\n    basis: fraction_of_turnover"),
    ("    label: secondary_only\n    verified_by: null", "    label: primary_verified\n    verified_by: null"),
    ("    label: secondary_only\n    verified_by: null", "    label: secondary_only\n    verified_by: student"),
    ("    label: secondary_only\n    verified_by: null", "    label: substituted_schedule_a\n    verified_by: null"),
    ("    label: primary_verified\n    verified_by: claude_code_webfetch", "    label: primary_verified\n    verified_by: someone"),
    ('    url: "https://zerodha.com/charges"', '    url: "http://zerodha.com/charges"'),
    ("    checked_on: 2026-11-14", '    checked_on: "2026-11-14"'),
    ("  bps_per_side: 10.0", "  bps_per_side: -1.0"),
    ("  label: modelling_assumption", "  label: primary_verified"),
    ("  scales_with_cost_scale: true", "  scales_with_cost_scale: false"),
    ("  dp_charge:\n", "  dp_charge:\n    extra: 1\n"),
    ("slippage:\n", "ipft:\n  value: 0.0\nslippage:\n"),
    ("schema_version: 1\n", "schema_version: 1\nschema_version: 1\n"),
])
def test_bad_schedule_refused(tmp_path, old, new):
    with pytest.raises(ConfigError):
        load_cost_schedule(_mutate(tmp_path, old, new))


def test_missing_component_refused(tmp_path):
    text = REAL.read_text(encoding="utf-8")
    start, end = text.index("  sebi_fee:\n"), text.index("  gst:\n")
    p = tmp_path / "s.yaml"
    p.write_text(text[:start] + text[end:], encoding="utf-8")
    with pytest.raises(ConfigError):
        load_cost_schedule(p)


def test_student_verified_label_accepted(tmp_path):
    p = _mutate(tmp_path, "    label: secondary_only\n    verified_by: null", "    label: primary_verified\n    verified_by: student")
    s = load_cost_schedule(p)
    assert s.components["stt"].label == "primary_verified" and s.components["stt"].verified_by == "student"
    assert s.components["stt"].checked_on == date(2026, 11, 14)


def test_missing_file_refused(tmp_path):
    with pytest.raises(ConfigError):
        load_cost_schedule(tmp_path / "nope.yaml")
