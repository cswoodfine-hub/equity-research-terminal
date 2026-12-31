"""What a company's morning note may say: its evidence, gathered by code.

The note (``morning.py``) is written by a model, and the model sees nothing but the facts
listed here. Each fact is one or two sentences of plain words with the source, the address
and the date behind it, so a figure in the note is checked against the fact it cites and a
reader can be shown where it came from. Nothing here is estimated: a thing the book does not
hold is a fact that is not listed.

Facts come under six topics:

- ``value``: the products the value rests on, with the odds used and when protection ends;
- ``lever``: what one input would have to be for the value to meet the price (breakpoints);
- ``move``: what the share did, beside the sector fund on the same days;
- ``news``: the company's own releases, filings, decisions and results of the last days;
- ``others``: covered companies tied to its products, by the disease, by the way a drug works,
  by a shared drug or by a shared risk, with what happened to them and what they have ahead;
- ``next``: the dates ahead, with what each result would do to the value.

``press`` marks a fact that rests on the trade press alone (the daily pulse). The pulse is an
AI summary, so its figures are never stated without that label. Interest rates and credit
yields are not gathered: their providers do not let them be fed to a model.
"""
from __future__ import annotations

import csv
import datetime as dt
import functools
import json
import pathlib
import re
from collections import defaultdict

import class_readthrough
import clinical_holds
import company_names
import events as event_log
import implied_record
import landscape
import pdufa
import press_readouts
import press_releases
import readout_dates
import risk_groups
import trial_readouts
from universe_command import short_company

NEWS_DAYS = 21                  # how far back a company's own news is a fact
OTHERS_DAYS = 30                # and a connected company's
AHEAD_DAYS = 400                # how far ahead a date is a fact
BIG_MOVE = 0.05                 # a day's move worth naming whatever the share's habit
EXCERPT = 900                   # how much of a release or filing the model is shown
FUNDS = (("XBI", "the US biotech fund XBI"), ("PPH", "the large pharma fund PPH"))
PRESS = ("press_ir", "press_page")
_ROUTINE = re.compile(
    r"\bto (?:present|participate|host|webcast|report|announce)\b|share repurchase|buy-?back|"
    r"PDMR|director/|form 6-k|^\W*6-k\W*6-k\W*$|voting rights|annual general meeting|"
    r"inducement grants?|total voting|transaction in own shares|conference call|"
    r"investor (?:conference|day)|holding\(s\) in company", re.I)
_LOW_FILING = re.compile(r"regulation fd|financial statements and exhibits|shareholder vote|"
                         r"director or officer change", re.I)
# A cell therapy that resets the immune system in one autoimmune disease reads across to the
# next: the class shares its safety and its regulator, whatever disease each is in. The book
# holds no mechanism for them, so the class is read from how their studies are titled.
_CAR_T = re.compile(r"\bCAR[- ]?T\b|chimeric antigen receptor|\bCAAR[- ]?T\b", re.I)
_AUTOIMMUNE = re.compile(r"lupus|myasthenia|myositis|sclerosis|scleroderma|stiff|pemphigus|"
                         r"vasculitis|arthritis|nephritis", re.I)
_MONTH = "January|February|March|April|May|June|July|August|September|October|November|December"
_LEGAL = re.compile(r",? (?:Inc|Corp|Ltd|Co|L\.?P|N\.V|S\.A)\.(?=[\s,)])")
_AMOUNT = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)\s?(billion|million|bn|mm|m|b)\b", re.I)
_SAID = {"approval": "The FDA approved", "eu_approval": "The EU approved",
         "label_expansion": "A new use was approved for", "crl": "The FDA refused",
         "filing_accepted": "The FDA accepted the filing for",
         "positive_opinion": "The EU regulator's committee backed",
         "review_extended": "The FDA extended its review of"}


def day_words(day: str | None) -> str:
    """"2026-12-14" as "14 December 2026"; a month as "December 2026"."""
    text = str(day or "")
    try:
        if len(text) >= 10:
            d = dt.date.fromisoformat(text[:10])
            return f"{d.day} {d:%B %Y}"
        if len(text) == 7:
            return f"{dt.date.fromisoformat(text + '-01'):%B %Y}"
    except ValueError:
        pass
    return text


def money(musd: float) -> str:
    """A figure in millions of dollars as the note states it: $4.7bn, $655m."""
    if abs(musd) >= 999.5:
        return f"${musd / 1000:.1f}bn"
    return f"${musd:.0f}m"


def short_day(day: str) -> str:
    d = dt.date.fromisoformat(str(day)[:10])
    return f"{d.day} {d:%b}"


def clause(text: str, most: int = 30) -> str:
    """A headline cut for the rules version of a note: whole where it is short, else ended at a
    break in the sentence, so it never stops mid-phrase."""
    text = re.sub(r"[®™]", "", " ".join((text or "").split())).strip(" .")
    text = re.sub(r"^([^:]{3,60}) \([A-Z.]{2,6}\):\s*", r"\1: ", text)
    text = text.replace(";", ",").replace(" \u2014 ", ", ").replace("\u2014", ", ")
    if len(text.split()) <= most:
        return text
    cut = " ".join(text.split()[:most])
    at = max(cut.rfind(", "), cut.rfind(": "), cut.rfind(" and "), cut.rfind(" in "), cut.rfind(" for "),
             cut.rfind(" with "), cut.rfind(" as "))
    return cut[:at] if at > len(cut) // 2 else cut


def share(x: float) -> str:
    return f"{'-' if x < 0 else ''}${abs(x):,.2f}"


def whose(name: str) -> str:
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def everyday(disease: str) -> str:
    """A registry's inverted name the way round a reader says it: "Muscular Dystrophy, Duchenne"
    as "duchenne muscular dystrophy"."""
    parts = [p.strip() for p in (disease or "").split(",")]
    return " ".join(reversed(parts)).lower() if len(parts) == 2 and len(parts[1].split()) <= 2 else (
        disease or "").lower()


def called(name: str | None, ticker: str) -> str:
    """The company as a headline names it: "Bristol Myers Squibb", "argenx"."""
    known = company_names.PRESS_NAMES.get(ticker)
    return known[0] if known else company_names.bare(short_company(name, ticker))


# Words too common in disease names to say that a headline is about one.
_COMMON = {"disease", "diseases", "disorder", "disorders", "chronic", "acute", "carcinoma", "neoplasms",
           "syndrome", "cancer", "advanced", "severe", "adult", "primary", "progressive", "related",
           "generalized", "systemic", "failure", "infection", "infections", "multiple", "cell", "virus", "viral",
           "solid", "tumor", "tumors", "tumour", "tumours", "neoplasm", "malignant", "metastatic"}


