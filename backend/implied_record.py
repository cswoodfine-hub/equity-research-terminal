"""The options market's priced move for each event ahead, kept by the day it was read.

``market_reads.implied_moves`` reads a share's option chain and gives the one standard
deviation move priced to the first expiry on or after an event. The Universe tab shows it
live and until 2026-11-30 nothing kept it, so after a readout there was no saying what the
market had expected the day before (migration 119 has the case that showed it).

``record`` is run by the scheduled refresh, after the day's calls. For every pending
readout and regulatory decision due inside ``HORIZON_DAYS`` at a company with a US line,
it reads the chain once a company and appends one row an event. A day already on file is
left as it was. A chain that is refused, or lists no expiry late enough, writes nothing:
no figure is carried forward from another day and none is estimated. Where no chain
answers for any event the result says so, since that is the source refusing the machine
and not a quiet day.

The source. Cboe's delayed chain, the one the Universe tab was built on, has refused
every script since 2026-11-30 (bot protection, not a missing listing). Where
``MARKETDATA_TOKEN`` is set the record reads MarketData.app's documented API instead
(``options_marketdata.py``): a day delayed, inside a daily credit budget, soonest event
first, with the events the budget did not reach counted in the result. Each row says
which source it came from and when its quote was made (migration 121).

From which day. An expiry covers an event only if it falls after it, and every week it falls
later adds ordinary days to the price. ``options_from`` says where to look:

- a regulator's date, a date the company has stated and a date entered by hand are read from
  the day, or the last day of the period, itself;
- a registry date is the study's primary completion, and the result follows it. Over 229
  results the middle one came 59 days after, and the first expiry past 60 days covered 78% of
  them, so it is read from ``REGISTRY_LAG_DAYS`` after. Once that has passed with no result it
  is read from the day the result is owed by (``readout_dates.RESULT_DAYS`` after), and past
  that it is not read at all.

Until 2026-12-28 every registry date was read 120 days on and a company's own date was not
looked at. Of the 1,815 registry rows then on file 44% showed no move for the event, half ran
134 sessions or more to the expiry, and a study whose completion had passed was not read,
though its result was the nearest of all.

Which events. A credit goes only where the price can say something about the event
(``_wanted``). Left out are a Phase 1 or 4 study, an extension, follow-up or safety study, and
a trial at a company of $25bn or more that has only a registry date: a result there moves the
share a median 1.4%, less than its ordinary days to the expiry. One price can still cover
several events, and ``shared`` counts them. A quote already on file for the event is not
stored again: over a weekend and a holiday the source gives the same one each day.

Whose turn it is. The documented source charges a credit a contract and its free plan
reaches about a tenth of the calendar a day, so ``order`` spends the day's credits in
two halves. The first goes to the events nearest their date, soonest first, since the
figure the day before a readout is the one the record exists for. The second goes to
whichever event is most overdue: an event wants reading once for every seventh of the
time left to it (daily inside a fortnight, about monthly at six months), and overdue is
the days since it was last asked for over that. One never asked for comes first. Run
against the calendar of 2026-12-01 this read every event inside a week about every 1.3
days and every event at all at least once in six weeks, where soonest first left 116 of
179 unread. ``implied_asks`` (migration 123) is the ledger it reads: an event asked for
whose chain gave nothing has had its turn, and one already asked for today is not paid
for twice by a second run.

``latest`` and ``before`` are the two reads: what the market prices now for each event,
and what it priced on the last day before a given one.
"""

from __future__ import annotations

import datetime as dt

import db
import readout_dates

HORIZON_DAYS = 270              # a first-half date stated in the autumn is inside it
REGISTRY_LAG_DAYS = 60          # from a primary completion to the day an expiry is sought from
CURRENT_DAYS = 45               # a read older than this no longer says what the market prices
NEAR_SHARE = 0.5                # of the day's credits, kept for the events nearest their date
WANTED_PARTS = 7                # an event wants reading once for each seventh of the time left
CONTRACTS = 4                   # options_marketdata asks two strikes, each with two sides


