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

A registry-derived readout is dated by its study's primary completion, and a topline
follows that by months, so its options are read from ``TOPLINE_LAG_DAYS`` later, the rule
the Universe tab uses (``universe_command.TOPLINE_LAG_DAYS``). A curated date and a
regulatory date are read from the day itself.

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

HORIZON_DAYS = 180
TOPLINE_LAG_DAYS = 120          # universe_command's own figure; a test holds them equal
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


def due(conn, today: dt.date) -> list:
    """The pending events inside the horizon at companies whose options can be read."""
    end = today + dt.timedelta(days=HORIZON_DAYS)
    out = []
    for r in conn.execute(
            """SELECT cat.id, c.ticker, COALESCE(NULLIF(c.us_adr_ticker, ''), c.ticker) AS symbol,
                      cat.title, cat.catalyst_type, cat.expected_date, cat.is_curated
                 FROM catalysts cat JOIN companies c ON c.id = cat.company_id
                WHERE COALESCE(cat.status, 'pending') = 'pending'
                  AND cat.title IS NOT NULL AND cat.title <> ''
                ORDER BY c.ticker, cat.expected_date, cat.id"""):
        day = _day(r["expected_date"])
        if day is None or not (today <= day <= end):
            continue
        registry = (r["catalyst_type"] or "") == "data readout" and not r["is_curated"]
        start = day + dt.timedelta(days=TOPLINE_LAG_DAYS) if registry else day
        out.append({"catalyst_id": r["id"], "ticker": r["ticker"], "symbol": r["symbol"],
                    "title": r["title"], "catalyst_type": r["catalyst_type"],
                    "expected_date": r["expected_date"],
                    "options_from": start.isoformat()})
    return out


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
    """Append the day's implied moves. {"as_of", "events", "written", "kept", "no_chain"},
    and ``asked_today`` for the events an earlier run the same day already asked for,
    which are not asked for again. ``moves_fn`` stands in for
    ``market_reads.implied_moves`` in tests."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    as_of = as_of or today.isoformat()
    conn = db.get_connection(db_path)
    out = {"as_of": as_of, "events": 0, "written": 0, "kept": 0, "no_chain": 0,
           "asked_today": 0}
    try:
        events = due(conn, today)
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


def series(conn, ticker: str) -> list:
    """Every event on file for a company, each with its reads in day order: how the
    move the options priced for it changed as it drew near. An event is its title and
    the day its options are read from; the date shown is the one its newest row holds."""
    if not _exists(conn):
        return []
    events: dict = {}
    for r in conn.execute("SELECT * FROM implied_moves WHERE ticker = ?"
                          " ORDER BY as_of, id", (ticker,)):
        got = events.setdefault((r["title"], r["options_from"]), {
            "title": r["title"], "options_from": r["options_from"], "rows": []})
        got.update(catalyst_type=r["catalyst_type"], expected_date=r["expected_date"])
        got["rows"].append({"as_of": r["as_of"], "quoted_at": r["quoted_at"],
                            "expiry": r["expiry"], "iv": r["iv"], "move": r["move"],
                            "spot": r["spot"], "source": r["source"]})
    return sorted(events.values(),
                  key=lambda e: (str(e.get("expected_date") or "9999"), e["title"]))


def coverage(conn, today: dt.date | None = None) -> dict:
    """How much of the calendar ahead the record holds a figure for, and what the last
    day's read did. Counts only: which event is whose turn is ``order``'s to say."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    events = due(conn, today)
    last = asked(conn)
    held = set()
    if _exists(conn):
        held = {(r["ticker"], r["title"], r["options_from"]) for r in conn.execute(
            "SELECT DISTINCT ticker, title, options_from FROM implied_moves")}
    out = {"events": len(events),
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
