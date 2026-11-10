"""D41: freeze the universe selection order from a constituent snapshot. Run ONCE.

Usage (PowerShell, from the project root):
    .\\.venv\\Scripts\\python.exe scripts\\freeze_universe_order.py --snapshot-id 1

Reads the snapshot's member ISINs from data/atrp.sqlite (no price data, no results), computes
the seeded order with seeds.global, and writes universe_reduction.order_file. The file is created
exclusively: an existing order is never overwritten (a change is a preregistration amendment).
"""
from __future__ import annotations

import argparse
import sys

from atrp.common.config import load_settings
from atrp.data import db
from atrp.data.universe import (ORDER_METHOD, OrderEntry, UniverseOrder, load_order_file,
                                render_order_file, selection_order)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--snapshot-id", type=int, required=True)
    args = ap.parse_args()

    s = load_settings()
    seed = s.seeds["global"]
    out = s.universe_reduction.order_file
    if out.exists():
        print(f"REFUSED: {out} already exists (frozen); not overwritten")
        return 1

    conn = db.connect(s.paths.metadata_db)
    try:
        snap = conn.execute(
            "SELECT s.*, v.n_members FROM constituent_snapshot s JOIN v_snapshot_size v USING (snapshot_id)"
            " WHERE s.snapshot_id = ?", (args.snapshot_id,)).fetchone()
        if snap is None:
            print(f"REFUSED: snapshot {args.snapshot_id} not found")
            return 1
        members = {r["isin"]: r["yahoo_ticker"] for r in conn.execute(
            "SELECT i.isin, i.yahoo_ticker FROM snapshot_member m JOIN instrument i USING (instrument_id)"
            " WHERE m.snapshot_id = ?", (args.snapshot_id,))}
    finally:
        conn.close()
    if len(members) != s.universe.expected_constituents:
        print(f"REFUSED: snapshot has {len(members)} members, expected {s.universe.expected_constituents}")
        return 1

    ordered = selection_order(members, seed)
    order = UniverseOrder(
        seed=seed, snapshot_id=int(snap["snapshot_id"]), snapshot_as_of_date=snap["as_of_date"],
        snapshot_file_sha256=snap["file_sha256"], method=ORDER_METHOD,
        entries=tuple(OrderEntry(r, i, members[i]) for r, i in enumerate(ordered, start=1)),
    )
    with open(out, "x", encoding="utf-8", newline="\n") as fh:
        fh.write(render_order_file(order))
    check = load_order_file(out, expected_seed=seed, expected_size=s.universe.expected_constituents)
    print(f"wrote {out} (verified on reload: {len(check.entries)} entries, seed {check.seed}, "
          f"snapshot {check.snapshot_id} {check.snapshot_as_of_date})")
    for e in check.entries[:20]:
        print(f"  {e.rank:2d} {e.isin} {e.yahoo_ticker}")
    print("  ...")
    return 0


if __name__ == "__main__":
    sys.exit(main())
