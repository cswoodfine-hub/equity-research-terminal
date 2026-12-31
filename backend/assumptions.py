"""Loading, saving and seeding the assumption layer the forecast engine computes from.

The engine (``forecast.py``) is pure; this module is everything around it: reading an
asset's assumption rows into the nested dict the engine takes, upserting edits, the
curated seed CSV that carries the CASGEVY workbook's numbers with their own stated
sources, the phase and erosion default files, and the xlsx export an analyst can vet in
Excel. The bargain throughout is the one the roadmap fixed: the analyst owns every
number and every number carries its source; the terminal computes and never invents.
"""

from __future__ import annotations

import csv
import json
import pathlib
import re

import assumption_log
import company_lines
import db
import dev_costs as dev_costs_module
import dose_route
import epidemiology
import evidence
import forecast
import pool_crowding
import pos_granular
import product_areas
import regional_loe

DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"
SEED_DIR = DATA_DIR / "assumptions"
POS_DEFAULTS = DATA_DIR / "pos_defaults.csv"
POS_BY_AREA = DATA_DIR / "pos_by_area.csv"
LAUNCH_RAMP = DATA_DIR / "launch_ramp.csv"
EROSION_DEFAULTS = DATA_DIR / "erosion_defaults.csv"
CURVE_DEFAULTS = DATA_DIR / "curve_defaults.csv"
LOE_DEFAULTS = DATA_DIR / "loe_defaults.csv"
COPY_ENTRY = DATA_DIR / "copy_entry.csv"
HELD_LINES = DATA_DIR / "held_lines.csv"
GENERIC_ENTRY = DATA_DIR / "generic_entry.csv"
READOUT_SLIPS = DATA_DIR / "readout_slips.csv"

# The last completed fiscal year the book is valued from. Every rNPV is discounted to
# 31 December of this year and carried from there to the price date
# (forecast_view._valuation_anchor), and the seeds' forecasts open the year after it.
#
# Pinned, not read from the calendar. The year used to be the latest full year of revenue
# on file before the current calendar year, so on 1 January it moved by itself: Arrowhead
# files its September year in November, so FY2026 was already on file, the anchor jumped
# to 2026-12-31 with no new data, and every forecast opening in 2026 was discounted from
# minus a half. Measured on the 2026-12-18 book, that would have moved 67 companies and
# 18 by more than 5% overnight (Sarepta -11.9%, Pfizer -9.3%, Bristol -8.0%, AstraZeneca
# -5.0%).
#
# Roll it forward on purpose, in the same change that re-bases the seeds (each
# forecast_start_year to the year after, each base to the new full year's revenue), once
# the new year's annual reports are in the book. Moving it alone revalues every company.
ANCHOR_YEAR = 2025


def valuation_year(conn) -> int | None:
    """The year every valuation stands in: the latest full fiscal year of revenue on file,
    up to ``ANCHOR_YEAR``.

    The latest COMPLETED year, which is not the same as the latest one any filer has
    tagged: a company on a broken fiscal year has already reported the year still running,
    and taking that made the current year the anchor, which gave the first forecast year a
    period of minus a half and discounted it backwards (Casgevy gained 10% of its value
    from the sign). None where no full year at or before it is on file."""
    row = conn.execute(
        "SELECT MAX(fiscal_year) y FROM financials WHERE metric = 'Revenues'"
        "  AND period_type = 'FY' AND fiscal_year <= ?", (ANCHOR_YEAR,)).fetchone()
    return int(row[0]) if row and row[0] else None


# What the empty state asks for, per mode. Everything else refines rather than gates.
TEMPLATE = {
    "one_time": (
        ("therapy_mode", "one_time", "text"),
        ("net_price_per_patient", "net price per patient, mm USD", "value"),
        ("net_price_decline_pct", "annual fall in that net price, before any loss of "
                                  "exclusivity, which is applied separately. Omit to "
                                  "hold the price flat", "value"),
        ("cogs_per_patient", "cost of goods per patient, mm USD", "value"),
        ("sga_pct", "SG&A as a share of revenue", "value"),
        ("rd_pct", "R&D as a share of revenue", "value"),
        ("other_costs_pct", "everything between the filed expense lines and the cash the company reports: amortisation of acquired intangibles, restructuring, the rest. Zero where they already reconcile", "value"),
        ("tax_rate", "effective tax rate", "value"),
        ("wacc", "discount rate, or supply risk_free/erp/beta/cost_of_debt/debt_weight",
         "value"),
        ("forecast_start_year", "first DCF year", "value"),
        ("forecast_years", "DCF horizon, default 10", "value"),
        ("new_patients", "per indication, one row per year; or supply the pool inputs "
         "prevalence/eligible_pct/incidence/penetration_peak_pct/ramp_midpoint_year/"
         "ramp_steepness", "series"),
        ("pos_success", "PoS if the next catalyst reads out well; with pos_failure, "
         "prices the catalyst's value swing", "value"),
        ("pos_failure", "PoS if it reads out badly", "value"),
    ),
    "marketed": (
        ("therapy_mode", "marketed", "text"),
        ("base_revenue", "last reported full year of product revenue, mm", "value"),
        ("revenue_growth_pct", "near-term annual growth, before LOE erosion", "value"),
        ("terminal_growth_pct", "long-run growth the near-term rate fades to; omit to "
                                "hold the rate flat", "value"),
        ("growth_fade_years", "years over which growth fades to the long-run rate, "
                              "default 5", "value"),
        ("revenue_ceiling_musd", "the most this product can earn in a year, mm; a "
                                 "bounded market a growth rate would otherwise grow "
                                 "through. Optional", "value"),
        ("price_basis", "per_beneficiary (spend over the patients treated in a year; the "
                        "default) or labelled_year (a full year at the label's dose, so the "
                        "stopping rate is read as a hazard, forecast.billed_stopping)", "text"),
        ("revenue_ceiling_scope", "what the ceiling covers: franchise (a published peak "
                                  "of the whole product, expansions included; the "
                                  "default) or approved (sized on the approved business "
                                  "only, so indication layers sit on top of it)", "text"),
        ("cogs_pct", "cost of goods as a share of revenue", "value"),
        ("sga_pct", "SG&A as a share of revenue", "value"),
        ("rd_pct", "R&D as a share of revenue", "value"),
        ("other_costs_pct", "everything between the filed expense lines and the cash the company reports: amortisation of acquired intangibles, restructuring, the rest. Zero where they already reconcile", "value"),
        ("tax_rate", "effective tax rate", "value"),
        ("wacc", "discount rate or CAPM components", "value"),
        ("forecast_start_year", "first DCF year", "value"),
    ),
    "franchise": (
        ("therapy_mode", "franchise", "text"),
        ("franchise_revenue", "the pool this product takes a share of, last reported "
                              "full year, mm", "value"),
        ("franchise_growth_pct", "annual growth of the pool, not of this product",
         "value"),
        ("share_now", "this product's share of the pool in the base year", "value"),
        ("share_plateau", "the share it settles at; the judgement", "value"),
        ("share_ramp_pct", "rate the gap to the plateau closes each year. Every member "
                           "of one franchise must use the same one, which is what keeps "
                           "their shares summing to one", "value"),
        ("terminal_growth_pct", "long-run growth of the pool the near-term rate fades "
                                "to", "value"),
        ("growth_fade_years", "years over which the pool's growth fades, default 5",
         "value"),
        ("cogs_pct", "cost of goods as a share of revenue", "value"),
        ("sga_pct", "SG&A as a share of revenue", "value"),
        ("rd_pct", "R&D as a share of revenue", "value"),
        ("other_costs_pct", "everything between the filed expense lines and the cash the company reports: amortisation of acquired intangibles, restructuring, the rest. Zero where they already reconcile", "value"),
        ("tax_rate", "effective tax rate", "value"),
        ("wacc", "discount rate or CAPM components", "value"),
        ("forecast_start_year", "first DCF year", "value"),
    ),
    "chronic": (
        ("therapy_mode", "chronic", "text"),
        ("net_price_per_patient", "annual net price per patient", "value"),
        ("net_price_decline_pct", "annual fall in that net price, before any loss of "
                                  "exclusivity, which is applied separately. Omit to "
                                  "hold the price flat", "value"),
        ("cogs_pct", "cost of goods as a share of revenue", "value"),
        ("sga_pct", "SG&A as a share of revenue", "value"),
        ("rd_pct", "R&D as a share of revenue", "value"),
        ("other_costs_pct", "everything between the filed expense lines and the cash the company reports: amortisation of acquired intangibles, restructuring, the rest. Zero where they already reconcile", "value"),
        ("tax_rate", "effective tax rate", "value"),
        ("wacc", "discount rate or CAPM components", "value"),
        ("discontinuation_pct", "share of the treated stock that stops each year; "
                                "chronic revenue is the stock on therapy, not new starts",
         "value"),
        ("opening_treated_patients", "patients already on therapy before the first "
                                     "forecast year; omit for a launch", "value"),
        ("forecast_start_year", "first DCF year", "value"),
        ("new_patients", "patients STARTING per year, per indication; the stock on therapy is derived from these and discontinuation_pct", "series"),
    ),
}


def _defaults(path, key_field):
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as handle:
        rows = [line for line in handle if not line.lstrip().startswith("#")]
    out = {}
    for row in csv.DictReader(rows):
        entry = dict(row)
        for field in ("pos", "year1_pct", "decay_pct", "late_decay_pct",
                      "late_from_year", "tail_decay_pct"):
            # An empty cell is an absent figure, not a zero and not a string: a modality
            # with no late decay rate has to reach the engine as None.
            entry[field] = (float(entry[field])
                            if entry.get(field) not in (None, "") else None)
        # How many launches an erosion row was fitted to, where it was fitted at all.
        if "sample_n" in entry:
            entry["sample_n"] = (int(entry["sample_n"])
                                 if entry["sample_n"] not in (None, "") else None)
        out[row[key_field]] = entry
    return out


def pos_defaults() -> dict:
    """The curated phase ramp, keyed by phase, each row carrying its source."""
    return _defaults(POS_DEFAULTS, "phase")


def _approval_year(conn, asset_id: int):
    import approval_dates
    date, _route = approval_dates.first_approval(conn, asset_id)
    try:
        return int(str(date)[:4]) if date else None
    except ValueError:
        return None


def pos_by_area(path=None) -> dict:
    """{(area, phase): {pos, sample_size, note}} from the published study, so a phase 3
    oncology asset takes oncology's likelihood of approval rather than the book's."""
    source = pathlib.Path(path) if path else POS_BY_AREA
    out: dict = {}
    if not source.exists():
        return out
    with source.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(line for line in handle
                                  if not line.lstrip().startswith("#")):
            area, phase = (row.get("area") or "").strip(), (row.get("phase") or "").strip()
            try:
                value = float(row["pos"])
            except (TypeError, ValueError, KeyError):
                continue
            if area and phase:
                out[(area, phase)] = {"pos": value,
                                      "sample_size": (row.get("sample_size") or "").strip(),
                                      "note": (row.get("note") or "").strip()}
    return out


