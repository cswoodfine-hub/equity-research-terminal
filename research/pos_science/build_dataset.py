"""Phase 2's dataset: one row per trial, labels from the results, features from the start.

As PREREGISTRATION.md (phase 2) states it. Reads ``pos/ctgov/page_*.json.gz``; writes
``pos/trials.json``: per trial its identifiers, dates, labels (A from the primary
analyses' p-values, B from a stop for lack of efficacy), and the start-time features.
The sponsor's record and the intervention's earlier trials are computed in date order, so
each trial sees only trials that had completed (or started) before it began.
"""

from __future__ import annotations

import gzip
import json
import math
import re

from genetics import STORE

DIR = STORE / "ctgov"
EFFICACY = re.compile(r"futil|efficac|lack of (?:benefit|effect)|did not meet|not meet|primary endpoint", re.I)
P = re.compile(r"^\s*([<>≤≥]=?)?\s*([0-9]*\.?[0-9]+(?:[eE]-?\d+)?)")
# The top-level MeSH disease categories, the first found being a trial's primary area.
AREAS = ("Neoplasms", "Infections", "Nervous System Diseases", "Mental Disorders",
         "Cardiovascular Diseases", "Respiratory Tract Diseases", "Digestive System Diseases",
         "Nutritional and Metabolic Diseases", "Endocrine System Diseases", "Immune System Diseases",
         "Skin and Connective Tissue Diseases", "Musculoskeletal Diseases", "Eye Diseases",
         "Hemic and Lymphatic Diseases", "Female Urogenital Diseases and Pregnancy Complications",
         "Male Urogenital Diseases", "Urogenital Diseases",
         "Congenital, Hereditary, and Neonatal Diseases and Abnormalities",
         "Otorhinolaryngologic Diseases", "Stomatognathic Diseases", "Wounds and Injuries",
         "Chemically-Induced Disorders", "Pathological Conditions, Signs and Symptoms")
KINDS = (("survival", r"surviv|mortality|death"), ("event", r"event|time to|relapse|exacerbation|progression"),
         ("response", r"response|remission|cure|clearance|responder"),
         ("score", r"score|scale|index|questionnaire|change from baseline in (?!.*level)"),
         ("biomarker", r"level|concentration|hba1c|ldl|viral load|count|ratio|clearance rate"),
         ("safety", r"adverse|safety|tolerab"), ("pk", r"pharmacokinetic|auc|cmax|exposure"))


def _p(text):
    m = P.match(str(text or ""))
    if not m:
        return None
    sign, v = m.group(1) or "", float(m.group(2))
    return v, sign


def label_a(study) -> int | None:
    oms = (((study.get("resultsSection") or {}).get("outcomeMeasuresModule") or {}).get("outcomeMeasures")) or []
    seen = []
    for om in oms:
        if om.get("type") != "PRIMARY":
            continue
        for an in om.get("analyses") or []:
            got = _p(an.get("pValue"))
            if got is None:
                continue
            v, sign = got
            if sign.startswith(">"):
                # "> x" with x at or above 0.05 is a miss; with x below it, it says nothing.
                if v >= 0.05:
                    seen.append(False)
                continue
            seen.append(v <= 0.05)
    seen = [s for s in seen if s is not None]
    if not seen:
        return None
    return 1 if any(seen) else 0


def _date(s):
    return (s or "")[:10] if s else None


