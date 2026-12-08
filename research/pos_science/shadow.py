"""Shadow mode (PREREGISTRATION.md, round two): the refitted model on the book's pending gates.

``python shadow.py`` reads the newest gate calls that name their deciding trial by NCT
number, fetches each trial's registry record (public, cached in ``pos/shadow_ctgov``),
builds its features exactly as the training rows were built (the sponsor's record and the
drug's history from trials that completed or started before this one began), and appends
one prediction a trial a model a day to ``pos/shadow.ndjson``, beside the book's own odds
for the gate. Nothing is written to the book.

``python shadow.py score`` joins each prediction to the book's resolution of the readout
(met or missed) and reports AUC and Brier for the model and for the book's odds once 50
are resolved, the test the round two registration names. Until then it counts.

The model predicts the first comparison against control meeting its primary endpoint
(label A2). The book's gate odds are the chance the step passes, which for a Phase 3 gate
includes the filing: the two are set side by side as rankings, and the book's figure is
kept as it was recorded.
"""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import sys
import time
import urllib.request

import numpy as np

import build_dataset as B
import fit as F
from genetics import ROOT, STORE, OpenTargets
from genetics_registry import targets_for

CTGOV = "https://clinicaltrials.gov/api/v2/studies/{nct}?fields=protocolSection,derivedSection"
LEDGER = STORE / "shadow.ndjson"
MODELS = ("a2", "a2_genetics")
SCORE_AT = 50


def study(nct: str) -> dict | None:
    folder = STORE / "shadow_ctgov"
    folder.mkdir(exist_ok=True)
    path = folder / f"{nct}.json"
    if path.exists():
        return json.loads(path.read_text())
    for attempt in range(4):
        try:
            body = urllib.request.urlopen(urllib.request.Request(
                CTGOV.format(nct=nct), headers={"User-Agent": "novatalis-lens-research"}),
                timeout=60).read().decode()
            break
        except Exception:                                    # noqa: BLE001
            time.sleep(2 ** attempt)
    else:
        return None
    path.write_text(body)
    time.sleep(0.3)
    return json.loads(body)


def history(rows: list) -> dict:
    """Per sponsor, its trials' (completion, start, A, A2); per drug name, start dates."""
    sponsors: dict = {}
    drugs: dict = {}
    for r in rows:
        sponsors.setdefault(r["sponsor"], []).append(
            (r["primary_completion"], r["start"], r["label_a"], r["label_a2"]))
        for n in r["interventions"]:
            drugs.setdefault(n, []).append(r["start"])
    return {"sponsors": sponsors, "drugs": drugs}


def features(row: dict, hist: dict) -> dict:
    own = hist["sponsors"].get(row["sponsor"], [])
    done = [x for x in own if x[0] < row["start"]]
    for key, i in (("sponsor_prior_met_rate", 2), ("sponsor_prior_met_rate_a2", 3)):
        met = sum(1 for x in done if x[i] == 1)
        n = sum(1 for x in done if x[i] is not None)
        row[key] = (met + 1) / (n + 2)
    row["sponsor_prior_trials"] = sum(1 for x in own if x[1] < row["start"])
    row["drug_prior_trials"] = max((sum(1 for d in hist["drugs"].get(n, []) if d < row["start"])
                                    for n in row["interventions"]), default=0)
    return row


def genetic(ot: OpenTargets, row: dict, memo: dict):
    targets = sorted({t for n in row["interventions"] for t in targets_for(ot, n, memo)})
    mapped = ot.diseases(row["conditions"][:25]) if row["conditions"] else {}
    ids = sorted({v["id"] for v in mapped.values()})
    if not (targets and ids):
        return None
    got = [v for t, _ in targets for v in ot.genetic(t, ids).values()]
    return max((v["genetic"] for v in got), default=0.0)


def predict(model: dict, row: dict, g) -> tuple:
    F.LABEL = model["label"]
    F.GENETICS = {row["nct"]: {"genetic": g}} if model["genetics"] else None
    X, names = F.design([row], model["branches"])
    assert names == model["names"], "the model's features and these differ"
    Z = (X - np.array(model["mu"])) / np.array(model["sd"])
    z = float((np.hstack([np.ones((1, 1)), Z]) @ np.array(model["w"]))[0])
    return 1 / (1 + np.exp(-z)), 1 / (1 + np.exp(-(z + model["intercept_shift"])))


