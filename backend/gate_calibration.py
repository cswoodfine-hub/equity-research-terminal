"""What the book said a readout was worth, against what the share did.

Summit reported a positive HARMONi-3 squamous cohort on 2026-11-30 and closed up 91.5%.
The book's stake on that readout was $0.31 a share, 2.9% of the price. One case decides
nothing, so this sets every signed readout on file beside the gate the book had priced
for it, and says how far apart the two are and why.

Each event is a readout ``trial_readouts`` labelled positive or negative. Its reaction is
the share's return less XBI's over the reaction window, placed by
``market_session.news_window`` exactly as ``comparable_readouts`` places it. The book's
side is the newest ``gate_calls`` row for the same company and drug recorded on a day
before the event: the call log is dated and append-only, so that row is what the book
said beforehand and nothing later can have leaked into it.

That is also the measurement's limit, and it is stated in the payload. The call log
begins on 2026-10-09, so a readout before it has no dated stake and is counted as
``before_log``, with its reaction and nothing beside it. The forecast behind a stake is
built from assumptions curated in 2026, and rebuilding one for a 2024 readout from
today's assumptions would read hindsight into the past, so it is not done.

A stake splits into two factors, and the split is what tells a wrong leg from a wrong
size:

    book move on success = weight * (pos_success - pos_now) / pos_now
    weight               = the asset's risked value a share / the price

``ceiling`` is the move the book would give if the readout took the odds all the way: to
certainty on a success, to nil on a failure. A reaction inside the ceiling can be
reached by moving the legs. One beyond it cannot: the asset is too small in the book,
whatever the odds, and the cause is the forecast (patients, price, launch year) or a
company the book does not value at all.

Nothing here writes, fits or adjusts. It is a read, and the figures are medians with
their counts.
"""

from __future__ import annotations

import re
import statistics

import backtest
import benchmark_series
import comparable_readouts
import db
import engines
import implied_record
import market_session

SINCE = "2024-01-01"
REACTION = "after_1d"
# The states an event can be in, in the order the summary gives them.
STATES = ("priced", "no_gate", "not_valued", "before_log")
STATE_LABELS = {
    "priced": "a gate on this drug was priced before the readout",
    "no_gate": "the company was valued and no priced gate was on this drug",
    "not_valued": "the call log was running and the company had no call",
    "before_log": "the readout is older than the call log",
}
CAVEATS = (
    "The call log begins on 2026-10-09. A readout before it has no dated stake, and none "
    "is rebuilt from today's assumptions.",
    "The sample is the readouts this book has read, and it leans positive: a success is "
    "announced the day it happens, a failure often surfaces later.",
    "A reaction is the share's return less XBI's over one session where the filing was "
    "accepted before the New York close, and two otherwise.",
    "A stake is matched to a readout by the company and the drug's name. Where a drug has "
    "several priced gates the one due nearest the readout is taken, and the count is given.",
    "A median over a handful of events is a description, not an estimate.",
)