def about(disease: str, text: str) -> bool:
    """Whether a text is about a disease: it holds one of the disease's own words."""
    low = (text or "").casefold()
    if re.search(r"weight|obesity", disease, re.I):
        return bool(re.search(r"weight|obesity", low))
    words = [w for w in re.findall(r"[a-z]{5,}", disease.casefold()) if w not in _COMMON]
    return any(w[:9] in low for w in words)


def _since(today: dt.date, days: int) -> str:
    return (today - dt.timedelta(days=days)).isoformat()


# --- the book, one row a company ------------------------------------------------------------

def compact(db_path, ticker: str) -> dict:
    """One company's value as the evidence needs it: the value, the close and its products,
    largest first, each with its share of the price."""
    import forecast_view
    verdict = forecast_view.company_verdict(db_path, ticker)
    if not verdict:
        return {"ticker": ticker, "ok": False}
    s = verdict.get("sotp") or {}
    rate = (s.get("fx") or {}).get("rate") or 1.0
    close = verdict.get("close")
    lines = []
    for x in verdict.get("modelled") or []:
        if not x.get("counted", True) or x.get("per_share") is None:
            continue
        lines.append({
            "asset_id": x.get("asset_id"), "name": x["name"], "per_share": x["per_share"],
            "of_price": x["per_share"] / close if close else None,
            "marketed": bool(x.get("is_marketed")), "phase": x.get("phase"),
            "pos": x.get("pos"), "peak_musd": (x.get("peak_revenue") or 0) * rate or None,
            "peak_year": x.get("peak_year"), "loe_year": x.get("loe_year"),
            "loe_past": bool(x.get("loe_in_base"))})
    lines.sort(key=lambda x: -x["per_share"])
    shares = verdict.get("diluted_shares")
    return {"ticker": ticker, "ok": s.get("equity_per_share") is not None,
            "name": called(verdict.get("name"), ticker), "value": s.get("equity_per_share"),
            "close": close, "close_date": verdict.get("close_date"), "shares": shares,
            "lines": lines}


def moves(conn, ticker: str) -> dict | None:
    """The share's last close and what it did over a day, five sessions and a month, its
    largest single day of the month, and the funds over the same days."""
    series = implied_record.closes(conn, ticker)
    if len(series) < 23:
        return None
    days = [d for d, _ in series]
    px = [c for _, c in series]
    step = [px[i] / px[i - 1] - 1 for i in range(1, len(px))]
    habit = sorted(abs(x) for x in step[-130:-1])
    habit = habit[len(habit) // 2] if habit else 0.0
    big_i = max(range(len(step) - 21, len(step)), key=lambda i: abs(step[i]))
    funds = {}
    for symbol, _ in FUNDS:
        held = dict(conn.execute("SELECT substr(as_of, 1, 10), close FROM benchmark_prices"
                                 " WHERE symbol = ? AND close > 0", (symbol,)).fetchall())
        funds[symbol] = lambda a, b, held=held: (held[b] / held[a] - 1
                                                 if a in held and b in held else None)
    return {"day": days[-1], "d1": step[-1], "d5": px[-1] / px[-6] - 1,
            "d21": px[-1] / px[-22] - 1, "from21": days[-22], "from5": days[-6],
            "habit": habit, "big": {"day": days[big_i + 1], "move": step[big_i]},
            "funds": {s: {"d1": f(days[-2], days[-1]), "d21": f(days[-22], days[-1])}
                      for s, f in funds.items()}}


def moved_today(m: dict | None) -> bool:
    """Whether the last session was out of the ordinary for this share."""
    return bool(m) and abs(m["d1"]) >= max(BIG_MOVE, 3 * m["habit"])


# --- what happened, company by company ------------------------------------------------------

def _names(conn) -> tuple:
    """(regex over every drug name, {name: [asset ids]}, {asset id: row}) for the modelled and
    named drugs, so a headline can be tied to the drug it is about."""
    alias = defaultdict(list)
    for r in conn.execute("SELECT internal_code, asset_id FROM asset_aliases"):
        alias[r["asset_id"]].append(r["internal_code"])
    held, rows = defaultdict(list), {}
    for r in conn.execute(
            "SELECT a.id, a.brand_name, a.generic_name, a.internal_code, a.active_ingredients,"
            "       a.is_marketed, c.ticker, c.name AS company FROM assets a"
            "  JOIN companies c ON c.id = a.owner_company_id"
            " WHERE a.id NOT IN (SELECT asset_id FROM retired_programmes)"):
        rows[r["id"]] = dict(r)
        for n in landscape._names(dict(r), alias.get(r["id"], ())):
            if len(n) >= 5 and re.search(r"[a-z]{4}|\d", n, re.I) and r["id"] not in held[n.casefold()]:
                held[n.casefold()].append(r["id"])
    words = sorted(held, key=len, reverse=True)
    look = re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(w) for w in words) + r")(?![a-z0-9])",
                      re.I) if words else re.compile(r"(?!)")
    return look, held, rows


def label(asset: dict) -> str:
    return asset.get("brand_name") or asset.get("generic_name") or asset.get("internal_code") or ""


