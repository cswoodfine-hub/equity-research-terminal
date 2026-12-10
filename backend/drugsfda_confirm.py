"""FDA's own record of an approval, read the next morning (step 4 of the news-to-valuation plan).

``regulatory_events.extract`` reads an approval from the company's own release or 8-K the
hour it is published. This is the regulator's side: once a day, openFDA's Drugs@FDA
endpoint (``/drug/drugsfda.json``) is asked for every NDA and BLA with a submission
approved in the last ``LOOKBACK_DAYS``, and each approval of a covered company's asset is
set beside what the book already read.

- Where the company announced it (a ``regulatory_events`` row from the company's release
  of the same asset within ``SAME_DAYS``), FDA's record confirms it: the confirming row is
  kept with no asset (as a duplicate is, so the decision is sized once), and the
  company's row gains the application FDA filed it under.
- Where the company never announced it, FDA's approval is a decision of its own and goes
  through ``regulatory_events.close_gate`` and then the sizer (``regulatory_events.pending``)
  like a company one.

The query shape was checked live on 2026-12-09: ``submissions.submission_status:"AP"`` with
a ``submissions.submission_status_date`` range and ``NOT application_number:ANDA*`` gave 28
applications for 25 November to 9 December (``meta.last_updated`` 2026-12-08). openFDA
matches each clause against any submission of the application, not the same one, so each
submission is checked here again: approved, inside the window, and either an original
application (not a new dosage form or formulation) or an efficacy supplement (a new
indication). Labelling, manufacturing and REMS supplements are not decisions the book
gates on. Matched by application number first (the book's ``approvals`` and the asset's
own code), then by the sponsor's name to one company and the product's name to one asset
(``applications.match_asset``). An approval of a company the book does not cover is not
stored. Soft on network failure: the refresh records the error and goes on.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import urllib.error
import urllib.parse
import urllib.request

import db
import regulatory_events

URL = "https://api.fda.gov/drug/drugsfda.json"
LOOKBACK_DAYS = 14
PAGE = 100
MAX_PAGES = 3
SAME_DAYS = 7
SOURCE = "drugsfda"
# Original applications that are not a new product: a new dosage form or formulation of
# one already approved (Entresto Sprinkle, 2024) is not a decision a gate waits on.
NOT_NEW = ("TYPE 3", "TYPE 5")
# Words too common in a sponsor's name to identify a company alone.
COMMON = {"inc", "corp", "co", "llc", "ltd", "plc", "ag", "sa", "nv", "us", "usa", "the",
          "and", "pharma", "pharms", "pharmaceuticals", "pharmaceutical", "therap",
          "therapeutics", "bio", "biosciences", "labs", "medcl", "hlthcare", "healthcare",
          "holdings", "intl", "international", "a", "s", "company", "corporation",
          "limited", "group", "sciences", "biopharma", "medicines", "oncology"}


def _norm(text) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def query(today: dt.date) -> str:
    lo = (today - dt.timedelta(days=LOOKBACK_DAYS)).strftime("%Y%m%d")
    hi = today.strftime("%Y%m%d")
    search = (f'submissions.submission_status:"AP"+AND+submissions.submission_status_date:'
              f'[{lo}+TO+{hi}]+AND+NOT+application_number:ANDA*')
    return URL + "?search=" + urllib.parse.quote(search, safe=':+[]"')


def _get(url: str) -> dict:
    import os
    key = os.getenv("OPENFDA_API_KEY")
    if key:
        url += "&api_key=" + urllib.parse.quote(key)
    req = urllib.request.Request(url, headers={"User-Agent": "Novatalis Lens research"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:          # openFDA answers a search with no match with 404
            return {"results": []}
        raise


def fetch(today: dt.date, get=_get) -> list:
    """Every application with an approval in the window, paged."""
    out, base = [], query(today)
    for page in range(MAX_PAGES):
        payload = get(f"{base}&limit={PAGE}&skip={page * PAGE}") or {}
        results = payload.get("results") or []
        out.extend(results)
        total = ((payload.get("meta") or {}).get("results") or {}).get("total") or 0
        if len(results) < PAGE or len(out) >= total:
            break
    return out


def decisions(app: dict, today: dt.date) -> list:
    """The submissions of one application that are approvals the book gates on, inside
    the window: an original application that is a new product, or an efficacy supplement."""
    lo = (today - dt.timedelta(days=LOOKBACK_DAYS)).strftime("%Y%m%d")
    hi = today.strftime("%Y%m%d")
    out = []
    for s in app.get("submissions") or []:
        day = str(s.get("submission_status_date") or "")
        if s.get("submission_status") != "AP" or not (lo <= day <= hi):
            continue
        kind, cls = (s.get("submission_type") or "").upper(), (s.get("submission_class_code") or "").upper()
        if kind == "ORIG" and not any(cls.startswith(t) for t in NOT_NEW):
            out.append(s)
        elif kind == "SUPPL" and cls == "EFFICACY":
            out.append(s)
    return out


def _names(app: dict) -> tuple:
    """(brands, generics) the application is filed under, brands first."""
    fda = app.get("openfda") or {}
    brands = list(dict.fromkeys([b for b in (fda.get("brand_name") or [])] + [
        p.get("brand_name") for p in app.get("products") or [] if p.get("brand_name")]))
    generics = list(dict.fromkeys(list(fda.get("generic_name") or []) + [
        i.get("name") for p in app.get("products") or []
        for i in p.get("active_ingredients") or [] if i.get("name")]))
    return brands, generics


def companies(conn) -> list:
    """[(company row, [normalised names])]: every name a source knows the company by."""
    import company_names
    try:
        from fetchers.approvals_openfda import AFFILIATE_SPONSORS, SPONSOR_MAP
    except Exception:                                               # noqa: BLE001
        AFFILIATE_SPONSORS, SPONSOR_MAP = {}, {}
    cols = [c[1] for c in conn.execute("PRAGMA table_info(companies)")]
    extra = [c for c in ("openfda_sponsor", "openfda_manufacturer", "orange_book_applicant",
                         "purple_book_applicant") if c in cols]
    out = []
    for row in conn.execute(f"SELECT id, ticker, name{''.join(', ' + c for c in extra)}"
                            " FROM companies"):
        r = dict(row)
        names = {company_names.bare(r["name"] or "")}
        for c in extra:
            names.update(p for p in (r.get(c) or "").split("|"))
        names.add(SPONSOR_MAP.get(r["ticker"]) or "")
        names.update(AFFILIATE_SPONSORS.get(r["ticker"]) or [])
        cores = {_core(n) for n in names if n}
        out.append((r, sorted(c for c in cores if len(c) >= 4)))
    return out


def _core(name) -> str:
    """A name in lower case with the words common to every drug company taken out:
    "DECIPHERA PHARMS" and "Deciphera Pharmaceuticals" are both "deciphera"."""
    return " ".join(w for w in _norm(name).split() if w not in COMMON)


def _words_prefix(short: str, long: str) -> bool:
    a, b = short.split(), long.split()
    return len(a) <= len(b) and b[:len(a)] == a


def company_for(sponsor: str, known: list) -> dict | None:
    """The one covered company a sponsor's name names, or None: no match or two."""
    who = _core(sponsor)
    if len(who) < 4:
        return None
    hits = {}
    for row, names in known:
        if any(_words_prefix(n, who) or _words_prefix(who, n) for n in names):
            hits[row["id"]] = row
    return next(iter(hits.values())) if len(hits) == 1 else None


