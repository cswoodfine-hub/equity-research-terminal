"""Curated product revenue, and the exposure it lets the LOE view compute.

No free source carries revenue per product. Companies publish it in the product table
of the 10-K and tag it against a product axis, but the XBRL companyfacts API collapses
those dimensions and returns the consolidated line alone. So the figure is typed in from
the filing, exactly as catalysts are, and everything here is built to be honest about
how little of the portfolio that covers at any moment.

Two rules run through the module:

1. A product with no revenue on file is not worth zero. It is unknown, and it is
   counted in ``uncovered`` rather than dropped, so a thin table reads as thin instead
   of reading as a small cliff.
2. Currency is never converted. A company reporting in DKK is summed in DKK and says
   so; mixing it with USD would produce a number that is wrong in both.
"""

from __future__ import annotations

import csv
import datetime as dt
import pathlib
import re

import db
import fx
import loe as loe_module

# Product revenue a filer prints in its annual report or 10-Q tables and does not tag
# against the product axis, so neither the data sets nor the results exhibit reader
# carries it. One row per product and period, each with the accession and a verbatim quote.
CURATED = pathlib.Path(__file__).resolve().parent.parent / "data" / "product_revenue.csv"

HORIZON = 10          # years of cliff, matching loe.HORIZON


def _company_id(conn, ticker: str):
    row = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                       (ticker.upper(),)).fetchone()
    return row["id"] if row else None


def resolve_asset(conn, ticker: str, application_number: str):
    """The asset behind an application number, for the company that owns it.

    The application number lives on ``assets.internal_code``. It is emphatically not
    ``exclusivities.identifier``, which holds patent numbers: Olumiant's rows there read
    8420629 and 9737469, so matching on it would silently bind revenue to whichever
    product happened to share digits with a patent.

    Scoped to the company as well, so a number that resolves under another filer
    attaches nothing rather than landing on the wrong company's cliff.
    """
    company_id = _company_id(conn, ticker)
    if company_id is None:
        return None
    row = conn.execute(
        "SELECT id FROM assets WHERE owner_company_id = ? AND internal_code = ?",
        (company_id, application_number.strip().upper()),
    ).fetchone()
    return row["id"] if row else None


def _dedupe_key(row) -> tuple:
    """What makes two rows the same product filed twice.

    The assets table carries duplicates: the same drug resolved to two ids, so the same
    figure is attached to both and the mix counts it twice. Bristol had Opdivo at 10.05bn
    against two asset ids, Sprycel at 0.49bn against two more, and Opdivo Qvantig against
    an id whose brand had been mis-transcribed as "Ovantig". Its product rows summed to
    56.3bn against 48.2bn reported, so Eliquis printed at 25.7% of revenue when its true
    share is 30.0%, understating exactly the concentration a reader opens this for.

    The test is the first word of the brand and the figure itself: two rows that name the
    same drug and carry the same number to the penny are one filing counted twice. Two
    rows naming the same drug with different figures are left alone, because a filer that
    splits a product across segments is reporting two real amounts, and Opdivo at 10.05bn
    sits beside Opdivo Qvantig at 0.24bn untouched.
    """
    brand = (row.get("brand_name") or row.get("generic_name") or "").strip().lower()
    head = brand.split()[0] if brand.split() else brand
    return (row.get("fiscal_year"), head, round(row.get("value") or 0.0, 2))


REGIONAL_SOURCE = "annual report table, the sum of its regions"


