"""What the book holds on each of a company's drugs, for the card a drug's name opens.

One read for the whole company, so a card opens from what the page already has and never
waits. Facts only, each as it is stored: what the drug is and what its label says, its
studies and what they showed, who else treats the same disease, the inputs our value is
built from, and what was written about it. Nothing here is estimated and nothing valued
reads it; the value, the odds and the forecast stay with ``forecast_view``.
"""

from __future__ import annotations

import csv
import functools
import json
import pathlib
import re
from collections import defaultdict

import approved_indications
import competitors
import db
import fx
import indication_mapping
import ira
import label_uses
import landscape
import loe

ANNOUNCED = pathlib.Path(__file__).resolve().parent.parent / "data" / "announced_readouts.csv"
RIVALS, DISEASES, TRIALS, RESULTS, NEWS = 10, 4, 24, 16, 14
_LATE = {"Phase 2": 1, "Phase 2/3": 2, "Phase 3": 3}
_OVER = ("Completed", "Terminated", "Withdrawn", "Suspended", "Unknown")

# The inputs that are about the drug itself, in the order a reader asks for them. The rates
# every asset of the company shares (its cost ratios, its discount rate) are left out.
INPUTS = ("base_revenue", "revenue_growth_pct", "growth_fade_years", "revenue_ceiling_musd",
          "prevalence", "incidence", "eligible_pct", "penetration_peak_pct",
          "list_price_per_patient", "gross_to_net_pct", "net_price_per_patient",
          "net_price_decline_pct", "discontinuation_pct", "exus_multiple", "pos", "layer_pos",
          "pos_given_lead", "forecast_start_year", "loe_year", "royalty_pct", "economics_share")


def _marks(ids) -> str:
    return ",".join("?" * len(ids))


def _by_asset(conn, sql: str, ids: list) -> dict:
    """Rows of a query whose one gap is the asset list, grouped by ``asset_id``."""
    out = defaultdict(list)
    for r in conn.execute(sql.format(ids=_marks(ids)), tuple(ids)):
        out[r["asset_id"]].append(dict(r))
    return out


def clip(text, most: int) -> str:
    """The text cut at a word, with an ellipsis where something was cut."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= most else text[:most].rsplit(" ", 1)[0].rstrip(" ,;:") + "\u2026"


# ---- what a label treats -------------------------------------------------------------------
# One word, so that small cell lung cancer is not read out of "non-small cell lung cancer".
_NON_SMALL = re.compile(r"\bnon[- \u2010-\u2013]small\b", re.I)
# A label also names diseases it does not treat: what its patients have as well, and the
# events it lowers the risk of. Those words are cut before a disease is looked for.
_ASIDE = re.compile(r"\b(?:associated with|(?:to )?reduc(?:e|ing) the risk of|"
                    r"with a history of|in the presence of|inclusive of|including)\b"
                    r".*?(?=\bin (?:adult|patient|pediatric|people|women|men)|[.;]|$)"
                    # Bone loss in women on a cancer drug is not a use in that cancer.
                    r"|\breceiving\b[^.;]*?\btherapy for\b[^.;(\[]*", re.I)


@functools.lru_cache(maxsize=4096)
def _label_sentences(text: str) -> tuple:
    """The words of each sentence of a label's indications, as disease words."""
    said = approved_indications.covered_text(re.sub(r"\[see [^\]]*\]", " ", text or ""))
    out = []
    # A number is a disease's own only after "type" or "stage": a section's number, or the 1
    # of "peptide-1", would read type 2 diabetes as type 1 as well.
    said = re.sub(r"(?<!type )(?<!type)(?<!stage )\b\d[\d.]*\b", " ", said, flags=re.I)
    said = _NON_SMALL.sub("nonsmall", said)
    for part in re.split(r"(?<=[.;:])\s+|\u2022|\(\s*[, ]*\)", said):
        if _NOT_FOR.search(part):
            continue
        words = indication_mapping.tokens(_ASIDE.sub(" ", part))
        if words & {"carcinoma", "adenocarcinoma"}:
            words = words | {"neoplasm"}
        if words:
            out.append(frozenset(words))
    return tuple(dict.fromkeys(out))


@functools.lru_cache(maxsize=4096)
def _disease_words(name: str) -> frozenset:
    return frozenset(indication_mapping.tokens(_NON_SMALL.sub("nonsmall", name or "")))


def treats(text: str, name: str) -> bool:
    """Whether one sentence of the label carries every word of the disease's name."""
    want = _disease_words(name)
    want = want - {"disorder"} or want
    # The registry's "Carcinoma, Non-Small-Cell Lung" is a label's "non-small cell lung cancer".
    # Only where three other words name it: "squamous cell" alone is said of many cancers.
    if "carcinoma" in want and len(want) > 3:
        want = (want - {"carcinoma"}) | {"neoplasm"}
    return bool(want) and any(want <= s for s in _label_sentences(text or ""))