def asset_for(conn, app: dict, known: list) -> tuple:
    """(company, asset_id, how) for one application. The application number first, where
    the book already holds it for one asset; else the sponsor's name to one company and
    the product's name to one of its assets."""
    import applications
    number = (app.get("application_number") or "").upper()
    held = {r[0] for r in conn.execute(
        "SELECT asset_id FROM approvals WHERE UPPER(application_number) = ? AND asset_id IS NOT NULL"
        " UNION SELECT id FROM assets WHERE UPPER(internal_code) = ?", (number, number))}
    if len(held) == 1:
        aid = next(iter(held))
        owner = conn.execute("SELECT c.id, c.ticker, c.name FROM assets a JOIN companies c"
                             " ON c.id = a.owner_company_id WHERE a.id = ?", (aid,)).fetchone()
        if owner is not None:
            return dict(owner), aid, f"the book holds {number} for this asset"
    company = company_for(app.get("sponsor_name") or "", known)
    if company is None:
        return None, None, "the sponsor is no company the book covers"
    if len(held) > 1:
        mine = [a for a in held if conn.execute(
            "SELECT 1 FROM assets WHERE id = ? AND owner_company_id = ?",
            (a, company["id"])).fetchone()]
        if len(mine) != 1:
            return company, None, f"the book holds {number} for {len(held)} assets, so it is ambiguous"
        return company, mine[0], f"the book holds {number} for this asset"
    brands, generics = _names(app)
    why = "no product name on the application"
    for name in brands + generics:
        aid, why = applications.match_asset(conn, company["id"], name)
        if aid:
            return company, aid, f"{why} ({name})"
    return company, None, why


