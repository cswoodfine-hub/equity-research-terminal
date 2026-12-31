"""The consensus layer: reported, guidance, street and mine, side by side.

An analyst's forecast only means something against consensus, and the delta view is the
whole point: where do I disagree, and by how much. The table has existed since the base
schema with nothing writing to it; this module is its reader, its curated seed loader,
and the view the Street section renders.

Sources share one table and are told apart by ``source``: ``fmp`` is the street (the
key-gated fetcher), ``guidance`` is management's own numbers read out of filings, and
``nasdaq`` is the keyless street feed (annual EPS and the price target, no revenue), and
``manual`` is the curated CSV column the roadmap promised for anything gated. Revisions
accumulate as rows because the UNIQUE key includes ``as_of``; the reader always takes
the newest per (metric, period, source), so the history of revisions stays queryable
without ever being shown by accident.
"""

from __future__ import annotations

import csv
import pathlib

import db
import forecast_view
import fx

SEED_DIR = pathlib.Path(__file__).resolve().parent.parent / "data" / "consensus"

# Metrics the layer speaks. Growth is a first-class metric rather than a conversion,
# because companies that guide in growth (Novo's "sales growth of 8-14%") state exactly
# that, and deriving an absolute from it would compound a constant-currency rate onto a
# reported base the company did not use.
METRICS = ("Revenue", "EPS", "RevenueGrowth", "PriceTarget", "ProductSales")


# Each broker target behind the street's mean, where some are set for the home share.
TARGET_UNITS = pathlib.Path(__file__).resolve().parent.parent / "data" / "target_units.csv"

TARGET_WITHHELD = ("The feed's average mixes targets set for the home share with targets set "
                   "for the US-listed share, and they cannot be told apart, so none is shown")


