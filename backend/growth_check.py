"""Each marketed line's first forecast year against the year its filed periods imply
(S3 task 7, finding FC-1 of the accuracy plan, 2026-12-28).

A marketed line's growth seed is one rate faded over five to ten years, so the vintage of
that one number sets most of the line's value. A rate struck before a year's quarters were
filed can leave that year far from them: on the 26 Dec book, 29 of the 43 lines then
re-based had a 2026 more than 5% off what their own filed nine months imply. ``lines_off``
lists every line whose first forecast year is more than ``TOLERANCE`` from the year its
filings imply, beside the vintage of its growth seed, so a stale seed is seen. Shown, never
charged: nothing here changes a value.

The year a line's filings imply, at its own seasonality:

- its months of the year filed so far over the same months a year earlier, times that
  earlier year as filed: FY(y-1) x 9M(y) / 9M(y-1). The same months are compared, so a
  seasonal product is held to its own season;
- where the line has no matching months a year earlier, its months filed so far carried to
  the year at the company's own seasonality, the share those months were of the company's
  revenue a year earlier, as the company's year-one check does
  (``forecast_view._to_date_basis``);
- otherwise the line is not checked, and the reason says why.
"""
from __future__ import annotations

import copy

TOLERANCE = 0.05
MONTHS = (9, 6, 3)


def _filed(actuals: list) -> dict:
    return {(int(r["fiscal_year"]), str(r["period"])): float(r["value"])
            for r in actuals or [] if r.get("value") is not None and r.get("fiscal_year")}


def span(actuals: list, year: int, months: int):
    """The line's revenue for the first ``months`` of ``year`` as filed, in the units of its
    rows, or None. Nine months from a nine-month row, the first three quarters, or the half
    and the third quarter; six from a half or the first two quarters; three from the first
    quarter."""
    got = _filed(actuals)

    def has(*periods):
        return all((year, p) in got for p in periods)

    def total(*periods):
        return sum(got[(year, p)] for p in periods)

    ways = {9: (("9M",), ("Q1", "Q2", "Q3"), ("H1", "Q3")),
            6: (("H1",), ("Q1", "Q2")),
            3: (("Q1",),)}
    for periods in ways.get(months, ()):
        if has(*periods):
            return total(*periods)
    return None


def company_shares(to_date: dict | None, year: int) -> dict:
    """{months: share}: the share the first ``months`` of ``year - 1`` were of that whole
    year's revenue, the company's own seasonality, from ``forecast_view._filed_to_date``.
    Empty where the earlier year is not a calendar year or lacks its full figure."""
    import forecast_view as V

    if not to_date:
        return {}
    ends = to_date.get("ends") or {}
    if not (V._calendar_year(ends.get(year - 1)) and V._calendar_year(ends.get(year))):
        return {}
    full = to_date.get(("Revenues", year - 1, 12))
    out = {}
    for months in MONTHS:
        before = to_date.get(("Revenues", year - 1, months))
        if not full or full <= 0 or not before or before <= 0:
            continue
        share = before / full
        if 0.02 < share <= 1.0 + 1e-9:
            out[months] = share
    return out


def implied_year(actuals: list, year: int, shares: dict | None = None) -> dict | None:
    """The year ``year`` at the pace of what the line has filed of it: {"value", "months",
    "basis", "words"}, or None where nothing of the year is filed or no seasonality can
    carry it to the year."""
    prior = _filed(actuals).get((year - 1, "FY"))
    for months in MONTHS:
        now = span(actuals, year, months)
        if now is None:
            continue
        before = span(actuals, year - 1, months)
        if prior and before and before > 0:
            return {"value": prior * now / before, "months": months, "basis": "own",
                    "words": (f"FY{year - 1} {prior:,.1f} x {now:,.1f} / {before:,.1f}: its "
                              f"first {months} months of {year} against the same months of "
                              f"{year - 1}")}
        share = (shares or {}).get(months)
        if share:
            return {"value": now / share, "months": months, "basis": "company",
                    "words": (f"{now:,.1f} in its first {months} months of {year}, carried "
                              f"to the year at the company's {year - 1} seasonality "
                              f"({share:.1%} of that year in those months)")}
    return None


def vintage(source: str | None, year: int) -> str:
    """When the line's growth seed was struck, in words."""
    import assumptions as A

    text = (source or "").strip()
    end = A.growth_period_end(text, year)
    if end:
        return f"struck on {year}'s own periods, to {end}"
    return "set before " + str(year) + "'s quarters: " + (text[:90] + ("..." if len(text) > 90 else ""))