def _norm(text: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def drug_names(drug: str | None) -> list:
    """The names a readout's drug field carries: 'Rhapsido (remibrutinib)' is two."""
    parts = re.split(r"[()/,;]| and ", drug or "")
    return [n for n in (_norm(p) for p in parts) if len(n) >= 4]


def same_drug(drug: str | None, asset_name: str | None, other_names=()) -> bool:
    """Whether a readout's drug is the asset a gate is priced on. A name has to be four
    characters and one has to contain the other, as the resolver matches them."""
    mine = drug_names(drug)
    theirs = [n for n in (_norm(asset_name), *(_norm(o) for o in other_names)) if len(n) >= 4]
    return any(a in b or b in a for a in mine for b in theirs)


def in_title(drug: str | None, title: str | None) -> bool:
    """Whether an event's title names the readout's drug."""
    hay = _norm(title)
    return any(name in hay for name in drug_names(drug))


def stake(call: dict, outcome: str) -> dict:
    """The book's move for one outcome off one gate call, as shares of the price.

    ``move`` is the leg that happened less the risked value. ``ceiling`` is the same with
    the odds taken to certainty or to nil. ``weight`` is the asset's risked value a share
    over the price, and ``step`` the relative change in odds the leg carries."""
    price, now = call.get("price"), call.get("per_share_now")
    leg = call.get("per_share_success" if outcome == "positive" else "per_share_failure")
    pos = call.get("pos_now")
    if not price or now is None or leg is None:
        return {"move": None, "ceiling": None, "weight": None, "step": None}
    if outcome == "positive":
        ceiling = (now / pos - now) / price if pos else None
    else:
        ceiling = -now / price
    return {"move": (leg - now) / price, "ceiling": ceiling, "weight": now / price,
            "step": (leg - now) / now if now else None}


def verdict(reaction, move, ceiling) -> str | None:
    """Where a reaction sits against the book's stake.

    ``wrong way`` the share moved against the outcome's sign; ``within`` no further than
    the stake; ``legs`` beyond the stake and inside the ceiling, so the legs could carry
    it; ``size`` beyond the ceiling, so no odds could and the asset is too small."""
    if reaction is None or move is None:
        return None
    sign = 1 if move > 0 else -1 if move < 0 else (1 if (ceiling or 0) >= 0 else -1)
    if reaction * sign < 0:
        return "wrong way"
    if abs(reaction) <= abs(move):
        return "within"
    if ceiling is not None and abs(reaction) <= abs(ceiling):
        return "legs"
    return "size"


def _calls_before(conn, ticker: str, day: str) -> list:
    """The gate calls of the newest day before ``day`` on which the company had any."""
    last = conn.execute("SELECT MAX(as_of) FROM gate_calls WHERE ticker = ? AND as_of < ?",
                        (ticker, day)).fetchone()[0]
    if not last:
        return []
    return [dict(r) for r in conn.execute(
        "SELECT * FROM gate_calls WHERE ticker = ? AND as_of = ?", (ticker, last))]


def _asset_names(conn, asset_id) -> list:
    if asset_id is None:
        return []
    row = conn.execute("SELECT brand_name, generic_name FROM assets WHERE id = ?",
                       (asset_id,)).fetchone()
    return [n for n in (row["brand_name"], row["generic_name"]) if n] if row else []


def _nearest(calls: list, day: str) -> dict:
    """Of several gates on one drug, the one due nearest the readout."""
    def gap(c):
        due = str(c.get("expected_date") or "")
        due = due if len(due) >= 10 else (due + "-15" if len(due) == 7 else "9999-12-31")
        try:
            return abs((_date(due) - _date(day)).days)
        except ValueError:
            return 10 ** 6
    return min(calls, key=gap)


def _date(text: str):
    import datetime as dt
    return dt.date.fromisoformat(text[:10])


def _median(values: list):
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 4) if values else None


def _summary(rows: list) -> dict:
    out = {"events": len(rows), "companies": len({r["ticker"] for r in rows}),
           "states": {}, "priced": {}, "by_engine": []}
    for state in STATES:
        mine = [r for r in rows if r["state"] == state]
        out["states"][state] = {
            "label": STATE_LABELS[state], "events": len(mine),
            "companies": len({r["ticker"] for r in mine}),
            "median_abs_reaction": _median([abs(r["reaction"]) for r in mine
                                            if r["reaction"] is not None]),
        }
    priced = [r for r in rows if r["state"] == "priced" and r["reaction"] is not None
              and r["book_move"] is not None]
    verdicts = {}
    for r in priced:
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
    out["priced"] = {
        "events": len(priced), "companies": len({r["ticker"] for r in priced}),
        "median_abs_reaction": _median([abs(r["reaction"]) for r in priced]),
        "median_abs_book_move": _median([abs(r["book_move"]) for r in priced]),
        "median_abs_ceiling": _median([abs(r["ceiling"]) for r in priced
                                       if r["ceiling"] is not None]),
        "median_weight": _median([r["weight"] for r in priced]),
        "verdicts": verdicts,
    }
    optioned = [r for r in rows if r["implied_move"] is not None and r["reaction"] is not None]
    out["implied"] = {
        "events": len(optioned), "companies": len({r["ticker"] for r in optioned}),
        "median_implied_move": _median([r["implied_move"] for r in optioned]),
        "median_abs_reaction": _median([abs(r["reaction"]) for r in optioned]),
    }
    for engine in engines.ENGINES:
        mine = [r for r in rows if r["engine"] == engine and r["reaction"] is not None]
        if not mine:
            continue
        held = [r for r in mine if r["book_move"] is not None]
        out["by_engine"].append({
            "engine": engine, "events": len(mine),
            "companies": len({r["ticker"] for r in mine}),
            "median_abs_reaction": _median([abs(r["reaction"]) for r in mine]),
            "priced_events": len(held),
            "median_abs_book_move": _median([abs(r["book_move"]) for r in held]),
        })
    return out