def regional_totals(conn, asset_ids) -> dict:
    """{(asset id, fiscal year): {"value", "unit", "note"}}: a product's year as the sum
    of its hand-entered regions, where no full-year figure is filed for it.

    GSK prints its products only in a table split US, Europe and International, and those
    rows were entered as regions and never as a total, so the revenue ring drew 79% of
    GSK's turnover as attributed to nothing and Shingrix's card said it earned nothing.
    The sum is taken only where every part is hand-entered from one quoted table line
    and the line itself prints the sum as its largest figure, the check the regional
    split already makes (``regional_loe._quoted_total``). A year with a full-year figure
    on file keeps that figure; nothing here is added to it."""
    import regional_loe
    ids = [a for a in dict.fromkeys(asset_ids or []) if a is not None]
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    filed = {(r["asset_id"], r["fiscal_year"]) for r in conn.execute(
        f"SELECT asset_id, fiscal_year FROM asset_revenue WHERE period = 'FY'"
        f" AND asset_id IN ({marks})", ids)}
    groups: dict = {}
    for r in conn.execute(
            f"SELECT asset_id, fiscal_year, region, value, unit, note, is_curated"
            f" FROM asset_revenue_regions WHERE asset_id IN ({marks})", ids):
        groups.setdefault((r["asset_id"], r["fiscal_year"], r["unit"]), []).append(dict(r))

    def close(a, b):
        return abs(a - b) <= regional_loe._PARTITION_TOLERANCE * abs(b)
    out = {}
    for (aid, year, unit), parts in groups.items():
        if (aid, year) in filed or (aid, year) in out:
            continue
        if any(p["value"] is None or not p["is_curated"] for p in parts):
            continue
        if not regional_loe._quoted_total(parts, close):
            continue
        out[(aid, year)] = {"value": sum(p["value"] for p in parts), "unit": unit,
                            "note": (parts[0]["note"] or "").strip()}
    return out


def list_revenue(db_path=None, ticker: str = "") -> list[dict]:
    """Every curated figure for one company, newest fiscal year first.

    One row per product per year: see _dedupe_key for what counts as the same product
    filed twice, and why summing them was overstating the base every share is struck on.
    A year a product reports only by region is the sum of its regions, where the quoted
    table line prints that sum (``regional_totals``), with no id since nothing was filed.
    """
    conn = db.get_connection(db_path)
    try:
        company_id = _company_id(conn, ticker)
        if company_id is None:
            return []
        rows = [dict(r) for r in conn.execute(
            """
            SELECT r.id, r.asset_id, r.fiscal_year, r.value, r.unit, r.source, r.note,
                   a.brand_name, a.generic_name, a.internal_code, a.modality
              FROM asset_revenue r JOIN assets a ON a.id = r.asset_id
             WHERE a.owner_company_id = ? AND r.period = 'FY'
             ORDER BY r.fiscal_year DESC, r.value DESC
            """,
            (company_id,),
        )]
        assets = {r["id"]: dict(r) for r in conn.execute(
            "SELECT id, brand_name, generic_name, internal_code, modality FROM assets"
            " WHERE owner_company_id = ?", (company_id,))}
        summed = regional_totals(conn, list(assets))
    finally:
        conn.close()
    for (aid, year), t in summed.items():
        a = assets[aid]
        rows.append({"id": None, "asset_id": aid, "fiscal_year": year, "value": t["value"],
                     "unit": t["unit"], "source": REGIONAL_SOURCE, "note": t["note"],
                     "brand_name": a["brand_name"], "generic_name": a["generic_name"],
                     "internal_code": a["internal_code"], "modality": a["modality"]})
    rows.sort(key=lambda r: (-r["fiscal_year"], -(r["value"] or 0)))

    # The fullest telling of the name wins. Where two spellings are the same length,
    # "Opdivo Ovantig" against "Opdivo Qvantig", one is a mis-transcription and nothing
    # in the data says which, so the survivor is arbitrary and only the figure is not.
    kept: dict = {}
    for row in rows:
        key = _dedupe_key(row)
        prior = kept.get(key)
        if prior is None or len(row.get("brand_name") or "") > len(
                prior.get("brand_name") or ""):
            kept[key] = row
    return [row for row in rows if kept.get(_dedupe_key(row)) is row]


# How near a model's base revenue has to sit to a reported figure to be read off it. A
# seed carries millions to one decimal, and a filer reporting in thousands rounds to it:
# Incyte's Minjuvi/Monjuvi is 144,578 thousand and its seed says 144.6.
_BASE_TOLERANCE_MM = 0.05