_YOUNG = {"pediatric", "paediatric", "childhood"}
# Names in the book's list that are a sign or a tissue and not a disease of their own.
_LOOSE = {"body weight", "fibrosis", "adenocarcinoma", "carcinoma in situ", "neoplastic processes",
          "death", "neoplasm, residual"}
# Weight lost to an illness is a label's own use (Megace) and the opposite of obesity's.
_ON_TRIALS_ONLY = {"weight loss", "body weight changes"}
_NOT_FOR = re.compile(r"\bnot (?:limited|recommended|for use|indicated|been|studied|established)\b|should not", re.I)


def _wider(a: frozenset, b: frozenset) -> bool:
    """Whether ``a`` names no more than ``b`` does: "Diabetes Mellitus" beside its type 2,
    "Lung Neoplasms" beside non-small cell, "Breast Diseases" beside breast cancer."""
    if a < b:
        return True
    tumour = {"neoplasm", "carcinoma"}
    if a == b or (a & tumour and not b & tumour):
        return False
    one, two = a - indication_mapping._GENERIC, b - indication_mapping._GENERIC
    return one < two or (one == two and bool(b & tumour) and not a & tumour)


def _on_label(text: str, vocabulary: dict) -> list:
    """The diseases of the book's own list that the label names, the most specific of each:
    "Arthritis" goes where "Arthritis, Psoriatic" is there too."""
    found = [(i, _disease_words(n)) for i, n in vocabulary.items()
             if indication_mapping.is_indication(n) and n.casefold() not in _LOOSE | _ON_TRIALS_ONLY
             and treats(text, n)]
    found = [(i, n) for i, n in found if not n & _YOUNG]
    return [i for i, n in found if not any(_wider(n, m) for _, m in found)]


# ---- the reads -----------------------------------------------------------------------------
def _sales(conn, ids: list, rates: dict) -> dict:
    """{asset_id: {"years": [[2025, 5723.0]], "unit", "part": ...}}: full years as filed, in
    millions, and this year's quarters where they run past the last of them."""
    out = {}
    for aid, rows in _by_asset(conn, "SELECT asset_id, fiscal_year, period, period_end, value, unit"
                                     "  FROM asset_revenue WHERE asset_id IN ({ids})"
                                     "  ORDER BY fiscal_year, period_end", ids).items():
        years = {r["fiscal_year"]: r for r in rows if r["period"] == "FY" and r["value"] is not None}
        quarters = defaultdict(dict)
        for r in rows:
            if re.fullmatch(r"Q[1-4]", r["period"] or "") and r["value"] is not None:
                quarters[r["fiscal_year"]][r["period"]] = r
        last = max(years, default=0)
        unit = (years[last] if years else rows[-1])["unit"] or "USD"
        part, newest = None, max(quarters, default=0)
        if newest > last:
            held = quarters[newest]
            names = sorted(held)
            if names == [f"Q{i}" for i in range(1, len(names) + 1)] \
                    and len({r["unit"] for r in held.values()}) == 1:
                before = quarters.get(newest - 1) or {}
                same = [before[n]["value"] for n in names if n in before]
                part = {"year": newest, "quarters": names, "unit": held["Q1"]["unit"],
                        "value": sum(r["value"] for r in held.values()) / 1e6,
                        "before": sum(same) / 1e6 if len(same) == len(names) else None}
        usd = fx.to_usd(years[last]["value"], unit, rates) if years else None
        out[aid] = {"years": [[y, round(r["value"] / 1e6, 3)] for y, r in sorted(years.items())
                              if (r["unit"] or "USD") == unit],
                    "unit": unit, "part": part, "usd": round(usd / 1e6, 1) if usd else None,
                    "last": last or None}
    return out


def _effects(conn, ncts: list) -> dict:
    """{nct: the first main measure with a stated effect}, as the registry holds it."""
    out: dict = {}
    if not ncts:
        return out
    for r in conn.execute(
            "SELECT nct_id, outcome_index, group_ids, param_type, param_value, ci_lower,"
            "       ci_upper, p_value FROM trial_result_analyses"
            f" WHERE nct_id IN ({_marks(ncts)}) AND param_value IS NOT NULL"
            " ORDER BY nct_id, outcome_index, id", tuple(ncts)):
        if r["nct_id"] in out:
            continue
        rows = conn.execute(
            "SELECT DISTINCT outcome_type, title, time_frame, unit, group_id, group_title"
            "  FROM trial_result_outcomes WHERE nct_id = ? AND outcome_index = ?",
            (r["nct_id"], r["outcome_index"])).fetchall()
        if not rows or (rows[0]["outcome_type"] or "").upper() != "PRIMARY":
            continue
        try:
            groups = json.loads(r["group_ids"] or "[]")
        except ValueError:
            groups = []
        names = {q["group_id"]: q["group_title"] for q in rows}
        limits = [v for v in (r["ci_lower"], r["ci_upper"]) if v is not None]
        # A limit of 99.99 or more is the registry's word for "not reached".
        if any(abs(float(v)) >= 99.99 for v in limits) and "ratio" in (r["param_type"] or "").lower():
            continue
        out[r["nct_id"]] = {
            "measure": clip(rows[0]["title"], 130), "unit": clip(rows[0]["unit"], 40),
            "kind": r["param_type"], "value": r["param_value"], "low": r["ci_lower"],
            "high": r["ci_upper"], "p": r["p_value"],
            "arms": [clip(names[g], 46) for g in groups if names.get(g)][:3]}
    return out


