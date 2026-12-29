"""The Holdings tab in one read (docs/design/holdings.md): the account, its holdings with
their daily prices, the trades from the terminal and what the model says of each.

``build`` joins four reads the tab already had (``my_portfolio.mine`` and ``performance``,
``portfolio_history.build``, ``trade_journal.build``) and adds what a picture needs beside
them: each holding's closes since shortly before it was bought, the S&P 500 over the same
days in the holding's own currency, its week and month, the ticker it trades under now
(Trading 212 keeps old ones after a rename), PPH over each trade's days, the model's range
beside its 12-month value, and the week's changes for a covered company in plain words.

Prices come from the series ``portfolio_history`` has just fetched, so this asks Yahoo for
nothing twice. Nothing is stored or cached here and nothing is sent to the broker. A read
that fails leaves its part out: a holding with no matching price series keeps its Trading
212 figures and has no line.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import traceback
from zoneinfo import ZoneInfo

import db
import my_portfolio
import portfolio_history as PH
import trade_journal

LONDON = ZoneInfo("Europe/London")
BEFORE_DAYS = 45            # how much of a price is drawn before the first purchase
TRADE_BEFORE_DAYS = 21
WEEK_ITEMS = 4
_STOPPED = re.compile(r"terminated|suspended|withdrawn", re.I)


def _soft(read, *args, **kwargs):
    """A read that may fail without taking the page with it. The log says why."""
    try:
        return read(*args, **kwargs)
    except Exception:                                              # noqa: BLE001
        traceback.print_exc()
        return None


def _back(day: str, days: int) -> str:
    return (dt.date.fromisoformat(day) - dt.timedelta(days=days)).isoformat()


def _usd_per(currency: str | None, start: dt.date):
    """A function of a day: US dollars per unit of ``currency``, up to a constant (pence are
    read as pounds), since only its change is used."""
    unit = "GBP" if PH._norm_currency(currency) == "GBX" else currency
    if unit in (None, "USD"):
        return lambda day: 1.0
    rates = PH._fx_to_account(unit, "USD", start)
    return lambda day: PH._on(rates, day)


def _index(symbol: str, currency, start: dt.date):
    """A function of a day: the index's level in ``currency``, up to a constant."""
    series, _cur = PH.closes(symbol, start)
    usd = _usd_per(currency, start)

    def level(day):
        close, rate = PH._on(series, day), usd(day)
        return close / rate if close and rate else None
    return level


def _through(series: dict, price, today: dt.date) -> dict:
    """The closes with the live price as the last point: today's on a weekday, and in place
    of the last close at a weekend, when nothing has traded since."""
    if not series:
        return {}
    day = today.isoformat() if today.weekday() < 5 else max(series)
    out = {d: c for d, c in series.items() if d <= day}
    if price:
        out[day] = price
    return out


def _move(series: dict, price, day: str):
    was = PH._on(series, day) if series else None
    return price / was - 1 if was and price else None


def holding(row: dict, prices: dict, start: dt.date, today: dt.date) -> dict:
    """One holding as the page draws it."""
    symbol, closes = prices.get(row.get("t212_ticker")) or (None, {})
    price, value, cost = row.get("current_price"), row.get("value"), row.get("cost")
    opened = str(row.get("opened") or "")[:10] or None
    old = re.sub(r"[a-z]+$", "", (row.get("t212_ticker") or "").split("_")[0])
    now = (symbol or old).split(".")[0]
    series = _through(closes, price, today)
    points = []
    if series and opened:
        level = _index("^GSPC", row.get("currency"), start)
        base = level(opened)
        for day in sorted(d for d in series if d >= _back(opened, BEFORE_DAYS)):
            at = level(day)
            points.append([day, round(series[day], 4),
                           round(at / base, 4) if at and base else None])
    return {
        "t": now, "old": old if old != now else None, "n": row.get("name") or now,
        "cur": row.get("currency"), "q": row.get("quantity"), "avg": row.get("average_price"),
        "px": price, "op": opened, "val": value or 0.0, "cost": cost,
        "gain": value - cost if value is not None and cost is not None else None,
        "fx": row.get("fx_effect"), "ret": row.get("return"), "mkt": row.get("market"),
        "pick": row.get("pick"), "th": row.get("theme") or "Unclassified",
        "wk": _move(series, price, _back(today.isoformat(), 7)),
        "mo": _move(series, price, _back(today.isoformat(), 30)), "s": points}


