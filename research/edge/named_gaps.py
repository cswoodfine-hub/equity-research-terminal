"""Step 10d: three named gaps, one input at a time (PREREGISTRATION.md, "Step 10").

Vaxcyte (VAX-31), Lilly (Foundayo) and Revolution (Rasonque) on today's book. For the named
asset, the company's equity a share with one input moved to a sourced bound, each alone:
the peak (at the market-implied peak step 9 found, where it found one, and at 1.3 and 1.65
times, report A3), the asset's unmodelled Phase 2 and 3 indications (A2, each at the
asset's value times its area's chain to approval), the odds (to the step 2 recalibration
and to 0.95, where below), the launch one year earlier. Then breakpoints' own solve on the
asset's levers. Reads only; writes research/edge/named_gaps_<date>.json.

    backend/.venv/bin/python research/edge/named_gaps.py
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import breakpoints as B  # noqa: E402
import db  # noqa: E402

_spec = importlib.util.spec_from_file_location("overlays", HERE / "overlays.py")
O = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(O)

RECAL = (0.939, 1.669)
# The asset, and the peak step 9 found the market implies for it
# (docs/research/2026-12-07-what-the-market-pays-for.md, "The six names left"), as factors
# on the book's peak: $2.6-3.4bn on $0.7bn, $11.9-14.4bn on $6.6bn. Lilly was not studied.
NAMED = {"PCVX": (2843, "VAX-31", (2.6 / 0.7, 3.4 / 0.7)),
         "LLY": (212, "Foundayo", None),
         "RVMD": (3648, "Rasonque", (11.9 / 6.6, 14.4 / 6.6))}


def _recal(p: float) -> float:
    p = min(max(p, 0.01), 0.99)
    x = math.log(p / (1 - p))
    return 1 / (1 + math.exp(-(RECAL[0] + RECAL[1] * x)))


def peak_scaled(inputs: dict, factor: float) -> dict:
    """The asset's peak times ``factor``: its indications' peak penetration where it is
    built bottom up, else its top-down peak revenue."""
    ceiling = (inputs.get("scalars") or {}).get("revenue_ceiling_musd")
    if ceiling is not None:            # the registration counts the ceiling as the peak
        # The engine's own lever: a launch product's growth rate is solved to reach its
        # ceiling, so a higher ceiling moves nothing unless the rate is re-solved with it.
        import forecast_view
        inputs = forecast_view.apply_lever(inputs, "revenue_ceiling_musd", ceiling * factor)
    if B._peaks(inputs):
        return B._peak_scaled(inputs, factor)
    scalars = dict(inputs.get("scalars") or {})
    if scalars.get("peak_revenue_musd") is None:
        return None
    scalars["peak_revenue_musd"] = scalars["peak_revenue_musd"] * factor
    return {**inputs, "scalars": scalars}


def with_scalar(inputs: dict, key: str, value) -> dict:
    return {**inputs, "scalars": {**(inputs.get("scalars") or {}), key: value}}


def one(ticker: str, asset_id: int, label: str, implied) -> dict:
    b = B.Book(None, ticker)
    inputs = b.inputs_by_asset.get(asset_id)
    part = next((p for p in b.parts if p.get("asset_id") == asset_id), None)
    out = {"ticker": ticker, "asset": label, "close": b.close, "equity": b.equity,
           "gap": b.equity / b.close - 1, "asset_rnpv_mm": B._part_value(part) if part else None,
           "asset_pos": (inputs or {}).get("scalars", {}).get("pos"), "trials": []}
    if inputs is None or part is None:
        out["why"] = "the asset is not modelled on its own inputs"
        return out

    def trial(name, new_inputs, note=""):
        if new_inputs is None:
            out["trials"].append({"input": name, "equity": None, "note": "not applicable"})
            return
        eq = b.equity_with(lambda p, i: new_inputs if p.get("asset_id") == asset_id else None,
                           lambda p, s: None)
        out["trials"].append({"input": name, "equity": eq,
                              "closes": None if eq is None or math.isnan(eq) else
                              (eq - b.equity) / (b.close - b.equity), "note": note})

    for f in ([*implied] if implied else []):
        trial(f"peak at the market-implied x{f:.2f}", peak_scaled(inputs, f), "step 9")
    for f in (1.3, 1.65):
        trial(f"peak x{f} (A3, mean not median)", peak_scaled(inputs, f))
    pos = (inputs.get("scalars") or {}).get("pos")
    if pos is not None and pos < 0.95:
        trial(f"odds to the recalibration ({_recal(pos):.2f})", with_scalar(inputs, "pos", _recal(pos)))
        trial("odds to 0.95", with_scalar(inputs, "pos", 0.95))
    else:
        out["trials"].append({"input": "odds", "equity": None,
                              "note": f"already {pos}: the odds cannot close a gap"})
    start = (inputs.get("scalars") or {}).get("forecast_start_year")
    if start is not None:
        trial("launch a year earlier", with_scalar(inputs, "forecast_start_year", start - 1))
    # A2: the unmodelled indications, each at the asset's value times its chain.
    conn = db.get_connection()
    exp = O.expansions(conn, O.PG.transitions(), asset_id)
    conn.close()
    add = sum(e["pos"] for e in exp) * B._part_value(part)
    eq_a2 = b.equity + b.per_share(add) if add else b.equity
    out["trials"].append({"input": f"A2: {len(exp)} unmodelled indications",
                          "equity": eq_a2, "closes": (eq_a2 - b.equity) / (b.close - b.equity),
                          "note": ", ".join(f"{e['indication']} ({e['phase']}, {e['pos']:.2f})"
                                            for e in exp)[:400]})
    # breakpoints' own solve: the asset's levers that reach the price alone.
    got = B.company(None, ticker) or {}
    levers = [l for l in got.get("levers") or [] if l.get("asset_id") == asset_id]
    out["breakpoints"] = [{k: l.get(k) for k in ("lever", "key", "model", "found", "distance",
                                                 "grade")} for l in levers]
    best = max((t for t in out["trials"] if t.get("closes") is not None),
               key=lambda t: t["closes"], default=None)
    out["verdict"] = ("sizing error: one sourced input closes most of the gap"
                      if best and best["closes"] >= 0.75 else
                      "a view: no single sourced input closes most of the gap")
    out["best_single"] = best["input"] if best else None
    return out


def main() -> dict:
    run = dt.date.today().isoformat()
    out = {"registered": "research/edge/PREREGISTRATION.md, step 10d", "run": run,
           "names": [one(t, *v) for t, v in NAMED.items()]}
    (HERE / f"named_gaps_{run}.json").write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    for n in main()["names"]:
        print(f"{n['ticker']} {n['asset']}: close {n['close']:.2f} equity {n['equity']:.2f} "
              f"gap {n['gap']:+.0%}, asset {n.get('asset_rnpv_mm')} pos {n.get('asset_pos')}")
        for t in n["trials"]:
            eq = t.get("equity")
            print(f"   {t['input']:42} {('%.2f' % eq) if eq is not None else '-':>9} "
                  f"closes {('%.0f%%' % (100 * t['closes'])) if t.get('closes') is not None else '-':>6} "
                  f"{t.get('note', '')[:90]}")
        for l in n.get("breakpoints", []):
            print("   bp", l)
        print("  ", n.get("verdict"), "|", n.get("best_single"))
