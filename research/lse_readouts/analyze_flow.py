"""Study 2, analysed as PREREGISTRATION.md states it (H1, H2, H3), nothing else.

Writes ``STORE/results_flow.json`` and prints a summary.
"""

from __future__ import annotations

import json
import random
import sys

import stats as S
from analyze_implied import load
from lse import ROOT, STORE

PRE, BASE = 5, 20


def metrics(sums: dict | None) -> dict | None:
    if not sums:
        return None
    days = sorted(sums)
    if len(days) < PRE + BASE:
        return None
    base, pre = days[:BASE], days[-PRE:]
    cp = sum(sums[d]["call"] for d in pre)
    pp = sum(sums[d]["put"] for d in pre)
    cb = sum(sums[d]["call"] for d in base)
    pb = sum(sums[d]["put"] for d in base)
    if cp + pp <= 0 or cb + pb <= 0:
        return None
    return {"call_share_pre": cp / (cp + pp), "call_share_base": cb / (cb + pb),
            "tilt": cp / (cp + pp) - cb / (cb + pb),
            "activity": ((cp + pp) / PRE) / ((cb + pb) / BASE),
            "premium_pre": cp + pp}


def main(book):
    rows = load(book)
    flow = json.loads((STORE / "flow.json").read_text())
    events, placebo = [], []
    for r in rows:
        f = flow.get(str(r["id"])) or {}
        m = metrics(f.get("event"))
        if m and r["reaction"] is not None:
            events.append({**r, **m})
        for p in f.get("placebos") or []:
            pm = metrics(p.get("sums"))
            if pm:
                placebo.append({"company_id": r["company_id"], **pm})
    out = {"events": len(events), "companies": len({e["company_id"] for e in events}),
           "placebo_windows": len(placebo)}
    for label, xs in (("all", events), ("high", [e for e in events if e["confidence"] == "high"])):
        lab = [1 if e["outcome"] == "met" else 0 for e in xs]
        tilt = [e["tilt"] for e in xs]
        res = {"n": len(xs), "met": sum(lab), "missed": len(lab) - sum(lab)}
        # H1: direction.
        res["h1_auc"] = S.auc(tilt, lab)
        res["h1_auc_interval"] = S.cluster_bootstrap(
            xs, lambda s: S.auc([e["tilt"] for e in s], [e["outcome"] == "met" for e in s]))
        res["h1_spearman_signed"] = S.spearman(tilt, [e["reaction"] for e in xs])
        res["h1_spearman_interval"] = S.cluster_bootstrap(
            xs, lambda s: S.spearman([e["tilt"] for e in s], [e["reaction"] for e in s]))
        # H2: activity against placebo windows, a permutation of same-sized samples.
        ev_med = S.median([e["activity"] for e in xs])
        pool = [p["activity"] for p in placebo]
        rng = random.Random(4)
        draws = [S.median(rng.sample(pool, len(xs))) for _ in range(10000)] if len(pool) >= len(xs) else []
        res["h2_event_median_activity"] = ev_med
        res["h2_placebo_median_activity"] = S.median(pool)
        res["h2_permutation_p"] = (sum(1 for d in draws if d >= ev_med) + 1) / (len(draws) + 1) if draws else None
        # H3: size.
        res["h3_spearman_abs"] = S.spearman([e["activity"] for e in xs], [abs(e["reaction"]) for e in xs])
        res["h3_interval"] = S.cluster_bootstrap(
            xs, lambda s: S.spearman([e["activity"] for e in s], [abs(e["reaction"]) for e in s]))
        res["median_tilt_met"] = S.median([e["tilt"] for e in xs if e["outcome"] == "met"])
        res["median_tilt_missed"] = S.median([e["tilt"] for e in xs if e["outcome"] == "missed"])
        out[label] = res
    (STORE / "results_flow.json").write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