# ---- what the model says ------------------------------------------------------------------
def model(conn, ticker: str) -> dict | None:
    """The newest recorded call on a company, a share: the price it was set against, the
    value in 12 months, the range today and the analysts' middle target."""
    row = conn.execute("SELECT * FROM model_calls WHERE ticker = ? ORDER BY as_of DESC LIMIT 1",
                       (ticker,)).fetchone()
    if row is None:
        return None
    call = my_portfolio._shown(dict(row), ticker)
    return {"asof": call["as_of"], "px": call["price"], "now": call["value_today"],
            "f12": call["forward_12m"], "lo": call["low_today"], "hi": call["high_today"],
            "tgt": call["target_mid"], "call": call["rating"] or "Not rated",
            "tier": call["tier"].get("label")}


def _marketed(conn, ticker: str) -> set:
    return {r[0] for r in conn.execute(
        """SELECT DISTINCT g.asset_name FROM gate_calls g JOIN assets a ON a.id = g.asset_id
            WHERE g.ticker = ? AND a.is_marketed = 1""", (ticker,))}


def gates(rows: list, marketed: set) -> list:
    """The results ahead that move the holding, with the stage each one decides."""
    out = []
    for g in rows:
        up, down = g.get("pass_adds"), g.get("miss_takes")
        if up is None and down is None:
            continue
        label = g.get("gate") or ""
        stage = re.search(r"Phase (\d)", label)
        out.append({"a": g.get("asset") or "", "d": g.get("date") or "", "o": g.get("odds"),
                    "p": f"Ph {stage.group(1)}" if stage else "FDA" if "FDA" in label else "",
                    "u": up, "m": down, "k": g.get("asset") in marketed})
    return out


def week(conn, feed: list, ticker: str, today: dt.date) -> dict:
    """The week's changes for one company: how many, and the few that say something, in the
    words the Universe tab uses. A stopped or slipped study is given its drug and stage in
    place of its registry number. An item off the daily pulse is marked as one, and is left
    out where the company's own release of the same event is there."""
    import universe_command as UC
    since = _back(today.isoformat(), my_portfolio.FLAG_DAYS)
    rows = UC._week_rows(feed, {ticker}, since, today.isoformat())
    said = []
    for r in rows:
        kind, high = r.get("change_type") or "", r.get("significance") == "high"
        text, _own = UC._row_text(r)
        if kind == "status_change":
            if not _STOPPED.search(text):
                continue
            text = _study(conn, text, lambda m: f": study {_STOPPED.search(m)[0].lower()}")
            tone = "down"
        elif kind == "date_slip":
            if not high:
                continue
            text = _study(conn, text, lambda m: ": study" + m.split(" completion", 1)[1])
            tone = "down"
        elif kind.startswith("pulse_"):
            if f"({ticker})" not in text.split(":")[0]:
                continue
            tone = "ai"
        elif UC._GRID_OF.get(kind) in ("deal", "result", "fda", "company"):
            if UC._routine_filing(r):
                continue
            tone = ""
            title = text.split(": ", 1)[-1]
            if title.isupper():                 # a 6-K's title is filed in capitals
                text = "Filed: " + title[:1] + title[1:].lower()
        else:
            continue
        if text:
            said.append({"d": UC._iso(r.get("date")), "x": text, "k": tone, "high": high})
    own = [UC._distinct_words(i["x"]) for i in said if i["k"] != "ai"]
    said = [i for i in said if i["k"] != "ai"
            or not any(len(w & UC._distinct_words(i["x"])) >= 2 for w in own)]
    said.sort(key=lambda i: i["d"] or "", reverse=True)
    said.sort(key=lambda i: (not i["high"], i["k"] == "ai"))
    kept = said[:WEEK_ITEMS]
    kept.sort(key=lambda i: i["d"] or "", reverse=True)
    return {"count": len(rows), "items": [{k: i[k] for k in "dxk"} for i in kept]}


