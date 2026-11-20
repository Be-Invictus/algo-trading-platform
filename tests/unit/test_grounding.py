"""GenAI 2: grounding prompt and the numerical and citation consistency checker (PLANNING §9.4 checker test suite).

The checker is a numerical and citation consistency checker, not a hallucination detector. Sources here are small
synthetic tool results (test inputs, not results).
"""
from __future__ import annotations

import pytest

from atrp.agent.grounding import CHECKER_KIND, LIMITATIONS, SYSTEM_PROMPT, check_answer

PROV = {"run_id": "r", "config_hash": "h", "as_of": "2026-11-09"}
BT = {"tool": "get_backtest_summary", "source_id": "bt-1111111111", "status": "ok", "provenance": PROV,
      "data": {"cells": {"whole": {"sharpe": 1.23456, "sortino": -0.6012, "exposure": 0.1234, "cagr": -0.05,
                                   "max_drawdown": 0.526, "final_equity_inr": 1000000.0, "total_cost_inr": 12000000.0,
                                   "n_returns": 2930, "eval_start": "2020-03-23", "strategy": "rsi_14",
                                   "win_rate": None},
                         "bear": {"sharpe": None, "sharpe_reason": "flat_cell", "n_returns": 169}}}}
CMP = {"tool": "compare_strategies", "source_id": "cmp-2222222222", "status": "ok", "provenance": PROV,
       "data": {"rows": [{"strategy": "ma_50_200", "sharpe": 0.4}, {"strategy": "rsi_14", "sharpe": 0.6}],
                "hypotheses": {"H1": "not evaluated (time)"}}}
SENT = {"tool": "get_sentiment", "source_id": "sent-3333333333", "status": "not_available",
        "provenance": {"run_id": None, "config_hash": None, "as_of": None},
        "data": {"symbol": "INFY.NS", "window_sessions": 20, "sentiment": None, "reason": "not available (Path B)"}}
SRC = {s["source_id"]: s for s in (BT, CMP, SENT)}


def chk(text, **kw):
    return check_answer(text, SRC, **kw)


def ok(text, **kw):
    r = chk(text, **kw)
    assert r.consistent, r.summary()
    return r


def bad(text, code, **kw):
    r = chk(text, **kw)
    assert code in r.codes("fail"), r.summary()
    return r


# ------------------------------------------------------------------------------------------ prompt + labels
def test_prompt_and_checker_identity():
    for phrase in ("source_id", "square brackets", "not evaluated", "investment advice", "MOCK", "8 tool calls",
                   "not neutral", "derived values", "trading instructions", "predictions"):
        assert phrase in " ".join(SYSTEM_PROMPT.split()), phrase
    r = chk("x")
    assert r.kind == CHECKER_KIND and "not a hallucination detector" in r.kind and r.limitations == LIMITATIONS


# ------------------------------------------------------------------------------------------ rounding
@pytest.mark.parametrize("shown", ["1.23", "1.2", "1.235", "about 1.2"])
def test_rounding_matches(shown):
    ok(f"Sharpe was {shown} [bt-1111111111].")


@pytest.mark.parametrize("shown", ["1.25", "1.3", "1.24"])
def test_rounding_mismatch_is_flagged_with_conflict(shown):
    bad(f"Sharpe was {shown} [bt-1111111111].", "value_inconsistent")


def test_negative_signs_and_unicode_minus():
    ok("Sortino was -0.60 [bt-1111111111].")
    ok("Sortino was −0.6012 [bt-1111111111].")
    bad("Sortino was 0.6012 [bt-1111111111].", "value_inconsistent")


def test_indian_grouping_and_thousands():
    ok("Final equity was ₹10,00,000 [bt-1111111111].")
    ok("Final equity was ₹1,000,000.00 [bt-1111111111].")
    ok("Total cost was 1,20,00,000 [bt-1111111111].")


# ------------------------------------------------------------------------------------------ percentages / units
def test_percentages():
    ok("Exposure was 12.34% [bt-1111111111].")
    ok("Exposure was 12.3% [bt-1111111111].")
    ok("CAGR was -5% [bt-1111111111].")
    ok("CAGR was −0.05 [bt-1111111111].")
    ok("Maximum drawdown was 52.6% [bt-1111111111].")
    bad("Exposure was 13% [bt-1111111111].", "value_inconsistent")


def test_sharpe_is_not_a_percentage():
    bad("Sharpe was 123.456% [bt-1111111111].", "percent_of_non_fraction_value")


def test_percentage_point_difference_is_derived():
    # derived values are not in the tool output: flagged either as a conflict or as unsupported
    for text in ("The Sharpe difference was 0.2 [cmp-2222222222].",
                 "Exposure rose by 5 percentage points [bt-1111111111]."):
        assert {"value_inconsistent", "number_not_in_cited_source"} & set(chk(text).codes("fail"))


def test_lakh_crore_and_bps():
    ok("Final equity was ₹10 lakh [bt-1111111111].")
    ok("Total cost was ₹1.2 crore [bt-1111111111].")
    ok("CAGR was -500 bps [bt-1111111111].")
    bad("Final equity was ₹12 lakh [bt-1111111111].", "value_inconsistent")


# ------------------------------------------------------------------------------------------ dates
@pytest.mark.parametrize("d", ["2020-03-23", "23 Mar 2020", "March 23, 2020", "23 March 2020"])
def test_date_formats(d):
    ok(f"The evaluation started on {d} [bt-1111111111].")


