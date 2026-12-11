"""How well the timing reader reads, and what its dates would have been worth.

The two checks every new rule passes before it writes (docs/plans/2026-12-09-nothing-
unaccounted.md, phase 5; the news pipeline's reader_eval.py and replay.py are the same
two for results). Both run on a scratch copy of the book and write nothing anywhere.

**Evaluation**, on hand labels. Every row of ``data/curated_catalysts.csv`` that dates
a registry study (``guides_nct``) is a person's reading of a company's document: the
study, the period and the page. The reader reads that page; for each study the label
names it either states the same period (right), another one (wrong), or none (missed).
A wrong date is the error that matters: a missed one leaves the registry's window.

    backend/.venv/bin/python backend/readout_timing_eval.py evaluate OUT.json

**Replay**, on what happened. Every Phase 2 or 3 result the book recorded met or missed
in a span of days: the reader reads the company's documents dated before the result, as
if on the eve, and the date it would have written is set beside the day the result came.
Reported: how many results it would have dated, how many fell inside the company's
window, and how many inside the registry's own (``readout_dates.registry_window``).

    backend/.venv/bin/python backend/readout_timing_eval.py replay 2026-07-15 2026-12-10 OUT.json
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import sqlite3
import sys
import tempfile
import urllib.request

import db
import readout_dates
import readout_timing


def scratch_copy(src_path=None) -> pathlib.Path:
    """A copy of the book to read on, made with SQLite's backup, never a link."""
    dest = pathlib.Path(tempfile.mkdtemp()) / "book.db"
    src = sqlite3.connect(str(src_path or db.version()[0]))
    dst = sqlite3.connect(str(dest))
    src.backup(dst)
    dst.close()
    src.close()
    return dest


def _accession(url: str) -> str | None:
    m = re.search(r"/(\d{10})(\d{2})(\d{6})/", url or "")
    return f"{m[1]}-{m[2]}-{m[3]}" if m else None


def _fetch(url: str) -> str:
    import contact
    import pdufa
    if "sec.gov" in url:
        req = urllib.request.Request(url, headers={"User-Agent": contact.sec_agent()})
        with urllib.request.urlopen(req, timeout=60) as resp:
            return pdufa.strip_html(resp.read().decode("utf-8", "replace"))
    return readout_timing.read_page(url)


def _doc_for(conn, company_id: int, url: str, date: str | None) -> dict | None:
    """The document behind a label: its sections on file by accession, else the page."""
    acc = _accession(url)
    if acc:
        rows = conn.execute("SELECT filed_date, section, text FROM filing_sections"
                            " WHERE accession = ? AND company_id = ?", (acc, company_id)).fetchall()
        if rows:
            return {"key": f"eval:{url}", "url": url, "date": rows[0]["filed_date"],
                    "kind": "filing", "text": "\n".join(r["text"] or "" for r in rows)}
    try:
        text = _fetch(url)
    except Exception:                                               # noqa: BLE001
        return None
    return {"key": f"eval:{url}", "url": url, "date": date, "kind": "page", "text": text}


def _read_doc(conn, company: dict, doc: dict, items: list, complete, ask, today) -> list:
    """The passed and held reads of one document, made exactly as the reader makes them
    (readout_timing.read_company), on this scratch book."""
    got = readout_timing.read_company(conn, company, today, complete, ask, force=True,
                                      docs=[dict(doc)])
    if got["errors"]:
        raise RuntimeError(got["errors"][0])
    out = [{"nct_id": r["nct_id"], "status": "written", "guided_date": r["guided_date"],
            "width": r["width"], "reason": None, "period": r["period"], "quote": r["quote"]}
           for r in got["rows"]]
    out += [{"nct_id": h.get("nct_id"), "status": "held", "guided_date": None, "width": None,
             "reason": h["reason"], "period": h["item"].get("period"),
             "quote": h["item"].get("quote")} for h in got["held"]]
    return out


def _with_study(conn, company_id: int, nct: str, today) -> list:
    """The company's pending studies, and the labelled one whatever its state now."""
    items = readout_timing.studies(conn, company_id, today)
    if nct and not any(s["nct_id"] == nct for s in items):
        conn.execute("UPDATE catalysts SET status = 'pending' WHERE description = ?"
                     " AND catalyst_type = 'data readout' AND company_id = ?", (nct, company_id))
        items = readout_timing.studies(conn, company_id, today, horizon_days=3650)
    return items


