"""Shadow mode widened (PREREGISTRATION.md, round three): the A2 model on every controlled
industry trial that completed from June 2025 to November 2026 and has posted no results.

``python shadow_wide.py`` fetches the trials (``pos/wide_ctgov``), predicts each once and
appends to ``pos/shadow_wide.ndjson``. ``python shadow_wide.py score`` fetches the predicted
trials' records afresh, labels those whose results first posted after the prediction, and
scores the model against the baseline once 200 have resolved.
"""

from __future__ import annotations

import datetime as dt
import gzip
import json
import random
import sys
import time
import urllib.parse
import urllib.request

import numpy as np

import build_dataset as B
import fit as F
from genetics import STORE
from shadow import features, history, predict

DIR = STORE / "wide_ctgov"
LEDGER = STORE / "shadow_wide.ndjson"
ADV = ("AREA[StudyType]INTERVENTIONAL AND AREA[LeadSponsorClass]INDUSTRY AND "
       "AREA[PrimaryCompletionDate]RANGE[2025-06-01,2026-11-30] AND "
       "(AREA[Phase]PHASE2 OR AREA[Phase]PHASE3)")
FIELDS = "protocolSection,derivedSection,hasResults,resultsSection.outcomeMeasuresModule"
API = "https://clinicaltrials.gov/api/v2/studies?"
SCORE_AT = 200


def get(q: dict) -> dict:
    url = API + urllib.parse.urlencode(q)
    for attempt in range(6):
        try:
            return json.loads(urllib.request.urlopen(urllib.request.Request(
                url, headers={"User-Agent": "novatalis-lens-research"}), timeout=120).read().decode())
        except Exception:                                    # noqa: BLE001
            time.sleep(2 ** attempt * 2)
    raise SystemExit("the registry did not answer")


def fetch(stamp: str) -> list:
    folder = DIR / stamp
    folder.mkdir(parents=True, exist_ok=True)
    pages = sorted(folder.glob("page_*.json.gz"))
    token, n = None, len(pages)
    if pages:
        token = json.loads(gzip.open(pages[-1]).read()).get("nextPageToken")
    while n == 0 or token:
        q = {"filter.advanced": ADV, "pageSize": 200, "fields": FIELDS}
        if token:
            q["pageToken"] = token
        d = get(q)
        with gzip.open(folder / f"page_{n:04d}.json.gz", "wt") as f:
            json.dump({"studies": d.get("studies") or [], "nextPageToken": d.get("nextPageToken")}, f)
        n += 1
        token = d.get("nextPageToken")
        time.sleep(0.4)
    out = []
    for p in sorted(folder.glob("page_*.json.gz")):
        out += json.loads(gzip.open(p).read()).get("studies") or []
    return out


def controlled(s) -> bool:
    arms = ((s.get("protocolSection") or {}).get("armsInterventionsModule") or {}).get("armGroups") or []
    return any(a.get("type") in B.CONTROL_ARMS for a in arms)


def baseline():
    train = [r for r in json.loads((STORE / "trials.json").read_text())
             if r["label_a2"] is not None and r["primary_completion"] <= F.SPLIT]
    cell, phase = {}, {}
    for r in train:
        cell.setdefault((r["phase"], F.area(r)), []).append(r["label_a2"])
        phase.setdefault(r["phase"], []).append(r["label_a2"])

    def base(r):
        c = cell.get((r["phase"], F.area(r)), [])
        pr = sum(phase[r["phase"]]) / len(phase[r["phase"]])
        return (sum(c) + 10 * pr) / (len(c) + 10)
    return base


def run():
    today = dt.date.today().isoformat()
    studies = fetch(today)
    model = json.loads((STORE / "model_a2.json").read_text())
    hist = history(json.loads((STORE / "trials.json").read_text()))
    base = baseline()
    seen = set()
    if LEDGER.exists():
        seen = {json.loads(x)["nct"] for x in LEDGER.read_text().splitlines()}
    counts = {"fetched": len(studies), "with_results": 0, "no_control": 0, "no_drug": 0, "predicted": 0}
    out = []
    with np.errstate(all="ignore"):
        for s in studies:
            if s.get("hasResults"):
                counts["with_results"] += 1
                continue
            if not controlled(s):
                counts["no_control"] += 1
                continue
            row = B.row(s)
            if row is None or not row["start"]:
                counts["no_drug"] += 1
                continue
            if row["nct"] in seen:
                continue
            row = features(row, hist)
            p, p_shift = predict(model, row, None)
            out.append({"as_of": today, "nct": row["nct"], "phase": row["phase"], "sponsor": row["sponsor"],
                        "primary_completion": row["primary_completion"], "area": F.area(row),
                        "p_model": round(float(p), 4), "p_model_recalibrated": round(float(p_shift), 4),
                        "p_baseline": round(float(base(row)), 4)})
    counts["predicted"] = len(out)
    with LEDGER.open("a") as f:
        for e in out:
            f.write(json.dumps(e) + "\n")
    print(json.dumps(counts, indent=1))
    if out:
        print("median model", float(np.median([e["p_model"] for e in out])),
              "median baseline", float(np.median([e["p_baseline"] for e in out])),
              "sponsors", len({e["sponsor"] for e in out}))


def score():
    rows = {json.loads(x)["nct"]: json.loads(x) for x in LEDGER.read_text().splitlines()}
    ncts = sorted(rows)
    labels = {}
    for i in range(0, len(ncts), 100):
        d = get({"filter.ids": ",".join(ncts[i:i + 100]), "pageSize": 100, "fields": FIELDS + ",protocolSection.statusModule"})
        for s in d.get("studies") or []:
            nct = s["protocolSection"]["identificationModule"]["nctId"]
            posted = ((s["protocolSection"].get("statusModule") or {}).get("resultsFirstPostDateStruct") or {}).get("date")
            if s.get("hasResults") and posted and posted > rows[nct]["as_of"]:
                labels[nct] = B.label_a2(s)
        time.sleep(0.4)
    done = [(rows[n], y) for n, y in labels.items() if y is not None]
    res = {"predicted": len(rows), "results_posted": len(labels), "resolved_a2": len(done),
           "sponsors": len({r["sponsor"] for r, _ in done})}
    if len(done) >= SCORE_AT:
        y = np.array([v for _, v in done], float)
        pm = np.array([r["p_model"] for r, _ in done])
        pb = np.array([r["p_baseline"] for r, _ in done])
        groups: dict = {}
        for i, (r, _) in enumerate(done):
            groups.setdefault(r["sponsor"], []).append(i)
        keys, rng, diffs = list(groups), random.Random(7), []
        for _ in range(1000):
            ii = [i for k in (rng.choice(keys) for _ in keys) for i in groups[k]]
            a1, a0 = F.auc(pm[ii], y[ii]), F.auc(pb[ii], y[ii])
            if a1 is not None and a0 is not None:
                diffs.append(a1 - a0)
        diffs.sort()
        res.update(met_rate=float(y.mean()), auc_model=F.auc(pm, y), auc_baseline=F.auc(pb, y),
                   brier_model=float(((pm - y) ** 2).mean()), brier_baseline=float(((pb - y) ** 2).mean()),
                   gain_interval=[diffs[25], diffs[974]], passes=diffs[25] > 0)
    else:
        res["verdict"] = f"too few to say: {len(done)} resolved against the {SCORE_AT} registered"
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    score() if sys.argv[1:2] == ["score"] else run()