def happened(conn, today: dt.date, days: int = OTHERS_DAYS) -> dict:
    """{ticker: [event]} over the last days, newest first: releases and filings, decisions the
    regulators' reader took from them, results and the daily pulse. An event is
    {key, day, text, source, url, press, assets}; one told by two sources is kept once."""
    look, held, rows = _names(conn)
    since, last = _since(today, days), today.isoformat()
    out = defaultdict(list)
    names_of = {r["ticker"]: [r["ticker"], *company_names.press_names(r["ticker"], r["name"])]
                for r in conn.execute("SELECT ticker, name FROM companies")}

    def add(ticker, key, day, text, source, url, press=False, assets=(), quote=None):
        text = " ".join(str(text or "").split())
        if press:
            text, quote = corrected(text), corrected(quote)
        named = {i for m in look.finditer(f"{text} {quote or ''}") for i in held[m.group(1).casefold()]}
        out[ticker].append({"key": key, "day": str(day)[:10], "text": text, "source": source,
                            "url": url or "", "press": press, "quote": quote,
                            "assets": sorted(named | {a for a in assets if a})})

    for r in conn.execute(
            """SELECT c.ticker, r.* FROM regulatory_events r JOIN companies c ON c.id = r.company_id
                WHERE r.kind != 'none' AND r.event_date >= ? AND r.event_date <= ?
                ORDER BY (r.source != 'company'), (r.decision_date IS NULL), r.event_date DESC""", (since, last)):
        decided = r["decision_date"]
        # The FDA's own page list is re-dated when a page is touched, so a decision of 2020
        # comes back as this week's. Without its own day it is not news.
        if "fda.gov" in (r["url"] or "") and not decided:
            continue
        # Nor is a decision taken long before the page that tells it, or one told again.
        ahead_of = r["kind"] in ("filing_accepted", "review_extended")
        if decided and not ahead_of and decided < _since(dt.date.fromisoformat(r["event_date"][:10]), 30):
            continue
        if re.search(r"\bpreviously (?:disclosed|announced|reported)\b", r["quote"] or "", re.I):
            continue
        if not r["drug"] or (r["kind"] == "crl" and not r["indication"]):
            continue
        words = _SAID.get(r["kind"], "A regulator acted on")
        drug = re.sub(r"\s*\([^)]*\)", "", r["drug"]).strip()
        if any(e["kind"] == r["kind"] and (e["drug"] == drug.casefold() or r["asset_id"] in e["assets"])
               for e in out[r["ticker"]] if e["key"].startswith("reg:")):
            continue
        where = f" for {r['indication']}" if r["indication"] else ""
        ahead = (f" The decision is due by {day_words(decided)}."
                 if ahead_of and decided else "")
        # Who decided is in the release's own words: Japan's ministry and Brussels are both
        # stored as an approval.
        words = "A regulator approved" if r["kind"] in ("approval", "label_expansion") else words
        add(r["ticker"], f"reg:{r['event_key']}", r["event_date"], f"{words} {drug}{where}.{ahead}",
            "company release" if r["source"] == "company" else "FDA record" if "drugsfda" in
            (r["source"] or "") else "EU regulator", r["url"], assets=[r["asset_id"]],
            quote=r["quote"])
        out[r["ticker"]][-1].update(kind=r["kind"], drug=drug.casefold())
    for r in conn.execute(
            """SELECT co.ticker, r.id, r.outcome, r.event_date, r.evidence, c.title, c.asset_id
                 FROM catalyst_resolutions r JOIN catalysts c ON c.id = r.catalyst_id
                 JOIN companies co ON co.id = c.company_id
                WHERE r.outcome IN ('met', 'missed') AND r.event_date >= ? AND r.event_date <= ?
                  AND c.catalyst_type NOT LIKE '%PDUFA%' ORDER BY r.event_date DESC""", (since, last)):
        if re.search(r"decision|pdufa", r["title"] or "", re.I):
            continue
        name = label(rows.get(r["asset_id"]) or {})
        study = re.sub(r"^Phase [\d/ab]+,\s*", "", r["title"] or "")
        add(r["ticker"], f"res:{r['id']}", r["event_date"],
            f"{name or 'A study'}: the {(r['title'] or '').split(',')[0]} study"
            f"{'' if study.casefold() == name.casefold() else ' (' + study + ')'} "
            f"{'met' if r['outcome'] == 'met' else 'missed'} its main goal.",
            "result on file", next(iter(re.findall(r"https?://\S+?(?=[:\s]|$)", r["evidence"] or "")), ""),
            assets=[r["asset_id"]], quote=_evidence(r["evidence"]))
    for r in conn.execute(
            """SELECT c.ticker, n.id, n.source, n.title, n.url, n.published_at FROM news n
                 JOIN companies c ON c.id = n.company_id
                WHERE n.published_at >= ? AND n.published_at <= ? AND n.source IN
                      ('press_ir', 'press_page', 'edgar_8k') ORDER BY n.published_at DESC""",
            (since, last + "~")):
        title = r["title"] or ""
        filing = r["source"] == "edgar_8k"
        if _ROUTINE.search(title) or press_releases.HOUSEKEEPING.match(title):
            continue
        if filing:
            body = re.sub(r"^\S+:\s*", "", title)
            if body.isupper() or _LOW_FILING.fullmatch(body.split(",")[0].strip()):
                continue            # a 6-K in capitals is the release told again
            title = f"The company filed a report with the SEC headed \"{body}\"."
        add(r["ticker"], f"news:{r['url'] or r['id']}", r["published_at"], title,
            "SEC filing" if filing else "company release", r["url"])
    for r in conn.execute(
            """SELECT * FROM pulse_items WHERE pulse_date >= ? AND pulse_date <= ? AND tickers IS NOT NULL
                  AND kind NOT IN ('market') ORDER BY pulse_date DESC, tier""", (since, last)):
        named = [t.strip() for t in (r["tickers"] or "").split(",") if t.strip()]
        for t in named:
            detail = r["detail"]
            if len(named) > 3:
                # A story on a dozen companies: only the clauses that name this one.
                mine = [*names_of.get(t, []), *(label(a) for a in rows.values() if a["ticker"] == t
                                                and a["is_marketed"])]
                detail = "; ".join(p.strip() for p in re.split(r"(?<=[.;])\s+", detail or "")
                                   if any(n and n in p for n in mine)) or None
            add(t, f"pulse:{r['id']}", r["published_at"] or r["pulse_date"], r["headline"],
                "trade press, summarised by AI", r["url"], press=True, quote=detail)
            out[t][-1]["tier"] = r["tier"]
            out[t][-1]["among"] = len(named)
    return {t: _once(v) for t, v in out.items()}


def _evidence(text: str | None) -> str | None:
    """The source's own words in a resolution's evidence, without the reader's label."""
    said = re.sub(r"^\S*https?://\S+:?\s*", "", text or "")
    said = re.sub(r"^(?:readout|regulatory)\b.*?(?:per study|\w{12,}):\s*", "", said)
    return said[:400] if len(said) > 40 and not said.startswith("readout ") else None


def _once(found: list) -> list:
    """One story once: a release beside the decision read from it, or a filing the day of a
    release. The more specific source stands and the other is dropped."""
    kept = []
    order = {"reg": 0, "res": 1, "news": 2, "pulse": 3}
    for e in sorted(found, key=lambda e: order[e["key"].split(":")[0]]):
        kind = e["key"].split(":")[0]
        near = [k for k in kept if abs((dt.date.fromisoformat(k["day"])
                                        - dt.date.fromisoformat(e["day"])).days) <= 2]
        if kind == "news":
            twin = next((k for k in near if k["url"] and k["url"] == e["url"]
                         or (k["key"].startswith(("reg:", "res:")) and set(k["assets"]) & set(e["assets"]))),
                        None)
            if twin:
                if e["source"] == "company release":
                    twin.setdefault("headline", e["text"])
                continue
            if e["source"] == "SEC filing" and any(k["source"] == "company release" for k in near):
                continue
        elif kind == "pulse" and any(set(k["assets"]) & set(e["assets"]) and not k["press"] for k in near):
            continue
        kept.append(e)
    return sorted(kept, key=lambda e: e["day"], reverse=True)


