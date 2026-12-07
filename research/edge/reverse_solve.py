"""Plan step 4a: the reverse solve across names (B2).

Registered in research/edge/PREREGISTRATION.md ("Step 4", 4a) before this was run. Runs
`breakpoints.company` for every company in the book, keeps those 30% or more from their
price, marks each lever's break value plausible or not by the registered rule, and reads
the plausible levers across names. Reads only; writes research/edge/reverse_solve_2026-12-07.json.

    backend/.venv/bin/python research/edge/reverse_solve.py
"""

from __future__ import annotations

import collections
import datetime as dt
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import breakpoints as B  # noqa: E402
import db  # noqa: E402
import street  # noqa: E402

GAP = 0.30
RATE_POINTS = 0.02
POS_MAX = 0.95
DISTANCE_MAX = 2.5
OUT = HERE / "reverse_solve_2026-12-07.json"
RATE_KEYS = ("wacc", "wacc_shift")
PRICE_KEYS = ("net_price_per_patient", "list_price_per_patient")


def family(lever: dict) -> str:
    """The lever's family, for the read across names."""
    key = lever["key"]
    if key in RATE_KEYS:
        return "discount rate"
    if key in ("pos",):
        return "probability"
    if key in ("revenue_growth_pct", "terminal_growth_pct"):
        return "growth rate"
    if key in ("growth_fade_years", "fade_shift", "fade_shift_uncapped"):
        return "growth fade"
    if key in ("loe_year", "erosion_year1_pct"):
        return "exclusivity and erosion"
    if key in ("penetration_peak_pct", "net_price_per_patient", "revenue_ceiling_musd",
               "ceiling_scale", "peak_scale", "launch_rate"):
        return "size (peak, price, ceiling, launches)"
    if key in ("discontinuation_pct",):
        return "persistence"
    return key


def plausible(lever: dict) -> bool:
    if not lever.get("reachable") or lever.get("break") is None:
        return False
    if lever["key"] in RATE_KEYS:
        return abs(lever["break"] - lever["model"]) <= RATE_POINTS
    if lever["key"] == "pos":
        return lever["break"] <= POS_MAX
    if lever["key"] in PRICE_KEYS and lever["model"]:
        # breakpoints ranks a price in $mm with a floor of 0.01, so a tripled price of
        # $0.002mm reads as near; the registered rule is half the model's value.
        return abs(lever["break"] - lever["model"]) / (0.2 * abs(lever["model"])) <= DISTANCE_MAX
    d = lever.get("distance")
    return d is not None and d <= DISTANCE_MAX


def main() -> dict:
    conn = db.get_connection()
    tickers = [r[0] for r in conn.execute("SELECT ticker FROM companies ORDER BY ticker")]
    conn.close()
    st = {r["ticker"]: r for r in street.build(None)["rows"]}
    names, refused = [], []
    for t in tickers:
        try:
            r = B.company(None, t)
        except Exception as exc:                                  # noqa: BLE001
            refused.append({"ticker": t, "reason": f"error: {exc}"})
            continue
        if not r or not r.get("ok"):
            refused.append({"ticker": t, "reason": (r or {}).get("reason")})
            continue
        gap = r["equity_per_share"] / r["close"] - 1 if r["close"] else None
        if gap is None or abs(gap) < GAP:
            continue
        levers = []
        for lv in r["levers"]:
            ok = plausible(lv)
            levers.append({"scope": lv["scope"], "name": lv["name"], "lever": lv["lever"],
                           "key": lv["key"], "family": family(lv), "model": lv["model"],
                           "break": lv.get("break"), "distance": lv.get("distance"),
                           "evidence": lv.get("evidence"), "plausible": ok})
        good = sorted([l for l in levers if l["plausible"]],
                      key=lambda l: l["distance"] if l["distance"] is not None else math.inf)
        s = st.get(t, {})
        names.append({
            "ticker": t, "name": r["name"], "close": r["close"],
            "equity": r["equity_per_share"], "gap": gap,
            "direction": "model below price" if gap < 0 else "model above price",
            "levers_solved": len(levers),
            "levers_reachable": sum(1 for l in levers if l["break"] is not None),
            "plausible": good, "verdict": "named" if good else "joint or mispricing",
            "street_target_gap": s.get("target_gap"), "street_stance": s.get("stance"),
            "revenue_gap_vs_street": s.get("revenue_gap"),
        })
    tally = collections.defaultdict(lambda: collections.Counter())
    nearest = collections.defaultdict(lambda: collections.Counter())
    for n in names:
        fams = {l["family"] for l in n["plausible"]}
        for f in fams:
            tally[n["direction"]][f] += 1
        if n["plausible"]:
            nearest[n["direction"]][n["plausible"][0]["family"]] += 1
    out = {"registered": "research/edge/PREREGISTRATION.md, Step 4, 4a",
           "run": dt.date.today().isoformat(), "gap_threshold": GAP,
           "names": len(names), "refused": refused,
           "by_direction": {d: sum(1 for n in names if n["direction"] == d)
                            for d in ("model below price", "model above price")},
           "named": sum(1 for n in names if n["verdict"] == "named"),
           "families_explaining": {d: dict(c) for d, c in tally.items()},
           "nearest_family": {d: dict(c) for d, c in nearest.items()},
           "rows": sorted(names, key=lambda n: n["gap"])}
    OUT.write_text(json.dumps(out, indent=1, default=float))
    return out


def rescore() -> dict:
    """Apply plausible() again to the saved solves, without re-running breakpoints."""
    out = json.loads(OUT.read_text())
    for n in out["rows"]:
        levers = n.pop("all_levers", None)
        kept = [l for l in (levers or n["plausible"]) if plausible(
            {**l, "reachable": l.get("break") is not None})]
        n["plausible"] = sorted(kept, key=lambda l: l["distance"] if l["distance"] is not None else math.inf)
        n["verdict"] = "named" if kept else "joint or mispricing"
        if levers is not None:
            n["all_levers"] = levers
    tally = collections.defaultdict(lambda: collections.Counter())
    nearest = collections.defaultdict(lambda: collections.Counter())
    for n in out["rows"]:
        for f in {l["family"] for l in n["plausible"]}:
            tally[n["direction"]][f] += 1
        if n["plausible"]:
            nearest[n["direction"]][n["plausible"][0]["family"]] += 1
    out.update(named=sum(1 for n in out["rows"] if n["verdict"] == "named"),
               families_explaining={d: dict(c) for d, c in tally.items()},
               nearest_family={d: dict(c) for d, c in nearest.items()},
               rescored="price levers measured against half the model's price, as registered")
    OUT.write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__" and "--rescore" in sys.argv:
    res = rescore()
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1, default=str))
elif __name__ == "__main__":
    res = main()
    print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1, default=str))