def launch_ramp(path=None) -> dict:
    """{curve: [(share of the climb, share of peak)], products, years_to_peak}: the
    average launch's path to its peak, measured from the launches that have made it."""
    source = pathlib.Path(path) if path else LAUNCH_RAMP
    if not source.exists():
        return {}
    curve, products = [], 0
    with source.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(line for line in handle
                                  if not line.lstrip().startswith("#")):
            try:
                curve.append((float(row["share_of_climb"]), float(row["share_of_peak"])))
                products = max(products, int(row.get("products") or 0))
            except (TypeError, ValueError, KeyError):
                continue
    # The median years from launch to peak across the same launches, which the file's
    # header states and an asset overrides with years_to_peak where its forecast names one.
    return {"curve": sorted(curve), "products": products, "years_to_peak": 9}


_CURATED_MODALITIES: dict = {}


def _modality(asset, ticker=None) -> str | None:
    """The asset's own modality, then the curated file, then the INN stem.

    Three sources in falling order of authority, and each is a fill rather than a
    correction: the register's own value always wins, because a fetcher read it off a
    label or an application; data/asset_modalities.csv answers the 241 the stem cannot
    reach, each row citing the filing that settles it; the stem answers the 92 whose INN
    carries one. The column decides which statutory term data/loe_defaults.csv hands a
    product with no patent on file, and the default where nothing is known is the
    biologic floor of twelve years, so a small molecule left unknown loses the two years
    35 U.S.C. 156(c)(3) allows it.
    """
    if asset is None:
        return None
    stated = (asset["modality"] or "").strip()
    if stated:
        return stated
    import modality_costs
    global _CURATED_MODALITIES
    if not _CURATED_MODALITIES:
        _CURATED_MODALITIES = modality_costs.curated_modalities() or {"": ""}
    names = [asset[k] for k in ("brand_name", "generic_name")
             if k in asset.keys() and asset[k]]
    if ticker:
        for name in names:
            found = _CURATED_MODALITIES.get((ticker.upper(), name.strip().lower()))
            if found:
                return found
    for name in names:
        found, _why = modality_costs.infer_modality(name)
        if found:
            return found
    return None


def loe_defaults() -> dict:
    """{modality: {years_from_launch, source, note}}, the exclusivity a product that has
    not launched yet is given from its launch year, where nothing on file sets one."""
    out = _defaults(LOE_DEFAULTS, "modality")
    for entry in out.values():
        if entry.get("years_from_launch") not in (None, ""):
            entry["years_from_launch"] = int(float(entry["years_from_launch"]))
    return out


def curve_defaults() -> dict:
    """{therapy_mode: {penetration_peak_pct, ramp_midpoint_year, source, note}}, the
    placeholder uptake curve for an indication that has every other pool input."""
    return _defaults(CURVE_DEFAULTS, "therapy_mode")


def erosion_defaults() -> dict:
    """The curated erosion shapes, keyed by modality, each row carrying its source."""
    return _defaults(EROSION_DEFAULTS, "modality")


def copy_entry() -> dict:
    """{modality: {first_year, from_peak_musd, full_peak_musd, hazard, until_years, ...}}:
    when a copy comes to a biologic dated by its 12-year floor, or past its date with
    nothing selling against it, where the book has measured it (data/copy_entry.csv). The
    chance a year rises with the product's size from nil to ``hazard``."""
    out = _defaults(COPY_ENTRY, "modality")
    for entry in out.values():
        for key, cast in (("first_year", int), ("from_peak_musd", float),
                          ("full_peak_musd", float), ("hazard", float),
                          ("pooled_hazard", float), ("until_years", int)):
            if entry.get(key) not in (None, ""):
                entry[key] = cast(float(entry[key]))
    return out


_CURATED_SOURCES: dict = {}


def modality_costs_sources() -> dict:
    """The curated modality file's sources, read once (modality_costs.curated_sources)."""
    global _CURATED_SOURCES
    if not _CURATED_SOURCES:
        import modality_costs
        _CURATED_SOURCES = modality_costs.curated_sources() or {("", ""): ""}
    return _CURATED_SOURCES


def _usd_per_unit(conn, asset) -> float | None:
    """Dollars per unit of the currency an asset's figures are in: its owner's reporting
    currency (Novo's in kroner, Roche's in francs), at the book's latest stored ECB
    reference rate (fx.latest_usd_rates). One for a dollar filer, and None where no rate
    is stored for the currency: never a guess. The engine reads it only to put a
    product's size against a threshold measured in dollars (forecast._peak)."""
    if asset is None or asset["owner_company_id"] is None:
        return 1.0
    company = conn.execute("SELECT reporting_currency FROM companies WHERE id = ?",
                           (asset["owner_company_id"],)).fetchone()
    currency = ((company["reporting_currency"] if company is not None else None)
                or "USD").strip().upper()
    if currency == "USD":
        return 1.0
    import fx
    path = conn.execute("PRAGMA database_list").fetchone()["file"] or None
    return fx.latest_usd_rates(path).get(currency)


def generic_entry() -> dict | None:
    """{"share": {years since approval: share of first generics that year}, "source"}:
    when a generic comes to a small molecule with no exclusivity on file
    (data/generic_entry.csv). None where the file is absent."""
    if not GENERIC_ENTRY.exists():
        return None
    with GENERIC_ENTRY.open(newline="", encoding="utf-8") as handle:
        rows = [line for line in handle if not line.lstrip().startswith("#")]
    share, source = {}, None
    for row in csv.DictReader(rows):
        if row.get("year_since_approval") in (None, "") or row.get("share") in (None, ""):
            continue
        share[int(row["year_since_approval"])] = float(row["share"])
        source = source or row.get("source")
    return {"share": share, "source": source} if share else None


def readout_slips() -> dict:
    """{registry phase: the chance a year a study's primary completion moves a year or
    more}, measured on the book's own registry record (data/readout_slips.csv,
    tools/readout_slips.py; R7). Empty where the file is absent."""
    if not READOUT_SLIPS.exists():
        return {}
    with READOUT_SLIPS.open(newline="", encoding="utf-8") as handle:
        rows = [line for line in handle if not line.lstrip().startswith("#")]
    return {row["phase"]: float(row["rate_per_year"]) for row in csv.DictReader(rows)
            if row.get("phase") and row.get("rate_per_year") not in (None, "")}


# The catalyst types that are a regulator's decision on an application, and the words
# that make a 'regulatory decision' row a decision to file (approval_tree, asset_rules).
_DECISIONS = ("PDUFA", "regulatory decision")
_FILING_WORDS = re.compile(r"\bfiling\b|\baccept", re.I)


def _decided(conn, asset_id: int) -> dict | None:
    """{"outcome", "day"}: the newest standing decision on an application for the drug,
    met (approved) or missed (a complete response letter), else None (R7). A decision to
    file is not one."""
    try:
        rows = conn.execute(
            """SELECT catalyst_type, title, status, COALESCE(guided_date, expected_date) AS due
                 FROM catalysts WHERE asset_id = ? AND status IN ('met', 'missed')
                  AND catalyst_type IN (?, ?)
                ORDER BY COALESCE(updated_at, expected_date) DESC""",
            (asset_id, *_DECISIONS)).fetchall()
    except Exception:                                      # noqa: BLE001
        return None
    for r in rows:
        if r["catalyst_type"] == "regulatory decision" and _FILING_WORDS.search(r["title"] or ""):
            continue
        return {"outcome": r["status"], "day": r["due"]}
    return None


def _due_day(text) -> str | None:
    """A due date as a day: a month-only date is its month's last day, a year 31 December."""
    import datetime as _dt
    text = str(text or "")
    if len(text) == 7:
        year, month = int(text[:4]), int(text[5:7])
        return (_dt.date(year + (month == 12), month % 12 + 1, 1)
                - _dt.timedelta(days=1)).isoformat()
    if len(text) == 4:
        return f"{text}-12-31"
    return text[:10] or None


# A launch that waits on a decision starts within two calendar years of it: a letter puts
# approval off 1.28 years (approval_tree). A decision due before that is on another use.
# Regeneron's odronextamab: the FDA decides on relapsed lymphoma in February 2027, and the
# forecast is first-line lymphoma from 2030, on trials that read out in 2028.
OTHER_USE_YEARS = 2


def _readout_due(conn, asset_id: int, as_of: str | None, first_year=None) -> str | None:
    """The day of the drug's next Phase 2 or later readout, where its launch waits on one:
    none where a decision on an application is pending (the launch waits on that, unless it
    is due more than ``OTHER_USE_YEARS`` before ``first_year``, the forecast's first), and
    none past (R7's readout slip, forecast.readout_slip)."""
    try:
        for r in conn.execute(
                """SELECT expected_date FROM catalysts WHERE asset_id = ? AND catalyst_type IN (?, ?)
                     AND COALESCE(status, 'pending') = 'pending'""", (asset_id, *_DECISIONS)):
            due = str(r["expected_date"] or "")[:4]
            if not (first_year and due.isdigit() and int(due) < int(first_year) - OTHER_USE_YEARS):
                return None
        rows = conn.execute(
            """SELECT COALESCE(c.guided_date, c.expected_date) AS due, c.title, t.phase
                 FROM catalysts c LEFT JOIN trials t
                   ON t.nct_id = COALESCE(c.nct_id, substr(c.source_url, 34))
                WHERE (c.asset_id = ? OR t.asset_id = ?) AND c.catalyst_type = 'data readout'
                  AND COALESCE(c.status, 'pending') = 'pending'""",
            (asset_id, asset_id)).fetchall()
    except Exception:                                      # noqa: BLE001
        return None
    days = []
    for r in rows:
        phase = r["phase"] or ""
        title = r["title"] or ""
        late = any(tag in phase for tag in ("Phase 2", "Phase 3", "PHASE2", "PHASE3")) or \
            title.startswith(("Phase 2", "Phase 3"))
        day = _due_day(r["due"])
        if late and day and (as_of is None or day >= as_of):
            days.append(day)
    return min(days) if days else None


def book_as_of(conn) -> str | None:
    """The book's own date: the day its newest refresh began. A value that depends on
    time to an event reads it from here, never from the clock, so it moves only when the
    book does."""
    try:
        got = conn.execute("SELECT MAX(substr(started_at, 1, 10)) FROM refresh_runs").fetchone()
    except Exception:                                      # noqa: BLE001
        got = None
    return got[0] if got and got[0] else None


def held_decline() -> float | None:
    """The rate a held line past its loss of exclusivity falls at in the long run
    (data/held_lines.csv), or None where the file is absent."""
    if not HELD_LINES.exists():
        return None
    with HELD_LINES.open(newline="", encoding="utf-8") as handle:
        rows = [line for line in handle if not line.lstrip().startswith("#")]
    for row in csv.DictReader(rows):
        if row.get("decline_pct") not in (None, ""):
            return float(row["decline_pct"])
    return None


