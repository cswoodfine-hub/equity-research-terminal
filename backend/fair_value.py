"""A company's fair value as a range across lenses, not one number.

The sum of the parts is the anchor: every product valued on its own build. Where a
build's level is a broker's, an aggregator's or the consensus's figure, that is said
(provenance.py, roadmap R5): such revenue is pushed 40% either way inside the rating's band,
and above a quarter of the size of equity the company is not rated and the analysts'
targets are not read as a comparison, since the value would partly be their own number.
It is also one model with conventions of its own, and across the book it read a median 25%
below the share price. So the page sets it beside the other ways a price is judged, each with its
basis stated, and splits the gap to the price into what the forecast explains and what is
left for the valuation's conventions:

- **Revenue against guidance.** The modelled book's revenue for the guided year against
  what the company guides. The book is revalued with its revenue level matched to the
  guidance, so the value the forecast level explains is separated from the rest.
- **The sum of the parts, pushed.** Every discount rate a point either way.
- **Trading comparables.** The peers' price to next-twelve-months consensus EPS (Nasdaq)
  and enterprise value to last-fiscal-year revenue (filed), applied to the company at the
  peers' quartiles.
- **Takeover precedents.** What acquirers paid for commercial-stage biopharma, enterprise
  value over the target's trailing revenue (``data/precedent_transactions.csv``).
- **Analyst price targets**, low to high, from the same feed.
- **The trading range** of the last 52 weeks.

Every figure is per US-listed share in dollars: the book's share divisor already folds in
the depositary ratio and the exchange rate. A lens without its inputs is left out with a
reason, never filled.
"""

from __future__ import annotations

import datetime as dt
import math
import re
import statistics
import time
import threading

import csv
import pathlib

import breakpoints as B
import db
import exchange_basis
import forecast
import forecast_view as V
import growth_analogues as GA
import no_programme_left as NP
import provenance
import reliability

GUIDED_YEAR = 2026
WACC_STEP = 0.01
PEER_TTL_S = 15 * 60     # the prices it reads refresh on the same cadence
_peer_cache: dict = {}
_peer_build = threading.Lock()


def _quartiles(values: list) -> tuple | None:
    """(lower quartile, median, upper quartile), or None with fewer than four values."""
    values = sorted(v for v in values if v is not None and math.isfinite(v))
    if len(values) < 4:
        return None
    q = statistics.quantiles(values, n=4, method="inclusive")
    return q[0], q[1], q[2]


# --- revenue against guidance ------------------------------------------------------
def guidance(conn, company_id: int, year: int, prior_revenue: float | None,
             unit: str | None) -> dict:
    """The newest revenue guidance for the year, in millions of the reporting currency.
    Growth guidance is applied to the prior year's reported revenue, and says so. Where
    none can be read against the book, {"reason"} says why: no guidance, guidance in
    words, guidance on product sales alone, or a currency the book is not in."""
    row = conn.execute(
        """SELECT metric, value, low, high, currency, as_of, note, fx_basis
             FROM consensus_estimates
            WHERE company_id = ? AND source = 'guidance' AND period = ?
              AND metric IN ('Revenue', 'RevenueGrowth', 'ProductSales')
            ORDER BY as_of DESC, metric = 'Revenue' DESC LIMIT 1""",
        (company_id, f"FY{year}")).fetchone()
    if row is None:
        return {"reason": f"no FY{year} revenue guidance on file"}
    if row["metric"] == "ProductSales":
        return {"reason": f"FY{year} guidance covers product sales only, not total revenue"}
    if row["value"] is None and (row["low"] is None or row["high"] is None):
        return {"reason": (f"FY{year} revenue guidance is stated in words, not a number"
                           if row["metric"] == "RevenueGrowth"
                           else f"the company gives no FY{year} revenue guidance")}
    mid = row["value"] if row["value"] is not None else (row["low"] + row["high"]) / 2.0
    low = row["low"] if row["low"] is not None else mid
    high = row["high"] if row["high"] is not None else mid
    if row["metric"] == "RevenueGrowth":
        if prior_revenue is None:
            return {"reason": f"no FY{year - 1} revenue to apply growth guidance to"}
        # A growth rate guided at constant exchange rates is not a growth rate on
        # reported revenue, and the difference is whatever the currency did. This used
        # to grep the note for "constant" and use the answer only to append a caption,
        # while the arithmetic below treated both the same, so a reader saw a number on
        # the wrong basis with a line underneath confirming the basis. The lens is
        # withheld instead. The stated percentage is not converted to a reported one:
        # that needs a currency mix by geography the book does not carry.
        basis = row["fx_basis"]
        if basis == "cer":
            return {"reason": (f"FY{year} revenue is guided at constant exchange "
                               "rates, which cannot be applied to reported revenue")}
        if basis is None:
            return {"reason": (f"FY{year} revenue guidance states no currency basis, "
                               "so it cannot be read against reported revenue")}
        scale = prior_revenue / 1e6
        stated = f"about {mid:g}%" if low == high else f"{low:g}% to {high:g}%"
        dated = (" at the exchange rates the release names"
                 if basis == "reported_with_stated_rate_date" else "")
        return {"mid": scale * (1 + mid / 100), "low": scale * (1 + low / 100),
                "high": scale * (1 + high / 100), "as_of": row["as_of"],
                "note": row["note"], "fx_basis": basis,
                "basis": (f"growth of {stated} on a reported basis{dated}, applied to "
                          f"FY{year - 1} reported revenue")}
    if (row["currency"] or unit or "").upper() != (unit or "").upper():
        return {"reason": f"FY{year} guidance is in {row['currency']}, the book in {unit}"}
    return {"mid": mid / 1e6, "low": low / 1e6, "high": high / 1e6, "as_of": row["as_of"],
            "note": row["note"], "fx_basis": row["fx_basis"],
            "basis": "revenue as guided"}


_AT_CLOSING = re.compile(r"\bclosing rates on ([A-Z][a-z]+) \d{1,2}, (\d{4})")
_MONTHS = {name: i for i, name in enumerate(
    ("January", "February", "March", "April", "May", "June", "July", "August", "September",
     "October", "November", "December"), 1)}


def guide_rates(conn, company_id: int, year: int, guided: dict) -> tuple:
    """(multiplier, months): what a guide in the filer's own currency comes to at the rates
    the book's revenue stands at (exchange_basis). A guide struck at the closing rates of a
    day is read at that month's average; any other at the average of the guided year's
    months on file. One for a filer whose sales have no currency on file."""
    found = _AT_CLOSING.search(guided.get("note") or "")
    if found and found.group(1) in _MONTHS:
        months = [(int(found.group(2)), _MONTHS[found.group(1)])]
    else:
        months = exchange_basis.months_on_file(conn, year)
    return exchange_basis.company_multiplier(conn, company_id, months), months


