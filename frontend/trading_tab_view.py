"""What the Trading tab's board is given, built from the API's answers. Pure: no Streamlit
and no network, so each piece is tested on its own (backend/tests/test_trading_tab.py).

The drawing is ``components/tradingboard``; ``trading_tab_page`` makes the reads. Two kinds
of data go to the frame. The funnel, its record and one row a company cover the universe and
are the API's own answers (backend/opportunities.py, backend/trading_universe.py). A company
panel draws from that company's payload, which ``company`` builds here from the reads the
other tabs already make, so a figure on the board is the figure its own tab shows.

Every field is a read's own or worked out from the stored prices. Where a read has nothing
the field is null and the panel says so; where a read did not come back the panels built on
it are named in ``off``, so a gap in the reads is never drawn as a gap in the record.
"""

from __future__ import annotations

import calendar
import datetime as dt
import math
import re
import statistics

import insights_view as IV
import ki_news as KN
import price_tab_view as PV
import trading_view as TV

SESSIONS = 1320          # daily bars sent: a little over five years
YEAR = 252
AVERAGE = 20             # sessions behind a usual day's volume

# The board's panels: the name on each, its group in the Add panel menu, the company reads it
# cannot be drawn without, and where its figures come from, shown on its heading. The six that
# were on the tab before the board keep the ids they were saved under.
PANELS = {
    "funnel": ("From every company to an opportunity", "Opportunities", (),
               "Starts with every company covered and drops each that fails a step. Click a step to "
               "list who reached it. Closes against the sector fund, news and filings by date, our "
               "values, and the value recorded before each move."),
    "cases": ("What came through", "Opportunities", (),
              "Each company that passes every step: what the news did to the price, what we carry "
              "for the drug it names, and what speaks for and against. Shaded: the time since the news."),
    "moves": ("News moves that stopped short", "Opportunities", (),
              "Every other big move with news on file, how far it got and why it stopped. The news is "
              "matched by date, which is not proof of the cause."),
    "waiting": ("Waiting for news", "Opportunities", (),
                "Companies already 15% or more from our value with no news move to open a trade, and "
                "the next dated event that could cause one."),
    "record": ("Has this worked before?", "Opportunities", (),
               "The terminal's own signal test: bought or sold at the next close, against the biotech "
               "fund, after costs. The rules were written down before the test was run."),
    "check": ("Buy or sell?", "Opportunities", (),
              "The funnel's five steps for one company, and the prices at which buying or selling "
              "would open: 15% under and over our value today."),
    "price": ("Price", "Company", ("prices",),
              "Daily and five-minute prices from Yahoo as stored, with today's session over them while "
              "the market is open. Events from filings, FDA records and the deals list. Options from "
              "the daily record (MarketData.app). Our 12-month target; analysts' from Nasdaq and Yahoo."),
    "fundamentals": ("Fundamentals", "Company", ("report", "street", "cashflow", "runway"),
                     "Company filings, the street's estimates as stored, and our cash and exclusivity reads."),
    "news": ("News", "Company", ("news",),
             "Company releases, filings, the trade press and the daily pulse (an AI summary). The share's "
             "move that day is worked out from the stored closes."),
    "next": ("Next events", "Events", ("events", "stakes"),
             "The catalyst calendar, the odds behind our value, and the daily options record. A dot: "
             "nothing on file. Nil: options price no more than the share's ordinary days."),
    "trades": ("How it trades", "Company", ("prices",),
               "Worked out from the stored daily prices and volumes. Beta against its home market."),
    "positioning": ("Who holds it", "Company", ("holders", "insiders"),
                    "SEC Form 13F, filed up to 45 days after the quarter, and Form 4. Managers over the "
                    "reporting threshold only."),
    "ask": ("Ask", "Ask", (),
            "A language model answers from the terminal's own reads and lists each one. It is told which "
            "panels are open, by name, and not what they show. It changes nothing."),
    "impact": ("What each event could do", "Events", ("events", "stakes"),
               "Our odds, what the options price (purple), where the share went after past results that "
               "worked (green) or failed (red) at companies of this size, and the change in our value."),
    "like": ("Past results like these", "Events", ("ranges",),
             "Real results at companies of a similar size and the share's move that day, each linked to its release."),
    "options": ("What the options price, day by day", "Events", ("implied",),
                "The daily options record, kept since 1 December 2026. Each line is one expiry and covers "
                "everything due by then, less the share's ordinary days."),
    "cash": ("Cash and the events it reaches", "Events", ("runway",),
             "Latest balance sheet and twelve months of cash use from filings; the raise rate from "
             "comparable cases on file."),
    "results": ("Latest results", "Results", ("report",),
                "The results release and filing, against the street's figures as stored from Nasdaq."),
    "four": ("Last four results", "Results", ("report",),
             "Earnings against the street each quarter, with the share's move under it."),
    "days": ("Largest days of the year", "Results", ("prices", "price events"),
             "Stored daily closes against the sector fund. What was on file is matched by date to filings, "
             "readouts, deals and news; it is not proof of the cause."),
    "trend": ("Growth and margin", "Results", ("quarterly", "annual"),
              "Company filings. Bars are sales growth on a year, the line net margin. Values beyond 120% "
              "are drawn at the edge."),
    "growth": ("Growth read", "Results", ("swing", "growth"),
               "The Strategy read and our exclusivity dates."),
    "filings": ("Filings", "Results", ("filings",), "SEC EDGAR filing lists. Each opens the filing."),
    "compare": ("Against its peers", "Compare", (),
                "Stored daily closes, price only, dividends left out."),
    "peers": ("Peer table", "Compare", (),
              "Closes, filings, exclusivity dates, analysts' targets and our 12-month value, all as "
              "stored. Click a row to put it on the chart."),
    "buyouts": ("Buyouts and fit", "Compare", ("fit",),
                "The procurement lab: six yes or no conditions. A screen that has not been measured."),
}
# Not about one company, or the reader's own words: never named to the model.
UNNAMED = ("funnel", "cases", "moves", "waiting", "record", "ask")
# The panels a board saved on the older page can hold that go by another name here.
WAS = {"strategy_growth": "growth", "strategy_catalysts": "impact", "strategy_buyouts": "buyouts"}
MAX_PANELS = 12