def shared_lines(conn, company_id: int) -> list[dict]:
    """Modelled products of one company that are valued on one reported revenue line.

    The sum of the parts adds every product that carries assumptions, so a line modelled
    under two assets is counted twice. Two ways it happened, and each is named:

    - ``base_revenue``: a model anchored on a figure another modelled product reports
      and it does not. Fiasp Penfill was valued on Fiasp's 2,818mm DKK, worth about 60
      cents a Novo share a second time, and nebulised Tyvaso on Tyvaso DPI's 1,292.5mm.
    - ``revenue_rows``: two products holding the same figures from one source, equal in
      at least two periods and different in none. The revenue fetcher had filed Tyvaso
      DPI's FY2023 and FY2024 under nebulised Tyvaso as well.

    A figure two products happen to share is not a line. Sanofi reports Rezurock and
    Thymoglobulin at 490mm euro each in 2025, Incyte books Minjuvi/Monjuvi and the
    Olumiant royalty at 144.6mm each, and Pfizer's quarters coincide to the million every
    so often. Each of those products reports the figure itself, or differs in another
    period, so none is named here.
    """
    modelled = {r["id"]: r["name"] for r in conn.execute(
        """SELECT DISTINCT a.id, COALESCE(a.brand_name, a.generic_name) AS name
             FROM assets a JOIN assumptions s ON s.asset_id = a.id
            WHERE a.owner_company_id = ?""", (company_id,))}
    if len(modelled) < 2:
        return []
    marks = ", ".join("?" for _ in modelled)
    rows = [dict(r) for r in conn.execute(
        f"""SELECT asset_id, fiscal_year, period, value, source FROM asset_revenue
             WHERE asset_id IN ({marks}) AND value IS NOT NULL""", list(modelled))]
    found = []

    # A nil is left out on both sides: a pipeline seed's zero base and a year a product
    # reported nothing say nothing about whose line it is.
    full_years = [r for r in rows if r["period"] == "FY" and r["value"] > 0]
    for base in conn.execute(
            f"""SELECT asset_id, value FROM assumptions
                 WHERE asset_id IN ({marks}) AND key = 'base_revenue'
                   AND scenario = 'base' AND indication_id IS NULL AND year IS NULL
                   AND value > 0 ORDER BY asset_id""", list(modelled)):
        near = [r for r in full_years
                if abs(r["value"] / 1e6 - base["value"]) <= _BASE_TOLERANCE_MM]
        if any(r["asset_id"] == base["asset_id"] for r in near):
            continue                  # its own line, whoever else reports the same
        by_other: dict = {}
        for row in near:
            by_other.setdefault(row["asset_id"], []).append(row)
        for other_id, held in sorted(by_other.items()):
            found.append({"kind": "base_revenue", "asset_id": base["asset_id"],
                          "name": modelled[base["asset_id"]], "other_id": other_id,
                          "other_name": modelled[other_id],
                          "periods": sorted((r["fiscal_year"], "FY") for r in held),
                          "source": held[-1]["source"]})

    slots: dict = {}
    for row in rows:
        slots.setdefault((row["source"], row["fiscal_year"], row["period"]),
                         {})[row["asset_id"]] = row["value"]
    tally: dict = {}
    for (source, year, period), values in slots.items():
        ids = sorted(values)
        for i, first in enumerate(ids):
            for second in ids[i + 1:]:
                if values[first] == values[second] == 0:
                    continue
                entry = tally.setdefault((first, second, source),
                                         {"same": [], "differ": 0})
                if values[first] == values[second]:
                    entry["same"].append((year, period))
                else:
                    entry["differ"] += 1
    for (first, second, source), entry in sorted(
            tally.items(), key=lambda item: (item[0][0], item[0][1], item[0][2] or "")):
        if len(entry["same"]) >= 2 and not entry["differ"]:
            found.append({"kind": "revenue_rows", "asset_id": first,
                          "name": modelled[first], "other_id": second,
                          "other_name": modelled[second],
                          "periods": sorted(entry["same"]), "source": source})
    return found