def test_dates_not_in_output_and_context_years():
    bad("The evaluation started on 2020-03-24 [bt-1111111111].", "date_not_in_source")
    bad("The evaluation started on 2020-03-23.", "date_from_uncited_source")
    bad("The run began on 2020-02-30 [bt-1111111111].", "invalid_date")
    ok("Data has been collected since 2015.", context_years=[2015])
    bad("Data has been collected since 2015.", "unsupported_number")
    ok("The 2020 window is covered [bt-1111111111].")                    # year of a cited date


# ------------------------------------------------------------------------------------------ missing data
def test_unavailable_stated_passes():
    r = ok("Sentiment for INFY.NS is not available [sent-3333333333].")
    assert "unavailable_stated" in r.codes("pass")


def test_unavailable_presented_as_available():
    bad("Sentiment for INFY.NS was positive [sent-3333333333].", "unavailable_presented_as_available")
    bad("Sentiment is not available but scored 0.7 [sent-3333333333].", "number_for_unavailable_source")


def test_null_metric_stated_is_flagged():
    bad("The win rate was 0.43 [bt-1111111111].", "metric_null_in_source")
    ok("The win rate is not available [bt-1111111111].")


def test_empty_result_allows_no_numbers():
    empty = {"tool": "t", "source_id": "reg-4444444444", "status": "unavailable", "data": {"reason": "none"},
             "provenance": PROV}
    r = check_answer("There were 12 sessions [reg-4444444444].", {"reg-4444444444": empty})
    assert "number_for_unavailable_source" in r.codes("fail")


# ------------------------------------------------------------------------------------------ citations
def test_valid_citation():
    r = ok("Sharpe was 1.23 [bt-1111111111].")
    assert "citation_valid" in r.codes("pass")


def test_unknown_source_id():
    bad("Sharpe was 1.23 [bt-9999999999].", "unknown_source_id")


def test_missing_citation():
    bad("Sharpe was 1.23.", "uncited_number")
    bad("Sharpe was 7.77.", "unsupported_number")


def test_number_only_in_uncited_output():
    bad("Sharpe was 0.6 [bt-1111111111].", "number_from_uncited_source")


def test_multiple_citations_match_any():
    ok("Sharpe values were 1.23 and 0.6 [bt-1111111111] [cmp-2222222222].")


def test_conflicting_values():
    r = bad("Sharpe was 0.45 [cmp-2222222222].", "value_inconsistent")
    assert "0.4" in r.failed[0].message


def test_unsupported_number():
    bad("The Calmar ratio was 3.9 [bt-1111111111].", "number_not_in_cited_source")


# ------------------------------------------------------------------------------------------ robustness
def test_question_echo_range_and_identifiers():
    ok("You asked about the last 20 sessions; sentiment is not available [sent-3333333333].",
       question="sentiment over the last 20 sessions?")
    ok("Sharpe values lie between 0.4 and 0.6 [cmp-2222222222].")
    r = chk("Sharpe values lie between 0.3 and 0.5 [cmp-2222222222].")
    assert "range_not_traceable" in r.codes("warning") and r.consistent
    bad("Sharpe values lie between 0.7 and 0.9 [cmp-2222222222].", "number_not_in_cited_source")
    r = chk("For RSI(14) the Sharpe was 1.23 [bt-1111111111].")
    assert r.consistent and "identifier_number" in r.codes("warning")
    ok("For ma_50_200 and rsi_14 see [cmp-2222222222].")
    ok("There were 2930 return sessions [bt-1111111111].")
    ok("There are 2 rows [cmp-2222222222].")                       # list length in the cited output


# ------------------------------------------------------------------------------------------ answer-level rules
def test_mock_labelling():
    assert "mock_labelled" in ok("MOCK answer: Sharpe 1.23 [bt-1111111111].", is_mock=True).codes("pass")
    bad("Sharpe 1.23 [bt-1111111111].", "mock_unlabelled", is_mock=True)
    assert "mock_unlabelled" not in chk("Sharpe 1.23 [bt-1111111111].").codes()


def test_hypothesis_status():
    assert "hypothesis_status_ok" in ok("H1, H2 and H3 were not evaluated (time).").codes("pass")
    bad("H1 was supported by the data.", "hypothesis_presented_as_evaluated")
    bad("The hypotheses were inconclusive.", "hypothesis_presented_as_evaluated")
    assert "hypothesis_status_missing" in chk("H2 concerns regimes.").codes("warning")


@pytest.mark.parametrize("text", ["You should buy INFY now.", "I recommend selling the stock.",
                                  "INFY will rise next month.", "Investing in RELIANCE is a good investment.",
                                  "The target price is high."])
def test_investment_advice_flagged(text):
    bad(text, "investment_advice")


def test_buy_and_hold_name_is_not_advice():
    assert "investment_advice" not in chk("The buy-and-hold run is descriptive [cmp-2222222222].").codes()
    assert "investment_advice" not in chk("buy_and_hold is a benchmark [cmp-2222222222].").codes()


def test_superiority_claims():
    bad("RSI outperforms the moving-average strategy.", "unsupported_superiority_claim")
    bad("Bollinger is the best strategy.", "unsupported_superiority_claim")
    r = chk("This does not show that any strategy is superior.")
    assert r.consistent and "superiority_word_negated" in r.codes("warning")


def test_unverifiable_reported_not_passed():
    r = chk("Momentum tends to persist in trending markets.")
    assert r.consistent and "qualitative_unverifiable" in r.codes("unverifiable")
    r = chk("The run used Schedule A costs [bt-1111111111].")
    assert "cited_statement_unverifiable" in r.codes("unverifiable")


def test_answer_is_never_modified():
    text = "Sharpe was 9.99 [bt-1111111111]."
    r = chk(text)
    assert not r.consistent and all(f.text in (text, "") for f in r.findings)
