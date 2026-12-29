"""The Trading tab's funnel: where news moved a price further than the book says it should.

Five yes or no steps over every covered company, each one a rule stated here and nowhere
else, so the page can show who falls out at each and why:

  1  a big move in the last 30 sessions: a one-day move less the sector fund's of at least
     2.5 times the share's own standard deviation over the 120 sessions before, and at
     least 3% (``big_move``)
  2  news on file that day, or after the close of the session before
  3  a value the model audit lets a page rate (``reliability``)
  4  the price at least 15% from that value, on the right side, both on today's value and
     on the value the book had recorded before the news (``model_calls``): a value that
     moved on the news itself is not a reason to trade against it
  5  the move a share larger than the whole value the book carries for the drug the news
     names, with at least half of the move still there

A fall that passes all five is a buying opportunity and a rise a selling one, on what the
book shows. It is a screen, not advice, and the record of the moves it starts from is
served beside it (``record``): since 2021 a fall or a rise on news has not paid by itself.
The rules are on the signals register (``data/signals.csv``: news_fall, news_rise,
priced_news_fall, priced_news_rise) and were written down before any result was seen.

Nothing here changes a value. A company's value is the one its own page shows, read from
the response cache; where the API has just started and that is not warm yet, the newest
recorded call stands in and the payload says it is not complete.
"""

from __future__ import annotations

import bisect
import collections
import datetime as dt
import math
import re
from zoneinfo import ZoneInfo

import db
import reliability

SESSIONS = 30            # how far back a move still counts
BASE = 120               # sessions the share's normal day is measured over
TIMES, FLOOR = 2.5, 0.03
GAP = 0.15               # how far the price has to stand from the value
LEFT = 0.5               # how much of the move has to be left
BARS = 45                # daily bars drawn beside each case
HORIZON = 21             # sessions the test is judged at
SINCE = "2021-03-01"     # where the stored prices give a full base for every rule

STEPS = ("companies covered", "a big move", "news that day", "a value we can rate",
         "15% or more from our value", "moved more than the news")

# Notices that are on file for a day and are not news about the business.
ROUTINE = re.compile(
    r"to present at|to participate|conference call|to host|webcast|investor conference|"
    r"director or officer|warning|^6-K|^8-K: (Other events|Regulation FD|Director)|"
    r"voting rights|holding|further securities|to report .*results|to announce|"
    r"chief .* officer|dividend increase|Co\., ?L|Private Limited|\d{6} - \d\d/", re.I)
_NEW_YORK = ZoneInfo("America/New_York")


# ---- the big move, one rule for the funnel and for its test ----

def big_moves(days: list, closes: list, sector: dict, first: int = BASE + 1):
    """[(i, move, abnormal, sd)] for each session ``i`` on or after ``first`` that is a big
    move. ``days`` are the share's sessions the sector fund also traded, ``sector`` its
    closes by day. The base is the 120 sessions before, never the day itself."""
    ab = [None]
    for i in range(1, len(days)):
        ab.append(closes[i] / closes[i - 1] - sector[days[i]] / sector[days[i - 1]])
    out = []
    if len(ab) <= BASE + 1:
        return out
    total = math.fsum(ab[1:BASE + 1])
    squares = math.fsum(v * v for v in ab[1:BASE + 1])
    for i in range(BASE + 1, len(ab)):
        sd = math.sqrt(max(0.0, squares / BASE - (total / BASE) ** 2))
        if i >= first and abs(ab[i]) >= max(FLOOR, TIMES * sd):
            out.append((i, closes[i] / closes[i - 1] - 1, ab[i], sd))
        gone = ab[i - BASE]
        total += ab[i] - gone
        squares += ab[i] * ab[i] - gone * gone
    return out


def _largest(days, closes, sector, first):
    """The largest abnormal move of the window against the size it needed, for a company
    with no big move: (day, abnormal, needed)."""
    ab = [closes[i] / closes[i - 1] - sector[days[i]] / sector[days[i - 1]]
          for i in range(1, len(days))]
    best = None
    for i in range(max(first, BASE + 1), len(days)):
        base = ab[i - 1 - BASE:i - 1]
        mean = math.fsum(base) / BASE
        sd = math.sqrt(math.fsum((v - mean) ** 2 for v in base) / BASE)
        need = max(FLOOR, TIMES * sd)
        got = ab[i - 1]
        if best is None or abs(got) / need > best[0]:
            best = (abs(got) / need, days[i], got, need)
    return best[1:] if best else None