def load_curated(conn, path=None) -> int:
    """Write ``data/product_revenue.csv`` into ``asset_revenue`` as curated rows, in units
    rather than the file's millions. Runs on every refresh, so a rebuilt database keeps
    the rows. A product not on file is skipped. Returns rows written."""
    source = pathlib.Path(path) if path else CURATED
    if not source.exists():
        return 0
    with source.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(line for line in handle
                                   if not line.lstrip().startswith("#")))
    written = 0
    for row in rows:
        ticker = (row.get("ticker") or "").strip().upper()
        brand = (row.get("brand") or "").strip()
        value = (row.get("value") or "").strip()
        if not (ticker and brand and value):
            continue
        asset = conn.execute(
            """SELECT a.id FROM assets a JOIN companies c ON c.id = a.owner_company_id
                WHERE c.ticker = ? AND LOWER(TRIM(COALESCE(a.brand_name, a.generic_name)))
                      = LOWER(?) ORDER BY a.is_marketed DESC, a.id LIMIT 1""",
            (ticker, brand)).fetchone()
        if asset is None:
            continue
        conn.execute(
            """INSERT INTO asset_revenue (asset_id, fiscal_year, period, period_end, value,
                                         unit, source, note, is_curated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
               ON CONFLICT(asset_id, fiscal_year, period) DO UPDATE SET
                   period_end=excluded.period_end, value=excluded.value,
                   unit=excluded.unit, source=excluded.source, note=excluded.note,
                   is_curated=1, updated_at=datetime('now')""",
            (asset["id"], int(row["fiscal_year"]), (row.get("period") or "FY").strip(),
             (row.get("period_end") or "").strip() or None, float(value) * 1e6,
             (row.get("unit") or "USD").strip(),
             f"filing table {(row.get('accession') or '').strip()}",
             (row.get("quote") or "").strip()))
        written += 1
    return written


def set_revenue(db_path, ticker: str, application_number: str, fiscal_year: int,
                value: float, unit: str = "USD", source: str = "",
                note: str = "") -> int:
    """Upsert one product-year. Raises ValueError when the product cannot be resolved."""
    if value is None or value < 0:
        raise ValueError("revenue must be zero or positive")
    if not 1990 <= int(fiscal_year) <= dt.date.today().year + 1:
        raise ValueError(f"implausible fiscal year {fiscal_year}")
    conn = db.get_connection(db_path)
    try:
        asset_id = resolve_asset(conn, ticker, application_number)
        if asset_id is None:
            raise ValueError(
                f"no product for {application_number} under {ticker.upper()}")
        conn.execute(
            """
            INSERT INTO asset_revenue
                (asset_id, fiscal_year, period, value, unit, source, note, is_curated)
            VALUES (?, ?, 'FY', ?, ?, ?, ?, 1)
            ON CONFLICT(asset_id, fiscal_year, period) DO UPDATE SET
                value=excluded.value, unit=excluded.unit, source=excluded.source,
                note=excluded.note, updated_at=datetime('now')
            """,
            (asset_id, int(fiscal_year), float(value), unit, source, note),
        )
        conn.commit()
        row = conn.execute(
            "SELECT id FROM asset_revenue WHERE asset_id = ? AND fiscal_year = ?"
            "  AND period = 'FY'",
            (asset_id, int(fiscal_year)),
        ).fetchone()
        return row["id"]
    finally:
        conn.close()


def delete_revenue(db_path, revenue_id: int) -> bool:
    conn = db.get_connection(db_path)
    try:
        changed = conn.execute("DELETE FROM asset_revenue WHERE id = ?",
                               (revenue_id,)).rowcount
        conn.commit()
        return bool(changed)
    finally:
        conn.close()