def _own_names(conn, asset_id) -> list:
    """The asset's other names on file (asset_aliases): a development name or code, the
    INN where the register carries a brand alone. A regimen or a combination ("X plus
    Y") names another product as well, so it is left out."""
    import re
    return [row[0] for row in conn.execute(
                "SELECT internal_code FROM asset_aliases WHERE asset_id = ?", (asset_id,))
            if row[0] and not re.search(r"\bplus\b|\+|/|\band\b|\bwith\b", row[0],
                                        re.IGNORECASE)]


def _copied_as(asset, modality=None, ticker=None, aliases=()) -> str | None:
    """How a biologic is copied, read from its names and, where its modality was curated,
    the filing that settles it: "vaccine", "cell or gene therapy", or "protein" (an
    antibody, enzyme, hormone or other protein a biosimilar copies). No biosimilar of a
    vaccine or of a cell or gene therapy has reached the US market; their 12-year floor
    stands for obsolescence, not a copy (data/copy_entry.csv). ``modality`` is the one the
    engine reads (``_modality``), which fills the register's gaps; reading the register's
    own alone took Pfizer's TicoVac, a biologic by the curated file only, for a protein,
    and the label quoted there is all that says Gardasil and Prevnar are vaccines. A
    vaccine is read from the label as well as the names; a cell or gene therapy from its
    names alone, whose stems say so, the other names on file among them (Iovance's
    Amtagvi carries no INN on the register, and lifileucel is its development name). None
    for anything not a biologic."""
    if asset is None or (modality or asset["modality"] or "") != "biologic":
        return None
    names = [asset[k] or "" for k in ("generic_name", "brand_name") if k in asset.keys()]
    name = " ".join(names + list(aliases)).lower()
    label = name
    if ticker:
        curated = modality_costs_sources()
        label += " " + " ".join(curated.get((ticker.upper(), n.strip().lower()), "")
                                for n in names if n).lower()
    if "vaccin" in label or "toxoid" in label:
        return "vaccine"
    words = name.replace("-", " ").split()
    if any(w.endswith(("leucel", "temcel", "parvovec", "vec", "gene")) for w in words) \
            or "cell therapy" in name:
        return "cell or gene therapy"
    return "protein"


# --- reading an asset's assumptions -----------------------------------------

def rows(conn, asset_id: int, scenario: str = "base") -> list[dict]:
    """Every assumption row for one asset and scenario, for the editor."""
    return [dict(r) for r in conn.execute(
        """SELECT a.id, a.asset_id, a.indication_id, i.name AS indication,
                  a.region, a.scenario, a.key, a.year, a.value, a.text_value,
                  a.unit, a.source, a.note, a.as_of, a.updated_at, a.evidence,
                  a.evidence_reviewed
             FROM assumptions a LEFT JOIN indications i ON i.id = a.indication_id
            WHERE a.asset_id = ? AND a.scenario = ?
            ORDER BY a.indication_id IS NOT NULL, i.name, a.key, a.year""",
        (asset_id, scenario))]


# The legs whose vintage a reader needs, because they are no longer the same age: two
# are the market's on the day they were fetched and one is a monthly published estimate.
DATED_KEYS = ("risk_free", "cost_of_debt", "erp")
_ISO = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")


def dated(source: str | None) -> str | None:
    """The day a source says it was struck, from the first ISO date it carries.

    Read out of the source text rather than a column, because the seed CSVs have no
    date column and a value rebuilt from seed must carry the same vintage as one
    restated in place. It also means the date and the citation cannot drift apart:
    there is one string to edit.
    """
    found = _ISO.search(source or "")
    return found.group(1) if found else None


# Which stored CAPM leg each fetched series stands in for. The premium is absent on
# purpose: it is a published estimate refreshed monthly, not a rate anyone quotes, so
# it stays a stored row and is never overridden from a market series.
LIVE_RATES = {"risk_free": "DGS10", "cost_of_debt": "BAMLC0A3CAEY"}


def live_rates(conn, scalars: dict) -> dict:
    """The scalars with the fetched rates in place of the seeded ones, dated.

    Every discount rate in the book was built on a risk-free rate read by hand on one
    day and written into 382 rows. It aged: the ten-year was 4.66% when the book was
    built and 5.01% seven weeks later, and nobody refreshed it. The series has been
    fetched daily the whole time.

    The seed stays the fallback rather than the source, so an empty ``market_rates``
    still values the book, which is what every test database does. A leg the product
    does not carry is not given one: a missing row is a gap in the model and filling it
    from a market series would hide that.

    Each replaced leg leaves its vintage behind under ``<key>_as_of`` and ``<key>_series``
    so the WACC can say which day it read rather than which day it was written.
    """
    from fetchers import rates_fred

    newest = rates_fred.latest(None, conn=conn)
    if not newest:
        return scalars
    out = scalars
    for key, series in LIVE_RATES.items():
        found = newest.get(series)
        if not found or found.get("value") is None or out.get(key) is None:
            continue
        if out is scalars:
            out = dict(scalars)
        out[key] = found["value"]
        out[f"{key}_as_of"] = found["as_of"]
        out[f"{key}_series"] = series
    return out


_TRAILING = re.compile(r"trailing four quarters as filed, Q([1-4]) (\d{4}) to Q([1-4]) (\d{4})")
_QUARTER_END = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}


def base_period_end(conn, asset_id: int, year_end: str) -> str:
    """The last day of the revenue the product is grown from.

    The year end by default. A base the quarterly re-base wrote ("trailing four quarters
    as filed, Q4 2025 to Q3 2026") ends with its last quarter, and an approval inside it
    is in the base: cut at the year end, Sotyktu's psoriatic arthritis (2026-03-06) would
    have been a layer on top of the sales the base already holds (2026-12-10)."""
    row = conn.execute(
        "SELECT source FROM assumptions WHERE asset_id = ? AND key = 'base_revenue'"
        "  AND indication_id IS NULL AND COALESCE(scenario, 'base') = 'base'"
        " ORDER BY id DESC LIMIT 1", (asset_id,)).fetchone()
    found = _TRAILING.search((row[0] if row else "") or "")
    if not found:
        return year_end
    return f"{found.group(4)}-{_QUARTER_END[int(found.group(3))]}"


# A growth rate struck on the first forecast year's own filed periods, read from the row's
# own words as the base's period is (``base_period_end``), so the citation and what the
# engine makes of it cannot drift apart. Never a rate somebody solved, held or judged.
_NOT_A_MEASURE = re.compile(r"^\W*(?:solved, not observed|held at|judgement\b|derived from)",
                            re.I)
_COMPARED = re.compile(r"\bagainst\b|\ba year (?:earlier|before)\b", re.I)
_ORDINAL_QUARTER = {"first": 1, "second": 2, "third": 3, "fourth": 4}


def _periods_named(text: str, year: int) -> list:
    """[(kind, where it ends in the text)] for each part-year of ``year`` the text names:
    "9M" the nine months, "H1" the first half, "Q1" to "Q4" a quarter."""
    y, out = str(year), []
    for kind, pattern in (
            ("9M", rf"\b(?:first )?nine months (?:of |to September |ended September 30, )?{y}\b"),
            ("9M", rf"\bnine months to {y}-09-30\b"),
            ("9M", rf"\b9M {y}\b"),
            ("H1", rf"\bfirst half of {y}\b"),
            ("H1", rf"\bH1 {y}\b"),
            ("H1", rf"\bsix months (?:of |to June |ended June 30, )?{y}\b")):
        out += [(kind, m.end()) for m in re.finditer(pattern, text, re.I)]
    out += [(f"Q{m.group(1)}", m.end()) for m in re.finditer(rf"\bQ([1-4]) {y}\b", text)]
    out += [(f"Q{_ORDINAL_QUARTER[m.group(1).lower()]}", m.end()) for m in re.finditer(
        rf"\b(first|second|third|fourth) quarter of {y}\b", text, re.I)]
    return out


def growth_period_end(source: str | None, first_year) -> str | None:
    """The last day of the newest part of ``first_year`` a growth rate was struck on, where
    its source sets that part of the year against the same part a year before; else None.

    Half the marketed book's growth rows were re-struck in November 2026 on the nine
    months of 2026: "$7,114mm in the nine months of 2026 against $5,941mm in the nine
    months of 2025", or "the 2026 the filed quarters imply against the FY2025 reported
    22,966mm: the nine months of 2026 as reported ...". Such a rate is the first forecast
    year over the year before it, measured on what that year has filed. The engine has to
    know, because the year it implies is last year's filed revenue grown once by it,
    whatever the base has been re-dated to since, and because that year already carries
    what happened in it (``forecast.growth_own_year``; audit FC-4, FC-3).

    Read conservatively: a period of the year counts only where the text sets it against
    the same period of the year before (named, or "a year earlier"), or follows it with
    "against", or the row is the implied-year form. A document's title ("Q3 2026 results")
    is not a comparison. A rate somebody solved to a peak, held at a run rate or judged is
    not a measure, and a guided rate names no period. None is the reading before this
    existed, so a row this cannot read loses nothing."""
    text = str(source or "")
    if not text or first_year is None or _NOT_A_MEASURE.search(text):
        return None
    year = int(first_year)
    implied = re.search(
        rf"\bthe {year} the filed quarters imply against the FY{year - 1} reported\b", text)
    before = {kind for kind, _ in _periods_named(text, year - 1)}
    ends = []
    for kind, at in _periods_named(text, year):
        twin = kind in before or re.match(rf"\s+and {year - 1}\b", text[at:at + 12])
        ahead = text[at:at + 160]
        stop = re.search(r"\.\s+[A-Z]", ahead)
        ahead = ahead[:stop.start()] if stop else ahead
        if implied or twin or _COMPARED.search(ahead):
            ends.append({"9M": "09-30", "H1": "06-30"}.get(kind)
                        or _QUARTER_END[int(kind[1])])
    return f"{year}-{max(ends)}" if ends else None


