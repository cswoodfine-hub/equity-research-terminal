"""What the Catalysts tab draws beside ``catalysts_command``'s read (docs/design/catalysts-tab.md).

``GET /companies/{t}/catalysts/view`` has the gates, their legs and the dated events, and works
out a forecast to answer. This has the rest, and reads the book alone:

- the study behind each readout, as the registry describes it;
- what the drug's earlier trials showed: the registry's posted results, and what the company
  announced;
- readouts ahead at other covered companies whose studies share a disease heading;
- results already in, with the share's move over two sessions less its sector fund, by the
  measure ``readout_range_log`` scores with;
- reports held for a person, the options priced for an event, and undated company results;
- the evidence read by hand (``evidence/readouts.json``), which is a reading with its sources
  and never an input. It sits outside ``data/`` so that a new reading moves no valuation's stamp.

Nothing is written and nothing is estimated: what the book does not hold is left out.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import catalyst_outcomes
import clinical_holds
import db

EVIDENCE = Path(__file__).resolve().parent.parent / "evidence" / "readouts.json"
AHEAD_DAYS = 731              # readouts elsewhere, the page's own two years
RESULT_DAYS = 730             # how far back a result is listed
TRIALS_SHOWN = 7
SAID_SHOWN = 4
ELSEWHERE_SHOWN = 6
QUOTE = 240
# Headings the registry's own tree puts on almost any study, so two that share only one of
# these are not in the same disease.
TOO_WIDE = {"Neoplasms", "Carcinoma", "Syndrome", "Disease", "Inflammation", "Infections",
            "Recurrence", "Body Weight", "Neoplasm Metastasis"}
_NCT = re.compile(r"NCT\d{8}")
_LATE = re.compile(r"\b[23]\b")


# An SEC address carries the accession number without its dashes.
_ACCESSION = re.compile(r"/(\d{10})(\d{2})(\d{6})/")


def _rows(conn, sql: str, *args) -> list:
    return [dict(r) for r in conn.execute(sql, args)]


def _marks(items) -> str:
    return ",".join("?" * len(items))


def _name(r: dict) -> str | None:
    return r.get("brand_name") or r.get("generic_name") or r.get("internal_code")


def clip(text, limit: int) -> str:
    """``text`` on one line, cut at a word."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[:limit - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def headings(mesh_terms) -> set:
    """The disease headings the registry files a study under, the widest left out."""
    try:
        found = (json.loads(mesh_terms or "{}") or {}).get("meshes") or []
        return {m["term"] for m in found if m.get("term") and m["term"] not in TOO_WIDE}
    except (ValueError, TypeError, AttributeError):
        return set()


def first_number(text) -> float | None:
    found = re.search(r"\d*\.?\d+(?:[eE]-?\d+)?", str(text or ""))
    return float(found[0]) if found else None


# --------------------------------------------------------------------- the studies ahead
def pending(conn, company_id: int, ticker: str) -> list:
    """The events ahead with the asset and the study of each: the company's own, and those on an
    asset it owns or has a share of, which its calendar lists too (CRISPR and Casgevy)."""
    return _rows(conn, """
        SELECT k.id, k.asset_id, k.catalyst_type, k.title, COALESCE(k.nct_id, k.description) AS nct,
               a.brand_name, a.generic_name, a.internal_code
          FROM catalysts k LEFT JOIN assets a ON a.id = k.asset_id
         WHERE COALESCE(k.status, 'pending') = 'pending'
           AND (k.company_id = ? OR a.owner_company_id = ? OR k.asset_id IN (
                SELECT asset_id FROM assumptions
                 WHERE key = 'partner_ticker' AND UPPER(COALESCE(text_value, '')) = ?))""",
                 company_id, company_id, ticker)


