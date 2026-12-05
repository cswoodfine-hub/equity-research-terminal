"""Phase 2's model, fitted and tested out of time, as PREREGISTRATION.md (phase 2) states.

Train: trials with label A and a primary completion up to 2018. Test: 2019 to 2023, never
seen by the fit. The baseline is the training met rate by phase and therapeutic area (the
trial's first MeSH branch). The model is an L2-regularised logistic regression, fitted by
Newton's method in numpy, its penalty chosen by five-fold cross-validation inside the
training years only. Reported: AUC and Brier for both, the AUC difference with an interval
from resampling sponsors in the test years, calibration in tenths, and every coefficient.

Writes ``pos/fit_results.json``.
"""

from __future__ import annotations

import json
import math
import random
import sys

import numpy as np

from genetics import STORE, S

SPLIT = "2018-12-31"
MASKS = ("NONE", "SINGLE", "DOUBLE", "TRIPLE", "QUADRUPLE")
PURPOSES = ("TREATMENT", "PREVENTION", "SUPPORTIVE_CARE", "DIAGNOSTIC", "BASIC_SCIENCE", "OTHER")
KINDS = ("survival", "event", "response", "score", "biomarker", "safety", "pk")
ITYPES = ("DRUG", "BIOLOGICAL", "DEVICE", "PROCEDURE", "OTHER", "DIETARY_SUPPLEMENT", "GENETIC", "RADIATION", "BEHAVIORAL", "COMBINATION_PRODUCT")


def area(r):
    return (r["branches"] or ["None"])[0]


def design(rows, branches):
    names = (["phase 2/3", "phase 3", "randomised", "placebo arm", "active comparator", "log arms"]
             + [f"masking {m.lower()}" for m in MASKS[1:]]
             + [f"purpose {p.lower()}" for p in PURPOSES[1:]]
             + [f"intervention {t.lower()}" for t in ITYPES]
             + [f"area {b}" for b in branches] + ["oncology"]
             + [f"endpoint {k}" for k in KINDS]
             + ["sponsor record (logit)", "log sponsor trials", "log drug's earlier trials"])
    X = []
    for r in rows:
        v = [r["phase"] == "2/3", r["phase"] == "3", r["allocation"] == "RANDOMIZED",
             bool(r["placebo"]), bool(r["active_comparator"]), math.log1p(r["arms"] or 0)]
        v += [r["masking"] == m for m in MASKS[1:]]
        v += [r["purpose"] == p for p in PURPOSES[1:]]
        v += [t in (r["intervention_types"] or []) for t in ITYPES]
        v += [b in (r["branches"] or []) for b in branches] + [bool(r["oncology"])]
        v += [k in (r["endpoint_kinds"] or []) for k in KINDS]
        p = r["sponsor_prior_met_rate"]
        v += [math.log(p / (1 - p)), math.log1p(r["sponsor_prior_trials"]), math.log1p(r["drug_prior_trials"])]
        X.append([float(x) for x in v])
    return np.array(X), names


def standardise(Xtr, Xte):
    mu, sd = Xtr.mean(0), Xtr.std(0)
    sd[sd == 0] = 1
    return (Xtr - mu) / sd, (Xte - mu) / sd, mu, sd


def logistic(X, y, lam, iters=50):
    X1 = np.hstack([np.ones((len(X), 1)), X])
    w = np.zeros(X1.shape[1])
    reg = np.eye(X1.shape[1]) * lam
    reg[0, 0] = 0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X1 @ w))
        g = X1.T @ (p - y) + reg @ w
        H = (X1 * (p * (1 - p))[:, None]).T @ X1 + reg
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return w


def predict(w, X):
    return 1 / (1 + np.exp(-(np.hstack([np.ones((len(X), 1)), X]) @ w)))