def model_revenue(book: B.Book, year: int) -> dict:
    """The modelled book's revenue in a year, millions of the reporting currency.

    A product or line whose forecast starts the year after is anchored on that year's run
    rate, the first half as reported and the second at the second quarter's pace, and that
    anchor stands in for the year. Pipeline revenue is risked at its probability. Revenue
    is taken before any share of a co-owned product, since guidance is what the company
    books."""
    products = run_rate = pipeline = lines = 0.0
    for part in book.counted:
        years = part.get("years") or []
        share = part.get("share") or 1.0
        scalars = book.inputs_by_asset[part["asset_id"]].get("scalars") or {}
        if year in years:
            value = (part.get("revenue_share") or [])[years.index(year)] / share
            if part.get("is_marketed"):
                products += value
            else:
                pipeline += value * (part.get("pos") if part.get("pos") is not None else 1.0)
        elif (years and min(years) == year + 1 and part.get("is_marketed")
              and scalars.get("base_revenue")):
            run_rate += scalars["base_revenue"]
    for part in book.streams:
        years = part.get("years") or []
        if year in years:
            lines += (part.get("revenue") or [])[years.index(year)]
        elif years and min(years) == year + 1 and part.get("base_revenue"):
            lines += part["base_revenue"]
    return {"products": products, "run_rate": run_rate, "pipeline_risked": pipeline,
            "lines": lines, "total": products + run_rate + pipeline + lines}


def scale_trials(book: B.Book, factor: float, year: int):
    """Trials that move every product and line with revenue in the year by one factor,
    through the input that sets its level: the reported base for a marketed product or a
    line, the pool for a franchise, the net price for a patient-built product."""
    def asset_trial(part, inputs):
        scalars = dict(inputs.get("scalars") or {})
        years = part.get("years") or []
        has_year = year in years or (years and min(years) == year + 1)
        if not has_year or not any(part.get("revenue_share") or []):
            return None
        if part.get("mode") == "marketed" and scalars.get("base_revenue"):
            scalars["base_revenue"] = scalars["base_revenue"] * factor
            return {**inputs, "scalars": scalars}
        if part.get("mode") == "franchise" and scalars.get("franchise_revenue"):
            scalars["franchise_revenue"] = scalars["franchise_revenue"] * factor
            return {**inputs, "scalars": scalars}
        if year in years:
            price = forecast.net_price(scalars)
            if price:
                return V.apply_lever(inputs, "net_price_per_patient", price * factor)
        return None

    def line_trial(part, scalars):
        if not scalars.get("base_revenue"):
            return None
        return {**scalars, "base_revenue": scalars["base_revenue"] * factor}
    return asset_trial, line_trial


def revenue_split(book: B.Book, year: int = GUIDED_YEAR) -> dict:
    """The modelled book's revenue against guidance, and the value that difference
    explains. {"ok": False, "reason"} where no guidance or revenue is on file."""
    conn = db.get_connection(book.db_path)
    try:
        prior = conn.execute(
            """SELECT value, unit FROM financials WHERE company_id = ? AND metric = 'Revenues'
                 AND period_type = 'FY' AND fiscal_year = ? ORDER BY period_end DESC LIMIT 1""",
            (book.company_id, year - 1)).fetchone()
        guided = guidance(conn, book.company_id, year, prior["value"] if prior else None,
                          prior["unit"] if prior else None)
        if "reason" in guided:
            return {"ok": False, "reason": guided["reason"]}
        # The guide and the revenue no product carries are the filer's own figures; the
        # book's revenue stands at today's exchange rates, so both are read there.
        of, struck = guide_rates(conn, book.company_id, year, guided)
        carried_at = exchange_basis.company_multiplier(
            conn, book.company_id, exchange_basis.year_months(year - 1))
        if abs(of - 1.0) > 1e-9:
            guided = {**guided, "stated_mid": guided["mid"],
                      **{key: guided[key] * of for key in ("mid", "low", "high")},
                      "basis": (f"{guided['basis']}, {guided['mid']:,.0f}mm at the rates of "
                                f"{exchange_basis.said_months(struck)} and "
                                f"{guided['mid'] * of:,.0f}mm at today's")}
    finally:
        conn.close()
    modelled = model_revenue(book, year)
    coverage = book.verdict.get("coverage") or {}
    unmodelled = max(0.0, (coverage.get("untagged_revenue") or 0.0) / 1e6) * carried_at
    if not modelled["total"]:
        return {"ok": False, "reason": f"no modelled revenue in {year}"}

    def matched(target_mm: float) -> float | None:
        factor = (target_mm - unmodelled) / modelled["total"]
        if factor <= 0:
            return None
        value = book.equity_with(*scale_trials(book, factor, year))
        return None if math.isnan(value) else value

    expected = modelled["total"] + unmodelled
    mid = matched(guided["mid"])
    return {
        "ok": True, "year": year, "unit": prior["unit"] if prior else None,
        "guidance": guided, "modelled": modelled,
        "unmodelled_prior_year": unmodelled, "expected": expected,
        "gap_pct": guided["mid"] / expected - 1.0,
        "equity": book.equity, "close": book.close,
        "matched_equity": mid,
        "matched_low": matched(guided["low"]) if guided["low"] != guided["mid"] else mid,
        "matched_high": matched(guided["high"]) if guided["high"] != guided["mid"] else mid,
        "explained_by_revenue": (mid - book.equity) if mid is not None else None,
        "left_for_conventions": (book.close - mid) if mid is not None else None,
        "basis": ("the modelled book's revenue, with launches and lines anchored on the "
                  f"{year} run rate standing in for {year} and pipeline revenue risked, plus "
                  f"FY{year - 1} revenue no product or line carries, held flat; the book is "
                  "revalued with every product and line moved by one factor so the total "
                  "meets guidance"),
    }


# --- the sum of the parts, pushed ---------------------------------------------------
def discount_range(book: B.Book) -> dict:
    def at(shift):
        return book.equity_with(
            lambda part, inputs: V.apply_lever(inputs, "wacc", (part.get("wacc") or 0.07) + shift),
            lambda part, scalars: {**scalars, "wacc": (part.get("wacc") or 0.07) + shift})
    low, high = at(WACC_STEP), at(-WACC_STEP)
    return {"low": low, "mid": book.equity, "high": high,
            "basis": "every product's and line's discount rate a point higher and lower"}