def book_today(conn, home: dict) -> dict:
    """The stakes of the newest day in the call log, by engine: what the book now says a
    success and a failure are worth, as shares of the price, and how many companies of
    the universe carry a priced gate at all."""
    last = conn.execute("SELECT MAX(as_of) FROM gate_calls").fetchone()[0]
    if not last:
        return {"as_of": None, "by_engine": [], "companies_with_gates": 0}
    calls = [dict(r) for r in conn.execute("SELECT * FROM gate_calls WHERE as_of = ?", (last,))]
    valued = {r[0] for r in conn.execute("SELECT ticker FROM model_calls WHERE as_of = ?",
                                         (last,))}
    universe = [r[0] for r in conn.execute("SELECT ticker FROM companies")]
    out = []
    for engine in engines.ENGINES:
        tickers = [t for t in universe if home.get(t) == engine]
        mine = [c for c in calls if home.get(c["ticker"]) == engine]
        ups = [stake(c, "positive")["move"] for c in mine]
        downs = [stake(c, "negative")["move"] for c in mine]
        out.append({
            "engine": engine, "companies": len(tickers),
            "companies_valued": len([t for t in tickers if t in valued]),
            "companies_with_gates": len({c["ticker"] for c in mine}),
            "gates": len(mine),
            "median_up": _median(ups), "median_down": _median(downs),
            "gates_over_5pct": len([u for u, d in zip(ups, downs)
                                    if max(abs(u or 0), abs(d or 0)) >= 0.05]),
        })
    return {"as_of": last, "by_engine": out,
            "companies_with_gates": len({c["ticker"] for c in calls}),
            "companies_valued": len(valued), "companies": len(universe)}


