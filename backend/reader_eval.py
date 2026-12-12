"""How well the readers read, measured on results a person has already ruled on.

Stage 5 of docs/plans/2026-12-08-backend-for-news-pipeline.md. A change of model,
effort or prompt had nothing to be checked against: the tests hand canned replies to the
validators and never run a reader on a real document. This is the check. Its cases are
the book's own hand labels, never closures the readers made themselves:

- ``data/announced_readouts.csv``: results entered by hand with the sentence and the
  page, each a study's outcome that should close it;
- ``data/set_aside_reports.csv``: reports a person ruled decide no gate the book
  carries, which must not close anything;
- ``docs/research/2026-12-08-automated-closures-review.csv`` once its ruling column is
  filled: each closure ruled to stand or to be reopened;
- the misreads on record (``MISREADS``), each of which must now be held.

For each case the document is read as the reader reads it and the tie is put to the
same test a close passes (``catalyst_outcomes.tie_hold``). Reported: whether the outcome
was read right, whether the study was named right, and the close decision's precision
(of what it would close, how much should close) and recall (of what should close, how
much it would). Run as its own command, never in the suite, since a live run spends
model calls:

    backend/.venv/bin/python backend/reader_eval.py --cached     # stored replies only
    backend/.venv/bin/python backend/reader_eval.py --live       # asks the model

``--cached`` answers from the read log (read_log.py) and counts a case with no stored
reply as not run. ``--live`` asks the reader model once a case and costs its tokens.
"""
from __future__ import annotations

import csv
import json
import pathlib
import sys

import db

ROOT = pathlib.Path(__file__).resolve().parent.parent
ANNOUNCED = ROOT / "data" / "announced_readouts.csv"
SET_ASIDE = ROOT / "data" / "set_aside_reports.csv"
REVIEW = ROOT / "docs" / "research" / "2026-12-08-automated-closures-review.csv"

# Misreads on record. Each closed, or would close, something it should not have.
MISREADS = [
    {"ticker": "PEPG", "nct_id": "NCT06667453", "expect": "hold",
     "why": "one dose cohort of the ongoing FREEDOM2-DM1 (8-K of 2026-11-10)",
     "quote": ("PepGen also released today positive topline results from the 10 mg/kg "
               "multiple ascending dose cohort of the ongoing Phase 2 FREEDOM2-DM1 trial")},
]


def _rows(path: pathlib.Path) -> list:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))


def cases() -> list:
    """Every hand-ruled case, as {source, ticker, url, nct_id, expect, outcome, quote}."""
    out = []
    for r in _rows(ANNOUNCED):
        out.append({"source": "announced", "ticker": r["ticker"], "url": r.get("source_url"),
                    "nct_id": r.get("nct_id"), "expect": "close",
                    "outcome": {"met": "positive", "missed": "negative"}.get(r.get("outcome")),
                    "quote": r.get("quote")})
    for r in _rows(SET_ASIDE):
        out.append({"source": "set_aside", "ticker": r.get("ticker"), "url": r.get("url"),
                    "nct_id": r.get("nct_id") or None, "expect": "no_close",
                    "outcome": None, "quote": None, "why": r.get("reason")})
    for r in _rows(REVIEW):
        ruling = (r.get("ruling") or "").strip().lower()
        if ruling in ("stands", "reopen"):
            out.append({"source": "review", "ticker": r["ticker"], "url": r.get("source_url"),
                        "nct_id": r.get("study"),
                        "expect": "close" if ruling == "stands" else "no_close",
                        "outcome": {"met": "positive", "missed": "negative"}.get(r.get("closed")),
                        "quote": r.get("sentence")})
    out.extend({"source": "misread", "url": None, "outcome": None, **m} for m in MISREADS)
    return out


def document(conn, case: dict, fetch: bool = False) -> str | None:
    """The text the reader would read: kept in documents (migration 125), a filing body
    on file, or, with ``fetch``, the page itself. The quote alone where nothing else is
    held, so the tie can still be tested."""
    url = case.get("url")
    if url:
        try:
            row = conn.execute("SELECT text FROM documents WHERE url = ? ORDER BY fetched_at"
                               " DESC LIMIT 1", (url,)).fetchone()
            if row:
                return row[0]
        except Exception:                                        # noqa: BLE001
            pass
        row = conn.execute(
            "SELECT s.text FROM filing_sections s JOIN filings f ON f.accession = s.accession"
            " WHERE f.url = ? LIMIT 1", (url,)).fetchone()
        if row:
            return row[0]
        if fetch:
            import press_readouts
            try:
                return press_readouts._get(url)
            except Exception:                                    # noqa: BLE001
                pass
    return case.get("quote")


def score(results: list) -> dict:
    """Precision and recall of the close decision, and the share read right."""
    ran = [r for r in results if r.get("ran")]
    closed = [r for r in ran if r["decision"] == "close"]
    should = [r for r in ran if r["expect"] == "close"]
    right = [r for r in closed if r["expect"] == "close"]
    outcome_known = [r for r in ran if r.get("want_outcome")]
    return {"cases": len(results), "ran": len(ran),
            "close_precision": round(len(right) / len(closed), 3) if closed else None,
            "close_recall": round(len(right) / len(should), 3) if should else None,
            "outcome_right": (round(sum(r["got_outcome"] == r["want_outcome"]
                                        for r in outcome_known) / len(outcome_known), 3)
                              if outcome_known else None),
            "wrong_closes": [f"{r['source']} {r['ticker']} {r.get('nct_id')}"
                             for r in closed if r["expect"] != "close"],
            "held_true_results": [f"{r['ticker']} {r.get('nct_id')}: {r.get('held')}"
                                  for r in should if r["decision"] != "close"]}