def lines_off(conn, year: int = 2026, tolerance: float = TOLERANCE) -> dict:
    """Every marketed line whose forecast opens in ``year``: its first year as the engine
    builds it, the year its filings imply, and whether the two are more than ``tolerance``
    apart. {"year", "tolerance", "lines", "off", "not_checked"}; ``off`` is sorted largest
    gap in currency first. Read-only."""
    import assumptions as A
    import forecast as F
    import forecast_view as V

    rows = conn.execute(
        """SELECT a.id, c.id AS company_id, c.ticker,
                  COALESCE(a.brand_name, a.generic_name) AS name,
                  (SELECT g.source FROM assumptions g WHERE g.asset_id = a.id
                      AND g.key = 'revenue_growth_pct' AND g.scenario = 'base'
                      AND g.indication_id IS NULL AND g.year IS NULL) AS growth_source
             FROM assets a JOIN companies c ON c.id = a.owner_company_id
             JOIN assumptions m ON m.asset_id = a.id AND m.key = 'therapy_mode'
                  AND m.scenario = 'base' AND m.indication_id IS NULL
            WHERE m.text_value = 'marketed'
            ORDER BY c.ticker, name""").fetchall()
    shares_of: dict = {}
    lines, not_checked = [], {}
    for r in rows:
        inputs = A.load(conn, r["id"], "base")
        if int((inputs.get("scalars") or {}).get("forecast_start_year") or 0) != year:
            continue
        line = {"ticker": r["ticker"], "asset_id": r["id"], "name": r["name"], "year": year,
                "vintage": vintage(r["growth_source"], year)}
        try:
            built = F.build(copy.deepcopy(inputs))
            first = float(built["revenue_after_loe"][0])
        except Exception as exc:  # a line the engine cannot build is named, not hidden
            line.update(checked=False, reason=f"the engine could not build it ({type(exc).__name__})")
            lines.append(line)
            not_checked[line["reason"]] = not_checked.get(line["reason"], 0) + 1
            continue
        if r["company_id"] not in shares_of:
            shares_of[r["company_id"]] = company_shares(
                V._filed_to_date(conn, r["company_id"], year), year)
        implied = implied_year(inputs.get("actuals") or [], year, shares_of[r["company_id"]])
        line["forecast"] = first
        if implied is None or implied["value"] <= 0:
            reason = (f"nothing of {year} is filed for it" if not any(
                span(inputs.get("actuals") or [], year, m) for m in MONTHS)
                else f"no seasonality to carry its months of {year} to the year")
            line.update(checked=False, reason=reason)
            not_checked[reason] = not_checked.get(reason, 0) + 1
        else:
            gap = first / implied["value"] - 1.0
            line.update(checked=True, implied=implied["value"], gap=gap,
                        months=implied["months"], basis=implied["basis"],
                        implied_words=implied["words"], off=abs(gap) > tolerance)
        lines.append(line)
    off = sorted((x for x in lines if x.get("off")),
                 key=lambda x: -abs(x["forecast"] - x["implied"]))
    return {"year": year, "tolerance": tolerance, "lines": lines, "off": off,
            "not_checked": not_checked}


def summary_line(result: dict) -> str:
    """One line: how many lines were checked, how many are off, and what was not checked."""
    checked = [x for x in result["lines"] if x.get("checked")]
    skipped = sum(result["not_checked"].values())
    return (f"{len(result['off'])} of {len(checked)} marketed lines checked have a "
            f"{result['year']} more than {result['tolerance']:.0%} from what their filed "
            f"periods imply; {skipped} not checked")


if __name__ == "__main__":
    import sys

    import db

    conn = db.get_connection(sys.argv[1] if len(sys.argv) > 1 else None)
    got = lines_off(conn)
    print(summary_line(got))
    for x in got["off"]:
        print(f"  {x['ticker']:6} {x['name'][:28]:28} {x['forecast']:>12,.1f} against "
              f"{x['implied']:>12,.1f} ({x['gap']:+.1%}, {x['basis']}, {x['months']} months);"
              f" {x['vintage'][:70]}")
    for reason, n in sorted(got["not_checked"].items(), key=lambda kv: -kv[1]):
        print(f"  not checked, {reason}: {n}")