# --- reading the document behind an event ---------------------------------------------------

_ITEM = re.compile(r"\bItem\s+\d\.\d\d\b", re.I)


def excerpt(text: str, headline: str) -> str:
    """The opening of a release or filing, a few sentences, past the site's menus."""
    body = press_readouts.lead_of(text, anchors=(headline,))
    items = list(_ITEM.finditer(text[:12000]))
    if items and len(text) > 200:
        body = text[items[0].start():]
        body = re.split(r"\bSIGNATURES?\b", body)[0]
    body, head = " ".join(body.split()), " ".join(headline.split())[:60]
    while head and body.find(head, 1) > 0 and body.find(head, 1) < 1500:
        body = body[body.find(head, 1):]            # the page's title, menu and heading repeat it
    wire = re.search(r"(?:NEWSWIRE|WIRE|PRNewswire|Newsfile)[^)-]{0,20}\)?\s?/?\s?(?:--|\u2013|-)\s*", body[:1500], re.I)
    if wire:
        body = body[wire.end():]
    if len(body) <= EXCERPT:
        return body
    cut = body[:EXCERPT]
    end = max(cut.rfind(". "), cut.rfind("; "))
    return cut[:end + 1] if end > EXCERPT // 2 else cut


def read(conn, event: dict, get=None) -> str | None:
    """The opening of the document behind an event, from the store or its address, kept for the
    next reader. None where it cannot be read: the headline then stands alone."""
    url = event.get("url") or ""
    if not url.startswith("http") or event.get("press"):
        return None
    key = event_log.event_id(url=url)
    row = conn.execute("SELECT text FROM documents WHERE event_id = ? ORDER BY fetched_at DESC"
                       " LIMIT 1", (key,)).fetchone()
    text = row["text"] if row else None
    if not text:
        try:
            if get:
                text = get(url)
            elif "sec.gov" in url:
                text = trial_readouts.readout_text({"url": url})[0]
            else:
                text = press_readouts._get(url)
        except Exception:                                           # noqa: BLE001
            return None
        try:
            event_log.store_document(conn, text, key=key, url=url)
            conn.commit()
        except Exception:                                           # noqa: BLE001
            pass
    return excerpt(text or "", event.get("headline") or event["text"]) or None


# --- who else ------------------------------------------------------------------------------

def car_t_autoimmune(conn) -> set:
    """Assets whose studies are of an engineered T cell in an autoimmune disease."""
    return {r["asset_id"] for r in conn.execute(
        "SELECT asset_id, title, conditions FROM trials WHERE asset_id IS NOT NULL")
        if _CAR_T.search(r["title"] or "") and _AUTOIMMUNE.search(f"{r['title']} {r['conditions'] or ''}")}


def connected(conn, ticker: str, book: dict, cards: dict, car_t: set) -> list:
    """The drugs of other covered companies tied to this company's leading products: each
    {asset, ticker, name, mine, how, near} with how it is tied in words. ``near`` ranks the tie:
    a shared drug, then one way of working, then one disease."""
    me = book[ticker]
    lead = [x for x in me["lines"] if x["asset_id"] and (x["of_price"] or 0) >= 0.02][:6]
    names = {(r["ticker"], n.casefold()): r["id"] for r in conn.execute(
        "SELECT a.id, a.brand_name, a.generic_name, a.internal_code, c.ticker FROM assets a"
        "  JOIN companies c ON c.id = a.owner_company_id")
        for n in (r["brand_name"], r["generic_name"], r["internal_code"]) if n}
    out = {}

    def tie(asset, other, name, mine, how, near, disease=None):
        if other == ticker or other not in book:
            return
        k = (asset or name, other)
        if k not in out or out[k]["near"] < near:
            out[k] = {"asset": asset, "ticker": other, "name": name, "mine": mine["name"],
                      "how": how, "near": near, "weight": mine["of_price"] or 0,
                      "disease": disease}

    for x in lead:
        card = (cards.get("drugs") or {}).get(str(x["asset_id"])) or {}
        for other in card.get("shared") or []:
            tie(names.get((other, x["name"].casefold())) or x["asset_id"], other, x["name"], x,
                f"{x['name']} is shared with {{who}}", 4)
        for other, held in book.items():
            if any(y["asset_id"] == x["asset_id"] for y in held.get("lines") or []):
                tie(x["asset_id"], other, x["name"], x, f"{x['name']} is shared with {{who}}", 4)
        for p in class_readthrough.peers(conn, x["asset_id"]):
            tie(p["asset_id"], p["ticker"], p["name"], x,
                f"works the same way as {x['name']}", 3)
        if x["asset_id"] in car_t:
            for a in car_t - {x["asset_id"]}:
                if not any(y["asset_id"] == a for b in book.values() for y in b.get("lines") or []):
                    continue
                r = conn.execute("SELECT a.brand_name, a.generic_name, a.internal_code, c.ticker"
                                 "  FROM assets a JOIN companies c ON c.id = a.owner_company_id"
                                 " WHERE a.id = ?", (a,)).fetchone()
                tie(a, r["ticker"], label(dict(r)), x,
                    f"is an engineered T cell therapy for autoimmune disease, as {x['name']} is", 3)
        lost = set() if x["marketed"] else failed_in(conn, x["asset_id"])
        for d in card.get("rivals") or []:
            if d["disease"].casefold() in lost:
                continue
            for r in [*(d.get("sold") or []), *(d.get("ahead") or [])]:
                for other in r.get("by") or []:
                    tie(names.get((other, r["name"].casefold())), other, r["name"], x,
                        (f"works the same way as {x['name']}" if r.get("same") else
                         f"{'is sold' if r['status'] == 'Marketed' else 'is in ' + r['status']}"
                         f" for {everyday(d['disease'])}, as {x['name']} is"
                         if x["marketed"] == (r["status"] == "Marketed") else
                         f"{'is sold' if r['status'] == 'Marketed' else 'is in ' + r['status']}"
                         f" for {everyday(d['disease'])}, the disease of {x['name']}"),
                        3 if r.get("same") else 2, d["disease"])
    groups = defaultdict(list)
    for g in risk_groups.load():
        if g.get("kind") == "mechanism":
            groups[g["group"]].append(risk_groups._key(g["member"]))
    for group, members in groups.items():
        mine = next((x for x in lead if risk_groups._key(x["name"]) in members), None)
        if not mine:
            continue
        for other, held in book.items():
            for y in held.get("lines") or []:
                if risk_groups._key(y["name"]) in members:
                    tie(y["asset_id"], other, y["name"], mine,
                        f"is in one class with {mine['name']} ({group})", 3)
    return sorted(out.values(), key=lambda t: (-t["near"], -t["weight"]))