def evaluate(complete, ask, conn, today=None) -> dict:
    import curated_catalysts
    today = today or dt.date.today()
    results = []
    for r in curated_catalysts.rows():
        ncts = curated_catalysts.guided_ncts(r)
        if r["catalyst_type"] != "data readout" or not ncts:
            continue
        company = conn.execute("SELECT id, ticker, name FROM companies WHERE ticker = ?",
                               (r["ticker"],)).fetchone()
        if company is None:
            continue
        company = dict(company)
        doc = _doc_for(conn, company["id"], r["source_url"], None)
        want = (r["expected_date"], r["date_confidence"])
        for nct in ncts:
            rec = {"ticker": r["ticker"], "nct_id": nct, "want": list(want), "url": r["source_url"]}
            if doc is None:
                results.append({**rec, "verdict": "no document"})
                continue
            if not doc.get("date"):
                doc["date"] = today.isoformat()
            items = _with_study(conn, company["id"], nct, today)
            try:
                reads = _read_doc(conn, company, doc, items, complete, ask, today)
            except Exception as exc:                                # noqa: BLE001
                results.append({**rec, "verdict": "error", "error": str(exc)[:200]})
                continue
            mine = [x for x in reads if x["nct_id"] == nct]
            written = [x for x in mine if x["status"] == "written"]
            if any((x["guided_date"], x["width"]) == want for x in written):
                verdict = "right"
            elif written:
                verdict = "wrong"
            elif mine:
                verdict = "held"
            else:
                verdict = "missed"
            results.append({**rec, "verdict": verdict, "reads": mine})
    counts = {v: sum(r["verdict"] == v for r in results)
              for v in ("right", "wrong", "held", "missed", "no document", "error")}
    ran = counts["right"] + counts["wrong"] + counts["held"] + counts["missed"]
    written = counts["right"] + counts["wrong"]
    return {"cases": len(results), "counts": counts,
            "precision": round(counts["right"] / written, 3) if written else None,
            "recall": round(counts["right"] / ran, 3) if ran else None,
            "results": results}


def replay(complete, ask, conn, start: str, end: str) -> dict:
    """Each met or missed Phase 2/3 result in [start, end], read on its eve."""
    rows = [dict(r) for r in conn.execute(
        """SELECT DISTINCT co.id AS company_id, co.ticker, co.name, k.id AS catalyst_id,
                  k.description AS nct_id, k.expected_date, r.event_date, r.outcome
             FROM catalyst_resolutions r JOIN catalysts k ON k.id = r.catalyst_id
             JOIN companies co ON co.id = k.company_id
            WHERE r.outcome IN ('met', 'missed') AND k.catalyst_type = 'data readout'
              AND k.description LIKE 'NCT%' AND r.event_date BETWEEN ? AND ?
            ORDER BY r.event_date""", (start, end))]
    out = []
    for r in rows:
        eve = dt.date.fromisoformat(r["event_date"][:10]) - dt.timedelta(days=1)
        since = (eve - dt.timedelta(days=readout_timing.LOOKBACK_DAYS)).isoformat()
        conn.execute("UPDATE catalysts SET status = 'pending' WHERE id = ?", (r["catalyst_id"],))
        items = [s for s in readout_timing.studies(conn, r["company_id"], eve)]
        if not any(s["nct_id"] == r["nct_id"] for s in items):
            conn.execute("UPDATE catalysts SET status = ? WHERE id = ?",
                         (r["outcome"], r["catalyst_id"]))
            out.append({**r, "verdict": "not a Phase 2 or 3 study"})
            continue
        docs = [d for d in readout_timing.documents(conn, r["company_id"], since)
                if (d.get("date") or "") <= eve.isoformat()]
        company = {"id": r["company_id"], "ticker": r["ticker"], "name": r["name"]}
        best = None
        for doc in docs:
            try:
                reads = _read_doc(conn, company, doc, items, complete, ask, eve)
            except Exception:                                       # noqa: BLE001
                continue
            for x in reads:
                if x["nct_id"] == r["nct_id"] and x["status"] == "written" and (
                        best is None or doc["date"] > best["source_date"]):
                    best = {**x, "source_date": doc["date"], "source_url": doc["url"]}
        conn.execute("UPDATE catalysts SET status = ? WHERE id = ?", (r["outcome"], r["catalyst_id"]))
        reg = readout_dates.registry_window(r["expected_date"])
        day = r["event_date"][:10]
        rec = {**r, "registry_window": reg,
               "in_registry_window": bool(reg and reg[0] <= day <= reg[1])}
        if best:
            win = readout_dates.window(best["guided_date"], best["width"])
            rec.update(company=best, company_window=win,
                       in_company_window=bool(win and win[0] <= day <= win[1]),
                       verdict="dated")
        else:
            rec["verdict"] = "no company date"
        out.append(rec)
    dated = [x for x in out if x["verdict"] == "dated"]
    scored = [x for x in out if x["verdict"] in ("dated", "no company date")]
    return {"span": [start, end], "results": len(out), "scored": len(scored),
            "dated": len(dated),
            "in_company_window": sum(x["in_company_window"] for x in dated),
            "dated_in_registry_window": sum(x["in_registry_window"] for x in dated),
            "all_in_registry_window": sum(x["in_registry_window"] for x in scored),
            "rows": out}


if __name__ == "__main__":
    import env  # noqa: F401
    import llm
    ask = lambda s, u, sc: llm.judge(s, u, sc, llm.SIZER_CHECK_MODEL)  # noqa: E731
    conn = db.get_connection(scratch_copy())
    try:
        if sys.argv[1] == "evaluate":
            got = evaluate(llm.complete, ask, conn)
            path = sys.argv[2]
        else:
            got = replay(llm.complete, ask, conn, sys.argv[2], sys.argv[3])
            path = sys.argv[4]
    finally:
        conn.close()
    pathlib.Path(path).write_text(json.dumps(got, indent=1, default=str))
    print(json.dumps({k: v for k, v in got.items() if k not in ("results", "rows")}, indent=1))
