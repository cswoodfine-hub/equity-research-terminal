"""Offerings, acquisitions and licences read and written to the registers automatically.

Decided by the analyst on 2026-12-08: company events write without waiting for a person,
as asset events do, a person reviewing after (docs/plans/2026-12-08-news-to-valuation.md,
section 3). The registers are the ones the book already reads, kept until now by hand:

- an offering that closes after the newest balance sheet: ``issued_after_balance_sheet.csv``;
- a covered company agreeing to buy another: ``pending_acquisitions.csv``;
- a covered company agreeing to be bought for cash: ``pending_takeovers.csv``;
- a licence a covered company pays milestones on: ``deal_payments.csv``.

The reader model reads the filing or release in a fixed schema. Every figure it returns
must be in the document, word for word, or the row is not written. A second, different
model must agree that the row says what the filing says. Then the row is appended with
the filing's own sentence as its quote and ``automatic`` in its note, recorded in
``input_changes`` and placed on the review list. A row that fails a check is held there
with the reason, for a person to write or dismiss. Out-licensing (the company receives
money) writes nothing: the cash arrives with the next balance sheet.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import pathlib
import re
import sqlite3

import db
import events

ROOT = pathlib.Path(__file__).resolve().parent.parent / "data"
LOOKBACK_DAYS = 21
MAX_PER_RUN = 20
WORDS = re.compile(
    r"\boffering\b|\bprivate placement\b|\bunregistered sales\b|\bmaterial definitive agreement\b"
    r"|\bto acquire\b|\bacquisition of\b|\bmerger\b|\btender offer\b|\bdefinitive agreement\b"
    r"|\blicen[cs]e\b|\bcollaboration\b|\bpriced\b|\bpricing of\b", re.I)
KINDS = ("offering", "acquisition", "takeover", "licence", "none")

SYSTEM = """You read a company's SEC filing or press release and extract a financing or \
deal event of the covered company named in the prompt. Return JSON only, in the schema.
kind: offering (the company sold shares, pre-funded warrants, convertible or other notes \
for cash), acquisition (the covered company agreed to buy another company or its assets), \
takeover (another company agreed to buy the covered company), licence (the covered company \
licensed in a product and owes upfront or milestone payments), none (anything else, \
including the covered company receiving licence money, an offering only proposed and not \
priced, or a deal still rumoured).
Copy every figure exactly as the text writes it, in the *_text fields, and give the number \
in the numeric field. Where the text does not state it, use null for a number and an empty \
string for words. Never compute a figure \
the text does not state, except common_shares, which is the common shares sold plus the \
shares under pre-funded warrants when both are stated.
For an acquisition, upfront_usd is what is paid at closing (cash and stock together, as \
the text states it) and contingent_usd the most that milestone payments or contingent \
value rights can add, each only where the text states an amount, with its words in \
upfront_text and contingent_text.
quote is one sentence copied verbatim from the text that states the event."""

# Words are plain strings, empty where the text states nothing (_reply turns that back
# into None): the Messages API refuses a schema with too many nullable fields, and the
# deal terms added on 2026-12-10 made it 20, which failed every call. Twelve is accepted.
SCHEMA = {"type": "object", "properties": {
    "kind": {"type": "string", "enum": list(KINDS)},
    "counterparty": {"type": "string"},
    "security": {"type": "string"},
    "gross_proceeds_usd": {"type": ["number", "null"]}, "gross_proceeds_text": {"type": "string"},
    "common_shares": {"type": ["number", "null"]}, "common_shares_text": {"type": "string"},
    "closing_date": {"type": "string"},
    "closed": {"type": "boolean"},
    "cash_per_share": {"type": ["number", "null"]}, "cash_per_share_text": {"type": "string"},
    "cvr_max_per_share": {"type": ["number", "null"]},
    "total_value_text": {"type": "string"},
    "expected_close": {"type": "string"},
    "milestones_musd": {"type": ["number", "null"]}, "milestones_text": {"type": "string"},
    "product": {"type": "string"},
    "upfront_usd": {"type": ["number", "null"]}, "upfront_text": {"type": "string"},
    "contingent_usd": {"type": ["number", "null"]}, "contingent_text": {"type": "string"},
    "quote": {"type": "string"}},
    "required": ["kind", "counterparty", "security", "gross_proceeds_usd", "gross_proceeds_text",
                 "common_shares", "common_shares_text", "closing_date", "closed",
                 "cash_per_share", "cash_per_share_text", "cvr_max_per_share",
                 "total_value_text", "expected_close", "milestones_musd", "milestones_text",
                 "product", "upfront_usd", "upfront_text", "contingent_usd",
                 "contingent_text", "quote"],
    "additionalProperties": False}

CHECK = """You check a row about to be written to an equity research register against the \
filing it was read from. Agree only if every figure and name in the row is what the \
filing states for this event. Return JSON in the schema."""
CHECK_SCHEMA = {"type": "object", "properties": {"agree": {"type": "boolean"},
                                                 "why": {"type": "string"}},
                "required": ["agree", "why"], "additionalProperties": False}


def _reply(text: str) -> dict:
    """The model's JSON with an empty string read as not stated, as the parser expects."""
    return {k: (None if isinstance(v, str) and not v.strip() else v)
            for k, v in json.loads(text).items()}


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "").lower()).strip()