def target_units(path=None) -> dict:
    """{ticker: [target]} from data/target_units.csv, whose header says what a row is."""
    out: dict = {}
    try:
        with open(path or TARGET_UNITS, newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(line for line in handle if not line.startswith("#")):
                share = row["share"].strip()
                out.setdefault(row["ticker"].strip().upper(), []).append({
                    "first": row["from_as_of"].strip(), "last": row["to_as_of"].strip() or "9999",
                    "amount": float(row["amount"]), "currency": row["currency"].strip(),
                    "share": share, "home": share != "US"})
    except FileNotFoundError:
        pass
    return out


def _converted(value) -> bool:
    """A figure the feed turned into dollars: it prints those to six decimals, and a target
    set in dollars to two at most."""
    return value is not None and abs(value - round(value, 2)) > 1e-6


def _restated(row: dict, listed: list, ratio: float) -> dict | None:
    """The row with its home targets at ``ratio`` home shares to one US-listed share, or None
    unless the ``listed`` targets, at one exchange rate read from a converted end of the
    row's own range, give back its mean, low and high to the cent."""
    home = [t for t in listed if t["home"]]
    if len({t["currency"] for t in home}) != 1:
        return None
    ends = [v for v in (row["low"], row["high"]) if _converted(v)]
    for rate in (end / t["amount"] for end in ends for t in home):
        if abs(rate - round(rate, 6)) > 1e-9:
            continue                              # the feed's exchange rates have six decimals
        fed = [t["amount"] * (rate if t["home"] else 1.0) for t in listed]
        said = ((sum(fed) / len(fed), row["value"]), (min(fed), row["low"]),
                (max(fed), row["high"]))
        if any(printed is None or abs(got - printed) > 0.0051 for got, printed in said):
            continue
        true = [f * (ratio if t["home"] else 1.0) for f, t in zip(fed, listed)]
        verb = "is" if len(home) == 1 else "are"
        note = (f"{len(home)} of {len(listed)} targets {verb} set for the {home[0]['share']} "
                f"share and {verb} restated at {ratio:g} to one US-listed share; the feed's "
                f"own mean is {row['value']:.2f}")
        return dict(row, value=round(sum(true) / len(true), 2), low=round(min(true), 2),
                    high=round(max(true), 2),
                    note=f"{row['note']}; {note}" if row["note"] else note)
    return None


def target_reader(conn, units: dict | None = None):
    """``read(ticker, row)``: a price target row in dollars per US-listed share, or None
    where its mean mixes share units and the register does not prove which target is which.

    Nasdaq's feed labels every target "per US-listed share". A target set for the home share
    it turns into dollars and leaves at one share: GSK's mean counted 1,900p on a London
    share as $24.38, where one US-listed share is two of them. AstraZeneca's and Novo's
    converted targets are right as they stand, one share there being one.

    Every reader of a target comes through here, ``latest`` included. Until 2026-12-31 each
    one had to ask a register for itself, and the street view did not: the pages that read it
    showed Sanofi's mean of mixed units while the others left it out.
    """
    ratios = {r["ticker"]: r["ordinary_per_adr"]
              for r in conn.execute("SELECT ticker, ordinary_per_adr FROM adr_ratios")}
    units = target_units() if units is None else units

    def read(ticker: str, row) -> dict | None:
        row, day = dict(row), str(row["as_of"])[:10]
        if row.get("source", "nasdaq") != "nasdaq":
            return row                            # the register lists this feed's targets
        ratio = ratios.get(ticker.upper())
        listed = [t for t in units.get(ticker.upper(), []) if t["first"] <= day <= t["last"]]
        mixed = (any(t["home"] for t in listed)
                 or any(_converted(row[k]) for k in ("value", "low", "high")))
        if ratio == 1 or not mixed:
            return row
        return _restated(row, listed, ratio) if ratio else None

    return read


def latest(conn, company_id: int) -> list[dict]:
    """The newest row per (metric, period, source). Revisions stay in the table. A price
    target is in dollars per US-listed share, or left out (``target_reader``)."""
    rows = [dict(r) for r in conn.execute(
        """SELECT e.* FROM consensus_estimates e
            WHERE e.company_id = ? AND e.as_of = (
                  SELECT MAX(e2.as_of) FROM consensus_estimates e2
                   WHERE e2.company_id = e.company_id AND e2.metric = e.metric
                     AND e2.period = e.period
                     AND COALESCE(e2.source, '') = COALESCE(e.source, ''))
            ORDER BY e.period, e.metric, e.source""", (company_id,))]
    if not any(r["metric"] == "PriceTarget" for r in rows):
        return rows
    ticker = conn.execute("SELECT ticker FROM companies WHERE id = ?",
                          (company_id,)).fetchone()["ticker"]
    read = target_reader(conn)
    rows = [read(ticker, r) if r["metric"] == "PriceTarget" else r for r in rows]
    return [r for r in rows if r is not None]


def street_view(db_path, ticker: str):
    """Per metric and period: reported beside guidance beside street beside mine.

    Reported comes from the financials table (FY rows), converted to USD beside the
    original where the filer reports in another currency, because the street's numbers
    are dollars and Novo's are kroner. Mine is the forecast roll-up's combined series,
    present only where a drug forecast exists. None means no data, never zero.

    Where the company's last recorded call rests on the street's own figures (more than a
    quarter of the size of its equity set by brokers', aggregators' or the consensus's
    revenue figures, ``model_calls.c_share``; roadmap R5), mine is still shown but is not
    set against the street: ``rests_on_street`` says why and no ``mine_vs_street`` is given.
    """
    conn = db.get_connection(db_path)
    try:
        company = conn.execute(
            "SELECT id, ticker, reporting_currency FROM companies WHERE ticker = ?",
            (ticker.upper(),)).fetchone()
        if company is None:
            return None
        estimates = latest(conn, company["id"])
        withheld = (not any(e["metric"] == "PriceTarget" for e in estimates)
                    and conn.execute("SELECT 1 FROM consensus_estimates WHERE company_id = ?"
                                     " AND metric = 'PriceTarget' LIMIT 1",
                                     (company["id"],)).fetchone() is not None)
        reported = {}
        for row in conn.execute(
                """SELECT fiscal_year, metric, value, unit FROM financials
                    WHERE company_id = ? AND period_type = 'FY'
                      AND metric IN ('Revenues', 'EarningsPerShareDiluted')
                    ORDER BY fiscal_year""", (company["id"],)):
            key = ("Revenue" if row["metric"] == "Revenues" else "EPS",
                   f"FY{row['fiscal_year']}")
            reported[key] = {"value": row["value"], "unit": row["unit"]}
        recorded = conn.execute(
            """SELECT c_share FROM model_calls WHERE ticker = ?
                ORDER BY as_of DESC LIMIT 1""", (company["ticker"],)).fetchone()
    finally:
        conn.close()
    import provenance
    rests_on_street = provenance.words(c_share=recorded["c_share"] if recorded else None)

    rates = fx.latest_usd_rates(db_path) or {}
    for entry in reported.values():
        unit = (entry.get("unit") or "USD").upper()
        if unit not in ("USD", "", "SHARES") and unit in rates:
            entry["usd_value"] = fx.to_usd(entry["value"], unit, rates)
        else:
            entry["usd_value"] = entry["value"] if unit in ("USD", "") else None

    mine, mine_lines = {}, []
    rollup = forecast_view.company_rollup(db_path, ticker)
    if rollup and rollup.get("lines"):
        for year, value in rollup["combined"]:
            mine[f"FY{year}"] = value * 1e6      # the roll-up runs in millions
        # What the column actually covers. Vertex's roll-up is one drug against a
        # company guiding 13.2bn, and a reader who takes 184mm for a company forecast
        # has been misled by the layout rather than by a number. The names travel with
        # the figure so the view can say which assets are in it.
        mine_lines = [line["name"] for line in rollup["lines"]]

    periods = sorted({e["period"] for e in estimates}
                     | {p for _m, p in reported} | set(mine))
    by_key = {}
    for estimate in estimates:
        by_key.setdefault((estimate["metric"], estimate["period"]), {})[
            estimate["source"] or "manual"] = estimate

    rows = []
    for (metric, period), sources in sorted(by_key.items()):
        entry = {"metric": metric, "period": period,
                 "reported": reported.get((metric, period)),
                 "guidance": sources.get("guidance"),
                 "street": (sources.get("fmp") or sources.get("nasdaq")
                            or sources.get("manual")),
                 "mine": mine.get(period) if metric == "Revenue" else None}
        street = entry["street"]
        if street and street.get("value"):
            if entry["mine"] is not None and not rests_on_street:
                entry["mine_vs_street"] = entry["mine"] / street["value"] - 1.0
            if entry["guidance"] and entry["guidance"].get("value") \
                    and metric != "RevenueGrowth":
                entry["guidance_vs_street"] = (entry["guidance"]["value"]
                                               / street["value"] - 1.0)
        rows.append(entry)
    # Reported-only periods still show, so the strip reads as one series ending in
    # estimates rather than estimates floating alone.
    for (metric, period), value in sorted(reported.items()):
        if (metric, period) not in by_key and (period in periods):
            if any(r["period"] == period for r in rows) or period >= max(
                    periods[:1] + [p for _m, p in reported]):
                rows.append({"metric": metric, "period": period,
                             "reported": value, "guidance": None, "street": None,
                             "mine": mine.get(period) if metric == "Revenue"
                             else None})
    rows.sort(key=lambda r: (r["period"], r["metric"]))
    return {"ticker": company["ticker"], "rows": rows,
            "mine_lines": mine_lines,
            "rests_on_street": (f"Mine is not set against the street: {rests_on_street}."
                                if rests_on_street else None),
            "target_withheld": TARGET_WITHHELD if withheld else None,
            "reporting_currency": company["reporting_currency"]}


# The currency basis a company guided on, transcribed by hand from its own release.
# SQLite cannot add a CHECK with ALTER TABLE, so the enumeration is enforced here: a
# typo in the seed stops the load rather than becoming a fourth silent value.
FX_BASES = {"cer", "reported", "reported_with_stated_rate_date"}


def load_seeds(conn, directory=None) -> dict:
    """data/consensus/*.csv into the table, insert-only, like the assumption seeds.

    The manual column: a curated street or guidance figure an analyst wrote down, with
    its source and date. A row that already exists is never overwritten, so a live
    revision beats the file it started from.
    """
    source_dir = pathlib.Path(directory) if directory else SEED_DIR
    written = skipped = 0
    if not source_dir.exists():
        return {"written": 0, "skipped": 0}
    for path in sorted(source_dir.glob("*.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            lines = [line for line in handle if not line.lstrip().startswith("#")]
        for row in csv.DictReader(lines):
            ticker = (row.get("ticker") or "").strip().upper()
            company = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                                   (ticker,)).fetchone()
            if not company or not (row.get("metric") or "").strip():
                skipped += 1
                continue
            basis = (row.get("fx_basis") or "").strip() or None
            if basis is not None and basis not in FX_BASES:
                raise ValueError(
                    f"{path.name}: {ticker} fx_basis {basis!r} is not one of "
                    f"{sorted(FX_BASES)}")
            cursor = conn.execute(
                """INSERT OR IGNORE INTO consensus_estimates
                       (company_id, metric, period, value, low, high, currency,
                        source, as_of, note, fx_basis)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (company["id"], row["metric"].strip(), (row.get("period") or "").strip(),
                 float(row["value"]) if (row.get("value") or "").strip() else None,
                 float(row["low"]) if (row.get("low") or "").strip() else None,
                 float(row["high"]) if (row.get("high") or "").strip() else None,
                 (row.get("currency") or "").strip() or None,
                 (row.get("source") or "manual").strip(),
                 (row.get("as_of") or "").strip(),
                 (row.get("note") or "").strip() or None,
                 basis))
            written += cursor.rowcount
    conn.commit()
    return {"written": written, "skipped": skipped}
