"""What the company page's charts and tables take straight from the book: the dated events
laid over a price, the sector's closes, and a product's quarters where no full year is held.

``events`` is what happened and when, each with the sentence or the figures behind it and
the page they came from where the book holds one:

- ``approval``: a product's first FDA approval, then each later approval or widened label a
  company release states (``regulatory_events``).
- ``refused``: a complete response letter the company announced.
- ``readout``: a Phase 2 or Phase 3 result the readers signed, met or missed.
- ``deal``: an acquisition on the ledger, on the day the row carries.
- ``results``: a quarter's results, from the 8-K that reports them.
- ``loe``: a product's loss of exclusivity, once it is past.

Nothing here is ahead of today, nothing is estimated and nothing is valued. An event with
no drug named is left out rather than drawn as an unnamed dot.

``closes`` is a benchmark's closing price, never its adjusted close: it is drawn against a
share price, which carries no dividends either.
"""

from __future__ import annotations

import datetime as dt
import re

import acquisitions
import db
import loe as loe_module

SECTOR = "XLV"
# A company restates the same letter or approval in a later filing, and the FDA's own list
# names it again a day or a week on. Inside this many days it is the one event.
SAME_EVENT_DAYS = 45
# A quarter's 8-K and the results calendar can sit a day or two apart.
SAME_RESULTS_DAYS = 6
_DEALS = {"completed": "Completed", "agreed": "Agreed, not closed",
          "announced": "Announced, not closed"}


def _day(value):
    try:
        return dt.date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def drug_name(name) -> str:
    """A drug as the chart names it: no trade mark sign, no generic in brackets, and a
    register's capitals brought down ("ZEPBOUND" is Zepbound, "RYZ101" stays). Of two names
    for one drug ("Gazyva/Gazyvaro") the first is used."""
    text = re.sub(r"\s*\([^)]*\)", "", re.sub("[®™℠]", "", str(name or "")))
    text = re.sub(r"\s+", " ", text.split("/")[0]).strip()
    if text.isupper() and text.replace(" ", "").isalpha() and len(text) > 4:
        text = text.title()
    return text[:1].upper() + text[1:]


def _stem(name) -> str:
    return re.sub(r"[^a-z0-9]", "", drug_name(name).lower())