def studies(conn, company_id: int, ncts) -> dict:
    """The registry's row for each study: the ones on the calendar and every Phase 2 and 3
    study the company runs, since a priced gate can sit on one the calendar does not list."""
    ncts = sorted(ncts)
    held = clinical_holds.in_force()
    out = {}
    for r in _rows(conn, f"""
            SELECT nct_id, acronym, title, phase, overall_status, primary_completion_date, enrollment,
                   primary_outcome, design, start_date FROM trials
             WHERE nct_id IN ({_marks(ncts)})
                OR (sponsor_company_id = ? AND (phase LIKE '%2%' OR phase LIKE '%3%'))""",
                   *ncts, company_id):
        out[r["nct_id"]] = {
            "name": r["acronym"], "title": r["title"], "phase": r["phase"],
            "status": r["overall_status"], "done": r["primary_completion_date"],
            "n": r["enrollment"], "measures": clip(r["primary_outcome"], 170) or None,
            "design": r["design"], "start": r["start_date"]}
        if r["nct_id"] in held:
            # The registry still says recruiting; the company's filing says the FDA stopped it.
            out[r["nct_id"]]["status"] = clinical_holds.words(held[r["nct_id"]])
    return out


def lead_indications(conn, asset_ids) -> dict:
    """Each asset's lead indication, for a gate whose study names no disease."""
    ids, out = sorted(asset_ids), {}
    for r in _rows(conn, f"""
            SELECT ai.asset_id, i.name FROM asset_indications ai
              JOIN indications i ON i.id = ai.indication_id
             WHERE ai.asset_id IN ({_marks(ids)}) ORDER BY ai.is_lead DESC, ai.id""", *ids):
        out.setdefault(str(r["asset_id"]), r["name"])
    return out


def elsewhere(conn, company_id: int, ncts, today: dt.date) -> dict:
    """{study: {"n", "rows"}}: Phase 2 and 3 readouts ahead at other covered companies whose
    study shares a disease heading with this one, one row a drug, the soonest first."""
    until = (today + dt.timedelta(days=AHEAD_DAYS)).isoformat()
    ncts = sorted(ncts)
    own = {r["nct_id"]: headings(r["mesh_terms"]) for r in _rows(
        conn, f"SELECT nct_id, mesh_terms FROM trials WHERE nct_id IN ({_marks(ncts)})", *ncts)}
    others = []
    for r in _rows(conn, """
            SELECT c.ticker, t.phase, t.mesh_terms, k.expected_date, k.guided_date,
                   k.guided_confidence, a.brand_name, a.generic_name, a.internal_code
              FROM catalysts k JOIN companies c ON c.id = k.company_id
              JOIN trials t ON t.nct_id = COALESCE(k.nct_id, k.description)
              LEFT JOIN assets a ON a.id = k.asset_id
             WHERE k.company_id <> ? AND COALESCE(k.status, 'pending') = 'pending'
               AND k.catalyst_type = 'data readout'
               AND (t.phase LIKE '%2%' OR t.phase LIKE '%3%')
             ORDER BY COALESCE(k.guided_date, k.expected_date), k.id""", company_id):
        day, name = r["guided_date"] or r["expected_date"], _name(r)
        if name and day and today.isoformat()[:7] <= day[:7] and day <= until:
            others.append((headings(r["mesh_terms"]), {
                "t": r["ticker"], "drug": name, "phase": r["phase"], "date": r["expected_date"],
                "guided": {"date": r["guided_date"], "confidence": r["guided_confidence"]}
                if r["guided_date"] else None}))
    out = {}
    for nct, mine in own.items():
        rows, seen = [], set()
        for theirs, row in others:
            shared = mine & theirs
            if shared and (row["t"], row["drug"]) not in seen:
                seen.add((row["t"], row["drug"]))
                rows.append({**row, "disease": sorted(shared)[0]})
        if rows:
            out[nct] = {"n": len(rows), "rows": rows[:ELSEWHERE_SHOWN]}
    return out