_ROUTINE = re.compile(r"voting rights|further securities|director|holding", re.I)
_LATE = ("Phase 3", "Phase 2/3")


def registry() -> dict:
    return {key: {"n": name, "g": group, "s": source}
            for key, (name, group, _needs, source) in PANELS.items()}


def num(value):
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return value if ok else None


def rnd(value, places: int = 4):
    return None if num(value) is None else round(value, places)


def paid(price):
    """A price at the precision it is shown at: a share under a dollar keeps four places."""
    return rnd(price, 2 if (num(price) or 0) >= 1 else 4)


def _pick(row, *keys) -> dict:
    return {key: (row or {}).get(key) for key in keys}


# ---------------------------------------------------------------------------- the price

def daily(bars: list, sector: dict) -> list[list]:
    """Bars as ``[day, open, high, low, close, volume, the sector fund's close]``."""
    return [[b["as_of"][:10], paid(b.get("open")), paid(b.get("high")), paid(b.get("low")),
             paid(b["close"]), b.get("volume"), rnd(sector.get(b["as_of"][:10]), 2)]
            for b in bars if num(b.get("close")) is not None and b.get("as_of")][-SESSIONS:]


def whole(rows: list) -> list[list]:
    """The rows with every price on the bar, which is what a candle needs. A close with no
    range is drawn at the close, as the Price tab draws it."""
    return [[r[0]] + [r[4] if v is None else v for v in r[1:4]] + r[4:] for r in rows]


def five(bars: list) -> list[list]:
    """The last session's five-minute bars."""
    kept = [b for b in bars or [] if num(b.get("close")) is not None and b.get("as_of")]
    last = max((b["as_of"][:10] for b in kept), default="")
    return whole([[b["as_of"], paid(b.get("open")), paid(b.get("high")), paid(b.get("low")),
                   paid(b["close"]), b.get("volume")] for b in kept if b["as_of"][:10] == last])