def others(conn, ticker: str, book: dict, cards: dict, news: dict, move: dict, today: dt.date,
           car_t: set, get=None) -> list:
    """Facts on connected companies: what happened to a tied drug, how its company's share moved,
    and its next dated event. Those with something new come first."""
    found = []
    ties = connected(conn, ticker, book, cards, car_t)
    seen, told = set(), defaultdict(int)
    holds = {}
    for r in clinical_holds.in_force(today).values():
        holds.setdefault(r["asset"], r)
    for t in ties:
        who = book[t["ticker"]].get("name") or t["ticker"]
        how = t["how"].format(who=who)
        intro = how + "." if t["near"] == 4 else f"{whose(who)} {t['name']} {how}."
        lines = book[t["ticker"]].get("lines") or []
        line = next((x for x in lines if x["asset_id"] == t["asset"]), None)
        # Where one drug is most of a company, what happens to the company happens to the drug.
        whole = line and line["per_share"] > 0 and line["per_share"] >= 0.6 * sum(
            max(0, x["per_share"]) for x in lines)
        for asset, r in holds.items():
            if r["ticker"] == t["ticker"] and t["near"] >= 3 and whole and asset not in seen:
                seen.add(asset)
                found.append((60, t, {
                    "topic": "others", "key": f"hold:{asset}:{r['placed_on']}|{ticker}",
                    "day": r["placed_on"], "text": f"{intro} It has been on an FDA clinical hold since "
                    f"{day_words(r['placed_on'])}: \"{r['quote'][:350]}\"", "source": "SEC filing",
                    "url": r.get("source_url") or "", "press": False,
                    "brief": f"{intro} It has been on an FDA clinical hold since {day_words(r['placed_on'])}."}))
        for e in news.get(t["ticker"], []):
            if e["key"] in seen or t["asset"] is None or not (
                    t["asset"] in e["assets"] or whole and t["near"] >= 3):
                continue
            if t["near"] == 2 and not about(t["disease"], f"{e['text']} {e.get('quote') or ''}"):
                continue
            if e.get("among", 1) > 4:
                continue
            # A press story on somebody else that mentions the drug in passing is not its news.
            if e["press"] and not re.search(
                    rf"{re.escape(who.split()[0])}|\({t['ticker']}\)|{re.escape(t['name'])}", e["text"], re.I):
                continue
            seen.add(e["key"])
            age = (today - dt.date.fromisoformat(e["day"])).days
            body = None if e["press"] or age > 21 else e.get("quote") or read(conn, e, get)
            said = f"{intro} On {day_words(e['day'])}: {e['text']}"
            brief = f"{intro} {clause(e.get('headline') or e['text'], 24)} ({short_day(e['day'])})."
            if e["press"] and e.get("quote"):
                said += f" {e['quote'][:300]}"
            elif body:
                said += f" The {e['source']} says: \"{body[:500]}\""
            found.append((t["near"] * 10 + t["weight"] * 10 - age * 0.6, t, {
                "topic": "others", "key": e["key"] + f"|{ticker}", "day": e["day"], "text": said,
                "source": e["source"], "url": e["url"], "press": e["press"], "brief": brief}))
        m = move.get(t["ticker"])
        big = whole or line and (line["of_price"] or 0) >= 0.3
        if m and big and (t["ticker"], "move") not in seen and abs(m["d21"]) >= 0.15:
            seen.add((t["ticker"], "move"))
            fell = "fell" if m["d21"] < 0 else "rose"
            extra = ""
            if abs(m["big"]["move"]) >= 0.1:
                extra = (f" Its largest day was {day_words(m['big']['day'])}, when it "
                         f"{'fell' if m['big']['move'] < 0 else 'rose'} {abs(m['big']['move']):.1%}.")
            found.append((t["near"] * 10 + (6 if t["near"] >= 3 else -6), t, {
                "topic": "others", "key": f"move:{t['ticker']}:{m['day']}", "day": m["day"],
                "text": f"{intro} {whose(who)} shares {fell} {abs(m['d21']):.1%} between "
                        f"{day_words(m['from21'])} and {day_words(m['day'])}.{extra}",
                "source": "share prices", "url": "", "press": False}))
        if t["asset"] and (t["asset"], "next") not in seen:
            n = _next(conn, t["asset"], today)
            if n and (t["near"] >= 3 or about(t["disease"], n["what"])):
                seen.add((t["asset"], "next"))
                odds = f" We put its approval odds at {line['pos']:.0%}." if (
                    line and line["pos"] and line["pos"] < 0.995 and not line["marketed"]) else ""
                found.append((t["near"] * 10 - 8 - n["months"], t, {
                    "topic": "others", "key": f"next:{t['asset']}:{n['when']}", "day": None,
                    "text": f"{intro} Its next event is {n['what']}, {n['when']}.{odds}",
                    "source": n["source"], "url": n["url"], "press": False}))
    out = []
    for _, t, f in sorted(found, key=lambda x: -x[0]):
        if told[t["ticker"]] >= 2 or len(out) >= 8:
            continue
        told[t["ticker"]] += 1
        out.append(f)
    return out


def sold(ticker: str, book: dict, cards: dict) -> list:
    """What already sells for the leading products' diseases, one fact a product."""
    out = []
    for x in [x for x in book[ticker]["lines"] if (x["of_price"] or 0) >= 0.05][:3]:
        card = (cards.get("drugs") or {}).get(str(x["asset_id"])) or {}
        for d in (card.get("rivals") or [])[:1]:
            rows = [r for r in d.get("sold") or [] if r.get("usd") and ticker not in r.get("by", [])]
            if not rows:
                continue
            said = "; ".join(f"{r['name']} ({called(r['company'], (r.get('by') or [''])[0])}, {money(r['usd'])} in {r['year']})"
                             for r in rows[:3])
            out.append({"topic": "others", "key": f"sold:{x['asset_id']}", "day": None,
                        "text": f"Also sold for {everyday(d['disease'])}, the disease of {x['name']}, with "
                                f"sales across all their uses: {said}.",
                        "source": "company accounts", "url": "", "press": False})
    return out


# --- dates ahead ----------------------------------------------------------------------------

_PENDING = """SELECT id, catalyst_type, title, expected_date, expected_date AS registry_date,
       date_confidence, is_curated, source_url, description, guided_date, guided_confidence,
       guided_source_url, guided_note, guided_basis, timing_checked_on, result_due_by, asset_id
  FROM catalysts WHERE {where} = ? AND COALESCE(status, 'pending') = 'pending'"""


