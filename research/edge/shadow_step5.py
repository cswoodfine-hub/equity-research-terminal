"""Plan step 5: readout-specific odds in shadow mode (A4, A5, A6, A7).

Registered in research/edge/PREREGISTRATION.md ("Step 5") before this was run. For every
pending gate in the newest committed gate record, logs each shadow forecaster beside the
book's live odds, dated, to research/edge/shadow_ledger.ndjson. Nothing is written to the
book. ``score`` reports how many logged gates have resolved since 7 December 2026 and,
from the first look (50 Phase 3 readouts), the registered scores.

    backend/.venv/bin/python research/edge/shadow_step5.py           # log today
    backend/.venv/bin/python research/edge/shadow_step5.py score     # count and score
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(1, str(ROOT / "research" / "pos_science"))

import db  # noqa: E402
from build_dataset import CONTROL_ARMS  # noqa: E402
from genetics_registry import clean_names  # noqa: E402
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import ledger_io  # noqa: E402

_spec = importlib.util.spec_from_file_location("edge_labels", HERE / "labels.py")
L = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(L)

POS = pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens" / "pos"
LEDGER = HERE / "shadow_ledger.ndjson"
REGISTERED = "2026-12-07"
FLAT = 0.824
RECAL = (0.939, 1.669)                     # step 2: intercept, slope on logit(p)
SHRINK = 1 / 1.7                           # van Zwet: exaggeration of a just-significant z
Z_CRIT = 1.96
FIRST_CYCLE = 0.50 / 0.735                 # Sacks 2014: first-cycle over eventual approval
RESUBMISSION = 0.47
ADCOM = {"positive": 0.97, "negative": 0.33}   # Daval 2023; no votes on file yet
REGULATORY = ("PDUFA", "regulatory decision")
SCORE_LOOKS = (50, 100, 150)


def _expit(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def _logit(p: float) -> float:
    p = min(max(p, 0.01), 0.99)
    return math.log(p / (1 - p))


def _phi(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def calls() -> tuple:
    rows = ledger_io.history("gate_calls.ndjson")
    last = max(r["as_of"] for r in rows)
    return last, [r for r in rows if r["as_of"] == last]


def study(nct: str) -> dict | None:
    path = POS / "shadow_ctgov" / f"{nct}.json"
    return json.loads(path.read_text()) if path.exists() else None


def experimental(s: dict) -> tuple:
    """(experimental drug names, control drug names), as phase2_evidence.drugs reads them."""
    mod = (s.get("protocolSection") or {}).get("armsInterventionsModule") or {}
    kinds = {(i.get("name") or "").strip().lower(): i.get("type")
             for i in mod.get("interventions") or []}
    exp, ctl = set(), set()
    for a in mod.get("armGroups") or []:
        for full in a.get("interventionNames") or []:
            kind, _, name = full.partition(": ")
            if kind.upper() not in ("DRUG", "BIOLOGICAL") and \
                    kinds.get(name.lower()) not in ("DRUG", "BIOLOGICAL"):
                continue
            names = set(clean_names(name or full))
            if a.get("type") == "EXPERIMENTAL":
                exp |= names
            elif a.get("type") in CONTROL_ARMS:
                ctl |= names
    return exp - ctl, ctl


def assurance(nct: str, phase2: dict, today: str) -> dict:
    """S1: the drug's largest posted Phase 2, shrunk and carried to this trial's size."""
    s = study(nct)
    if s is None:
        return {"s1": None, "s1_why": "no registry record cached for the trial"}
    exp, _ctl = experimental(s)
    n3 = (((s.get("protocolSection") or {}).get("designModule") or {})
          .get("enrollmentInfo") or {}).get("count")
    if not exp or not n3:
        return {"s1": None, "s1_why": "no experimental drug or enrolment on the record"}
    found = [(k, t) for k, t in phase2.items()
             if t["phase"] == "2" and t.get("z") is not None and t.get("enrol")
             and (t.get("posted") or "9999") <= today and set(t["exp"]) & exp
             and not (set(t["ctl"]) & exp)]
    if not found:
        return {"s1": None, "s1_why": "no Phase 2 of the drug with a posted first comparison"}
    k, t = max(found, key=lambda kt: kt[1]["enrol"])
    ratio = n3 / t["enrol"]
    mean = SHRINK * t["z"] * math.sqrt(ratio)
    sd = math.sqrt(1 + SHRINK * SHRINK * ratio)
    return {"s1": _phi((mean - Z_CRIT) / sd), "s1_phase2": k, "s1_z2": t["z"],
            "s1_n2": t["enrol"], "s1_n3": n3, "s1_why": None}


def regulatory(conn, call: dict, book_p: float | None) -> dict:
    """S2 for an FDA decision: first cycle, or a resubmission after a complete response."""
    if book_p is None:
        return {"s2": None, "s2_state": "no book odds"}
    prior = conn.execute(
        "SELECT COUNT(*) FROM catalysts WHERE asset_id = ? AND catalyst_type IN (?, ?)"
        " AND status = 'missed'", (call["asset_id"], *REGULATORY)).fetchone()[0]
    if prior:
        return {"s2": RESUBMISSION, "s2_state": "resubmission after a complete response"}
    return {"s2": book_p * FIRST_CYCLE, "s2_state": "first cycle"}


def feature_model() -> dict:
    """S3: the newest a2 prediction a trial from the registry model's own shadow ledger."""
    out: dict = {}
    path = POS / "shadow.ndjson"
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("model") != "a2":
            continue
        if r["nct"] not in out or r["as_of"] >= out[r["nct"]]["as_of"]:
            out[r["nct"]] = r
    return out