def _company_event(conn, asset_id: int, day: str) -> str | None:
    """The company's own announcement of an approval of this asset near FDA's date."""
    d = dt.date.fromisoformat(day)
    got = conn.execute(
        """SELECT event_key FROM regulatory_events
            WHERE source = 'company' AND asset_id = ? AND kind IN ('approval', 'label_expansion')
              AND event_date BETWEEN ? AND ? ORDER BY event_date LIMIT 1""",
        (asset_id, (d - dt.timedelta(days=SAME_DAYS)).isoformat(),
         (d + dt.timedelta(days=SAME_DAYS)).isoformat())).fetchone()
    return got[0] if got else None


def _iso(day: str) -> str:
    return f"{day[:4]}-{day[4:6]}-{day[6:8]}"


def confirm_approvals(db_path=None, get=None, today: dt.date | None = None) -> dict:
    """Read FDA's approvals of the last two weeks and set each beside the book."""
    today = today or dt.date.today()
    apps = fetch(today, get or _get)
    got = {"applications": len(apps), "approvals": 0, "confirmed": 0, "new": 0, "closed": 0,
           "unmatched": 0, "lines": []}
    conn = db.get_connection(db_path)
    try:
        known = companies(conn)
        for app in apps:
            subs = decisions(app, today)
            if not subs:
                continue
            company, asset_id, how = asset_for(conn, app, known)
            if company is None:
                continue
            number = (app.get("application_number") or "").upper()
            brands, generics = _names(app)
            drug = (brands or generics or [number])[0]
            for s in subs:
                key = (f"drugsfda:{number}:{(s.get('submission_type') or '').upper()}"
                       f"{s.get('submission_number')}")
                if conn.execute("SELECT 1 FROM regulatory_events WHERE event_key = ?",
                                (key,)).fetchone():
                    continue
                got["approvals"] += 1
                day = _iso(str(s["submission_status_date"]))
                what = (s.get("submission_class_code_description")
                        or s.get("submission_class_code") or "").strip()
                letter = next((d.get("url") for d in s.get("application_docs") or []
                               if (d.get("type") or "").lower() == "letter"), None)
                quote = (f"FDA approved {drug}"
                         + (f" ({generics[0].lower()})" if generics and generics[0] != drug else "")
                         + f", {number} {(s.get('submission_type') or '').lower()} "
                         f"{s.get('submission_number')}"
                         + (f", {what.lower()}" if what else "")
                         + f", on {day} (Drugs@FDA)")
                ev = {"event_key": key, "source": SOURCE, "company_id": company["id"],
                      "ticker": company["ticker"], "kind": "approval", "drug": drug,
                      "event_date": day, "quote": quote, "application": number,
                      "url": letter or f"{URL}?search=application_number:{number}",
                      "asset_id": asset_id, "asset_match": how}
                if asset_id is None:
                    got["unmatched"] += 1
                    regulatory_events._store(conn, ev)
                    continue
                announced = _company_event(conn, asset_id, day)
                if announced:
                    # FDA's record confirms what the company said: kept with no asset, as a
                    # duplicate is, so the decision is sized once; the company's row gains
                    # the application FDA filed it under.
                    ev.update(asset_id=None,
                              asset_match=f"confirms the company's announcement {announced}")
                    conn.execute("UPDATE regulatory_events SET application = ? WHERE event_key = ?"
                                 " AND application IS NULL", (number, announced))
                    regulatory_events._store(conn, ev)
                    got["confirmed"] += 1
                    continue
                # Not announced by the company: a decision of its own, closed and sized
                # like one the company announced.
                ev["catalyst_id"] = regulatory_events.close_gate(conn, ev)
                regulatory_events._store(conn, ev)
                got["new"] += 1
                got["closed"] += bool(ev["catalyst_id"])
                got["lines"].append(f"{company['ticker']} {drug}: approved {day} by FDA's record"
                                    + (", gate closed" if ev["catalyst_id"] else ""))
        conn.commit()
    finally:
        conn.close()
    return got


if __name__ == "__main__":
    print(json.dumps(confirm_approvals(), indent=1, default=str))