def back(day: str, months: int = 0, days: int = 0) -> str:
    """The calendar day that many months and days before."""
    d = dt.date.fromisoformat(day[:10]) - dt.timedelta(days=days)
    year, month = divmod(d.year * 12 + d.month - 1 - months, 12)
    return dt.date(year, month + 1, min(d.day, calendar.monthrange(year, month + 1)[1])).isoformat()


SPANS = (("1 week", {"days": 7}), ("1 month", {"months": 1}), ("3 months", {"months": 3}),
         ("6 months", {"months": 6}), ("1 year", {"months": 12}))


def returns(rows: list) -> list[list]:
    """``[span, the share, the sector fund]`` price returns to the last bar, each from the
    last close on or before the day the span began. Null where the bars do not reach."""
    def one(column: int, since: str):
        seen = [r for r in rows if r[column] is not None]
        base = [r for r in seen if r[0] <= since]
        return rnd(seen[-1][column] / base[-1][column] - 1) if base and base[-1][column] else None
    if not rows:
        return []
    return [[name, one(4, back(rows[-1][0], **span)), one(6, back(rows[-1][0], **span))]
            for name, span in SPANS]


def trading(rows: list) -> dict:
    """How the share trades, from its own bars: the year's range, a normal day, volatility
    and a usual day's volume."""
    closes = [r[4] for r in rows]
    logs = [math.log(b / a) for a, b in zip(closes, closes[1:]) if a > 0 and b > 0]
    year, last = rows[-YEAR:], [r for r in rows[-AVERAGE:] if r[5]]

    def vol(n: int):
        return rnd(statistics.pstdev(logs[-n:]) * math.sqrt(YEAR)) if len(logs) >= n // 2 > 1 else None
    if not year:
        return {}
    high, low = max(year, key=lambda r: r[2]), min(year, key=lambda r: r[3])
    return {"range": {"hi": [high[0], high[2]], "lo": [low[0], low[3]]},
            "vol21": vol(21), "vol1y": vol(YEAR),
            "typ": rnd(statistics.median(abs(x) for x in logs[-YEAR:]), 5) if logs else None,
            "av": round(statistics.mean(r[5] for r in last)) if last else None,
            "dv": round(statistics.mean(r[5] * r[4] for r in last)) if last else None}


# --------------------------------------------------------------------------- the news

_FIRST = {"readout": 0, "results": 1, "approval": 2, "deal": 3}


def largest_days(rows: list, events: list, history: list, stories: list, filed: list,
                 shown: int = 12) -> list[dict]:
    """The year's largest days against the sector fund, each with what is on file for that
    day or the evening before it: an event the book dates, results, a story, a filing. ``why``
    is null where nothing is, and is never guessed at."""
    found = []
    for a, b in zip(rows[-YEAR:], rows[-YEAR:][1:]):
        move = b[4] / a[4] - 1
        fund = b[6] / a[6] - 1 if a[6] and b[6] else None
        found.append((abs(move - (fund or 0)), b[0], a[0], move, fund))
    reported = {h.get("reported_on"): num(h.get("move")) for h in history or []}
    out = []
    for _, day, before, move, fund in sorted(found, reverse=True)[:shown]:
        # A release after the close moves the next session, so a results day is the session
        # whose move the report itself records.
        results = [d for d, m in reported.items()
                   if d and m is not None and abs(m - move) < 2e-4 and before <= d <= day]
        near = [e for e in events if e["d"] == day and (e["k"] != "results" or results)] \
            or [e for e in events if before <= e["d"] < day and e["k"] != "results"]
        near = sorted((e for e in near if e["k"] != "loe"), key=lambda e: _FIRST.get(e["k"], 4))
        why = [_pick(e, "l", "k", "d", "u") for e in near[:2]]
        if results and not any(w["k"] == "results" for w in why):
            why = [w for w in why[:1] if w["k"] == "readout"]
            why.append({"l": "Quarterly results", "k": "results", "d": results[0], "u": None})
        if not why:
            told = [n for n in stories if n["date"] == day] \
                or [n for n in stories if before <= n["date"] < day]
            why = [{"l": n["title"], "k": "news", "d": n["date"], "u": n["url"]} for n in told[:1]]
        if not why:
            why = [{"l": f"{f[0]}: {f[2]}", "k": "filing", "d": day, "u": f[3]}
                   for f in filed if f[1] == day and not _ROUTINE.search(f[2])][:1]
        out.append({"d": day, "m": rnd(move), "s": rnd(fund), "why": why or None})
    return out


