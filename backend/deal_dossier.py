"""Everything the book holds on a company's acquisitions, one record a deal.

A deal was spread across five places: the ledger's terms (acquisitions.py), the tranches
of its contingent part (deal_payments.py), whether it has closed (pending_acquisitions.py),
the target's assets as the fetchers attached them to the acquirer, and whether any of
them carries a forecast. Key insights reads this to list a company's deals and to open
one, and it is the read a book-wide queue of unfinished deals would be built on.

It reads and joins. It values nothing: a figure here is the ledger's, a tranche's or the
warmed forecast's, and where the book has no figure the record says which part is
missing, since that is what tells an analyst where the deal has stopped.
"""

from __future__ import annotations

import re

import acquisitions
import db
import deal_payments
import pending_acquisitions

# Statuses the ledger gives a row that is a deal. The others (not an acquisition, a
# misread) are corrections to the deals table and are not deals.
STATUSES = ("announced", "agreed", "completed")
_SUFFIX = re.compile(r"\b(inc|corp|corporation|ltd|limited|llc|gmbh|plc|s\.?a|ag|n\.?v|b\.?v|"
                     r"pharmaceuticals?|therapeutics|biosciences?|medicines|technologies|"
                     r"pharma|bio|company|co|opco|holdings?)\b\.?", re.I)
_SQUASH = "replace(replace(lower(coalesce({col}, '')), ' ', ''), '-', '')"


def _float(text) -> float | None:
    try:
        return float(text) if text not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _core(name: str) -> str:
    """A company's name down to the word that is its own: 'Avidity Biosciences, Inc.'
    is 'avidity', which is how the registry's sponsor field is searched."""
    first = _SUFFIX.split(name or "")[0]
    return re.sub(r"[^a-z0-9]", "", first.lower())


def _tokens(asset_text: str) -> list[str]:
    """The names a ledger's asset column gives: 'migalastat (GALAFOLD); cipaglucosidase
    alfa' is three. Four letters or more, so a dose or a stray code is not a name."""
    out = []
    for part in re.split(r"[;|,/()]", asset_text or ""):
        squashed = re.sub(r"[\s\-]", "", part.strip().lower())
        if len(squashed) >= 4 and squashed not in out:
            out.append(squashed)
    return out


def _assets(conn, company_id: int, target: str, asset_text: str) -> list[dict]:
    """The acquirer's assets that came with this deal: the ones a study of the target's
    brought in, and the ones the ledger names. Each says whether it carries a forecast."""
    ids: list[int] = []
    core = _core(target)
    if len(core) >= 4:
        for r in conn.execute(
                f"""SELECT DISTINCT a.id FROM trials t JOIN assets a ON a.id = t.asset_id
                     WHERE a.owner_company_id = ?
                       AND {_SQUASH.format(col='t.lead_sponsor')} LIKE ?""",
                (company_id, f"%{core}%")):
            ids.append(r["id"])
    for token in _tokens(asset_text):
        like = f"%{token}%"
        for r in conn.execute(
                f"""SELECT a.id FROM assets a WHERE a.owner_company_id = ?
                      AND ({_SQUASH.format(col='a.generic_name')} LIKE ?
                           OR {_SQUASH.format(col='a.brand_name')} LIKE ?
                           OR {_SQUASH.format(col='a.internal_code')} LIKE ?
                           OR a.id IN (SELECT asset_id FROM asset_aliases
                                        WHERE {_SQUASH.format(col='internal_code')} LIKE ?))""",
                (company_id, like, like, like, like)):
            ids.append(r["id"])
    out = []
    for asset_id in dict.fromkeys(ids):
        a = conn.execute(
            "SELECT id, generic_name, brand_name, is_marketed FROM assets WHERE id = ?",
            (asset_id,)).fetchone()
        phases = [r["phase"] for r in conn.execute(
            "SELECT DISTINCT phase FROM asset_indications WHERE asset_id = ? AND phase"
            " IS NOT NULL", (asset_id,))]
        nxt = conn.execute(
            """SELECT expected_date, title FROM catalysts WHERE asset_id = ?
                  AND COALESCE(status, 'pending') = 'pending' AND expected_date IS NOT NULL
                ORDER BY expected_date LIMIT 1""", (asset_id,)).fetchone()
        rows = conn.execute("SELECT COUNT(*) FROM assumptions WHERE asset_id = ?",
                            (asset_id,)).fetchone()[0]
        out.append({"asset_id": asset_id,
                    "name": a["brand_name"] or a["generic_name"],
                    "marketed": bool(a["is_marketed"]),
                    "phases": sorted(phases), "modelled": rows > 0,
                    "next": dict(nxt) if nxt else None})
    return out