# ---- the news of a day ----

def _after_close(stamp) -> bool:
    """Whether a time stamp is after New York's close. A release with no time on file is
    given the benefit: the date alone cannot say."""
    if not stamp:
        return True
    try:
        at = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return True
    if at.tzinfo is not None:
        at = at.astimezone(_NEW_YORK)
    return (at.hour, at.minute) >= (16, 0)


def news_for(items: list, before: str, day: str):
    """The story that best says why a share moved between the close of ``before`` and the
    close of ``day``: the briefing's own account first, then the company's or a
    regulator's words, a publication or a congress slot last. None where nothing is."""
    real = [n for n in items if n.get("title") and not ROUTINE.search(n["title"])]
    near = ([n for n in real if before < n["day"] <= day]
            or [n for n in real if n["day"] == before and n["source"] != "fda_drugs"
                and _after_close(n.get("ts"))])
    near.sort(key=lambda n: (n["source"] != "pulse",
                             bool(re.search("present|publish", n["title"], re.I)),
                             n["day"] != day))
    return near[0] if near else None


_WHO = re.compile(r"^[^:]{2,60}\([A-Z]{2,5}\)(?: / [^:]*?(?:\([A-Z]{2,5}\))?)?:?\s*")


def headline(title: str) -> str:
    """A story's title without the company's name in front or the share move at the end,
    which the page draws beside it."""
    said = re.sub(r"^Update: ", "", title or "")
    said = _WHO.sub("", said)
    said = re.split(r";\s+(?=[^;]*[-+−]\d)|;\s+shares\b", said)[0]
    said = re.sub(r"^\W+", "", said).strip().rstrip(".")
    return said[:1].upper() + said[1:]


# ---- the drug a story names ----

_DOSE = re.compile(r"\d+(\.\d+)?\s*(mg|mcg|ug|g|ml)\b", re.I)


def drug_names(conn) -> dict:
    """{lower-case name: [asset ids]}: every name the book holds for a drug, of any
    company, long enough to be found in a headline without catching a word."""
    out = collections.defaultdict(set)

    def put(name, asset):
        for part in re.split(r"\s*[;/]\s*|\s+\+\s+", str(name or "")):
            part = part.strip().lower()
            if len(part) >= 5 and not _DOSE.search(part) and not part.isdigit():
                out[part].add(asset)

    for r in conn.execute("SELECT id, generic_name, brand_name, internal_code FROM assets"):
        for name in (r["generic_name"], r["brand_name"], r["internal_code"]):
            put(name, r["id"])
    for r in conn.execute("SELECT internal_code, asset_id FROM asset_aliases"):
        put(r["internal_code"], r["asset_id"])
    return {k: sorted(v) for k, v in out.items()}


def _short_forms(text: str) -> list:
    """Hyphenated short names in a text, as (first part, last part): anito-cel, sac-TMT."""
    return [(a.lower(), b.lower()) for a, b in
            re.findall(r"\b([A-Za-z]{4,})-([A-Za-z]{3,})\b", text or "")]


def find_drugs(text: str, names: dict) -> list:
    """[(name, [asset ids])] for each drug a text names, in the order they appear."""
    low = (text or "").lower()
    hits = []
    for name, assets in names.items():
        at = low.find(name)
        if at < 0:
            continue
        end = at + len(name)
        if (at and low[at - 1].isalnum()) or (end < len(low) and low[end].isalnum()):
            continue
        hits.append((at, end, name, assets))
    for first, last in _short_forms(text):
        for name, assets in names.items():
            words = name.split()
            if (len(words) > 1 and words[0].startswith(first)
                    and (words[-1].startswith(last) or words[-1].endswith(last))):
                at = low.find(f"{first}-{last}")
                hits.append((at, at + len(first) + len(last) + 1, name, assets))
    hits.sort(key=lambda h: (h[0], -(h[1] - h[0])))
    out, reach = [], -1
    for at, end, name, assets in hits:
        if at >= reach:                       # a longer name covers the shorter inside it
            out.append((name, assets))
            reach = end
    return out


