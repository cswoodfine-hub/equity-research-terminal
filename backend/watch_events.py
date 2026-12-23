"""Rows for the events no feed carries (data/watch_events.csv), drafted by the weekly task
on the analyst's Mac (deploy/watch_events_task.md) and checked here before they are written.

A conference slot, an FTC outcome, a list an agency owes under a statute: nothing the book
reads announces them. The task finds them and a second reader confirms each; this module
decides whether the row is written, on the rule the analyst set on 2026-12-08 for news:
written at once, marked unreviewed, reviewed after.

The register is only ever added to. A later row for the same company and the same words is
the newer reading of the same event (``watch_dates.latest``): an outcome, a moved date, or
a check that found nothing new. So a wrong row is withdrawn by taking it out (Reverse on
News to value, ``news_value._reverse_register``) and the one before it stands again.

A row reaches the watch list and nothing else: no value, no odds and no catalyst. An FDA
decision or a readout is refused here, because the book has its own registers for those.

    python watch_events.py due               the rows past their review day
    python watch_events.py add <draft.json>  check and write; refused says why
"""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import sys

import company_events
import db
import events
import watch_dates as W

REGISTER = "watch_events.csv"
RULE = "company:watch_event"
KINDS = ("conference", "investor day", "deal", "policy", "management", "event")
MAX_DAYS_AHEAD = 1100
MAX_REVIEW_DAYS = 60
_COLUMNS = ("ticker", "signal", "kind", "date", "width", "end", "firm", "what", "why",
            "match", "source_url", "checked_on", "review_by", "outcome", "happened_on")
_QUOTE_CHARS = 25


def _norm(text) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _day(text) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(text or ""))
    except ValueError:
        return None


def due(today: dt.date | None = None, root: pathlib.Path | None = None) -> list[dict]:
    """The standing rows with no outcome that are past their review day or their date."""
    today = (today or dt.date.today()).isoformat()
    rows = W.latest(company_events.register_rows(REGISTER, root))
    return [r for r in rows if not r.get("outcome")
            and ((r.get("review_by") or "") < today
                 or (r.get("end") or r.get("date") or "9999") < today)]


def problem(draft: dict, tickers: set, today: dt.date, text: str) -> str | None:
    """Why a draft is refused, or None. ``text`` is the source page's own words."""
    ticker = (draft.get("ticker") or "").upper()
    if ticker and ticker not in tickers:
        return f"{ticker} is not a covered company"
    if draft.get("signal") not in W.SIGNALS:
        return f"signal must be one of {', '.join(W.SIGNALS)}"
    if draft.get("kind") not in KINDS:
        return (f"kind must be one of {', '.join(KINDS)}; a readout or an FDA decision has "
                "a register of its own")
    if draft.get("firm") not in W.FIRMNESS:
        return f"firm must be one of {', '.join(W.FIRMNESS)}"
    if not (draft.get("what") or "").strip():
        return "what is empty"
    if "\u2014" in (draft.get("what") or "") + (draft.get("why") or ""):
        return "an em dash in the text"
    if not str(draft.get("source_url") or "").startswith("https://"):
        return "no https source"
    if draft.get("date"):
        when = _day(draft["date"])
        if when is None:
            return "the date is not a day (YYYY-MM-DD); leave it empty where none is stated"
        if (when - today).days > MAX_DAYS_AHEAD:
            return "the date is more than three years out"
        if draft.get("end") and (_day(draft["end"]) or dt.date.min) < when:
            return "the end is before the date"
    if draft.get("outcome"):
        happened = _day(draft.get("happened_on"))
        if happened is None or happened > today:
            return "an outcome needs the day it happened, not after today"
    elif not draft.get("date") and draft.get("firm") != W.STATED:
        return "a row with no date can only be 'stated'"
    review = _day(draft.get("review_by"))
    if not draft.get("outcome") and (
            review is None or not 0 < (review - today).days <= MAX_REVIEW_DAYS):
        return f"review_by must be within {MAX_REVIEW_DAYS} days"
    quote = _norm(draft.get("quote"))
    if len(quote) < _QUOTE_CHARS or quote not in _norm(text):
        return "the quoted sentence is not on the page"
    if (draft.get("second_read") or {}).get("agree") is not True:
        return ("the second reader did not agree: "
                + str((draft.get("second_read") or {}).get("why") or "no reason given"))
    return None