# ----------------------------------------------------------------------- what is ahead

def _study(row: dict) -> str:
    found = re.search(r"NCT\d{8}", f"{row.get('description') or ''} {row.get('nct_id') or ''}")
    return found.group(0) if found else ""


def stated_gates(stakes: dict | None) -> dict:
    """The stakes with the chance of success a gate priced on stated legs carries, which the
    read leaves to be worked out: the odds now against the odds after each side."""
    out = []
    for s in (stakes or {}).get("priced") or []:
        now, up, down = (num(s.get(k)) for k in ("pos_now", "pos_success", "pos_failure"))
        if num(s.get("p_gate")) is None and None not in (now, up, down) and up > down:
            s = {**s, "p_gate": max(0.0, min(1.0, (now - down) / (up - down)))}
        out.append(s)
    return {**(stakes or {}), "priced": out}


def calendar_items(context: dict | None, stakes: dict | None) -> list[dict]:
    """The company's dated events as the calendar gives them, which stops at a year, and the
    late-stage readouts and decisions the stakes read dates beyond it."""
    items = list(((context or {}).get("catalysts") or {}).get("items") or [])
    seen = {_study(it) for it in items} | {(it.get("title"), it.get("date")) for it in items}
    for s in ((stakes or {}).get("priced") or []) + ((stakes or {}).get("unpriced") or []):
        title, date = str(s.get("title") or ""), str(s.get("expected_date") or "")
        phase = (re.match(r"Phase [0-9/]+", title) or [""])[0]
        if (_study(s) or (title, date)) in seen or (title, date) in seen:
            continue
        if phase not in _LATE and "readout" in str(s.get("catalyst_type") or ""):
            continue
        items.append({"id": s.get("id"), "date": date, "date_precision": "month",
                      "date_confidence": s.get("date_confidence"), "kind": s.get("catalyst_type"),
                      "phase": phase or None, "title": title, "nct_id": _study(s) or None,
                      "asset": {"name": s.get("asset_name")} if s.get("asset_name") else None})
    return items


def options_on(ahead: list, stakes: dict | None, implied: list) -> list[dict]:
    """Each event ahead as the panels draw it, with the options market's figure where one is
    recorded for that very event (its title and day). Two studies of one drug in one month
    are one row, and the figure is the first's."""
    titles = {}
    for s in ((stakes or {}).get("priced") or []) + ((stakes or {}).get("unpriced") or []):
        titles.setdefault((s.get("expected_date"), str(s.get("asset_name") or "").lower()), s.get("title"))
    recorded = {(e["title"], e["expected_date"]): e["rows"][-1] for e in implied if e.get("rows")}
    out = []
    for n in ahead:
        title = titles.get((n["date"], str(n["name"] or "").lower())) or ""
        got = recorded.get((title, n["date"])) or {}
        quoted = got.get("quoted_at") or got.get("as_of")
        out.append({**_pick(n, "date", "when", "name", "stage", "what", "up", "down", "odds", "p", "phase"),
                    "title": title or n.get("what") or n["name"],
                    "opt": rnd(got.get("event_move")), "optAll": rnd(got.get("move")),
                    "optQ": quoted and quoted[:10], "optX": got.get("expiry")})
    return out