def load(conn, asset_id: int, scenario: str = "base") -> dict:
    """The engine's input dict for one asset: scalars, indications, LOE, actuals, phase.

    Scenario rows fall back to base where the scenario does not restate them, which is
    how a bear case can change three numbers without copying forty.
    """
    merged: dict = {}
    for row in rows(conn, asset_id, "base") + (
            rows(conn, asset_id, scenario) if scenario != "base" else []):
        key = (row["indication_id"], row["region"], row["key"], row["year"])
        merged[key] = row

    scalars: dict = {}
    indications: dict = {}
    for (indication_id, _region, key, year), row in merged.items():
        value = row["value"] if row["value"] is not None else row["text_value"]
        if indication_id is None:
            if year is None:
                scalars[key] = value
            continue
        entry = indications.setdefault(
            indication_id, {"name": row["indication"], "indication_id": indication_id,
                            "scalars": {}, "series": {}})
        if year is None:
            entry["scalars"][key] = value
        else:
            entry["series"].setdefault(key, {})[int(year)] = value

    asset = conn.execute(
        "SELECT a.modality, a.brand_name, a.generic_name, a.owner_company_id,"
        "       a.is_marketed, c.ticker, c.reporting_currency"
        "  FROM assets a LEFT JOIN companies c ON c.id = a.owner_company_id"
        " WHERE a.id = ?", (asset_id,)).fetchone()

    # Whether the label already covers each indication. The engine is pure and cannot
    # ask, so the answer travels with the input: marketed mode adds a layer for an
    # indication the product does not yet sell, and must not add one for the business
    # already inside the revenue it is grown from.
    import approved_indications
    import layer_launch
    try:
        already = approved_indications.indication_ids(conn, asset_id)
    except Exception:                                      # noqa: BLE001
        already = set()
    for entry in indications.values():
        entry["approved"] = entry["indication_id"] in already
    # The valuation rule, not the profile's: orphan exclusivity holds one indication and
    # not the molecule, so it is left out here as it is in the cliff. Kesimpta carried a
    # 2023 orphan date into the engine and was eroded from year one while growing 30%.
    # A product costs what its kind of product costs to make, not what the company's
    # whole book averages. The factor is normalised on the company's own mix, so the
    # blended ratio in the anchor year is unchanged and only its split moves
    # (modality_costs).
    # The vintage each dated leg was struck on, from its own row. live_rates replaces
    # the two it fetches and their dates with it; whatever it does not reach keeps the
    # date the analyst wrote down.
    for (indication_id, _region, key, year), row in merged.items():
        if indication_id is None and year is None and key in DATED_KEYS:
            when = dated(row["source"])
            if when:
                scalars[f"{key}_as_of"] = when

    scalars = live_rates(conn, scalars)
    # The issuer's own cost of debt where it pays more than single-A on what it owes, and
    # the share of the product's revenue sold in another currency, each at the rate that
    # currency's forward rates make of the dollar rate (roadmap R9; cost_of_debt.py,
    # currency_rates.py). Read once here, so a trial that rebuilds the product keeps them.
    regions = regional_loe.for_asset(conn, asset_id) if asset else []
    # Every reported figure, and every price typed from dollars, at the exchange rates the
    # value is read in dollars at (exchange_basis, 2026-12-28): the base over the months it
    # covers, growth with the rates between its two periods taken out, prices and peaks
    # from the rate they were typed at, and each region's share as those rates leave it.
    exchange = sold_where = None
    if asset is not None:
        import exchange_basis
        sold_where, said = exchange_basis.mix_of(
            regions, asset["ticker"], (asset["brand_name"], asset["generic_name"]))
        exchange = exchange_basis.restate(
            conn, reported=asset["reporting_currency"], scalars=scalars,
            words={(row["indication_id"], key): (row["source"], row["note"])
                   for (_ind, _region, key, year), row in merged.items() if year is None},
            mix=sold_where, said=said, indications=list(indications.values()),
            regions=regions)
        import cost_of_debt
        import currency_rates
        scalars = cost_of_debt.issuer(conn, asset["owner_company_id"], scalars)
        sold_in = currency_rates.legs(conn, regions)
        if sold_in:
            scalars["currency_legs"] = sold_in

    import modality_costs
    if asset and scalars.get("cogs_pct") is not None:
        moved, why = modality_costs.for_asset(conn, asset["owner_company_id"],
                                              asset["modality"], scalars["cogs_pct"],
                                              asset["generic_name"])
        if moved is not None:
            scalars["cogs_pct_blended"] = scalars["cogs_pct"]
            scalars["cogs_pct"] = moved
            scalars["cogs_pct_basis"] = why

    # What the product carries in costs and what its company carries above it (roadmap R2
    # and R3, 2026-12-23): no R&D ratio, selling split into a variable share and a fixed
    # amount, and for a comparator stack nothing of the donor's but cost of sales by
    # modality (cost_structure.for_asset).
    import cost_structure
    # Whether the other-costs charge was floored, at nil or at the amortisation inside the
    # cost lines (charge_floor): a floored charge already leaves stock pay as a cost, and
    # any other one, solved on operating cash flow that adds stock pay back, credits it.
    for (indication_id, _region, key, year), row in merged.items():
        if indication_id is None and year is None and key == "other_costs_pct":
            scalars["other_costs_floored"] = bool(
                row["value"] == 0 or "to the amortisation floor" in (row["source"] or ""))
    if asset is not None:
        scalars = cost_structure.for_asset(
            conn, asset["owner_company_id"], asset["ticker"], scalars,
            modality=_modality(asset, asset["ticker"]),
            name=asset["generic_name"] or asset["brand_name"], brand=asset["brand_name"],
            is_marketed=bool(asset["is_marketed"]), anchor_year=valuation_year(conn))

    import loe as loe_module
    found = loe_module.for_assets(conn, [asset_id], exclude_orphan=True).get(asset_id)
    loe = ({"loe": found.get("date"), "basis": found["basis"],
            "observed": bool(found.get("observed")),
            "past": bool(found.get("past")),
            "stated": found.get("stated")} if found else {})
    loe_year = int(loe["loe"][:4]) if loe.get("loe") else None
    actuals = [dict(r) for r in conn.execute(
        "SELECT fiscal_year, period, value FROM asset_revenue"
        " WHERE asset_id = ? ORDER BY fiscal_year, period", (asset_id,))]
    # Actuals are stored in dollars; assumptions and the workbook run in millions.
    for row in actuals:
        row["value"] = row["value"] / 1e6 if row["value"] is not None else None
    # Each at today's rates like the base it is set against, with what was filed beside it.
    if asset is not None:
        exchange_basis.restate_actuals(conn, actuals, sold_where, asset["reporting_currency"])
    phase = conn.execute(
        """SELECT phase FROM asset_indications WHERE asset_id = ?
            ORDER BY CASE phase WHEN 'Phase 4' THEN 6 WHEN 'Phase 3' THEN 5
                     WHEN 'Phase 2/3' THEN 4 WHEN 'Phase 2' THEN 3
                     WHEN 'Phase 1/2' THEN 2 WHEN 'Phase 1' THEN 1 ELSE 0 END DESC
            LIMIT 1""", (asset_id,)).fetchone()

    # The year the valuation stands in, so a forecast that opens later is discounted for
    # the wait rather than treated as though it opened next year (valuation_year: pinned,
    # never the calendar).
    base_year = valuation_year(conn)

    # An indication approved after the base year's end has none of its sales in the
    # base, so it stays a layer until a full year containing the approval is the base
    # (approved_indications.approved_since).
    if base_year:
        try:
            since = approved_indications.approved_since(
                conn, asset_id, base_period_end(conn, asset_id, f"{base_year}-12-31"))
        except Exception:                                  # noqa: BLE001
            since = {}
        for entry in indications.values():
            if entry.get("approved") and entry["indication_id"] in since:
                entry["approved"] = False
                entry["approved_on"] = since[entry["indication_id"]]

    # The label test reads a disease's words and not its stage, age or genotype, so an
    # indication the research built as a layer for a population outside the label read
    # as approved and its layer left the value: Trodelvy's early triple negative breast
    # cancer (the label is metastatic), Datroway's and Inluriyo's early breast cancer,
    # Qulipta's adolescents, Reblozyl's genotype. Where the seed states the share of the
    # pool already in the base and it is below one, the analyst has said the label does
    # not reach the rest, and the overlap takes off the part it does (found 2026-12-10).
    # Not where an approval of that indication is on record: its date decides, above, so
    # that once a year containing it is the base the indication is in the base, whatever
    # the seed said when it was written.
    try:
        recorded = approved_indications.approved_since(conn, asset_id, "0000-00-00")
    except Exception:                                      # noqa: BLE001
        recorded = {}
    # And only a layer the research built, which states its odds as well: an approved
    # indication on a product modelled from patients may state an overlap with no pos
    # (Piqray's breast cancer), and as a layer with no odds it would be risked to nothing.
    for entry in indications.values():
        own = entry.get("scalars") or {}
        overlap = own.get("base_pool_overlap_pct")
        if (entry.get("approved") and overlap is not None and overlap < 1.0
                and (own.get("pos") is not None or own.get("pos_given_lead") is not None)
                and entry["indication_id"] not in recorded):
            entry["approved"] = False
            entry["outside_label"] = True
    # The other direction. An approval the register dates on or before the end of the
    # base is inside the revenue the product is grown from, whether or not the label test
    # can read it: a sub-population such as Keytruda's cystectomy bladder cancer never
    # reads as on the label, so its layer would have stayed on top of the base that took
    # it in and the launch would have been counted twice (2026-12-10).
    if base_year and recorded:
        base_end = base_period_end(conn, asset_id, f"{base_year}-12-31")
        for entry in indications.values():
            day = recorded.get(entry["indication_id"])
            if day and day <= base_end and not entry.get("approved"):
                entry["approved"] = True
                entry["in_base_since"] = day

    # An asset with no pool cannot be built at all, and seventy-nine diseases carrying
    # two or more unmodelled late-stage assets had no prevalence anywhere in the book.
    # The disease's own figure fills that gap. The asset's own row still wins where it
    # has one, because an analyst may have a reason to model a narrower population than
    # the disease carries; what this removes is the accidental disagreement, where four
    # assets said multiple myeloma was 36,110 people and a fifth said 36,000.
    filled = []
    for entry in indications.values():
        known = epidemiology.for_indication(entry.get("name") or "")
        if not known:
            continue
        for key in ("prevalence", "incidence"):
            if entry["scalars"].get(key) is None and known.get(key) is not None:
                entry["scalars"][key] = known[key]
                filled.append({"indication": entry.get("name"), "key": key,
                               "value": known[key], "source": known["source"]})

    # Several drugs can be modelled against one population, and the pool identity in
    # forecast.derive_new_patients depletes the pool by this asset's patients alone. Run
    # once per competitor it hands each of them a private copy of the same people: eight
    # obesity assets between them claimed 36% of every obese adult in the United States
    # in a single year, before the marketed incumbents. The factor below is what this
    # asset keeps once the population is counted once, and it is applied here rather than
    # written into a seed so that it recomputes when any competitor's curve moves.
    crowding = []
    for entry in indications.values():
        scalars_here = entry["scalars"]
        prevalence = scalars_here.get("prevalence")
        peak = scalars_here.get("penetration_peak_pct")
        if prevalence is None or peak is None or not entry.get("indication_id"):
            continue
        factor = pool_crowding.ratios(
            conn, entry["indication_id"], scenario).get(asset_id)
        if factor is None:
            continue
        scalars_here["penetration_peak_pct"] = peak * factor
        crowding.append({"indication": entry["name"], "factor": factor,
                         "stated": peak, "applied": peak * factor})
    # A marketed incumbent in a shared pool (data/pool_incumbents.csv) holds the patients
    # its own forecast does, and is cut only in a year the claims on the pool run past what
    # is left, by the same factor as every claimant (pool_crowding.incumbent_kept). No
    # book has had such a year; this is what makes the rule hold for every claimant.
    pool_kept = (pool_crowding.incumbent_kept(conn, asset_id, scenario)
                 if asset is not None and asset["is_marketed"] else {})

    # A programme no registry study is mapped to has no phase for its development cost to
    # start from, so its seed states one (VX-017, tested in a part of zimislecel's study).
    # A phase the registry gives always stands.
    stated_phase = (scalars.get("stated_phase") or "").strip()
    if phase is None and stated_phase in dev_costs_module.FIRST_STAGE:
        phase = {"phase": stated_phase}

    floor_moved = launch_floor(conn, asset_id, asset, scalars, scenario, indications)
    therapeutic_area = product_areas.area_for(conn, asset_id) if asset else None
    # Each indication's own phase, so one in an earlier phase than its asset is priced at
    # its own odds rather than the lead's (forecast.layer_odds; R7, audit W2-12).
    if asset is not None:
        phases = {r[0]: r[1] for r in conn.execute(
            "SELECT indication_id, phase FROM asset_indications WHERE asset_id = ?",
            (asset_id,))}
        for entry in indications.values():
            entry["phase"] = phases.get(entry.get("indication_id"))
    # A pipeline layer launches on its own readout and review (W2-08, R7).
    if asset and not asset["is_marketed"]:
        _time_pipeline_layers(conn, asset_id, indications, scalars, therapeutic_area)
    # An unapproved layer on a selling product launches after its readout and review, not
    # in the forecast's first year (layer_launch.py, 2026-12-11).
    if asset and asset["is_marketed"]:
        for entry in indications.values():
            own = entry.get("scalars") or {}
            odds = own.get("pos") if own.get("pos") is not None else own.get("pos_given_lead")
            if entry.get("approved") is not False or odds is None or odds >= 1.0:
                continue
            try:
                year, basis = layer_launch.for_layer(conn, asset_id, entry["indication_id"],
                                                     therapeutic_area, odds=odds)
            except Exception as exc:                       # noqa: BLE001
                year, basis = None, f"no launch year: {type(exc).__name__}"
            entry["launch_basis"] = basis
            if year is not None:
                entry["launch_year"] = year
    loaded = {
        "scalars": scalars,
        "indications": list(indications.values()),
        # A loss known to be past with no date is carried as that, not as a year.
        # "observed" only where a launch was recorded, so every other record keeps its
        # shape (forecast.build reads it as a cliff that happened).
        # The date itself goes with the year, so the cliff falls on its day
        # (forecast.cliff_instant) rather than at the end of its year.
        # ``stated``: the period a filer gave the date as, where the date is that
        # period's last day, so December alone is not read as a year alone
        # (forecast.record_instant).
        "loe": ({"year": loe_year, "date": loe.get("loe"), "basis": loe.get("basis"),
                 **({"observed": True} if loe.get("observed") else {}),
                 **({"stated": loe["stated"]} if loe.get("stated") else {})} if loe_year
                else {"year": None, "basis": loe.get("basis"), "in_base": True}
                if loe.get("past") else None),
        "is_marketed": bool(asset["is_marketed"]) if asset else None,
        # The company line whose reported revenue already holds what this product sells,
        # so a build from patients does not count it a second time
        # (forecast._risk_patient_layers).
        "carried_by_line": (company_lines.carrier(conn, asset["owner_company_id"],
                                                  asset["brand_name"],
                                                  asset["generic_name"])
                            if asset else None),
        # Whether a generic or biosimilar is selling against it in the United States,
        # and since when: a cliff behind a product with a competitor on the market goes
        # on falling, where one with nothing copying it holds (competitors.selling).
        "competitor": _competitor(conn, asset_id) if asset else None,
        # A biosimilar licensed against it with none yet on the US market: the evidence a
        # copy is coming (competitors.licensed).
        "licensed": _licensed(conn, asset_id) if asset else None,
        # Each region the product reports sales in, with its own exclusivity date, so a
        # market that opens early or late is eroded when it does (regional_loe).
        "regions": regions,
        # The Medicare negotiated price for a selected drug, as a cut to its US line from
        # the year the price applies (ira.price_step; roadmap R8 of the 2026-12-18 audit).
        # Statute, not judgement, so every scenario carries it. None for a drug CMS has
        # not selected; a nil factor with the reason where a selection takes no cut.
        "price_step": _price_step(conn, asset_id, regions) if asset else None,
        "loe_defaults": loe_defaults(),
        "actuals": actuals,
        # What the exchange rates moved among the inputs, and why (exchange_basis); None
        # where nothing did, which is every filer of dollars that splits out no currency.
        "exchange": exchange,
        "valuation_year": base_year,
        # The last day of the revenue the product is grown from, so the first forecast
        # year is grown from where the base stands and not a whole year past it
        # (forecast.first_growth_step).
        "base_period_end": (base_period_end(conn, asset_id, f"{base_year}-12-31")
                            if base_year and asset else None),
        # The last day of the part of the first forecast year the growth rate was struck
        # on, where it was struck on that year's own filed periods (growth_period_end);
        # None for every other rate, and the engine then reads the row as it always did.
        "growth_period_end": growth_period_end(
            next((row["source"] for (ind, _r, key, year), row in merged.items()
                  if ind is None and year is None and key == "revenue_growth_pct"), None),
            scalars.get("forecast_start_year")),
        "phase": phase["phase"] if phase else None,
        # What each shared-pool indication kept, so the forecast can say so.
        "crowding": crowding,
        # {year: share of its forecast patients} a marketed incumbent keeps where its pool
        # runs short; empty otherwise (forecast.build applies it to the approved business).
        "pool_kept": pool_kept,
        # Pool figures taken from the disease rather than from a row on this asset.
        "epidemiology": filled,
        # Stated where the book states one, and otherwise read from the INN stem. The
        # modality decides which statutory term data/loe_defaults.csv hands a product
        # with no patent on file, and 339 modelled assets carried none, so every one of
        # them took the twelve-year biologic floor. A small molecule is entitled to
        # fourteen. Filling only, never correcting: a stated modality always wins.
        "modality": _modality(asset, asset["ticker"] if asset is not None
                              and "ticker" in asset.keys() else None),
        # Oral or not, from the product's RxNorm names: an oral brand erodes faster.
        "route": dose_route.for_asset(conn, asset_id) if asset else None,
        "pos_defaults": pos_defaults(),
        # The area the asset's own label or trials put it in, and the published success
        # rates for it: an oncology phase 3 asset is not the same bet as a haematology one.
        "therapeutic_area": therapeutic_area,
        "pos_by_area": pos_by_area(),
        # A big pharma Phase 2 or 3 asset is placed at its gate rather than at its
        # phase's entry, with the band its modality and disease say (pos_granular).
        # None everywhere else, and the book behaves as it did.
        "pos_granular": pos_granular.for_asset(
            conn, asset_id, area=therapeutic_area,
            phase=(phase["phase"] if phase else None), scalars=scalars) if asset else None,
        # The year the product was first approved, so a marketed product with no
        # exclusivity on file can still be given the statutory term from it rather than
        # running flat for ever.
        "approval_year": _approval_year(conn, asset_id),
        "launch_ramp": launch_ramp(),
        "erosion_defaults": erosion_defaults(),
        "copy_entry": copy_entry(),
        "copied_as": _copied_as(
            asset, _modality(asset, asset["ticker"] if asset is not None
                             and "ticker" in asset.keys() else None),
            asset["ticker"] if asset is not None and "ticker" in asset.keys() else None,
            _own_names(conn, asset_id) if asset is not None else ()),
        "held_decline": held_decline(),
        # When a generic comes to a small molecule with nothing on file, by year since
        # approval (R6b part 3).
        "generic_entry": generic_entry(),
        # Dollars per unit of the owner's reporting currency, for a size the engine puts
        # against a threshold measured in dollars (forecast._peak). None where no rate is
        # stored.
        "usd_per_unit": _usd_per_unit(conn, asset),
        "curve_defaults": curve_defaults(),
        # How long growth lasts on a product years past its cliff, measured
        # (growth_analogues.past_cliff), and whether the asset's own fade is the analyst's.
        # Only a fade that is a convention or the climb measurement gives way to it, and
        # only where the measured one is shorter.
        "past_cliff_fade": _past_cliff(),
        "fade_stated": _fade_stated(merged),
        # The stages a pipeline product has left, their published costs and durations and
        # the area's gate odds (dev_costs, roadmap R2.2). None for a product on sale.
        "development": (dev_costs_module.inputs_for(
            therapeutic_area, phase["phase"] if phase else None)
            if asset is not None and not asset["is_marketed"] else None),
        # Expected inflation, which holds a fixed cost in real terms, and the share of a
        # product's fixed selling kept each year after its loss of exclusivity.
        "inflation": expected_inflation(conn),
        "fixed_taper": cost_structure.value("fixed_taper", 0.5),
        # The approval tree (R7, forecast.approval_tree_branches): whether a decision has
        # come, the readout an unlaunched drug's launch waits on, the chance a year a
        # readout slips a year (the book's registry record) and the book's own date.
        **_tree_inputs(conn, asset_id, asset, scalars.get("forecast_start_year")),
        # Where the launch was moved to the evidence floor (W7-16), from what year.
        "launch_floor": floor_moved,
    }
    return _on_sales_path(conn, asset_id, asset, loaded)