def add(draft: dict, db_path=None, today: dt.date | None = None, get=None,
        root: pathlib.Path | None = None) -> dict:
    """Check one draft and write it. {"status": "written"|"checked"|"refused"|"held", "why"}.

    ``checked`` is a second look that changed nothing: the row's checked day moves on and
    no review is asked for."""
    today = today or dt.date.today()
    if get is None:
        import press_readouts
        get = press_readouts._get
    try:
        text = get(draft.get("source_url")) if draft.get("source_url") else ""
    except Exception as exc:                                        # noqa: BLE001
        return {"status": "refused", "why": f"the source did not answer: {exc}"}
    conn = db.get_connection(db_path)
    try:
        tickers = {r[0] for r in conn.execute("SELECT ticker FROM companies")}
        why = problem(draft, tickers, today, text or "")
        if why:
            return {"status": "refused", "why": why}
        row = {k: str(draft.get(k) or "").strip() for k in _COLUMNS}
        row.update(ticker=row["ticker"].upper(), checked_on=today.isoformat(), reviewed="no")
        before = next((r for r in W.latest(company_events.register_rows(REGISTER, root))
                       if W.same_event(r, row)), None)
        told = ("date", "end", "width", "firm", "outcome", "happened_on")
        same = before is not None and all((before.get(k) or "") == row[k] for k in told)
        if same:
            row["reviewed"] = before.get("reviewed") or ""
        if company_events.already(REGISTER, row, root):
            return {"status": "held", "why": "the register already holds this row"}
        company_events.append(REGISTER, row, root)
        key = f"watch:{row['ticker'] or 'all'}:{_norm(row['what'])[:80]}:{today.isoformat()}"
        kept = {**row, "quote": draft.get("quote")}
        conn.execute(
            "INSERT OR REPLACE INTO company_events (event_key, ticker, kind, register, row_json,"
            " status, reason, url, read_at) VALUES (?, ?, 'watch_event', ?, ?, 'written', ?, ?, ?)",
            (key, row["ticker"] or None, REGISTER, json.dumps(kept),
             "checked again, nothing changed" if same else None, row["source_url"], events.now()))
        if not same:
            said = row["what"] + (f": {row['outcome']}" if row["outcome"] else
                                  f", {row['date']}" if row["date"] else ", no date stated")
            conn.execute(
                "INSERT OR IGNORE INTO input_changes (change_key, event_id, rule_id,"
                " rule_version, ticker, key, status, reason, created_at, decided_at, decided_by)"
                " VALUES (?, ?, ?, 1, ?, ?, 'applied', ?, ?, ?, 'watch task')",
                (f"{key}|{RULE}", key, RULE, row["ticker"] or "ALL", REGISTER,
                 f"What to watch: {said}. {draft.get('quote')}", events.now(), events.now()))
        conn.commit()
    finally:
        conn.close()
    return {"status": "checked" if same else "written", "row": row}


def main(argv: list) -> int:
    if argv[:1] == ["due"]:
        print(json.dumps(due(), indent=1))
        return 0
    if argv[:1] == ["add"] and len(argv) == 2:
        drafts = json.loads(pathlib.Path(argv[1]).read_text(encoding="utf-8"))
        for draft in drafts if isinstance(drafts, list) else [drafts]:
            got = add(draft)
            print(f"{got['status']}: {draft.get('ticker') or 'all'} {draft.get('what')}"
                  + (f" ({got['why']})" if got.get("why") else ""))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