def option_paths(ahead: list, implied: list, today: dt.date, least: int = 2) -> list[dict]:
    """How the options' figure for each event has moved by the day it was read."""
    out = []
    for e in implied:
        rows = [[r["as_of"], rnd(r["event_move"])] for r in e.get("rows") or []
                if num(r.get("event_move")) is not None]
        if len(rows) < least or str(e.get("expected_date"))[:7] < today.isoformat()[:7]:
            continue
        name = next((f"{n['name']}, {n['stage']}" for n in ahead
                     if n["title"] == e["title"] and n["date"] == e["expected_date"]), None)
        out.append({"n": name or re.sub(r"^Phase (\S+), ", r"Ph \1: ", e["title"]),
                    "date": e["expected_date"], "x": e["rows"][-1]["expiry"], "r": rows})
    return out[:12]


# ------------------------------------------------------------------- who holds it, fit

def insider_dealing(payload: dict | None) -> dict | None:
    if not payload or payload.get("transactions") is None:
        return None
    coverage, other = payload.get("coverage") or {}, (payload.get("summary") or {}).get("other") or {}
    return {"from": coverage.get("earliest_filed") or payload.get("window_start"),
            "other": other.get("transactions"),
            "tx": [[x["transaction_date"], x["code"], rnd(x.get("shares"), 0), rnd(x.get("value"), 0),
                    x.get("owner"), x.get("role"), x.get("plan_10b5_1"), x.get("url")]
                   for x in payload["transactions"] if x.get("code") in ("P", "S")
                   and not x.get("superseded_by")]}


def holdings(payload: dict | None) -> dict | None:
    if not payload or not payload.get("available"):
        return None
    options = payload.get("options") or {}
    return {"period": payload.get("period"), "n": payload.get("holders"),
            "ch": payload.get("changes") or {},
            "top": [[x["manager"], x.get("share_of_outstanding"), x.get("change"),
                     x.get("change_shares"), x.get("previous_shares")]
                    for x in (payload.get("top") or [])[:10]],
            "put": {"s": (options.get("put") or {}).get("shares")},
            "call": {"s": (options.get("call") or {}).get("shares")}}


def fits(payload: dict | None, ticker: str, buyer: bool) -> list[dict]:
    """The companies that fit this one best, as a buyer or as the one bought."""
    return [{"name": p["target_name"] if buyer else p["acquirer_name"],
             "lead": p.get("lead") if buyer else None,
             "met": p.get("met") or {}, "count": p.get("count"), "cap": p.get("market_cap")}
            for p in ((payload or {}).get("best") or {}).get(ticker) or []]


def _of(theme: dict | None, ticker: str) -> list[dict]:
    return [r for r in (theme or {}).get("rows") or [] if r.get("ticker") == ticker]


# ------------------------------------------------------------------------- the company

def _by_quarter(statements: dict | None) -> list[list]:
    """``[quarter, sales, net result]``, oldest first."""
    income = ((statements or {}).get("statements") or {}).get("income") or {}
    lines = {line["key"]: [cell and cell.get("value") for cell in line["cells"]]
             for line in income.get("lines") or []}
    labels = [p["label"] for p in income.get("periods") or []]
    blank = [None] * len(labels)
    return [list(row) for row in zip(labels, lines.get("Revenues") or blank,
                                     lines.get("NetIncomeLoss") or lines.get("NetIncome") or blank)][::-1]


def off(got: dict, late, failed) -> dict:
    """{panel: "late" or "failed"} for each panel a read of its own did not come back for."""
    out = {}
    for panel, (_name, _group, needs, _source) in PANELS.items():
        missing = [n for n in needs if n in late or n in failed]
        if missing:
            out[panel] = "late" if any(n in late for n in missing) else "failed"
    return out


