"""The model's calls, recorded each day as they were made, and scored as the market answers.

A disagreement with the price is not an edge until it is shown to be right more often than
chance. That needs a record of what the model said on the day, before the outcome was known,
which no later rebuild of the book can produce honestly: a value recomputed today for a past
date carries everything learnt since. So the record is written once a day, at the end of the
scheduled refresh, and a row is never updated (``model_calls`` and ``gate_calls``, migration
085). The history export carries both tables, so the daily commit is the dated proof.

Scoring (``score``) asks two questions of the record:

- Does the model's 12-month upside rank the companies by what they then returned against
  the sector? Per day, the rank correlation (Spearman) between the upside and the return
  over the horizon less XBI's, averaged over days: the information coefficient. The same is
  done for the analysts' targets, so the model is scored against the street, not in a vacuum.
  The hit rate is the share of calls whose upside had the sign of the excess return, and the
  spread is the top third's excess return less the bottom third's.
- Are the gate odds calibrated? A gate is scored on the last call made strictly before
  its event, the outcome attributed by the catalyst that resolved or by the gate's own
  study and nothing else (``scored_gates``): the Brier score, and the share that passed in
  each band of odds. ``odds_calibration`` sets that beside a constant and the published
  table, with the AUC and the intervals that say whether a stake is an edge.

Horizons are calendar days from the close the call was made against. A call is scored at a
horizon only once the horizon has passed and a close exists within five days of its end.
Daily calls overlap, so the days are not independent; the count of days a horizon apart is
reported beside the average so the evidence is not overstated.

A call is scored twice. The recorded basis starts from the price the call carries, which
is what the book saw. The settled basis starts from the close of that session
(``price_record.settled_close``), because until 2026-11-23 a run that fired mid-session
priced the day's calls off the last trade, and the benchmark leg and the end of the window
are both closes. Neither replaces the other: ``settled`` sits beside the recorded scores
with the number of calls it repriced.

A company the page shows no value for is recorded too, in ``call_refusals`` with the
page's reason (migration ``first_call_stands``), so a day's record is every company the book covers: its
calls and its refusals. ``model_calls`` still holds a valued call and nothing else. Until
2026-12-27 a refused company left no row at all, 69 of 76 on the record, and a company
the run missed could not be told from one it refused.

Off when ``ER_TOOL_CALL_LOG=0``, which the test suite sets, so a test that runs the
scheduled refresh never values the book.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import subprocess
from pathlib import Path

import benchmark_series
import db
import price_record

HORIZONS = {"1m": 30, "3m": 91, "6m": 182, "12m": 365}
BENCHMARK = benchmark_series.BENCHMARK   # XBI; benchmark_series says why
# A horizon's end must have a close within this many days, so a stale price never stands in
# for the end of a window.
END_SLACK_DAYS = 5
MIN_NAMES = 5                       # a day's cross-section needs at least this many calls
ODDS_BANDS = ((0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.0001))
LENS_MIDS = {"targets": "target", "pe_ntm": "pe_mid", "ev_sales": "ev_sales_mid",
             "precedents": "precedents_mid"}


def enabled() -> bool:
    return os.getenv("ER_TOOL_CALL_LOG", "1") != "0"


def code_version() -> str | None:
    """The commit that computed the calls: the runner's own on GitHub, else the checkout's."""
    if os.getenv("GITHUB_SHA"):
        return os.environ["GITHUB_SHA"][:12]
    try:
        out = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"],
                             cwd=Path(__file__).resolve().parent, capture_output=True,
                             text=True, timeout=10)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def modelled_tickers(conn) -> list[str]:
    """Every company the model values: one with at least one asset carrying assumptions,
    and one whose filings say no programme is left (no_programme_left.py), valued on its
    balance sheet with no asset to carry assumptions."""
    import no_programme_left
    modelled = {r[0] for r in conn.execute(
        """SELECT DISTINCT c.ticker FROM companies c
             JOIN assets a ON a.owner_company_id = c.id
             JOIN assumptions s ON s.asset_id = a.id""")}
    listed = {r[0] for r in conn.execute("SELECT ticker FROM companies")}
    return sorted(modelled | (set(no_programme_left.load()) & listed))


def covered_tickers(conn) -> list[str]:
    """Every company the book covers. The day's record asks each of them for its value:
    one the model values makes a call, one it does not makes a refusal with the reason
    (``modelled_tickers`` is the first kind, and five of the 76 on 2026-12-27 were of
    the second and never asked)."""
    return [r[0] for r in conn.execute("SELECT ticker FROM companies ORDER BY ticker")]


def _cohort(conn, ticker: str, db_path) -> str | None:
    try:
        import engines
        import fx
        import productivity
        cid = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                           (ticker,)).fetchone()[0]
        rates = fx.latest_usd_rates(db_path)
        return engines.assign(conn, cid, productivity.latest_revenue(conn, cid, rates))
    except Exception:
        return None


def _call_row(as_of, ticker, fair, cohort, version, run_id,
              source: str = "scheduled") -> dict | None:
    """The day's company call from ``fair_value.company``, or None when it did not value."""
    if not fair or not fair.get("ok") or fair.get("equity_per_share") is None:
        return None
    rating = fair.get("rating") if isinstance(fair.get("rating"), dict) else {}
    lenses = {lens.get("key"): lens for lens in fair.get("lenses") or []
              if isinstance(lens, dict)}
    target = lenses.get("targets") or {}
    row = {
        "as_of": as_of, "ticker": ticker, "cohort": cohort,
        "price": rating.get("close") if rating.get("close") is not None else fair.get("close"),
        "price_date": str(fair.get("price_date") or "")[:10] or None,
        "fair_value": fair.get("equity_per_share"),
        "value_today": rating.get("value_today"), "low_today": rating.get("low_today"),
        "high_today": rating.get("high_today"), "forward_12m": rating.get("forward_12m"),
        "upside_12m": rating.get("upside_12m"),
        "rating": rating.get("model_rating", rating.get("rating")) if rating.get("ok", True) else None,
        "cost_of_equity": rating.get("cost_of_equity"),
        "target_low": target.get("low"), "target_mid": target.get("mid"),
        "target_high": target.get("high"),
        "code_version": version, "refresh_run_id": run_id,
        "source": source,
        # How much of the value rests on the street's own figures (provenance.py,
        # roadmap R5; migration 137), so a page reading the record shows no call where
        # the page itself would show none.
        "c_share": (fair.get("provenance") or {}).get("c_share"),
    }
    for key, column in LENS_MIDS.items():
        if column != "target":
            row[column] = (lenses.get(key) or {}).get("mid")
    return row