def fade_range(book: B.Book, measured: dict | None = None) -> dict | None:
    """Every measured fade at its band's lower and upper quartile, the rest held."""
    measured = GA.measure() if measured is None else measured

    def at(which: str):
        touched = []

        def asset_trial(part, inputs):
            got = GA.applies(inputs.get("scalars") or {}, book.rows_by_asset[part["asset_id"]])
            band = GA.for_growth(measured, got[1]) if got else None
            if band is None:
                return None
            touched.append(part["name"])
            value = band.get(which) if band.get(which) is not None else band.get(f"{which}_at_least")
            return V.apply_lever(inputs, "growth_fade_years", GA.whole_years(value))
        value = book.equity_with(asset_trial, lambda part, scalars: None)
        return value, touched
    low, touched = at("low")
    high, _ = at("high")
    if not touched or math.isnan(low) or math.isnan(high):
        return None
    return {"lens": "sum of the parts, growth fade at the analogue quartiles",
            "key": "sotp_fade", "low": min(low, high), "mid": book.equity,
            "high": max(low, high), "products": len(touched),
            "basis": (f"the {len(touched)} products whose fade is measured, each at the lower "
                      "and upper quartile of the fade peaked drugs growing as fast took; "
                      "every other assumption held")}


# --- the launches at the company's own record ----------------------------------------
def launch_record_range(book: B.Book) -> dict | None:
    """The sum re-run with the launches beyond the named pipeline at the company's own
    launch productivity, and at the pool's, beside the blend the headline uses.

    Registered as R4 of docs/research/2026-12-10-launch-productivity-test.md, to be shown
    whatever the test found. The test found the own record no better a guide to the
    next launches than the pool (R2), so the headline keeps the blend and this lens is
    not in MODEL_LENSES: it moves no rating."""
    future = (book.sotp or {}).get("research") or (book.sotp or {}).get("future") or {}
    own, pool = future.get("own_rate"), future.get("rate")
    if own is None or pool is None or not future.get("own_launches") or not future.get("value"):
        return None

    def at(rate):
        value = book.price_gap(book.book, book.parts, rate=rate) + book.close
        return None if math.isnan(value) else value
    own_equity, pool_equity = at(own), at(pool)
    if own_equity is None or pool_equity is None:
        return None
    weight = future.get("credibility") or 0.0
    return {"lens": "sum of the parts, launches at the company's own record",
            "key": "sotp_launch_record", "low": min(own_equity, pool_equity),
            "mid": book.equity, "high": max(own_equity, pool_equity),
            "own_equity": own_equity, "pool_equity": pool_equity,
            "own_rate": own, "pool_rate": pool, "rate_used": future.get("rate_used"),
            "own_launches": future.get("own_launches"), "own_weight": weight,
            "own_counted": future.get("own_counted"),
            "basis": (f"the launches beyond the named pipeline at the company's own record, "
                      f"{own:.3f} of revenue a dollar of R&D on "
                      f"{future.get('own_launches')} launches, and at the pool's {pool:.3f}; "
                      f"the headline blends them, {weight:.0%} own. Tested on 2019 rates "
                      "against the launches since, the own record predicted no better than "
                      "the pool, so this lens moves no rating")}


# The decline across cohorts the analyst's registered test (docs/research/
# 2026-12-10-launch-productivity-test.md, R3) measured and did not pass: 3.7% a year on the
# registered sample, interval -16.4% to 31.0%. Shown beside the headline, never in it
# (decided with the analyst on 2026-12-23).
PRODUCTIVITY_DECAY = 0.037


def research_variants(book: B.Book) -> dict | None:
    """The sum re-run two ways that the headline does not take, beside it (roadmap R4 and
    R2 of the 2026-12-18 audit, 2026-12-23): the launches the research buys with
    productivity falling PRODUCTIVITY_DECAY a year for each later cohort, and every
    programme's development at DiMasi 2016's per-phase level, which includes the
    compounds that fail within a phase (dev_costs), in place of Sertkaya's. Neither is in
    MODEL_LENSES: no rating moves."""
    research = (book.sotp or {}).get("research") or {}
    if not research.get("value") and not research.get("spend_value"):
        return None
    decayed = book.price_gap(book.book, book.parts, decay=PRODUCTIVITY_DECAY) + book.close

    def dear(part, inputs):
        if part.get("is_marketed") or not inputs.get("development"):
            return None
        return {**inputs, "development_high": True}
    high = book.equity_with(dear, lambda part, scalars: None)
    values = [v for v in (decayed, high) if v is not None and not math.isnan(v)]
    if not values:
        return None
    return {"lens": "sum of the parts, research and development read harder",
            "key": "sotp_research_variants", "low": min(values + [book.equity]),
            "mid": book.equity, "high": max(values + [book.equity]),
            "decay_equity": decayed, "dimasi_equity": high, "decay": PRODUCTIVITY_DECAY,
            "basis": (f"the launches the research buys falling {PRODUCTIVITY_DECAY:.1%} a "
                      "year for each later cohort (the registered test's point estimate, "
                      "which did not pass its rule), and each programme's development at "
                      "DiMasi 2016's per-phase level; neither is in the headline, and this "
                      "lens moves no rating")}


# --- the sourced corrections (L5) ----------------------------------------------------
# Registered in research/edge/PREREGISTRATION.md ("L5") before it was computed. Each is
# already a forecaster under test (S0 in step 5, A3 in step 4, the takeover option in
# step 6); together they are about the size of what the market pays above the book in
# biotech (docs/research/2026-12-07-what-the-market-pays-for.md). A lens beside the
# headline, not in it, so those tests still run; not in MODEL_LENSES, so no rating moves.
# RECAL was fitted on one gate's odds, the Phase 3 readout's (p3_to_nda), against whether
# the primary endpoint was met. So it recalibrates that gate and nothing else: the steps
# after the readout are chained on as the line's legs carry them (audit W2-11).
RECAL = (0.939, 1.669)          # step 2: expit(a + b logit p), 113 Phase 3 readouts
RECAL_GATE = "p3_to_nda"
PEAK_MEAN = (1.3, 1.65)         # mean over median peak, report A3 (Cha, Rifai and Sarraf)
BID_RATE = (0.02, 0.05)         # bids a year: Penn 0.021 small firms; 42 of 621 biotechs
BID_YEARS = 3
BID_PREMIUM = 0.53              # median control premium, H1 2026, $1-25bn biopharma targets
BID_CAP_MUSD = 25000.0          # the survey's largest target


def _recalibrated(p: float) -> float:
    p = min(max(p, 0.01), 0.99)
    return 1.0 / (1.0 + math.exp(-(RECAL[0] + RECAL[1] * math.log(p / (1.0 - p)))))