def _in(text: str | None, doc: str) -> bool:
    return bool(text) and _norm(text) in _norm(doc)


_NOT_COMMON = re.compile(r"warrant|convert|preferred|note|unit|right", re.I)


def _is_common_stock(security: str | None) -> bool:
    """Whether an issue is plain common or ordinary shares (depositary shares included),
    with nothing in its name that makes it something to be converted or exercised."""
    text = security or ""
    return bool(re.search(r"common|ordinary|depositary|\bADS", text, re.I)
                and not _NOT_COMMON.search(text))


def build(ticker: str, reply: dict, document: str, source: str, day: str) -> tuple:
    """(register, row, None) or (register, row, why held) or (None, None, why nil)."""
    kind = reply.get("kind")
    if kind not in KINDS or kind == "none":
        return None, None, "no financing or deal event of the company"
    if not _in(reply.get("quote"), document):
        return None, None, "the quoted sentence is not in the document"
    note = f"written automatically on {day} from {source} (company_events.py); on the review list"
    if kind == "offering":
        row = {"ticker": ticker, "security": reply.get("security") or "common stock",
               "closed": reply.get("closing_date") or "",
               "proceeds_usd": reply.get("gross_proceeds_usd"),
               "common_shares": reply.get("common_shares"), "in_count_from": "",
               "source": source, "quote": reply.get("quote"), "note": note}
        # Common stock is in the filer's share count from the day it is issued, so the
        # register stops adding it once a count ends on or after the closing. Left
        # blank, as every row written here was until 2026-12-27, the shares would be
        # added for ever and counted twice from the first such count (audit BS-8).
        # Anything else (a convertible, a warrant) stays blank for a person to date:
        # whether a filer counts it before it converts is for its own filing to say.
        if _is_common_stock(row["security"]):
            row["in_count_from"] = row["closed"]
        if not _in(reply.get("gross_proceeds_text"), document):
            return "issued_after_balance_sheet.csv", row, "the proceeds are not stated in the document"
        if not row["closed"] or not re.match(r"^\d{4}-\d{2}-\d{2}$", str(row["closed"])):
            return "issued_after_balance_sheet.csv", row, "no closing date is stated"
        if row["common_shares"] and not _in(reply.get("common_shares_text"), document):
            return "issued_after_balance_sheet.csv", row, "the share count is not stated in the document"
        return "issued_after_balance_sheet.csv", row, None
    if kind == "takeover":
        row = {"target": ticker, "acquirer": reply.get("counterparty"), "announced": day,
               "cash_per_share": reply.get("cash_per_share"),
               "cvr_max_per_share": reply.get("cvr_max_per_share") or "",
               "currency": "USD", "terms": reply.get("total_value_text") or reply.get("cash_per_share_text"),
               "accession": source, "expected_close": reply.get("expected_close") or ""}
        if not _in(reply.get("cash_per_share_text"), document):
            return "pending_takeovers.csv", row, "the price a share is not stated in the document"
        return "pending_takeovers.csv", row, None
    if kind == "acquisition":
        row = {"acquirer": ticker, "asset": reply.get("product") or "", "target": reply.get("counterparty"),
               "announced": day, "terms": reply.get("total_value_text") or reply.get("cash_per_share_text") or "",
               "basis": f"{source}: {reply.get('quote')} ({note})", "target_cik": ""}
        if not (row["terms"] and _in(row["terms"], document)):
            return "pending_acquisitions.csv", row, "the price is not stated in the document"
        # A whole company bought names no one product. Written with the asset empty, the
        # row was skipped by every reader of the register (pending_acquisitions.rows keeps
        # only rows with an asset), so the deal reached neither the value nor the acquired
        # models' list: AstraZeneca's Rhythm, 2026-12-15. The register is one row a drug,
        # and which of the target's drugs it buys is for a person to enter.
        if not row["asset"].strip():
            return ("pending_acquisitions.csv", row,
                    "no drug is named: the register holds one row a drug bought, which a person enters")
        return "pending_acquisitions.csv", row, None
    row = {"ticker": ticker, "target": reply.get("counterparty"), "kind": "licence",
           "amount_musd": reply.get("milestones_musd"), "amount_text": reply.get("milestones_text"),
           "trigger": "milestones", "deadline": "", "asset_id": "", "event": "unstated", "phase": "",
           "region": "", "sales_musd": "", "source": source, "quote": reply.get("quote"), "note": note}
    if not _in(reply.get("milestones_text"), document):
        return "deal_payments.csv", row, "the milestones are not stated in the document"
    return "deal_payments.csv", row, None


