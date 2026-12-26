"""What a pipeline programme still has to spend to reach market, on the value path.

Until 2026-12-23 no asset carried a dollar of development: a pipeline product's cash flows
started in its launch year and every cost they carried was a share of its own revenue, so
the trials, the filing and the run-up to launch were charged nowhere (audit W2-01, W2-07).
This module is the development-cost tree the audit's roadmap asks for (R2.2): each stage
the programme has left, costed from published figures, placed in time back from the
launch year the forecast itself gives the product, and weighted by the chance the
programme is still alive to spend it.

- **Stages.** Phase 1, Phase 2, Phase 3 and the regulatory review, from the asset's own
  phase on. An asset whose odds say it has already cleared a gate (its probability is
  nearer the chain from the next stage than from its own) starts at the next stage, so a
  Phase 3 programme already filed is charged the review, not a second Phase 3.
- **Cost.** Sertkaya et al. 2024 (HHS ASPE), out of pocket per programme, by therapeutic
  area where the paper has the area and its All column where it does not, in 2018
  dollars, carried to 2025 by the CPI and at expected inflation after. The review is the
  paper's own figure. DiMasi 2016's per-phase level is the high case (``high=True``).
- **Time.** Stages laid back from the launch: the review the year before it, each phase
  before that at the area's published duration. Where the forecast's launch comes sooner
  than the durations allow, the stages are compressed into the time there is; where it
  comes later, the programme simply starts later.
- **Odds.** The published transition chain for the area (BIO, Informa and QLS
  2011-2020, pos_transitions.csv), scaled so that its product is the asset's own
  probability. A stage is charged at the chance the programme reaches it.
- **Launch preparation.** One year of the product's fixed selling cost, in the year
  before launch, at the chance it reaches review (forecast.build passes it).

No CMC, process validation or manufacturing build is charged: no source on file states one
by stage. What a stage costs beyond the programme figure sits in the company's research
budget, which is the filed R&D less these costs (company_costs).

Pure apart from reading the two published tables, which are cached.
"""

from __future__ import annotations

import csv
import functools
import pathlib

DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"
COSTS = DATA_DIR / "development_costs.csv"
TRANSITIONS = DATA_DIR / "pos_transitions.csv"

# The model's therapeutic areas in Sertkaya's own words. Sertkaya has no metabolic class,
# so the endocrine rates stand in for it: a mapping judgement, said in the basis. An area
# with no counterpart (Renal and hepatic, Healthy volunteers, Other, unknown) takes All.
AREA_TO_SOURCE = {
    "Oncology": "Oncology",
    "Immunology and inflammation": "Immunomodulation",
    "Metabolic": "Endocrine",
    "Neuroscience": "Central nervous system",
    "Cardiovascular": "Cardiovascular",
    "Infectious disease": "Anti-infective",
    "Respiratory": "Respiratory system",
    "Haematology": "Hematology",
    "Urology": "Genitourinary system",
    "Ophthalmology": "Ophthalmology",
}
AREA_JUDGEMENT = {"Metabolic": "Sertkaya has no metabolic class, so the endocrine rates "
                               "stand in for it"}
# The BIO report's areas, for the chain (as pos_granular reads them).
AREA_TO_REPORT = {
    "Oncology": "Oncology", "Immunology and inflammation": "Autoimmune",
    "Metabolic": "Metabolic", "Neuroscience": "Neurology", "Cardiovascular": "Cardiovascular",
    "Respiratory": "Respiratory", "Haematology": "Hematology", "Urology": "Urology",
    "Ophthalmology": "Ophthalmology", "Infectious disease": "Infectious disease",
    "Endocrine": "Endocrine", "Psychiatry": "Psychiatry", "Allergy": "Allergy",
    "Gastroenterology": "Gastroenterology",
}
ALL = "All"
SOURCE_PRICE_YEAR = 2018
SERTKAYA = ("Sertkaya A, Beleche T, Jessup A, Sommers BD. Costs of Drug Development and "
            "Research and Development Intensity in the US, 2000-2018. JAMA Netw Open "
            "2024;7(6):e2415445, doi:10.1001/jamanetworkopen.2024.15445, Table 1, 2018 "
            "dollars")