def shown_name(title: str, name: str, fallback: str) -> str:
    """The drug as the headline writes it: the brand in front of a bracketed name, else the
    headline's own spelling, else the book's name."""
    title = title or ""
    m = re.search(r"([A-Z][A-Za-z]{3,})[™®]?\s*\(([^)]*)\)", title)
    if m:
        inside = m.group(2).lower()
        if name in inside or any(name.startswith(a) for a, _ in _short_forms(m.group(2))):
            return m.group(1).capitalize() if m.group(1).isupper() else m.group(1)
    at = title.lower().find(name)
    if at >= 0:
        got = title[at:at + len(name)]
        return got.capitalize() if got.isupper() and got.isalpha() else got
    return fallback


# ---- the funnel ----

def _held(path: str, query: str = ""):
    import response_cache
    return response_cache.cached_json(path, query)


def _r(x, n=4):
    return None if x is None or not math.isfinite(x) else round(x, n)


def _money(x) -> str:
    return f"${abs(x):,.2f}"


def _values(conn, tickers, reader) -> tuple:
    """{ticker: {v, low, high, call, trust, tier, why}} and whether every one is the page's
    own. The newest recorded call stands in for a read the API has not warmed."""
    last = {r["ticker"]: r for r in conn.execute(
        """SELECT m.* FROM model_calls m JOIN (SELECT ticker, MAX(as_of) AS d
             FROM model_calls GROUP BY ticker) x ON x.ticker = m.ticker AND x.d = m.as_of""")}
    out, whole = {}, True
    for t in tickers:
        got = reader(f"/companies/{t}/fair-value", "rating_only=true") or reader(
            f"/companies/{t}/fair-value")
        tag = reliability.grade(t)
        row = {"v": None, "low": None, "high": None, "call": None, "trust": False,
               "tier": tag["tier"], "tier_label": tag["label"], "why": None}
        if got is not None:
            rated = got.get("rating") or {}
            row.update(v=rated.get("value_today") or got.get("equity_per_share"),
                       low=rated.get("low_today"), high=rated.get("high_today"),
                       call=rated.get("rating"), trust=bool(rated.get("rated")),
                       why=rated.get("not_rated"))
        elif t in last:
            whole = False
            r = last[t]
            v = r["value_today"] or r["fair_value"]
            share = r["c_share"] if "c_share" in r.keys() else None
            call = reliability.shown_call(r["rating"], v, r["price"], t, c_share=share)
            row.update(v=v, low=r["low_today"], high=r["high_today"], call=call,
                       trust=call is not None)
        else:
            whole = False
        if row["v"] is not None and row["v"] <= 0:
            row["trust"] = False
        out[t] = row
    return out, whole


def _recorded(conn, ticker: str) -> list:
    """[(price day, value)] the book had on file, oldest first. The first call made on a
    day's price is the one that stands: a later run over the same price can already hold
    the next day's news (Gilead's of 2026-12-21 was made again on the 23rd, after the
    approval of the 22nd, at 138 against 147)."""
    seen = {}
    for r in conn.execute("SELECT price_date, fair_value FROM model_calls WHERE ticker = ?"
                          " AND fair_value IS NOT NULL ORDER BY as_of", (ticker,)):
        seen.setdefault((r["price_date"] or "")[:10], r["fair_value"])
    return sorted(seen.items())


def _events_ahead(conn, company_id: int, today: str, n: int = 3) -> list:
    """The company's next dated events, soonest first: {d, a, w}. ``a`` is the drug, only
    where the company owns it, and ``w`` what happens. One on a named drug comes before a
    study the book ties to none, and either before a small study of a drug on sale."""
    rows = []
    for r in conn.execute(
            """SELECT k.title, k.catalyst_type AS kind, k.guided_date, k.expected_date,
                      COALESCE(a.brand_name, a.generic_name, a.internal_code) AS asset,
                      a.is_marketed AS sold
                 FROM catalysts k LEFT JOIN assets a
                   ON a.id = k.asset_id AND a.owner_company_id = k.company_id
                WHERE k.company_id = ? AND k.status = 'pending'""", (company_id,)):
        day = r["guided_date"] or r["expected_date"]
        if not day or len(day) < 4 or day[:10] < today[:len(day[:10])]:
            continue
        phase = re.match(r"Phase [0-9/]+", r["title"] or "")
        kind = (r["kind"] or "").lower()
        what = ("trial result" if "readout" in kind
                else "FDA decision" if "pdufa" in kind
                else "EMA decision" if "ema" in kind
                else "advisory committee" if "adcom" in kind else "event")
        # An early study of a drug already on sale moves nothing a reader would trade on.
        small = "readout" in kind and (r["sold"] or not r["asset"]) and not (
            phase and "3" in phase.group(0))
        rows.append((small, {
            "d": day[:10], "a": r["asset"],
            "w": f"{phase.group(0)} {what}" if phase and "readout" in kind else what}))
    rows.sort(key=lambda e: (e[0], e[1]["a"] is None, e[1]["d"], e[1]["a"] or "", e[1]["w"]))
    return [e for _, e in rows[:n]]


