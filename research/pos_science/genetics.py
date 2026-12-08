"""Phase 1 of the science project: genetic support against Phase 3 outcomes.

As PREREGISTRATION.md (this folder) states it, written before any score was fetched.
Open Targets Platform (CC0 data; GraphQL API) supplies the drug's targets (ChEMBL
mechanisms) and the genetic association score of each target with each disease. Only the
``genetic_association`` datatype is read: the ``clinical`` datatype is built from drug
trials, including the ones scored here, and would leak the outcome.

Answers are cached under Application Support (``pos/cache.db``) so reruns ask nothing
twice. Writes ``pos/genetics.json`` with every event, its mapping and its score.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import re
import sqlite3
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "research" / "lse_readouts"))
import stats as S  # noqa: E402

STORE = pathlib.Path(os.path.expanduser("~/Library/Application Support/NovatalisLens/pos"))
OT = "https://api.platform.opentargets.org/api/v4/graphql"
FOLD_DAYS = 30


class OpenTargets:
    def __init__(self):
        STORE.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(STORE / "cache.db", timeout=120)
        self.db.execute("CREATE TABLE IF NOT EXISTS answers (key TEXT PRIMARY KEY, body TEXT)")

    def gql(self, query: str, variables: dict) -> dict:
        key = json.dumps([query, variables], sort_keys=True)
        row = self.db.execute("SELECT body FROM answers WHERE key = ?", (key,)).fetchone()
        if row:
            return json.loads(row[0])
        for attempt in range(5):
            try:
                req = urllib.request.Request(OT, data=json.dumps({"query": query, "variables": variables}).encode(),
                                             headers={"Content-Type": "application/json",
                                                      "User-Agent": "novatalis-lens-research"})
                body = urllib.request.urlopen(req, timeout=60).read().decode()
                break
            except Exception:                                # noqa: BLE001
                time.sleep(2 ** attempt)
        else:
            return {}
        self.db.execute("INSERT OR REPLACE INTO answers VALUES (?, ?)", (key, body))
        self.db.commit()
        time.sleep(0.2)
        return json.loads(body)

    def drug(self, name: str):
        d = self.gql('query($q:String!){ search(queryString:$q, entityNames:["drug"], page:{index:0,size:3}){ hits { id name } } }',
                     {"q": name})
        hits = (((d.get("data") or {}).get("search") or {}).get("hits")) or []
        return hits[0] if hits else None

    def targets(self, chembl: str) -> list:
        d = self.gql('query($id:String!){ drug(chemblId:$id){ mechanismsOfAction { rows { targets { id approvedSymbol } } } } }',
                     {"id": chembl})
        rows = ((((d.get("data") or {}).get("drug") or {}).get("mechanismsOfAction") or {}).get("rows")) or []
        return sorted({(t["id"], t["approvedSymbol"]) for r in rows for t in (r.get("targets") or [])})

    def diseases(self, terms: list) -> dict:
        if not terms:
            return {}
        d = self.gql('query($t:[String!]!){ mapIds(queryTerms:$t, entityNames:["disease"]){ mappings { term hits { id name } } } }',
                     {"t": terms})
        out = {}
        for m in (((d.get("data") or {}).get("mapIds") or {}).get("mappings")) or []:
            if m.get("hits"):
                out[m["term"]] = m["hits"][0]
        return out

    def genetic(self, target: str, diseases: list) -> dict:
        d = self.gql('query($t:String!,$d:[String!]){ target(ensemblId:$t){ associatedDiseases(Bs:$d){ rows { disease { id } datatypeScores { id score } } } } }',
                     {"t": target, "d": diseases})
        rows = ((((d.get("data") or {}).get("target") or {}).get("associatedDiseases") or {}).get("rows")) or []
        out = {}
        for r in rows:
            got = {x["id"]: x["score"] for x in r["datatypeScores"]}
            out[r["disease"]["id"]] = {"genetic": got.get("genetic_association", 0.0),
                                       "somatic": got.get("somatic_mutation", 0.0)}
        return out


def uninvert(term: str) -> str:
    """MeSH's "Lupus Erythematosus, Systemic" as a person writes it."""
    parts = [p.strip() for p in term.split(",")]
    if len(parts) == 2 and parts[1] and not parts[1][0].isdigit():
        return f"{parts[1]} {parts[0]}".lower()
    return term.lower()


def names_of(drug: str) -> list:
    out = [drug]
    out += re.findall(r"\(([^)]+)\)", drug)
    out.append(re.sub(r"\(.*?\)", "", drug).strip())
    return [n.strip() for n in out if n and len(n.strip()) >= 4]


def events(conn) -> list:
    rows = [dict(r) for r in conn.execute(
        """SELECT accession, company_id, drug, outcome, event_date, quote FROM trial_readouts
            WHERE phase = 3 AND outcome IN ('positive', 'negative') AND event_date >= '2024-01-01'
            ORDER BY event_date""")]
    folded: list = []
    for r in rows:
        key = (r["company_id"], (r["drug"] or "").lower())
        prev = next((f for f in reversed(folded) if f["key"] == key and
                     (dt.date.fromisoformat(r["event_date"][:10]) -
                      dt.date.fromisoformat(f["event_date"][:10])).days <= FOLD_DAYS), None)
        if prev:
            prev["accessions"].append(r["accession"])
            if r["outcome"] == "negative":
                prev["outcome"] = "negative"
            continue
        folded.append({**r, "key": key, "accessions": [r["accession"]]})
    return folded