def _refusal_row(as_of, ticker, fair, version, run_id,
                 source: str = "scheduled") -> dict | None:
    """The day's refusal where ``fair_value.company`` gave no value, in the page's own
    words. None for a ticker the book does not hold, and for a company that was valued."""
    if not isinstance(fair, dict):
        return None
    if fair.get("ok") and fair.get("equity_per_share") is not None:
        return None
    return {"as_of": as_of, "ticker": ticker,
            "reason": str(fair.get("reason") or "no value was given, and no reason"),
            "price": fair.get("close"),
            "price_date": str(fair.get("price_date") or "")[:10] or None,
            "code_version": version, "refresh_run_id": run_id, "source": source}


def _gate_rows(as_of, ticker, stakes, price, version, run_id,
               source: str = "scheduled") -> list[dict]:
    """The day's priced gates from ``forecast_view.catalyst_stakes``, each leg a share."""
    shares = (stakes or {}).get("diluted_shares")
    out = []
    for g in (stakes or {}).get("priced") or []:
        if not isinstance(g, dict) or not g.get("priced"):
            continue
        # The legs are in millions; a share of each is the stake's own per-share swing over
        # its swing, so the record uses exactly the figure the gate page shows. Without one,
        # millions over the diluted share count.
        if g.get("per_share") is not None and g.get("swing"):
            factor = g["per_share"] / g["swing"]
        else:
            factor = 1e6 / shares if shares else None
        per = (lambda v, f=factor: v * f if v is not None and f else None)
        out.append({
            "as_of": as_of, "ticker": ticker, "catalyst_id": g.get("id"),
            "asset_id": g.get("asset_id"), "asset_name": g.get("asset_name"),
            "gate": g.get("gate"), "gate_label": g.get("gate_label"),
            "trial": g.get("gate_trial") or g.get("trial"),
            "expected_date": g.get("expected_date"),
            "date_confidence": g.get("date_confidence"), "p_gate": g.get("p_gate"),
            "pos_now": g.get("pos_now"), "pos_success": g.get("pos_success"),
            "pos_failure": g.get("pos_failure"),
            "per_share_now": per(g.get("rnpv_now")),
            "per_share_success": per(g.get("rnpv_success")),
            "per_share_failure": per(g.get("rnpv_failure")),
            "price": price, "code_version": version, "refresh_run_id": run_id,
            "source": source,
        })
    return out


