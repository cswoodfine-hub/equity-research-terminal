"""The Universe tab's board, as the one payload its frame draws.

``GET /universe/command`` holds the group's week; the readouts come from each company's
``/catalysts/stakes`` and the runways from ``/runway``. This module puts the three into the
shape ``components/universeboard`` reads, worded by ``universe_cc``'s own rules so a story
reads the same here as in the feed it came from. Pure: nothing is fetched, and no figure is
worked out beyond a stake's two sides, which are the stake times the odds on either side.

The payload, by key:

``order``       the group, largest first
``cos``         one record a company: price, moves, our value, the street's, score, next event
``dates``       the closes' days; each company's ``cl`` ends on the last of them
``stakes``      the priced readouts and decisions ahead, one a drug and gate
``stories``     the week's ranked stories, then the sector's where they run out
``sector``      the pulse's items, for the sector panel and a story's text
``reads``       the morning read by day
``approvals``   the year's FDA approvals
"""

from __future__ import annotations

import datetime as dt
import re

import universe_cc as UC
import watch_view as WV

# A name the sources write out in full, by the short one its own company uses.
SHORT_NAMES = {
    "31-valent pneumococcal conjugate vaccine": "VAX-31",
    "cemacabtagene ansegedleucel": "Cema-cel",
    "nexiguran ziclumeran": "Nex-z",
    "lonvoguran ziclumeran": "Lonvo-z",
}
# Words a registry title leaves where its drug should be.
_NOT_A_NAME = re.compile(r"^(also known as|randomi[sz]ed|biological|drug)\b", re.I)
_CODE = re.compile(r"\(([A-Z]{2,6}-?\d{2,5}[A-Z]?)\)")
_KNOWN_AS = re.compile(r"^also known as ([^)\s]+)\)?$", re.I)


def _round(value, places=4):
    return None if value is None else round(value, places)


def drug_name(name: str | None) -> str:
    """A drug as a card prints it: the short name its company uses, else its code where the
    written name is long, else the name with its first letter raised."""
    text = re.sub(r"[®™]", "", str(name or "")).strip()
    text = re.sub(r"^(?:Drug|Biological):?\s+", "", text)
    known = _KNOWN_AS.match(text)
    if known:
        return known.group(1)
    plain = re.sub(r"\s*\(.*", "", text).strip() or text
    if plain.lower() in SHORT_NAMES:
        return SHORT_NAMES[plain.lower()]
    code = _CODE.search(text)
    if code and len(plain) > 16:
        return code.group(1)
    if plain.isupper() and len(plain) > 4 and not re.search(r"\d", plain):
        plain = plain.title()
    return plain[:1].upper() + plain[1:]


# ---- the readouts ahead -------------------------------------------------------------------
def odds_at_gate(stake: dict) -> float | None:
    """The chance the gate is passed: the gate's own, or the one its three stated values
    imply where it carries none. None where neither can be read."""
    if stake.get("p_gate") is not None:
        return stake["p_gate"]
    won, lost, now = (stake.get(k) for k in ("rnpv_success", "rnpv_failure", "rnpv_now"))
    if None in (won, lost, now) or won <= lost or not lost <= now <= won:
        return None
    return (now - lost) / (won - lost)


def stakes(ticker: str, price, read: dict | None) -> list[dict]:
    """A company's priced events as shares of today's price: what our value gains if the
    study works (``w``) and loses if it fails (``f``). The soonest stands for a drug that
    meets the same gate twice."""
    rows = []
    for x in (read or {}).get("priced") or []:
        swing, odds = x.get("per_share"), odds_at_gate(x)
        date = x.get("guided_date") or x.get("expected_date")
        if not swing or swing < 0 or not price or odds is None or not date:
            continue
        rows.append({
            "t": ticker, "id": x.get("id"), "a": drug_name(x.get("asset_name")), "d": date,
            "g": x.get("gate_label") or "", "p": round(odds, 3),
            "implied": x.get("p_gate") is None,
            "w": round(swing * (1 - odds) / price, 4), "f": round(-swing * odds / price, 4),
            "wu": round(swing * (1 - odds), 2), "fu": round(-swing * odds, 2),
            "ty": x.get("catalyst_type") or "", "src": x.get("source_url"),
            "ttl": x.get("title") or "", "co": bool(x.get("guided_date"))})
    first: dict = {}
    for row in sorted(rows, key=lambda r: r["d"]):
        first.setdefault((row["a"], row["g"]), row)
    return list(first.values())