def off_value(side: str, price, value) -> bool:
    """Whether the price stands 15% or more from a value on the side a trade needs."""
    if value is None or value <= 0 or price is None:
        return False
    return price <= value * (1 - GAP) if side == "buy" else price >= value * (1 + GAP)


def _worth(conn, ticker, story, extra, names, own, reader) -> dict:
    """What the book carries for the drug a story names: {ok, name, worth, held, cold}.
    ``worth`` is a share, nil where the book carries nothing for it. A story that names
    no drug the book knows has nothing to set the move against."""
    named = find_drugs(headline(story["title"]), names)
    # A story often leads with a brand newer than the book. The other notices of the day
    # give the name it was tested under.
    if not named:
        for other in extra:
            named = find_drugs(other, names)
            if named:
                break
    if not named:
        return {"ok": False}
    board = reader(f"/companies/{ticker}/forecast-board", "")
    if board is None:
        return {"ok": False, "cold": True}
    rows = {a.get("asset_id"): a for a in board.get("assets") or []}
    lead, ids = named[0]
    mine = [i for i in ids if i in rows and rows[i].get("counted", True)]
    label = (rows[mine[0]].get("name") if mine else None) or lead
    return {"ok": True, "name": shown_name(story["title"], lead, label),
            "worth": math.fsum(rows[i].get("per_share") or 0.0 for i in mine),
            "held": bool(mine), "owned": any(i in own for i in ids)}


def _points(side, ticker, price, value, move, sotp, board, comp, ahead, year) -> tuple:
    """What speaks for the trade and what against it, each a sentence with its figure."""
    pro, con = [], []
    buy = side == "buy"
    if buy and value["low"] and price < value["low"]:
        pro.append(f"Below the low end of our range, {_money(value['low'])}.")
    if not buy and value["high"] and price > value["high"]:
        pro.append(f"Above the top of our range, {_money(value['high'])}.")
    if sotp and sotp.get("equity_per_share") is not None:
        ours = (((sotp.get("pipeline") or {}).get("per_share") or 0.0)
                + ((sotp.get("research") or {}).get("per_share") or 0.0))
        firm = sotp["equity_per_share"] - ours
        if buy and price < firm:
            pro.append(f"{_money(firm - price)} a share less than its marketed products and "
                       "balance sheet alone.")
        elif not buy and price > firm > 0:
            con.append(f"The price pays {_money(price - firm)} for drugs still in trials and "
                       "research, and they may do better than we say.")
    street = ((comp or {}).get("street") or {}).get("price_target") or {}
    if street.get("value"):
        gap = street["value"] / price - 1
        said = (f"The analysts' average target, {_money(street['value'])}, is "
                f"{abs(gap) * 100:.0f}% {'above' if gap > 0 else 'below'} the price.")
        if abs(gap) >= 0.05:
            (pro if (gap > 0) == buy else con).append(said)
    votes = street.get("ratings") or {}
    n = sum(v or 0 for v in votes.values())
    if n >= 3:
        for word, against in (("buy", not buy), ("sell", buy)):
            if (votes.get(word) or 0) * 2 > n:
                con.append(f"{votes[word]} of {n} analysts say {word}.") if against else (
                    pro.append(f"{votes[word]} of {n} analysts say {word}."))
    drift = price / move["p1"] - 1
    if not buy and drift >= 0.03:
        pro.append(f"Up a further {drift * 100:.1f}% since the news.")
    if buy and drift <= -0.03:
        pro.append(f"Down a further {-drift * 100:.1f}% since the news.")
    if year is not None and not buy and year >= 0.4:
        con.append(f"Up {year * 100:.0f}% in a year, and strong runs can last.")
    if year is not None and buy and year <= -0.3:
        con.append(f"Down {-year * 100:.0f}% in a year, and long falls can go on.")
    loe = ((comp or {}).get("healthcare") or {}).get("loe_share_5y")
    if loe is not None and loe >= 0.25:
        (con if buy else pro).append(
            f"{loe * 100:.0f}% of sales lose exclusivity within five years.")
    unnamed = ((board or {}).get("assumed") or {}).get("per_share")
    if unnamed is not None and buy and unnamed >= 0.1 * price:
        con.append(f"{_money(unnamed)} of our value is drugs not yet named.")
    if ahead:
        e = ahead[0]
        con.append(f"Next: {(e['a'] + ' ') if e['a'] else ''}{e['w']}, {_month(e['d'])}. "
                   "It can move the price either way.")
    return pro, con