def _sentence(text, most: int = 240) -> str:
    """One quote, tidied and cut at a word: a tooltip is read at a glance."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    text = text[:1].upper() + text[1:]
    if len(text) <= most:
        return text
    return text[:most].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def _money(usd) -> str:
    """"$2.5bn" or "$725mm", from dollars."""
    if usd >= 1e9:
        return f"${usd / 1e9:,.1f}bn"
    return f"${usd / 1e6:,.0f}mm"


def _deals(ticker: str, rows=None) -> list[dict]:
    out = []
    for row in acquisitions.rows() if rows is None else rows:
        status = _DEALS.get(row["status"].lower())
        if row["ticker"].upper() != ticker or not status or not _day(row["event_date"]):
            continue
        name = re.sub(r",?\s+(Inc|Ltd|Limited|Corp|Corporation|AG|plc|LLC|N\.V|S\.A|B\.V)\.?$", "",
                      row["target"]).strip()
        total, upfront = (acquisitions._musd(row[k]) for k in ("total_musd", "upfront_musd"))
        words = f"{status}."
        if upfront:
            words += f" {_money(upfront)} upfront"
            words += f", up to {_money(total)} in all." if total and total > upfront else "."
        elif total:
            words += f" Up to {_money(total)}."
        out.append({"date": row["event_date"][:10], "kind": "deal",
                    "label": f"{name}, {_money(total or upfront)}" if total or upfront else name,
                    "text": words,
                    "url": row["source"] if row["source"].startswith("https://") else None})
    return out


def _results(conn, company_id: int) -> list[dict]:
    out = []
    for r in conn.execute(
            """SELECT quarter_end, reported_on, eps, consensus_eps FROM earnings_surprises
                WHERE company_id = ? AND reported_on IS NOT NULL""", (company_id,)):
        month = str(r["quarter_end"] or "")[5:7]
        quarter = {"03": "Q1 ", "06": "Q2 ", "09": "Q3 ", "12": "Q4 "}.get(month, "")
        text = "Quarterly results."
        if r["eps"] is not None and r["consensus_eps"] is not None:
            text = (f"Earnings a share of {r['eps']:,.2f} against {r['consensus_eps']:,.2f} "
                    "expected, as the street counts it.")
        out.append({"date": r["reported_on"][:10], "kind": "results",
                    "label": f"{quarter}results" if quarter else "Results",
                    "text": text, "url": None})
    for r in conn.execute(
            """SELECT filed_date, url FROM filings
                WHERE company_id = ? AND form_type = '8-K'
                  AND title LIKE 'Results of operations%'""", (company_id,)):
        day = _day(r["filed_date"])
        if day is None:
            continue
        near = next((e for e in out
                     if abs((_day(e["date"]) - day).days) <= SAME_RESULTS_DAYS), None)
        if near:
            near["url"] = near["url"] or r["url"]
        else:
            out.append({"date": day.isoformat(), "kind": "results", "label": "Results",
                        "text": "Results of operations, as filed on an 8-K.", "url": r["url"]})
    return out


def _decisions(conn, company_id: int) -> list[dict]:
    """First approvals from the FDA's register, then each decision after it. Where a company
    release and the register both carry a decision the release is kept: it says what for."""
    out, seen = [], []

    def new(kind, stem, day) -> bool:
        if any(k == kind and s == stem and abs((d - day).days) <= SAME_EVENT_DAYS
               for k, s, d in seen):
            return False
        seen.append((kind, stem, day))
        return True

    for r in conn.execute(
            """SELECT a.brand_name AS brand, MIN(ap.approval_date) AS day
                 FROM approvals ap JOIN assets a ON a.id = ap.asset_id
                WHERE a.owner_company_id = ? AND ap.region = 'US'
                  AND ap.approval_date IS NOT NULL AND COALESCE(a.brand_name, '') <> ''
                GROUP BY a.id""", (company_id,)):
        day, name = _day(r["day"]), drug_name(r["brand"])
        if day and new("approval", _stem(name), day):
            out.append({"date": day.isoformat(), "kind": "approval", "label": f"{name} approved",
                        "text": f"The FDA first approved {name}.", "url": None})
    first = {stem for _, stem, _ in seen}
    labels = {"approval": "{} approved", "label_expansion": "{} label widened",
              "eu_approval": "{} approved in Europe", "crl": "{} turned down"}
    for r in conn.execute(
            """SELECT kind, drug, indication, event_date, decision_date, quote, url
                 FROM regulatory_events
                WHERE company_id = ? AND kind IN ('approval', 'label_expansion', 'eu_approval', 'crl')
                  AND COALESCE(drug, '') <> ''
                ORDER BY source <> 'company', event_date""", (company_id,)):
        label = labels[r["kind"]]
        if r["kind"] == "approval" and _stem(r["drug"]) in first:
            label = "{}, new approval"
        same = "approval" if r["kind"] == "label_expansion" else r["kind"]
        said, made = _day(r["event_date"]), _day(r["decision_date"])
        # A decision is made on or before the day it is announced; a later "decision date" is
        # the date of another decision the same release mentions.
        day = made if made and said and made <= said else said
        name = drug_name(r["drug"])
        # The register's bare row ("BLA761479") names no drug.
        if not day or re.fullmatch(r"(NDA|BLA|ANDA)\d+", name, re.I):
            continue
        if new(same, _stem(name), day):
            text = _sentence(r["quote"]) or (
                f"For {_sentence(r['indication'], 160)}." if r["indication"] else label.format(name) + ".")
            out.append({"date": day.isoformat(), "kind": "refused" if r["kind"] == "crl" else "approval",
                        "label": label.format(name),
                        "text": text, "url": r["url"]})
    return out


def _readouts(conn, company_id: int) -> list[dict]:
    out, seen = [], set()
    for r in conn.execute(
            """SELECT drug, phase, outcome, event_date, quote, source_url FROM trial_readouts
                WHERE company_id = ? AND outcome IN ('positive', 'negative')
                  AND COALESCE(drug, '') <> '' ORDER BY event_date""", (company_id,)):
        day, name = _day(r["event_date"]), drug_name(r["drug"])
        key = (day, _stem(name), r["outcome"])
        if not day or key in seen:
            continue
        seen.add(key)
        phase = f" Phase {r['phase']:g}" if isinstance(r["phase"], (int, float)) else ""
        met = r["outcome"] == "positive"
        out.append({"date": day.isoformat(), "kind": "readout",
                    "label": f"{name}{phase} {'met' if met else 'missed'}",
                    "text": _sentence(r["quote"]), "url": r["source_url"]})
    return out


def _expired(conn, company_id: int) -> list[dict]:
    names = {r["id"]: drug_name(r["brand_name"]) for r in conn.execute(
        """SELECT id, brand_name FROM assets
            WHERE owner_company_id = ? AND is_marketed = 1
              AND COALESCE(brand_name, '') <> ''""", (company_id,))}
    held = loe_module.for_assets(conn, list(names), exclude_orphan=True)
    return [{"date": got["date"][:10], "kind": "loe", "label": f"{names[aid]} exclusivity ends",
             "text": f"{names[aid]} lost exclusivity: {got.get('basis') or 'basis not stated'}.",
             "url": None}
            for aid, got in held.items() if got.get("past") and _day(got.get("date"))]


def events(db_path=None, ticker: str = "", today=None) -> dict | None:
    """{"ticker", "events": [{date, kind, label, text, url}]}, oldest first and none later
    than today, or None for a ticker the book does not hold."""
    ticker, today = ticker.upper(), (today or dt.date.today()).isoformat()
    conn = db.get_connection(db_path)
    try:
        company = conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()
        if company is None:
            return None
        cid = company["id"]
        found = (_decisions(conn, cid) + _readouts(conn, cid) + _expired(conn, cid)
                 + _results(conn, cid) + _deals(ticker))
    finally:
        conn.close()
    return {"ticker": ticker, "events": sorted(
        (e for e in found if e["date"] <= today), key=lambda e: (e["date"], e["kind"], e["label"]))}


def closes(db_path=None, symbol: str = SECTOR) -> dict | None:
    """{"symbol", "basis", "points": [[day, close]]}, or None for a symbol not on file."""
    conn = db.get_connection(db_path)
    try:
        points = [[r["as_of"][:10], r["close"]] for r in conn.execute(
            "SELECT as_of, close FROM benchmark_prices WHERE symbol = ? AND close IS NOT NULL"
            " ORDER BY as_of", (symbol,))]
    finally:
        conn.close()
    return {"symbol": symbol, "basis": "closing price, dividends left out",
            "points": points} if points else None


def sales_to_date(db_path=None, ticker: str = "") -> dict | None:
    """The newest year's quarters added up for each product the book holds no full year for:
    {"ticker", "products": {asset id: {year, quarters, value, unit}}}, in the unit reported.

    A product on sale for part of a year, or whose company names it only by the quarter, has
    sales on file that no annual list shows. The quarters are named, never filled: two of
    them are two quarters, not a year."""
    conn = db.get_connection(db_path)
    try:
        company = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                               (ticker.upper(),)).fetchone()
        if company is None:
            return None
        rows = conn.execute(
            """SELECT r.asset_id, r.fiscal_year, r.period, r.value, r.unit
                 FROM asset_revenue r JOIN assets a ON a.id = r.asset_id
                WHERE a.owner_company_id = ? AND r.period IN ('Q1', 'Q2', 'Q3', 'Q4')
                  AND r.value IS NOT NULL
                  AND NOT EXISTS (SELECT 1 FROM asset_revenue f WHERE f.asset_id = r.asset_id
                                   AND f.period = 'FY' AND f.fiscal_year >= r.fiscal_year - 1)
                ORDER BY r.asset_id, r.fiscal_year DESC, r.period""", (company["id"],)).fetchall()
    finally:
        conn.close()
    out: dict = {}
    for r in rows:
        held = out.setdefault(str(r["asset_id"]), {
            "year": r["fiscal_year"], "quarters": [], "value": 0.0, "unit": r["unit"]})
        # An older year, a second row for a quarter and another currency are not added in.
        if (r["fiscal_year"], r["unit"]) != (held["year"], held["unit"]) \
                or r["period"] in held["quarters"]:
            continue
        held["quarters"].append(r["period"])
        held["value"] += r["value"]
    return {"ticker": ticker.upper(), "products": out}