def event_names(events: list, reads: dict) -> dict:
    """{(ticker, the name an event or a story carries): the drug's name}, for the events
    whose registry title gave no drug. The catalyst's id ties an event to its priced drug."""
    drug, out = {}, {}
    for ticker, read in reads.items():
        for x in (read or {}).get("priced") or []:
            if x.get("asset_name"):
                drug[x.get("id")] = drug_name(x["asset_name"])
                # A dated story names itself from the title alone, conditions unread.
                read_as = _title_words(x.get("title"))
                if _NOT_A_NAME.match(read_as):
                    out[(ticker, read_as)] = drug[x.get("id")]
    for e in events or []:
        short = e.get("short") or ""
        if e.get("id") in drug and (_NOT_A_NAME.match(short)
                                    or e.get("short_basis") in ("condition", "title")):
            out[(e.get("ticker"), short)] = drug[e["id"]]
        elif _KNOWN_AS.match(short):
            out[(e.get("ticker"), short)] = drug_name(short)
    return out


def _title_words(title: str | None) -> str:
    """The two words a story takes from a registry title that names no drug."""
    said = re.sub(r"^Phase [\w/]+, ", "", title or "")
    return " ".join(said.split()[:2])


def _renamed(text, tickers, names):
    for (ticker, bad), good in names.items():
        if ticker in tickers and bad and _NOT_A_NAME.match(bad):
            text = str(text).replace(bad, good)
    return text


# ---- the companies ------------------------------------------------------------------------
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def decision_name(event: dict) -> str | None:
    """The drug a regulator is deciding on, where the event took the disease from its title:
    "CagriSema (cagrilintide) decision, obesity" was read as "obesity"."""
    found = re.match(r"(.+?)(?: \([^)]*\))? (?:PDUFA|decision)\b", event.get("title") or "")
    if event.get("regulatory") and found and event.get("short_basis") == "asset":
        return drug_name(found.group(1))
    return None


def _next(event, names, ticker):
    if not event:
        return None
    name = decision_name(event) or names.get((ticker, event.get("short") or ""))
    said = {**event, "name": name} if name else event
    return {"d": UC._event_date(event), "w": UC._event_words(said),
            "fda": bool(event.get("regulatory")), "iso": event["date"]}


def _on_days(closes: list, days: list) -> list:
    """A company's closes on the group's days, the last one carried over a day its market
    was shut, from the first day it traded."""
    held, out, i, last = closes or [], [], 0, None
    for day in days:
        while i < len(held) and held[i][0] <= day:
            last = held[i][1]
            i += 1
        if last is not None:
            out.append(round(last, 2))
    return out


def _news(p, t) -> list:
    """The company's own items: without a deal filed under it that its headline gives to
    another company, and with a day written as one."""
    wrong = [i.get("quote") or "" for i in p.get("week_items") or []
             if t in (i.get("tickers") or []) and another_buyer(i, p.get("companies") or {})]
    out = []
    for x in p["companies"][t].get("news") or []:
        party = re.search(r" with (\w+)", x["text"])
        if party and any(party.group(1) in quote for quote in wrong):
            continue
        out.append({"d": x["date"], "x": re.sub(
            r"\b\d{4}-(\d\d)-(\d\d)\b",
            lambda m: f"{int(m.group(2))} {_MONTHS[int(m.group(1)) - 1]}", x["text"])})
    return out[:3]


