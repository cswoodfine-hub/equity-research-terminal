"""Zepbound's observed capture of the untreated obese pool, derived once.

Sixty-five percent of the book's pipeline value rests on one number: the share of the
untreated obese population that the incumbent incretin actually converts in a year. Every
obesity asset in the book is priced as a multiple of it. It was written out by hand in
seven assumption rows, in seven different forms, and the same fact graded five different
ways because the grader keys on words and one row happened to say "amylin analogue".

The fix is not a better sentence. It is that a number this load-bearing should be derived
from rows the database already holds, so it can be recomputed, tested and argued with.

WHAT IT MEASURES. Eli Lilly reports Zepbound's revenue. Divided by the net price a
patient-year costs, that is a stock of patients. Net of those who stop, the year-on-year
change in that stock is new starts. As a share of the pool still untreated, that is the
capture rate: 1.38% in 2024, 3.35% in 2025, 4.39% annualised in 2026.

THE THREE CONVENTIONS, named because none of them is forced and each moves the answer.
They are parameters here rather than prose, so a reader can see the alternative and what
it costs.

``annualise``  "quarter" takes the latest quarter times four, which is what forecast.py
               does in latest_run_rate and what the seeds used. "half" doubles the first
               half and gives 3.94%. The quarter is the more recent pace; the half is
               steadier. This book's own warning about annualising a half year concerns
               seasonal vaccines selling in H2, which argues for the quarter, not against.
``pool``       "untreated" shrinks the pool by cumulative new starts only, which is what
               the seeds did. "engine" also adds the incidence term, because
               forecast.patients_for_indication multiplies penetration by pool PLUS
               incidence, and gives 3.88%. The engine convention is the one the consuming
               code actually uses, so the two disagree by 13% and that gap is real.
``opening``    True carries Zepbound's 2023 revenue into the opening stock. The seeds
               dropped it, which flatters 2024 from 1.36% to 1.38%.
``pool``       "shared", the default since 2026-12-26 (roadmap R5, audit W3-05), also
               takes out of the anchor year's denominator the patients every other
               marketed incretin held at the end of the year before (Mounjaro, Wegovy,
               Ozempic and the rest of data/pool_incumbents.csv, each at its own sourced
               price), because pool_crowding now counts them out of the pool the pipeline
               draws on. Measured on "untreated", the anchor counted them as untreated, and
               a pipeline drug at parity with Zepbound would have drawn less than
               Zepbound's share of the people actually left: 3.2576% on "untreated" is
               3.3944% on "shared" on the 2026-12-26 book, with the incumbents at a labelled
               year net of their makers' own gross-to-net and the diabetes brands at their
               patients with obesity (3.5629% at the CMS spend a beneficiary halved, the
               first basis). The earlier years of the series stay on the untreated pool,
               since the anchor is the last year's rate.

The default reproduces what the book already carries, so importing this module changes no
valuation. Moving the convention is a decision with a measured cost, not a refactor, and
it belongs to whoever owns the book rather than to whoever tidied it. The move to "shared"
was the owner's, on 2026-12-26, with the obesity penetrations rebased onto it.

WHAT IT IS NOT. It is not a forecast and it is not any asset's penetration. An asset's
own rate is this anchor times a multiple that says how it expects to fare against the
incumbent, and that multiple is an analyst's judgement. The two are different kinds of
evidence and a row carrying both should say so.
"""

from __future__ import annotations

# Zepbound, by filer and brand. Asset ids are assigned at build time and move between
# rebuilds: a constant 13 read Camzyos in the published database and measured 0.36%.
ZEPBOUND = ("LLY", "Zepbound")

# The accessions the revenue is read from. Named in the basis string so a row built on
# this grades as arithmetic on filings, which is what it is, rather than as nothing.
FILINGS = ("10-K 0000059478-26-000013", "8-K exhibit 0000059478-26-000077")

# The years the series covers. 2023 is the opening stock rather than a measured year.
FIRST_YEAR, LAST_YEAR = 2024, 2026