DIMASI = ("DiMasi JA, Grabowski HG, Hansen RW. Innovation in the pharmaceutical industry: "
          "new estimates of R&D costs. J Health Econ 2016;47:20-33, "
          "doi:10.1016/j.jhealeco.2016.01.012, Table 2, 2013 dollars")
# 2018 dollars to 2025 dollars: the BLS CPI-U, all items, the 2018 annual average against
# December 2025, as the audit's decision tree carried it (W2_decision_tree.py, CPI uplift
# 1.2908). The general index, not a drug-development one: none is published.
CPI_2018_TO_2025 = 1.2908
CPI_BASIS = "BLS CPI-U all items, 2018 average to December 2025 (1.2908)"
# The stage each phase of the register starts the tree at.
FIRST_STAGE = {"Phase 1": "1", "Phase 1/2": "2", "Phase 2": "2", "Phase 2/3": "3",
               "Phase 3": "3"}
STAGES = ("1", "2", "3", "review")
GATE_OF = {"1": "p1_to_p2", "2": "p2_to_p3", "3": "p3_to_nda", "review": "nda_to_approval"}
STAGE_NAMES = {"1": "Phase 1", "2": "Phase 2", "3": "Phase 3", "review": "the review"}
# A standard FDA review is ten months from filing; a year with the filing's preparation.
REVIEW_YEARS = 1.0


class CostTableError(ValueError):
    """A row of data/development_costs.csv that cannot be read as a sourced figure."""


def costs_table(path=None) -> dict:
    """{(source_id, area, phase, measure): row} from data/development_costs.csv, value as
    a float. A row without a source or a price year, or with a value that is not a
    number, is refused: the whole file is, since a cost view on part of a table would
    silently fall back to another area's rate."""
    source = pathlib.Path(path) if path else COSTS
    out = {}
    with source.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(line for line in handle if not line.lstrip().startswith("#"))
        for number, row in enumerate(reader, start=1):
            row = {k: (v or "").strip() for k, v in row.items()}
            key = (row.get("source_id"), row.get("area"), row.get("phase"),
                   row.get("measure"))
            if not row.get("source") or not row.get("price_year"):
                raise CostTableError(f"row {number} {key}: no source or price year")
            try:
                value = float(row["value"])
                year = int(row["price_year"])
            except (KeyError, TypeError, ValueError):
                raise CostTableError(f"row {number} {key}: value or price year is not a "
                                     f"number") from None
            out[key] = {**row, "value": value, "price_year": year,
                        "n": int(row["n"]) if row.get("n") else None}
    return out


def _figure(table: dict, area: str, phase: str, measure: str) -> dict:
    """Sertkaya's figure for the area, else its All column."""
    return (table.get(("sertkaya2024", area, phase, measure))
            or table[("sertkaya2024", ALL, phase, measure)])


def dimasi_ratio(table: dict) -> dict:
    """{phase: DiMasi's mean phase cost over Sertkaya's All programme cost}."""
    return {phase: table[("dimasi2016", ALL, phase, "phase_mean_musd")]["value"]
            / table[("sertkaya2024", ALL, phase, "programme_oop_musd")]["value"]
            for phase in ("2", "3")}


def cost_area(area: str | None) -> tuple:
    """(Sertkaya's area, how it was read)."""
    mapped = AREA_TO_SOURCE.get(area or "")
    if mapped is None:
        return ALL, (f"{area or 'no area on file'} has no counterpart in Sertkaya, so the "
                     f"All column is used")
    note = AREA_JUDGEMENT.get(area)
    return mapped, (f"{area} read as Sertkaya's {mapped}" + (f": {note}" if note else ""))


def transitions(path=None) -> dict:
    """{(cut, group, transition): pos} from the published report."""
    source = pathlib.Path(path) if path else TRANSITIONS
    out: dict = {}
    if not source.exists():
        return out
    with source.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(line for line in handle
                                  if not line.lstrip().startswith("#")):
            try:
                out[(row["cut"], row["group"], row["transition"])] = float(row["pos"])
            except (KeyError, TypeError, ValueError):
                continue
    return out


@functools.lru_cache(maxsize=1)
def _tables() -> tuple:
    return costs_table(), transitions()