def _company(p, t, days, names, runway) -> dict:
    c = p["companies"][t]
    m, s = c.get("model") or {}, c.get("street") or {}
    week, rel = p.get("week") or {}, c.get("rel") or {}
    out = {
        "name": c.get("short") or t, "full": c.get("name") or t, "region": c.get("region"),
        "cap": _round(c.get("cap_usd_bn"), 3) or 0, "px": _round(c.get("price"), 2),
        "d1": _round(c.get("change_1d")), "w": _round(c.get("change_5d")),
        "m1": _round((rel.get("1m") or {}).get("own")),
        "m3": _round((rel.get("3m") or {}).get("own")), "y": _round(c.get("ttm_change")),
        "up": _round(m.get("upside")), "fwd": _round(m.get("forward_12m"), 2),
        "val": _round(m.get("value_today"), 2), "call": m.get("rating"),
        "state": m.get("state"), "tier": (m.get("tier") or {}).get("tier"),
        "st": _round(s.get("upside")), "sv": _round(s.get("value"), 2),
        "sb": [s.get("buy") or 0, s.get("hold") or 0, s.get("sell") or 0],
        "sl": s.get("low"), "sh": s.get("high"),
        "nw": len((week.get("news") or {}).get(t) or []),
        "news": _news(p, t),
        "rng": c.get("range_52w"), "cl": _on_days((p.get("closes") or {}).get(t), days),
        "nx": _next((week.get("next") or {}).get(t), names, t)}
    if runway:
        out["rw"] = {"m": _round(runway.get("runway_months"), 1), "cash": runway.get("available"),
                     "out": runway.get("cash_out")}
    return out


# ---- the week's stories -------------------------------------------------------------------
# What a story is, in one word, and its colour in the frame. The first that fits stands.
KINDS = (
    (r"approv", "Approval", "approval"), (r"financ|ipo", "Financing", "deal"),
    (r"deal|acqui", "Deal", "deal"), (r"readout|phase", "Trial", "trial"),
    (r"binary|FDA date", "FDA date", "fda"), (r"regul", "Regulator", "fda"),
    (r"reject", "Rejection", "fail"), (r"rates|market", "Market", "plain"),
    (r"mover", "Moves", "plain"), (r"label", "Labels", "plain"),
    (r"filing", "Filings", "plain"), (r"polic", "Policy", "fda"))
_COMMON = re.compile(r"^(includ|program|positiv|company|collabor|therapeut|approv|phase|"
                     r"announc|acqui)")


def kind_of(*said) -> tuple[str, str]:
    text = " ".join(str(s or "") for s in said)
    return next(((word, tone) for rule, word, tone in KINDS if re.search(rule, text, re.I)),
                ("News", "plain"))


def _trimmed(text: str) -> str:
    return re.sub(r",? (?:including|with|and|for|in|of)$", "", text or "")


def _telling(text: str) -> set:
    """The words of a headline that could tie it to another telling of the same story."""
    return {w for w in re.split(r"[^a-z0-9]+", (text or "").lower())
            if (len(w) > 6 or re.search(r"\d{3}", w)) and not _COMMON.match(w)}


def _said_elsewhere(head: str, tickers: list, sector: list) -> str:
    """The pulse's own sentence on a story one of its items also tells: the same company
    and at least two telling words in common."""
    words, best, shared = _telling(head), "", 1
    for x in sector:
        if set(x["tk"]) & set(tickers):
            n = len(words & _telling(x["full"]))
            if n > shared:
                best, shared = x["x"], n
    return best


def _plain_rows(rows) -> list:
    """A story's detail rows that are words; a row of drawn moves stays in the feed."""
    return [[str(k), str(v)] for k, v in rows or []
            if "[[" not in str(v) and "<" not in str(v)]


_BUYER = re.compile(r"\b([A-Z][\w&-]+)(?: [A-Z][\w&-]+)? (?:acquires|buys|to acquire|to buy)\b", re.I)