def _on_sales_path(conn, asset_id: int, asset, loaded: dict) -> dict:
    """The inputs of a product whose sales are entered year by year (data/sales_paths.csv),
    with the path beside them; any other product's exactly as they were."""
    if asset is None:
        return loaded
    import sales_paths
    parts = sales_paths.for_name(asset["ticker"], asset["brand_name"], asset["generic_name"])
    if not parts:
        return loaded
    pipeline = not asset["is_marketed"]
    odds = {(e.get("name") or ""): (e.get("scalars") or {}).get("pos")
            for e in loaded["indications"]}
    odds["asset"] = 1.0 if not pipeline else forecast.pos(
        loaded["scalars"], loaded["phase"], loaded["pos_defaults"],
        area=loaded["therapeutic_area"], by_area=loaded["pos_by_area"],
        granular=loaded["pos_granular"])[0]
    path = sales_paths.resolve(parts, odds, pipeline)
    sales_paths.attach(loaded["scalars"], path, pipeline)
    loaded["sales_path"] = path
    # The path states its own launch, so the readout ahead is read against that one.
    loaded["launch_floor"] = None
    loaded.update(_tree_inputs(conn, asset_id, asset, loaded["scalars"]["forecast_start_year"]))
    return loaded


def _time_pipeline_layers(conn, asset_id: int, indications: dict, scalars: dict,
                          area) -> None:
    """A pipeline layer launches on its own readout and review, never before its lead
    (audit W2-08, R7): relutrigine's broad-DEE layer started with the lead though EMERALD
    had still to read out. Only a layer the research marked (an overlap and its odds),
    and not one whose ramp the analyst dated as a calendar year (KYV-101's myasthenia
    gravis, written so on purpose): that ramp is its launch already. The odds are not
    passed, so a conditional's height never reads as a filing (layer_launch's shortcut).
    Dated by the book's own day."""
    import datetime as _dt
    import layer_launch
    start = scalars.get("forecast_start_year")
    as_of = book_as_of(conn)
    today = _dt.date.fromisoformat(as_of) if as_of else None
    for entry in indications.values():
        own = entry.get("scalars") or {}
        if (entry.get("approved") is not False or own.get("base_pool_overlap_pct") is None
                or (own.get("pos_given_lead") is None and own.get("layer_pos") is None)):
            continue
        mid = own.get("ramp_midpoint_year")
        if mid is not None and mid > 100:
            continue
        try:
            year, basis = layer_launch.for_layer(conn, asset_id, entry["indication_id"],
                                                 area, today)
        except Exception as exc:                           # noqa: BLE001
            year, basis = None, f"no launch year: {type(exc).__name__}"
        if year is not None and start:
            if int(start) > year:
                basis = f"{basis}; held to the lead's launch in {int(start)}"
            year = max(year, int(start))
        entry["launch_basis"] = basis
        if year is not None:
            entry["launch_year"] = year