def fy_product_rows(conn, company_id: int, fiscal_year: int) -> list[dict]:
    """One fiscal year's revenue rows for the company's owned assets, largest first, with
    an exact duplicate counted once.

    Two rows of the same value in the same unit and year are one line filed twice:
    Vertex's Trikafta sits on two asset ids at $10.31bn each, and summing both put its
    product revenue a sixth above its reported revenue and halved Trikafta's share of it.
    Only the full year is read (period FY), never the quarters inside it. Each row:
    ``{asset_id, name, value, unit, source}``, name being the brand or else the generic.
    """
    rows = conn.execute(
        """
        SELECT r.asset_id, COALESCE(a.brand_name, a.generic_name) AS name,
               r.value, r.unit, r.source
          FROM asset_revenue r JOIN assets a ON a.id = r.asset_id
         WHERE a.owner_company_id = ? AND r.fiscal_year = ? AND r.period = 'FY'
           AND r.value IS NOT NULL
         ORDER BY r.value DESC, r.asset_id
        """,
        (company_id, fiscal_year),
    ).fetchall()
    kept: list[dict] = []
    for row in rows:
        value = row["value"]
        if any(k["unit"] == row["unit"]
               and abs(k["value"] - value) < 1e-6 * max(1.0, abs(value)) for k in kept):
            continue
        kept.append({"asset_id": row["asset_id"], "name": row["name"], "value": value,
                     "unit": row["unit"], "source": row["source"]})
    return kept


def _latest_revenue(conn, company_id: int) -> dict:
    """{asset_id: {'value','unit','fiscal_year'}} taking each product's latest year."""
    rows = conn.execute(
        """
        SELECT r.asset_id, r.fiscal_year, r.value, r.unit
          FROM asset_revenue r JOIN assets a ON a.id = r.asset_id
         WHERE a.owner_company_id = ? AND r.period = 'FY'
         ORDER BY r.asset_id, r.fiscal_year
        """,
        (company_id,),
    ).fetchall()
    out: dict[int, dict] = {}
    for row in rows:                 # ascending year, so the last write is the latest
        out[row["asset_id"]] = {"value": row["value"], "unit": row["unit"],
                                "fiscal_year": row["fiscal_year"]}
    return out


def build_exposure(db_path=None, ticker: str = "", horizon: int = HORIZON) -> dict:
    """The cliff for one company: what falls off protection each year, and what of it
    carries a revenue figure.

    Every year reports both a revenue subtotal and the products behind it, split into
    covered and uncovered. A year of four products where one has revenue on file is a
    different claim from a year of one product that does, and the two must not render
    the same.

    Orphan exclusivity is excluded. It covers a single orphan indication and lapses
    without the product losing anything, so counting it as a cliff overstates exposure,
    which is the mistake this view exists to avoid.
    """
    today = dt.date.today()
    years = list(range(today.year, today.year + horizon))
    conn = db.get_connection(db_path)
    try:
        company_id = _company_id(conn, ticker)
        if company_id is None:
            return None
        revenue = _latest_revenue(conn, company_id)
        # The basis comes from its own ordered subquery rather than from the grouped
        rows = [dict(r) for r in conn.execute(
            """
            SELECT a.id AS asset_id, a.brand_name, a.generic_name, a.modality,
                   a.internal_code
              FROM assets a
             WHERE a.owner_company_id = ?
               AND EXISTS (SELECT 1 FROM exclusivities e3 WHERE e3.asset_id = a.id)
            """,
            (company_id,),
        )]
        # The one rule, shared with the cliff, the profile and the scaffold. This read
        # the latest expiry of any kind, which put Farxiga on the 2041 wall for a
        # method-of-use patent when its compound patent went in April 2026.
        resolved = loe_module.for_assets(conn, [r["asset_id"] for r in rows])
        for row in rows:
            found = resolved.get(row["asset_id"]) or {}
            row["loe"], row["basis"] = found.get("date"), found.get("basis")
    finally:
        conn.close()

    buckets = {year: {"year": year, "revenue": 0.0, "covered": [], "uncovered": []}
               for year in years}
    later = {"year": None, "revenue": 0.0, "covered": [], "uncovered": []}
    units, total_covered, total_uncovered = set(), 0.0, 0

    for row in rows:
        if not row["loe"] or (row["basis"] or "") == "orphan exclusivity":
            continue
        year = int(row["loe"][:4])
        if year < today.year:
            continue                          # already expired, not ahead
        bucket = buckets.get(year, later)
        known = revenue.get(row["asset_id"])
        product = {"brand_name": row["brand_name"],
                   "generic_name": row["generic_name"],
                   "modality": row["modality"], "application": row["internal_code"],
                   "loe": row["loe"], "basis": row["basis"],
                   "revenue": known["value"] if known else None,
                   "fiscal_year": known["fiscal_year"] if known else None}
        if known:
            bucket["revenue"] += known["value"]
            bucket["covered"].append(product)
            total_covered += known["value"]
            if known["unit"]:
                units.add(known["unit"])
        else:
            bucket["uncovered"].append(product)
            total_uncovered += 1

    ordered = [buckets[year] for year in years] + [dict(later, year="later")]
    for bucket in ordered:
        bucket["products"] = len(bucket["covered"]) + len(bucket["uncovered"])
    covered_count = sum(len(b["covered"]) for b in ordered)
    products = covered_count + total_uncovered
    return {
        "ticker": ticker.upper(),
        "years": years,
        "buckets": ordered,
        # One currency or none. Two would have to be added together to make a total,
        # and no rate in this app is allowed to do that.
        "currency": units.pop() if len(units) == 1 else None,
        "mixed_currency": len(units) > 1,
        "revenue_at_risk": total_covered,
        "products_at_risk": products,
        "products_covered": covered_count,
        "products_uncovered": total_uncovered,
        "coverage": covered_count / products if products else None,
    }