def net_price(conn, asset_id: int) -> float | None:
    """The net cost of a patient-year, in the price unit the seeds carry (millions of the
    owner's reporting currency).

    Read from the asset's own rows through forecast.net_price, so the anchor and the
    forecast that consumes it cannot drift apart. It once multiplied list by the
    gross-to-net share where the engine multiplies by one less it: the same number while
    every obesity seed sat at 0.5, and inverted the moment one moved off it.
    """
    import forecast
    rows = {r["key"]: r["value"] for r in conn.execute(
        "SELECT key, value FROM assumptions WHERE asset_id = ? AND scenario = 'base'"
        "   AND year IS NULL AND indication_id IS NULL AND key IN"
        "   ('list_price_per_patient', 'gross_to_net_pct', 'net_price_per_patient')",
        (asset_id,))}
    return forecast.net_price(rows)


def usd_per_unit(conn, asset_id: int) -> float | None:
    """What one unit of the asset's price currency is worth in dollars, 1.0 for a dollar
    filer, None where the rate is not on file.

    Zepbound's revenue is in dollars and a Novo seed's price is in kroner. Dividing one by
    the other read 0.65% for Cagrilintide against the 4.39% the book carries.
    """
    row = conn.execute(
        "SELECT c.reporting_currency FROM assets a JOIN companies c"
        "  ON c.id = a.owner_company_id WHERE a.id = ?", (asset_id,)).fetchone()
    currency = ((row["reporting_currency"] if row else None) or "USD").upper()
    if currency == "USD":
        return 1.0
    rate = conn.execute(
        "SELECT rate FROM fx_rates WHERE base = ? AND quote = 'USD'"
        " ORDER BY as_of DESC LIMIT 1", (currency,)).fetchone()
    return rate["rate"] if rate else None


def price_rate(conn, asset_id: int) -> float | None:
    """What one unit of the asset's price currency was worth in dollars when the price was
    turned into it, as the price's own words state it, and today's rate where they state
    none (exchange_basis, 2026-12-28).

    The price began as dollars and Zepbound's revenue is in dollars, so what the kroner
    has done since is no part of the measurement: CagriSema's row, turned at 0.1526 dollars
    and read back at 0.1431, measured 3.63% where every dollar row measured 3.39%.
    """
    import exchange_basis
    now = usd_per_unit(conn, asset_id)
    if now is None or now == 1.0:
        return now
    owner = conn.execute(
        "SELECT c.reporting_currency FROM assets a JOIN companies c"
        "  ON c.id = a.owner_company_id WHERE a.id = ?", (asset_id,)).fetchone()
    rows = {r["key"]: r for r in conn.execute(
        "SELECT key, source, note FROM assumptions WHERE asset_id = ? AND scenario = 'base'"
        "   AND year IS NULL AND indication_id IS NULL AND value IS NOT NULL"
        "   AND key IN ('list_price_per_patient', 'net_price_per_patient')", (asset_id,))}
    row = rows.get("net_price_per_patient") or rows.get("list_price_per_patient")
    stated = row and exchange_basis.stated_rate(row["source"], row["note"],
                                                owner["reporting_currency"], now)
    return stated or now


def zepbound_id(conn) -> int | None:
    """Zepbound's asset id in this database, or None where it is not held.

    Matched on brand alone, never generic: Mounjaro is tirzepatide too, and its diabetes
    revenue is not a count of obese patients.
    """
    ticker, brand = ZEPBOUND
    row = conn.execute(
        """SELECT a.id FROM assets a JOIN companies c ON c.id = a.owner_company_id
            WHERE c.ticker = ? AND LOWER(TRIM(a.brand_name)) = LOWER(?)
            ORDER BY a.is_marketed DESC, a.id LIMIT 1""", (ticker, brand)).fetchone()
    return row["id"] if row else None


def _revenue(conn, zepbound: int, annualise: str) -> dict:
    """{year: revenue} in the same money unit as the price, with the latest year's pace
    annualised. Returns whole currency units divided down to millions."""
    out: dict = {}
    for row in conn.execute(
            "SELECT fiscal_year, period, value FROM asset_revenue"
            " WHERE asset_id = ? AND period = 'FY'", (zepbound,)):
        out[row["fiscal_year"]] = row["value"] / 1e6
    quarters = {r["period"]: r["value"] / 1e6 for r in conn.execute(
        "SELECT period, value FROM asset_revenue WHERE asset_id = ? AND fiscal_year = ?",
        (zepbound, LAST_YEAR))}
    if annualise == "quarter" and "Q2" in quarters:
        out[LAST_YEAR] = quarters["Q2"] * 4
    elif annualise == "half":
        half = quarters.get("Q1", 0.0) + quarters.get("Q2", 0.0)
        if half:
            out[LAST_YEAR] = half * 2
    return out