def another_buyer(item: dict, companies: dict) -> bool:
    """Whether a deal's own headline names another company of the group as the buyer. "Novo
    Nordisk Receives Glemway Approval as AstraZeneca Acquires Rhythm" was filed as Novo's."""
    if item.get("kind") != "deal":
        return False
    found = _BUYER.search(re.sub(r"^.* as (?=[A-Z])", "", item.get("quote") or ""))
    if not found:
        return False
    buyer = found.group(1).lower()
    of = {t for t, c in companies.items() if (c.get("short") or "").lower().split(" ")[0] == buyer}
    return bool(of) and not of & set(item.get("tickers") or [])


def _dollars(text) -> float | None:
    found = re.search(r"\$\s*([\d.,]+)\s*(bn|billion|m|mm|million)\b", str(text or ""), re.I)
    if not found:
        return None
    return float(found.group(1).replace(",", "")) * (1e9 if found.group(2)[0].lower() == "b" else 1e6)


def _figure(item: dict, feed: dict, tickers: list) -> tuple[str, str]:
    """A story's figure and the few words under it. A bare count or a missing figure is no
    figure: the card prints the day instead."""
    fig = str(feed.get("fig") or "")
    if re.fullmatch(r"\d*", fig) or not re.search(r"\d", fig):
        return "", ""
    if fig.endswith("%"):
        return fig, ("largest day" if item.get("kind") == "mover"
                     else f"{tickers[0]} on the day" if tickers else "")
    if item.get("kind") == "deal":
        upfront = (item.get("terms") or {}).get("upfront")
        if upfront and (_dollars(upfront) or 0) > (_dollars(fig) or 0):
            return upfront, "upfront"         # a total under its own upfront was misread
        return fig, "upfront" if feed.get("sub") == "upfront" else "deal size"
    return fig, "to go" if item.get("kind") == "binary" else str(feed.get("sub") or "")


_SOURCES = (("options record", "Our calendar, with the options market's price a day late"),
            ("/markets", "Market data"), ("/catalysts", "Our calendar"),
            ("prices", "Daily closes"), ("(deal)", "Our deal record"),
            ("readout", "Our trial record"), ("/", "Our change record"))


def source_words(src: str | None) -> str:
    """Where a story came from, for a reader: the feed names the read it was made from."""
    text = src or ""
    return next((words for sign, words in _SOURCES
                 if sign in text and (sign != "/" or text.startswith("/"))), text)


def sector(p) -> list[dict]:
    return [{"d": i.get("pulse_date"), "tier": i.get("tier"), "k": i.get("kind") or "",
             "h": _trimmed(UC.pulse_brief(i.get("headline"), i.get("kind"))),
             "full": i.get("headline") or "", "x": (i.get("detail") or "")[:420],
             "u": i.get("url"), "tk": i.get("tickers") or [],
             "co": (i.get("companies") or [])[:2],
             **dict(zip(("kw", "tone"), kind_of(i.get("kind"))))}
            for i in (p.get("sector") or {}).get("items") or []]


def stories(p, names: dict, wider: list) -> list[dict]:
    """The ranked week, then the sector's own stories it does not already tell. The week's
    counted record (filings, labels, studies due) is left to the feed's other views."""
    out = []
    for item in p.get("week_items") or []:
        if item.get("record") or another_buyer(item, p.get("companies") or {}):
            continue
        feed, tickers = UC.feed_item(p, item), item.get("tickers") or []
        head = _renamed(feed.get("head") or "", tickers, names)
        rows = _plain_rows(feed.get("rows"))
        brief = next((v for k, v in rows if k == "In brief"), "")
        brief = brief or _said_elsewhere(head, tickers, wider)
        if not brief and item.get("kind") in ("market", "mover"):
            brief = ". ".join(f"{k}: {v}" for k, v in rows[:1 if item["kind"] == "market" else 2])
        word, tone = kind_of(item.get("kind"), feed.get("tag"))
        fig, sub = _figure(item, feed, tickers)
        out.append({"b": _trimmed(_renamed(UC.brief(item), tickers, names)), "full": head,
                    "tk": tickers, "d": item.get("date"), "kw": word, "tone": tone,
                    "fig": fig, "sub": sub, "x": brief,
                    "rows": [[k, _renamed(v, tickers, names)] for k, v in rows[:8]],
                    "src": source_words(feed.get("src")), "url": feed.get("url")})
    told, parties = {s["b"] for s in out}, [set(s["tk"]) for s in out if s["tk"]]
    for i, x in enumerate(wider):
        if x["h"] in told or (x["tk"] and set(x["tk"]) in parties):
            continue
        out.append({"b": x["h"], "full": x["full"], "tk": x["tk"], "d": x["d"], "kw": x["kw"],
                    "tone": x["tone"], "fig": "", "sub": "", "x": x["x"], "rows": [],
                    "si": i, "src": "Daily pulse (AI summary)", "url": x["u"]})
    return out[:24]


