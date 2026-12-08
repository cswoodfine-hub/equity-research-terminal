"""Round three (PREREGISTRATION.md): the drug's own Phase 2 result as a Phase 3 predictor.

Reads the registry pages again for what ``trials.json`` does not keep: each trial's
experimental and control drugs by arm, its enrolment, its results posting date, and the
p-value of its first comparison against control (label A2's analysis). Links each Phase 3
or 2/3 trial to the drug's earlier Phase 2 trials and runs the three registered tests.

Writes ``pos/phase2_links.json`` and ``pos/phase2_results.json``.
"""

from __future__ import annotations

import gzip
import json
import math
import random
import re
import statistics

import numpy as np

import build_dataset as B
import fit as F
from genetics import STORE
from genetics_registry import clean_names

Z_CAP = 5.0


def _zinv(p: float) -> float:
    """Two-sided z for a p-value, by bisection on the normal tail."""
    p = min(max(p, 1e-12), 1.0)
    lo, hi = 0.0, 10.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if math.erfc(mid / math.sqrt(2)) > p:
            lo = mid
        else:
            hi = mid
    return min((lo + hi) / 2, Z_CAP)


def first_comparison_p(study) -> float | None:
    """label_a2's analysis, returning its p-value ("> x" counted at x)."""
    ps = study.get("protocolSection") or {}
    arms = (ps.get("armsInterventionsModule") or {}).get("armGroups") or []
    controls = [B._plain(a.get("label")) for a in arms if a.get("type") in B.CONTROL_ARMS]
    if not controls:
        return None
    oms = (((study.get("resultsSection") or {}).get("outcomeMeasuresModule") or {})
           .get("outcomeMeasures")) or []
    first = next((om for om in oms if om.get("type") == "PRIMARY" and om.get("analyses")), None)
    if first is None:
        return None

    def is_control(title):
        t = B._plain(title)
        if B.CONTROL_WORDS.search(title or ""):
            return True
        return bool(t) and any(c and (c in t or t in c) for c in controls)
    control = {g["id"] for g in first.get("groups") or [] if is_control(g.get("title"))}
    for an in first["analyses"]:
        ids = set(an.get("groupIds") or [])
        if not (ids & control and ids - control):
            continue
        got = B._p(an.get("pValue"))
        return got[0] if got else None
    return None


def drugs(study) -> tuple[set, set]:
    ps = study.get("protocolSection") or {}
    mod = ps.get("armsInterventionsModule") or {}
    kinds = {(i.get("name") or "").strip().lower(): i.get("type") for i in mod.get("interventions") or []}
    exp, ctl = set(), set()
    for a in mod.get("armGroups") or []:
        for full in a.get("interventionNames") or []:
            kind, _, name = full.partition(": ")
            if kind.upper() not in ("DRUG", "BIOLOGICAL") and kinds.get(name.lower()) not in ("DRUG", "BIOLOGICAL"):
                continue
            names = set(clean_names(name or full))
            if a.get("type") == "EXPERIMENTAL":
                exp |= names
            elif a.get("type") in B.CONTROL_ARMS:
                ctl |= names
    return exp, ctl


def extract() -> dict:
    out = {}
    for f in sorted((STORE / "ctgov").glob("page_*.json.gz")):
        for s in json.loads(gzip.open(f).read()).get("studies") or []:
            r = B.row(s)
            if not r or r["label_a2"] is None or not r["start"]:
                continue
            ps = s["protocolSection"]
            exp, ctl = drugs(s)
            p = first_comparison_p(s)
            enrol = ((ps.get("designModule") or {}).get("enrollmentInfo") or {}).get("count")
            posted = ((ps.get("statusModule") or {}).get("resultsFirstPostDateStruct") or {}).get("date")
            z = _zinv(p) if p is not None else None
            out[r["nct"]] = {"phase": r["phase"], "start": r["start"], "pc": r["primary_completion"],
                             "posted": posted, "sponsor": r["sponsor"], "branches": r["branches"],
                             "exp": sorted(exp - ctl), "ctl": sorted(ctl), "a2": r["label_a2"], "p": p,
                             "z": z, "enrol": enrol,
                             "effect": (2 * z / math.sqrt(enrol)) if z is not None and enrol and enrol > 0 else None}
    return out