def gate_odds(gate: dict | None) -> float | None:
    """The odds a line's next gate carries: its p_gate, else read off stated legs, where
    p_gate is null, as the call log reads them (pos_now = p x success + (1 - p) x failure).
    None where the legs decide nothing or imply no probability."""
    gate = gate or {}
    if gate.get("p_gate") is not None:
        return float(gate["p_gate"])
    now, win, lose = gate.get("pos_now"), gate.get("pos_success"), gate.get("pos_failure")
    if None in (now, win, lose) or win == lose:
        return None
    p = (now - lose) / (win - lose)
    return p if 0.0 <= p <= 1.0 else None


def recalibrated_value(gate: dict | None) -> float | None:
    """A line's value with its Phase 3 readout odds recalibrated and the rest chained.

    ``forecast.leg_value`` is linear in the odds, so a line is worth its failure leg plus
    its odds times the swing, and recalibrating the gate's odds alone gives
    rnpv_failure + recal(p_gate) x (rnpv_success - rnpv_failure), the steps after the
    readout carried in the success leg untouched. None, for the line to stand as it is,
    where there is no gate, the gate is not the Phase 3 readout (the FDA decision comes
    after it), or the legs give no odds."""
    gate = gate or {}
    if gate.get("gate") != RECAL_GATE:
        return None
    p = gate_odds(gate)
    win, lose = gate.get("rnpv_success"), gate.get("rnpv_failure")
    if p is None or win is None or lose is None:
        return None
    return lose + _recalibrated(p) * (win - lose)


def sourced_corrections(book: B.Book) -> dict | None:
    """L5: the book with Phase 3 readout odds recalibrated, still-climbing products at
    their mean peak, and a takeover option where the company is the size bidders buy."""
    sotp = book.sotp or {}
    if not sotp.get("enterprise") or not book.shares:
        return None
    carry = sotp["enterprise_today"] / sotp["enterprise"]
    price_year = int(str(sotp.get("price_date") or "0")[:4] or 0)
    odds_add, climbing = 0.0, 0.0
    phase3, left = 0, 0
    for part in book.counted:
        if part.get("sales_path"):
            continue            # an expectation with its own odds, not a median peak
        value = part.get("rnpv_share") or 0.0
        if not part.get("is_marketed") and part.get("phase") == "Phase 3":
            corrected = recalibrated_value(part.get("gate"))
            if corrected is None:
                left += 1           # no gate, or past its readout: it stands as it is
            else:
                odds_add += corrected - value
                value = corrected
                phase3 += 1
        if not part.get("is_marketed") or (part.get("peak_year") or 0) > price_year:
            climbing += value
    cap = book.close * book.shares / 1e6
    bid = cap <= BID_CAP_MUSD

    def at(peak: float, rate: float) -> float:
        lift = (odds_add + (peak - 1.0) * climbing) * carry
        equity = book.equity + book.per_share(lift)
        if bid and equity > 0:
            equity *= 1.0 + (1.0 - (1.0 - rate) ** BID_YEARS) * BID_PREMIUM
        return equity
    low, high = at(PEAK_MEAN[0], BID_RATE[0]), at(PEAK_MEAN[1], BID_RATE[1])
    return {"lens": "sum of the parts, sourced corrections", "key": "sourced_corrections",
            "low": min(low, high), "mid": (low + high) / 2, "high": max(low, high),
            "phase3_recalibrated": phase3, "phase3_left": left, "takeover_option": bid,
            "basis": ("Phase 3 readout odds recalibrated on the book's own readouts (step "
                      "2) with the steps after the readout chained on, every product "
                      "still climbing at its mean peak (x1.3 to x1.65), and "
                      + ("a takeover option at 2% to 5% a year and a 53% premium"
                         if bid else "no takeover option above a $25bn market value")
                      + "; a lens under test, not the headline")}


# --- trading comparables ----------------------------------------------------------
def _ntm_eps(conn, company_id: int, as_of: str) -> dict | None:
    """Next-twelve-months EPS: the two consensus fiscal years weighted by the months of
    each inside the twelve months from the price date. Assumes December year ends, which
    every company in the book has."""
    rows = {r["period"]: r["value"] for r in conn.execute(
        """SELECT e.period, e.value FROM consensus_estimates e
            WHERE e.company_id = ? AND e.metric = 'EPS' AND e.source IN ('nasdaq', 'fmp')
              AND e.as_of = (SELECT MAX(as_of) FROM consensus_estimates e2
                              WHERE e2.company_id = e.company_id AND e2.metric = 'EPS'
                                AND e2.period = e.period AND e2.source = e.source)""",
        (company_id,))}
    date = dt.date.fromisoformat(as_of[:10])
    this, nxt = rows.get(f"FY{date.year}"), rows.get(f"FY{date.year + 1}")
    if this is None or nxt is None:
        return None
    remaining = (dt.date(date.year, 12, 31) - date).days / 365.0
    value = this * remaining + nxt * (1.0 - remaining)
    return {"value": value, "weight_this_year": remaining,
            "basis": f"FY{date.year} and FY{date.year + 1} consensus EPS weighted by the "
                     f"months of each in the twelve months from {as_of[:10]}"}


def _metrics(book: B.Book) -> dict:
    """A company's own multiples, per US-listed share."""
    conn = db.get_connection(book.db_path)
    try:
        revenue = conn.execute(
            """SELECT value, fiscal_year FROM financials WHERE company_id = ?
                 AND metric = 'Revenues' AND period_type = 'FY'
                ORDER BY fiscal_year DESC, period_end DESC LIMIT 1""",
            (book.company_id,)).fetchone()
        eps = _ntm_eps(conn, book.company_id, book.sotp.get("price_date") or
                       dt.date.today().isoformat())
    finally:
        conn.close()
    out = {"ticker": book.ticker, "close": book.close}
    net_cash_ps = book.per_share(book.net_cash)
    out["net_cash_ps"] = net_cash_ps
    if revenue and revenue["value"]:
        revenue_ps = revenue["value"] / book.shares
        out.update(revenue_ps=revenue_ps, revenue_year=revenue["fiscal_year"],
                   ev_sales=(book.close - net_cash_ps) / revenue_ps)
    if eps and eps["value"] and eps["value"] > 0:
        out.update(eps_ntm=eps["value"], pe_ntm=book.close / eps["value"],
                   eps_basis=eps["basis"])
    return out