# ------------------------------------------------------------------- what came before
def earlier_trials(conn, asset_id: int) -> list:
    """The asset's completed Phase 2 and 3 studies, the ones with a tested result first. The
    result is the first main measure at its best dose: the smallest p-value posted for it."""
    out = []
    for x in _rows(conn, """
            SELECT nct_id, acronym, phase, title, conditions, enrollment,
                   COALESCE(primary_completion_date, completion_date) AS ended
              FROM completed_trials
             WHERE asset_id = ? AND (phase LIKE '%2%' OR phase LIKE '%3%')
             ORDER BY COALESCE(primary_completion_date, completion_date) DESC, nct_id""", asset_id):
        try:
            conditions = json.loads(x["conditions"] or "[]")
        except ValueError:
            conditions = []
        row = {"nct": x["nct_id"], "name": x["acronym"] or x["nct_id"], "title": x["title"],
               "phase": (x["phase"] or "").replace("Phase ", ""), "ended": x["ended"],
               "n": x["enrollment"], "conditions": conditions[:2]}
        main = conn.execute("""SELECT outcome_index, title FROM trial_result_outcomes
                                WHERE nct_id = ? AND outcome_type = 'PRIMARY'
                                ORDER BY outcome_index, id LIMIT 1""", (x["nct_id"],)).fetchone()
        if main:
            row["measures"] = re.sub(r"\s*\(.*", "", main["title"] or "")[:110]
            # A Bayesian posterior is not a p-value, whatever column it is posted in.
            tests = [z for z in _rows(conn, """
                SELECT method, param_type, param_value, ci_lower, ci_upper, p_value
                  FROM trial_result_analyses WHERE nct_id = ? AND outcome_index = ? ORDER BY id""",
                                      x["nct_id"], main["outcome_index"])
                     if first_number(z["p_value"]) is not None and "ayes" not in (z["method"] or "")]
            if tests:
                best = min(tests, key=lambda z: first_number(z["p_value"]))
                row.update(p=str(best["p_value"]).strip(), beat=first_number(best["p_value"]) < .05,
                           gap=best["param_value"], low=best["ci_lower"], high=best["ci_upper"],
                           gap_is=best["param_type"])
        out.append(row)
    out.sort(key=lambda r: ("p" not in r, "measures" not in r))
    return out


def announced(rows: list, drug: str | None) -> list:
    """What companies said of this drug's results, matched on its name: one a month, newest
    first. ``rows`` is every signed readout on file."""
    key = re.split(r"[ /(,]", (drug or "").lower())[0]
    out: list = []
    for x in rows if len(key) > 3 else ():
        quote = re.sub(r"\s+", " ", x["quote"] or "").strip()
        if key not in (x["drug"] or "").lower() or any(
                o["quote"][:60] == quote[:60] or o["date"][:7] == (x["event_date"] or "")[:7] for o in out):
            continue
        out.append({"date": x["event_date"] or "", "phase": x["phase"], "met": x["outcome"] == "positive",
                    "quote": clip(quote, QUOTE), "url": x["source_url"]})
    return out[:SAID_SHOWN]


def track_records(conn, assets: dict) -> dict:
    """{asset id: {"n", "trials", "said"}} for each asset with an event ahead."""
    said = _rows(conn, """SELECT drug, phase, outcome, event_date, quote, source_url FROM trial_readouts
                           WHERE outcome IN ('positive', 'negative') ORDER BY event_date DESC, id DESC""")
    out = {}
    for aid, name in assets.items():
        trials, told = earlier_trials(conn, aid), announced(said, name)
        if trials or told:
            out[str(aid)] = {"n": len(trials), "trials": trials[:TRIALS_SHOWN], "said": told}
    return out