def _study(conn, text: str, say) -> str | None:
    """A registry change with its drug, stage and disease for the study's number, or None
    where the book does not know which drug the study tests."""
    nct = re.match(r"NCT\d{8}", text)
    row = nct and conn.execute(
        """SELECT t.phase, t.conditions, COALESCE(a.brand_name, a.generic_name, a.internal_code) AS drug
             FROM trials t JOIN assets a ON a.id = t.asset_id WHERE t.nct_id = ?""",
        (nct[0],)).fetchone()
    if not row:
        return None
    stage = re.findall(r"\d", row["phase"] or "")
    about = f", Phase {'/'.join(stage)}" if stage else ""
    try:
        first = (json.loads(row["conditions"] or "[]") or [""])[0]
    except ValueError:
        first = ""
    if first:
        about += " in " + re.sub(r"\b[A-Z][a-z]+\b", lambda m: m[0].lower(), first)
    return f"{row['drug']}{about}{say(text)}"


# ---- the trades ---------------------------------------------------------------------------
def _clock(iso) -> str:
    try:
        at = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone(LONDON)
    except ValueError:
        return str(iso or "")
    return f"{at.day} {at:%b}, {at:%H:%M} UK"


def trade(e: dict, rows: list, today: dt.date) -> dict:
    """One entry of the journal with the price since, and PPH over the same days."""
    placed, latest = e["kind"] == "placed", e.get("latest") or {}
    fills = [f for f in e.get("fills") or [] if f.get("price") and f.get("at")]
    first = next((f for f in fills if f.get("side") == "buy"), None)
    entry = (first or {}).get("price") if placed else (e.get("reference") or {}).get("price")
    at = str(((first or {}).get("at") if placed else e.get("at")) or "")[:10]
    price, asof = latest.get("price"), str(latest.get("as_of") or "")
    out = {"k": e["kind"], "t": e.get("ticker") or "", "n": e.get("name") or e.get("ticker") or "",
           "v": e.get("venue") or "", "cur": e.get("currency"), "why": e.get("why") or "",
           "non": e.get("not_placed") or "", "side": e.get("side") or "buy",
           "mv": e.get("move_since_first") if placed else e.get("move_since"),
           "entry": entry, "at": at, "when": _clock(e.get("at")), "px": price,
           "asof": f"{asof[11:16]} {e.get('venue') or ''}".strip() if asof[:10] == today.isoformat()
           else asof[:10], "left": (e.get("position") or {}).get("shares"),
           "fills": [{"side": f.get("side"), "when": _clock(f["at"]), "d": str(f["at"])[:10],
                      "q": f.get("quantity"), "p": f["price"], "v": f.get("value"),
                      "vc": f.get("value_currency"), "r": f.get("realised")} for f in fills],
           "marks": [], "s": [], "pph": None, "row": None}
    same = [i for i, r in enumerate(rows) if r["model_ticker"] == out["t"]]
    out["row"] = same[0] if same else None
    if not at or not entry:
        return out
    out["marks"] = ([[str(f["at"])[:10], f["price"], "s" if f.get("side") == "sell" else "b"]
                     for f in fills] if placed else [[at, entry, "w"]])
    start = dt.date.fromisoformat(at) - dt.timedelta(days=TRADE_BEFORE_DAYS)
    closes, cur = PH.closes(e.get("symbol") or out["t"], start)
    if closes and PH._norm_currency(cur) == PH._norm_currency(out["cur"]):
        series = {d: c for d, c in closes.items() if d >= start.isoformat()}
        if price and asof:
            series = {**{d: c for d, c in series.items() if d <= asof[:10]}, asof[:10]: price}
        out["s"] = [[d, round(series[d], 4)] for d in sorted(series)]
    level = _index("PPH", out["cur"], start)
    was, now = level(at), level(today.isoformat())
    out["pph"] = now / was - 1 if was and now else None
    return out