def build_revenue_at_risk(db_path=None, ticker: str = "",
                          horizon: int = HORIZON) -> dict | None:
    """The exposure cliff as shares of tagged product revenue, with a cumulative
    curve out to ``horizon`` years.

    The denominator is the sum of every tagged product's latest-year figure for
    the company, so a share reads "of the revenue we can attribute, this much has
    US protection expiring by then". Products with a known expiry but no revenue
    figure travel in a separate unpriced band as counts, drawn but never imputed.
    Orphan exclusivity is already excluded by the exposure builder.
    """
    exposure = build_exposure(db_path, ticker, horizon)
    if exposure is None:
        return None
    conn = db.get_connection(db_path)
    try:
        company_id = _company_id(conn, ticker)
        revenue = _latest_revenue(conn, company_id)
        reported = conn.execute(
            """
            SELECT fiscal_year, value, unit FROM financials
             WHERE company_id = ? AND metric = 'Revenues' AND period_type = 'FY'
             ORDER BY fiscal_year DESC LIMIT 1
            """,
            (company_id,),
        ).fetchone()
    finally:
        conn.close()

    priced_units = {r["unit"] for r in revenue.values() if r["unit"]}
    priced_total = (sum(r["value"] for r in revenue.values())
                    if len(priced_units) <= 1 and revenue else None)

    share_by_year, unpriced_by_year, cumulative = {}, {}, {}
    running = 0.0
    for bucket in exposure["buckets"]:
        year = bucket["year"]
        expiring = bucket["revenue"] if bucket["covered"] else 0.0
        running += expiring
        share_by_year[str(year)] = (expiring / priced_total
                                    if priced_total else None)
        cumulative[str(year)] = (running / priced_total
                                 if priced_total else None)
        unpriced_by_year[str(year)] = len(bucket["uncovered"])

    five_out = str(exposure["years"][4]) if len(exposure["years"]) > 4 else None
    return {
        **exposure,
        "priced_total": priced_total,
        "priced_products": len(revenue),
        "company_reported": dict(reported) if reported else None,
        "share_by_year": share_by_year,
        "cumulative_share": cumulative,
        "unpriced_by_year": unpriced_by_year,
        "share_5y": cumulative.get(five_out) if five_out else None,
    }