def _when(row: dict, today: dt.date) -> dict | None:
    """{"words", "first", "last", "source", "url"} for a pending event's date, or None where it
    has passed or lies too far ahead."""
    b = readout_dates.basis(row)
    if not b.get("window"):
        return None
    first, last = b["window"]
    if last < today.isoformat() or first > (today + dt.timedelta(days=AHEAD_DAYS)).isoformat():
        return None
    who = {"agency": "the regulator's date", "company": "the company's timing",
           "registry": "a trial registry estimate"}[b["basis"]]
    if b["day"]:
        words = f"on {day_words(b['day'])} ({who})"
    elif first < today.isoformat():
        words = f"due by {day_words(last[:7])} ({who})"
    elif first[:7] == last[:7]:
        words = f"in {day_words(last[:7])} ({who})"
    else:
        words = f"between {day_words(first[:7])} and {day_words(last[:7])} ({who})"
    return {"words": words, "first": first, "last": last, "source": who,
            "url": b.get("source_url") or row.get("source_url") or ""}


def _what(row: dict) -> str:
    title = re.sub(r"\s+", " ", row["title"] or "").strip()
    if re.search(r"pdufa|decision", title + " " + (row["catalyst_type"] or ""), re.I):
        return f"the regulator's decision ({title})"
    return f"a trial result ({title[:150]})"


def _next(conn, asset_id: int, today: dt.date) -> dict | None:
    """A drug's next event inside a year."""
    best = None
    for r in conn.execute(_PENDING.format(where="asset_id"), (asset_id,)):
        when = _when(dict(r), today)
        if when and (best is None or when["last"] < best[0]["last"]):
            best = (when, dict(r))
    if not best:
        return None
    when, row = best
    months = (dt.date.fromisoformat(when["last"][:10]) - today).days / 30.4
    return {"what": _what(row), "when": when["words"], "months": months,
            "source": when["source"], "url": when["url"]} if months <= 12 else None


def ahead(conn, ticker: str, company: dict, stakes: dict, today: dt.date) -> list:
    """The company's dates, with what a result does to the value where the book prices it."""
    priced = {r["id"]: r for r in (stakes or {}).get("priced") or []}
    cid = conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()["id"]
    lines = {x["asset_id"]: x for x in company["lines"]}
    rows = []
    for r in conn.execute(_PENDING.format(where="company_id"), (cid,)):
        r = dict(r)
        when = _when(r, today)
        if not when:
            continue
        p = priced.get(r["id"])
        line = lines.get(r["asset_id"])
        if not p and not (line and (line["of_price"] or 0) >= 0.02):
            continue
        text = f"{line['name'] if line else ''}: {_what(r)}, {when['words']}.".lstrip(": ")
        phase = re.match(r"Phase [\d/ab]+", r["title"] or "")
        brief = (f"{line['name'] if line else 'The company'}: " + (
            f"{phase.group(0)} result " if phase else "regulator's decision ") + when["words"] + ".")
        size = 0.0
        # A result worth under a two-hundredth of the price moves nothing a reader can use.
        if p and p.get("per_share") and p.get("rnpv_success") is not None and (
                p["rnpv_success"] != p["rnpv_failure"]) and abs(p["per_share"]) >= 0.005 * company["close"]:
            size = abs(p["per_share"])
            unit = p["per_share"] / (p["rnpv_success"] - p["rnpv_failure"])
            up = (p["rnpv_success"] - p["rnpv_now"]) * unit
            down = (p["rnpv_failure"] - p["rnpv_now"]) * unit
            odds = (p.get("p_gate_odds") or {}).get("short") or (
                f"{p['p_gate']:.0%}" if p.get("p_gate") else None)
            text += (f" Success would {'add' if up >= 0 else 'take'} {share(abs(up))} a share "
                     f"{'to' if up >= 0 else 'off'} our value, making it {share(company['value'] + up)}; "
                     f"failure would {'take' if down <= 0 else 'add'} {share(abs(down))} "
                     f"{'off' if down <= 0 else 'to'} it, making it {share(company['value'] + down)}.")
            brief += (f" Success makes our value {share(company['value'] + up)} a share, failure "
                      f"{share(company['value'] + down)}." if company["value"] + down > 0 else
                      f" Success {'adds' if up >= 0 else 'takes off'} {share(abs(up))} a share, failure "
                      f"{'takes off' if down <= 0 else 'adds'} {share(abs(down))}.")
            if odds:
                text += f" We put the chance of success at {odds}."
        rows.append((size, when, {"topic": "next", "key": f"cat:{r['id']}:{when['words']}", "day": None,
                                  "text": text, "source": when["source"], "url": when["url"],
                                  "press": False, "brief": brief, "size": round(size, 4)}))
    big = sorted(rows, key=lambda x: -x[0])[:3]
    soon = sorted(rows, key=lambda x: x[1]["last"])[:4]
    kept = []
    for row in sorted([*big, *soon], key=lambda x: x[1]["last"]):
        if row not in kept:
            kept.append(row)
    return [f for _, _, f in kept][:5]


# --- the company's own ----------------------------------------------------------------------

def results(conn, asset_id: int, today: dt.date) -> list:
    """What a drug's own trials have shown in the last year, newest first: (day, outcome, the
    sentence on file). The odds above a stage's usual rate come from these."""
    found, seen = [], set()
    for r in conn.execute(
            "SELECT r.outcome, r.event_date, r.evidence FROM catalyst_resolutions r"
            "  JOIN catalysts c ON c.id = r.catalyst_id AND c.status = r.outcome"
            " WHERE c.asset_id = ? AND c.catalyst_type NOT LIKE '%PDUFA%'"
            "   AND r.outcome IN ('met', 'missed') AND r.event_date >= ?"
            " ORDER BY r.event_date DESC, r.id DESC", (asset_id, _since(today, 365))):
        said = " ".join(re.sub(r"^https?://\S+:\s*", "", r["evidence"] or "").split())
        if said and said not in seen:
            seen.add(said)
            found.append((r["event_date"], r["outcome"], said))
    return found[:3]


def failed_in(conn, asset_id: int) -> set:
    """The diseases in which a drug's late trials missed and none has met: a rival's news there
    says little about it."""
    outcome = defaultdict(set)
    for r in conn.execute(
            "SELECT i.name, c.status FROM catalysts c"
            "  JOIN asset_indications ai ON ai.id = c.asset_indication_id"
            "  JOIN indications i ON i.id = ai.indication_id"
            " WHERE c.asset_id = ? AND c.status IN ('met', 'missed')", (asset_id,)):
        outcome[r["name"].casefold()].add(r["status"])
    return {name for name, ways in outcome.items() if ways == {"missed"}}