# ---- the page -----------------------------------------------------------------------------
def _account(mine: dict, perf: dict) -> dict:
    where = mine.get("exposure") or {}
    split = perf.get("split") or {}
    small = where.get("small") or {}
    names = (("Price", "unrealised_price"), ("Currency", "unrealised_currency"),
             ("Dividends", "dividends"), ("Sold", "realised"), ("Fees, other", "not_itemised"))
    return {"cur": mine.get("currency") or "GBP", "total": perf.get("total"),
            "cash": perf.get("cash"), "inv": where.get("invested") or 0.0,
            "note": where.get("cash_note"), "put": perf.get("net_deposits"),
            "gain": perf.get("gain"), "ret": perf.get("return"), "since": perf.get("since"),
            "bench": [[b["label"], b["gain"], b["return"]] for b in perf.get("benchmarks") or []
                      if b.get("gain") is not None],
            "split": [[k, split[f]] for k, f in names if split.get(f) is not None],
            "top3": where.get("top3_share"),
            "small": {"n": small.get("count") or 0, "under": small.get("threshold"),
                      "share": small.get("share")}}


def _history(hist: dict | None, account: dict) -> dict | None:
    """The account by day. The last point is the account as Trading 212 states it, and the
    index's the figure the page's first line gives, so no figure is on the page twice."""
    if not hist or not hist.get("ok") or len(hist.get("dates") or []) < 2:
        return None
    out = {"d": hist["dates"], "v": hist["value"], "c": hist["contributions"],
           "s": hist["sp500"], "i": hist["index"], "si": hist["sp500_index"],
           "pi": hist["pph_index"], "left": hist.get("left_out") or []}
    out = {k: list(v) for k, v in out.items()}
    out["v"][-1] = account["total"]
    index = next((g for k, g, _r in account["bench"] if k == "S&P 500"), None)
    if index is not None:
        out["s"][-1] = account["put"] + index
    return out


def build(db_path=None, now: dt.datetime | None = None) -> dict:
    now = now or dt.datetime.now(LONDON)
    today = now.date()
    mine = my_portfolio.mine(db_path)
    perf = my_portfolio.performance(db_path) if mine.get("ok") else mine
    if not mine.get("ok") or not perf.get("ok") or not perf.get("total"):
        return {"ok": False, "reason": mine.get("reason") or perf.get("reason")}
    prices: dict = {}
    hist = _soft(PH.build, prices=prices)
    account = _account(mine, perf)
    start = dt.date.fromisoformat(((hist or {}).get("dates") or [perf.get("since")
                                                                 or today.isoformat()])[0])
    feed = []
    if any(r["covered"] for r in mine["rows"]):
        import whatchanged
        feed = _soft(whatchanged.build_feed, db_path, days=my_portfolio.FLAG_DAYS + 1) or []
    conn = db.get_connection(db_path)
    try:
        rows, models = [], {}
        for r in mine["rows"]:
            row = holding(r, prices, start, today)
            row["model_ticker"] = t = r["ticker"] if r["covered"] else None
            if t and t not in models:
                models[t] = _soft(model, conn, t)
            row["m"] = models.get(t) if t else None
            if t:
                row["g"] = gates(r.get("gates") or [], _marketed(conn, t))
                row["wk7"] = _soft(week, conn, feed, t, today) or {"count": 0, "items": []}
            rows.append(row)
        trades = []
        journal = _soft(trade_journal.build) or {}
        for e in sum((sorted(journal.get(k) or [], key=lambda e: str(e.get("at") or (
                (e.get("fills") or [{}])[0].get("at")) or ""), reverse=True)
                for k in trade_journal.KINDS), []):
            got = _soft(trade, e, rows, today)
            if got:
                got["m"] = _soft(model, conn, got["t"])
                trades.append(got)
    finally:
        conn.close()
    return {"ok": True, "today": today.isoformat(), "read": f"{now:%H:%M}",
            "wk": _back(today.isoformat(), 7), "acct": account, "rows": rows,
            "h": _history(hist, account), "tr": trades}