def _tree_inputs(conn, asset_id: int, asset, first_year=None) -> dict:
    if asset is None or asset["is_marketed"]:
        return {"decided": None, "readout_due": None, "slip_rates": {}, "as_of": None}
    as_of = book_as_of(conn)
    return {"decided": _decided(conn, asset_id),
            "readout_due": _readout_due(conn, asset_id, as_of, first_year),
            "slip_rates": readout_slips(), "as_of": as_of}


def launch_floor(conn, asset_id: int, asset, scalars: dict, scenario: str,
                 indications: dict | None = None) -> dict | None:
    """Start an unlaunched drug no earlier than the earliest approval its filings and the
    registry allow (launch_timing.for_asset; audit W7-16, decided with the analyst on
    2026-12-24). Until then the floor was a flag beside the value and 13 pipeline assets
    sold before it. Only a seed the floor puts before it (red, ``before_floor``) moves: a
    seed whose source cites a filing or readout the book does not hold yet (amber) keeps
    its year, and so does one that states ``launch_floor_waived`` with its reason. Dated
    by the book's own day, never the clock. Mutates ``scalars``; returns what it did."""
    if asset is None or asset["is_marketed"] or scalars.get("forecast_start_year") is None:
        return None
    import datetime as _dt
    import launch_timing
    as_of = book_as_of(conn)
    try:
        today = _dt.date.fromisoformat(as_of) if as_of else None
        floor = launch_timing.for_asset(conn, asset_id, today, scenario=scenario)
    except Exception:                                      # noqa: BLE001
        return None
    if not floor or floor.get("status") != "before_floor" or not floor.get("first_possible_year"):
        return None
    seeded = int(scalars["forecast_start_year"])
    first = int(floor["first_possible_year"])
    if first <= seeded:
        return None
    if scalars.get("launch_floor_waived"):
        return {"seed_year": seeded, "floor_year": first, "applied": False,
                "message": floor.get("message")}
    scalars["forecast_start_year"] = first
    # A path the seed dates moves with the launch rather than losing its first years: a
    # hand series of patients and a ramp midpoint written as a calendar year.
    moved = first - seeded
    for entry in (indications or {}).values():
        own = entry.get("scalars") or {}
        mid = own.get("ramp_midpoint_year")
        if mid is not None and mid > 100:
            own["ramp_midpoint_year"] = mid + moved
        if entry.get("series"):
            entry["series"] = {key: {int(y) + moved: v for y, v in (path or {}).items()}
                               for key, path in entry["series"].items()}
    return {"seed_year": seeded, "floor_year": first, "applied": True,
            "message": floor.get("message")}


def expected_inflation(conn) -> float:
    """The market's expected inflation as the discount rates' own day reads it (FRED
    T10YIE, the series the future pipeline's long-run growth reads), else the defaults
    file's figure (future_pipeline_defaults.csv)."""
    from fetchers import rates_fred
    try:
        got = rates_fred.latest(conn=conn, series="T10YIE")
    except Exception:                                      # noqa: BLE001
        got = {}
    if got and got.get("value") is not None:
        return got["value"]
    import future_pipeline
    row = future_pipeline.defaults().get("franchise_growth") or {}
    return row.get("value") or 0.0


def _past_cliff():
    import growth_analogues
    return growth_analogues.past_cliff()


# Fade rows that are a measurement or a convention rather than somebody's judgement of
# this product: a shorter measured fade may replace them.
_FADE_NOT_STATED = ("analogue", "convention")


def _fade_stated(merged: dict) -> bool:
    """Whether the asset's own growth_fade_years row is a judgement rather than the climb
    measurement growth_analogues wrote or a convention."""
    row = next((r for (indication_id, _region, key, year), r in merged.items()
                if indication_id is None and year is None and key == "growth_fade_years"),
               None)
    return bool(row) and (row["evidence"] or "") not in _FADE_NOT_STATED


def _price_step(conn, asset_id: int, regions):
    """ira.price_step, soft: a failure there costs the step, never the asset's value."""
    import ira
    try:
        return ira.price_step(conn, asset_id, regions=regions)
    except Exception:                                      # noqa: BLE001
        return None


def _competitor(conn, asset_id: int):
    import competitors
    return competitors.selling(conn, asset_id)


def _licensed(conn, asset_id: int):
    import competitors
    return competitors.licensed(conn, asset_id)


# --- writing -----------------------------------------------------------------

def _needs_reason(old_grade, new_grade, reason, key, verb) -> None:
    """Refuse a move on a judgement that does not say why.

    The only thing the terminal asks the analyst for that it cannot work out itself. It
    asks because a reader of the book is owed the difference between a number that moved
    because the world did and a number that moved because somebody changed their mind.
    """
    if reason or not assumption_log.requires_reason(old_grade, new_grade):
        return
    grade = old_grade if old_grade in assumption_log.REQUIRES_REASON else new_grade
    raise assumption_log.ReasonRequired(
        f"{verb} {key}, a row graded {grade}, needs a reason: one of "
        f"{', '.join(assumption_log.REASONS)}")


def save(conn, asset_id: int, incoming: list[dict], *, changed_by: str | None = None,
         reason: str | None = None, rationale: str | None = None,
         trigger_ref: str | None = None, batch_id: str | None = None,
         refresh_run_id: int | None = None, origin: str | None = None,
         event_id: str | None = None, rule_id: str | None = None) -> int:
    """Upsert assumption rows for one asset. Returns rows written.

    A row is identified by (indication, region, scenario, key, year); writing one that
    exists replaces its value and provenance. A row whose value and text are both empty
    deletes, which is how the editor removes a line.

    Every write is recorded in ``assumption_edits`` (088) in this same transaction, with
    the value it replaced, so a number cannot move without the ledger moving with it.
    Changing or removing a row the book reads as an assumption rather than as evidence is
    refused unless it says why.
    """
    reason = assumption_log.check_reason(reason)
    if rule_id:
        # A rule's write is checked before it is made (validate.py); a person's is not.
        import validate
        validate.refuse_if_bad(conn, asset_id, incoming)
    written = 0
    for row in incoming:
        key = (row.get("key") or "").strip()
        if not key:
            raise ValueError("an assumption row needs a key")
        indication_id = row.get("indication_id")
        region = (row.get("region") or "US").strip()
        scenario = (row.get("scenario") or "base").strip()
        year = row.get("year")
        value, text = row.get("value"), (row.get("text_value") or "").strip() or None
        prior = conn.execute(
            """SELECT * FROM assumptions WHERE asset_id = ?
                AND IFNULL(indication_id, 0) = IFNULL(?, 0) AND region = ?
                AND scenario = ? AND key = ? AND IFNULL(year, 0) = IFNULL(?, 0)""",
            (asset_id, indication_id, region, scenario, key, year)).fetchone()
        before = dict(prior) if prior is not None else None
        logged = dict(asset_id=asset_id, indication_id=indication_id, region=region,
                      scenario=scenario, key=key, year=year, changed_by=changed_by,
                      reason=reason, rationale=rationale, trigger_ref=trigger_ref,
                      batch_id=batch_id, refresh_run_id=refresh_run_id, origin=origin,
                      event_id=event_id, rule_id=rule_id)
        if value is None and text is None:
            if prior is not None:
                _needs_reason(prior["evidence"], None, reason, key, "removing")
                conn.execute(
                    """DELETE FROM assumptions WHERE asset_id = ?
                        AND IFNULL(indication_id, 0) = IFNULL(?, 0) AND region = ?
                        AND scenario = ? AND key = ? AND IFNULL(year, 0) = IFNULL(?, 0)""",
                    (asset_id, indication_id, region, scenario, key, year))
                assumption_log.record(conn, op="delete", before=before, after=None,
                                      **logged)
            continue
        # A grade the analyst states is reviewed and kept; otherwise the rules read one
        # off the row's own source, unreviewed, so it follows the text when it changes.
        stated = (row.get("evidence") or "").strip().lower() or None
        if stated is not None and stated not in evidence.GRADES:
            raise ValueError(f"'{stated}' is not an evidence grade")
        read = stated or evidence.grade(row.get("source"), row.get("note"), key)
        if prior is None:
            grade, reviewed, op = read, 1 if stated else 0, "create"
        else:
            op = "update"
            moved = (prior["value"] != value) or (prior["text_value"] != text)
            restated = (prior["source"] or "") != (row.get("source") or "")
            if stated:
                grade, reviewed = read, 1
            elif prior["evidence_reviewed"] and moved and restated:
                # The analyst confirmed a grade for a number and a source that have both
                # moved since. The confirmation was of the row as it was, so it lapses
                # rather than carrying forward onto a figure nobody has looked at.
                grade, reviewed = read, 0
            elif prior["evidence_reviewed"]:
                grade, reviewed = prior["evidence"], 1
            else:
                grade, reviewed = read, 0
            if moved:
                _needs_reason(prior["evidence"], grade, reason, key, "changing")
        conn.execute(
            """INSERT INTO assumptions
                   (asset_id, indication_id, region, scenario, key, year, value,
                    text_value, unit, source, note, as_of, evidence, evidence_reviewed,
                    updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT(asset_id, IFNULL(indication_id, 0), region, scenario, key,
                           IFNULL(year, 0))
               DO UPDATE SET value = excluded.value, text_value = excluded.text_value,
                             unit = excluded.unit, source = excluded.source,
                             note = excluded.note, as_of = excluded.as_of,
                             evidence = excluded.evidence,
                             evidence_reviewed = excluded.evidence_reviewed,
                             updated_at = datetime('now')""",
            (asset_id, indication_id, region, scenario, key, year, value, text,
             row.get("unit"), row.get("source"), row.get("note"), row.get("as_of"),
             grade, reviewed))
        assumption_log.record(
            conn, op=op, before=before,
            after={"value": value, "text_value": text, "unit": row.get("unit"),
                   "source": row.get("source"), "note": row.get("note"),
                   "evidence": grade, "evidence_reviewed": reviewed},
            **logged)
        written += 1
    return written