@functools.lru_cache(maxsize=1)
def _corrections() -> tuple:
    path = pathlib.Path(__file__).resolve().parent.parent / "data" / "press_corrections.csv"
    with open(path, newline="", encoding="utf-8") as f:
        return tuple((re.compile(r["match"].replace("'", "['’]"), re.I), r["instead"])
                     for r in csv.DictReader(f))


def corrected(text: str | None) -> str | None:
    """A trade press story with a claim known to be wrong put right (data/press_corrections.csv),
    so the claim never reaches a note."""
    for look, instead in _corrections() if text else ():
        text = look.sub(lambda _: instead, text)
    return text


def rounded(words: str) -> str:
    """A break-point as a reader would say it: 44% and not 43.90%, $3,890,000 and not $3,892,609."""
    def pct(m):
        x = float(m.group(1).replace(",", ""))
        return f"{x:,.0f}%" if abs(x) >= 20 else f"{x:.1f}%"

    def dollars(m):
        x = float(m.group(1).replace(",", ""))
        if m.group(2):
            return money(x)
        if x < 1000:
            return m.group(0)
        step = 10 ** (len(str(int(x))) - 3)
        return f"${round(x / step) * step:,.0f}"
    words = re.sub(r"(\d[\d,]*\.\d+)%", pct, words)
    return re.sub(r"\$(\d[\d,]*)(?!\.\d)(mm)?(?![\d,]*\d)", dollars, words)


def odds_basis(conn, asset_id) -> str:
    """Whether a drug's odds are the usual rate for its stage or a judgement on it, and the day
    they were last changed where the book says: what lets a note say they predate the news."""
    r = conn.execute("SELECT source, note FROM assumptions WHERE asset_id = ? AND key = 'pos'"
                     " AND scenario = 'base' ORDER BY updated_at DESC LIMIT 1", (asset_id,)).fetchone()
    if not r:
        return ""
    said = (" Those odds are the published success rate for its stage and disease area, not a judgement on "
            "this drug.") if re.match(r"published\b", r["source"] or "", re.I) else ""
    days = re.findall(r"\b(?:changed|added|stepped|set|restated|corrected|moved) (?:on )?(\d{4}-\d\d-\d\d)", r["note"] or "")
    return said + (f" They were last changed on {day_words(max(days))}." if days and said else
                   f" Those odds were last changed on {day_words(max(days))}." if days else "")


def _value(company: dict, conn=None, today: dt.date | None = None) -> list:
    close, value = company["close"], company["value"]
    out = [{"topic": "value", "key": "value", "day": company["close_date"], "press": False, "url": "",
            "source": "our valuation",
            "text": f"Our value is {share(value)} a share against a close of {share(close)} on "
                    f"{day_words(company['close_date'])}."}]
    for x in company["lines"][:5]:
        part = x["of_price"] or 0
        if part < 0.03 and out[1:]:
            break
        said = f"{x['name']} carries {share(x['per_share'])} of our value a share, {part:.0%} of the share price."
        if x["marketed"]:
            if x["peak_musd"]:
                said += f" We have its sales peaking at {money(x['peak_musd'])} in {x['peak_year']}."
            if x["loe_year"] and not x["loe_past"]:
                said += f" Its protection from copies ends in {x['loe_year']}."
        else:
            waiting = conn is not None and conn.execute(
                "SELECT 1 FROM catalysts WHERE asset_id = ? AND catalyst_type = 'PDUFA' AND status = 'pending'",
                (x["asset_id"],)).fetchone()
            said += (" It is under review by the regulator" if waiting else f" It is in {x['phase'] or 'development'}")
            said += f" and we put its approval odds at {x['pos']:.0%}."
            for day, outcome, line in results(conn, x["asset_id"], today) if conn is not None and today else ():
                said += (f" A trial {'met' if outcome == 'met' else 'missed'} its main goal, reported "
                         f"{day_words(day)}: \"{line[:260]}\"")
            said += odds_basis(conn, x["asset_id"]) if conn is not None else ""
            if x["peak_musd"]:
                said += f" If approved we have its sales peaking at {money(x['peak_musd'])} in {x['peak_year']}."
        out.append({"topic": "value", "key": f"line:{x['asset_id'] or x['name']}", "day": None,
                    "text": said, "source": "our valuation", "url": "", "press": False,
                    "brief": f"{x['name']} is the largest part of our value at {share(x['per_share'])} a share" + (
                        "." if x["marketed"] else f", with approval odds of {x['pos']:.0%}.")
                    if x["per_share"] > 0 else f"No product adds to our value of {share(value)} a share."})
    return out


def _levers(broken: dict | None) -> list:
    """Up to three inputs, one a product, each at the figure where our value meets the price."""
    import breakpoints
    out, seen = [], set()
    for lever in (broken or {}).get("levers") or []:
        if lever.get("break") is None or lever["key"] in ("wacc", "launch_rate") or (
                lever["key"] == "wacc_shift" and out):
            continue
        if lever["name"] in seen or lever["kind"] == "scale" and not lever.get("shown"):
            continue
        if lever["key"] == "pos" and lever["break"] > 1:
            continue
        # A price twenty times ours, or growth turned round, says only that no one input closes
        # the gap. It is arithmetic and not something a reader can weigh.
        if lever["key"] != "wacc_shift" and not (
                lever["model"] and 1 / 3 <= lever["break"] / lever["model"] <= 3):
            continue
        seen.add(lever["name"])
        exact = [breakpoints._value_words(lever, lever[k]) for k in ("model", "break")]
        ours, need = [rounded(x) for x in exact]
        if ours == need:
            ours, need = exact
        out.append({"topic": "lever", "key": f"lever:{lever['name']}:{lever['key']}", "day": None,
                    "text": f"With nothing else changed, our value meets the share price if "
                            f"{breakpoints._subject(lever)} is {need}. We use {ours}.",
                    "brief": f"Our value meets the share price if {breakpoints._subject(lever)} is {need}, "
                             f"where we use {ours}.",
                    "source": "our valuation", "url": "", "press": False})
        if len(out) == 3:
            break
    for g in (broken or {}).get("groups") or []:
        if g.get("kind") == "mechanism" and g.get("if_all_fail") is not None:
            out.append({"topic": "lever", "key": f"group:{g['group']}", "day": None,
                        "text": f"{g['group']}: if every one of them still in development failed, our "
                                f"value would be {share(g['if_all_fail'])} a share.",
                        "source": "our valuation", "url": "", "press": False})
    return out