def per_study(conn, case: dict, company_id: int, got: dict, text: str, complete,
              ask) -> dict | None:
    """The case read as production reads a release that names several studies of its
    drug: study by study (study_outcomes.py), the case's own study closing only on its
    own sentence with the second read agreeing and the per-study tie passed. None where
    the release names one study or none, or no second reader is given."""
    import catalyst_outcomes
    import study_outcomes
    if ask is None:
        return None
    listed = study_outcomes.studies(conn, company_id, text, got.get("drug") or "",
                                    got.get("phase"))
    if len(listed) < 2:
        return None
    rows = study_outcomes.read(text, listed, complete, ask,
                               f"Drug: {got.get('drug')}\nPhase: {got.get('phase')}\n\n")
    per = {(x.get("nct_id") or x["study"]): x for x in rows}
    mine = per.get(case.get("nct_id"))
    out = {"per_study": [{k: x.get(k) for k in ("study", "outcome", "status", "reason")}
                         for x in rows]}
    if mine is None:
        return {**out, "decision": "hold", "got_outcome": None,
                "held": "the case's study is not among the studies the release names"}
    if mine["status"] in ("not_stated", "restated"):
        return {**out, "decision": "nil", "got_outcome": None}
    if mine["status"] != "stated":
        return {**out, "decision": "hold", "got_outcome": mine.get("outcome"),
                "held": mine.get("reason")}
    held = catalyst_outcomes.study_tie(
        conn, {**got, "company_id": company_id}, mine,
        catalyst_outcomes.stated_alike(per, mine["outcome"]) | {case.get("nct_id")},
        None, None)
    return {**out, "decision": "hold" if held else "close", "held": held,
            "got_outcome": mine["outcome"]}


def run(complete, conn=None, fetch: bool = False, only: list | None = None,
        ask=None) -> dict:
    """Read every case with ``complete`` (llm.complete's signature) and score it. With
    ``ask`` (llm.judge's shape, the second reader) a release that names several studies
    is read study by study, as the resolver now reads it; without, it is held whole."""
    import catalyst_outcomes
    import trial_readouts
    own = conn is None
    conn = conn or db.get_connection()
    results = []
    try:
        for case in only if only is not None else cases():
            text = document(conn, case, fetch)
            company = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                                   (case.get("ticker"),)).fetchone()
            res = {**case, "ran": False, "decision": "no_read", "want_outcome": case.get("outcome")}
            if not text or company is None:
                results.append(res)
                continue
            try:
                got = trial_readouts._classify(
                    text, {"ticker": case["ticker"], "filed_date": "", "accession": case.get("url")},
                    complete)
            except Exception as exc:                             # noqa: BLE001
                results.append({**res, "error": f"{type(exc).__name__}: {exc}"[:200]})
                continue
            res.update(ran=True, got_outcome=(got or {}).get("outcome"))
            if not got:
                res["decision"] = "nil"
                results.append(res)
                continue
            try:
                several = per_study(conn, case, company[0], got, text, complete, ask)
            except Exception as exc:                             # noqa: BLE001
                results.append({**res, "ran": False,
                                "error": f"per study: {type(exc).__name__}: {exc}"[:200]})
                continue
            if several is not None:
                res.update(several)
            else:
                held = catalyst_outcomes.tie_hold(conn, company[0], {**got, "lead": text},
                                                  case.get("nct_id"))
                res.update(decision="hold" if held else "close", held=held)
            results.append(res)
    finally:
        if own:
            conn.close()
    return {"score": score(results), "results": results}


def _cached_only():
    import read_log

    def complete(system, user, max_tokens=1024, prefer=None, thinking_budget=None, schema=None):
        import llm
        keys = read_log.keys(system, user, schema)
        hit = read_log.cached(llm.ANTHROPIC_READER_MODEL, *keys)
        if hit is None:
            raise LookupError("no stored reply for this document")
        return hit
    return complete


def _cached_judge():
    """The second reader's stored replies only, as ``_cached_only`` is the first's."""
    import read_log

    def ask(system, user, schema, model=None):
        import llm
        keys = read_log.keys(system, user, schema)
        hit = read_log.cached(model or llm.SIZER_CHECK_MODEL, *keys)
        if hit is None:
            raise LookupError("no stored second read for this document")
        return hit
    return ask


if __name__ == "__main__":
    import env  # noqa: F401  the model key, from .env
    import llm
    live = "--live" in sys.argv[1:]
    # --whole: the release held whole where it names several studies, as before the
    # per-study read (study_outcomes.py), to set the two side by side.
    second = None if "--whole" in sys.argv[1:] else (
        (lambda s, u, sc: llm.judge(s, u, sc, llm.SIZER_CHECK_MODEL)) if live
        else _cached_judge())
    got = run(llm.complete if live else _cached_only(), fetch="--fetch" in sys.argv[1:],
              ask=second)
    print(json.dumps(got["score"], indent=1))
