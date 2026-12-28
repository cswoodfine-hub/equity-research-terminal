"""What was said about a readout's share move before it came, and how it compared after.

``record`` is run by the scheduled refresh. For every company with a Phase 2 or 3 result
ahead it writes the pass and miss ranges of ``readout_moves`` for the day, where none is on
file, where the newest row is ``FRESH_DAYS`` old, or where a bound has moved by ``MOVED`` of
the price. Rows are never replaced.

``score`` reads each result back. A result is one company's announcement on one day, however
many of its studies read out, from the calendar's own resolutions (``catalyst_resolutions``,
met or missed). Its move is the share's over two sessions, from the last close before the
announcement, less PPH's at a market cap of $25bn or more and XBI's below it: the same
measure the ranges are made from. Beside it stand three things on file from before the day,
each with its date, and nothing worked out since:

- the range for the way the study went, and whether the move fell inside it;
- the event's own move as the options priced it (``implied_record.event_only``);
- the change in the model's own value a share for that outcome, over the price
  (``gate_calls``), which is what the terminal showed until the ranges were added.

A day with a pass and a miss together (Biogen, 3 December 2026) is listed and not scored,
because the share had both to answer to.
"""

from __future__ import annotations

import datetime as dt
import statistics

import benchmark_series
import backtest
import catalyst_outcomes
import db
import implied_record
import market_session
import readout_moves

FRESH_DAYS = 7
MOVED = .02
BOUNDS = ("pass_low", "pass_mid", "pass_high", "miss_low", "miss_mid", "miss_high")
SINCE = "2026-10-09"            # the call log's first day: nothing earlier has a dated call


def _exists(conn, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                        (table,)).fetchone() is not None


def _flat(got: dict) -> dict:
    return {**{f"{o}_{k}": round(got[o][k], 5) for o in readout_moves.OUTCOMES
               for k in ("low", "mid", "high")}, "typical": round(got["typical"], 5)}


def due(last, today: dt.date, now: dict) -> bool:
    """Whether today's range is worth a row beside the newest one on file."""
    if last is None or last["method"] != readout_moves.METHOD:
        return True
    age = (today - dt.date.fromisoformat(last["as_of"])).days
    return age >= FRESH_DAYS or any(abs(now[k] - last[k]) >= MOVED for k in BOUNDS)


def record(db_path=None, today: dt.date | None = None) -> dict:
    """Append the day's ranges. {"as_of", "companies", "ranges", "written", "no_range"}, the
    last a count by reason."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    out = {"as_of": today.isoformat(), "companies": 0, "ranges": 0, "written": 0,
           "no_range": {}}
    conn = db.get_connection(db_path)
    try:
        for c in conn.execute("SELECT id, ticker FROM companies ORDER BY ticker").fetchall():
            phases = {e["phase"] for e in readout_moves.pending(conn, c["id"])}
            if not phases:
                continue
            out["companies"] += 1
            inputs = readout_moves.company_inputs(conn, c["id"], c["ticker"])
            if inputs["why"]:
                key = inputs["why"].split(":")[0].split(" of $")[0]
                out["no_range"][key] = out["no_range"].get(key, 0) + 1
                continue
            for phase in sorted(phases):
                row = _flat(readout_moves.ranges({**inputs, "phase": phase}))
                out["ranges"] += 1
                last = conn.execute(
                    "SELECT * FROM readout_range_calls WHERE ticker = ? AND phase = ?"
                    " ORDER BY as_of DESC LIMIT 1", (c["ticker"], phase)).fetchone()
                if not due(last, today, row):
                    continue
                cur = conn.execute(
                    f"""INSERT OR IGNORE INTO readout_range_calls
                            (as_of, ticker, phase, method, close_date, market_cap_musd,
                             vol_21d, drugs_in_trials, sales_to_cap, {', '.join(BOUNDS)},
                             typical)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (today.isoformat(), c["ticker"], phase, readout_moves.METHOD,
                     inputs["close_date"], inputs["market_cap_musd"], inputs["vol_21d"],
                     inputs["drugs_in_trials"], inputs["sales_to_cap"],
                     *(row[k] for k in BOUNDS), row["typical"]))
                out["written"] += cur.rowcount
        conn.commit()
    finally:
        conn.close()
    return out