def _has_table(conn, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                        (table,)).fetchone() is not None


def _insert(conn, table: str, row: dict) -> bool:
    cols = list(row)
    cur = conn.execute(
        f"INSERT OR IGNORE INTO {table} ({', '.join(cols)}) "
        f"VALUES ({', '.join('?' * len(cols))})", [row[c] for c in cols])
    return cur.rowcount == 1


def record(db_path=None, as_of: str | None = None, run_id: int | None = None,
           tickers: list[str] | None = None, fair_fn=None, stakes_fn=None,
           source: str = "scheduled") -> dict:
    """Write the day's calls: one per company the model values and one per priced gate,
    and a refusal for each company it does not value (``call_refusals``). A company
    already recorded for the day is left as it was, so a second run never rewrites a call.
    ``fair_fn`` and ``stakes_fn`` are injectable for tests."""
    if not enabled():
        return {"skipped": "ER_TOOL_CALL_LOG=0"}
    if fair_fn is None or stakes_fn is None:
        import fair_value
        import forecast_view
        fair_fn = fair_fn or (lambda t: fair_value.company(db_path, t))
        stakes_fn = stakes_fn or (lambda t: forecast_view.catalyst_stakes(db_path, t))
    as_of = as_of or dt.datetime.now(dt.timezone.utc).date().isoformat()
    version = code_version()
    conn = db.get_connection(db_path)
    written = {"as_of": as_of, "calls": 0, "gates": 0, "kept": 0, "refused": 0,
               "errors": []}
    try:
        # What made each call: the code, uncommitted edits included, and the inputs it
        # read (fingerprint.py, migration 136). Null where either cannot be computed.
        import fingerprint
        stamp = fingerprint.Stamp(conn, "model_calls")
        refusals = _has_table(conn, "call_refusals")
        for ticker in tickers if tickers is not None else covered_tickers(conn):
            try:
                fair = fair_fn(ticker)
                row = _call_row(as_of, ticker, fair,
                                _cohort(conn, ticker, db_path), version, run_id,
                                source)
                if row is None:
                    # No value on the page is a refusal on the record, with the reason,
                    # and not a missing row. Written once a day like a call.
                    refusal = _refusal_row(as_of, ticker, fair, version, run_id, source)
                    if refusal is not None and refusals:
                        refusal.update(stamp.of(conn, ticker=ticker))
                        written["refused"] += int(_insert(conn, "call_refusals", refusal))
                        conn.commit()
                    continue
                row.update(stamp.of(conn, ticker=ticker))
                if _insert(conn, "model_calls", row):
                    written["calls"] += 1
                else:
                    written["kept"] += 1
                for g in _gate_rows(as_of, ticker, stakes_fn(ticker), row["price"],
                                    version, run_id, source):
                    written["gates"] += int(_insert(conn, "gate_calls", g))
                conn.commit()
            except Exception as exc:          # one company never stops the record
                written["errors"].append(f"{ticker}: {type(exc).__name__}: {exc}")
        written["errors"] += stamp.errors
    finally:
        conn.close()
    return written