def company(ticker: str, name: str, engine: str, got: dict, today: dt.date, *, record=None,
            screen=None, sector=None, live=None, late=(), failed=(), ahead=None, losses=None,
            buyer: bool = False, whole_page: bool = True) -> dict:
    """One company's panels. ``got`` is its reads by name (``trading_tab_page.READS``),
    ``record`` its row of /comps/valuation, ``sector`` the sector fund's closes. ``ahead``
    and ``losses`` turn the calendar and the exclusivity record into the lists Key insights
    shows (the app's own functions, handed in). ``whole_page`` False is a price panel pinned
    to another company: its chart and nothing else."""
    prices, close = got.get("prices") or {}, None
    bars, session = PV.daily(prices, live or {})
    rows = whole(daily(bars, dict((sector or {}).get("points") or [])))
    close = rows[-1][4] if rows else None
    verdict = got.get("value") or {}
    rated = verdict.get("rating") if isinstance(verdict.get("rating"), dict) else {}
    street = ((record or {}).get("street") or {}).get("price_target") or {}
    events = [{"d": e["date"], "k": e["kind"], "l": e["label"], "t": e["text"], "u": e.get("url")}
              for e in (got.get("price events") or {}).get("events") or []
              if rows and e["date"] >= rows[0][0]]
    out = {"t": ticker, "name": name, "engine": engine, "cur": prices.get("currency") or "USD",
           "bm": "XLV" if engine == "pharma" else "XBI", "whole": whole_page,
           "daily": rows, "five": five(PV.price_chart.merge_live(
               (got.get("five") or {}).get("points") or [], ((live or {}).get("bars") or {}).get("5m") or [])),
           "status": PV.status(bars, session, live or {}), "events": events, "wins": returns(rows),
           # Our target is drawn where the page can call the share on it, as on Key insights.
           "ours": paid(rated.get("forward_12m")) if rated.get("ok") else None,
           "street": {"v": street.get("value"), "lo": street.get("low"), "hi": street.get("high"),
                      "as": street.get("as_of")},
           "next": [], "off": off(got, late, failed)}
    if not whole_page:
        return out

    moves = IV.share_moves(got.get("ranges"), "no answer" if "ranges" in failed else "")
    stakes = stated_gates(got.get("stakes"))
    implied = [e for e in (got.get("implied") or {}).get("events") or [] if e.get("rows")]
    due = ahead(calendar_items(got.get("events"), stakes), (got.get("programmes") or {}).get("programmes") or [],
                stakes, today, moves, close) if ahead else []
    due = options_on(due, stakes, implied)
    stories = IV.news(KN.relevant({"news": (got.get("news") or {}).get("news") or []}, ticker, name), ticker)
    stories = [_pick(n, "date", "title", "kind", "tone", "from", "url") for n in stories]
    filed = [[f["form_type"], f["filed_date"], f.get("title") or "", f.get("url")]
             for f in (got.get("filings") or {}).get("filings") or [] if f.get("filed_date")]
    report = got.get("report") or {}
    quarterly, annual = got.get("quarterly") or {}, got.get("annual") or {}
    themes = [(got.get(h) or {}).get("themes") or {} for h in ("swing", "growth")]
    runway = got.get("runway") or {}
    out.update(
        trading(rows), beta=((record or {}).get("market") or {}).get("beta"),
        big=largest_days(rows, events, report.get("history") or [], stories, filed),
        fund=[[group, tiles] for group, tiles in TV.fundamentals(
            today, report=got.get("report"), street=got.get("street"), cash=got.get("cashflow"),
            runway=got.get("runway"), screen=screen, relative=got.get("relative"), close=close,
            price_currency=prices.get("currency"))],
        quarters=_by_quarter(quarterly), trendQ=quarterly.get("trend") or [],
        trendA=annual.get("trend") or [],
        report=_pick(report, "report", "filed", "street", "guidance", "day", "drivers", "history", "verdict"),
        next=due, moves=moves, paths=option_paths(due, implied, today),
        news=[{**n} for n in stories], ins=insider_dealing(got.get("insiders")),
        hold=holdings(got.get("holders")),
        grow=next((r for t in themes for r in _of(t.get("growth"), ticker)), None),
        risk=next((r["risk"] for t in reversed(themes) for part in ("growth", "catalysts", "buyouts")
                   for r in _of(t.get(part), ticker) if r.get("risk")), None),
        lab=fits(got.get("fit"), ticker, buyer), side="acquirer" if buyer else "target",
        filings=filed, runway=runway if runway.get("runway_months") else None,
        loe=[_pick(x, "when", "name", "share") for x in (losses(got, today) if losses else [])[:8]])
    return out