def inputs_for(area: str | None, phase: str | None) -> dict | None:
    """What the tree needs for an asset in ``area`` at ``phase``, read from the published
    tables: each stage from the phase on with its cost in 2018 dollars (point and high),
    its duration in years, and the area's gate odds. None where nothing is left to develop
    (no phase on file, or Phase 4) or the tables cannot be read."""
    first = FIRST_STAGE.get(phase or "")
    if first is None:
        return None
    try:
        table, chain = _tables()
    except (OSError, CostTableError):
        return None
    source_area, area_basis = cost_area(area)
    report = AREA_TO_REPORT.get(area or "") or "All indications"
    try:
        ratio = dimasi_ratio(table)
    except KeyError:
        ratio = {}
    stages = []
    for stage in STAGES[STAGES.index(first):]:
        if stage == "review":
            cost = _figure(table, source_area, "review", "review_oop_musd")
            years = REVIEW_YEARS
            high = cost["value"]
        else:
            try:
                cost = _figure(table, source_area, stage, "programme_oop_musd")
                months = _figure(table, source_area, stage, "duration_months")["value"]
            except KeyError:
                return None
            years = months / 12.0
            high = cost["value"] * ratio.get(stage, 1.0)
        gate = GATE_OF[stage]
        odds = chain.get(("area", report, gate))
        if odds is None:
            odds = chain.get(("area", "All indications", gate))
        if odds is None:
            return None
        stages.append({"stage": stage, "cost_2018": cost["value"], "high_2018": high,
                       "years": years, "gate": gate, "odds": odds})
    return {"stages": stages, "area_basis": area_basis,
            "chain": report if (("area", report, "p3_to_nda") in chain) else
            "All indications",
            "cpi": CPI_2018_TO_2025, "cpi_basis": CPI_BASIS}


def _product(values) -> float:
    out = 1.0
    for v in values:
        out *= v
    return out


def placed(stages: list, pos: float, window: float | None = None) -> list:
    """The stages left once the asset's own odds and its launch date are read. An asset
    has cleared a gate (a positive readout, a filing) and starts at the next stage only
    where both say so: its probability is at or above the geometric midpoint of the chain
    from its stage and the chain from the next, and the time to its forecast launch
    (``window``, in years) is too short to hold the stage. Odds alone cannot say it:
    Vaxcyte's 31-valent vaccine is in Phase 3 at 93% and launches in 2030, with the time
    for its trials. Never past the review."""
    out = list(stages)
    while len(out) > 1:
        here = _product(s["odds"] for s in out)
        nxt = _product(s["odds"] for s in out[1:])
        crowded = window is None or sum(s["years"] for s in out) > window
        if pos >= (here * nxt) ** 0.5 and crowded:
            out = out[1:]
        else:
            break
    return out


def scaled_odds(stages: list, pos: float) -> list:
    """Each remaining gate's odds scaled by one common factor so their product is the
    asset's own probability, each held at or below one; the last gate takes up whatever
    the cap leaves, so the product is exact."""
    if not stages:
        return []
    chain = _product(s["odds"] for s in stages)
    if pos <= 0 or chain <= 0:
        return [0.0 for _ in stages]
    factor = (pos / chain) ** (1.0 / len(stages))
    odds = [min(1.0, s["odds"] * factor) for s in stages]
    before = _product(odds[:-1])
    odds[-1] = min(1.0, pos / before) if before > 0 else 0.0
    return odds


def _spread(amount: float, start: float, end: float, first_year: int) -> dict:
    """{calendar year: share of ``amount``} for spend evenly from ``start`` to ``end``,
    in years after the end of ``first_year - 1``."""
    out: dict = {}
    if amount == 0:
        return out
    if end - start <= 1e-9:
        year = first_year + int(max(start, 0.0))
        out[year] = amount
        return out
    span = end - start
    y = int(start)
    while y < end:
        low, high = max(start, float(y)), min(end, float(y + 1))
        if high > low:
            out[first_year + y] = out.get(first_year + y, 0.0) + amount * (high - low) / span
        y += 1
    return out