# ---------------------------------------------------------------------- results already in
def results(conn, company_id: int, ticker: str, today: dt.date) -> list:
    """Each result on file, the newest first, one a drug a day, with the share's move over two
    sessions less its sector fund (``readout_range_log``). None where a session is not in yet."""
    import benchmark_series
    import implied_record
    import readout_moves
    import readout_range_log
    since = (today - dt.timedelta(days=RESULT_DAYS)).isoformat()
    found = _rows(conn, f"""
        SELECT res.outcome, res.event_date, res.event_id, k.title, k.catalyst_type, k.nct_id, k.source_url,
               k.description, a.brand_name, a.generic_name, a.internal_code, a.is_marketed
          FROM catalyst_resolutions res JOIN catalysts k ON k.id = res.catalyst_id
          LEFT JOIN assets a ON a.id = k.asset_id
         WHERE k.company_id = ? AND res.outcome IN ('met', 'missed') AND length(res.event_date) = 10
           AND res.event_date >= ? AND {catalyst_outcomes.standing('res')}
         ORDER BY res.event_date DESC, res.id DESC""", company_id, since)
    entered = pressed(conn, company_id, since)
    if not found:
        return entered
    cap = readout_moves.company_inputs(conn, company_id, ticker)["market_cap_musd"] or 0
    large = cap >= readout_moves.LARGE_MUSD
    closes = implied_record.closes(conn, ticker)
    bars = {s: benchmark_series.series(conn, s) for s in ("PPH", benchmark_series.BENCHMARK)}
    held = {r["announced"]: r for r in readout_moves.load() if r["ticker"] == ticker}
    out, seen, moves = [], set(), {}
    for x in found:
        name, day = _name(x) or "A study", x["event_date"]
        if (name.lower(), day) in seen:
            continue
        seen.add((name.lower(), day))
        nct = _NCT.search(" ".join(str(x[k] or "") for k in ("nct_id", "title", "source_url", "description")))
        study = conn.execute("SELECT acronym, phase, mesh_terms FROM trials WHERE nct_id = ?",
                             (nct[0],)).fetchone() if nct else None
        if day not in moves:
            moves[day] = (held[day]["net_move"] if day in held else
                          readout_range_log._reaction(conn, {"event_date": day}, closes, bars, large)[0])
        phase = re.search(r"Phase (\d(?:/\d)?)", x["title"] or "") or re.search(
            r"Phase (\d(?:/\d)?)", (study["phase"] if study else "") or "")
        out.append({
            "date": day, "drug": name, "marketed": bool(x["is_marketed"]), "met": x["outcome"] == "met",
            "kind": "FDA" if x["catalyst_type"] == "PDUFA" else "readout", "phase": phase[1] if phase else None,
            "nct": nct[0] if nct else None, "study": study["acronym"] if study else None,
            "disease": next(iter(sorted(headings(study["mesh_terms"]))), None) if study else None,
            "move": moves[day], "url": ((held.get(day) or {}).get("source_url")
                                        or announced_at(conn, company_id, x["event_id"]) or x["source_url"])})
    return sorted(out + entered, key=lambda r: r["date"], reverse=True)


def announced_at(conn, company_id: int, event_id: str | None) -> str | None:
    """The page that announced a result, from the resolution's own event. The calendar row's
    link is where its date came from: relutrigine's refusal of 2026-12-16 opened the June
    filing that set the decision date."""
    import events
    kind, _, key = (event_id or "").partition(":")
    if kind == "filing":
        row = conn.execute("SELECT url FROM filings WHERE accession = ?", (key,)).fetchone()
        return row["url"] if row else None
    return next((r["url"] for r in _rows(conn, "SELECT url FROM news WHERE company_id = ? AND url IS NOT NULL",
                                         company_id) if events.event_id(url=r["url"]) == event_id), None) if key else None


def pressed(conn, company_id: int, since: str) -> list:
    """Outcomes recorded with the page's own button, which files no result day: the row's last
    write is the day it was recorded, so no share move is read off it."""
    out = []
    for x in _rows(conn, """
            SELECT k.status, k.updated_at, k.title, k.catalyst_type, k.nct_id, k.source_url, k.description,
                   a.brand_name, a.generic_name, a.internal_code, a.is_marketed
              FROM catalysts k LEFT JOIN assets a ON a.id = k.asset_id
             WHERE k.company_id = ? AND k.status IN ('met', 'missed') AND k.updated_at >= ?
               AND NOT EXISTS (SELECT 1 FROM catalyst_resolutions r WHERE r.catalyst_id = k.id)""",
                   company_id, since):
        nct = _NCT.search(" ".join(str(x[k] or "") for k in ("nct_id", "title", "source_url", "description")))
        study = conn.execute("SELECT acronym, mesh_terms FROM trials WHERE nct_id = ?",
                             (nct[0],)).fetchone() if nct else None
        phase = re.search(r"Phase (\d(?:/\d)?)", x["title"] or "")
        out.append({
            "date": x["updated_at"][:10], "drug": _name(x) or "A study", "marketed": bool(x["is_marketed"]),
            "met": x["status"] == "met", "kind": "FDA" if x["catalyst_type"] == "PDUFA" else "readout",
            "phase": phase[1] if phase else None, "nct": nct[0] if nct else None,
            "study": study["acronym"] if study else None,
            "disease": next(iter(sorted(headings(study["mesh_terms"]))), None) if study else None,
            "move": None, "url": x["source_url"], "pressed": True})
    return out