def _announced() -> dict:
    if not ANNOUNCED.exists():
        return {}
    with ANNOUNCED.open(encoding="utf-8") as handle:
        lines = [x for x in handle if not x.startswith("#")]
    return {r["nct_id"]: r for r in csv.DictReader(lines) if r.get("nct_id")}


def _said(evidence) -> tuple:
    """A resolution's evidence as (sentence, link): it is stored as "link: sentence"."""
    text = str(evidence or "").strip()
    m = re.match(r"(https?://\S+?):?\s+(.*)", text, re.S)
    return (clip(m.group(2), 300), m.group(1)) if m else (clip(text, 300), "")


def _studies(conn, ids: list) -> dict:
    """{asset_id: {"ahead", "results", "open", "done"}}. Ahead is the open studies from Phase
    2 on, dated by the calendar where it holds the study and by the registry where not.
    Results are what has read out: the standing resolution with the source's own sentence,
    and the registry's own effect on the first main measure."""
    calendar = _by_asset(conn, "SELECT id, asset_id, nct_id, catalyst_type, title, description, expected_date,"
                               "       guided_date, source_url, guided_source_url, status"
                               "  FROM catalysts WHERE asset_id IN ({ids})", ids)
    settled = _by_asset(conn, "SELECT c.asset_id, c.nct_id, c.title, c.description, c.source_url, c.catalyst_type, r.outcome,"
                              "       r.event_date, r.evidence"
                              "  FROM catalyst_resolutions r JOIN catalysts c ON c.id = r.catalyst_id"
                              " WHERE c.asset_id IN ({ids}) AND r.outcome IN ('met', 'missed')"
                              "   AND r.outcome = c.status ORDER BY r.event_date DESC, r.id DESC", ids)
    running = _by_asset(conn, "SELECT asset_id, nct_id, acronym, title, phase, overall_status,"
                              "       primary_completion_date, primary_completion_type, enrollment,"
                              "       conditions, primary_outcome"
                              "  FROM trials WHERE asset_id IN ({ids})", ids)
    finished = _by_asset(conn, "SELECT asset_id, nct_id, acronym, title, phase, completion_date,"
                               "       primary_completion_date, enrollment, conditions, primary_outcome"
                               "  FROM completed_trials WHERE asset_id IN ({ids})", ids)
    for rows in list(calendar.values()) + list(settled.values()):
        for r in rows:
            r["nct_id"] = r["nct_id"] or (re.findall(r"NCT\d{8}", f"{r['description']} {r['source_url']}")
                                          or [None])[0]
    told, out = _announced(), {}
    late = {r["nct_id"] for rows in list(running.values()) + list(finished.values()) for r in rows
            if r["phase"] in _LATE}
    effects = _effects(conn, sorted(late))
    for aid in ids:
        every = {r["nct_id"]: r for r in finished.get(aid, [])}
        every.update({r["nct_id"]: r for r in running.get(aid, [])})
        results: dict = {}

        def result(key, name, **row):
            study = every.get(key) or {}
            if key in results:
                return
            results[key] = {
                "name": study.get("acronym") or name or clip(study.get("title"), 90),
                "title": clip(study.get("title") or name, 170), "phase": study.get("phase"),
                "disease": _conditions(study.get("conditions")), "n": study.get("enrollment"),
                "nct": key if str(key).startswith("NCT") else "", "effect": effects.get(key), **row}

        for r in settled.get(aid, []):
            quote, url = _said(r["evidence"])
            result(r["nct_id"] or r["title"], clip(r["title"], 90), when=r["event_date"],
                   outcome=r["outcome"], quote=quote, url=url, decision="data" not in r["catalyst_type"])
        for nct, r in told.items():
            if nct in every:
                result(nct, "", when=r["event_date"], outcome=r["outcome"],
                       quote=clip(r["quote"], 300), url=r["source_url"], decision=False)
        for nct, r in every.items():
            if nct in effects and r["phase"] in _LATE:
                result(nct, "", when=r.get("completion_date") or r.get("primary_completion_date"),
                       outcome=None, quote="", url="", decision=False)
        dated = {c["nct_id"]: c for c in calendar.get(aid, []) if c["nct_id"] and c["status"] == "pending"}
        ahead = []
        for c in calendar.get(aid, []):
            if c["status"] == "pending" and not c["nct_id"] and c["expected_date"]:
                ahead.append({"name": clip(c["title"], 90), "title": clip(c["title"], 170),
                              "phase": None, "disease": "", "n": None, "nct": "", "decision": True,
                              "when": c["expected_date"], "basis": "company" if c["guided_date"] else "",
                              "url": c["guided_source_url"] or c["source_url"] or ""})
        open_ = [r for r in running.get(aid, []) if r["overall_status"] not in _OVER
                 or r["nct_id"] in dated]
        for r in open_:
            c = dated.get(r["nct_id"])
            if r["nct_id"] in results or (r["phase"] not in _LATE and not c):
                continue
            ahead.append({"name": r["acronym"] or clip(r["title"], 90), "title": clip(r["title"], 170),
                          "phase": r["phase"], "disease": _conditions(r["conditions"]),
                          "n": r["enrollment"], "nct": r["nct_id"], "decision": False,
                          "when": (c or {}).get("expected_date") or r["primary_completion_date"],
                          "basis": "company" if (c or {}).get("guided_date") else "registry",
                          "url": (c or {}).get("guided_source_url") or ""})
        ahead.sort(key=lambda r: (r["when"] is None, str(r["when"])))
        shown = sorted(results.values(), key=lambda r: str(r["when"] or ""), reverse=True)
        out[aid] = {"ahead": ahead[:TRIALS], "aheadAll": len(ahead), "results": shown[:RESULTS],
                    "resultsAll": len(shown), "open": len(open_), "done": len(finished.get(aid, []))}
    return out