def auc(p, y):
    """The Mann-Whitney AUC from ranks, ties shared: the same quantity as stats.auc in
    O(n log n), which a thousand resamples of two thousand trials need."""
    p, y = np.asarray(p, float), np.asarray(y, float)
    n1 = y.sum()
    n0 = len(y) - n1
    if n1 == 0 or n0 == 0:
        return None
    order = np.argsort(p, kind="mergesort")
    ranks = np.empty(len(p))
    sp = p[order]
    i = 0
    while i < len(sp):
        j = i
        while j + 1 < len(sp) and sp[j + 1] == sp[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1
        i = j + 1
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def calibration(p, y):
    order = np.argsort(p)
    out = []
    for chunk in np.array_split(order, 10):
        if len(chunk):
            out.append({"n": int(len(chunk)), "predicted": float(p[chunk].mean()), "observed": float(y[chunk].mean())})
    return out


def main():
    rows = [r for r in json.loads((STORE / "trials.json").read_text()) if r["label_a"] is not None]
    train = [r for r in rows if r["primary_completion"] <= SPLIT]
    test = [r for r in rows if r["primary_completion"] > SPLIT]
    counts: dict = {}
    for r in train:
        for b in r["branches"] or []:
            counts[b] = counts.get(b, 0) + 1
    branches = sorted(b for b, n in counts.items() if n >= 100)
    Xtr, names = design(train, branches)
    Xte, _ = design(test, branches)
    ytr = np.array([r["label_a"] for r in train], float)
    yte = np.array([r["label_a"] for r in test], float)
    Ztr, Zte, mu, sd = standardise(Xtr, Xte)
    # The penalty, by five-fold cross-validation inside the training years.
    rng = random.Random(1)
    idx = list(range(len(train)))
    rng.shuffle(idx)
    folds = [idx[i::5] for i in range(5)]
    best = None
    for lam in (0.1, 1, 10, 100, 1000):
        scores = []
        for f in folds:
            mask = np.ones(len(train), bool)
            mask[f] = False
            w = logistic(Ztr[mask], ytr[mask], lam)
            scores.append(auc(predict(w, Ztr[~mask]), ytr[~mask]))
        m = sum(scores) / len(scores)
        if best is None or m > best[1]:
            best = (lam, m)
    lam = best[0]
    w = logistic(Ztr, ytr, lam)
    p_model = predict(w, Zte)
    assert np.isfinite(w).all() and np.isfinite(p_model).all(), "the fit is not finite"
    # The baseline: training met rate by phase and area, shrunk to the phase rate.
    cell, phase_rate = {}, {}
    for r in train:
        cell.setdefault((r["phase"], area(r)), []).append(r["label_a"])
        phase_rate.setdefault(r["phase"], []).append(r["label_a"])
    def base(r):
        c = cell.get((r["phase"], area(r)), [])
        pr = sum(phase_rate[r["phase"]]) / len(phase_rate[r["phase"]])
        return (sum(c) + 10 * pr) / (len(c) + 10)
    p_base = np.array([base(r) for r in test])
    sponsors = [r["sponsor"] for r in test]
    groups: dict = {}
    for i, s in enumerate(sponsors):
        groups.setdefault(s, []).append(i)
    keys = list(groups)
    rng2 = random.Random(7)
    diffs = []
    for _ in range(1000):
        ii = [i for k in (rng2.choice(keys) for _ in keys) for i in groups[k]]
        a1, a0 = auc(p_model[ii], yte[ii]), auc(p_base[ii], yte[ii])
        if a1 is not None and a0 is not None:
            diffs.append(a1 - a0)
    diffs.sort()
    cal = calibration(p_model, yte)
    res = {"train": len(train), "test": len(test), "train_met": float(ytr.mean()), "test_met": float(yte.mean()),
           "penalty": lam, "cv_auc": best[1],
           "model": {"auc": auc(p_model, yte), "brier": float(((p_model - yte) ** 2).mean())},
           "baseline": {"auc": auc(p_base, yte), "brier": float(((p_base - yte) ** 2).mean())},
           "flat_brier": float(((ytr.mean() - yte) ** 2).mean()),
           "auc_difference_interval": [diffs[int(0.025 * len(diffs))], diffs[int(0.975 * len(diffs)) - 1]],
           "calibration": cal,
           "calibration_within_5_points": all(abs(c["predicted"] - c["observed"]) <= 0.05 for c in cal if c["n"] >= 50),
           "coefficients": sorted(({"feature": n, "per_sd": float(c)} for n, c in zip(names, w[1:])),
                                  key=lambda x: -abs(x["per_sd"]))}
    res["passes"] = bool(res["model"]["auc"] > res["baseline"]["auc"] and res["auc_difference_interval"][0] > 0
                         and res["calibration_within_5_points"])
    (STORE / "fit_results.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k not in ("coefficients", "calibration")}, indent=1))
    print("calibration:", [(round(c["predicted"], 2), round(c["observed"], 2), c["n"]) for c in cal])
    for c in res["coefficients"][:15]:
        print(f'  {c["feature"]:45} {c["per_sd"]:+.3f}')


if __name__ == "__main__":
    # numpy 2.0 with macOS's Accelerate raises spurious floating-point warnings in matrix
    # products even on random data; the results are checked finite instead.
    with np.errstate(all="ignore"):
        main()