def row(study) -> dict | None:
    ps = study.get("protocolSection") or {}
    ident = ps.get("identificationModule") or {}
    status = ps.get("statusModule") or {}
    design = ps.get("designModule") or {}
    arms = ps.get("armsInterventionsModule") or {}
    sponsor = ((ps.get("sponsorCollaboratorsModule") or {}).get("leadSponsor") or {}).get("name")
    phases = design.get("phases") or []
    phase = "2/3" if ("PHASE2" in phases and "PHASE3" in phases) else ("3" if "PHASE3" in phases else "2")
    info = design.get("designInfo") or {}
    arm_types = [a.get("type") for a in arms.get("armGroups") or []]
    itypes = sorted({i.get("type") for i in arms.get("interventions") or [] if i.get("type")})
    inames = sorted({(i.get("name") or "").strip().lower() for i in arms.get("interventions") or []
                     if i.get("type") in ("DRUG", "BIOLOGICAL") and i.get("name")})
    if not inames:
        return None
    prim = " ".join((o.get("measure") or "") + " " + (o.get("timeFrame") or "")
                    for o in (ps.get("outcomesModule") or {}).get("primaryOutcomes") or [])
    kinds = [k for k, rx in KINDS if re.search(rx, prim, re.I)]
    cbm = (study.get("derivedSection") or {}).get("conditionBrowseModule") or {}
    terms = {m.get("term") for m in (cbm.get("meshes") or []) + (cbm.get("ancestors") or [])}
    branches = [b for b in AREAS if b in terms]
    a = label_a(study)
    why = status.get("whyStopped") or ""
    b = 0 if (status.get("overallStatus") == "TERMINATED" and EFFICACY.search(why)) else (a if a == 1 else None)
    return {"nct": ident.get("nctId"), "sponsor": sponsor, "phase": phase,
            "start": _date((status.get("startDateStruct") or {}).get("date")),
            "primary_completion": _date((status.get("primaryCompletionDateStruct") or {}).get("date")),
            "status": status.get("overallStatus"), "why_stopped": why or None,
            "allocation": info.get("allocation"), "masking": (info.get("maskingInfo") or {}).get("masking"),
            "purpose": info.get("primaryPurpose"), "model": info.get("interventionModel"),
            "arms": len(arm_types), "placebo": "PLACEBO_COMPARATOR" in arm_types,
            "active_comparator": "ACTIVE_COMPARATOR" in arm_types,
            "intervention_types": itypes, "interventions": inames,
            "conditions": (ps.get("conditionsModule") or {}).get("conditions") or [],
            "branches": branches, "oncology": any("Neoplasm" in (b or "") for b in branches),
            "endpoint_kinds": kinds, "label_a": a, "label_b": b, "has_results": study.get("hasResults")}


def main():
    rows = []
    for f in sorted(DIR.glob("page_*.json.gz")):
        for s in json.loads(gzip.open(f).read()).get("studies") or []:
            r = row(s)
            if r and r["start"] and r["primary_completion"]:
                rows.append(r)
    rows.sort(key=lambda r: r["start"])
    # Point-in-time sponsor and intervention history, by start date.
    done_by_sponsor: dict = {}
    for r in rows:
        prior = [x for x in done_by_sponsor.get(r["sponsor"], []) if x[0] < r["start"]]
        met = sum(1 for _, a in prior if a == 1)
        n = sum(1 for _, a in prior if a is not None)
        r["sponsor_prior_labelled"] = n
        r["sponsor_prior_met_rate"] = (met + 1) / (n + 2)
        done_by_sponsor.setdefault(r["sponsor"], []).append((r["primary_completion"], r["label_a"]))
    started_by_sponsor: dict = {}
    seen_drug: dict = {}
    for r in rows:
        r["sponsor_prior_trials"] = started_by_sponsor.get(r["sponsor"], 0)
        started_by_sponsor[r["sponsor"]] = r["sponsor_prior_trials"] + 1
        r["drug_prior_trials"] = max((seen_drug.get(n, 0) for n in r["interventions"]), default=0)
        for n in r["interventions"]:
            seen_drug[n] = seen_drug.get(n, 0) + 1
    (STORE / "trials.json").write_text(json.dumps(rows))
    lab = [r for r in rows if r["label_a"] is not None]
    print("trials", len(rows), "| label A", len(lab), "met", sum(r["label_a"] for r in lab),
          "| label B", sum(r["label_b"] is not None for r in rows),
          "| train (pc <= 2018)", sum(1 for r in lab if r["primary_completion"] <= "2018-12-31"),
          "| test", sum(1 for r in lab if r["primary_completion"] > "2018-12-31"))


if __name__ == "__main__":
    main()