def _month(d: str) -> str:
    y, m = (d + "-06")[:7].split("-")[:2] if len(d) >= 7 else (d[:4], None)
    return f"{'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[int(m) - 1]} {y}" \
        if m else y


def _stop(side, price, value, before) -> str:
    """Why a move stops at the fourth step, in words."""
    if value["v"] and abs(price / value["v"] - 1) < GAP:
        return "price within 15% of our value"
    if off_value(side, price, value["v"]):
        return ("no value on file from before the news" if before is None
                else "our value before the news did not agree")
    gap = abs(value["v"] / price - 1) * 100
    return (f"fell, but our value is still {gap:.0f}% lower" if side == "buy"
            else f"rose, but our value is still {gap:.0f}% higher")


def build(db_path=None, today: dt.date | None = None, reader=None) -> dict:
    """The funnel for every covered company. ``reader(path, query)`` gives a read the API
    has already made, or None; a test passes its own."""
    import engines
    reader = reader or _held
    today = (today or dt.date.today()).isoformat()
    conn = db.get_connection(db_path)
    try:
        companies = [dict(r) for r in conn.execute("SELECT id, ticker, name FROM companies")]
        home = engines.rule_home(db_path)
        values, whole = _values(conn, [c["ticker"] for c in companies], reader)
        comps = reader("/comps/valuation", "")
        whole = whole and comps is not None
        comps = {c["ticker"]: c for c in (comps or {}).get("companies") or []}
        names = None
        funds = {s: {r["d"]: r["close"] for r in conn.execute(
            "SELECT substr(as_of, 1, 10) AS d, close FROM benchmark_prices"
            " WHERE symbol = ? AND close IS NOT NULL", (s,))} for s in ("XLV", "XBI")}
        out, as_of = {}, None
        for c in companies:
            t = c["ticker"]
            fund = "XLV" if home.get(t) == "pharma" else "XBI"
            sector = funds[fund]
            bars = [dict(r) for r in conn.execute(
                """SELECT substr(as_of, 1, 10) AS d, open, high, low, close FROM prices
                    WHERE company_id = ? AND interval = '1d' AND close IS NOT NULL
                    ORDER BY as_of DESC LIMIT 300""", (c["id"],))][::-1]
            bars = [b for b in bars if b["d"] in sector]
            v = values[t]
            row = {"n": c["name"], "e": home.get(t), "bm": fund, "v": _r(v["v"], 2),
                   "px": None, "call": v["call"], "trust": v["trust"], "tier": v["tier"],
                   "why": v["why"], "mv": None, "big": None, "bars": [], "c": None,
                   "tg": (((comps.get(t) or {}).get("street") or {}).get("price_target")
                          or {}).get("value"),
                   "next": _events_ahead(conn, c["id"], today, 1)}
            out[t] = row
            if not bars:
                continue
            days, closes = [b["d"] for b in bars], [b["close"] for b in bars]
            price = closes[-1]
            as_of = max(as_of or days[-1], days[-1])
            row["px"] = _r(price, 2)
            first = max(BASE + 1, len(bars) - SESSIONS)
            moved = big_moves(days, closes, sector, first)
            if not moved:
                big = _largest(days, closes, sector, first)
                row["big"] = big and [big[0], _r(big[1]), _r(big[2])]
                continue
            items = [dict(r) for r in conn.execute(
                """SELECT substr(published_at, 1, 10) AS day, source, title, url,
                          published_ts AS ts FROM news
                    WHERE company_id = ? AND published_at >= ?""", (c["id"], days[first - 1]))]
            detail = {r["headline"]: r["detail"] for r in conn.execute(
                """SELECT p.headline, p.detail FROM pulse_items p
                     JOIN pulse_item_companies i ON i.item_id = p.id
                    WHERE i.company_id = ? AND p.pulse_date >= ?""",
                (c["id"], days[first - 1]))}
            recorded = _recorded(conn, t)
            tried = []
            for i, move, ab, sd in moved:
                side = "buy" if ab < 0 else "sell"
                was, now = closes[i - 1], closes[i]
                before = [x for d, x in recorded if d <= days[i - 1]]
                before = before[-1] if before else None
                story = news_for(items, days[i - 1], days[i])
                m = {"d": days[i], "p0": _r(was, 2), "p1": _r(now, 2), "m": _r(move),
                     "ab": _r(ab), "x": _r(abs(ab) / sd, 1) if sd else None, "side": side,
                     "why": story and headline(story["title"]),
                     "url": story and story["url"], "src": story and story["source"],
                     "det": story and detail.get(story["title"]), "bef": _r(before, 2),
                     "kept": _r((price - was) / (now - was)) if now != was else None,
                     "st": 1, "stop": None}
                tried.append(m)
                if not story:
                    m["stop"] = "no news on file that day"
                    continue
                m["st"] = 2
                if not v["trust"]:
                    m["stop"] = ("no value for this company" if v["v"] is None
                                 else "our value is below nil" if v["v"] <= 0
                                 else "our value is not reliable enough to rate")
                    continue
                m["st"] = 3
                if not (off_value(side, price, v["v"]) and off_value(side, price, before)):
                    m["stop"] = _stop(side, price, v, before)
                    continue
                m["st"] = 4
                if names is None:
                    names = drug_names(conn)
                    owners = collections.defaultdict(set)
                    for r in conn.execute("SELECT id, owner_company_id FROM assets"):
                        owners[r["owner_company_id"]].add(r["id"])
                same = [n["title"] for n in items
                        if n is not story and days[i - 1] <= n["day"] <= days[i]
                        and not ROUTINE.search(n["title"] or "")]
                worth = _worth(conn, t, story, same, names, owners[c["id"]], reader)
                whole = whole and not worth.get("cold")
                if not worth["ok"]:
                    m["stop"] = ("the value of its drugs is still being worked out"
                                 if worth.get("cold")
                                 else "the news names no drug we can size")
                    continue
                m["drug"], m["worth"] = worth["name"], _r(worth["worth"], 2)
                lost = abs(now - was)
                if lost <= max(worth["worth"], 0.0):
                    m["stop"] = (f"moved {_money(lost)}, and we carry {_money(worth['worth'])}"
                                 f" for {worth['name']}")
                    continue
                if m["kept"] is None or m["kept"] < LEFT:
                    m["stop"] = "most of the move has already gone back"
                    continue
                m["st"] = 5
            best = max(tried, key=lambda m: (m["st"], m["src"] == "pulse", m["x"] or 0))
            row["mv"] = best
            if best["st"] < 5:
                continue
            row["bars"] = [[b["d"]] + [_r(b[k], 2) for k in ("open", "high", "low", "close")]
                           for b in bars[-BARS:]]
            verdict = reader(f"/companies/{t}/forecast-verdict", "")
            whole = whole and verdict is not None
            year = closes[-1] / closes[-252] - 1 if len(closes) >= 252 else None
            pro, con = _points(best["side"], t, price, v, best, (verdict or {}).get("sotp"),
                               reader(f"/companies/{t}/forecast-board", ""), comps.get(t),
                               _events_ahead(conn, c["id"], today), year)
            worth = best["worth"] or 0.0
            row["c"] = {
                "h": best["why"], "ds": _r(best["p1"] - best["p0"], 2), "worth": worth,
                "wt": (f"Our whole value for {best['drug']} is {_money(worth)} a share."
                       if worth > 0 else
                       f"We carry nothing for {best['drug']}, so the news took nothing off "
                       "our value." if best["side"] == "buy" else
                       f"We carry nothing for {best['drug']}."),
                "pro": pro, "con": con}
        reached = [len(out)] + [sum(1 for r in out.values() if r["mv"] and r["mv"]["st"] >= k)
                                for k in (1, 2, 3, 4, 5)]
        waiting = []
        for t, r in out.items():
            if (r["call"] in ("Buy", "Strong buy", "Sell") and r["trust"] and r["px"]
                    and not r["c"]):
                side = "sell" if r["call"] == "Sell" else "buy"
                if off_value(side, r["px"], r["v"]):
                    waiting.append({"t": t, "n": r["n"], "px": r["px"], "v": r["v"],
                                    "side": side, "next": r["next"]})
        waiting.sort(key=lambda w: (w["side"] != "buy", -abs(w["v"] / w["px"] - 1), w["t"]))
        return {"as_of": as_of, "sessions": SESSIONS, "gap": GAP, "times": TIMES,
                "floor": FLOOR, "cnt": reached, "co": out, "wait": waiting,
                "complete": whole}
    finally:
        conn.close()


