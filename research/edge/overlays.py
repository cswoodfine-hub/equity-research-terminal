"""Plan step 4b: indication options (A2) and mean peaks (A3) on study 3's readouts.

Registered in research/edge/PREREGISTRATION.md ("Step 4", 4b) before this was run. Scales
the book's side of each study 3 asset (the market's gap over the book's) and reports the
median ratio before and after. No parameter is fitted on these readouts.

Study 3's rows sit in the local LSE store (licensed data, never committed): the per-asset
rows go back there, and only the aggregate is written to research/edge.

    backend/.venv/bin/python research/edge/overlays.py
"""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import approved_indications  # noqa: E402
import db  # noqa: E402
import pos_granular as PG  # noqa: E402
import product_areas  # noqa: E402
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ledger_io  # noqa: E402

STORE = pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens" / "lse"
STUDY3 = STORE / "results_values_v2.json"
ROWS_OUT = STORE / "overlays_2026-12-07.json"
OUT = HERE / "overlays_2026-12-07.json"
A3 = (1.3, 1.65)
PHASES = ("Phase 2", "Phase 2/3", "Phase 3")


def expansions(conn, table, asset_id: int) -> list:
    """The asset's Phase 2 or 3 indications with no assumptions of their own and no
    approval, each with the published chain from its phase to approval."""
    modelled = {r[0] for r in conn.execute(
        "SELECT DISTINCT indication_id FROM assumptions WHERE asset_id = ?"
        " AND indication_id IS NOT NULL", (asset_id,))}
    approved = approved_indications.for_asset(conn, asset_id)
    area = PG.AREA_TO_REPORT.get(product_areas.area_for(conn, asset_id) or "")
    out = []
    for r in conn.execute(
            "SELECT ai.id, ai.indication_id, ai.phase, i.name FROM asset_indications ai"
            " JOIN indications i ON i.id = ai.indication_id WHERE ai.asset_id = ?",
            (asset_id,)):
        if r["phase"] not in PHASES or r["indication_id"] in modelled or r["id"] in approved:
            continue
        gate = PG.FROM_PHASE[r["phase"]]
        chain = tuple(PG.CHAIN[PG.CHAIN.index(gate):])
        point, _used, _label = PG._area_chain(table, area, chain)
        if point:
            out.append({"indication": r["name"], "phase": r["phase"], "pos": point})
    return out


def main() -> dict:
    study = json.loads(STUDY3.read_text())["rows"]
    conn = db.get_connection()
    table = PG.transitions()
    rows = []
    for r in study:
        if not r.get("book_current") or not r.get("market_gap") or r.get("asset_id") is None:
            continue
        exp = expansions(conn, table, r["asset_id"])
        a2 = 1.0 + sum(e["pos"] for e in exp)
        rows.append({"ticker": r["ticker"], "drug": r["drug"], "day": r["day"],
                     "asset_id": r["asset_id"], "market_gap": r["market_gap"],
                     "book_gap": r["book_current"], "expansions": exp, "a2_factor": a2})
    conn.close()
    # One ratio an asset, as study 3 reads it: the median over the asset's readouts.
    by_asset: dict = {}
    for r in rows:
        by_asset.setdefault(r["asset_id"], []).append(r)

    def median_ratio(scale) -> float:
        per = [statistics.median(x["market_gap"] / (x["book_gap"] * scale(x)) for x in rs)
               for rs in by_asset.values()]
        return statistics.median(per)

    cases = {"book as it is": lambda x: 1.0}
    for f in A3:
        cases[f"A3 mean peak x{f}"] = (lambda f: lambda x: f)(f)
    cases["A2 indication options"] = lambda x: x["a2_factor"]
    for f in A3:
        cases[f"A2 and A3 x{f}"] = (lambda f: lambda x: f * x["a2_factor"])(f)
    results = {name: median_ratio(fn) for name, fn in cases.items()}
    a2s = [statistics.median(x["a2_factor"] for x in rs) for rs in by_asset.values()]
    out = {"registered": "research/edge/PREREGISTRATION.md, Step 4, 4b",
           "run": dt.date.today().isoformat(), "readouts": len(rows),
           "assets": len(by_asset), "target_band": [1.5, 2.0],
           "median_ratio": results,
           "a2_factor": {"median": statistics.median(a2s), "min": min(a2s), "max": max(a2s),
                         "assets_with_any": sum(1 for a in a2s if a > 1.0)},
           "share_within_2x_after_both_upper": None}
    upper = cases[f"A2 and A3 x{A3[1]}"]
    per = [statistics.median(x["market_gap"] / (x["book_gap"] * upper(x)) for x in rs)
           for rs in by_asset.values()]
    out["share_within_2x_after_both_upper"] = sum(0.5 <= p <= 2 for p in per) / len(per)
    OUT.write_text(json.dumps(out, indent=1, default=float))
    ROWS_OUT.write_text(json.dumps(rows, indent=1, default=float))
    return out


PENDING_LEDGER = HERE / "overlays_ledger.ndjson"


def log_pending() -> int:
    """The held-out half of 4b: A2's factor for every pending gate in the newest gate
    record, logged before the readout, beside the step 3 legs ledger. Append-only, one
    row a catalyst a run; nothing from the LSE store."""
    rows = ledger_io.history("gate_calls.ndjson")
    last = max(r["as_of"] for r in rows)
    calls = [r for r in rows if r["as_of"] == last and r.get("asset_id") is not None]
    run = dt.date.today().isoformat()
    conn = db.get_connection()
    table = PG.transitions()
    cache: dict = {}
    out = []
    for c in calls:
        if c["asset_id"] not in cache:
            cache[c["asset_id"]] = expansions(conn, table, c["asset_id"])
        exp = cache[c["asset_id"]]
        out.append({
            "run": run, "call_as_of": last, "catalyst_id": c["catalyst_id"],
            "ticker": c["ticker"], "asset_id": c["asset_id"], "asset": c.get("asset_name"),
            "expected_date": c.get("expected_date"),
            "a2_factor": 1.0 + sum(e["pos"] for e in exp),
            "a2_expansions": [e["indication"] for e in exp],
            "a3_factors": list(A3)})
    conn.close()
    # A row stands until a later one replaces it, so only a change is written.
    return ledger_io.append_changed(PENDING_LEDGER, out, "catalyst_id")


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, default=float))
    print("pending gates logged:", log_pending())
