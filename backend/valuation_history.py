"""What the book said a company was worth, kept, and then read against what happened.

Every other claim in this book is tested against something. A debt line reconciles to the
filing or the sum refuses it; a forecast reconciles to the company's own guidance; a
change signal is measured against the forward abnormal return it preceded (``backtest``).
The valuation is the one claim that was never tested, and it could not be: the snapshot
history records the sources a call is built from, never the call, so there was nothing to
read back.

Two halves, and only the first can run today.

``record`` writes one row per company per price date, and the first one stands. A refusal
is written too, with its reason, because a refusal is a call as much as a number is and a
book that remembered only its answers would flatter itself.

The first call stands because the price date is not the day the call was made. Every run
until the next close sees the same price date, so the Saturday, Sunday and Monday morning
runs all value Friday's close, and until 2026-12-27 each replaced the row the one before
had written: 1,129 rows over 12 price dates between 20 November and 26 December, and on
26 December all 76 calls of the 24th, rewritten by code merged after that close (swarm
finding SM-3). A call read against the return from a close has to be the one made on
that close's information. So a row is written once and never replaced (``first_call``,
migration ``first_call_stands``), and what a later run makes of the same price date is kept beside it
(``valuation_snapshot_revisions``), which also shows how far the same close moved between
two runs. Rows written before the rule are left as they are and carry no ``first_call``:
which run wrote each cannot be read back, so ``build`` counts them and does not score
them.

The figure kept is the one the company's page shows (``fair_value.headline``), so the
record and the page cannot differ. A company with nothing modelled is a refusal here as
it is there, where the sum of the parts alone would have recorded its net cash as a call.

``build`` reads those rows back against the price series, the way ``backtest`` reads a
change: the company's own return over the window less the equal-weight return of the rest
of the universe, so a sector move is not read as the book being right. It groups by the
upside the book published, because the question is not whether the level is accurate (it
is a different model from the market's and will differ) but whether it ranks: did the
names the book called cheap beat the names it called dear.

It will say "not enough history yet" for months, and should. A twelve-month window needs
twelve months. Saying so is the point: the alternative is a number computed on four weeks
that reads like evidence.
"""

from __future__ import annotations

import bisect
import datetime as dt
from collections import defaultdict

import benchmark_series
import db

# Forward windows, in trading days. A valuation is a slower claim than an approval, so
# these run from a month to a year where ``backtest``'s run to a month.
WINDOWS = (
    {"key": "fwd_1m", "label": "1 month", "days": 21},
    {"key": "fwd_3m", "label": "3 months", "days": 63},
    {"key": "fwd_6m", "label": "6 months", "days": 126},
    {"key": "fwd_12m", "label": "12 months", "days": 252},
)

# Below this a window is reported as thin rather than as a result. Twenty names is not a
# p-value either, and the view says so, but under it the mean is one or two companies.
MIN_OBSERVATIONS = 20


TABLE, REVISIONS = "valuation_snapshots", "valuation_snapshot_revisions"


def _columns(conn, table: str) -> set:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def _insert(conn, table: str, row: dict, held: set) -> bool:
    """One row, in the columns the table has; False where its key is already taken. Never
    replaces: a row of the record is written once."""
    cols = [c for c in row if c in held]
    if not cols:
        return False                       # a book the table's migration has not reached
    cur = conn.execute(
        f"INSERT OR IGNORE INTO {table} ({', '.join(cols)}) "
        f"VALUES ({', '.join('?' * len(cols))})", [row[c] for c in cols])
    return cur.rowcount == 1