LEDGER = "acquisitions.csv"


def ledger_row(ticker: str, reply: dict, document: str, source: str, day: str) -> dict | None:
    """The acquisition's row for the price ledger (acquisitions.py), or None where the text
    states no amount paid at closing.

    The deal reached the deals table and the price ledger only at the next full refresh,
    from a headline, so for a day an agreed acquisition the watch had read was a register
    row with no price beside it (Bristol Myers Squibb and Halia, 2026-12-10). The price
    comes from the same release and the same second read as the register row."""
    upfront = reply.get("upfront_usd")
    if not upfront or not _in(reply.get("upfront_text"), document):
        return None
    contingent = reply.get("contingent_usd")
    if contingent and not _in(reply.get("contingent_text"), document):
        contingent = None
    musd = lambda v: round(float(v) / 1e6, 3) if v else ""         # noqa: E731
    return {"ticker": ticker, "target": reply.get("counterparty") or "",
            "asset": reply.get("product") or "", "event_date": day, "status": "agreed",
            "accounting": "", "upfront_musd": musd(upfront), "contingent_musd": musd(contingent),
            "total_musd": musd(float(upfront) + float(contingent)) if contingent else "",
            "announced_value": reply.get("total_value_text") or reply.get("upfront_text") or "",
            "phase": "", "sponsor_names": reply.get("counterparty") or "", "source": source,
            "quote": reply.get("quote") or "",
            "note": f"written automatically on {day} from {source} (company_events.py); on the review list",
            "purchase": ""}


def append(register: str, row: dict, root: pathlib.Path | None = None) -> None:
    path = (root or ROOT) / register
    with path.open(newline="", encoding="utf-8") as handle:
        header = next(csv.reader(line for line in handle if not line.startswith("#")))
    with path.open("a", newline="", encoding="utf-8") as handle:
        csv.DictWriter(handle, fieldnames=header, lineterminator="\n").writerow(
            {k: ("" if row.get(k) is None else row.get(k)) for k in header})


def register_rows(register: str, root: pathlib.Path | None = None) -> list:
    """The register's rows as dicts, comment lines skipped. A missing file is empty."""
    path = (root or ROOT) / register
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))


def already(register: str, row: dict, root: pathlib.Path | None = None) -> str | None:
    """Why the register already holds this event, or None. On 2026-12-08 the first live
    pass wrote Sanofi's purchase of Insmed a second time, beside the row the analyst had
    entered with the asset and the target's CIK: the reader never looked."""
    import acquisitions
    have = register_rows(register, root)

    def same(a, b):
        return bool(a and b) and acquisitions.same_target(str(a), str(b))

    for r in have:
        if register == "pending_acquisitions.csv" and (
                (r.get("acquirer") or "").upper() == (row.get("acquirer") or "").upper()
                and same(r.get("target"), row.get("target"))):
            return f"the register already holds this deal (announced {r.get('announced')})"
        if register == "pending_takeovers.csv" and (
                (r.get("target") or "").upper() == (row.get("target") or "").upper()):
            return f"the register already holds this takeover (announced {r.get('announced')})"
        if register == "issued_after_balance_sheet.csv" and (
                (r.get("ticker") or "").upper() == (row.get("ticker") or "").upper()
                and (r.get("closed") or "") == str(row.get("closed") or "")):
            return f"the register already holds an issue closing {r.get('closed')}"
        if register == LEDGER and (
                (r.get("ticker") or "").upper() == (row.get("ticker") or "").upper()
                and same(r.get("target"), row.get("target"))
                and (r.get("status") or "").lower() not in acquisitions.REMOVED):
            return f"the ledger already holds this deal ({r.get('status')}, {r.get('event_date')})"
        if register == "deal_payments.csv" and (
                (r.get("ticker") or "").upper() == (row.get("ticker") or "").upper()
                and same(r.get("target"), row.get("target"))
                and (r.get("amount_text") or "") == (row.get("amount_text") or "")):
            return "the register already holds this deal's payments"
        if register == "watch_events.csv" and all(
                (r.get(k) or "") == (row.get(k) or "")
                for k in ("ticker", "what", "date", "outcome", "checked_on")):
            return "the register already holds this row"
    return None


def candidates(conn, since: str) -> list:
    return [dict(r) for r in conn.execute(
        """SELECT n.id, n.company_id, n.source, n.title, n.url, n.published_at, c.ticker, c.name
             FROM news n JOIN companies c ON c.id = n.company_id
            WHERE n.published_at >= ? AND n.url IS NOT NULL
              AND n.source IN ('edgar_8k', 'press_ir', 'press_page')
            ORDER BY n.published_at""", (since,)) if WORDS.search(r["title"] or "")]