def link(trials: dict) -> dict:
    by_drug: dict = {}
    for nct, t in trials.items():
        if t["phase"] == "2":
            for d in t["exp"]:
                by_drug.setdefault(d, []).append(nct)
    links = {}
    for nct, t in trials.items():
        if t["phase"] == "2" or not t["exp"]:
            continue
        prior = set()
        for d in t["exp"]:
            for k in by_drug.get(d, []):
                p2 = trials[k]
                if p2["pc"] < t["start"] and set(p2["branches"]) & set(t["branches"]) \
                        and d not in p2["ctl"] and d not in t["ctl"]:
                    prior.add(k)
        ps = [trials[k] for k in sorted(prior)]
        zs = [p["z"] for p in ps if p["z"] is not None]
        best = max((p for p in ps if p["z"] is not None), key=lambda p: p["z"], default=None)
        links[nct] = {"p2": sorted(prior), "p2_linked": bool(ps),
                      "p2_met": any(p["a2"] == 1 for p in ps) if ps else None,
                      "p2_z": max(zs) if zs else None,
                      "p2_effect": best["effect"] if best else None,
                      "p2_posted_before_start": any((p["posted"] or "9999") < t["start"] for p in ps) if ps else None}
    return links


def by_sponsor_interval(rows, stat, draws=1000, seed=7):
    groups: dict = {}
    for r in rows:
        groups.setdefault(r["sponsor"], []).append(r)
    keys = list(groups)
    rng = random.Random(seed)
    vals = []
    for _ in range(draws):
        s = [r for k in (rng.choice(keys) for _ in keys) for r in groups[k]]
        v = stat(s)
        if v is not None:
            vals.append(v)
    vals.sort()
    return [vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]] if vals else None


def rate(rows):
    return sum(r["label_a2"] for r in rows) / len(rows) if rows else None