def other_incumbents(conn) -> tuple:
    """(patients, names): those every marketed incretin other than Zepbound held at the end
    of the year before its forecast, at its own sourced price (pool_crowding.incumbents),
    the stock pool_crowding takes out of the obesity pool from the start."""
    import pool_crowding
    held = [c for c in pool_crowding.incumbents(conn, "obesity", first=LAST_YEAR)
            if (c.get("name") or "").lower() != ZEPBOUND[1].lower()]
    return sum(c.get("opening") or 0.0 for c in held), [c["name"] for c in held]


def measure(conn, asset_id: int, *, annualise: str = "quarter", pool: str = "shared",
            opening: bool = False) -> dict | None:
    """The capture rate and everything behind it, or None where an input is missing.

    ``asset_id`` is the asset whose price, pool and discontinuation rows define the
    measurement. Every obesity asset in this book carries the same ones, so the answer
    is the same whichever is passed; taking it from a row rather than a constant is what
    keeps the anchor and the forecast on one set of inputs. Zepbound's revenue is found
    by name, and a database without it has no anchor.
    """
    zepbound = zepbound_id(conn)
    if zepbound is None:
        return None
    local = net_price(conn, asset_id)
    rate = price_rate(conn, asset_id)
    if not local or not rate:
        return None
    price = local * rate        # dollars, the unit Zepbound's revenue is in
    facts = {r["key"]: r["value"] for r in conn.execute(
        "SELECT key, value FROM assumptions WHERE asset_id = ? AND scenario = 'base'"
        "   AND key IN ('discontinuation_pct', 'prevalence', 'incidence')", (asset_id,))}
    stop = facts.get("discontinuation_pct")
    prevalence = facts.get("prevalence")
    incidence = facts.get("incidence") or 0.0
    if stop is None or not prevalence:
        return None

    revenue = _revenue(conn, zepbound, annualise)
    if not all(revenue.get(y) for y in range(FIRST_YEAR, LAST_YEAR + 1)):
        return None

    stock = {y: revenue[y] / price for y in range(FIRST_YEAR, LAST_YEAR + 1)}
    prior = (revenue.get(FIRST_YEAR - 1, 0.0) / price) if opening else 0.0
    others, other_names = other_incumbents(conn) if pool == "shared" else (0.0, [])
    series, remaining, held = [], float(prevalence), prior
    for year in range(FIRST_YEAR, LAST_YEAR + 1):
        # Those still on therapy from last year, and the starts needed to reach this
        # year's stock on top of them.
        carried = held * (1.0 - stop)
        starts = max(0.0, stock[year] - carried)
        denominator = remaining + (incidence if pool == "engine" else 0.0)
        if year == LAST_YEAR:
            denominator -= others
        rate = starts / denominator if denominator else 0.0
        series.append({"year": year, "revenue": revenue[year], "stock": stock[year],
                       "starts": starts, "pool": denominator, "rate": rate})
        remaining = max(0.0, remaining - starts)
        held = stock[year]
    return {"rate": series[-1]["rate"], "series": series, "price": price,
            "discontinuation": stop, "prevalence": prevalence, "incidence": incidence,
            "annualise": annualise, "pool": pool, "opening": opening,
            "others": others, "other_incumbents": other_names}


def basis(got: dict) -> str:
    """The sentence a seed row carries. Names the filings, so a row built on this grades
    as arithmetic on a filer's own reported revenue rather than as nothing at all."""
    if not got:
        return ""
    path = ", ".join(f"{s['rate'] * 100:.2f}% in {s['year']}" for s in got["series"])
    tail = "the latest quarter annualised" if got["annualise"] == "quarter" \
        else "the first half doubled"
    shared = (f"; the {got['series'][-1]['year']} rate against the pool less the "
              f"{got['others'] / 1e6:,.2f}mm patients every other marketed incretin held at "
              f"the end of the year before, each at its own price (data/pool_incumbents.csv)"
              if got.get("pool") == "shared" and got.get("others") else "")
    return (f"Zepbound's observed capture of the untreated obese pool, computed in "
            f"capture_anchor from Eli Lilly's reported revenue ({'; '.join(FILINGS)}) "
            f"at a net {got['price'] * 1e6:,.0f} per patient-year, net of the "
            f"{got['discontinuation']:.1%} who stop each year, against a pool of "
            f"{got['prevalence'] / 1e6:,.1f}mm: {path}, on {tail}{shared}")