def _conditions(raw) -> str:
    try:
        said = json.loads(raw or "[]")
    except (TypeError, ValueError):
        said = []
    return clip(", ".join(said[:2]), 70)


def _diseases(conn, ids: list, vocabulary: dict, labels: dict, marketed: set) -> dict:
    """{asset_id: [{"id", "name", "phase", "label"}]}: what its label names, then what it is
    in trials for. What our value is built on comes first, then the lead, then the furthest
    along with the most studies."""
    valued = {(r[0], r[1]) for r in conn.execute(
        "SELECT DISTINCT asset_id, indication_id FROM assumptions WHERE indication_id IS NOT NULL"
        "   AND scenario = 'base' AND key = 'prevalence'")}
    studied = defaultdict(list)
    for r in conn.execute(f"SELECT asset_id, conditions FROM trials WHERE asset_id IN ({_marks(ids)})",
                          tuple(ids)):
        studied[r["asset_id"]].append(indication_mapping.tokens(r["conditions"]))
    pairs = _by_asset(conn, "SELECT ai.asset_id, ai.indication_id, ai.phase, ai.is_lead"
                            "  FROM asset_indications ai WHERE ai.asset_id IN ({ids})", ids)
    out = {}
    for aid in ids:
        said = _on_label(labels.get(aid) or "", vocabulary) if aid in marketed else []
        held = {i: {"id": i, "name": vocabulary[i], "phase": None, "label": True, "lead": 0} for i in said}
        for r in pairs.get(aid, []):
            name = vocabulary.get(r["indication_id"])
            if not name or name.casefold() in _LOOSE or not indication_mapping.is_indication(name):
                continue
            row = held.setdefault(r["indication_id"], {"id": r["indication_id"], "name": name,
                                                       "phase": None, "label": False, "lead": 0})
            row.update(phase=r["phase"], lead=r["is_lead"] or 0)
        rank = landscape._PHASE_RANK
        # Hepatocellular carcinoma is the registry's "Liver Neoplasms" by its closer name.
        words = {i: _disease_words(d["name"]) for i, d in held.items()}
        words = {i: w | {"liver"} if "hepatocellular" in w else w for i, w in words.items()}
        # A wider name goes where a closer one is as far along: it is the same studies.
        kept = [d for i, d in held.items() if d["label"] or not any(
            j != i and _wider(words[i], words[j])
            and (held[j]["label"] or rank.get(held[j]["phase"], -1) >= rank.get(d["phase"], -1))
            for j in held)]
        times = {d["id"]: sum(words[d["id"]] <= t for t in studied[aid]) for d in kept}
        out[aid] = sorted(kept, key=lambda d: (
            bool(words[d["id"]] & _YOUNG), not d["label"], (aid, d["id"]) not in valued, -d["lead"], -rank.get(d["phase"], -1),
            -times[d["id"]], d["name"]))
    return out