def _moves(company: dict, m: dict | None) -> list:
    if not m:
        return []
    def went(x):
        return f"{'fell' if x < 0 else 'rose'} {abs(x):.1%}"
    fund = FUNDS[0] if not any(x["marketed"] and (x["of_price"] or 0) > 0.05 for x in company["lines"]) else FUNDS[1]
    f = m["funds"][fund[0]]
    said = f"{company['name']} shares {went(m['d1'])} on {day_words(m['day'])}"
    said += f", when {fund[1]} {went(f['d1'])}." if f["d1"] is not None else "."
    said += f" Over the month from {day_words(m['from21'])} they {went(m['d21'])}"
    said += f"; the fund {went(f['d21'])}." if f["d21"] is not None else "."
    if abs(m["big"]["move"]) >= max(BIG_MOVE, 3 * m["habit"]) and m["big"]["day"] != m["day"]:
        said += f" The largest day was {day_words(m['big']['day'])}, when they {went(m['big']['move'])}."
    brief = (f"The shares {went(m['d1'])} on {short_day(m['day'])} and "
             f"{'are down' if m['d21'] < 0 else 'are up'} {abs(m['d21']):.1%} over the month.")
    return [{"topic": "move", "key": f"move:{company['ticker']}:{m['day']}", "day": m["day"], "text": said,
             "brief": brief,
             "source": "share prices", "url": "", "press": False}]


def _news(conn, ticker: str, company: dict, news: dict, today: dt.date, get=None) -> list:
    out = []
    for e in news.get(ticker, []):
        age = (today - dt.date.fromisoformat(e["day"])).days
        if age > NEWS_DAYS or len(out) >= 7:
            break
        said = f"On {day_words(e['day'])}: {e.get('headline') or e['text']}"
        if e.get("headline"):
            said += f" ({e['text']})"
        body = e["quote"] if e["press"] else (read(conn, e, get) if age <= 14 else None) or e.get("quote")
        if body:
            said += (f" {body[:500]}" if e["press"] else f" The {e['source']} says: \"{body}\"")
        amounts = []
        own = not e["press"] or f"({ticker})" in e["text"].split(":")[0]
        if company.get("shares") and own and e.get("among", 1) <= 2:
            for m in list(_AMOUNT.finditer(f"{e['text']} {e.get('quote') or ''}"))[:2]:
                n = float(m.group(1).replace(",", "")) * (
                    1000 if m.group(2).lower() in ("billion", "bn", "b") else 1)
                each = n * 1e6 / company["shares"]
                if company["close"] and each / company["close"] >= 0.005:
                    amounts.append(f"{m.group(0)} is {share(each)} a share of {company['name']}, "
                                   f"{each / company['close']:.0%} of the share price.")
        if amounts:
            said += " " + " ".join(dict.fromkeys(amounts))
        head = e.get("headline") or e["text"]
        if e["source"] == "SEC filing":
            # A filing's title says only which box was ticked. Its first dated sentence is the news.
            told = re.search(r"\b(?:On|Effective|In) (?:the )?(?:" + _MONTH + r")[^.]*?\b\d{4}\b.{20,}?"
                             r"(?<=[a-z)\"]{2}\.)(?=\s|$)", _LEGAL.sub("", body or ""))
            head = told.group(0) if told else ""
            head = re.sub(r"\s*\((?:the |collectively|\"|\u201c)[^)]*\)", "", head)
        out.append({"topic": "news", "key": e["key"], "day": e["day"], "text": said, "own": own,
                    "brief": f"{clause(head)} ({short_day(e['day'])})." if head else "",
                    "source": e["source"], "url": e["url"], "press": e["press"]})
    return out


def gather(conn, ticker: str, book: dict, *, cards: dict, stakes: dict, broken: dict | None,
           news: dict, move: dict, today: dt.date, car_t: set | None = None, get=None) -> list:
    """The company's facts in the order the model reads them, each with its id. Everything
    slow (the valuation, the break-points, the drug cards) is handed in."""
    company = book[ticker]
    if not company.get("ok") or not company.get("close"):
        return []
    car_t = car_t_autoimmune(conn) if car_t is None else car_t
    facts = [*_value(company, conn, today), *_levers(broken), *_moves(company, move.get(ticker)),
             *_news(conn, ticker, company, news, today, get)]
    holds = {}
    for r in clinical_holds.in_force(today).values():
        if r["ticker"] == ticker:
            holds.setdefault(r["asset"], r)
    for asset, r in holds.items():
        facts.append({"topic": "news", "key": f"hold:{asset}:{r['placed_on']}", "day": r["placed_on"],
                      "text": f"{asset} has been on an FDA clinical hold since {day_words(r['placed_on'])}: "
                              f"\"{r['quote'][:400]}\"", "source": "SEC filing", "own": True,
                      "brief": f"{asset} has been on an FDA clinical hold since {day_words(r['placed_on'])}.",
                      "url": r.get("source_url") or "", "press": False})
    facts += others(conn, ticker, book, cards, news, move, today, car_t, get)
    facts += sold(ticker, book, cards)
    facts += ahead(conn, ticker, company, stakes, today)
    for i, f in enumerate(facts, 1):
        f["id"] = f"F{i}"
    return facts


def with_levers(facts: list, broken: dict | None) -> list:
    """The same facts with the break-points in their place, numbered again."""
    at = next((i for i, f in enumerate(facts) if f["topic"] not in ("value", "lever")), len(facts))
    out = [*(f for f in facts[:at] if f["topic"] == "value"), *_levers(broken), *facts[at:]]
    for i, f in enumerate(out, 1):
        f["id"] = f"F{i}"
    return out


def news_since(facts: list, since: str) -> list:
    """The facts that are new since a day: what decides whether a note is written again."""
    return [f for f in facts if f["topic"] in ("news", "others") and f.get("day")
            and f["day"] >= since and not f["key"].startswith("move:")]


def dump(facts: list) -> str:
    """The facts as the model reads them."""
    heads = {"value": "What our value rests on", "lever": "What would close the gap to the price",
             "move": "The share", "news": "The company's own news", "next": "Dates ahead",
             "others": "Connected companies and drugs"}
    out = []
    for topic, head in heads.items():
        rows = [f for f in facts if f["topic"] == topic]
        if rows:
            out.append(f"## {head}")
            out += [f"[{f['id']}]{' (trade press only)' if f['press'] else ''} {f['text']}" for f in rows]
    return "\n".join(out)


def as_json(facts: list) -> str:
    return json.dumps(facts, ensure_ascii=False)