# --------------------------------------------------------------------- the saved boards

def board_tree(layout: dict | None) -> dict | None:
    """A saved board as the frame lays it out: rows and columns of panels, each with its
    share of the space. A board saved here carries that tree; one saved on the older page has
    a list of panels on a grid, and its bands of rows become the tree's."""
    tree = (layout or {}).get("tree")
    if tree:
        return _known(tree)
    panels, seen = [], set()
    for i, p in enumerate((layout or {}).get("panels") or []):
        kind = WAS.get(p.get("panel"), p.get("panel"))
        if kind not in PANELS or (kind, p.get("ticker")) in seen:
            continue
        seen.add((kind, p.get("ticker")))
        panels.append((num(p.get("y")) or 0 if "y" in p else i, num(p.get("x")) or 0,
                       num(p.get("w")) or 6, num(p.get("h")) or 9,
                       {"p": kind, "c": p.get("ticker"), "o": {}}))
    bands: list[list] = []
    for panel in sorted(panels, key=lambda p: p[:2]):
        if bands and panel[0] < max(p[0] + p[3] for p in bands[-1]):
            bands[-1].append(panel)
        else:
            bands.append([panel])
    rows = [(max(p[3] for p in band),
             band[0][4] if len(band) == 1 else
             {"t": "r", "w": [p[2] for p in sorted(band, key=lambda p: p[1])],
              "k": [p[4] for p in sorted(band, key=lambda p: p[1])]}) for band in bands]
    if len(rows) < 2:
        return rows[0][1] if rows else None
    return {"t": "c", "w": [h for h, _ in rows], "k": [node for _, node in rows]}


def _known(node: dict) -> dict | None:
    """The tree less any panel this page does not have."""
    if "p" in node:
        return node if node["p"] in PANELS else None
    kept = [(w, k) for w, k in ((w, _known(k)) for w, k in zip(node["w"], node["k"])) if k]
    if len(kept) < 2:
        return kept[0][1] if kept else None
    return {"t": node["t"], "w": [w for w, _ in kept], "k": [k for _, k in kept]}


def leaves(node: dict | None) -> list[dict]:
    if not node:
        return []
    return [node] if "p" in node else [leaf for k in node["k"] for leaf in leaves(k)]


def saved_layout(tree: dict) -> dict:
    """What is kept for a board: its tree, and the plain list of panels beside it, which is
    what the store counts and the older page can still read."""
    return {"tree": tree, "panels": [{"panel": leaf["p"], "ticker": leaf.get("c")}
                                     for leaf in leaves(tree)]}


def showing(asked, ticker: str) -> list[dict]:
    """The panels open on the board, by kind and company, for the model to be told."""
    out = []
    for entry in asked if isinstance(asked, list) else []:
        panel = entry.get("p") if isinstance(entry, dict) else None
        if panel in PANELS and panel not in UNNAMED:
            out.append({"panel": panel, "ticker": TV.clean_ticker(entry.get("c")) or ticker})
    return out[:MAX_PANELS]


# ------------------------------------------------------------------------- the Ask box

def answers(turns: list) -> list[dict]:
    """The conversation as the panel draws it: each question, its answer or why there is
    none, and every read the answer was made from."""
    out = []
    for turn in turns or []:
        reads = []
        for step in turn.get("steps") or []:
            args = ", ".join(f"{k} {v}" for k, v in (step.get("args") or {}).items())
            said = (f"as of {step['as_of']}" if step.get("as_of") else "") if step.get("ok") \
                else f"not read: {step.get('error') or 'no answer'}"
            reads.append(" · ".join(x for x in (step.get("title"), args, said) if x))
        out.append({"q": turn.get("q") or "", "ok": bool(turn.get("ok")), "reads": reads,
                    "a": str(turn.get("answer") if turn.get("ok") else turn.get("reason")
                             or "The model returned nothing.")})
    return out