def _held(ticker: str) -> dict | None:
    """The company's forecast where the API has it warm, else None. A deal page is
    opened often and a company's forecast is slow to build cold, so the page reads what
    is there and says when it is not."""
    try:
        import response_cache
        return response_cache.cached_json(f"/companies/{ticker}/forecast-verdict")
    except Exception:
        return None


def _netting(held: dict | None) -> tuple:
    """(the balance sheet date the company sum stands on, {target: the row the sum took
    off net cash for it}), from the warm forecast. (None, {}) when it is cold."""
    sotp = (held or {}).get("sotp") or {}
    return (sotp.get("balance_sheet_as_of"),
            {r.get("target"): r for r in sotp.get("paid_after_rows") or []})


def _owed(held: dict | None) -> dict:
    """{(target, trigger): how the company sum stands each tranche} from the warm
    forecast's owed rows (deal_owed.py), or {} when it is cold."""
    sotp = (held or {}).get("sotp") or {}
    return {(r.get("target"), r.get("trigger")): r for r in sotp.get("owed_rows") or []}


def _with_deal(held: dict | None, target: str, status: str) -> dict | None:
    """For a deal agreed and not completed, the company's value per share as the book
    states it (the deal at its price on both sides, so the value without it) and with its
    assets at the book's own value less the price, from the warm forecast. None where the
    forecast is cold, the deal has closed or the ledger has no price for it."""
    if status == "completed":
        return None
    sotp = (held or {}).get("sotp") or {}
    pending = sotp.get("pending") or {}
    if not any(acquisitions.same_target(d.get("target") or "", target)
               for d in pending.get("deals") or []):
        return None
    if sotp.get("without_pending_per_share") is None:
        return None
    return {"without": sotp.get("without_pending_per_share"),
            "with": sotp.get("with_pending_per_share"),
            "assets": pending.get("value_per_share"),
            "assets_rnpv": pending.get("assets_per_share"),
            "price": pending.get("price_per_share"),
            "currency": pending.get("currency") or "USD",
            "rate_as_of": pending.get("rate_as_of"),
            "several": len(pending.get("deals") or []) > 1}


def _in_value(deal: dict, as_of, netted: dict) -> dict | None:
    """How a closed deal's price stands in the company's value today: taken off net cash
    by the book because the balance sheet predates it, or already in the filed balance
    sheet. None where the forecast is cold or the deal has not closed."""
    if deal["status"] != "completed" or not as_of or len(str(as_of)) < 10:
        return None
    row = netted.get(deal["target"])
    if row is not None:
        return {"how": "netted", "amount": row.get("amount"), "currency": row.get("currency"),
                "balance_sheet_as_of": str(as_of)[:10], "rate_as_of": row.get("rate_as_of")}
    if (deal["event_date"] or "")[:10] <= str(as_of)[:10]:
        return {"how": "in the filing", "balance_sheet_as_of": str(as_of)[:10]}
    return None


def _owed_view(row: dict | None) -> dict | None:
    """A tranche's standing in the company sum, as the deal page shows it."""
    if not row:
        return None
    return {k: row.get(k) for k in ("status", "reason", "year", "probability", "pv",
                                    "pv_musd", "currency")}


def _valued(ticker: str, held: dict | None = None) -> dict:
    """{asset_id: {rnpv_share, per_share}} from the company's warm forecast, else nothing."""
    if held is None:
        held = _held(ticker)
    if not held:
        return {}
    return {a.get("asset_id"): {"rnpv_share": a.get("rnpv_share"),
                                "per_share": a.get("per_share"),
                                "counted": a.get("counted")}
            for a in held.get("modelled") or [] if a.get("asset_id") is not None}


