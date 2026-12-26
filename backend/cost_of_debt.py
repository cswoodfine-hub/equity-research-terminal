"""The cost of debt an issuer pays, where it pays more than single-A (roadmap R9, W1-09).

Every discount rate took the ICE BofA single-A US corporate yield as its cost of debt,
whoever borrowed: Bayer, with debt at 46% of its capital, carried the lowest discount
rate in the book (audit W1-09). The filer's own interest paid over its average debt says
what it pays.

It is a book rate, not a market one. It carries the coupons set when the debt was sold,
and most of this book's debt was sold when rates were lower: on the 2026-12-24 book
Pfizer paid 4.24% on its 2025 debt, Bristol Myers 4.43% and AbbVie 5.03%, against a
single-A yield of 5.80% today. New debt does not cost less because old debt was cheap, so
the measure only ever raises the cost of debt: an issuer that pays more than single-A on
what it already owes would pay more on new debt too.

- **Measure.** Interest paid in the newest full fiscal year (``InterestPaidOperating``,
  US GAAP's net of capitalised interest where the filer tags it so, plus
  ``InterestPaidFinancing``, where an IFRS filer books it), over the average of the debt
  at that year's end and the year before (``TotalDebt``). The year must be the valuation
  year or the one before it. Roche's workbook gives only financing costs, which carry
  more than interest, and they are not read.
- **Currency.** A filer reporting in another currency pays in it, and its rate is put in
  dollars at the gap between the two ten-year yields of one month
  (``currency_rates.parity``): Bayer's 4.33% in euros is 6.02% in dollars at a German
  ten-year of 3.30% against the US 4.97%. That takes its debt to be in its reporting
  currency, which the book does not record.
- **Bounds.** Never below the single-A yield, the fallback for every issuer. Never above
  the issuer's own cost of equity, since debt ranks ahead of equity. Only where the debt
  weight is at least ``DEBT_MATTERS``: below it a point of cost of debt moves the
  discount rate by less than four basis points after tax, and a small loan's ratio says
  little (uniQure's 2025 interest paid was 36% of its average debt, at a debt weight of
  3%).
- **Fallback.** The single-A yield where any of that is missing, and the seeded leg where
  no yield has been fetched, as before.
"""

from __future__ import annotations

import datetime as dt

# The fetched leg this measure may raise; a seeded or hand-set cost of debt stands.
SINGLE_A = "BAMLC0A3CAEY"
SERIES = "interest paid over average debt"
DEBT_MATTERS = 0.05
INTEREST = ("InterestPaidOperating", "InterestPaidFinancing")
# The year before a fiscal year end: a 52 or 53 week filer's ends move by days.
_YEAR_BEFORE = (350, 380)


def _debt_on(conn, company_id: int, day: str, window=(0, 0)):
    """(value, unit, period_end) of the debt at ``day`` less ``window`` days, newest
    first, or None."""
    end = dt.date.fromisoformat(day[:10])
    low = (end - dt.timedelta(days=window[1])).isoformat()
    high = (end - dt.timedelta(days=window[0])).isoformat()
    row = conn.execute(
        """SELECT value, unit, period_end FROM financials
            WHERE company_id = ? AND metric = 'TotalDebt' AND value IS NOT NULL
              AND value > 0 AND period_end BETWEEN ? AND ?
            ORDER BY period_end DESC LIMIT 1""", (company_id, low, high)).fetchone()
    return (row["value"], row["unit"], row["period_end"]) if row else None


def measure(conn, company_id: int, first_year: int | None = None) -> dict:
    """{rate, interest, debt_open, debt_close, fiscal_year, period_end, unit} for the
    newest fiscal year with interest paid and debt at both ends, or {rate: None, reason}.
    ``first_year`` is the oldest fiscal year read (default: the valuation year less one)."""
    if first_year is None:
        import assumptions
        anchor = assumptions.valuation_year(conn)
        first_year = (anchor - 1) if anchor else None
    rows = conn.execute(
        f"""SELECT fiscal_year, period_end, unit, SUM(value) AS interest FROM financials
             WHERE company_id = ? AND period_type = 'FY' AND value IS NOT NULL
               AND value > 0 AND metric IN ({','.join('?' * len(INTEREST))})
             GROUP BY period_end, unit ORDER BY period_end DESC""",
        (company_id, *INTEREST)).fetchall()
    for row in rows:
        if first_year is not None and (row["fiscal_year"] or 0) < first_year:
            break
        close = _debt_on(conn, company_id, row["period_end"])
        opening = _debt_on(conn, company_id, row["period_end"], _YEAR_BEFORE)
        if close is None or opening is None:
            continue
        if not (close[1] == opening[1] == row["unit"]):
            continue
        average = (close[0] + opening[0]) / 2.0
        return {"rate": row["interest"] / average, "interest": row["interest"],
                "debt_open": opening[0], "debt_close": close[0],
                "fiscal_year": row["fiscal_year"], "period_end": row["period_end"],
                "unit": row["unit"], "reason": None}
    return {"rate": None, "reason": "no interest paid with debt on file at both ends of a "
                                    "recent fiscal year"}


def issuer(conn, company_id, scalars: dict) -> dict:
    """``scalars`` with the cost of debt raised to the issuer's own rate, in dollars,
    where the bounds above allow; unchanged otherwise. The single-A yield it replaced
    rides along as ``cost_of_debt_single_a``."""
    kd = scalars.get("cost_of_debt")
    weight = scalars.get("debt_weight")
    if (company_id is None or kd is None or weight is None or weight < DEBT_MATTERS
            or scalars.get("cost_of_debt_series") != SINGLE_A):
        return scalars
    found = measure(conn, company_id)
    if found["rate"] is None:
        return scalars
    company = conn.execute("SELECT reporting_currency FROM companies WHERE id = ?",
                           (company_id,)).fetchone()
    currency = ((company["reporting_currency"] if company else None) or "USD").upper()
    rate = found["rate"]
    if currency != "USD":
        import currency_rates
        gap = currency_rates.parity(conn, currency)
        if gap is None:
            return scalars
        rate = (1.0 + rate) / gap["factor"] - 1.0
    if rate <= kd:
        return scalars
    ke = (scalars["risk_free"] + scalars["beta"] * scalars["erp"]
          if all(scalars.get(k) is not None for k in ("risk_free", "beta", "erp")) else None)
    raised = max(kd, min(rate, ke)) if ke is not None else rate
    if raised <= kd:
        return scalars
    out = dict(scalars)
    out["cost_of_debt"] = raised
    out["cost_of_debt_series"] = SERIES
    out["cost_of_debt_as_of"] = found["period_end"]
    out["cost_of_debt_single_a"] = kd
    out["cost_of_debt_measured"] = {**found, "currency": currency, "in_dollars": rate}
    return out