def snapshot(conn, asset_id: int, scenario: str, result: dict) -> None:
    """Write the (assumptions, outputs) pair to the snapshots table.

    Source 'forecast', so forecast history sits beside every other history the terminal
    keeps and is never overwritten. This is what a later build diffs pre-event against.
    """
    payload = {
        "scenario": scenario,
        "assumptions": rows(conn, asset_id, scenario),
        "rnpv": result.get("rnpv"), "npv": result.get("npv"),
        "wacc": result.get("wacc"), "pos": result.get("pos"),
        "revenue": result.get("revenue_after_loe"), "years": result.get("years"),
    }
    conn.execute(
        "INSERT INTO snapshots (source, entity_type, entity_key, payload)"
        " VALUES ('forecast', 'asset', ?, ?)",
        (str(asset_id), json.dumps(payload)))


# --- the curated seed --------------------------------------------------------

# A seed file naming an asset the book cannot resolve loads nothing, and says nothing.
# ``load_seeds`` counts an unresolvable row as skipped and moves on, which is right for a
# file written ahead of an asset arriving, and wrong for a file whose asset is simply
# spelled differently: a hyphen in "31-valent", a suffix in "Etavopivat A", a
# parenthetical in "BMS-986489 (Atigotatug+N...)". Twenty-seven files of analyst work with
# citations sat unloaded on 2026-11-10, 602 rows between them, and the only trace was a
# skipped count nobody reads. This names them instead.
def unresolved_seed_files(conn, directory=None) -> dict:
    """{file name: rows} for every seed file not one of whose rows resolves to an asset.

    A file where some rows load and others do not is left out: that is a file naming
    several products, one of which is not on file yet, which is the ordinary case the
    loader is built for. A file where nothing loads is the broken one.
    """
    source_dir = pathlib.Path(directory) if directory else SEED_DIR
    out: dict = {}
    if not source_dir.exists():
        return out
    for path in sorted(source_dir.glob("*.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(
                line for line in handle if not line.lstrip().startswith("#")))
        if not rows:
            continue
        found = 0
        for row in rows:
            asset = conn.execute(
                """SELECT a.id FROM assets a JOIN companies c
                     ON c.id = a.owner_company_id
                    WHERE c.ticker = ?
                      AND (LOWER(TRIM(a.brand_name)) = LOWER(?)
                           OR LOWER(TRIM(a.generic_name)) = LOWER(?)) LIMIT 1""",
                ((row.get("ticker") or "").strip().upper(),
                 (row.get("brand") or "").strip(),
                 (row.get("brand") or "").strip())).fetchone()
            if asset:
                found += 1
                break
        if not found:
            out[path.name] = len(rows)
    return out


# Keys the engine does arithmetic on. A text value on one of these does not fail at
# the door, it fails deep inside the build: a "REFUSED - see note" string written where
# penetration_peak_pct belongs reached forecast.s_curve as `peak * funnel` and raised
# "can't multiply sequence by non-int of type 'float'", which names neither the key nor
# the asset nor the file. The seed is the right place to refuse it, because a seed is
# the only way such a row gets in.
#
# An analyst who cannot source a number should leave the row out and say why in the
# file's comments, which is what the refusals already on the book do.
_NUMERIC_KEYS = frozenset((
    "prevalence", "incidence", "eligible_pct", "penetration_peak_pct",
    "ramp_midpoint_year", "ramp_steepness", "base_pool_overlap_pct",
    "untreated_carryover_pct", "discontinuation_pct", "list_price_per_patient",
    "net_price_per_patient", "gross_to_net_pct", "cogs_per_patient", "pos",
    "pos_given_lead", "pos_success", "pos_failure", "base_revenue", "revenue_growth_pct",
    "terminal_growth_pct", "growth_fade_years", "revenue_ceiling_musd",
    "forecast_start_year", "forecast_years", "cogs_pct", "sga_pct", "rd_pct",
    "other_costs_pct", "tax_rate", "wacc", "risk_free", "erp", "beta",
    "cost_of_debt", "debt_weight", "economics_share", "new_patients",
    "opening_treated_patients", "net_price_decline_pct", "exus_multiple", "royalty_pct",
    # The first cycle's share of eventual approvals, where a drug's own record says other
    # than the book's (approval_tree; R7), and a seeded launch kept before the evidence
    # floor, with its reason in the source (launch_floor; W7-16).
    "first_cycle_pct", "launch_floor_waived",
    # A pipeline layer's own published probability, its FDA step shared with the lead's,
    # and how far the lead's evidence is the layer's (forecast.layer_odds; R7, W2-08).
    "layer_pos", "shared_evidence",
    # A growing marketed line exempt from the ceiling rule, with its reason in the source
    # (forecast.ceiling_rule; roadmap R5, audit W6-06).
    "revenue_ceiling_waived",
))


