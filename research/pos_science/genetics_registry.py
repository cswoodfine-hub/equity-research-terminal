"""Round two's genetic support feature for every A2 trial (PREREGISTRATION.md, round two).

For each trial: its drug and biologic interventions to targets, its conditions to
diseases, and the largest germline genetic association score across the pairs.

- **A name.** Doses, forms and strengths are taken off ("0.5% roflumilast cream" is
  roflumilast) and each bracketed name is tried too. Placebo, saline, vehicle and sham
  are not drugs.
- **Targets.** Open Targets' drug index, the top hit accepted only where its name and the
  cleaned name contain one another (the search is fuzzy). Otherwise ChEMBL's molecule
  search, accepted only where the molecule's preferred name or one of its synonyms is the
  cleaned name exactly (company codes such as GSK1278863 resolve here), then the
  molecule's mechanism targets in Open Targets and, failing those, its measured activity
  (pChEMBL of 7 or more, within one log unit of its best: genetics_robust.by_activity).
- **Diseases.** Open Targets' exact-name mapping of each condition, as in phase 1.

Every answer is cached in ``pos/cache.db``; a rerun asks nothing twice. Writes
``pos/trial_genetics.json``: {nct: {"targets", "diseases", "genetic", "somatic"}}.

Not point in time: Open Targets' genetic evidence is today's, so a trial that started in
2010 is scored with associations published since. Phase 1 had the same limit; the
feature cannot have seen the trial's own result, because only the genetic association
datatype is read and it is built from population genetics, not drug trials.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse

from genetics import STORE, OpenTargets
from genetics_robust import CHEMBL, chembl_get, target_symbol

NOT_DRUG = re.compile(r"placebo|saline|vehicle|\bsham\b|sodium chloride|standard of care|"
                      r"best supportive|matching|dummy", re.I)
DOSE = re.compile(r"\b\d+(?:[.,]\d+)?\s*(?:%|(?:mg/kg|mg/m2|mg|mcg|µg|ug|ml|g|iu|units?|"
                  r"w/w|w/v|mmol|nmol)\b)", re.I)
FORM = re.compile(r"\b(?:tablets?|capsules?|injections?|injectable|infusion|cream|gel|"
                  r"ointment|lotion|foam|solution|suspension|ophthalmic|eye drops?|drops|"
                  r"oral|topical|intravenous|iv|subcutaneous|sc|extended[- ]release|er|xr|"
                  r"film[- ]coated|nasal spray|spray|inhalation|inhaler|patch|"
                  r"powder|for|of|qd|bid|tid|once daily|twice daily|daily|weekly|dose|"
                  r"high|low|plus|and|with|to|soc|sodium|hydrochloride|hcl)\b|[+/]", re.I)


def clean_names(name: str) -> list:
    if NOT_DRUG.search(name):
        return []
    out = []
    for part in [re.sub(r"\(.*?\)", " ", name)] + re.findall(r"\(([^)]+)\)", name):
        t = DOSE.sub(" ", part)
        t = FORM.sub(" ", t)
        t = re.sub(r"[^A-Za-z0-9\- ]+", " ", t)
        t = re.sub(r"(?<![A-Za-z0-9-])\d+(?![A-Za-z0-9-])", " ", t)
        t = re.sub(r"\s+", " ", t).strip(" -")
        if len(t) >= 4 and not t.isdigit():
            out.append(t.lower())
    seen, keep = set(), []
    for t in out:
        if t not in seen:
            seen.add(t)
            keep.append(t)
    return keep


def by_chembl(ot: OpenTargets, name: str) -> list:
    m = chembl_get(ot, f"{CHEMBL}/molecule/search.json?" + urllib.parse.urlencode({"q": name, "limit": 5}))
    for mol in m.get("molecules") or []:
        names = {(mol.get("pref_name") or "").lower()}
        names |= {(s.get("molecule_synonym") or "").lower() for s in mol.get("molecule_synonyms") or []}
        names = {re.sub(r"[^a-z0-9]", "", n) for n in names}
        if re.sub(r"[^a-z0-9]", "", name) not in names:
            continue
        mid = (mol.get("molecule_hierarchy") or {}).get("parent_chembl_id") or mol["molecule_chembl_id"]
        got = ot.targets(mid)
        if got:
            return got
        act = chembl_get(ot, f"{CHEMBL}/activity.json?" + urllib.parse.urlencode(
            {"molecule_chembl_id": mid, "pchembl_value__isnull": "false",
             "target_organism": "Homo sapiens", "limit": 1000}))
        best: dict = {}
        for a in act.get("activities") or []:
            best[a["target_chembl_id"]] = max(best.get(a["target_chembl_id"], 0.0), float(a["pchembl_value"]))
        if not best or max(best.values()) < 7:
            return []
        top = max(best.values())
        out = []
        for tid, v in best.items():
            if v < top - 1:
                continue
            t = chembl_get(ot, f"{CHEMBL}/target/{tid}.json")
            if t.get("target_type") != "SINGLE PROTEIN":
                continue
            for c in t.get("target_components") or []:
                for syn in c.get("target_component_synonyms") or []:
                    if syn["syn_type"] == "GENE_SYMBOL":
                        hit = target_symbol(ot, syn["component_synonym"])
                        if hit:
                            out.append(tuple(hit))
                        break
        return sorted(set(out))
    return []


def targets_for(ot: OpenTargets, name: str, memo: dict) -> list:
    if name in memo:
        return memo[name]
    found: set = set()
    for t in clean_names(name):
        hit = ot.drug(t)
        if hit:
            a, b = hit["name"].lower(), t
            if a in b or b in a:
                found |= {tuple(x) for x in ot.targets(hit["id"])}
        if not found:
            found |= {tuple(x) for x in by_chembl(ot, t)}
        if found:
            break
    memo[name] = sorted(found)
    return memo[name]


def main(shard: int = 0, of: int = 1):
    """``python genetics_registry.py K N`` maps the Kth of N shards (to
    ``trial_genetics_K.json``) beside other shards sharing the cache; ``merge`` folds the
    shard files into ``trial_genetics.json``."""
    ot = OpenTargets()
    rows = [r for r in json.loads((STORE / "trials.json").read_text()) if r["label_a2"] is not None]
    main_path = STORE / "trial_genetics.json"
    done = json.loads(main_path.read_text()) if main_path.exists() else {}
    path = main_path if of == 1 else STORE / f"trial_genetics_{shard}.json"
    if of > 1:
        mine = json.loads(path.read_text()) if path.exists() else {}
        rows = [r for i, r in enumerate(rows) if i % of == shard and r["nct"] not in done]
        done = mine
    conditions = sorted({c for r in rows for c in r["conditions"]})
    disease: dict = {}
    for i in range(0, len(conditions), 25):
        for term, hit in ot.diseases(conditions[i:i + 25]).items():
            disease[term] = (hit["id"], hit["name"])
    print("conditions mapped", len(disease), "of", len(conditions), flush=True)
    memo: dict = {}
    for k, r in enumerate(rows):
        if r["nct"] in done:
            continue
        targets = sorted({t for n in r["interventions"] for t in targets_for(ot, n, memo)})
        diseases = sorted({disease[c] for c in r["conditions"] if c in disease})
        rec = {"targets": targets, "diseases": diseases, "genetic": None, "somatic": None}
        if targets and diseases:
            ids = [d for d, _ in diseases]
            got = [v for t, _ in targets for v in ot.genetic(t, ids).values()]
            rec["genetic"] = max((v["genetic"] for v in got), default=0.0)
            rec["somatic"] = max((max(v["genetic"], v["somatic"]) for v in got), default=0.0)
        done[r["nct"]] = rec
        if k % 50 == 0:
            path.write_text(json.dumps(done))
            mapped = sum(1 for v in done.values() if v["genetic"] is not None)
            print(k, "of", len(rows), "scored", mapped, flush=True)
    path.write_text(json.dumps(done))
    mapped = [v for v in done.values() if v["genetic"] is not None]
    print("done", len(done), "scored", len(mapped), "with support",
          sum(1 for v in mapped if v["genetic"] > 0))


def merge():
    path = STORE / "trial_genetics.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    for f in sorted(STORE.glob("trial_genetics_*.json")):
        done.update(json.loads(f.read_text()))
    path.write_text(json.dumps(done))
    mapped = [v for v in done.values() if v["genetic"] is not None]
    print("merged", len(done), "scored", len(mapped), "with support",
          sum(1 for v in mapped if v["genetic"] > 0))


if __name__ == "__main__":
    if sys.argv[1:2] == ["merge"]:
        merge()
    elif len(sys.argv) > 2:
        main(int(sys.argv[1]), int(sys.argv[2]))
    else:
        main()
