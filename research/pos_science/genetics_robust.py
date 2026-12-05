"""The robustness pass (PREREGISTRATION.md, after the registered result was seen).

The registered run scored 68 of 176 events. This repairs the mapping and reruns the same
tests, nothing else:

- **Targets**, where Open Targets' drug index held none, in order:
  1. ChEMBL's measured activity: the human single-protein targets within one log unit of
     the molecule's most potent, where that is a pChEMBL of 7 or more (a small molecule's
     intended target, e.g. remibrutinib, BTK at 9.6).
  2. The target the announcement or the trial title names ("anti-C2", "targeting PD-1",
     "a BTK inhibitor"), each candidate accepted only where Open Targets resolves it to a
     gene whose symbol or a synonym is the word itself.
- **Diseases**, where the exact-name mapping found none: Open Targets' search, the top hit
  accepted only where its name and the term contain one another.

Writes ``pos/genetics_robust.json`` and ``pos/genetics_robust_results.json``.
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request

from genetics import ROOT, STORE, OpenTargets, S

CHEMBL = "https://www.ebi.ac.uk/chembl/api/data"
PATTERN = re.compile(r"(?:anti-|targeting |targets |against |inhibitor of |antagonist of )"
                     r"([A-Za-z][A-Za-z0-9\-]{1,12})", re.I)
SUFFIX = re.compile(r"\b([A-Z][A-Z0-9\-]{1,10})[ -](?:inhibitor|antagonist|agonist|antibody|blocker|degrader)", re.I)


def chembl_get(ot: OpenTargets, url: str) -> dict:
    key = json.dumps(["chembl", url])
    row = ot.db.execute("SELECT body FROM answers WHERE key = ?", (key,)).fetchone()
    if row:
        return json.loads(row[0])
    for attempt in range(4):
        try:
            body = urllib.request.urlopen(urllib.request.Request(
                url, headers={"Accept": "application/json", "User-Agent": "novatalis-lens-research"}),
                timeout=60).read().decode()
            break
        except Exception:                                    # noqa: BLE001
            time.sleep(2 ** attempt)
    else:
        return {}
    ot.db.execute("INSERT OR REPLACE INTO answers VALUES (?, ?)", (key, body))
    ot.db.commit()
    time.sleep(0.2)
    return json.loads(body)


def target_symbol(ot: OpenTargets, word: str):
    d = ot.gql('query($q:String!){ search(queryString:$q, entityNames:["target"], page:{index:0,size:5}){ hits { id name object { ... on Target { approvedSymbol symbolSynonyms { label } } } } } }',
               {"q": word})
    for h in (((d.get("data") or {}).get("search") or {}).get("hits")) or []:
        obj = h.get("object") or {}
        names = {obj.get("approvedSymbol", "").upper()} | {s["label"].upper() for s in obj.get("symbolSynonyms") or []}
        if word.upper().replace("-", "") in {n.replace("-", "") for n in names}:
            return h["id"], obj.get("approvedSymbol")
    return None


def by_activity(ot: OpenTargets, names: list) -> list:
    for n in names:
        m = chembl_get(ot, f"{CHEMBL}/molecule/search.json?" + urllib.parse.urlencode({"q": n, "limit": 3}))
        mols = m.get("molecules") or []
        if not mols:
            continue
        mid = (mols[0].get("molecule_hierarchy") or {}).get("parent_chembl_id") or mols[0]["molecule_chembl_id"]
        act = chembl_get(ot, f"{CHEMBL}/activity.json?" + urllib.parse.urlencode(
            {"molecule_chembl_id": mid, "pchembl_value__isnull": "false",
             "target_organism": "Homo sapiens", "limit": 1000}))
        best: dict = {}
        for a in act.get("activities") or []:
            k = a["target_chembl_id"]
            best[k] = max(best.get(k, 0.0), float(a["pchembl_value"]))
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
                for s in c.get("target_component_synonyms") or []:
                    if s["syn_type"] == "GENE_SYMBOL":
                        hit = target_symbol(ot, s["component_synonym"])
                        if hit:
                            out.append(hit)
                        break
        return sorted(set(out))
    return []


def by_text(ot: OpenTargets, text: str) -> list:
    words = {w.strip("-") for w in PATTERN.findall(text) + SUFFIX.findall(text)}
    out = []
    for w in sorted(words):
        if len(w) < 2 or w.lower() in ("the", "and", "cancer", "tumor", "tumour", "disease"):
            continue
        hit = target_symbol(ot, w)
        if hit:
            out.append(hit)
    return sorted(set(out))


def main(book: str):
    import catalyst_outcomes as C  # noqa: F401
    ot = OpenTargets()
    conn = sqlite3.connect(book)
    conn.row_factory = sqlite3.Row
    rows = json.loads((STORE / "genetics.json").read_text())
    for r in rows:
        r["target_source"] = "open targets" if r["targets"] else None
        if not r["targets"]:
            asset = conn.execute("SELECT generic_name, brand_name FROM assets WHERE id = ?",
                                 (r["asset_id"],)).fetchone() if r["asset_id"] else None
            names = [n for n in ((asset["generic_name"], asset["brand_name"]) if asset else ())
                     if n] + [n for n in re.findall(r"\(([^)]+)\)", r["drug"] or "")] + [r["drug"]]
            got = by_activity(ot, [n for n in names if n])
            if got:
                r["targets"], r["target_source"] = got, "chembl activity"
            else:
                text = " ".join(
                    (conn.execute("SELECT text FROM filing_sections WHERE accession = ? ORDER BY"
                                  " section = 'readout' DESC", (a,)).fetchone() or [""])[0] or ""
                    for a in r["accessions"])
                if r["asset_id"]:
                    text += " " + " ".join(t["title"] or "" for t in conn.execute(
                        "SELECT title FROM trials WHERE asset_id = ?", (r["asset_id"],)))
                drug = (r["drug"] or "").split("(")[0].strip().lower()
                # Only the words near the drug's name, so a release's background does not
                # lend another drug's target.
                near = " ".join(m.group(0) for m in re.finditer(
                    rf".{{0,160}}{re.escape(drug)}.{{0,160}}", text, re.I | re.S)) if drug else ""
                got = by_text(ot, near)
                if got:
                    r["targets"], r["target_source"] = got, "named in text"
        if not r["diseases"] and r["disease_terms"]:
            found = []
            for term in r["disease_terms"][:15]:
                d = ot.gql('query($q:String!){ search(queryString:$q, entityNames:["disease"], page:{index:0,size:1}){ hits { id name } } }',
                           {"q": term})
                hits = (((d.get("data") or {}).get("search") or {}).get("hits")) or []
                if hits:
                    a, b = hits[0]["name"].lower(), term.lower()
                    if a in b or b in a:
                        found.append((hits[0]["id"], hits[0]["name"]))
            if found:
                r["diseases"] = sorted(set(found))
                r["disease_source"] = "search"
        r["genetic_score"] = r["genetic_or_somatic_score"] = None
        if r["targets"] and r["diseases"]:
            ids = [d for d, _ in r["diseases"]]
            got = [v for t, _ in r["targets"] for v in ot.genetic(t, ids).values()]
            r["genetic_score"] = max((v["genetic"] for v in got), default=0.0)
            r["genetic_or_somatic_score"] = max((max(v["genetic"], v["somatic"]) for v in got), default=0.0)
    conn.close()
    (STORE / "genetics_robust.json").write_text(json.dumps(rows, indent=1))
    res = {"events": len(rows),
           "target_sources": {k: sum(1 for r in rows if r.get("target_source") == k)
                              for k in ("open targets", "chembl activity", "named in text", None)},
           "no_target": sum(1 for r in rows if not r["targets"]),
           "no_disease": sum(1 for r in rows if r["targets"] and not r["diseases"])}
    for label, key in (("registered", "genetic_score"), ("secondary_somatic", "genetic_or_somatic_score")):
        sc = [r for r in rows if r[key] is not None]
        lab = [r["outcome"] == "positive" for r in sc]
        part = {"scored": len(sc), "positive": sum(lab), "negative": len(lab) - sum(lab)}
        if sc and 0 < sum(lab) < len(lab):
            part["auc"] = S.auc([r[key] for r in sc], lab)
            part["auc_interval"] = S.cluster_bootstrap(sc, lambda s: S.auc(
                [r[key] for r in s], [r["outcome"] == "positive" for r in s]))
            sup = [r for r in sc if r[key] > 0]
            uns = [r for r in sc if r[key] == 0]
            rate = lambda xs: sum(r["outcome"] == "positive" for r in xs) / len(xs) if xs else None
            part.update(supported=len(sup), unsupported=len(uns),
                        positive_rate_supported=rate(sup), positive_rate_unsupported=rate(uns),
                        difference_interval=S.cluster_bootstrap(sc, lambda s: (
                            rate([r for r in s if r[key] > 0]) or 0) - (rate([r for r in s if r[key] == 0]) or 0)))
        res[label] = part
    (STORE / "genetics_robust_results.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))
    for r in rows:
        if r.get("target_source") in ("chembl activity", "named in text"):
            print(" ", r["drug"], r["target_source"], [s for _, s in r["targets"]])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