def main(book: str):
    import catalyst_outcomes as C
    ot = OpenTargets()
    conn = sqlite3.connect(book)
    conn.row_factory = sqlite3.Row
    out = []
    for e in events(conn):
        held = [dict(a) for a in conn.execute(
            "SELECT id, brand_name, generic_name FROM assets WHERE owner_company_id = ?", (e["company_id"],))]
        asset = next((a for a in held if C._drug_matches(
            e["drug"], [n.lower() for n in (a["brand_name"], a["generic_name"]) if n], None)), None)
        rec = {"accessions": e["accessions"], "company_id": e["company_id"], "drug": e["drug"],
               "outcome": e["outcome"], "day": e["event_date"][:10],
               "asset_id": asset and asset["id"]}
        # Drug to target, trying the asset's own names before the reader's.
        tried = ([asset["generic_name"], asset["brand_name"]] if asset else []) + names_of(e["drug"] or "")
        hit = None
        for n in [t for t in tried if t]:
            hit = ot.drug(n)
            if hit:
                break
        rec["chembl"] = hit and hit["id"]
        rec["targets"] = ot.targets(hit["id"]) if hit else []
        # Disease candidates: the asset's indications and its Phase 3 trials' conditions.
        terms = set()
        if asset:
            for r in conn.execute("""SELECT i.name FROM asset_indications ai JOIN indications i
                                       ON i.id = ai.indication_id WHERE ai.asset_id = ?""", (asset["id"],)):
                terms.add(uninvert(r["name"]))
            for r in conn.execute("SELECT conditions, mesh_terms FROM trials WHERE asset_id = ?"
                                  " AND phase LIKE '%3%'", (asset["id"],)):
                for c in json.loads(r["conditions"] or "[]"):
                    terms.add(c.lower())
                for m in (json.loads(r["mesh_terms"] or "{}").get("meshes") or []):
                    terms.add(uninvert(m["term"]))
        text = " ".join([e["quote"] or ""] + [
            (conn.execute("SELECT text FROM filing_sections WHERE accession = ? ORDER BY"
                          " section = 'readout' DESC", (a,)).fetchone() or [""])[0] or ""
            for a in e["accessions"]]).lower()
        named = sorted(t for t in terms if t and t in text)
        rec["disease_terms"] = named or sorted(terms)
        rec["disease_specific"] = bool(named)
        mapped = ot.diseases(rec["disease_terms"][:25])
        rec["diseases"] = sorted({(v["id"], v["name"]) for v in mapped.values()})
        score = somatic = None
        if rec["targets"] and rec["diseases"]:
            ids = [d for d, _ in rec["diseases"]]
            got = [v for t, _ in rec["targets"] for v in ot.genetic(t, ids).values()]
            score = max((v["genetic"] for v in got), default=0.0)
            somatic = max((max(v["genetic"], v["somatic"]) for v in got), default=0.0)
        rec["genetic_score"] = score
        # Added after the first rows were seen (asciminib in CML scored nought because the
        # BCR-ABL fusion is somatic), before any outcome was compared: germline or somatic,
        # as Minikel 2024 counts oncology support. Secondary to the registered score.
        rec["genetic_or_somatic_score"] = somatic
        out.append(rec)
        print(e["event_date"][:10], (e["drug"] or "")[:28], e["outcome"], "targets",
              [s for _, s in rec["targets"]][:3], "diseases", len(rec["diseases"]),
              "specific" if rec["disease_specific"] else "all", "score", score, flush=True)
    (STORE / "genetics.json").write_text(json.dumps(out, indent=1))
    conn.close()
    scored = [r for r in out if r["genetic_score"] is not None]
    lab = [r["outcome"] == "positive" for r in scored]
    res = {"events": len(out), "scored": len(scored),
           "no_target": sum(1 for r in out if not r["targets"]),
           "no_disease": sum(1 for r in out if r["targets"] and not r["diseases"]),
           "positive_scored": sum(lab), "negative_scored": len(lab) - sum(lab)}
    if scored and 0 < sum(lab) < len(lab):
        res["h1_auc"] = S.auc([r["genetic_score"] for r in scored], lab)
        res["h1_interval"] = S.cluster_bootstrap(scored, lambda s: S.auc(
            [r["genetic_score"] for r in s], [r["outcome"] == "positive" for r in s]))
        sup = [r for r in scored if r["genetic_score"] > 0]
        uns = [r for r in scored if r["genetic_score"] == 0]
        rate = lambda xs: sum(r["outcome"] == "positive" for r in xs) / len(xs) if xs else None
        res["h2"] = {"supported": len(sup), "unsupported": len(uns),
                     "positive_rate_supported": rate(sup), "positive_rate_unsupported": rate(uns),
                     "difference_interval": S.cluster_bootstrap(
                         scored, lambda s: (rate([r for r in s if r["genetic_score"] > 0]) or 0)
                         - (rate([r for r in s if r["genetic_score"] == 0]) or 0))}
    sc2 = [r for r in out if r["genetic_or_somatic_score"] is not None]
    lab2 = [r["outcome"] == "positive" for r in sc2]
    if sc2 and 0 < sum(lab2) < len(lab2):
        res["secondary_auc_with_somatic"] = S.auc([r["genetic_or_somatic_score"] for r in sc2], lab2)
        res["secondary_interval"] = S.cluster_bootstrap(sc2, lambda s: S.auc(
            [r["genetic_or_somatic_score"] for r in s], [r["outcome"] == "positive" for r in s]))
    (STORE / "genetics_results.json").write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