def build_universe_at_risk(db_path=None, horizon: int = HORIZON) -> dict:
    """Revenue at risk across the universe, in shares only.

    Companies report in different currencies and this app holds no FX rate, so
    absolute figures cannot be stacked across the universe without fabricating a
    conversion. Shares of each company's own tagged revenue are unitless and
    comparable, so that is what the universe view carries, with the unpriced
    count beside it as the honesty band.
    """
    conn = db.get_connection(db_path)
    try:
        tickers = [r["ticker"] for r in conn.execute(
            "SELECT ticker FROM companies ORDER BY ticker")]
    finally:
        conn.close()
    # Real rates, so absolutes can be compared across reporting currencies. A company
    # whose currency has no rate keeps a null USD figure and stays in the shares view;
    # nothing is converted at a rate that is not on file.
    rates = fx.latest_usd_rates(db_path)
    rows = []
    for ticker in tickers:
        built = build_revenue_at_risk(db_path, ticker, horizon)
        if built is None:
            continue
        cutoff = built["years"][4] if len(built["years"]) > 4 else None
        unpriced_5y = sum(count for year, count in built["unpriced_by_year"].items()
                          if year != "later" and cutoff and int(year) <= cutoff)
        # At-risk absolute inside 5y = tagged revenue expiring by the cutoff.
        at_risk_native = ((built["share_5y"] or 0) * built["priced_total"]
                          if built["share_5y"] is not None
                          and built["priced_total"] is not None else None)
        rows.append({
            "ticker": built["ticker"],
            "currency": built["currency"],
            "priced_total": built["priced_total"],
            "priced_products": built["priced_products"],
            "share_5y": built["share_5y"],
            "unpriced_5y": unpriced_5y,
            "coverage": built["coverage"],
            "priced_total_usd": fx.to_usd(built["priced_total"], built["currency"],
                                          rates),
            "at_risk_5y_usd": fx.to_usd(at_risk_native, built["currency"], rates),
        })
    return {"rows": rows, "horizon": horizon,
            "fx_as_of": rates.get("as_of"),
            "note": ("shares are of each company's own tagged product revenue; USD "
                     "figures are converted at the ECB reference rate on fx_as_of, and "
                     "a company whose currency has no rate carries a null USD figure")}


# --- quarters behind the filings (audit FR-1) ---------------------------------------------

# A results filing is read as reporting the last calendar quarter that ended at least this
# many days before it was filed. Filers report two to eight weeks after a quarter closes,
# and a preliminary release a few days into January is not a quarter's results.
REPORT_LAG_DAYS = 10
# How long a filed results report may stand before its quarter is missing from the book.
# The readers run daily; past this the quarter was not read, not merely not yet read.
GRACE_DAYS = 10
# A 6-K is a results report where its title says so ("3RD QUARTER RESULTS", "HALF-YEAR
# RESULTS"), or where it carries no title of its own and a stored section is as long as a
# results release (``revenue_earnings.RESULTS_BODY_MIN_CHARS``): Novo's, Novartis's and
# Sanofi's third-quarter 6-Ks are titled "6-K". A trial's "positive phase III results" is
# not one, though GSK's carries the word.
_RESULTS_TITLE = re.compile(
    r"\b(?:quarter|half[- ]year|full[- ]year|year[- ]end|interim|preliminary|annual)\b"
    r"[^.]*\bresults\b|\bq[1-4]\b[^.]*\bresults\b|\bfinancial report\b", re.I)
_BARE_TITLE = re.compile(r"^\s*(?:form\s+)?6-k\s*$", re.I)
RESULTS_SECTION_MIN_CHARS = 40000


def _results_report(conn, company_id: int, cutoff: str):
    """The newest results report a company filed on or before ``cutoff``, or None."""
    for row in conn.execute(
            """SELECT f.form_type, f.filed_date, f.accession, f.title,
                      (SELECT MAX(char_count) FROM filing_sections fs
                        WHERE fs.accession = f.accession) AS longest
                 FROM filings f
                WHERE f.company_id = ? AND f.filed_date <= ?
                  AND f.form_type IN ('10-Q', '8-K', '6-K')
                ORDER BY f.filed_date DESC LIMIT 200""", (company_id, cutoff)):
        title = row["title"] or ""
        if row["form_type"] == "10-Q":
            return row
        if row["form_type"] == "8-K" and title == "Results of operations":
            return row
        if row["form_type"] == "6-K" and (
                _RESULTS_TITLE.search(title)
                or (_BARE_TITLE.match(title)
                    and (row["longest"] or 0) >= RESULTS_SECTION_MIN_CHARS)):
            return row
    return None


