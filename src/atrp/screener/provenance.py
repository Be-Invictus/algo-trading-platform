"""Data-end provenance for the screener's common as-of session (D52).

D is defined on each stock's *current* price download (``v_current_download``), while the screener reads prices
through the D43 execution build. This module checks that the two are the same data: the downloads that fed the
build (recorded in the M1d unadjusted manifest named by the execution manifest) must be exactly the current
downloads (same ``download_id`` and content SHA-256). Any mismatch is refused — the screener never mixes a newer
download's end date with older processed prices. ``requested_end`` is inclusive (``atrp.data.providers.base``;
the yfinance provider requests ``end + 1 day`` because yfinance's own ``end`` is exclusive).
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date

from atrp.screener.core import ScreenerError


def requested_ends_from_chain(tickers: Iterable[str], build_inputs: Iterable[Mapping],
                              current: Mapping[str, Mapping]) -> dict[str, date]:
    """``{ticker: requested_end}`` for ``tickers`` after checking build input == current download for each.

    ``build_inputs``: the unadjusted manifest's ``inputs`` (``ticker``, ``download_id``, ``content_sha256``).
    ``current``: ticker -> current download row (``download_id``, ``content_sha256``, ``requested_end``).
    """
    by_ticker: dict[str, list[Mapping]] = {}
    for b in build_inputs:
        by_ticker.setdefault(b.get("ticker"), []).append(b)
    out: dict[str, date] = {}
    problems: list[str] = []
    for t in tickers:
        hits = by_ticker.get(t, [])
        if len(hits) != 1:
            problems.append(f"{t}: {len(hits)} build input(s) (need 1)")
            continue
        cur = current.get(t)
        if cur is None:
            problems.append(f"{t}: no current download")
            continue
        b = hits[0]
        if b.get("download_id") != cur["download_id"] or b.get("content_sha256") != cur["content_sha256"]:
            problems.append(f"{t}: execution build used download {b.get('download_id')}, current download is "
                            f"{cur['download_id']} (or content differs)")
            continue
        try:
            out[t] = date.fromisoformat(str(cur["requested_end"]))
        except ValueError:
            problems.append(f"{t}: requested_end {cur['requested_end']!r} is not an ISO date")
    if problems:
        raise ScreenerError("data-end provenance check failed: " + "; ".join(problems))
    return out