# --- after the result -----------------------------------------------------------------------
def _results(conn, since: str, ticker: str | None = None) -> list:
    """Each company's announcement day with the readouts it settled, newest first."""
    days: dict = {}
    for r in conn.execute(
            f"""SELECT c.id AS company_id, c.ticker, res.event_date, res.outcome,
                       cat.id AS catalyst_id, cat.title, cat.asset_id, cat.nct_id,
                       cat.description
                  FROM catalyst_resolutions res
                  JOIN catalysts cat ON cat.id = res.catalyst_id
                  JOIN companies c ON c.id = cat.company_id
                 WHERE res.outcome IN ('met', 'missed') AND cat.catalyst_type = 'data readout'
                   AND length(res.event_date) = 10 AND res.event_date >= ?
                   AND (? IS NULL OR c.ticker = ?) AND {catalyst_outcomes.standing('res')}
                 ORDER BY res.event_date DESC, c.ticker, res.id""", (since, ticker, ticker)).fetchall():
        study = readout_moves.study_of(conn, r["nct_id"], r["description"])
        phase = readout_moves.phase_of(study.get("phase")) or readout_moves.phase_of(r["title"])
        if phase is None:
            continue
        day = days.setdefault((r["event_date"], r["ticker"]), {
            "ticker": r["ticker"], "company_id": r["company_id"], "event_date": r["event_date"],
            "studies": {}})
        day["studies"][r["catalyst_id"]] = {"title": r["title"], "phase": phase,
                                            "outcome": r["outcome"], "nct_id": study.get("nct_id"),
                                            "asset_id": r["asset_id"]}
    out = []
    for d in days.values():
        kinds = {s["outcome"] for s in d["studies"].values()}
        d["outcome"] = "mixed" if len(kinds) > 1 else "pass" if kinds == {"met"} else "miss"
        d["phase"] = max(s["phase"] for s in d["studies"].values())
        out.append(d)
    return out


def _range_before(conn, ticker: str, phase: int, day: str) -> dict | None:
    if not _exists(conn, "readout_range_calls"):
        return None
    row = conn.execute("SELECT * FROM readout_range_calls WHERE ticker = ? AND phase = ?"
                       " AND as_of < ? ORDER BY as_of DESC LIMIT 1",
                       (ticker, phase, day)).fetchone()
    return dict(row) if row else None


def _options_before(conn, d: dict, closes: list) -> dict | None:
    """The newest options read on file for the share from before the day, the nearest expiry
    that covers it. A chain prices the share and not one study, so a read filed under
    another of the company's readouts stands for this one too."""
    if not _exists(conn, "implied_moves"):
        return None
    row = conn.execute(
        """SELECT * FROM implied_moves WHERE ticker = ? AND as_of < ? AND expiry >= ?
            ORDER BY as_of DESC, expiry LIMIT 1""",
        (d["ticker"], d["event_date"], d["event_date"])).fetchone()
    if row is None:
        return None
    got = implied_record.event_only(dict(row), closes)
    return {"as_of": row["as_of"], "quoted_at": row["quoted_at"], "expiry": row["expiry"],
            "move": row["move"], "event_move": got["event_move"]}


def _book_before(conn, d: dict) -> dict | None:
    """The change in the model's own value a share for the outcome that came, over the price,
    on the newest day before it: the largest of the gates on these studies, else of the gates
    on the same drugs."""
    marks = ",".join("?" * len(d["studies"]))
    studies = list(d["studies"].values())
    own = (f"(catalyst_id IN ({marks}) OR trial IN ({marks}))",
           [*d["studies"], *(s["nct_id"] for s in studies)])
    drug = (f"asset_id IN ({marks})", [s["asset_id"] for s in studies])
    for where, args in (own, drug):
        last = conn.execute(f"SELECT MAX(as_of) FROM gate_calls WHERE ticker = ? AND as_of < ?"
                            f" AND {where}", (d["ticker"], d["event_date"], *args)).fetchone()[0]
        if not last:
            continue
        moves = []
        for g in conn.execute(f"SELECT * FROM gate_calls WHERE ticker = ? AND as_of = ?"
                              f" AND {where}", (d["ticker"], last, *args)):
            leg = g["per_share_success"] if d["outcome"] == "pass" else g["per_share_failure"]
            if g["price"] and leg is not None and g["per_share_now"] is not None:
                moves.append((leg - g["per_share_now"]) / g["price"])
        if moves:
            return {"as_of": last, "move": max(moves, key=abs)}
    return None