# ---- every story of a day -----------------------------------------------------------------
# A story's kind on Key insights, in the word and colour this board uses, and the order a
# day's list takes: what can move a share first, an appearance at a conference last.
DAY_KINDS = {
    "Approval": ("Approval", "approval"), "Turned down": ("Rejection", "fail"),
    "Trial": ("Trial", "trial"), "Regulatory": ("Regulator", "fda"), "Deal": ("Deal", "deal"),
    "Results": ("Results", "plain"), "Pricing": ("Policy", "fda"), "Safety": ("Safety", "fail"),
    "People": ("People", "plain"), "Legal": ("Legal", "plain"), "Shares": ("Shares", "plain"),
    "News": ("News", "plain"), "Filing": ("Filing", "plain"), "Diary": ("Event", "plain")}
_DAY_ORDER = list(DAY_KINDS)
_FROM = {"Release": "release", "Filing": "filing", "FDA": "FDA", "Pulse": "pulse (AI)"}
# Words long enough to look like a drug's or a target's name, and are not.
_NOT_NAMES = {"development", "programme", "program", "product", "decision", "european", "commission",
              "meeting", "pivotal", "statement", "regulation", "disclosure", "announcement", "receives",
              "financial", "business", "holdings", "medicines", "priority", "investor", "conference",
              "healthcare", "completes", "completion", "acquisition", "acquires", "strategic",
              "collaboration", "collaborate", "licensing", "licenses", "exclusive", "partnership",
              "accelerated", "approximately", "including", "expanding", "pipeline", "provides",
              "reports", "leadership", "ongoing", "evaluating", "designation", "executive", "million",
              "billion", "upfront", "revenue", "guidance", "patient", "registrational", "significant"}
# A filing's heading that is only the form's own item names: it says that something was filed.
_ITEM = (r"(?:6-k|8-k|other events|regulation fd disclosure|material agreement signed|"
         r"director or officer change|results of operations|financial statements and exhibits|"
         r"completion of acquisition or disposition[^,;]*|unregistered sales? of equity[^,;]*|"
         r"amendments? to articles[^,;]*|submission of matters[^,;]*|shareholder vote[^,;]*)")
_BARE = re.compile(rf"^{_ITEM}(?:\s*[,;]\s*{_ITEM})*$", re.I)


def _names_in(words: set, company: str) -> set:
    """The words of a headline that name something: long or carrying a number, and neither
    everyday words nor the company's own name."""
    own = set(re.findall(r"[a-z0-9-]+", (company or "").lower()))
    return {w for w in words - _NOT_NAMES - own if len(w) > 6 or re.search(r"[a-z]-?\d", w)}


def _one_story(a: dict, b: dict) -> bool:
    """Whether two lines of one day tell the same story. One company: they share a name
    (Saphnelo, VX-670), or two telling words. Two companies: three telling words, and neither
    is a filing's heading or an appearance at a conference."""
    kinds, shared = {a["row"]["kind"], b["row"]["kind"]}, a["words"] & b["words"]
    if a["t"] == b["t"]:
        # A company puts out one release a story, so two releases are two stories.
        if "Diary" in kinds or ("Release" in a["from"] and "Release" in b["from"]):
            return False
        return bool(_names_in(shared, a["name"])) or len(shared - _NOT_NAMES) >= 2
    return len(shared) >= 3 and not kinds & {"Diary", "Filing"}