def reported_quarter(filed_on: str) -> str:
    """The last day of the quarter a results filing filed on ``filed_on`` reports."""
    day = dt.date.fromisoformat(str(filed_on)[:10]) - dt.timedelta(days=REPORT_LAG_DAYS)
    ends = [dt.date(day.year, m, 30 if m in (6, 9) else 31) for m in (3, 6, 9, 12)]
    past = [e for e in ends if e <= day]
    return (past[-1] if past else dt.date(day.year - 1, 12, 31)).isoformat()


def quarters_behind(conn, today: str | None = None) -> list[dict]:
    """Companies whose newest product quarter on file is older than the quarter of a
    results report they filed more than ``GRACE_DAYS`` ago (audit FR-1, 2026-12-27).
    Roche and Bayer file nothing with the SEC, so nothing here dates their reports.

    On the 2026-12-26 book only 185 of 395 selling products reached the third quarter of
    2026, and twenty companies had none there although each one's third-quarter release
    and 10-Q were in the book: nothing said so. A results report is an 8-K with Item 2.02
    ("Results of operations"), a 10-Q, or a 6-K titled for its results. A selling product
    is one with revenue on file for a year from the year before last. Each row carries the
    company's newest product period, the quarter its newest such report covers, that
    report, and how many of its selling products stop before that quarter. Read-only, for
    the run's health and Book and data."""
    today_d = dt.date.fromisoformat(today[:10]) if today else dt.date.today()
    cutoff = (today_d - dt.timedelta(days=GRACE_DAYS)).isoformat()
    first_year = today_d.year - 2
    out = []
    for company in conn.execute("SELECT id, ticker FROM companies ORDER BY ticker").fetchall():
        report = _results_report(conn, company["id"], cutoff)
        if report is None:
            continue
        due = reported_quarter(report["filed_date"])
        products = conn.execute(
            """SELECT ar.asset_id,
                      MAX(COALESCE(ar.period_end, CASE ar.period
                          WHEN 'FY' THEN ar.fiscal_year || '-12-31'
                          WHEN 'H1' THEN ar.fiscal_year || '-06-30'
                          WHEN 'Q1' THEN ar.fiscal_year || '-03-31'
                          WHEN 'Q2' THEN ar.fiscal_year || '-06-30'
                          WHEN 'Q3' THEN ar.fiscal_year || '-09-30'
                          WHEN 'Q4' THEN ar.fiscal_year || '-12-31' END)) AS newest
                 FROM asset_revenue ar JOIN assets a ON a.id = ar.asset_id
                WHERE a.owner_company_id = ? AND ar.value > 0
                GROUP BY ar.asset_id
               HAVING MAX(ar.fiscal_year) >= ?""", (company["id"], first_year)).fetchall()
        if not products:
            continue
        newest = max(p["newest"] for p in products)
        behind = [p for p in products if p["newest"] < due]
        if not behind:
            continue
        out.append({"ticker": company["ticker"], "newest": newest, "due": due,
                    "report": f"{report['form_type']} {report['accession']}, filed "
                              f"{report['filed_date']}",
                    "selling": len(products), "behind": len(behind),
                    "company_behind": newest < due})
    return out


def quarters_behind_line(rows: list) -> str:
    """One line for a run's health: the companies with no product at the quarter their
    filed report covers, then the count with some products behind it."""
    whole = [r["ticker"] for r in rows if r["company_behind"]]
    part = [r for r in rows if not r["company_behind"]]
    if not rows:
        return "product quarters: every company's newest filed quarter is on file"
    return (f"product quarters: {len(whole)} companies have no product at the quarter "
            f"their filed results cover ({', '.join(whole) or 'none'}); {len(part)} more "
            f"have some products behind it")