def main():
    trials = extract()
    links = link(trials)
    (STORE / "phase2_links.json").write_text(json.dumps({"trials": trials, "links": links}))
    base = {r["nct"]: r for r in json.loads((STORE / "trials.json").read_text())}
    rows = []
    for nct, lk in links.items():
        r = base.get(nct)
        if r and r["label_a2"] is not None and r["phase"] in ("3", "2/3"):
            rows.append({**r, **lk})
    res = {"phase3_trials": len(rows), "linked": sum(r["p2_linked"] for r in rows),
           "linked_with_z": sum(r["p2_z"] is not None for r in rows),
           "linked_p2_posted_before_start": sum(bool(r["p2_posted_before_start"]) for r in rows)}
    # 1. Met rate by Phase 2 status, each period.
    t1 = {}
    for period, keep in (("train", lambda r: r["primary_completion"] <= F.SPLIT),
                         ("test", lambda r: r["primary_completion"] > F.SPLIT)):
        xs = [r for r in rows if keep(r)]
        cells = {"p2 met": [r for r in xs if r["p2_met"] is True],
                 "p2 missed": [r for r in xs if r["p2_met"] is False],
                 "no p2 on file": [r for r in xs if not r["p2_linked"]]}
        t1[period] = {k: {"n": len(v), "met_rate": rate(v),
                          "sponsors": len({r["sponsor"] for r in v})} for k, v in cells.items()}
        m, x = cells["p2 met"], cells["p2 missed"]
        if len(m) >= 10 and len(x) >= 10:
            t1[period]["met_minus_missed"] = rate(m) - rate(x)
            t1[period]["interval"] = by_sponsor_interval(
                m + x, lambda s: (rate([r for r in s if r["p2_met"]]) - rate([r for r in s if not r["p2_met"]]))
                if any(r["p2_met"] for r in s) and any(not r["p2_met"] for r in s) else None)
    res["met_rate_by_phase2"] = t1
    # 2. AUC of the Phase 2 strength among linked Phase 3s, test years.
    test_linked = [r for r in rows if r["primary_completion"] > F.SPLIT and r["p2_z"] is not None]
    y = [r["label_a2"] for r in test_linked]
    res["auc_test_linked"] = {"n": len(test_linked), "met_rate": rate(test_linked),
                              "p2_z": F.auc([r["p2_z"] for r in test_linked], y),
                              "p2_effect": F.auc([r["p2_effect"] or 0 for r in test_linked], y),
                              "p2_z_interval": by_sponsor_interval(
                                  test_linked, lambda s: F.auc([r["p2_z"] for r in s], [r["label_a2"] for r in s]))}
    train_linked = [r for r in rows if r["primary_completion"] <= F.SPLIT and r["p2_z"] is not None]
    res["auc_train_linked"] = {"n": len(train_linked),
                               "p2_z": F.auc([r["p2_z"] for r in train_linked], [r["label_a2"] for r in train_linked])}
    # 3. The A2 model with and without the Phase 2 features, Phase 3 and 2/3 only.
    F.LABEL = "label_a2"
    train = [r for r in rows if r["primary_completion"] <= F.SPLIT]
    test = [r for r in rows if r["primary_completion"] > F.SPLIT]
    counts: dict = {}
    for r in train:
        for b in r["branches"] or []:
            counts[b] = counts.get(b, 0) + 1
    branches = sorted(b for b, n in counts.items() if n >= 50)

    def extra(rs):
        return np.array([[float(bool(r["p2_linked"])), float(r["p2_met"] is True),
                          float(r["p2_z"] or 0.0), float(r["p2_effect"] or 0.0)] for r in rs])
    ytr = np.array([r["label_a2"] for r in train], float)
    yte = np.array([r["label_a2"] for r in test], float)
    preds = {}
    for name, with_p2 in (("without", False), ("with", True)):
        Xtr, names = F.design(train, branches)
        Xte, _ = F.design(test, branches)
        if with_p2:
            Xtr, Xte = np.hstack([Xtr, extra(train)]), np.hstack([Xte, extra(test)])
            names = names + ["p2 linked", "p2 met", "p2 z", "p2 effect"]
        Ztr, Zte, mu, sd = F.standardise(Xtr, Xte)
        rng = random.Random(1)
        idx = list(range(len(train)))
        rng.shuffle(idx)
        folds = [idx[i::5] for i in range(5)]
        best = None
        for lam in (1, 10, 100, 1000):
            sc = []
            for f in folds:
                mask = np.ones(len(train), bool)
                mask[f] = False
                w = F.logistic(Ztr[mask], ytr[mask], lam)
                sc.append(F.auc(F.predict(w, Ztr[~mask]), ytr[~mask]))
            if best is None or statistics.mean(sc) > best[1]:
                best = (lam, statistics.mean(sc))
        w = F.logistic(Ztr, ytr, best[0])
        p = F.predict(w, Zte)
        preds[name] = p
        res[f"model_{name}_p2"] = {"penalty": best[0], "auc": F.auc(p, yte),
                                   "brier": float(((p - yte) ** 2).mean()),
                                   "p2_coefficients": {n: float(c) for n, c in zip(names, w[1:]) if n.startswith("p2")}}
    groups: dict = {}
    for i, r in enumerate(test):
        groups.setdefault(r["sponsor"], []).append(i)
    keys = list(groups)
    rng = random.Random(7)
    diffs = []
    for _ in range(1000):
        ii = [i for k in (rng.choice(keys) for _ in keys) for i in groups[k]]
        a1, a0 = F.auc(preds["with"][ii], yte[ii]), F.auc(preds["without"][ii], yte[ii])
        if a1 is not None and a0 is not None:
            diffs.append(a1 - a0)
    diffs.sort()
    res["gain_interval"] = [diffs[int(0.025 * len(diffs))], diffs[int(0.975 * len(diffs)) - 1]]
    res["train"], res["test"] = len(train), len(test)
    res["passes"] = res["gain_interval"][0] > 0
    (STORE / "phase2_results.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    with np.errstate(all="ignore"):
        main()