def _rivals(conn, wanted: dict, vocabulary: dict, rates: dict) -> tuple:
    """({population: [asset rows]}, {indication: population}) for the diseases asked for,
    over every covered company: products whose label names the disease, and drugs in Phase 2
    or later for it."""
    groups, group_of = defaultdict(set), {}
    named = {r["indication_name"]: r["group_key"] for r in
             conn.execute("SELECT indication_name, group_key FROM indication_groups")}
    for i, name in vocabulary.items():
        group_of[i] = named.get(name) or f"indication:{i}"
        groups[group_of[i]].add(i)
    need = {group_of[i] for i in wanted}
    assets = {r["id"]: dict(r) for r in conn.execute(
        "SELECT a.id, a.brand_name, a.generic_name, a.internal_code, a.is_marketed, a.molecule_id,"
        "       a.active_ingredients, c.ticker, c.name AS company"
        "  FROM assets a JOIN companies c ON c.id = a.owner_company_id"
        " WHERE a.id NOT IN (SELECT asset_id FROM retired_programmes)")}
    labels = {a: approved_indications.current_label(conn, a) for a in
              [r[0] for r in conn.execute("SELECT DISTINCT asset_id FROM labels")] if a in assets}
    late = defaultdict(dict)
    for r in conn.execute("SELECT asset_id, indication_id, phase FROM asset_indications"):
        if r["phase"] in _LATE and r["asset_id"] in assets:
            g = group_of.get(r["indication_id"])
            if g in need and _LATE[r["phase"]] > _LATE.get(late[g].get(r["asset_id"]), 0):
                late[g][r["asset_id"]] = r["phase"]
    sold = [a for a in assets if assets[a]["is_marketed"]]
    sales = _sales(conn, sold, rates)
    targets = defaultdict(set)
    for r in conn.execute("SELECT asset_id, value FROM asset_pharmacology WHERE kind = 'target'"):
        targets[r["asset_id"]].add(r["value"].casefold())
    out = {}
    for g in need:
        names = [vocabulary[i] for i in groups[g] if vocabulary[i].casefold() not in _ON_TRIALS_ONLY]
        rows = {a: "Marketed" for a in sold if labels.get(a) and any(treats(labels[a], n) for n in names)}
        for a, phase in late[g].items():
            rows.setdefault(a, phase)
        out[g] = [{**assets[a], "status": s, "targets": targets.get(a) or set(),
                   "usd": (sales.get(a) or {}).get("usd"), "year": (sales.get(a) or {}).get("last"),
                   "names": {n.casefold() for n in landscape._names(assets[a])}}
                  for a, s in rows.items()]
    return out, group_of


def _shares(a: set, b: set) -> bool:
    """Whether two drugs hit one target. ChEMBL names a complex by its parts, so CDK4 is
    found inside "Cyclin-dependent kinase 4/cyclin D1"."""
    return any(x == y or x in y.split("/") or y in x.split("/") for x in a for y in b)


def _against(card_names: set, ticker: str, targets: set, rows: list) -> dict:
    """The other companies' drugs for one disease, one row a drug: what is sold first, by
    sales, then by phase. The drug itself under a partner's ticker is not its own rival."""
    seen: dict = {}
    for r in rows:
        if r["ticker"] == ticker or r["names"] & card_names:
            continue
        name = r["brand_name"] or landscape._clean_generic(r["generic_name"]) or r["internal_code"]
        if not name:
            continue
        held = seen.get(name.casefold())
        if held:
            held["by"] = sorted(set(held["by"]) | {r["ticker"]})
            held["usd"] = max(held["usd"] or 0, r["usd"] or 0) or None
            continue
        seen[name.casefold()] = {
            "name": clip(name, 44), "by": [r["ticker"]], "company": r["company"], "status": r["status"],
            "same": _shares(targets, r["targets"]), "usd": r["usd"], "year": r["year"]}
    sold = sorted((r for r in seen.values() if r["status"] == "Marketed"),
                  key=lambda r: (-(r["usd"] or 0), not r["same"], r["name"].casefold()))
    ahead = sorted((r for r in seen.values() if r["status"] != "Marketed"),
                   key=lambda r: (-_LATE[r["status"]], not r["same"], r["name"].casefold()))
    return {"sold": sold[:RIVALS], "soldAll": len(sold), "ahead": ahead[:RIVALS], "aheadAll": len(ahead)}


def _inputs(conn, ids: list, vocabulary: dict) -> dict:
    """{asset_id: [input]}: the drug's own inputs in the base case, each with where it came
    from. The drug as a whole first, then disease by disease."""
    order = {k: i for i, k in enumerate(INPUTS)}
    out = {}
    for aid, rows in _by_asset(conn, "SELECT asset_id, indication_id, region, key, value, unit,"
                                     "       source, evidence, as_of FROM assumptions"
                                     " WHERE asset_id IN ({ids}) AND scenario = 'base'"
                                     "   AND value IS NOT NULL AND year IS NULL", ids).items():
        rows = [r for r in rows if r["key"] in order]
        rows.sort(key=lambda r: (r["indication_id"] is not None,
                                 vocabulary.get(r["indication_id"], ""), order[r["key"]]))
        out[aid] = [{"key": r["key"], "value": r["value"], "unit": r["unit"] or "",
                     "of": vocabulary.get(r["indication_id"], ""), "region": r["region"] or "",
                     "kind": r["evidence"] or "", "source": clip(r["source"], 420),
                     "link": (re.findall(r"https?://[^\s,;)'\"]+", r["source"] or "") or [""])[0]}
                    for r in rows]
    return out