def universe(db_path=None) -> list[dict]:
    """Every valued company's own multiples, for the peer quartiles."""
    conn = db.get_connection(db_path)
    try:
        tickers = [r["ticker"] for r in conn.execute(
            """SELECT DISTINCT c.ticker FROM companies c
                 JOIN assets a ON a.owner_company_id = c.id
                 JOIN assumptions s ON s.asset_id = a.id ORDER BY c.ticker""")]
    finally:
        conn.close()
    out = []
    for ticker in tickers:
        book = B.Book(db_path, ticker)
        if book.ok:
            out.append(_metrics(book))
    return out


# How far either way the reporting cross is taken. Larger than the 2% bar that flags a
# move, because a lens is a range the value could reasonably be in rather than a
# threshold: the four crosses the universe reports in each travelled about 3% across the
# stored set in two months.
TRANSLATION_SHIFT = 0.05


def translation_range(book) -> dict | None:
    """The reporting cross 5% either way, for a filer that does not report in dollars.

    None for a dollar filer, which has no translation to vary, and that is most of the
    universe: this lens reaches Novo, Sanofi and GSK.

    Worked out rather than measured. The rate is folded into the divisor as ``shares /
    rate``, so whatever the filer sells and owes in its own currency is worth 5% more or
    less in dollars. What it sells and owes in other currencies is not: a dollar sale is
    read at the same day's rate and is the same dollar whatever the euro does, and so is a
    dollar debt (exchange_basis, 2026-12-28 and 2026-12-29). Until then the whole value
    moved one for one. The share of the business that stands still is taken as the share of
    its sales made in other currencies, and what it owes in them stands still with it.
    Held to a run of the whole valuation on 2026-12-29, a reporting currency 5% stronger:
    Sanofi 2.4% here against 2.1%, GSK 0.3% against 0.3%, Bayer 3.8% against 3.8%, Novo
    1.5% against 1.3%, Roche 1.1% against 0.6%.
    """
    sotp = book.sotp or {}
    fx_used = sotp.get("fx") or {}
    if fx_used.get("currency") in (None, "USD") or not fx_used.get("rate"):
        return None
    if book.equity is None:
        return None
    elsewhere = fx_used.get("elsewhere") or 0.0
    owed = sotp.get("owed_elsewhere_per_share") or 0.0
    still = elsewhere * (sotp.get("enterprise_today_per_share") or 0.0) - owed
    swing = TRANSLATION_SHIFT * (book.equity - still)
    return {"lens": f"the {fx_used['currency']} translation ±5%",
            "key": "translation",
            "low": book.equity - abs(swing),
            "mid": book.equity,
            "high": book.equity + abs(swing),
            "basis": (f"the reference rate {TRANSLATION_SHIFT:.0%} stronger and weaker, "
                      f"the business unchanged: {fx_used['currency']} at "
                      f"{fx_used['rate']:.4f} USD on {fx_used['as_of']}, folded into "
                      "the per-share divisor"
                      + (f". {elsewhere:.0%} of its sales are made in other currencies and "
                         "stand at the same day's rates, so that share of the business is "
                         "worth the same in dollars"
                         + (", and so is what it owes in them" if owed > 0 else "")
                         + ". The rest moves one for one"
                         if elsewhere else
                         ", so dollar value per share moves with it one for one"))}


def cached_universe(db_path=None) -> list[dict]:
    """The peer multiples, rebuilt at most every fifteen minutes: every company's book
    is valued to read them, and one page asks for all of them."""
    # Keyed on what the multiples are read from as well as the clock (2026-12-08): the
    # prices, the filed financials, the consensus, the rates and the registers under
    # data/, in this book file. A swap or a new close is a new key. An odds step or any
    # other assumption write is not: no multiple reads a probability, so a readout landed
    # by the watch no longer costs every company a 37 second rebuild of its peers.
    version = peer_inputs_version(db_path)
    hit = _peer_cache.get(db_path)
    if hit and hit[2] == version and time.monotonic() - hit[0] < PEER_TTL_S:
        return hit[1]
    with _peer_build:
        # Other tickers and a retry can all arrive during the first build.
        version = peer_inputs_version(db_path)
        hit = _peer_cache.get(db_path)
        if hit and hit[2] == version and time.monotonic() - hit[0] < PEER_TTL_S:
            return hit[1]
        peers = universe(db_path)
        _peer_cache[db_path] = (time.monotonic(), peers, version)
        return peers


PEER_TABLES = ("prices", "financials", "consensus_estimates", "fx_rates")


def peer_inputs_version(db_path=None) -> tuple:
    """The book file, the newest row of each table a peer multiple reads, the newest
    file under data/, and the day."""
    import response_cache
    conn = db.get_connection(db_path)
    try:
        newest = []
        for table in PEER_TABLES:
            try:
                newest.append(conn.execute(f"SELECT MAX(rowid) FROM {table}").fetchone()[0])
            except Exception:                                     # noqa: BLE001
                newest.append(None)
    finally:
        conn.close()
    return (db.version(db_path)[0], tuple(newest), response_cache._newest_data_file(),
            dt.date.today().isoformat())


def comps(book: B.Book, peers: list[dict]) -> list[dict]:
    """The company valued at its peers' quartile multiples. Peers exclude the company."""
    own = _metrics(book)
    others = [p for p in peers if p["ticker"] != book.ticker]
    lenses = []
    pe = _quartiles([p.get("pe_ntm") for p in others])
    if pe and own.get("eps_ntm"):
        lenses.append({"lens": "trading comps, P/E next twelve months", "key": "pe_ntm",
                       "low": pe[0] * own["eps_ntm"], "mid": pe[1] * own["eps_ntm"],
                       "high": pe[2] * own["eps_ntm"], "own_multiple": own.get("pe_ntm"),
                       "peer_quartiles": pe, "peers": len(others),
                       "basis": "peers' price to next-twelve-months consensus EPS at their "
                                "lower quartile, median and upper quartile, times this "
                                "company's " + own["eps_basis"]})
    evs = _quartiles([p.get("ev_sales") for p in others])
    if evs and own.get("revenue_ps"):
        lenses.append({"lens": f"trading comps, EV / FY{own['revenue_year']} revenue",
                       "key": "ev_sales",
                       "low": evs[0] * own["revenue_ps"] + own["net_cash_ps"],
                       "mid": evs[1] * own["revenue_ps"] + own["net_cash_ps"],
                       "high": evs[2] * own["revenue_ps"] + own["net_cash_ps"],
                       "own_multiple": own.get("ev_sales"), "peer_quartiles": evs,
                       "peers": len(others),
                       "basis": "peers' enterprise value over last fiscal year revenue at "
                                "their quartiles, times this company's revenue, plus its net "
                                "cash"})
    return lenses