# --- scoring -------------------------------------------------------------------------
def _close_on(conn, ticker: str, day: str) -> tuple | None:
    """(date, close) of the last daily close on or before ``day``."""
    row = conn.execute(
        """SELECT substr(p.as_of, 1, 10) AS d, p.close FROM prices p
             JOIN companies c ON c.id = p.company_id
            WHERE c.ticker = ? AND p.interval = '1d' AND p.close IS NOT NULL
              AND substr(p.as_of, 1, 10) <= ?
            ORDER BY p.as_of DESC LIMIT 1""", (ticker, day)).fetchone()
    return (row["d"], row["close"]) if row else None


def _bench_on(conn, day: str) -> tuple | None:
    """(date, close) of the benchmark's last bar on or before ``day``, adjusted."""
    return benchmark_series.on_or_before(benchmark_series.series(conn, BENCHMARK), day)


def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def spearman(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 2:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    sxy = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    sxx = sum((a - mx) ** 2 for a in rx)
    syy = sum((b - my) ** 2 for b in ry)
    return sxy / (sxx * syy) ** 0.5 if sxx and syy else None


def _excess(conn, call, days: int, today: dt.date, price: float | None = None) -> float | None:
    """The call's return over ``days`` from its close, less the benchmark's over the same
    dates (XBI; benchmark_series says why not the book's own universe or PPH). ``price``
    stands in for the call's recorded price as the start, for the settled basis."""
    start = call["price_date"] or call["as_of"]
    base = call["price"] if price is None else price
    if not base or not start:
        return None
    end = dt.date.fromisoformat(start) + dt.timedelta(days=days)
    if end > today:
        return None
    stock, bench0 = _close_on(conn, call["ticker"], end.isoformat()), _bench_on(conn, start)
    bench1 = _bench_on(conn, end.isoformat())
    if not (stock and bench0 and bench1 and bench0[1]):
        return None
    if (end - dt.date.fromisoformat(stock[0])).days > END_SLACK_DAYS or \
            (end - dt.date.fromisoformat(bench1[0])).days > END_SLACK_DAYS:
        return None
    return (stock[1] / base - 1) - (bench1[1] / bench0[1] - 1)


def _horizon_score(by_day: dict, days: int) -> dict:
    """Average the per-day cross-sections for one predictor at one horizon."""
    ics, hits, spreads, n_calls = [], [], [], 0
    for day in sorted(by_day):
        pairs = by_day[day]
        n_calls += len(pairs)
        if len(pairs) < MIN_NAMES:
            continue
        xs, ys = [p[0] for p in pairs], [p[1] for p in pairs]
        ic = spearman(xs, ys)
        if ic is not None:
            ics.append((day, ic))
        hits += [(x > 0) == (y > 0) for x, y in pairs if x != 0]
        ranked = sorted(pairs)
        third = max(1, len(ranked) // 3)
        spreads.append(sum(y for _x, y in ranked[-third:]) / third
                       - sum(y for _x, y in ranked[:third]) / third)
    # Days a full horizon apart, the honest count of independent windows.
    spaced, last = 0, None
    for day, _ic in ics:
        d = dt.date.fromisoformat(day)
        if last is None or (d - last).days >= days:
            spaced, last = spaced + 1, d
    return {"calls": n_calls, "days": len(ics), "independent_days": spaced,
            "ic": sum(i for _d, i in ics) / len(ics) if ics else None,
            "hit_rate": sum(hits) / len(hits) if hits else None,
            "top_minus_bottom": sum(spreads) / len(spreads) if spreads else None}


_NCT = re.compile(r"NCT\d{8}")
_CTGOV = "https://clinicaltrials.gov/study/"


def study_of(row) -> str | None:
    """The registry study a calendar row stands for: its own number, the registry page it
    links, or the number its description leads with, which is how the calendar files a
    study. None for a row that names no study (a PDUFA date, a filing)."""
    keys = row.keys() if hasattr(row, "keys") else ()
    if "nct_id" in keys and row["nct_id"]:
        return str(row["nct_id"]).strip()
    url = str(row["source_url"] or "") if "source_url" in keys else ""
    if url.startswith(_CTGOV) and _NCT.fullmatch(url[len(_CTGOV):].split("?")[0] or ""):
        return url[len(_CTGOV):].split("?")[0]
    lead = _NCT.match(str(row["description"] or "")) if "description" in keys else None
    return lead.group(0) if lead else None


def _gate_outcomes(conn) -> list:
    """Resolved gates: each standing met or missed resolution on the calendar, one a
    catalyst, with the study it settled and the day the market knew.

    Dated by the event (``catalyst_resolutions.event_date``), never by when the row last
    changed: ``catalysts.updated_at`` moves with any later edit, and a call made after the
    result would then count as a prediction of it (audit W7-04). A resolution with no
    event day dates nothing and scores nothing.

    A resolution read from the registry is dated by the registry's update, which can
    follow the stop by months. A call made in between was made after the fact, so for
    those the latest day a call counts as a prediction is the trial's own due date
    (``late``)."""
    import catalyst_outcomes
    latest: dict = {}
    for r in conn.execute(
            """SELECT r.id, r.catalyst_id, r.outcome, r.event_date, r.source,
                      c.company_id, c.expected_date, c.nct_id, c.source_url, c.description
                 FROM catalyst_resolutions r JOIN catalysts c ON c.id = r.catalyst_id
                WHERE r.outcome IN ('met', 'missed') AND """
            + catalyst_outcomes.standing("r") + " ORDER BY r.id"):
        day = str(r["event_date"] or "")[:10]
        if len(day) != 10:
            continue
        registry = str(r["source"] or "").startswith("trial_readouts:registry")
        latest[r["catalyst_id"]] = {
            "catalyst_id": r["catalyst_id"], "passed": r["outcome"] == "met", "date": day,
            "study": study_of(r), "source": r["source"],
            "late": (str(r["expected_date"] or "")[:10] or None) if registry else None}
    return list(latest.values())


def _before(call: dict, outcome: dict) -> bool:
    """Whether a call was made in time to count as a prediction of the outcome."""
    if call["as_of"] >= outcome["date"]:
        return False
    late = outcome.get("late")
    return not (late and call["as_of"] >= late)


def scored_gates(conn) -> list:
    """Every resolved gate scored once, on the last call made strictly before its event.

    An outcome is the gate's where the call was made on the catalyst that resolved, or,
    where no call was, where the call's own deciding study (``gate_calls.trial``) is the
    study that resolved. Nothing else: a readout of another study of the same drug
    credits no gate. Matching by company, drug and phase scored Lilly's two retatrutide
    gates on one readout and Biogen's litifilimab as passed and failed on one day (audit
    W7-04). A gate is scored at most once, on its own catalyst's resolution first, and a
    resolution scores at most one gate."""
    calls_by_catalyst: dict = {}
    calls_by_study: dict = {}
    for g in conn.execute(
            """SELECT id, as_of, ticker, catalyst_id, asset_id, asset_name, gate, gate_label,
                      trial, p_gate, pos_now, pos_success, pos_failure
                 FROM gate_calls ORDER BY as_of, id"""):
        p = p_in_force(g)
        if p is None:
            continue
        call = {**dict(g), "p": p}
        calls_by_catalyst.setdefault(g["catalyst_id"], []).append(call)
        if g["trial"]:
            calls_by_study.setdefault(str(g["trial"]).strip(), []).append(call)
    outcomes = _gate_outcomes(conn)
    scored, done, waiting = [], set(), []

    def row(call, outcome, how):
        return {"gate_catalyst_id": call["catalyst_id"],
                "resolved_catalyst_id": outcome["catalyst_id"], "attributed_by": how,
                "ticker": call["ticker"], "asset_id": call["asset_id"],
                "asset_name": call["asset_name"], "gate": call["gate"],
                "gate_label": call["gate_label"], "trial": call["trial"],
                "study": outcome["study"], "called_on": call["as_of"],
                "event_date": outcome["date"], "p": call["p"],
                "passed": outcome["passed"], "source": outcome["source"]}

    for outcome in outcomes:
        own = [c for c in calls_by_catalyst.get(outcome["catalyst_id"], [])
               if _before(c, outcome)]
        if own:
            scored.append(row(own[-1], outcome, "catalyst"))
            done.add(outcome["catalyst_id"])
        elif outcome["study"]:
            waiting.append(outcome)
    for outcome in waiting:
        theirs = [c for c in calls_by_study.get(outcome["study"], [])
                  if _before(c, outcome) and c["catalyst_id"] not in done]
        if theirs:
            scored.append(row(theirs[-1], outcome, "study"))
            done.add(theirs[-1]["catalyst_id"])
    return sorted(scored, key=lambda r: (r["event_date"], r["gate_catalyst_id"] or 0))


def p_in_force(row) -> float | None:
    """The odds the model actually had on a gate, named or not.

    ``p_gate`` is the published transition for a gate the model derived (p3_to_nda and
    the like). A gate priced on the analyst's own stated legs has no named transition, so
    the column is null, and calibration skipped those rows entirely: twelve per cent of
    the book, including the widest events in it, could never be scored however long the
    record ran.

    The odds are in the legs regardless. The probability in force satisfies
    ``pos_now = p * pos_success + (1 - p) * pos_failure``, so it inverts whenever the two
    legs differ. A row whose legs are equal decides nothing and still scores nothing.
    """
    stated = row["p_gate"] if "p_gate" in row.keys() else None
    if stated is not None:
        return float(stated)
    now, win, lose = row["pos_now"], row["pos_success"], row["pos_failure"]
    if now is None or win is None or lose is None or win == lose:
        return None
    p = (now - lose) / (win - lose)
    return p if 0.0 <= p <= 1.0 else None


def _calibration(conn) -> dict:
    """Each resolved gate on the last call made strictly before its event, attributed by
    catalyst or by the gate's own study (``scored_gates``): Brier score and the share that
    passed in each band of odds. The baselines, the AUC and the intervals that say
    whether the odds are an edge are ``odds_calibration.report``."""
    scored = [(r["p"], r["passed"]) for r in scored_gates(conn)]
    bands = []
    for lo, hi in ODDS_BANDS:
        inside = [passed for p, passed in scored if lo <= p < hi]
        bands.append({"odds": f"{lo:.0%} to {min(hi, 1):.0%}", "gates": len(inside),
                      "passed": (sum(inside) / len(inside)) if inside else None})
    return {"resolved": len(scored),
            "brier": (sum((p - float(passed)) ** 2 for p, passed in scored) / len(scored)
                      if scored else None),
            "bands": bands,
            "attribution": "by the resolved catalyst, else by the gate's own study; dated "
                           "by the event"}


def _odds_report(conn) -> dict | None:
    import odds_calibration
    try:
        return odds_calibration.report(conn=conn)
    except Exception as exc:  # noqa: BLE001  the scores still stand without it
        return {"edge_shown": False, "error": f"{type(exc).__name__}: {exc}",
                "line": "Not an edge: the record of resolved gates could not be read."}


def score(db_path=None, today: dt.date | None = None, cohort: str | None = None) -> dict:
    """The record scored so far, per horizon, for the model's upside and the analysts'
    targets, and the gate odds' calibration. ``cohort`` limits the companies scored."""
    today = today or dt.date.today()
    conn = db.get_connection(db_path)
    try:
        sql = "SELECT * FROM model_calls WHERE upside_12m IS NOT NULL"
        args: tuple = ()
        if cohort:
            sql, args = sql + " AND cohort = ?", (cohort,)
        calls = conn.execute(sql + " ORDER BY as_of", args).fetchall()
        first = calls[0]["as_of"] if calls else None
        # The close each call's session settled at, read once. None where the daily
        # series has not moved past that session, and the recorded price then stands.
        closes = {c["id"]: price_record.settled_close(
            conn, c["ticker"], c["price_date"] or c["as_of"]) for c in calls}
        repriced = {c["id"] for c in calls
                    if price_record.differs(c["price"], closes[c["id"]])}
        horizons = {}
        for name, days in HORIZONS.items():
            model, street = {}, {}
            model_s, street_s, moved = {}, {}, 0
            for c in calls:
                ex = _excess(conn, c, days, today)
                if ex is None:
                    continue
                model.setdefault(c["as_of"], []).append((c["upside_12m"], ex))
                if c["target_mid"] and c["price"]:
                    street.setdefault(c["as_of"], []).append(
                        (c["target_mid"] / c["price"] - 1, ex))
                # The same call from the close of its session. The upside is restated
                # against that close too, since it was a ratio to the recorded price.
                base = closes[c["id"]] if c["id"] in repriced else c["price"]
                ex_s = ex if c["id"] not in repriced else _excess(conn, c, days, today, base)
                if ex_s is None:
                    continue
                moved += c["id"] in repriced
                upside = (c["forward_12m"] / base - 1
                          if c["id"] in repriced and c["forward_12m"] else c["upside_12m"])
                model_s.setdefault(c["as_of"], []).append((upside, ex_s))
                if c["target_mid"] and base:
                    street_s.setdefault(c["as_of"], []).append(
                        (c["target_mid"] / base - 1, ex_s))
            horizons[name] = {"days": days, "model": _horizon_score(model, days),
                              "street": _horizon_score(street, days),
                              "settled": {"model": _horizon_score(model_s, days),
                                          "street": _horizon_score(street_s, days),
                                          "repriced": moved},
                              "first_scored": (dt.date.fromisoformat(first)
                                               + dt.timedelta(days=days)).isoformat()
                              if first else None}
        return {"benchmark": BENCHMARK, "today": today.isoformat(), "cohort": cohort,
                "calls": len(calls), "first_call": first,
                "companies": len({c["ticker"] for c in calls}),
                "horizons": horizons, "gates": _calibration(conn),
                # Brier against a constant and the published table, the AUC, the
                # intervals and whether a stake may be read as an edge (R7).
                "odds_calibration": _odds_report(conn),
                # How many calls carry a price that was not the close of its session,
                # and how many cannot be checked yet because the session has not settled.
                "price_basis": {
                    "repriced_calls": len(repriced),
                    "not_yet_settled": sum(1 for c in calls if closes[c["id"]] is None),
                    "reading": ("model and street are scored from the price each call "
                                "recorded; settled scores the same calls from the close "
                                "of that session, restating the upside against it")}}
    finally:
        conn.close()


def refusals(db_path=None, as_of: str | None = None) -> list[dict]:
    """The companies a day's record could not value, with the reason; the newest day
    where none is named."""
    conn = db.get_connection(db_path)
    try:
        if not _has_table(conn, "call_refusals"):
            return []
        day = as_of or conn.execute("SELECT MAX(as_of) FROM call_refusals").fetchone()[0]
        return [dict(r) for r in conn.execute(
            "SELECT * FROM call_refusals WHERE as_of = ? ORDER BY ticker", (day,))]
    finally:
        conn.close()


def history(db_path=None, ticker: str = "") -> list[dict]:
    """Every call on file for one company, oldest first."""
    conn = db.get_connection(db_path)
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM model_calls WHERE ticker = ? ORDER BY as_of", (ticker.upper(),))]
    finally:
        conn.close()