def past_moves(conn, company_id: int, ticker: str) -> list:
    """The company's own rows of the readout record: its share's move on each past result, with
    the drug where the reader took one from the same document or from the company's one result
    of that day."""
    import readout_moves
    told = _rows(conn, """SELECT drug, accession, source_url, event_date FROM trial_readouts
                           WHERE company_id = ? AND drug IS NOT NULL
                             AND outcome IN ('positive', 'negative', 'duplicate') ORDER BY id""", company_id)

    def drug(r: dict) -> str | None:
        acc = _ACCESSION.search(r["source_url"] or "")
        acc = "-".join(acc.groups()) if acc else None
        same = {x["drug"] for x in told if x["source_url"] == r["source_url"] or (acc and x["accession"] == acc)}
        same = same or {x["drug"] for x in told if (x["event_date"] or "")[:10] == r["announced"]}
        return next(iter(same)) if len(same) == 1 else None
    return [{"date": r["announced"], "met": r["outcome"] == "pass", "phase": r["phase"], "drug": drug(r),
             "move": r["net_move"], "url": r["source_url"]}
            for r in readout_moves.load() if r["ticker"] == ticker]


def options(conn, ticker: str, today: dt.date) -> list:
    """The newest read of what options price for each event, none older than the record itself
    still calls current. An event is its title and its date: every study of one drug at one
    phase carries the same title."""
    import implied_record
    floor = (today - dt.timedelta(days=implied_record.CURRENT_DAYS)).isoformat()
    out = {}
    for event in implied_record.series(conn, ticker):
        last = event["rows"][-1]
        if last.get("event_move") is not None and last["as_of"] >= floor and last["expiry"] >= today.isoformat():
            key = (event["title"], event["expected_date"])
            if key not in out or out[key]["quoted"] < str(last["quoted_at"] or last["as_of"])[:10]:
                out[key] = {"title": key[0], "date": key[1], "move": last["event_move"],
                            "expiry": last["expiry"], "quoted": str(last["quoted_at"] or last["as_of"])[:10]}
    return list(out.values())


# -------------------------------------------------------------------- evidence read by hand
def evidence(conn, ticker: str, path=None) -> dict:
    """The readings held for this company: {"sources", "rows"}, each row with the ids of the
    company's assets that go by its drug's name. The page shows one only on the event it was
    read for (``catalysts_tab_view.reading``)."""
    try:
        held = json.loads(Path(path or EVIDENCE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"sources": {}, "rows": []}
    rows = []
    for r in held.get("readouts") or []:
        if ticker not in r.get("companies", []):
            continue
        name = r["drug"].lower()
        ids = [a["id"] for a in _rows(conn, """
            SELECT id FROM assets WHERE ? IN (LOWER(COALESCE(brand_name, '')),
                   LOWER(COALESCE(generic_name, '')), LOWER(COALESCE(internal_code, '')))""", name)]
        rows.append({**{k: v for k, v in r.items() if k != "companies"}, "asset_ids": ids})
    text = json.dumps(rows)
    return {"sources": {k: v for k, v in (held.get("sources") or {}).items() if f'"{k}"' in text},
            "rows": rows}


def build(ticker: str, today: dt.date | None = None, db_path=None) -> dict | None:
    """The page's second read. None for an unknown ticker."""
    import landed_readouts
    today, ticker = today or dt.date.today(), ticker.upper()
    conn = db.get_connection(db_path)
    try:
        company = conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()
        if company is None:
            return None
        cid, ahead = company["id"], pending(conn, company["id"], ticker)
        assets = {r["asset_id"]: _name(r) for r in ahead if r["asset_id"]}
        # A line the model prices with no date on the calendar is on the page too.
        assets.update({r["id"]: _name(r) for r in _rows(conn, """
            SELECT id, brand_name, generic_name, internal_code FROM assets
             WHERE owner_company_id = ? AND COALESCE(is_marketed, 0) = 0""", cid)})
        listed = {m[0] for r in ahead for m in [_NCT.search(r["nct"] or "")] if m}
        found = studies(conn, cid, listed)
        out = {"ticker": ticker, "today": today.isoformat(), "studies": found,
               "indications": lead_indications(conn, assets),
               "elsewhere": elsewhere(conn, cid, set(found), today),
               "drugs": track_records(conn, assets), "results": results(conn, cid, ticker, today),
               "past": past_moves(conn, cid, ticker), "options": options(conn, ticker, today),
               "evidence": evidence(conn, ticker)}
    finally:
        conn.close()
    out["reports"] = landed_readouts.block(db_path, ticker, today=today)
    return out