# --- takeover precedents -----------------------------------------------------------
PRECEDENTS = pathlib.Path(__file__).resolve().parent.parent / "data" / "precedent_transactions.csv"
# A multiple paid for a company with one launch and little revenue measures the launch,
# not a business, and runs to hundreds of times sales. Only targets with at least this
# much trailing revenue are read.
MIN_TARGET_REVENUE_MUSD = 1000.0


def _float(text):
    try:
        return float(text) if (text or "").strip() else None
    except ValueError:
        return None


def precedents(path=None) -> list[dict]:
    """Deals with an enterprise value and trailing revenue, each with its multiple.
    Enterprise value is the stated one, or equity value less cash plus debt where the
    filings give both."""
    source = pathlib.Path(path) if path else PRECEDENTS
    if not source.exists():
        return []
    out = []
    with source.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(line for line in handle if not line.lstrip().startswith("#")):
            # The twelve months to the last 10-Q before announcement where there is one,
            # the last full year otherwise: what the acquirer could see.
            revenue = _float(row.get("revenue_ttm_musd")) or _float(row.get("revenue_fy_musd"))
            ev = _float(row.get("enterprise_value_musd"))
            if ev is None:
                equity = _float(row.get("equity_value_musd"))
                cash, debt = _float(row.get("target_cash_musd")), _float(row.get("target_debt_musd"))
                if None not in (equity, cash, debt):
                    ev = equity - cash + debt
            if ev is None or not revenue:
                continue
            out.append({"acquirer": row.get("acquirer"), "target": row.get("target"),
                        "announced": row.get("announced"), "ev_musd": ev,
                        "revenue_musd": revenue, "multiple": ev / revenue,
                        "premium_pct": _float(row.get("premium_pct"))})
    return out


def takeover(book: B.Book, deals: list[dict] | None = None) -> dict | None:
    """The company at the quartiles of what acquirers paid for trailing revenue."""
    deals = precedents() if deals is None else deals
    usable = [d for d in deals if d["revenue_musd"] >= MIN_TARGET_REVENUE_MUSD]
    q = _quartiles([d["multiple"] for d in usable])
    own = _metrics(book)
    if q is None or not own.get("revenue_ps"):
        return None
    return {"lens": f"takeover precedents, EV / trailing revenue", "key": "precedents",
            "low": q[0] * own["revenue_ps"] + own["net_cash_ps"],
            "mid": q[1] * own["revenue_ps"] + own["net_cash_ps"],
            "high": q[2] * own["revenue_ps"] + own["net_cash_ps"],
            "peer_quartiles": q, "deals": len(usable),
            "basis": (f"what acquirers paid for {len(usable)} commercial-stage biopharma "
                      f"companies with at least ${MIN_TARGET_REVENUE_MUSD:,.0f}mm of revenue, "
                      "enterprise value over the target's trailing revenue at the "
                      "quartiles, times this company's FY revenue, plus its net cash; a "
                      "control premium is in every one of them")}


def agreed_bid(book: B.Book) -> dict | None:
    """An agreed cash bid for the company itself (pending_takeovers.py): the cash at the
    low and the middle, the cash and the contingent right at its most at the high. Only
    where the bid is in the currency the book values the company in."""
    bid = (book.verdict or {}).get("takeover_bid") or {}
    cash = bid.get("cash_per_share")
    reporting = (((book.sotp or {}).get("fx") or {}).get("currency") or "USD").upper()
    if not cash or (bid.get("currency") or "USD").upper() != reporting:
        return None
    cvr = bid.get("cvr_max_per_share") or 0.0
    return {"lens": f"agreed cash bid by {bid.get('acquirer')}", "key": "agreed_bid",
            "low": cash, "mid": cash, "high": cash + cvr,
            "basis": (f"{bid.get('acquirer')} agreed on {bid.get('announced')} to pay "
                      f"${cash:,.2f} a share in cash"
                      + (f", plus a contingent value right of up to ${cvr:,.2f} on "
                         "milestones the book does not price" if cvr else "")
                      + f" ({bid.get('accession')}). The price is this less the chance "
                      "the deal fails")}


# --- what the revenue rests on (roadmap R5) -----------------------------------------
def borrowed_range(book: B.Book) -> dict | None:
    """The sum of the parts with the revenue a broker's, an aggregator's or the consensus's
    figure sets (provenance class C) 40% lower and 40% higher: the error the literature
    finds in consensus peak forecasts, the band the audit pushed such value by (W3-01,
    W3-02). In ``MODEL_LENSES``, so a value partly resting on the street's figures needs a
    wider gap to the price before it is rated. Read linearly on the C value at the price
    date, as the audit read it. None where no revenue is so set."""
    prov = (book.sotp or {}).get("provenance") or {}
    c = prov.get("c_per_share")
    if not c or c <= 0 or book.equity is None:
        return None
    low = book.equity - provenance.C_ERROR * c
    high = book.equity + provenance.C_ERROR * c
    return {"lens": "sum of the parts, broker-set revenue 40% either way",
            "key": "sotp_borrowed", "low": low, "mid": book.equity, "high": high,
            "basis": (f"the {c:,.2f} a share of value whose revenue level a broker's, an "
                      "aggregator's or the consensus's figure sets, 40% lower and higher "
                      "(Cha, Rifai and Sarraf 2013: consensus peak forecasts 58% off at "
                      "launch; the audit's band, W3-01)")}


def provenance_view(book: B.Book) -> dict | None:
    """The company's value by what sets its revenue level, for a page: each class a share,
    the C share of the size of equity and whether it closes the rating (roadmap R5)."""
    prov = (book.sotp or {}).get("provenance")
    if not prov:
        return None
    per = book.per_share(1.0) if book.shares else None
    by = prov.get("by_class") or {}
    return {
        "classes": {c: {"words": provenance.WORDS[c],
                        "per_share": (by.get(c, 0.0) * per) if per else None,
                        "share": (prov.get("operating_shares") or {}).get(c)}
                    for c in provenance.CLASSES},
        "c_share": prov.get("c_share"), "c_per_share": prov.get("c_per_share"),
        "gate": prov.get("gate"), "gated": bool(prov.get("gated")),
        "words": provenance.words(prov),
        "c_parts": [{"name": p.get("name"), "part": p.get("part"), "why": p.get("why"),
                     "per_share": (p["value"] * per) if per else None}
                    for p in (prov.get("c_parts") or [])[:6]],
        "basis": prov.get("basis"),
    }