def _stage(deal: dict) -> tuple:
    """(how far the deal has got in the book, what it is waiting on)."""
    if deal["upfront_musd"] is None and deal["total_musd"] is None:
        return "logged", "terms: no figure has been read from a filing"
    if not deal["assets"]:
        return "terms read", "assets: none of the target's is in the pipeline"
    if not any(a["modelled"] for a in deal["assets"]):
        return "in the pipeline", "a forecast: no asset from the deal is modelled"
    return "modelled", ("the tranches of its contingent payments"
                        if deal["contingent_musd"] and not deal["payments"] else None)


def for_company(db_path=None, ticker: str = "", ledger_path=None) -> dict | None:
    """The company's deals, newest first, or None for a ticker the book does not hold."""
    ticker = (ticker or "").strip().upper()
    conn = db.get_connection(db_path)
    try:
        company = conn.execute("SELECT id, name FROM companies WHERE ticker = ?",
                               (ticker,)).fetchone()
        if company is None:
            return None
        held = _held(ticker)
        values = _valued(ticker, held)
        as_of, netted = _netting(held)
        owed = _owed(held)
        pending = pending_acquisitions.for_company(ticker)
        deals = []
        for r in acquisitions.rows(ledger_path):
            if r["ticker"].upper() != ticker or r["status"].lower() not in STATUSES:
                continue
            filing = conn.execute("SELECT url, form_type, filed_date FROM filings"
                                  " WHERE accession = ?", (r["source"],)).fetchone()
            assets = _assets(conn, company["id"], r["target"], r["asset"])
            for a in assets:
                a["value"] = values.get(a["asset_id"])
            waiting = [p for p in pending
                       if acquisitions.same_target(p.get("target") or "", r["target"])]
            deal = {
                "target": r["target"], "status": r["status"].lower(),
                "event_date": r["event_date"], "accounting": r["accounting"] or None,
                "upfront_musd": _float(r["upfront_musd"]),
                "contingent_musd": _float(r["contingent_musd"]),
                "total_musd": _float(r["total_musd"]),
                "announced_value": r["announced_value"] or None,
                "asset_text": r["asset"] or None, "phase_at_deal": r["phase"] or None,
                "source": r["source"] or None,
                "source_url": (filing["url"] if filing else None)
                              or (r["source"] if r["source"].startswith("http") else None),
                "source_form": filing["form_type"] if filing else None,
                "quote": r["quote"] or None, "note": r["note"] or None,
                "payments": [{**p, "owed": _owed_view(owed.get((p["target"], p["trigger"])))}
                             for p in deal_payments.for_deal(ticker, r["target"])],
                "assets": assets,
                "pending": [{"asset": p.get("asset"), "terms": p.get("terms"),
                             "basis": p.get("basis")} for p in waiting],
            }
            if deal["total_musd"] is None and deal["upfront_musd"] is not None:
                deal["total_musd"] = deal["upfront_musd"] + (deal["contingent_musd"] or 0)
            modelled = [a for a in assets if a["value"]
                        and a["value"].get("rnpv_share") is not None]
            deal["book_value_musd"] = (round(sum(a["value"]["rnpv_share"] for a in modelled), 1)
                                       if modelled else None)
            deal["stage"], deal["waiting_on"] = _stage(deal)
            deal["in_value"] = _in_value(deal, as_of, netted)
            deal["with_deal"] = _with_deal(held, r["target"], deal["status"])
            deals.append(deal)
    finally:
        conn.close()
    deals.sort(key=lambda d: d["event_date"] or "", reverse=True)
    return {"ticker": ticker, "name": company["name"], "deals": deals,
            "valued": bool(values),
            "note": ("From the acquisition ledger, each figure with the filing that states "
                     "it. Upfront is what was paid or agreed; contingent is the most that "
                     "can follow. The book's value for what was bought is its risk-adjusted "
                     "value for the assets it models, not the deal's worth, and it is not "
                     "netted against the price.")}