def _day(text: str | None) -> dt.date | None:
    """A calendar date as a day: a month is read as its last day, as the calendar does."""
    text = (text or "").strip()
    try:
        if len(text) >= 10:
            return dt.date.fromisoformat(text[:10])
        if len(text) == 7:
            first = dt.date.fromisoformat(text + "-01")
            nxt = (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
            return nxt - dt.timedelta(days=1)
    except ValueError:
        return None
    return None


def options_from(day: dt.date, registry: bool, today: dt.date) -> dt.date | None:
    """The day an expiry has to reach to cover an event dated ``day``, or None where the
    event is past. ``registry`` says the date is a study's primary completion."""
    if not registry:
        return day if day >= today else None
    for lag in (REGISTRY_LAG_DAYS, readout_dates.RESULT_DAYS):
        at = day + dt.timedelta(days=lag)
        if at >= today:
            return at
    return None


def _wanted(conn, r, registry: bool, large) -> str | None:
    """Why an event's price is not asked for, or None where it is. ``large`` is asked only
    when the answer turns on it."""
    if (r["catalyst_type"] or "") != "data readout":
        return None
    import extension_studies
    import readout_moves
    study = readout_moves.study_of(conn, r["nct_id"], r["description"])
    title = study.get("title") or r["title"]
    if (study.get("phase") or "") in ("Phase 1", "Phase 4"):
        return "a Phase 1 or Phase 4 study"
    if extension_studies.not_registrational(title, study.get("primary_outcome")):
        return "an extension, follow-up or safety study"
    if registry and large():
        return "a registry date at a company of $25bn or more"
    return None


def calendar(conn, today: dt.date) -> tuple:
    """(the pending events whose options are read, {why: how many are not}) inside the
    horizon."""
    import readout_moves
    end = today + dt.timedelta(days=HORIZON_DAYS)
    out, left, size = [], {}, {}

    def large(cid, ticker):
        if cid not in size:
            cap = readout_moves.company_inputs(conn, cid, ticker)["market_cap_musd"]
            size[cid] = (cap or 0) >= readout_moves.LARGE_MUSD
        return size[cid]
    for r in conn.execute(
            """SELECT cat.id, c.id AS company_id, c.ticker,
                      COALESCE(NULLIF(c.us_adr_ticker, ''), c.ticker) AS symbol,
                      cat.title, cat.catalyst_type, cat.expected_date, cat.guided_date,
                      cat.is_curated, cat.nct_id, cat.description
                 FROM catalysts cat JOIN companies c ON c.id = cat.company_id
                WHERE COALESCE(cat.status, 'pending') = 'pending'
                  AND cat.title IS NOT NULL AND cat.title <> ''
                ORDER BY c.ticker, cat.expected_date, cat.id""").fetchall():
        readout = (r["catalyst_type"] or "") == "data readout"
        stated = r["guided_date"] if readout else None
        registry = readout and not stated and not r["is_curated"]
        day = _day(stated or r["expected_date"])
        start = options_from(day, registry, today) if day is not None else None
        if start is None or day > end:
            continue
        why = _wanted(conn, r, registry,
                      lambda r=r: large(r["company_id"], r["ticker"]))
        if why:
            left[why] = left.get(why, 0) + 1
            continue
        out.append({"catalyst_id": r["id"], "ticker": r["ticker"], "symbol": r["symbol"],
                    "title": r["title"], "catalyst_type": r["catalyst_type"],
                    "expected_date": stated or r["expected_date"],
                    "options_from": start.isoformat()})
    return out, left


def due(conn, today: dt.date) -> list:
    """The pending events inside the horizon whose options are read."""
    return calendar(conn, today)[0]


def _name(e: dict) -> tuple:
    """An event as the record names it: company, title and the day its options are read
    from (migration 119), never the catalyst's number."""
    return (e["ticker"], e["title"], e["options_from"])


def asked(conn) -> dict:
    """{(ticker, title, options_from): the last day it was asked for}, from the ledger
    of asks and from the moves on file, which is all a rebuilt book has."""
    out: dict = {}
    for table in ("implied_asks", "implied_moves"):
        if not _exists(conn, table):
            continue
        for r in conn.execute(f"SELECT ticker, title, options_from, MAX(as_of) AS last"
                              f" FROM {table} GROUP BY ticker, title, options_from"):
            key = (r["ticker"], r["title"], r["options_from"])
            if r["last"] and r["last"] > out.get(key, ""):
                out[key] = r["last"]
    return out


def order(events: list, last: dict, today: dt.date, budget: int) -> list:
    """The day's reads, [(symbol, options_from)], in the order the credits should go.
    ``last`` is ``asked``'s answer. Half the budget to the nearest events, soonest first,
    then every other by how overdue it is, one never asked for before any that was."""
    reads: dict = {}
    for e in events:
        day = _day(e["expected_date"])
        if day is None:
            continue
        key = (e["symbol"], e["options_from"])
        seen = _day(last.get(_name(e)))
        if key not in reads:
            reads[key] = {"day": day, "seen": seen, "unseen": seen is None}
            continue
        got = reads[key]                  # two events on one chain: the nearer, the staler
        got["day"] = min(got["day"], day)
        got["unseen"] = got["unseen"] or seen is None
        if seen is not None and (got["seen"] is None or seen < got["seen"]):
            got["seen"] = seen
    near, spent, symbols = [], 0, set()
    for key in sorted(reads, key=lambda k: (reads[k]["day"], k)):
        cost = CONTRACTS + (0 if key[0] in symbols else 1)    # a symbol's expiries, once
        if spent + cost > budget * NEAR_SHARE:
            break
        spent += cost
        symbols.add(key[0])
        near.append(key)

    def overdue(key):
        got = reads[key]
        left = (got["day"] - today).days
        if got["unseen"]:
            return (0, 0.0, left, key)
        wanted = max(1, left // WANTED_PARTS)
        return (1, -((today - got["seen"]).days / wanted), left, key)
    return near + sorted((k for k in reads if k not in set(near)), key=overdue)


def record(db_path=None, as_of: str | None = None, today: dt.date | None = None,
           moves_fn=None) -> dict:
    """Append the day's implied moves. {"as_of", "events", "written", "kept", "repeated",
    "no_chain", "left_out"}, ``repeated`` counting the quotes already on file for the event,
    and ``asked_today`` for the events an earlier run the same day already asked for,
    which are not asked for again. ``moves_fn`` stands in for
    ``market_reads.implied_moves`` in tests."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    as_of = as_of or today.isoformat()
    conn = db.get_connection(db_path)
    out = {"as_of": as_of, "events": 0, "written": 0, "kept": 0, "repeated": 0,
           "no_chain": 0, "asked_today": 0, "left_out": 0}
    try:
        events, left = calendar(conn, today)
        out["left_out"] = sum(left.values())
        out["events"] = len(events)
        last = asked(conn)
        done = [e for e in events if last.get(_name(e)) == as_of]
        out["asked_today"] = len(done)
        events = [e for e in events if last.get(_name(e)) != as_of]
        requests = [(e["symbol"], e["options_from"]) for e in events]
        moves, reached = {}, None
        if moves_fn is not None:
            moves = moves_fn(requests) if events else {}
        elif events:
            import options_marketdata
            if options_marketdata.token():
                answer = options_marketdata.read(
                    order(events, last, today, options_marketdata.DAILY_CREDITS),
                    ordered=True)
                moves = answer["moves"]
                reached = {tuple(r) for r in answer.get("reached") or ()}
                out.update(source=answer["source"], credits=answer["credits"],
                           left_for_budget=answer["left"])
                if answer["refused"]:
                    out["refused"] = answer["refused"]
            else:
                import market_reads
                moves = market_reads.implied_moves(requests)
                out["source"] = "cboe"
        for e in events:
            at = (e["symbol"], e["options_from"])
            move = moves.get(at)
            got = bool(move) and move.get("move") is not None and move.get("iv") is not None
            if reached is not None and at in reached:
                conn.execute(
                    """INSERT OR IGNORE INTO implied_asks
                           (as_of, ticker, symbol, title, options_from, source, outcome)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (as_of, e["ticker"], e["symbol"], e["title"], e["options_from"],
                     out.get("source"), "move" if got else "none"))
            if not got:
                out["no_chain"] += 1
                continue
            if move.get("quoted_at") and conn.execute(
                    "SELECT 1 FROM implied_moves WHERE ticker = ? AND title = ?"
                    " AND expiry = ? AND quoted_at = ?",
                    (e["ticker"], e["title"], move.get("expiry"),
                     move["quoted_at"])).fetchone():
                out["repeated"] += 1
                continue
            cur = conn.execute(
                """INSERT OR IGNORE INTO implied_moves
                       (as_of, ticker, symbol, catalyst_id, title, catalyst_type,
                        expected_date, options_from, expiry, iv, years, move, spot,
                        source, quoted_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (as_of, e["ticker"], e["symbol"], e["catalyst_id"], e["title"],
                 e["catalyst_type"], e["expected_date"], e["options_from"],
                 move.get("expiry"), move["iv"], move.get("years"), move["move"],
                 move.get("spot"), move.get("source") or out.get("source"),
                 move.get("quoted_at")))
            out["written" if cur.rowcount == 1 else "kept"] += 1
        conn.commit()
    finally:
        conn.close()
    if out["events"] and out["no_chain"] == out["events"] - out["asked_today"] > 0:
        # Cboe answered 403 to every symbol on 2026-11-30, and the chain reader takes a
        # 403 for a share with no listed options. One share without options is ordinary;
        # every share at once is the source refusing.
        if out.get("source") == "cboe":
            out["note"] = ("no chain answered for any of the day's events: Cboe refuses "
                           "scripts, and MARKETDATA_TOKEN is not set for the other source")
        else:
            out["note"] = ("no chain answered for any of the day's events: "
                           + (out.get("refused") or "the options source gave nothing"))
    return out


def _exists(conn, table: str = "implied_moves") -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table'"
                        " AND name = ?", (table,)).fetchone() is not None


def latest(conn) -> dict:
    """{(ticker, title): row} for the newest read of each event still on file."""
    if not _exists(conn):
        return {}
    rows = conn.execute(
        """SELECT m.* FROM implied_moves m
             JOIN (SELECT ticker, title, MAX(as_of) AS last FROM implied_moves
                    GROUP BY ticker, title) n
               ON n.ticker = m.ticker AND n.title = m.title AND n.last = m.as_of""")
    return {(r["ticker"], r["title"]): dict(r) for r in rows}


def current(conn, today: dt.date | None = None, ticker: str | None = None) -> list:
    """What the market prices now: each event's newest read, where it is no older than
    ``CURRENT_DAYS``, its expiry has not passed, and the event is still pending and ahead. A
    registry date is a study's completion, so a study past it with no result yet is ahead
    until the day its options are read from. A read made on the registry's date for a result
    the company has since put after the expiry prices nothing of it, and is left out."""
    today = today or dt.date.today()
    floor = (today - dt.timedelta(days=CURRENT_DAYS)).isoformat()
    closed = {r[0] for r in conn.execute(
        "SELECT id FROM catalysts WHERE COALESCE(status, 'pending') <> 'pending'")}
    stated = {r[0]: r[1] for r in conn.execute(
        "SELECT id, guided_date FROM catalysts WHERE guided_date IS NOT NULL")}

    def ahead(m) -> bool:
        days = [_day(m.get(k)) for k in ("expected_date", "options_from")]
        days = [d for d in days if d is not None]
        return (m["as_of"] >= floor and m["expiry"] >= today.isoformat()
                and m.get("catalyst_id") not in closed
                and (stated.get(m.get("catalyst_id")) or "") <= m["expiry"]
                and (not days or max(days) >= today))
    return [m for m in latest(conn).values()
            if (ticker is None or m["ticker"] == ticker) and ahead(m)]


def nearest_price(conn, ticker: str, today: dt.date | None = None) -> dict | None:
    """The move the options price over the company's next event: the current read with the
    soonest expiry, its event's own part, and how many of the events ahead share that one
    price. None where nothing current is on file."""
    rows = current(conn, today, ticker)
    if not rows:
        return None
    # The soonest expiry, and of those the chain quoted last.
    soonest = min(r["expiry"] for r in rows)
    m = max((r for r in rows if r["expiry"] == soonest), key=lambda r: r.get("quoted_at") or r["as_of"])
    own = event_only(m, closes(conn, ticker))
    return {"move": m["move"], "event_move": own["event_move"], "why": own["why"],
            "expiry": m["expiry"], "as_of": m["as_of"], "quoted_at": m.get("quoted_at"),
            "title": m["title"], "events": shared(rows)[(ticker, m["expiry"], m.get("quoted_at"))]}


def shared(rows: list) -> dict:
    """{(ticker, expiry, quoted_at): how many of ``rows`` rest on that one price}. A chain
    prices the share to a date, so every event before the expiry reads the same figure and
    none of them can claim it."""
    out: dict = {}
    for r in rows:
        key = (r["ticker"], r["expiry"], r.get("quoted_at"))
        out[key] = out.get(key, 0) + 1
    return out


def series(conn, ticker: str) -> list:
    """Every event on file for a company, each with its reads in day order: how the
    move the options priced for it changed as it drew near. An event is its title and
    the day its options are read from; the date shown is the one its newest row holds.
    Each read carries the event's own move beside the whole one (``event_only``)."""
    if not _exists(conn):
        return []
    prices = closes(conn, ticker)
    events: dict = {}
    for r in conn.execute("SELECT * FROM implied_moves WHERE ticker = ?"
                          " ORDER BY as_of, id", (ticker,)):
        got = events.setdefault((r["title"], r["options_from"]), {
            "title": r["title"], "options_from": r["options_from"], "rows": []})
        got.update(catalyst_type=r["catalyst_type"], expected_date=r["expected_date"])
        read = {"as_of": r["as_of"], "quoted_at": r["quoted_at"], "expiry": r["expiry"],
                "iv": r["iv"], "years": r["years"], "move": r["move"], "spot": r["spot"],
                "source": r["source"]}
        got["rows"].append({**read, **event_only(read, prices)})
    return sorted(events.values(),
                  key=lambda e: (str(e.get("expected_date") or "9999"), e["title"]))


def coverage(conn, today: dt.date | None = None) -> dict:
    """How much of the calendar ahead the record holds a figure for, and what the last
    day's read did. Counts only: which event is whose turn is ``order``'s to say."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    events, left = calendar(conn, today)
    last = asked(conn)
    held = set()
    if _exists(conn):
        held = {(r["ticker"], r["title"], r["options_from"]) for r in conn.execute(
            "SELECT DISTINCT ticker, title, options_from FROM implied_moves")}
    out = {"events": len(events), "left_out": left,
           "with_figure": sum(1 for e in events if _name(e) in held),
           "never_asked": [{"ticker": e["ticker"], "name": e["title"],
                            "why": f"due {e['expected_date']}, not asked for yet"}
                           for e in events if _name(e) not in last],
           "last_day": None, "asked": 0, "figures": 0, "source": None}
    if _exists(conn, "implied_asks"):
        day = conn.execute("SELECT MAX(as_of) FROM implied_asks").fetchone()[0]
        if day:
            row = conn.execute(
                "SELECT COUNT(*) AS n, SUM(outcome = 'move') AS got, MAX(source) AS source"
                " FROM implied_asks WHERE as_of = ?", (day,)).fetchone()
            out.update(last_day=day, asked=row["n"], figures=row["got"] or 0,
                       source=row["source"])
    if out["last_day"] is None and _exists(conn):
        out["last_day"] = conn.execute("SELECT MAX(as_of) FROM implied_moves").fetchone()[0]
    return out


def before(conn, ticker: str, day: str) -> list:
    """Every event's row for ``ticker`` on the newest day before ``day`` it was read."""
    if not _exists(conn):
        return []
    last = conn.execute("SELECT MAX(as_of) FROM implied_moves WHERE ticker = ? AND as_of < ?",
                        (ticker, day)).fetchone()[0]
    if not last:
        return []
    return [dict(r) for r in conn.execute(
        "SELECT * FROM implied_moves WHERE ticker = ? AND as_of = ?", (ticker, last))]


# --- the event's own share of the priced move ----------------------------------------------
# The recorded move runs to the first expiry after the event, so it holds the share's
# ordinary days as well as the event, and the further off the event the more of them.
# Over the 202 past readouts with a daily series (research/lse_readouts, study 5), read
# 60 sessions out it was 2.7 times its value on the eve, so a ranking by it put the
# distant events first. The record keeps one expiry an event, so the two-expiry split
# (event_moves.priced_variance) is not open to it. The event's own variance is the
# expiry's total less the share's ordinary variance over the sessions to that expiry,
# ordinary being the spread of its daily log returns over ORDINARY_SESSIONS before the
# quote. Chosen on that history (validate_event_only.py, searched): the plain spread holds
# the event move flat from 60 sessions out to the eve (0.82 to 0.96 of the eve's) and
# ranks the reactions as the raw move does (0.46); trimmed spreads count part of the
# ordinary days as event and drift back towards the raw shape. Where the options price no
# more than the ordinary days, the event's share is nil and is said to be.
ORDINARY_SESSIONS = 130
ORDINARY_MIN = 65               # fewer closes than this and no ordinary spread is read


def closes(conn, ticker: str) -> list:
    """[(day, close)] for a company, the last close of each day, oldest first."""
    rows = conn.execute(
        """SELECT substr(p.as_of, 1, 10) AS day, p.close FROM prices p
             JOIN companies c ON c.id = p.company_id
            WHERE c.ticker = ? AND p.close > 0 ORDER BY p.as_of""", (ticker,))
    out: dict = {}
    for r in rows:
        out[r["day"]] = r["close"]
    return sorted(out.items())


def ordinary_spread(series: list, day: str) -> float | None:
    """The standard deviation of the share's daily log returns over the
    ``ORDINARY_SESSIONS`` sessions to ``day``, or None with too few closes."""
    import math
    past = [c for d, c in series if d <= day][-(ORDINARY_SESSIONS + 1):]
    if len(past) < ORDINARY_MIN:
        return None
    r = [math.log(b / a) for a, b in zip(past, past[1:])]
    mean = sum(r) / len(r)
    return math.sqrt(sum((x - mean) ** 2 for x in r) / (len(r) - 1))


def sessions_to(day: str, expiry: str) -> int:
    """Weekdays after ``day`` up to and including ``expiry``. Holidays are not taken
    out: a session or two over a quarter is inside the spread's own error."""
    a, b = dt.date.fromisoformat(day[:10]), dt.date.fromisoformat(expiry[:10])
    n = 0
    while a < b:
        a += dt.timedelta(days=1)
        n += a.weekday() < 5
    return n


def event_only(row: dict, series: list) -> dict:
    """{"event_move", "ordinary_vol", "sessions", "why"} for one recorded move.

    ``event_move`` is one standard deviation of the event alone, as a share of the price:
    nil where the expiry prices no more than the ordinary days, None (with ``why``) where
    it cannot be read. ``ordinary_vol`` is the ordinary spread a year (252 sessions).
    A depositary share is measured on the book's own price series, its home line where
    that is what the book holds; the currency adds a little to the ordinary spread."""
    import math
    out = {"event_move": None, "ordinary_vol": None, "sessions": None, "why": None}
    day = str(row.get("quoted_at") or row.get("as_of") or "")[:10]
    iv, years, expiry = row.get("iv"), row.get("years"), row.get("expiry")
    if not day or iv is None or years is None or not expiry:
        out["why"] = "the read carries no volatility, span or expiry"
        return out
    sd = ordinary_spread(series, day)
    if sd is None:
        out["why"] = f"fewer than {ORDINARY_MIN} closes before the read"
        return out
    n = sessions_to(day, expiry)
    variance = iv * iv * years - sd * sd * n
    out.update(ordinary_vol=sd * math.sqrt(252), sessions=n,
               event_move=math.sqrt(variance) if variance > 0 else 0.0)
    return out


def with_event_only(conn, rows: list) -> list:
    """Each recorded row with its event-only figures added (``event_only``), the price
    series read once a company."""
    cache: dict = {}
    out = []
    for r in rows:
        t = r.get("ticker")
        if t not in cache:
            cache[t] = closes(conn, t) if t else []
        out.append({**r, **event_only(r, cache[t])})
    return out