def _headline(text: str, filed: bool) -> str:
    text = re.sub(r"^(?:8-K|6-K)(?:/A)?:\s*", "", text)
    if filed and text.isupper():                    # a 6-K's cover is set in capitals
        text = text[:1] + text[1:].lower()
    return text


def _said(pulse: str) -> str:
    """A pulse line without the company it opens with, which the row names already."""
    text = re.sub(r"^[^:]{2,60}\([A-Z]{1,5}\)[^:]{0,40}:\s*(?=[A-Za-z])", "", pulse or "")
    text = re.sub(r"\s*\([A-Z]{1,5}\)", "", text)
    return text[:1].upper() + text[1:]


def _day_move(moves: list, day: str) -> float | None:
    """The shares on that day, or at the next session for a day the market was shut."""
    return next((m for d, m in moves or [] if d >= day), None)


def news_days(read: dict | None) -> list[dict]:
    """[{"d", "rows"}], oldest day first and every day of the fortnight in it: each covered
    company's stories, told once. The lines a company's page would keep (``ki_news``), made
    into stories as it makes them (``insights_view.news``), then a filing joined to the
    release it covers and one story told by two companies made one. A pulse story that names
    a covered company without being about it is listed once, under everyone it names.

    FDA's drug news feed is left out: it dates a page by its last edit, and on 29 December
    2026 it carried approvals of 2022 as that day's. A real approval comes with the company's
    own release, FDA's press release or the pulse."""
    if not read:
        return []
    import insights_view as IV
    import ki_news as KN
    names, moves, held, full = read.get("names") or {}, read.get("moves") or {}, {}, {}
    for r in read.get("news") or []:
        if r.get("source") == "fda_drugs" or _BARE.match(_headline(str(r.get("title") or ""), False)):
            continue
        held.setdefault(r["ticker"], []).append(r)
        full[(r["ticker"], r.get("url"))] = str(r.get("title") or "")
    by_day, led = {}, set()

    def add(t, x, tickers, about=True):
        said = [x] + x["also"]
        words = set().union(*(IV._tokens(full.get((t, q["url"])) or q["title"], t) for q in said))
        by_day.setdefault(x["date"], []).append({
            "t": t, "name": names.get(t) or "", "row": x, "words": words,
            "from": [q["from"] for q in said], "tk": tickers, "about": about,
            # The pulse says what happened where a release's title may only say "update".
            "pulse": next((full.get((t, q["url"])) or q["title"] for q in said
                           if q["from"] == "Pulse"), "")})

    for t, rows in held.items():
        kept = KN.relevant({"news": rows}, t, names.get(t) or "")
        led |= {r["url"] for r in kept if r["source"] == "pulse"}
        for x in IV.news(kept, t):
            add(t, x, [t])
    named: dict = {}
    for t, rows in held.items():
        for r in rows:
            if r["source"] == "pulse" and r["url"] not in led:
                named.setdefault(r["url"], [r, []])[1].append(t)
    for r, tickers in named.values():
        for x in IV.news([r], tickers[0]):
            add(tickers[0], x, tickers, about=False)
    first, last = dt.date.fromisoformat(read["from"]), dt.date.fromisoformat(read["to"])
    out = []
    for n in range((last - first).days + 1):
        day, told = (first + dt.timedelta(days=n)).isoformat(), []
        # A story is led by the line that says what it is; a filing's heading rarely does.
        for x in sorted(by_day.get(day) or [], key=lambda x: (x["row"]["kind"] == "Filing",
                                                              x["row"]["from"] == "Pulse")):
            same = next((y for y in told if _one_story(x, y)), None)
            if same is None:
                told.append(x)
                continue
            same["words"] |= x["words"]
            same["from"] += x["from"]
            same["pulse"], same["about"] = same["pulse"] or x["pulse"], same["about"] or x["about"]
            same["tk"] += [t for t in x["tk"] if t not in same["tk"]]
        drawn = []
        for x in told:
            r, (word, tone) = x["row"], DAY_KINDS.get(x["row"]["kind"], ("News", "plain"))
            said = [_FROM[k] for k in _FROM if k in x["from"]]
            title = _headline(r["title"], r["kind"] == "Filing")
            drawn.append({"kw": word, "tone": tone, "tk": x["tk"], "full": x["pulse"] or title,
                          "h": _said(x["pulse"]) or title,
                          "from": ", ".join(said), "u": r["url"],
                          # No move where the story is another company's.
                          "m": _day_move(moves.get(x["tk"][0]), day) if x["about"] else None,
                          "o": _DAY_ORDER.index(r["kind"]) if r["kind"] in DAY_KINDS else 99})
        drawn.sort(key=lambda r: (r["o"], -abs(r["m"] or 0), r["tk"][0]))
        out.append({"d": day, "rows": [{k: v for k, v in r.items() if k != "o"} for r in drawn]})
    return out