# ---- the test: does a move on news pay by itself ----

def _filed_days(conn) -> dict:
    """{company id: sorted days with something on file}: an 8-K or 6-K, a trial result, a
    US approval or a quarter's results. Headlines are left out: the book has kept them
    only since the middle of 2026."""
    out = collections.defaultdict(set)
    for sql in (
            "SELECT company_id AS c, filed_date AS d FROM filings"
            " WHERE form_type LIKE '8-K%' OR form_type LIKE '6-K%'",
            "SELECT company_id AS c, event_date AS d FROM trial_readouts"
            " WHERE outcome NOT IN ('none', 'duplicate')",
            "SELECT a.owner_company_id AS c, p.approval_date AS d FROM approvals p"
            " JOIN assets a ON a.id = p.asset_id WHERE p.region = 'US'",
            "SELECT company_id AS c, reported_on AS d FROM earnings_surprises"):
        for r in conn.execute(sql):
            if r["d"]:
                out[r["c"]].add(r["d"][:10])
    return {c: sorted(d) for c, d in out.items()}


def events(conn, kind: str, prices: dict | None = None) -> list:
    """The events of one registered rule: {company_id, day}. ``kind`` is news_fall,
    news_rise, priced_news_fall or priced_news_rise. The sector is XBI for every share,
    as the harness measures against it."""
    import signal_test
    prices = prices or signal_test.load_prices(conn)
    bench = {r["d"]: r["close"] for r in conn.execute(
        "SELECT substr(as_of, 1, 10) AS d, close FROM benchmark_prices"
        " WHERE symbol = 'XBI' AND close IS NOT NULL")}
    filed = _filed_days(conn)
    fall, priced = kind.endswith("fall"), kind.startswith("priced")
    value = {}
    if priced:
        for r in conn.execute(
                """SELECT c.id, m.price_date, m.price, m.fair_value FROM model_calls m
                     JOIN companies c ON c.ticker = m.ticker ORDER BY m.as_of DESC"""):
            if r["price"] and r["fair_value"] is not None:
                value[(r["id"], (r["price_date"] or "")[:10])] = r["fair_value"] / r["price"] - 1
    out = []
    for company, s in prices.items():
        kept = [(d, x) for d, x in zip(s["days"], s["close"]) if d in bench]
        days, closes = [d for d, _ in kept], [x for _, x in kept]
        on_file = filed.get(company) or []
        for i, _, ab, _sd in big_moves(days, closes, bench):
            if days[i] < SINCE or (ab < 0) != fall:
                continue
            j = bisect.bisect_left(on_file, days[i - 1])
            if j >= len(on_file) or on_file[j] > days[i]:
                continue
            if priced:
                gap = value.get((company, days[i]))
                if gap is None or (gap < GAP if fall else gap > -GAP):
                    continue
            out.append({"company_id": company, "day": days[i]})
    return out


RULES = (("news_fall", "outperform"), ("news_rise", "underperform"),
         ("priced_news_fall", "outperform"), ("priced_news_rise", "underperform"))


def record(db_path=None) -> dict:
    """How the moves the funnel starts from have gone since 2021, by the terminal's own
    harness (``signal_test.measure``): against XBI, beside other shares on the same day."""
    import benchmark_series
    import signal_test
    conn = db.get_connection(db_path)
    try:
        prices = signal_test.load_prices(conn)
        bars = benchmark_series.series(conn)
        bench = ([d for d, _ in bars], [c for _, c in bars])
        rows = {}
        for kind, side in RULES:
            found = events(conn, kind, prices)
            got = signal_test.measure(prices, bench, found, side=side, horizon=HORIZON) \
                if bench[0] else {}
            rows[kind] = {"events": len(found), "n": got.get("measured") or 0,
                          "on": _r(got.get("on_side_of_xbi")),
                          "pl": _r(got.get("placebo_on_side_of_xbi")),
                          "first": got.get("first"), "last": got.get("last"),
                          "passes": bool(got.get("passes_backtest")),
                          "verdict": got.get("verdict")}
        return {"horizon": HORIZON, "since": SINCE, "rules": rows}
    finally:
        conn.close()