def record(db_path=None, run_id: int | None = None, tickers=None,
           now: dt.datetime | None = None) -> dict:
    """Write today's call for every company the book covers. Returns counts.

    Keyed on (company, price date), and the first call stands: a run that finds a price
    date already called writes its figure to ``valuation_snapshot_revisions`` and leaves
    the call alone. ``written`` counts first calls, ``revised`` the reruns kept beside
    one, ``refused`` the rows of either kind that carry no value. ``now`` is the time of
    the run, for a test that records on two days.
    """
    import breakpoints
    import fair_value
    import fingerprint

    conn = db.get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT id, ticker FROM companies ORDER BY ticker").fetchall()
        wanted = {t.upper() for t in tickers} if tickers else None
        written = revised = refused = skipped = 0
        stamp = (now or dt.datetime.now(dt.timezone.utc)).strftime("%Y-%m-%d %H:%M:%S")
        # What made each figure: the code, uncommitted edits included, and the inputs it
        # read (fingerprint.py, migration 136). The book's half is hashed once, here.
        made_by = fingerprint.Stamp(conn, TABLE)
        held = {table: _columns(conn, table) for table in (TABLE, REVISIONS)}
        for row in rows:
            if wanted and row["ticker"].upper() not in wanted:
                continue
            try:
                # The book the page's value is read from, which values the company once:
                # its verdict is the sum of the parts, and the headline is what the page
                # shows of it.
                book = breakpoints.Book(db_path, row["ticker"])
                shown = fair_value.headline(book)
            except Exception:                                      # noqa: BLE001
                skipped += 1
                continue
            verdict = book.verdict
            sotp = (verdict or {}).get("sotp") or {}
            close = sotp.get("close")
            if not close or shown is None:
                skipped += 1
                continue
            equity = shown["value"]
            # Every reason, where there is no figure, not the first one the list happens
            # to hold: BioMarin is refused because none of what it sells is modelled and
            # also carries no CAPM components, and recording either alone would send a
            # later reader after the wrong thing. The page's reason leads, since it is
            # the one the analyst reads: "enterprise value is not on file" for a company
            # with nothing modelled, whose net cash the sum of the parts would otherwise
            # have left here as a call.
            missing = sotp.get("missing") or []
            why = None
            if equity is None:
                said = [shown.get("reason")] + [m for m in missing
                                                if m != shown.get("reason")]
                why = "; ".join(s for s in said if s) or "no equity value"
            # The sum of the parts' own upside where it is the figure shown, to the last
            # digit as before; the same ratio on the register's figure where that is.
            upside = None
            if equity is not None:
                upside = (sotp.get("upside_today")
                          if equity == sotp.get("equity_per_share")
                          else equity / close - 1.0)
            call = {
                "company_id": row["id"],
                "as_of": sotp.get("price_date") or stamp[:10],
                "captured_at": stamp, "close": close, "equity_per_share": equity,
                "upside": upside,
                "coverage_share": ((verdict or {}).get("coverage") or {}).get("share"),
                "marketed_per_share": (sotp.get("marketed") or {}).get("per_share"),
                "pipeline_per_share": (sotp.get("pipeline") or {}).get("per_share"),
                # From 2026-12-23 the launches the research budget buys, gross
                # (migration 135); the net programme is research_per_share.
                "future_per_share": (sotp.get("research") or {}).get("launches_per_share"),
                # The deals, so a later reader can tell a call moved by a purchase from
                # one moved by the model: the bought assets inside the value, the price
                # of deals closed after the balance sheet, the tranches still owed (both
                # negative, as the bridge shows them), the price of deals agreed and
                # counted (negative), and the value without them (migration 124).
                "acquired_per_share": (sotp.get("acquired") or {}).get("per_share"),
                "paid_after_per_share": sotp.get("paid_after_per_share"),
                "owed_on_deals_per_share": sotp.get("owed_on_deals_per_share"),
                "pending_price_per_share": sotp.get("pending_price_per_share"),
                "without_pending_per_share": sotp.get("without_pending_per_share"),
                "refused": why, "refresh_run_id": run_id,
                # The company's own lines (roadmap R2 to R4, migration 135).
                "research_per_share": (sotp.get("research") or {}).get("per_share"),
                "g_and_a_per_share": (sotp.get("g_and_a") or {}).get("per_share"),
                "financing_per_share": sotp.get("financing_per_share"),
                "tax_adjustment_per_share": (sotp.get("tax_adjustment") or {}).get("per_share"),
                "development_per_share": (sotp.get("development") or {}).get("per_share"),
            }
            # Each row carries the fingerprints of the run that wrote it, nulls included:
            # the call its own, a revision its own, so neither ever reads as the other's.
            call.update(made_by.of(conn, ticker=row["ticker"], company_id=row["id"]))
            if _insert(conn, TABLE, {**call, "first_call": 1}, held[TABLE]):
                written += 1
            elif _insert(conn, REVISIONS, call, held[REVISIONS]):
                revised += 1
            else:
                # The same run recorded twice in one second, or a book migration ``first_call_stands`` has
                # not reached: nothing to keep that is not already kept.
                skipped += 1
                continue
            refused += 1 if equity is None else 0
        conn.commit()
    finally:
        conn.close()
    out = {"written": written, "revised": revised, "refused": refused, "skipped": skipped}
    if made_by.errors:
        out["fingerprint_errors"] = made_by.errors
    return out


def _series(conn) -> dict:
    """Sorted daily closes per company: {company_id: [(date, close), ...]}."""
    series: dict[int, list] = defaultdict(list)
    for row in conn.execute(
        "SELECT company_id, as_of, close FROM prices"
        " WHERE interval = '1d' AND close IS NOT NULL ORDER BY company_id, as_of"):
        series[row["company_id"]].append((row["as_of"], row["close"]))
    return series


def forward_return(series: dict, company_id: int, date: str, days: int):
    """Return from the last bar on or before ``date`` to ``days`` trading bars later."""
    bars = series.get(company_id)
    if not bars:
        return None
    idx = bisect.bisect_right([x[0] for x in bars], date) - 1
    end = idx + days
    if not (0 <= idx < len(bars)) or not (0 <= end < len(bars)):
        return None
    base = bars[idx][1]
    return bars[end][1] / base - 1 if base else None


def universe_forward(series: dict, date: str, days: int, exclude: int | None = None):
    """The equal-weight forward return of the rest of the universe over the same window."""
    rets = [forward_return(series, cid, date, days) for cid in series if cid != exclude]
    rets = [r for r in rets if r is not None]
    return sum(rets) / len(rets) if rets else None