def _partial(p: dict, order: list) -> str:
    """What the top line says while the API is still valuing the group."""
    if p.get("complete", True):
        return ""
    ready = sum((p["companies"][t].get("model") or {}).get("state") != "not_computed" for t in order)
    return f"Still valuing the group, {ready} of {len(order)} ready."


# ---- the whole board ----------------------------------------------------------------------
def board(p: dict, reads: dict, runways: list, *, engine: str, waiting=(), watch=None,
          news=None) -> dict:
    """The frame's payload. ``reads`` is {ticker: its stakes read}; ``waiting`` names the
    companies whose stakes had not answered, which the readouts panel says. ``watch`` is the
    universe's calendar and ``news`` the fortnight's headlines; ``late`` names whichever of
    the two has not answered, so its panel never says that nothing is on file."""
    try:
        today = dt.date.fromisoformat(str((watch or {}).get("from") or p.get("today"))[:10])
    except ValueError:
        today = dt.date.today()
    order = [t for t in p.get("tickers") or [] if t in (p.get("companies") or {})]
    held = p.get("closes") or {}
    days = [d for d, _ in max((held.get(t) or [] for t in order), key=len, default=[])]
    ahead = [s for t in order
             for s in stakes(t, p["companies"][t].get("price"), reads.get(t))]
    names = event_names(p.get("events"), reads)
    runway = {r.get("ticker"): r for r in runways or []}
    wider, windows = sector(p), p.get("windows") or {}
    week, bench = p.get("week") or {}, p.get("bench_week") or {}
    return {
        "engine": engine, "focus": p.get("ticker"), "order": order,
        "cos": {t: _company(p, t, days, names, runway.get(t)) for t in order},
        "dates": days, "stakes": ahead, "waiting": sorted(waiting),
        "stories": stories(p, names, wider), "sector": wider,
        "reads": (p.get("sector") or {}).get("reads") or {},
        "bench": {"name": p.get("benchmark_symbol"), "week": _round(bench.get("change")),
                  "closes": [[d, _round(v, 2)] for d, v in p.get("benchmark") or []]},
        "market": [[d, _round(v, 2)] for d, v in p.get("market") or []],
        "starts": {"y": (windows.get("1y") or {}).get("first"),
                   "m3": (windows.get("3m") or {}).get("first"),
                   "m1": (windows.get("1m") or {}).get("first"), "w": bench.get("from")},
        "lead": {k: [_round(v.get("us_median")), _round(v.get("eu_median"))]
                 for k, v in (p.get("lead") or {}).items()},
        "approvals": [{"d": a["date"], "l": a["label"], "t": a["ticker"],
                       "k": a.get("application_type")}
                      for a in (p.get("lanes") or {}).get("approvals") or []],
        "since": p.get("week_since"), "until": week.get("to"),
        "closed": p.get("price_date"), "today": p.get("today"),
        "partial": _partial(p, order),
        "watch": WV.for_universe(watch, today), "days": news_days(news),
        "late": [k for k, v in (("watch", watch), ("news", news)) if v is None]}