def load_seeds(conn, directory=None) -> dict:
    """Load every CSV under data/assumptions/ into the table. Returns counts.

    Follows the asset_alias_map pattern: the file resolves ticker and brand to an asset,
    and an indication by name, so a rebuilt database reseeds itself. Rows only carry what
    an analyst wrote down; a file for a product not on file is skipped, not an error.

    An edit made in the terminal survives every later reseed: a key that already has a
    row is never overwritten on insert. What a file may now do, through reconcile_seeds
    at the end of the load, is correct a row it wrote itself and nobody has touched
    since. Until 2026-11-16 the loader only ever inserted, and the database the nightly
    run publishes is restored from the night before rather than rebuilt, so a correction
    made in a file - a value changed, a pool moved to another indication, a row taken
    out - never reached it. Only inserts did. See reconcile_seeds for how ownership is
    decided and why it cannot reach a row an analyst has edited.
    """
    source_dir = pathlib.Path(directory) if directory else SEED_DIR
    # One batch for the load: a reseed is one event, however many files it reads.
    batch = assumption_log.new_batch()
    written = skipped = 0
    refused: list = []
    if not source_dir.exists():
        return {"written": 0, "skipped": 0}
    for path in sorted(source_dir.glob("*.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            lines = [line for line in handle if not line.lstrip().startswith("#")]
        for row in csv.DictReader(lines):
            ticker = (row.get("ticker") or "").strip().upper()
            brand = (row.get("brand") or "").strip()
            # Brand or generic. A compound in development has no brand yet: retatrutide,
            # milvexian and every other Phase 3 asset carries a generic name and a null
            # brand, so a loader that only matched brand could seed marketed products and
            # nothing in the pipeline, which is where a forecast is worth most. Brand still
            # wins where both match, so a launched product is never shadowed by a compound
            # sharing its ingredient name.
            asset = conn.execute(
                """SELECT a.id FROM assets a JOIN companies c
                     ON c.id = a.owner_company_id
                    WHERE c.ticker = ?
                      AND (LOWER(TRIM(a.brand_name)) = LOWER(?)
                           OR LOWER(TRIM(a.generic_name)) = LOWER(?))
                    ORDER BY (LOWER(TRIM(COALESCE(a.brand_name, ''))) = LOWER(?)) DESC,
                             a.is_marketed DESC, a.id LIMIT 1""",
                (ticker, brand, brand, brand)).fetchone()
            if not asset:
                skipped += 1
                continue
            indication_id = None
            if (row.get("indication") or "").strip():
                ind = conn.execute(
                    "SELECT id FROM indications WHERE LOWER(name) = LOWER(?)",
                    (row["indication"].strip(),)).fetchone()
                if not ind:
                    skipped += 1
                    continue
                indication_id = ind["id"]
            value = row.get("value")
            key = (row.get("key") or "").strip()
            if key in _NUMERIC_KEYS and str(value or "").strip() == "":
                # A number the engine will multiply, written as words. Refused here and
                # named, rather than carried to the arithmetic that cannot do it.
                refused.append(
                    f"{path.name}: {key} on "
                    f"{(row.get('indication') or 'the asset').strip()} has no value"
                    + (f", only the text {str(row.get('text_value')).strip()!r}"
                       if (row.get("text_value") or "").strip() else ""))
                skipped += 1
                continue
            year = int(row["year"]) if (row.get("year") or "").strip() else None
            exists = conn.execute(
                """SELECT 1 FROM assumptions WHERE asset_id = ?
                    AND IFNULL(indication_id, 0) = IFNULL(?, 0) AND region = ?
                    AND scenario = ? AND key = ? AND IFNULL(year, 0) = IFNULL(?, 0)""",
                (asset["id"], indication_id, row.get("region") or "US",
                 row.get("scenario") or "base", row.get("key"), year)).fetchone()
            if exists:
                continue
            written += save(conn, asset["id"], [{
                "indication_id": indication_id,
                "region": row.get("region") or "US",
                "scenario": row.get("scenario") or "base",
                "key": row.get("key"),
                "year": year,
                "value": float(value) if value not in (None, "") else None,
                "text_value": row.get("text_value"),
                "unit": row.get("unit"), "source": row.get("source"),
                "note": row.get("note"), "as_of": row.get("as_of"),
                "evidence": row.get("evidence"),
            }], reason="initial_seed", batch_id=batch)
    conn.commit()
    corrected = reconcile_seeds(conn, directory, batch_id=batch)
    # Named, not just counted: a file none of whose rows resolve is a file that is not
    # in the book at all, and the skipped total hides it among the rows a reseed
    # legitimately passes over because they are already there.
    orphans = unresolved_seed_files(conn, directory)
    return {"written": written, "skipped": skipped, "refused": refused,
            "corrected": corrected["corrected"], "retracted": corrected["retracted"],
            # Rows a file now states differently that the book keeps, each named.
            "withheld": corrected.get("withheld") or [],
            "unresolved_files": sorted(orphans), "unresolved_rows": sum(orphans.values())}


_SEED_OWNED = ("initial_seed", "seed_correction")
_SEED_FIELDS = ("value", "text_value", "unit", "source", "note")


def _same(a, b) -> bool:
    """Two stored values are the same value, whether held as a number or as text.

    An empty cell is the same as no value: the CSV hands back "" for a blank note and
    the table holds NULL, and treating those as different flagged fifteen rows on the
    first dry run that nobody had changed.
    """
    a = None if isinstance(a, str) and not a.strip() else a
    b = None if isinstance(b, str) and not b.strip() else b
    if a is None or b is None:
        return a is None and b is None
    try:
        x, y = float(a), float(b)
    except (TypeError, ValueError):
        return str(a).strip() == str(b).strip()
    return abs(x - y) <= 1e-12 * max(1.0, abs(x), abs(y))


def _wanted_from_files(conn, source_dir) -> tuple:
    """({row key: seed row}, {assets a file resolves to}, {assets with a row that did
    not resolve}) over every seed file, resolved exactly as load_seeds resolves them."""
    wanted, covered, partial = {}, set(), set()
    for path in sorted(source_dir.glob("*.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            lines = [line for line in handle if not line.lstrip().startswith("#")]
        for row in csv.DictReader(lines):
            ticker = (row.get("ticker") or "").strip().upper()
            brand = (row.get("brand") or "").strip()
            asset = conn.execute(
                """SELECT a.id FROM assets a JOIN companies c
                     ON c.id = a.owner_company_id
                    WHERE c.ticker = ?
                      AND (LOWER(TRIM(a.brand_name)) = LOWER(?)
                           OR LOWER(TRIM(a.generic_name)) = LOWER(?))
                    ORDER BY (LOWER(TRIM(COALESCE(a.brand_name, ''))) = LOWER(?)) DESC,
                             a.is_marketed DESC, a.id LIMIT 1""",
                (ticker, brand, brand, brand)).fetchone()
            if not asset:
                continue
            covered.add(asset["id"])
            indication_id = None
            if (row.get("indication") or "").strip():
                ind = conn.execute(
                    "SELECT id FROM indications WHERE LOWER(name) = LOWER(?)",
                    (row["indication"].strip(),)).fetchone()
                if not ind:
                    partial.add(asset["id"])
                    continue
                indication_id = ind["id"]
            key = (row.get("key") or "").strip()
            value = row.get("value")
            if key in _NUMERIC_KEYS and str(value or "").strip() == "":
                continue                       # refused at the load, so never wanted
            year = int(row["year"]) if (row.get("year") or "").strip() else None
            ident = (asset["id"], indication_id, (row.get("region") or "US").strip(),
                     (row.get("scenario") or "base").strip(), key, year)
            wanted.setdefault(ident, {
                "value": float(value) if value not in (None, "") else None,
                "text_value": (row.get("text_value") or "").strip() or None,
                "unit": row.get("unit"), "source": row.get("source"),
                "note": row.get("note"), "as_of": row.get("as_of"),
                "evidence": row.get("evidence")})
    return wanted, covered, partial


ADOPTIONS = db.BACKEND_DIR.parent / "data" / "seed_row_adoptions.csv"


def seed_row_adoptions(conn, path=None) -> dict:
    """{(asset_id, indication_id or None, region, key): the value the book holds} from
    data/seed_row_adoptions.csv. The indication column is optional: empty is the product's
    own row, a name is that indication's row (Imaavy's myasthenia gravis uptake, held at
    0.11162 with no ledger entry, could not take its re-solve on 2026-12-11 without it).

    reconcile_seeds corrects a row only when the ledger says the seed wrote what the row
    holds. Some rows were written by an earlier loader with no ledger entry for the value
    they carry: Lilly's Jardiance rate held 0.0272 while its ledger said the seed wrote
    0.0966, and 21 more surfaced when the universe's anchors were re-struck on 2026-11-27.
    Such a row reads as an analyst's and a corrected file never reached it. The register
    names each one with the exact value it holds; a row that still holds that value is
    the file's to correct, once, after which the ledger owns it. A row an analyst has
    since changed no longer holds the value and is left alone."""
    source = pathlib.Path(path) if path else ADOPTIONS
    out = {}
    if not source.exists():
        return out
    with source.open(newline="", encoding="utf-8") as handle:
        for r in csv.DictReader(line for line in handle if not line.lstrip().startswith("#")):
            ticker, brand = (r.get("ticker") or "").strip().upper(), (r.get("brand") or "").strip()
            try:
                held = float(r.get("held_value"))
            except (TypeError, ValueError):
                continue
            disease = (r.get("indication") or "").strip()
            indication_id = None
            if disease:
                found = conn.execute("SELECT id FROM indications WHERE LOWER(name) = LOWER(?)",
                                     (disease,)).fetchone()
                if found is None:
                    continue
                indication_id = found[0]
            for a in conn.execute(
                    """SELECT a.id FROM assets a JOIN companies c ON c.id = a.owner_company_id
                        WHERE c.ticker = ? AND (LOWER(TRIM(COALESCE(a.brand_name, ''))) = LOWER(?)
                               OR LOWER(TRIM(COALESCE(a.generic_name, ''))) = LOWER(?))""",
                    (ticker, brand, brand)):
                out[(a["id"], indication_id, (r.get("region") or "").strip(),
                     (r.get("key") or "").strip())] = held
    return out


def reconcile_seeds(conn, directory=None, *, batch_id=None, dry_run=False) -> dict:
    """Bring rows a seed file wrote into line with the file as it reads now.

    load_seeds only inserts, which keeps the one promise that matters: an analyst's
    edit is never overwritten by a reseed. It also meant a file could never correct
    itself. The nightly run restores yesterday's published database and reseeds on top,
    so when a file changed a value, moved a pool to another indication or dropped a row,
    the published book kept the old one indefinitely. Three corrections made on
    2026-11-14 existed only on one laptop because of it: Tukysa's first-line colorectal
    pool moved onto its sub-population row would have been held twice, ARCT-032's cystic
    fibrosis rows moved the same way would have kept two prevalences for one disease,
    and an Arcturus cost charge changed in the file would never have arrived.

    A row is the file's to correct only when all of this holds, read off the row's own
    ledger in assumption_edits:
      - the latest entry for the row is the seed's (initial_seed or seed_correction);
      - the row still holds exactly what that entry wrote, so nothing outside the ledger
        has touched it either (the rates refresh writes directly, and is left alone);
      - and the ledger entry is filed under the asset the row sits on now.

    That last condition is why a fold cannot be harmed. asset_merge moves every row of
    a folded asset onto the survivor but leaves the ledger where it was, so a row that
    arrived by a fold has no entry under its new asset and is never the file's. Rows
    with no ledger at all, 3,359 of them when this was written, are left alone the same
    way.

    Then: a row the file still wants with a different value, unit, source or note is
    updated; a row on an asset the files cover that no file wants any more is retracted.
    Retraction is held back for an asset where one of its rows names an indication that
    does not resolve, because the file's full intention for that asset cannot be read.
    And an asset no file resolves to at all is left whole: that reads the same whether a
    model was removed on purpose or a brand string stopped matching after a rename, and
    only one of those should empty an asset. Removing a model is a terminal decision.
    Every change is written through save() with reason seed_correction, so it is in the
    ledger like any other.
    """
    source_dir = pathlib.Path(directory) if directory else SEED_DIR
    if not source_dir.exists():
        return {"corrected": 0, "retracted": 0, "changes": [], "withheld": []}
    wanted, covered, partial = _wanted_from_files(conn, source_dir)
    changes, corrected, retracted, withheld = [], 0, 0, []
    adoptions = seed_row_adoptions(conn)
    for asset_id in sorted(covered):
        rows = conn.execute(
            "SELECT * FROM assumptions WHERE asset_id = ?", (asset_id,)).fetchall()
        for row in rows:
            ident = (asset_id, row["indication_id"], row["region"], row["scenario"],
                     row["key"], row["year"])
            last = conn.execute(
                """SELECT reason, op, new_value, new_text FROM assumption_edits
                    WHERE asset_id = ? AND IFNULL(indication_id, 0) = IFNULL(?, 0)
                      AND region = ? AND scenario = ? AND key = ?
                      AND IFNULL(year, 0) = IFNULL(?, 0)
                    ORDER BY id DESC LIMIT 1""", ident).fetchone()
            if (last is None or last["reason"] not in _SEED_OWNED
                    or last["op"] not in ("create", "update")
                    or not _same(row["value"], last["new_value"])
                    or not _same(row["text_value"], last["new_text"])):
                # Nobody's by the ledger. A row named in data/seed_row_adoptions.csv
                # that still holds exactly the value the register says it holds is the
                # file's all the same: it was written before the ledger kept seeds.
                held = adoptions.get((asset_id, row["indication_id"], row["region"], row["key"]))
                if (held is None or row["scenario"] != "base" or not _same(row["value"], held)):
                    # The analyst's, or nobody's, so the file does not overwrite it. Where
                    # the file now says something else, that is said rather than passed
                    # over: Praxis's relutrigine price went to $400K in a committed seed
                    # (728af4cd, from the company's investor day) and the book kept $370K
                    # without a word, because the row's last ledger entry was an older
                    # seed value (audit W5-11). An adoption row in
                    # data/seed_row_adoptions.csv is how such a row is handed back.
                    # Only a row nobody owns: one a writer the ledger names (an analyst's
                    # edit, the revenue re-base, a readout's correction) is that writer's
                    # on purpose, and listing the fifty-odd of those every load would
                    # bury the few that are nobody's.
                    seed = wanted.get(ident)
                    unowned = last is None or last["reason"] in _SEED_OWNED
                    if (unowned and seed is not None
                            and not all(_same(row[f], seed[f])
                                        for f in ("value", "text_value"))):
                        withheld.append({
                            "asset_id": asset_id, "indication_id": row["indication_id"],
                            "region": row["region"], "scenario": row["scenario"],
                            "key": row["key"], "year": row["year"],
                            "book": row["value"] if row["value"] is not None
                            else row["text_value"],
                            "file": seed["value"] if seed["value"] is not None
                            else seed["text_value"],
                            "why": ("no ledger entry" if last is None
                                    else "changed since the seed wrote it")})
                    continue
            seed = wanted.get(ident)
            if seed is None:
                if asset_id in partial:
                    continue
                changes.append(("retract", ident))
                if not dry_run:
                    save(conn, asset_id, [{
                        "indication_id": row["indication_id"], "region": row["region"],
                        "scenario": row["scenario"], "key": row["key"],
                        "year": row["year"], "value": None, "text_value": None}],
                         reason="seed_correction", batch_id=batch_id,
                         rationale="the seed file that wrote this row no longer has it")
                retracted += 1
                continue
            if all(_same(row[f], seed[f]) for f in _SEED_FIELDS):
                continue
            changes.append(("correct", ident))
            if not dry_run:
                save(conn, asset_id, [{
                    "indication_id": row["indication_id"], "region": row["region"],
                    "scenario": row["scenario"], "key": row["key"], "year": row["year"],
                    **seed}], reason="seed_correction", batch_id=batch_id,
                     rationale="the seed file that wrote this row was corrected")
            corrected += 1
    if not dry_run:
        conn.commit()
    return {"corrected": corrected, "retracted": retracted, "changes": changes,
            "withheld": withheld}


# --- the Excel handoff -------------------------------------------------------

def export_xlsx(conn, asset_id: int, scenario: str, result: dict | None) -> bytes:
    """The canonical two-sheet workbook: Assumptions to vet, Forecast to read.

    The assumptions sheet round-trips: its columns are the seed CSV's, so a vetted copy
    can come straight back in through the uploader.
    """
    import io

    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = "Assumptions"
    header = ("indication", "region", "scenario", "key", "year", "value", "text_value",
              "unit", "source", "note")
    sheet.append(header)
    for row in rows(conn, asset_id, scenario):
        sheet.append(tuple(row.get(k) if k != "indication" else row.get("indication")
                           for k in header))

    if result:
        out = book.create_sheet("Forecast")
        out.append(("year",) + tuple(result["years"]))
        # A marketed or launch product is built from revenue, not patients, so its patient
        # row is blank cells rather than zeros, and never a crash on the first one.
        out.append(("new patients",) + tuple(
            round(v, 1) if v is not None else None
            for v in (result.get("patients") or {}).get("total") or []))
        out.append(("revenue, mm",) + tuple(
            round(v, 1) if v is not None else None for v in result["revenue_after_loe"]))
        out.append(())
        for label, key in (("wacc", "wacc"), ("pos", "pos"), ("npv, mm", "npv"),
                           ("rnpv, mm", "rnpv")):
            out.append((label, result.get(key)))
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