def _written(conn, company_id: int, names: dict, partners: dict) -> dict:
    """{asset_id: [headline]}: the news on file that names the drug, and the regulator's
    decisions read from releases, newest first. ``partners`` holds the companies a shared
    drug's news is also filed under."""
    looks = {}
    for aid, held in names.items():
        words = [re.escape(n) for n in held if len(n) >= 4 and re.search(r"[a-z]{4}|\d", n, re.I)]
        if words:
            looks[aid] = re.compile(r"(?<![a-z0-9])(?:" + "|".join(words) + r")(?![a-z0-9])", re.I)
    out = defaultdict(list)
    said = {"approval": "FDA approval", "crl": "FDA rejection", "eu_approval": "EU approval",
            "filing_accepted": "Filing accepted", "label_expansion": "New use approved",
            "positive_opinion": "EU backing", "review_extended": "FDA review extended",
            "clinical_hold": "FDA clinical hold", "hold_lifted": "Clinical hold lifted",
            "programme_ended": "Development stopped", "trial_paused": "Trial paused",
            "manufacturing_problem": "Plant problem"}
    for r in conn.execute("SELECT asset_id, kind, indication, event_date, quote, url"
                          "  FROM regulatory_events WHERE company_id = ? AND asset_id IS NOT NULL",
                          (company_id,)):
        if r["asset_id"] in names:
            out[r["asset_id"]].append({"when": (r["event_date"] or "")[:10], "kind": said.get(r["kind"], ""),
                                       "title": clip(r["quote"], 220), "url": r["url"] or ""})
    filed = {c: conn.execute("SELECT title, url, published_at, source FROM news WHERE company_id = ?"
                             "  AND title IS NOT NULL ORDER BY published_at DESC", (c,)).fetchall()
             for c in {company_id, *(p for held in partners.values() for p in held)}}
    for aid, look in looks.items():
        seen = {re.sub(r"\W+", "", x["title"].casefold())[:60] for x in out[aid]}
        for r in [x for c in (company_id, *partners.get(aid, [])) for x in filed[c]]:
            key = re.sub(r"\W+", "", r["title"].casefold())[:60]
            if key in seen or not look.search(r["title"]):
                continue
            seen.add(key)
            out[aid].append({"when": (r["published_at"] or "")[:10], "title": clip(r["title"], 220),
                             "kind": "Daily pulse (AI summary)" if "pulse" in (r["source"] or "") else "",
                             "url": r["url"] or ""})
        out[aid] = sorted(out[aid], key=lambda x: x["when"], reverse=True)[:NEWS]
    return out


def _protection(conn, ticker: str, ids: list) -> dict:
    """{asset_id: what protects it}: the date and its basis, the last patent listed, generic
    filers on the FDA's list, a copy on the market and the Medicare price round."""
    import product_profile
    dates = loe.for_assets(conn, ids)
    copies = {r.get("asset_id") or r.get("id"): r for r in competitors.record(conn, ticker)}
    last = {r["asset_id"]: r["d"] for r in conn.execute(
        f"SELECT asset_id, MAX(expiry_date) AS d FROM exclusivities WHERE protection_type LIKE '%patent%'"
        f" AND asset_id IN ({_marks(ids)})"
        " GROUP BY asset_id", tuple(ids))}
    no_price = ira.no_price()
    round_ = {ira._norm(r["brand"]): r["ipay"] for r in ira.selected(conn)
              if (r["drug"], r["ipay"]) not in no_price}
    brands = {r["id"]: ira._norm(r["brand_name"]) for r in conn.execute(
        f"SELECT id, brand_name FROM assets WHERE id IN ({_marks(ids)})", tuple(ids))}
    out = {}
    for aid in ids:
        found = dates.get(aid) or {}
        listed = product_profile._paragraph_iv(conn, aid) or []
        first = [min((r[k] for r in listed if r.get(k)), default=None)
                 for k in ("submission_date", "first_approval", "first_marketing")]
        out[aid] = {"date": found.get("date"), "basis": found.get("basis") or "",
                    "past": bool(found.get("past")), "last": last.get(aid),
                    "filers": {"n": max((r.get("anda_count") or 0 for r in listed), default=0), "since": first[0],
                               "approved": first[1], "sold": first[2]} if listed else None,
                    "copy": {k: (copies.get(aid) or {}).get(k) for k in ("status", "kind", "since")}, "medicare": round_.get(brands[aid])}
    return out