def run(book: str):
    today = dt.date.today().isoformat()
    models = {m: json.loads((STORE / f"model_{m}.json").read_text())
              for m in MODELS if (STORE / f"model_{m}.json").exists()}
    if not models:
        raise SystemExit("no round two model on file: run fit.py a2 first")
    seen = set()
    if LEDGER.exists():
        for line in LEDGER.read_text().splitlines():
            e = json.loads(line)
            seen.add((e["as_of"], e["nct"], e["model"]))
    conn = sqlite3.connect(book)
    conn.row_factory = sqlite3.Row
    last = conn.execute("SELECT MAX(as_of) FROM gate_calls").fetchone()[0]
    gates = [dict(r) for r in conn.execute(
        """SELECT catalyst_id, ticker, asset_name, gate, trial, expected_date, p_gate, pos_now
             FROM gate_calls WHERE as_of = ? AND trial LIKE 'NCT%' ORDER BY ticker, trial""",
        (last,))]
    conn.close()
    hist = history(json.loads((STORE / "trials.json").read_text()))
    ot, memo = OpenTargets(), {}
    out, skipped = [], {}
    with np.errstate(all="ignore"):
        for gate in gates:
            s = study(gate["trial"])
            row = B.row(s) if s else None
            if row is None or not row["start"]:
                skipped[gate["trial"]] = "no registry record or no drug intervention"
                continue
            row = features(row, hist)
            g = genetic(ot, row, memo) if any(m["genetics"] for m in models.values()) else None
            for name, model in models.items():
                if (today, gate["trial"], name) in seen:
                    continue
                p, p_shift = predict(model, row, g)
                out.append({"as_of": today, "nct": gate["trial"], "model": name,
                            "p_model": round(float(p), 4), "p_model_recalibrated": round(float(p_shift), 4),
                            "genetic": g, "phase": row["phase"], "sponsor": row["sponsor"],
                            "catalyst_id": gate["catalyst_id"], "ticker": gate["ticker"],
                            "asset": gate["asset_name"], "gate": gate["gate"],
                            "expected_date": gate["expected_date"], "book_call_date": last,
                            "book_p_gate": gate["p_gate"], "book_pos_now": gate["pos_now"]})
    with LEDGER.open("a") as f:
        for e in out:
            f.write(json.dumps(e) + "\n")
    print(json.dumps({"call_date": last, "gates_naming_a_trial": len(gates),
                      "predictions_written": len(out), "skipped": len(skipped),
                      "models": sorted(models)}, indent=1))
    return out


def score(book: str):
    if not LEDGER.exists():
        raise SystemExit("no shadow predictions on file")
    rows = [json.loads(x) for x in LEDGER.read_text().splitlines()]
    conn = sqlite3.connect(book)
    status = {r[0]: r[1] for r in conn.execute("SELECT id, status FROM catalysts")}
    conn.close()
    res = {}
    for name in sorted({r["model"] for r in rows}):
        first: dict = {}
        for r in rows:
            if r["model"] == name:
                first.setdefault((r["nct"], r["catalyst_id"]), r)   # the earliest read counts
        done = [(r, status.get(r["catalyst_id"])) for r in first.values()
                if status.get(r["catalyst_id"]) in ("met", "missed")]
        part = {"predicted": len(first), "resolved": len(done)}
        if len(done) >= SCORE_AT:
            y = [1.0 if s == "met" else 0.0 for _, s in done]
            for key in ("p_model", "p_model_recalibrated", "book_p_gate"):
                p = [r[key] for r, _ in done]
                part[key] = {"auc": F.auc(p, y), "brier": float(np.mean((np.array(p) - np.array(y)) ** 2))}
        else:
            part["verdict"] = f"too few to say: {len(done)} resolved against the {SCORE_AT} registered"
        res[name] = part
    print(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    book = str(ROOT / "backend" / "er_tool.db")
    if len(sys.argv) > 1 and sys.argv[1] == "score":
        score(book)
    else:
        run(book)