def log() -> dict:
    run = dt.date.today().isoformat()
    call_day, rows = calls()
    phase2 = json.loads((POS / "phase2_links.json").read_text())["trials"]
    model = feature_model()
    conn = db.get_connection()
    kinds = {r["id"]: r["catalyst_type"] for r in conn.execute(
        "SELECT id, catalyst_type FROM catalysts")}
    counts = {"gates": len(rows), "s0": 0, "s1": 0, "s2": 0, "s3": 0, "written": 0}
    out = []
    for c in rows:
        cid = c.get("catalyst_id")
        if cid is None:
            continue
        book_p = c.get("p_gate") if c.get("p_gate") is not None else c.get("pos_now")
        trial = c.get("trial") if (c.get("trial") or "").startswith("NCT") else None
        kind = kinds.get(cid)
        row = {"run": run, "call_as_of": call_day, "catalyst_id": cid,
               "ticker": c["ticker"], "asset_id": c.get("asset_id"),
               "asset": c.get("asset_name"), "gate": c.get("gate"),
               "catalyst_type": kind, "trial": trial,
               "expected_date": c.get("expected_date"), "book_p": book_p,
               "flat": FLAT, "s0": None, "s1": None, "s2": None, "s3": None}
        if c.get("gate") == "p3_to_nda" and book_p is not None:
            row["s0"] = _expit(RECAL[0] + RECAL[1] * _logit(book_p))
            if trial:
                row.update(assurance(trial, phase2, run))
        if kind in REGULATORY:
            row.update(regulatory(conn, c, book_p))
        if trial and trial in model:
            m = model[trial]
            row.update(s3=m.get("p_model_recalibrated"), s3_as_of=m["as_of"])
        for k in ("s0", "s1", "s2", "s3"):
            counts[k] += row.get(k) is not None
        out.append(row)
    # A row stands until a later one replaces it, so only a change is written.
    counts["written"] = ledger_io.append_changed(LEDGER, out, "catalyst_id",
                                                 ignore=("run", "call_as_of", "s3_as_of"))
    conn.close()
    return {"run": run, "call_day": call_day, **counts}


def score() -> dict:
    """Count the logged gates resolved after the registration; the scores come at 50.

    A gate counts where its event fell after the registration day, and it is scored on
    its newest row logged strictly before the day of the event (``ledger_io.in_force``).
    ``too_late`` counts the resolved gates whose every row was logged on or after that
    day: the book caught up with the result after the news, and a row written in between
    is no forecast of it."""
    if not LEDGER.exists():
        return {"resolved": 0}
    logged: dict = {}
    for line in LEDGER.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            logged.setdefault(r["catalyst_id"], []).append(r)
    conn = db.get_connection()
    try:
        outcomes = ledger_io.outcomes(conn)
        kinds = {r["id"]: r["catalyst_type"] for r in conn.execute(
            "SELECT id, catalyst_type FROM catalysts")}
    finally:
        conn.close()
    resolved, too_late = [], 0
    for cid, rs in logged.items():
        outcome = outcomes.get(cid)
        if outcome is None or outcome["date"] <= REGISTERED:
            continue
        # The forecast in force: the newest row logged before the day of the result.
        row = ledger_io.in_force(rs, outcome)
        if row is None:
            too_late += 1
            continue
        resolved.append({"catalyst_id": cid,
                         "status": "met" if outcome["passed"] else "missed",
                         "event_date": outcome["date"], "type": kinds.get(cid),
                         "logged": row})
    phase3 = [r for r in resolved if r["logged"]["gate"] == "p3_to_nda"]
    out = {"resolved": len(resolved), "phase3_resolved": len(phase3),
           "logged_too_late": too_late,
           "next_look": next((n for n in SCORE_LOOKS if len(phase3) < n), None)}
    return out


if __name__ == "__main__":
    print(json.dumps(score() if "score" in sys.argv else log(), indent=1, default=float))