# --- the market's own markers -----------------------------------------------------
def price_targets(book: B.Book) -> dict | None:
    conn = db.get_connection(book.db_path)
    try:
        row = conn.execute(
            """SELECT value, low, high, as_of, note FROM consensus_estimates
                WHERE company_id = ? AND metric = 'PriceTarget' AND source IN ('nasdaq', 'fmp', 'manual')
                ORDER BY as_of DESC LIMIT 1""", (book.company_id,)).fetchone()
    finally:
        conn.close()
    if row is None or row["low"] is None or row["high"] is None:
        return None
    import consensus
    if not consensus.target_usable(book.ticker, row["as_of"]):
        return None                       # a mean of mixed units (data/target_mixed_units.csv)
    return {"lens": "analyst price targets", "key": "targets", "low": row["low"],
            "mid": row["value"], "high": row["high"],
            "basis": f"consensus price target, lowest to highest, as of {row['as_of']} ({row['note']})"}


def trading_range(book: B.Book, weeks: int = 52) -> dict | None:
    conn = db.get_connection(book.db_path)
    try:
        start = (dt.date.fromisoformat(book.sotp["price_date"][:10])
                 - dt.timedelta(weeks=weeks)).isoformat()
        row = conn.execute(
            """SELECT MIN(close) lo, MAX(close) hi, COUNT(*) n FROM prices
                WHERE company_id = ? AND interval = '1d' AND as_of > ?""",
            (book.company_id, start)).fetchone()
    finally:
        conn.close()
    if row is None or not row["n"]:
        return None
    return {"lens": "52-week trading range", "key": "range", "low": row["lo"],
            "mid": book.close, "high": row["hi"],
            "basis": f"lowest and highest daily close since {start}"}


# The lenses that are the sum of the parts itself, pushed on an input it cannot pin down.
# Comps, precedents, targets and the trading range are other ways of pricing the share,
# not the model's own uncertainty, so they do not widen the band a rating reads.
MODEL_LENSES = ("sotp_wacc", "sotp_fade", "sotp_guidance", "translation", "sotp_borrowed")
_PUSHED = {"sotp_wacc": "the discount rate a point either way",
           "sotp_fade": "the growth fade at the analogue quartiles",
           "sotp_guidance": "revenue matched to guidance",
           "translation": "the reporting currency 5% either way",
           "sotp_borrowed": "the revenue brokers' or the consensus's figures set 40% either "
                            "way"}
RATINGS = ("Strong buy", "Buy", "Hold", "Sell")