def _bucket(upside: float) -> str:
    """The call, in the words the page uses. Cut on the sign and on a wide margin, not on
    deciles: deciles of forty companies are four companies, and the question the book is
    asking is whether a big upside means something, not whether the ninth decile does."""
    if upside >= 0.30:
        return "cheap by 30% or more"
    if upside > 0.0:
        return "cheap"
    if upside > -0.30:
        return "dear"
    return "dear by 30% or more"


ORDER = ("cheap by 30% or more", "cheap", "dear", "dear by 30% or more")


def build(db_path=None) -> dict:
    """Did the book's upside rank what the price did next? {windows, rows, coverage}.

    Only first calls are scored: rows written since each price date keeps the first call
    made on it (``first_call``, migration ``first_call_stands``). The rows before that are counted in
    ``before_the_rule`` and left out. A later run could replace them, up to three days
    after the close on a weekend, with code merged since, and nine companies with nothing
    modelled were kept at their net cash as calls."""
    conn = db.get_connection(db_path)
    try:
        series = _series(conn)
        bars = benchmark_series.series(conn, benchmark_series.BENCHMARK)
        first = " AND first_call = 1" if "first_call" in _columns(conn, TABLE) else ""
        calls = [dict(r) for r in conn.execute(
            "SELECT company_id, as_of, upside FROM valuation_snapshots"
            f" WHERE upside IS NOT NULL{first} ORDER BY as_of")]
        refusals = conn.execute(
            "SELECT COUNT(*) FROM valuation_snapshots"
            f" WHERE upside IS NULL{first}").fetchone()[0]
        days = conn.execute(
            "SELECT COUNT(DISTINCT as_of) FROM valuation_snapshots"
            f" WHERE 1 = 1{first}").fetchone()[0]
        earlier = dict(conn.execute(
            "SELECT COUNT(*) AS n_rows, MIN(as_of) AS first, MAX(as_of) AS last,"
            " COUNT(DISTINCT as_of) AS days FROM valuation_snapshots"
            " WHERE first_call IS NULL").fetchone()) if first else None
        revisions = (conn.execute(f"SELECT COUNT(*) FROM {REVISIONS}").fetchone()[0]
                     if _columns(conn, REVISIONS) else 0)
    finally:
        conn.close()

    by_bucket: dict = defaultdict(lambda: defaultdict(list))
    for call in calls:
        bucket = _bucket(call["upside"])
        for window in WINDOWS:
            own = forward_return(series, call["company_id"], call["as_of"], window["days"])
            # XBI, and the book's own universe only where XBI's series does not reach
            # (benchmark_series says why the universe is a benchmark almost anything beats).
            market = benchmark_series.span(bars, call["as_of"], 0, window["days"])
            if market is None:
                market = universe_forward(series, call["as_of"], window["days"],
                                          call["company_id"])
            if own is None or market is None:
                continue
            by_bucket[bucket][window["key"]].append(own - market)

    rows = []
    for bucket in ORDER:
        windows = {}
        for window in WINDOWS:
            values = by_bucket[bucket].get(window["key"], [])
            if not values:
                continue
            windows[window["key"]] = {
                "n": len(values),
                "mean_abnormal": sum(values) / len(values),
                "hit_rate": sum(1 for v in values if v > 0) / len(values),
                "thin": len(values) < MIN_OBSERVATIONS,
            }
        if windows:
            rows.append({"bucket": bucket, "windows": windows})

    measured = max((w["n"] for r in rows for w in r["windows"].values()), default=0)
    left_out = None
    if earlier and earlier["n_rows"]:
        left_out = {**earlier, "reading": (
            f"{earlier['n_rows']:,} rows for {earlier['days']} price dates from "
            f"{earlier['first']} to {earlier['last']} were written before each price date "
            "kept its first call. A later run could replace them, with other code, so "
            "they are kept and not scored")}
    if measured >= MIN_OBSERVATIONS:
        reason = None
    elif not calls:
        reason = ("no calls recorded yet; the book starts keeping them on the next refresh"
                  if not left_out else
                  "no first call is on file yet; the book keeps one for each price date "
                  "from the next refresh. " + left_out["reading"])
    else:
        reason = (f"only {measured} call-windows have a forward return on file, under the "
                  f"{MIN_OBSERVATIONS} this reports on. A twelve-month window needs twelve "
                  f"months of calls, and the first was {calls[0]['as_of']}")
    return {
        "benchmark": benchmark_series.BENCHMARK if bars else "universe",
        "windows": [{"key": w["key"], "label": w["label"]} for w in WINDOWS],
        "rows": rows,
        "calls": len(calls),
        "refusals": refusals,
        "days": days,
        "first": calls[0]["as_of"] if calls else None,
        "last": calls[-1]["as_of"] if calls else None,
        # The rows the first-call rule leaves out, and the reruns kept beside a call.
        "before_the_rule": left_out,
        "revisions": revisions,
        # Said plainly, because the honest answer for the first year is that there is
        # not enough history, and a mean over four weeks reads like evidence when it is
        # a coincidence.
        "reason": reason,
    }