def market(conn, today=None) -> dict:
    """Every event ahead the options market prices, largest priced move first, with the
    book's stake beside it or the reason there is none.

    The cockpit opens a gate only where the book's own swing is a fifth of the company,
    so a gate the book sizes too small never appears there. This list is ordered by the
    market's figure instead, and a row says which of three things the book holds: a
    stake on the drug, a value for the company and no stake on this event, or no value
    for the company at all.

    Ordered by the event's own move (``implied_record.event_only``): the recorded move
    runs to the expiry and so holds the ordinary days to it, which put the distant events
    first (60 sessions out it read 2.7 times its eve value over 202 past readouts). A row
    whose event move cannot be read follows the rest, by its whole move. ``ratio`` is
    the event's move over the larger leg of the book's stake."""
    import datetime as dt
    today = today or dt.date.today()
    last_call = conn.execute("SELECT MAX(as_of) FROM gate_calls").fetchone()[0]
    rows = []
    latest = implied_record.current(conn, today)
    same = implied_record.shared(latest)
    events = {(m["ticker"], m["title"]): m
              for m in implied_record.with_event_only(conn, latest)}
    for (ticker, title), m in events.items():
        calls = [dict(r) for r in conn.execute(
            "SELECT * FROM gate_calls WHERE ticker = ? AND as_of = ?", (ticker, last_call))]
        valued = conn.execute("SELECT 1 FROM model_calls WHERE ticker = ? AND as_of = ?",
                              (ticker, last_call)).fetchone()
        on_event = [c for c in calls if c.get("asset_name")
                    and len(_norm(c["asset_name"])) >= 4
                    and _norm(c["asset_name"]) in _norm(title)]
        row = {"ticker": ticker, "title": title, "catalyst_type": m.get("catalyst_type"),
               "expected_date": m.get("expected_date"), "as_of": m["as_of"],
               "expiry": m["expiry"], "implied_move": round(m["move"], 4),
               # The chain's own implied volatility a year, and the book's number for the
               # event, so a page can set the two beside a catalyst it already lists.
               "iv": round(m["iv"], 4) if m.get("iv") is not None else None,
               "catalyst_id": m.get("catalyst_id"),
               "event_move": None if m["event_move"] is None else round(m["event_move"], 4),
               "ordinary_vol": None if m["ordinary_vol"] is None else round(m["ordinary_vol"], 4),
               "event_why": m["why"],
               # How many of the events on this list rest on the one price.
               "shared": same[(ticker, m["expiry"], m.get("quoted_at"))],
               "quoted_at": m.get("quoted_at"), "source": m.get("source"),
               "asset_id": None, "book_up": None, "book_down": None, "ratio": None,
               "state": "priced" if on_event else "no_gate" if valued else "not_valued"}
        if on_event:
            call = _nearest(on_event, str(m.get("expected_date") or ""))
            up, down = stake(call, "positive")["move"], stake(call, "negative")["move"]
            largest = max(abs(up or 0), abs(down or 0))
            event = m["event_move"]
            row.update(asset_id=call.get("asset_id"),
                       book_up=round(up, 4) if up is not None else None,
                       book_down=round(down, 4) if down is not None else None,
                       ratio=round(event / largest, 1) if largest and event is not None
                       else None)
        rows.append(row)
    # How exactly the date is known: a PDUFA date the company filed is a day, a registry
    # estimate is not, and a page should not print the second as the first.
    ids = [r["catalyst_id"] for r in rows if r.get("catalyst_id") is not None]
    # Where the company has said when, its date is the one shown.
    known = {r[0]: r for r in conn.execute(
        f"SELECT id, date_confidence, guided_date, guided_confidence, is_curated,"
        f"       expected_date FROM catalysts WHERE id IN ({','.join('?' * len(ids))})",
        ids)} if ids else {}
    for r in rows:
        k = known.get(r.get("catalyst_id"))
        r["date_confidence"] = k[1] if k else None
        curated = bool(k and k[4] and (k[1] or "estimated") != "estimated")
        r["guided"] = bool(k and (k[2] or curated))
        if k and k[2]:
            r["expected_date"], r["date_confidence"] = k[2], k[3]
        elif curated and k[5]:
            # The options were read against the date on file then; a curated row
            # restated since (Bristol's ADEPT-2 moved to 2027) is shown at its own.
            r["expected_date"] = k[5]
        exact = str(r.get("date_confidence") or "").lower() in ("confirmed", "stated")
        try:
            due = dt.date.fromisoformat(str(r.get("expected_date") or "")[:10])
        except ValueError:
            due = None
        r["days_to"] = (due - today).days if exact and due else None
    rows.sort(key=lambda r: (r["event_move"] is None, -(r["event_move"] or 0.0),
                             -r["implied_move"]))
    return {"rows": rows, "call_date": last_call,
            "reason": None if rows else "no implied move is on file yet: the scheduled "
                                        "refresh records them from its next run"}


def narrow_legs(conn, limit: int = 6) -> list:
    """The stated-leg gates of the newest call day whose two legs sit closest together.
    A description, not a fault: each was set by a seed that gives its reason, and a
    narrow pair is how a seed says a readout decides little."""
    last = conn.execute("SELECT MAX(as_of) FROM gate_calls").fetchone()[0]
    rows = [dict(r) for r in conn.execute(
        """SELECT ticker, asset_id, asset_name, expected_date, pos_now, pos_success,
                  pos_failure, per_share_now, price FROM gate_calls
            WHERE as_of = ? AND gate IS NULL AND pos_success IS NOT NULL
              AND pos_failure IS NOT NULL""", (last,))] if last else []
    for r in rows:
        r["span"] = round(r["pos_success"] - r["pos_failure"], 4)
        r["weight"] = (round(r["per_share_now"] / r["price"], 4)
                       if r.get("price") and r.get("per_share_now") is not None else None)
    return sorted(rows, key=lambda r: r["span"])[:limit]