def _access(conn, ids: list) -> dict:
    """{asset_id: Medicare's own counts}, each part and file apart: they never sum."""
    out = defaultdict(dict)
    for aid, rows in _by_asset(conn, "SELECT asset_id, part, year, total_spending, total_claims,"
                                     "       total_beneficiaries FROM drug_demand"
                                     " WHERE asset_id IN ({ids}) ORDER BY year", ids).items():
        parts = defaultdict(lambda: defaultdict(lambda: [0.0, 0]))
        for r in rows:
            held = parts[r["part"]][r["year"]]
            held[0] += r["total_spending"] or 0
            held[1] += r["total_beneficiaries"] or 0
        part, years = max(parts.items(), key=lambda kv: kv[1][max(kv[1])][0])
        year = max(years)
        out[aid]["demand"] = {"part": part, "year": year, "spend": years[year][0] / 1e6,
                              "patients": years[year][1] or None,
                              "before": (years[year - 1][1] or None) if year - 1 in years else None}
    for aid, rows in _by_asset(conn, "SELECT asset_id, data_year, national_prescribers"
                                     "  FROM partd_prescribing WHERE asset_id IN ({ids})"
                                     " ORDER BY data_year", ids).items():
        out[aid]["prescribers"] = {"year": rows[-1]["data_year"], "n": rows[-1]["national_prescribers"]}
    for aid, rows in _by_asset(conn, "SELECT asset_id, release_date, contract_year, formularies_total,"
                                     "       formularies_listing, pa_formularies"
                                     "  FROM partd_formulary_access WHERE asset_id IN ({ids})"
                                     " ORDER BY release_date", ids).items():
        r = rows[-1]
        out[aid]["plans"] = {"year": r["contract_year"], "of": r["formularies_total"],
                             "listing": r["formularies_listing"], "asks": r["pa_formularies"]}
    return out


# What the molecule is, in ChEMBL's classes. A peptide is filed as a drug application and is
# not a small molecule, so ChEMBL's class is read before the book's.
_KIND = {"Small molecule": "small molecule", "Antibody": "antibody", "Protein": "peptide or protein",
         "Antibody drug conjugate": "antibody-drug conjugate", "Enzyme": "enzyme", "Gene": "gene therapy",
         "Cell": "cell therapy", "Oligonucleotide": "RNA or DNA medicine", "Vaccine component": "vaccine",
         "Oligosaccharide": "oligosaccharide"}


def _made(asset: dict, chembl: str) -> str:
    """What kind of medicine it is. The book's own word follows the FDA route, which files a
    peptide as a small molecule and some proteins the other way about."""
    if re.search(r"tide\b", asset["generic_name"] or "", re.I):
        return "peptide"
    kind = _KIND.get(chembl)
    return asset["modality"] or "" if kind in (None, "small molecule") and asset["modality"] else kind or ""


def _twins(conn, assets: dict) -> dict:
    """{asset_id: [(the same brand's asset under another covered company, its id, its name)]}."""
    brands = defaultdict(list)
    for r in conn.execute("SELECT a.id, a.brand_name, c.id AS company, c.name FROM assets a JOIN companies c"
                          "  ON c.id = a.owner_company_id WHERE a.brand_name IS NOT NULL"
                          "   AND a.is_marketed AND a.id NOT IN (SELECT asset_id FROM retired_programmes)"
                          " ORDER BY a.id"):
        if r["id"] not in assets:
            brands[r["brand_name"].casefold()].append((r["id"], r["company"], r["name"]))
    return {a: brands.get((r["brand_name"] or "\0").casefold(), []) for a, r in assets.items()
            if r["is_marketed"]}