def extract(db_path=None, today=None, complete=None, ask=None, text_of=None,
            root: pathlib.Path | None = None, limit: int = MAX_PER_RUN) -> dict:
    import os

    import llm
    import regulatory_events
    import one_writer
    today = today or dt.date.today()
    complete = complete or llm.complete
    ask = ask or (lambda system, user, schema, model=None: llm.judge(system, user, schema,
                                                                     model or llm.SIZER_CHECK_MODEL))
    since = (today - dt.timedelta(days=LOOKBACK_DAYS)).isoformat()
    conn = db.get_connection(db_path)
    try:
        # One writer, as for the sizer: the scheduled run writes a register row only as
        # the 12 hour backstop for news the Mac has not read (one_writer.py).
        todo = [r for r in candidates(conn, since)
                if one_writer.may_decide(r["published_at"]) and not conn.execute(
            "SELECT 1 FROM company_events WHERE event_key = ?",
            (events.event_id(url=r["url"]),)).fetchone()][:limit]
    finally:
        conn.close()
    got = {"read": 0, "written": 0, "held": 0, "lines": [], "errors": []}
    for row in todo:
        key = events.event_id(url=row["url"])
        conn = db.get_connection(db_path)
        try:
            try:
                document = (text_of or (lambda r: regulatory_events._text(conn, r)))(row)
                reply = _reply(complete(
                    SYSTEM, f"Covered company: {row['name']} ({row['ticker']})\n"
                    f"Headline: {row['title']}\n\nText:\n{document}", 1200, schema=SCHEMA))
            except Exception as exc:                                 # noqa: BLE001
                got["errors"].append(f"{row['ticker']}: {type(exc).__name__}: {exc}"[:200])
                continue
            source = row["url"]
            register, out, why = build(row["ticker"], reply, document or "", source,
                                       str(row["published_at"])[:10])
            status = "nil" if register is None else ("held" if why else "written")
            if register is not None:
                held_by = already(register, out, root)
                if held_by:
                    status, why = "nil", held_by
            ledger = None
            if register == "pending_acquisitions.csv" and status == "written":
                ledger = ledger_row(row["ticker"], reply, document or "", source,
                                    str(row["published_at"])[:10])
                if ledger and already(LEDGER, ledger, root):
                    ledger = None
            if status == "written":
                checked = {"register_row": out, "price_ledger_row": ledger} if ledger else out
                agree = json.loads(ask(CHECK, f"FILING:\n{document[:30000]}\n\nROW:\n"
                                       f"{json.dumps(checked)}", CHECK_SCHEMA, None))
                if not agree.get("agree"):
                    status, why = "held", f"the second read disagreed: {agree.get('why')}"
            if status == "written":
                append(register, out, root)
                got["written"] += 1
                got["lines"].append(f"{row['ticker']}: {reply.get('kind')} written to {register}")
                if ledger:
                    # The price beside the register row, and the deals table the same hour.
                    import acquisitions
                    append(LEDGER, ledger, root)
                    conn.execute(
                        "INSERT OR IGNORE INTO company_events (event_key, ticker, kind, register,"
                        " row_json, status, reason, url, read_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (f"{key}|ledger", row["ticker"], "acquisition", LEDGER, json.dumps(ledger),
                         "written", None, row["url"], events.now()))
                    acquisitions.load(conn, (root / LEDGER) if root else None)
                    got["lines"].append(f"{row['ticker']}: price written to {LEDGER}")
            elif status == "held":
                got["held"] += 1
            conn.execute(
                "INSERT OR IGNORE INTO company_events (event_key, ticker, kind, register, row_json,"
                " status, reason, url, read_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (key, row["ticker"], reply.get("kind") or "none", register,
                 json.dumps(out) if out else None, status, why, row["url"], events.now()))
            if status in ("written", "held"):
                conn.execute(
                    """INSERT OR IGNORE INTO input_changes (change_key, event_id, rule_id,
                           rule_version, ticker, key, status, reason, created_at, decided_at,
                           decided_by) VALUES (?, ?, ?, '2026-12-08', ?, ?, ?, ?, ?, ?,
                           'company_events')""",
                    (f"{key}|company:{reply.get('kind')}|{row['ticker']}|{register}", key,
                     f"company:{reply.get('kind')}", row["ticker"], register,
                     "applied" if status == "written" else "held",
                     (why or json.dumps(out))[:900], events.now(), events.now()))
                if status == "written":
                    events.mark_applied(conn, key)
            events.mark_read(conn, key)
            conn.commit()
            got["read"] += 1
        except sqlite3.Error as exc:
            got["errors"].append(f"{row['ticker']}: {exc}"[:200])
        finally:
            conn.close()
    return got