def _reaction(conn, d: dict, closes: list, bars: dict, large: bool):
    """(net move, benchmark) over the record's own window, None while it has not closed."""
    news = market_session.news_window(d["event_date"])
    symbol = "PPH" if large else benchmark_series.BENCHMARK
    share = backtest.span_return({0: closes}, 0, news["anchor"], 0, news["sessions"])
    fund = benchmark_series.span(bars[symbol], news["anchor"], 0, news["sessions"])
    return (None if share is None or fund is None else share - fund), symbol


def score(db_path=None, since: str = SINCE, ticker: str | None = None) -> dict:
    """{"rows", "summary"}: every result since ``since`` beside what was on file before it."""
    conn = db.get_connection(db_path)
    try:
        bars = {s: benchmark_series.series(conn, s) for s in ("PPH", benchmark_series.BENCHMARK)}
        rows, series, large = [], {}, {}
        for d in _results(conn, since, ticker):
            t = d["ticker"]
            if t not in series:
                series[t] = implied_record.closes(conn, t)
                cap = readout_moves.company_inputs(conn, d["company_id"], t)["market_cap_musd"]
                large[t] = (cap or 0) >= readout_moves.LARGE_MUSD
            said = _range_before(conn, t, d["phase"], d["event_date"])
            big = said["market_cap_musd"] >= readout_moves.LARGE_MUSD if said else large[t]
            move, symbol = _reaction(conn, d, series[t], bars, big)
            row = {"ticker": t, "event_date": d["event_date"], "outcome": d["outcome"],
                   "phase": d["phase"], "large": big, "studies": [
                       {"title": s["title"], "outcome": s["outcome"]}
                       for s in d["studies"].values()],
                   "move": move, "benchmark": symbol, "range": None, "inside": None,
                   "options": _options_before(conn, d, series[t]), "book": None}
            if d["outcome"] != "mixed":
                row["book"] = _book_before(conn, d)
                if said:
                    o = d["outcome"]
                    row["range"] = {"as_of": said["as_of"], "method": said["method"],
                                    "low": said[f"{o}_low"], "mid": said[f"{o}_mid"],
                                    "high": said[f"{o}_high"]}
                    if move is not None:
                        row["inside"] = said[f"{o}_low"] <= move <= said[f"{o}_high"]
            rows.append(row)
        first = (conn.execute("SELECT MIN(as_of) FROM readout_range_calls").fetchone()[0]
                 if _exists(conn, "readout_range_calls") else None)
    finally:
        conn.close()
    return {"since": since, "ranges_from": first, "rows": rows, "summary": _summary(rows)}


def _median(values: list):
    return round(statistics.median(values), 5) if values else None


def _summary(rows: list) -> dict:
    """Each of the three against the moves it was on file for. The medians of a pair are over
    the same results, so they can be read against each other."""
    done = [r for r in rows if r["move"] is not None and r["outcome"] != "mixed"]
    ranged = [r for r in done if r["inside"] is not None]
    priced = [r for r in done if (r["options"] or {}).get("event_move") is not None]
    booked = [r for r in done if r["book"]]
    return {
        "results": len(done), "mixed": sum(r["outcome"] == "mixed" for r in rows),
        "waiting": sum(r["move"] is None for r in rows),
        "range": {"results": len(ranged), "inside": sum(r["inside"] for r in ranged)},
        "options": {"results": len(priced),
                    "median_said": _median([r["options"]["event_move"] for r in priced]),
                    "median_actual": _median([abs(r["move"]) for r in priced])},
        "book": {"results": len(booked),
                 "median_said": _median([abs(r["book"]["move"]) for r in booked]),
                 "median_actual": _median([abs(r["move"]) for r in booked])}}