def cards(db_path, ticker: str) -> dict | None:
    """Every drug of a company as its card needs it, keyed by asset id. None for a ticker
    the book does not cover."""
    conn = db.get_connection(db_path)
    try:
        company = conn.execute("SELECT id, ticker, name FROM companies WHERE ticker = ?",
                               (ticker.upper(),)).fetchone()
        if company is None:
            return None
        assets = {r["id"]: dict(r) for r in conn.execute(
            "SELECT * FROM assets WHERE owner_company_id = ?"
            "   AND id NOT IN (SELECT asset_id FROM retired_programmes)", (company["id"],))}
        ids = sorted(assets)
        if not ids:
            return {"ticker": company["ticker"], "company": company["name"], "drugs": {}}
        rates = fx.latest_usd_rates(db_path)
        vocabulary = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM indications")}
        aliases = _by_asset(conn, "SELECT asset_id, internal_code FROM asset_aliases"
                                  " WHERE asset_id IN ({ids})", ids)
        names = {a: landscape._names(r, [x["internal_code"] for x in aliases.get(a, [])])
                 for a, r in assets.items()}
        # A shared brand keeps its label, approvals and mechanism under one of its companies.
        twins = _twins(conn, assets)
        both = sorted({*ids, *(t[0] for rows in twins.values() for t in rows)})

        def borrowed(found: dict) -> dict:
            return {a: found.get(a) or next((found[t[0]] for t in twins.get(a, []) if found.get(t[0])), None)
                    for a in ids}

        pharm = borrowed(landscape._pharmacology(conn, both))
        labels = borrowed({a: approved_indications.current_label(conn, a) for a in both})
        label_rows = borrowed({a: rows[-1] for a, rows in _by_asset(
            conn, "SELECT asset_id, setid, effective_time FROM labels WHERE asset_id IN ({ids})"
                  "   AND indications_text IS NOT NULL ORDER BY id", both).items()})
        approved = borrowed({a: rows[0] for a, rows in _by_asset(
            conn, "SELECT asset_id, approval_date, agency, application_number FROM approvals"
                  " WHERE asset_id IN ({ids}) AND approval_date IS NOT NULL"
                  " ORDER BY approval_date", both).items()})
        widened = borrowed({a: rows[0]["approval_date"] for a, rows in _by_asset(
            conn, "SELECT asset_id, approval_date FROM supplements WHERE asset_id IN ({ids})"
                  "   AND approval_date IS NOT NULL AND submission_class_code = 'EFFICACY'"
                  " ORDER BY approval_date DESC", both).items()})
        europe = {(r["name"] or "").casefold(): r["authorised_on"] for r in conn.execute(
            "SELECT name, authorised_on FROM eu_medicines WHERE status = 'Authorised'")}
        marketed = {a for a in ids if assets[a]["is_marketed"]}
        diseases = _diseases(conn, ids, vocabulary, labels, marketed)
        first = {a: [d for d in diseases[a] if d["label"] or d["phase"] in _LATE
                     or d["phase"] == "Phase 4"][:DISEASES] or diseases[a][:2] for a in ids}
        groups, group_of = _rivals(conn, {d["id"] for rows in first.values() for d in rows},
                                   vocabulary, rates)
        sales, studies = _sales(conn, ids, rates), _studies(conn, ids)
        inputs, written = _inputs(conn, ids, vocabulary), _written(
            conn, company["id"], names, {a: [t[1] for t in rows] for a, rows in twins.items()})
        guarded, access = _protection(conn, company["ticker"], ids), _access(conn, ids)
        out = {}
        for a in ids:
            r, held = assets[a], pharm.get(a) or {}
            say = {k: [x["value"] for x in held.get(k, [])] for k in
                   ("mechanism", "target", "route", "molecule_type", "epc_class")}
            warning = next(iter(held.get("boxed_warning", [])), None)
            lab = label_rows.get(a)
            # The warning is stored by ingredient, off the first label found: Jardiance's was a
            # metformin combination's. Only one read off the drug's own label is its own.
            own = bool(warning and lab and lab["setid"] and lab["setid"] in (warning.get("url") or ""))
            mine, targets = {n.casefold() for n in names[a]}, {x.casefold() for x in say["target"]}
            rivals, seen = [], set()
            for d in first[a]:
                g = group_of[d["id"]]
                if g in seen:
                    continue
                seen.add(g)
                rivals.append({"disease": d["name"], "label": d["label"], "phase": d["phase"],
                               **_against(mine, company["ticker"], targets, groups.get(g, []))})
            out[str(a)] = {
                "id": a, "name": r["brand_name"] or r["generic_name"] or r["internal_code"],
                "generic": r["generic_name"], "names": names[a],
                "shared": [t[2] for t in twins.get(a, [])], "marketed": bool(r["is_marketed"]),
                "modality": _made(r, (say["molecule_type"] or [""])[0]),
                "route": say["route"], "mechanism": say["mechanism"] or [
                    re.sub(r"\s*\[EPC\]", "", x) for x in say["epc_class"]],
                "mechanismSource": (held.get("mechanism") or held.get("epc_class") or [{}])[0].get("url") or "",
                "warning": clip(re.sub(r"^\s*(?:BOXED )?WARNING:?\s*", "", warning["value"], flags=re.I), 360)
                if own else "",
                "warningElsewhere": bool(warning and r["is_marketed"]) and not own,
                "label": {"uses": [dict(u) for u in label_uses.uses(
                              labels[a], (r["brand_name"] or "", r["generic_name"] or ""))],
                          "as_of": lab["effective_time"] or "",
                          "url": f"https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid={lab['setid']}"
                          if lab["setid"] else ""} if lab and labels[a] else None,
                "approved": (approved.get(a) or {}).get("approval_date"),
                "newUse": widened.get(a), "europe": europe.get((r["brand_name"] or "\0").casefold()),
                "diseases": [{k: d[k] for k in ("name", "phase", "label")} for d in diseases[a][:12]],
                "diseasesAll": len(diseases[a]), "rivals": rivals, "sales": sales.get(a),
                "studies": studies[a], "inputs": inputs.get(a, []), "news": written.get(a, []),
                "protection": guarded[a], "access": access.get(a) or {}}
        return {"ticker": company["ticker"], "company": company["name"], "drugs": out}
    finally:
        conn.close()