def tree(dev: dict, pos: float, launch_year: int, anchor_year: int, *,
         inflation: float = 0.0, usd_per_unit: float | None = 1.0, prep: float = 0.0,
         high: bool = False) -> dict | None:
    """The alive-weighted cost of the stages left, by calendar year, in the asset's
    reporting currency's millions and nominal, before tax.

    {"schedule": {year: expected cost}, "pre_gate": {year: cost before the next gate},
     "post_gate": {year: expected cost after it}, "alive": {year: chance the programme is
     still going at the start of the year, approved or not}, "stages": [...], "basis"}.

    ``prep`` is launch preparation, already in the reporting currency, spent in the year
    before launch at the chance the programme reaches review. None where the launch is
    not after the anchor or no stage is left."""
    # A programme with no chance of approval is not being developed: charging its next
    # stage would let a nil asset's launch year move the company's value (audit W2-03).
    if dev is None or launch_year is None or pos is None or pos <= 0:
        return None
    window = float(launch_year - anchor_year - 1)        # years from the anchor to launch
    if window <= 0:
        return None
    stages = placed(dev["stages"], pos, window)
    odds = scaled_odds(stages, pos)
    rate = (1.0 / usd_per_unit) if usd_per_unit else None
    if rate is None:
        return None
    durations = [s["years"] for s in stages]
    total = sum(durations)
    squeeze = min(1.0, window / total) if total > 0 else 1.0
    end = window
    spans = []
    for duration in reversed(durations):
        length = duration * squeeze
        spans.append((end - length, end))
        end -= length
    spans.reverse()
    first_year = anchor_year + 1
    schedule: dict = {}
    pre: dict = {}
    post: dict = {}
    research: dict = {}
    alive_at = []
    reach = 1.0
    out_stages = []
    for index, (stage, (start, stop)) in enumerate(zip(stages, spans)):
        alive_at.append(reach)
        level = stage["high_2018"] if high else stage["cost_2018"]
        mid = (start + stop) / 2.0
        nominal = level * dev["cpi"] * (1.0 + (inflation or 0.0)) ** max(mid, 0.0) * rate
        expected = nominal * reach
        for year, value in _spread(expected, start, stop, first_year).items():
            schedule[year] = schedule.get(year, 0.0) + value
            research[year] = research.get(year, 0.0) + value
            bucket = pre if index == 0 else post
            bucket[year] = bucket.get(year, 0.0) + value
        out_stages.append({"stage": STAGE_NAMES[stage["stage"]], "from": round(start, 3),
                           "to": round(stop, 3), "cost": nominal, "reach": reach,
                           "odds": odds[index], "published_odds": stage["odds"]})
        reach *= odds[index]
    if prep and launch_year - 1 > anchor_year:
        reach_review = alive_at[-1] if stages and stages[-1]["stage"] == "review" else reach
        year = launch_year - 1
        value = prep * reach_review
        schedule[year] = schedule.get(year, 0.0) + value
        bucket = post if len(stages) > 1 else pre
        bucket[year] = bucket.get(year, 0.0) + value
    alive: dict = {}
    for year in range(first_year, launch_year + 1):
        t = float(year - first_year)
        level = pos
        for (start, stop), weight in zip(spans, alive_at):
            if t < stop:
                level = weight
                break
        alive[year] = level
    basis = (f"{', '.join(s['stage'] for s in out_stages)} at Sertkaya's "
             f"{'high (DiMasi) ' if high else ''}programme cost for the area "
             f"({dev['area_basis']}), {dev['cpi_basis']}, then expected inflation; "
             f"each at the chance the programme reaches it on the {dev['chain']} chain "
             f"scaled to the asset's own {pos:.1%}"
             + ("; compressed to fit the forecast's launch" if squeeze < 1.0 else ""))
    return {"schedule": schedule, "pre_gate": pre, "post_gate": post, "alive": alive,
            # The trials and the review alone, without launch preparation, which is
            # selling: what the company's R&D budget pays for (company_costs).
            "rd_schedule": research,
            "stages": out_stages, "squeeze": squeeze, "basis": basis}


def present_value(schedule: dict, rate: float, base_year: int) -> float:
    """Mid-year discounting from the end of ``base_year``, the engine's convention."""
    return sum(v / (1.0 + rate) ** ((y - base_year) - 0.5) for y, v in schedule.items())