def _joined(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def rating(equity: float | None, close: float | None, ke: float | None,
           dps: float | None, lenses: list[dict]) -> dict:
    """The twelve-month value and a rating read off the model's own range.

    The twelve-month value is the sum of the parts rolled a year at the cost of equity,
    less the dividend paid out in it, the same roll-forward the verdict carries. A share
    bought at a fair price earns its cost of equity and nothing more, so the rating is
    the return above that: where today's price sits in the range the model's own lenses
    span (discount rate, measured fade, guided revenue, translation), today's value
    against today's price. The same test on twelve-month figures would call a fairly
    priced share a buy on the cost of equity alone.

    - Strong buy: the price is below the low end, so even the model's weakest case
      earns more than the cost of equity.
    - Buy: below the central value, above the low end.
    - Hold: above the central value, inside the high end.
    - Sell: above the high end, so even the model's strongest case earns less.

    No threshold is chosen: the band is the model's measured sensitivity, so a company
    whose value rests on inputs it cannot pin down carries a wide band and needs a wider
    gap to rate either way.

    This is the model's own call, and the one ``call_log`` records. A page shows it through
    ``reliability.shown`` (roadmap R11a): a Tier 3 company is not rated, and on Tier 1 and
    Tier 2 the call is Hold unless the price is at least 15% from the value.
    """
    if equity is None or not close or math.isnan(equity):
        return {"ok": False, "reason": ("no sum of the parts to rate" if equity is None
                                        else "no share price on file")}
    band = [l for l in lenses if l.get("key") in MODEL_LENSES]
    lows = [l["low"] for l in band if l.get("low") is not None and not math.isnan(l["low"])]
    highs = [l["high"] for l in band if l.get("high") is not None and not math.isnan(l["high"])]
    low = min(lows + [equity])
    high = max(highs + [equity])
    if not band:
        # A range of one point would call any gap a strong one.
        call = None
    elif close < low:
        call = "Strong buy"
    elif close < equity:
        call = "Buy"
    elif close <= high:
        call = "Hold"
    else:
        call = "Sell"

    def forward(value):
        return value * (1.0 + ke) - (dps or 0.0) if ke is not None else None

    fwd = forward(equity)
    return {
        "ok": True, "rating": call, "close": close,
        "reason": None if band else "no lens to range the sum of the parts, so no rating",
        "value_today": equity, "low_today": low, "high_today": high,
        "forward_12m": fwd, "forward_low": forward(low), "forward_high": forward(high),
        "upside_12m": (fwd / close - 1.0) if fwd is not None else None,
        # What a holder earns over the year if the value is right: the move to the
        # twelve-month value plus the dividend on the way, against the cost of equity.
        "total_return": ((fwd + (dps or 0.0)) / close - 1.0) if fwd is not None else None,
        "cost_of_equity": ke, "dps": dps,
        "lenses": [l["key"] for l in band],
        "basis": ("today's price against the range the sum of the parts spans with "
                  + _joined([_PUSHED[l["key"]] for l in band])
                  + "; the twelve-month value rolls the central value a year at the cost "
                  "of equity less the dividend") if band else
                 ("the twelve-month value rolls the sum of the parts a year at the cost "
                  "of equity less the dividend; no lens ranges it, so it carries no rating"),
    }


def no_programme(book: B.Book) -> dict:
    """The value of a company with no programme left (no_programme_left.py): its net cash
    as the sum of the parts works it out, and a liquidation figure where the register
    states one. No lens that revalues a pipeline is run, since there is none, and no
    rating is given: the range has no model band to place the price in. The register's
    ``value_on`` says which figure is the value; ``none`` gives the lenses and no value."""
    row = book.no_programme
    sotp = book.sotp or {}
    why = NP.reason(row)
    as_of = sotp.get("balance_sheet_as_of")
    lenses = [{"lens": "net cash, no programme left", "key": "net_cash_only",
               "low": book.equity, "mid": book.equity, "high": book.equity,
               "basis": (f"the sum of the parts with nothing in the enterprise: net cash "
                         f"at the balance sheet of {as_of} and the filed claims, over the "
                         f"book's share count; {why}")}]
    liquid = NP.liquidation(row, book.shares)
    if liquid is not None:
        costs = ("less the stated cost of stopping, "
                 f"${row['costs_low']:,.1f}mm to ${row['costs_high']:,.1f}mm"
                 if row.get("costs_low") is not None else
                 "with no cost of stopping deducted, since no filing states one")
        lenses.append({
            "lens": "liquidation, as filed", "key": "liquidation",
            "low": liquid["low"], "mid": liquid["mid"], "high": liquid["high"],
            "basis": (f"cash of ${row['cash']:,.1f}mm less every liability stated, "
                      f"${row['liabilities']:,.1f}mm, at {row['liq_as_of']}, {costs}, "
                      "over the book's share count and floored at nil. No receivable, "
                      "sale still to come or contingent payment is counted"
                      + (" (the figure is below nil before the floor)"
                         if liquid["floored"] else ""))})
    chosen = {"net_cash": book.equity,
              "liquidation": liquid["mid"] if liquid is not None else None,
              "none": None}[row["value_on"]]
    out = {"ok": chosen is not None, "ticker": book.ticker, "name": book.name,
           "close": book.close, "price_date": sotp.get("price_date"),
           "equity_per_share": chosen, "lenses": lenses,
           "revenue_split": {"ok": False, "reason": "no programme left"},
           "no_programme": {"state": row["state"], "stated_on": row["stated_on"],
                            "accession": row["accession"], "quote": row["quote"],
                            "value_on": row["value_on"], "note": row["note"],
                            "liq_source": row["liq_source"]},
           "tier": reliability.grade(book.ticker),
           "rating": reliability.shown(rating(chosen, book.close, None, None, lenses),
                                       book.ticker)}
    if chosen is None:
        out["reason"] = (f"{why}; no value is stated: "
                         + (row.get("note") or "the register gives no figure")
                         if row["value_on"] == "none" else
                         f"{why}; the register's liquidation figure is incomplete")
    return out


def _on_its_balance_sheet(book: B.Book) -> bool:
    """Whether the company is valued by the no-programme register and not by a model:
    its filings say no programme is left, and nothing is in the enterprise."""
    return book.no_programme is not None and not book.sotp.get("enterprise")


def headline(book: B.Book) -> dict | None:
    """The one figure the company's page shows, or why it shows none: {value, reason,
    basis}. None for an unknown ticker.

    ``company`` reads the same three cases in the same order, and the record keeps this
    figure (``valuation_history.record``), so the page and the record cannot say two
    things. They did for nine companies with nothing modelled: the record kept the sum of
    the parts' net cash as a call, +309% "upside" on Adaptimmune, where the page refused
    seven of them and showed the register's liquidation figure for Caribou and Sangamo
    (swarm findings SM-1 and OUT-7, 2026-12-26).

    ``basis`` is ``sum of the parts``, ``agreed bid`` for a company that has agreed to be
    bought for cash (accuracy plan D5), or the register's ``net_cash``, ``liquidation`` or
    ``none``; None on a refusal."""
    if book.verdict is None:
        return None
    if not book.ok:
        return {"value": None, "reason": book.reason, "basis": None}
    if _on_its_balance_sheet(book):
        shown = no_programme(book)
        return {"value": shown["equity_per_share"], "reason": shown.get("reason"),
                "basis": book.no_programme["value_on"]}
    under_bid = book.sotp.get("stand_alone_per_share") is not None
    return {"value": book.headline, "reason": None,
            "basis": "agreed bid" if under_bid else "sum of the parts"}


def company(db_path, ticker: str, peers: list[dict] | None = None, *, rating_only: bool = False) -> dict | None:
    """Every lens for one company. None for an unknown ticker."""
    book = B.Book(db_path, ticker)
    if book.verdict is None:
        return None
    if not book.ok:
        return {"ok": False, "ticker": book.verdict["ticker"], "reason": book.reason,
                "tier": reliability.grade(book.verdict["ticker"])}
    if _on_its_balance_sheet(book):
        return no_programme(book)
    lenses = [{"lens": "sum of the parts, discount rate ±1 point", "key": "sotp_wacc",
               **discount_range(book)}]
    measured = GA.measure()
    fades = fade_range(book, measured) if measured["bands"] and any(
        "median" in b for b in measured["bands"]) else None
    if fades:
        lenses.append(fades)
    split = revenue_split(book)
    if split["ok"] and split["matched_equity"] is not None:
        lenses.append({"lens": f"sum of the parts, revenue matched to FY{split['year']} guidance",
                       "key": "sotp_guidance", "low": split["matched_low"],
                       "mid": split["matched_equity"], "high": split["matched_high"],
                       "basis": split["basis"]})
    currency = translation_range(book)
    if currency:
        lenses.append(currency)
    borrowed = borrowed_range(book)
    if borrowed:
        lenses.append(borrowed)
    # rating() uses MODEL_LENSES only. A company card needs no peer book.
    if not rating_only:
        peers = cached_universe(db_path) if peers is None else peers
        corrected = sourced_corrections(book)
        if corrected:
            lenses.append(corrected)
        record = launch_record_range(book)
        if record:
            lenses.append(record)
        harder = research_variants(book)
        if harder:
            lenses.append(harder)
        lenses += comps(book, peers)
        for extra in (agreed_bid(book), takeover(book), price_targets(book), trading_range(book)):
            if extra:
                lenses.append(extra)
    sotp = book.sotp or {}
    prov = sotp.get("provenance")
    # Where the value rests on the street's own figures, the street's targets are kept
    # (the call log records them) and marked as no comparison: the book would partly be
    # their number (roadmap R5, audit W3-02).
    gate = provenance.words(prov) if prov else None
    if gate:
        for lens in lenses:
            if lens.get("key") == "targets":
                lens["comparison"] = False
                lens["not_comparison"] = f"Not a comparison: {gate}."
    # The value is labelled with its audit tier wherever it is shown, and the call is the
    # one the tier and the value's provenance allow (reliability.py, roadmaps R11a and R5).
    # No figure here moves. A company under an agreed cash bid is carried at the bid and
    # not rated: its price is the bid less the chance it fails, and every lens but the bid
    # is of the value left if it does.
    alone = sotp.get("stand_alone_per_share")
    call = (rating(book.equity, book.close, sotp.get("cost_of_equity"), sotp.get("dps"),
                   lenses) if alone is None else
            {"ok": False, "reason": "not rated: it has agreed to be bought for "
                                    f"{book.headline:,.2f} a share in cash, and is carried "
                                    "at that until the deal closes"})
    return {"ok": True, "ticker": book.ticker, "name": book.name, "close": book.close,
            "price_date": sotp.get("price_date"), "equity_per_share": book.headline,
            "stand_alone_per_share": alone,
            "revenue_split": split, "lenses": lenses,
            "tier": reliability.grade(book.ticker),
            "provenance": provenance_view(book),
            "rating": reliability.shown(call, book.ticker, provenance=prov)}