def build(db_path=None, since: str = SINCE) -> dict:
    """Every signed readout since ``since`` with its reaction and the stake the book had
    recorded for it beforehand, the summary of the two, and the book's stakes today."""
    conn = db.get_connection(db_path)
    try:
        home = engines.home(db_path)
        series = backtest._series(conn)
        bars = benchmark_series.series(conn, benchmark_series.BENCHMARK)
        log_start = conn.execute("SELECT MIN(as_of) FROM model_calls").fetchone()[0]
        found = conn.execute(
            """SELECT r.company_id, c.ticker, r.drug, r.phase, r.outcome, r.event_date,
                      r.source_url, f.accepted_at
                 FROM trial_readouts r JOIN companies c ON c.id = r.company_id
                 LEFT JOIN filings f ON f.accession = r.accession
                WHERE r.outcome IN ('positive', 'negative') AND r.event_date >= ?
                ORDER BY r.event_date DESC, r.id""", (since,)).fetchall()
        rows, seen = [], set()
        for r in found:
            day = r["event_date"] or ""
            news = market_session.news_window(day, r["accepted_at"])
            # One announcement is one event, however many sources carried it.
            key = (r["ticker"], news["anchor"] if news else day,
                   (drug_names(r["drug"]) or [""])[0])
            if key in seen:
                continue
            seen.add(key)
            reaction = comparable_readouts._abnormal(
                series, bars, r["company_id"], day, r["accepted_at"])[REACTION]
            row = {"ticker": r["ticker"], "engine": home.get(r["ticker"]),
                   "drug": r["drug"], "phase": r["phase"], "outcome": r["outcome"],
                   "event_date": day, "source_url": r["source_url"],
                   "reaction": reaction, "state": None, "call_date": None,
                   "gates_on_drug": 0, "book_move": None, "ceiling": None,
                   "weight": None, "step": None, "verdict": None,
                   "implied_move": None, "implied_as_of": None}
            priced_in = [m for m in implied_record.before(conn, r["ticker"], day)
                         if in_title(r["drug"], m.get("title"))]
            if priced_in:
                m = _nearest(priced_in, day)
                row.update(implied_move=round(m["move"], 4), implied_as_of=m["as_of"])
            calls = _calls_before(conn, r["ticker"], day)
            valued = conn.execute(
                "SELECT 1 FROM model_calls WHERE ticker = ? AND as_of < ? LIMIT 1",
                (r["ticker"], day)).fetchone()
            on_drug = [c for c in calls if same_drug(
                r["drug"], c.get("asset_name"), _asset_names(conn, c.get("asset_id")))]
            if on_drug:
                call = _nearest(on_drug, day)
                got = stake(call, r["outcome"])
                row.update(state="priced", call_date=call["as_of"],
                           gates_on_drug=len(on_drug), book_move=got["move"],
                           ceiling=got["ceiling"], weight=got["weight"], step=got["step"],
                           verdict=verdict(reaction, got["move"], got["ceiling"]))
            elif valued:
                row["state"] = "no_gate"
            elif log_start and day > log_start:
                row["state"] = "not_valued"
            else:
                row["state"] = "before_log"
            for key in ("book_move", "ceiling", "weight", "step"):
                if row[key] is not None:
                    row[key] = round(row[key], 4)
            rows.append(row)
        today = book_today(conn, home)
        narrow = narrow_legs(conn)
    finally:
        conn.close()
    return {"benchmark": benchmark_series.BENCHMARK if bars else None, "since": since,
            "log_start": log_start, "summary": _summary(rows), "book_today": today,
            "narrow_legs": narrow,
            "rows": rows, "caveats": list(CAVEATS)}
