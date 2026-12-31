"""What sets the level of each part of a product's revenue, as a class a reader can weigh.

The model audit of 2026-12-18 found that a broker's, an aggregator's or the consensus's
figure set the revenue level of about sixty assets (W3-01, W5-02), that the evidence grader
read such a figure as published evidence, and that the rating and the street comparison
then presented the result as the book's own view (W3-02): Intellia's value sat within 0.6%
of the street's target with 72% of it GlobalData's uptake, and Praxis "disagreed" with the
street while its largest asset was valued on Guggenheim's peak. Roadmap R5 tags every part
of every line with what sets its level, so a value resting on the street's own figures is
never read as a view of the street.

Five classes (the audit's, W3_03_provenance.py), by what sets the level of a part: the
approved business or launch peak of a product, each indication layered on it, or each
indication of a product built from patients.

- **A, bottom-up**: patients times price built from a population, the uptake not solved to
  anyone's revenue forecast (a measured capture, an analogue or a judgement), or a marketed
  ceiling sized on a population that binds.
- **B, company guidance**: a binding ceiling, a launch peak or an uptake taken from, or
  solved to, the company's own peak statement or projections.
- **C, broker or consensus**: the same, taken from or solved to a broker, an aggregator
  (GlobalData, Evaluate, Visible Alpha, IQVIA) or consensus, directly or through an
  analogue whose rate was so solved.
- **D, extrapolation**: a filed base grown at a reported or conventional rate, a franchise
  and its reported shares, an opening treated stock, a company line. One year of revenue
  guidance setting the first year's rate stays D: the level after it is the fade.
- **E, proxy**: a placeholder curve, a peak that is an analogue or a judgement rather than
  anyone's forecast, a line the ceiling rule holds (forecast.ceiling_rule), and the
  research programme.

The rules read each driver row's own words, the source and note the evidence grader reads.
A reading in ``data/revenue_provenance.csv`` overrides the rule for one part, with its
reason and the day it was read: the audit's six, and the read of every B and C part when
this was built.

A company's value by class (``split``): each counted line's risked contribution (its rNPV
with its own development added back, since what a revenue level moves is the contribution,
not the development spent to reach it), carried to the price date at the line's own rate
with the cash the balance sheet already holds taken off (forecast_view._redated), and
divided among the parts by the present value of each part's revenue. Development, the
company's own costs and the balance sheet complete it, so the classes, development and
costs add up to the enterprise value at the price date to the cent.

The gate (``GATE``): where the C value is more than a quarter of the size of equity, the
company is not rated and the street's targets are not read against it as a comparison
(reliability.shown, fair_value, street). Below the gate the C value is pushed by the
literature's peak-forecast error (``C_ERROR``) inside the rating's band.
"""

from __future__ import annotations

import csv
import math
import os
import pathlib
import re
import threading

DATA = pathlib.Path(__file__).resolve().parent.parent / "data" / "revenue_provenance.csv"

CLASSES = ("A", "B", "C", "D", "E")
WORDS = {"A": "bottom-up", "B": "company guidance", "C": "broker or consensus",
         "D": "extrapolation", "E": "proxy"}
LONG = {"A": "built bottom-up from patients and price",
        "B": "set by the company's own guidance",
        "C": "set by a broker's, an aggregator's or the consensus's figure",
        "D": "reported revenue grown at a reported or conventional rate",
        "E": "a proxy: a placeholder, a judgement peak, a held line or the research "
             "programme"}

# Above this share of the size of equity a value rests on the street's own figures: no
# rating, and the street's targets are no comparison (roadmap R5).
GATE = 0.25
# The literature's error on consensus peak forecasts, the band the audit pushed C by (Cha,
# Rifai and Sarraf, Nat Rev Drug Discov 12:737, 2013: peak forecasts 58% off at launch,
# 71% a year before; the audit's +-40%, W3-01).
C_ERROR = 0.40

# The audit's patterns (W3_03_provenance.py), ported once. Who published the figure.
BROKER = re.compile(
    r"\b(GlobalData|Evaluate(?:Pharma| Pharma| Omnium| World Preview| Vantage|'s|,)?|"
    r"Visible Alpha|consensus (?:peak|forecast|estimate|risk-adjusted|is)|the consensus|"
    r"analyst consensus|Leerink|Jefferies|TD Cowen|Cowen|Guggenheim|Piper Sandler|"
    r"H\.?\s?C\.? Wainwright|William Blair|\bUBS\b|Bank of America|"
    r"\bBofA\b(?! (?:US|Euro) )|Morgan Stanley|Goldman|JPMorgan|J\.P\. Morgan|Barclays|"
    r"Citigroup|Deutsche Bank|Bernstein|Evercore|\bRBC\b|Wells Fargo|Stifel|\bSVB\b|"
    r"Mizuho|Truist|Raymond James|Needham|Oppenheimer|Cantor|\bBMO\b|Baird|Canaccord|"
    r"Berenberg|Kepler|Redburn|IQVIA, Drugs to Watch|Drugs to Watch|Analysts put|"
    r"analysts? (?:forecast|estimate|expect|see|project)|published peak|"
    r"peak sales potential)", re.I)
# The company's own forecast: peak guidance, management projections, its own stated peak.
GUIDE = re.compile(
    r"(own (?:published )?peak|own peak sales guidance|own figure, filed|'s own figure|"
    r"own guidance|own 20\d\d guidance|FY20\d\d guidance|guides? (?:20\d\d|the|its)|"
    r"management'?s? unaudited prospective|prospective financial information|DEFM14A|"
    r"anticipate peak revenues|peak (?:net )?sales guidance|"
    r"Company continues to anticipate)", re.I)
# A figure the build was solved to, rather than one quoted beside it.
SOLVE = re.compile(r"(solved|calibrat|brings the build|so the build|"
                   r"equals .{0,40}(forecast|figure)|carries .{0,80} to "
                   r"(?:the|Evaluate|GlobalData)|re-solved|reproduce)", re.I)
# A forecast quoted only to compare against: what follows does not set the level.
CROSS = re.compile(r"(cross-check|not relied on|is not support|no (?:verifiable )?"
                   r"(?:independent )?(?:peak )?(?:sales )?forecast|no broker or aggregator|"
                   r"nothing published)", re.I)
PLACEHOLDER = re.compile(r"\bplaceholder\b", re.I)
NOT_A_FORECAST = re.compile(r"(analogue, not a published forecast|"
                            r"judgement, not a published figure)", re.I)
NEAR_TERM_GUIDANCE = re.compile(r"(guides? 20\d\d|own guidance|20\d\d guidance|"
                                r"FY20\d\d guidance|expects total revenue growth)", re.I)

# The notes forecast.build writes where a stated ceiling binds the approved business, and
# where the run rate stood in for a ceiling below it.
_BINDS = "what the ceiling leaves it"
_RUN_RATE_CEILING = "so the run rate is the ceiling"


def _text(row: dict | None) -> str:
    if not row:
        return ""
    return (row.get("source") or "") + " || " + (row.get("note") or "")


def _quote(text: str, match, before: int = 60, after: int = 80) -> str:
    return text[max(0, match.start() - before):match.end() + after].strip()


def peak_class(text: str) -> tuple:
    """(class, why) for a published peak or ceiling: whose figure is it?"""
    if NOT_A_FORECAST.search(text):
        return "E", "a peak that is an analogue or a judgement, not anyone's forecast"
    guide, broker = GUIDE.search(text), BROKER.search(text)
    if guide and (not broker or guide.start() < broker.start()):
        return "B", "the company's own peak or guidance: " + _quote(text, guide)
    if broker:
        return "C", "a broker's, an aggregator's or the consensus's figure: " + _quote(
            text, broker)
    if re.search(r"\bjudg(e)?ment\b", text[:200], re.I):
        return "E", "a ceiling that is a judgement"
    return "A", "a ceiling sized on a population and a price"


def uptake_class(text: str) -> tuple:
    """(class, why) for a penetration row of a part built from patients: A unless the
    sentence that solves the uptake names a broker's or the company's figure as its target.
    A forecast named only as a cross-check sets nothing."""
    if PLACEHOLDER.search(text) and "placeholder for review" in text.lower():
        return "E", "a placeholder curve"
    head = text
    for found in list(CROSS.finditer(head))[::-1]:
        head = head[:found.start()]
    for sentence in re.split(r"(?<=[.;])\s+|\|\|", head):
        if not SOLVE.search(sentence):
            continue
        if BROKER.search(sentence):
            return "C", "uptake solved to a broker's, an aggregator's or the consensus's " \
                        "figure: " + sentence.strip()[:300]
        if GUIDE.search(sentence):
            return "B", "uptake solved to the company's guidance: " + sentence.strip()[:300]
    return "A", None


def _rows_by(rows: list) -> dict:
    """{(indication or "", key): row}, the first row of each (scenario rows are base)."""
    out: dict = {}
    for row in rows or []:
        out.setdefault(((row.get("indication") or ""), row.get("key")), row)
    return out


_lock = threading.Lock()
_held: dict = {}


def readings(path=None) -> dict:
    """{(asset, part): {class, reason, read_on, ticker}} from the register, keyed in lower
    case. A row whose class is not one of ``CLASSES`` is skipped, so a typo cannot tag a
    part with a class nobody defined. Read again only when the file changes."""
    source = pathlib.Path(path) if path else DATA
    try:
        stamp = os.stat(source).st_mtime_ns
    except OSError:
        return {}
    key = str(source)
    with _lock:
        held = _held.get(key)
        if held and held[0] == stamp:
            return held[1]
    out: dict = {}
    with source.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(line for line in handle
                                  if not line.lstrip().startswith("#")):
            cls = (row.get("class") or "").strip().upper()
            asset = (row.get("asset") or "").strip().lower()
            if cls not in CLASSES or not asset:
                continue
            part = (row.get("part") or "base").strip().lower() or "base"
            out[(asset, part)] = {"class": cls, "reason": (row.get("reason") or "").strip(),
                                  "read_on": (row.get("read_on") or "").strip(),
                                  "ticker": (row.get("ticker") or "").strip().upper()}
    with _lock:
        _held[key] = (stamp, out)
    return out


def _marketed_base(built: dict, by: dict) -> tuple:
    """(class, why, driver) for the approved business of a marketed line."""
    rule = built.get("ceiling_rule") or {}
    if rule.get("status") == "held":
        return ("E", "held at %g times its latest run rate by the ceiling rule: no sourced "
                     "ceiling or population build yet" % rule.get("multiple", 2.5),
                "ceiling_rule")
    notes = built.get("notes") or []
    ceiling = by.get(("", "revenue_ceiling_musd"))
    growth = by.get(("", "revenue_growth_pct"))
    growth_text = _text(growth)
    binds = any(_BINDS in n for n in notes)
    replaced = any(_RUN_RATE_CEILING in n for n in notes)
    solved_to_ceiling = bool(re.search(r"solved", growth_text, re.I) and re.search(
        r"(ceiling|peak|Evaluate|GlobalData)", growth_text, re.I))
    # A growth rate solved to carry the line to the stated figure is set by that figure
    # whether or not the ceiling then binds, and whether or not a run rate above it stood
    # in for it: the path reaches the figure by construction. Leqvio's rate is solved to
    # GlobalData's 3,400mm, and a third quarter of 2026 on file as the nine months read as
    # a run rate above it (2026-12-26).
    if ceiling is not None and solved_to_ceiling:
        cls, why = peak_class(_text(ceiling))
        return cls, "growth solved to the ceiling; " + why, "revenue_ceiling_musd"
    # A ceiling that binds sets the level, unless the run rate stood in for it: then what
    # binds is what the product already sells.
    if ceiling is not None and binds and not replaced:
        cls, why = peak_class(_text(ceiling))
        return cls, "the ceiling binds; " + why, "revenue_ceiling_musd"
    broker = BROKER.search(growth_text)
    if broker and SOLVE.search(growth_text):
        return ("C", "growth solved to a broker's, an aggregator's or the consensus's "
                     "figure: " + _quote(growth_text, broker, 40), "revenue_growth_pct")
    near = NEAR_TERM_GUIDANCE.search(growth_text)
    if near:
        return ("D", "reported revenue grown at a rate set for one year by the company's "
                     "guidance, then faded: " + _quote(growth_text, near, 40),
                "revenue_growth_pct")
    return "D", "reported revenue grown at a reported rate", "revenue_growth_pct"


def _weights(built: dict, valuation_year=None) -> dict:
    """{part: value weight} for the parts of one line: the present value at the line's
    rate of each part's share of the revenue after erosion over the forecast, plus its
    share of the terminal value by the final year's mix (the audit's W3_lib.pv_weights).
    Weights of parts worth nothing are nil; the rest sum to one."""
    import forecast
    parts = built.get("components") or []
    years = built.get("years") or []
    dcf = built.get("dcf_years") or []
    revenue = built.get("revenue") or []
    eroded = built.get("revenue_after_loe") or revenue
    rate = built.get("wacc") or 0.0
    if not parts or not years:
        return {}
    index = {y: i for i, y in enumerate(years)}
    window = [y for y in dcf if y in index]
    spans = (forecast.periods_from(window, valuation_year) if valuation_year is not None
             else [j + 0.5 for j in range(len(window))])
    total = {p["part"]: 0.0 for p in parts}
    for year, span in zip(window, spans):
        i = index[year]
        if not revenue[i]:
            continue
        factor = (eroded[i] / revenue[i]) / (1.0 + rate) ** span
        for p in parts:
            total[p["part"]] += p["revenue"][i] * factor
    pnl = built.get("pnl") or []
    if window and built.get("terminal_pv") and pnl:
        i = index[window[-1]]
        last_revenue, last_flow = eroded[i], pnl[-1].get("fcff") or 0.0
        if last_revenue and last_flow > 0 and revenue[i]:
            equivalent = built["terminal_pv"] / (last_flow / last_revenue)
            for p in parts:
                total[p["part"]] += equivalent * p["revenue"][i] / revenue[i]
    positive = sum(v for v in total.values() if v > 0)
    return {k: (max(v, 0.0) / positive if positive else 0.0) for k, v in total.items()}


def parts(rows: list, built: dict, *, asset: str | None = None, valuation_year=None,
          path=None) -> list[dict]:
    """Each part of one built line with its class: [{part, kind, class, words, why, driver,
    weight, read}]. ``read`` is the register's reading where one overrides the rule.

    ``rows`` are the asset's assumption rows (assumptions.rows), ``built`` its
    forecast.build result. A line with no parts (a refused build) has none."""
    comps = built.get("components") or []
    if not comps:
        return []
    by = _rows_by(rows)
    mode = built.get("mode")
    weights = _weights(built, valuation_year)
    by_indication = ((built.get("patients") or {}).get("by_indication") or {})
    register = readings(path)
    out = []
    for comp in comps:
        name, kind = comp["part"], comp.get("kind")
        driver = None
        if kind == "path":
            cls, why, driver = ("E", "a judgement entered year by year (data/sales_paths.csv)",
                                "sales_path")
        elif name == "base" and mode == "marketed":
            cls, why, driver = _marketed_base(built, by)
        elif name == "base" and mode == "franchise":
            cls, why = "D", "a reported franchise and the share path its reported shares set"
        elif name == "base" and mode == "launch":
            row = by.get(("", "peak_revenue_musd"))
            cls, why = peak_class(_text(row)) if row else ("E", "no peak row on file")
            why, driver = "launch peak: " + why, "peak_revenue_musd"
        elif kind == "opening stock":
            cls, why = "D", "the treated stock already on the drug"
        else:
            built_ind = by_indication.get(name) or {}
            if (built_ind.get("curve_basis") or "").startswith("placeholder"):
                cls, why, driver = "E", "a placeholder curve", "penetration_peak_pct"
            elif built_ind.get("basis") == "analyst series":
                row = next((r for r in rows or [] if r.get("key") == "new_patients"
                            and (r.get("indication") or "") == name), None)
                cls, why = uptake_class(_text(row)) if row else ("E", None)
                why = why or "a patient series the analyst typed"
                driver = "new_patients"
            else:
                row = by.get((name, "penetration_peak_pct")) or by.get(
                    ("", "penetration_peak_pct"))
                cls, why = uptake_class(_text(row)) if row else ("A", None)
                why = why or ("an indication layered on the line, built from patients and "
                              "price" if kind == "layer" else "built from patients and price")
                driver = "penetration_peak_pct"
        read = register.get(((asset or "").lower(), name.lower())) if asset else None
        if read:
            cls, why = read["class"], "read on %s: %s" % (read["read_on"] or "file",
                                                           read["reason"])
        out.append({"part": name, "kind": kind, "class": cls, "words": WORDS[cls],
                    "why": why, "driver": driver, "weight": weights.get(name, 0.0),
                    "read": bool(read)})
    return out


def line_mix(line_parts: list) -> dict:
    """{class: weight} for one line, summing to one where it has any weight."""
    mix = {c: 0.0 for c in CLASSES}
    for p in line_parts or []:
        mix[p["class"]] += p.get("weight") or 0.0
    return mix


def split(lines: list, *, streams_today: float, research_today: float,
          costs_today: float, enterprise_today: float, equity: float | None,
          per_share: float | None, streams_c: list | tuple = (),
          streams_e: list | tuple = ()) -> dict:
    """A company's value by class at the price date.

    ``lines`` are [(line, contribution_today, development_today)] for the counted lines,
    each line carrying its ``provenance`` parts. Company lines are D, except the ones in
    ``streams_c``, [(name, value today)] inside ``streams_today``, whose level a broker's or
    an aggregator's figure sets (company_lines ``revenue_class``), and those in ``streams_e``,
    whose sales are a judgement entered year by year (sales_paths.py). The research programme is
    E, and the company's own costs (G&A, growth, the tax adjustment) a bucket of their own;
    they add up with development to ``enterprise_today``, which is checked.
    ``per_share`` turns the filer's millions into the price's units a share."""
    by = {c: 0.0 for c in CLASSES}
    development = 0.0
    parts_c = []
    for line, contribution, dev in lines:
        development += dev
        mix = line_mix(line.get("provenance"))
        weighted = sum(mix.values())
        if not weighted:
            # A line with no parts reads as what its mode is: a launch or a patient build
            # with nothing on file is a proxy, anything else an extrapolation.
            by["D" if line.get("mode") in ("marketed", "franchise") else "E"] += contribution
            continue
        for cls, w in mix.items():
            by[cls] += contribution * w / weighted
        for p in line.get("provenance") or []:
            if p["class"] == "C" and p.get("weight"):
                parts_c.append({"asset_id": line.get("asset_id"), "name": line.get("name"),
                                "part": p["part"], "why": p.get("why"),
                                "value": contribution * p["weight"] / weighted})
    for name, value in streams_c:
        by["C"] += value
        parts_c.append({"asset_id": None, "name": name, "part": "base",
                        "why": "the line's own file says so", "value": value})
    entered = sum(value for _, value in streams_e)
    by["D"] += streams_today - sum(value for _, value in streams_c) - entered
    by["E"] += research_today + entered
    total = sum(by.values()) + development + costs_today
    c_value = by["C"]
    # Measured against the size of equity, so a value below nil whose broker-set part is
    # most of its size is gated like one above. No equity, no value to rate: not gated.
    if equity is None:
        c_share = None
    elif abs(equity) > 0:
        c_share = c_value / abs(equity)
    else:
        c_share = math.inf if c_value > 1e-9 else 0.0
    gated = c_share is not None and c_share > GATE
    parts_c.sort(key=lambda r: -(r["value"] or 0.0))
    return {
        "by_class": by, "development": development, "company_costs": costs_today,
        "enterprise_today": enterprise_today, "unreconciled": total - enterprise_today,
        "c_value": c_value,
        "c_share": c_share if c_share is not None and math.isfinite(c_share) else None,
        "c_per_share": (c_value * per_share) if per_share is not None else None,
        "b_value": by["B"], "gate": GATE, "gated": gated,
        "operating_shares": _shares(by),
        "c_parts": parts_c[:12],
        "basis": ("each counted line's risked contribution (its rNPV with its own "
                  "development added back) carried to the price date at its own rate, "
                  "divided among its parts by the present value of each part's revenue; "
                  "company lines are extrapolation unless their file says a broker's or an "
                  "aggregator's figure sets them, and the research programme a proxy; "
                  "the share is the C value over the size of equity"),
    }


def _shares(by: dict) -> dict:
    """Each class's share of the classes' positive total, for the strip a page draws."""
    positive = sum(v for v in by.values() if v > 0)
    return {c: (max(v, 0.0) / positive if positive else 0.0) for c, v in by.items()}


def gated_share(c_share) -> bool:
    """Whether a recorded or computed C share closes the rating: above ``GATE``."""
    return isinstance(c_share, (int, float)) and not isinstance(c_share, bool) \
        and math.isfinite(c_share) and c_share > GATE


def words(prov: dict | None = None, c_share=None) -> str | None:
    """Why a value resting on the street's figures carries no call and no comparison with
    the street, as a clause to follow "Not rated: "; None where it is not gated. Reads a
    split's ``gated`` and ``c_share``, or a recorded ``c_share`` alone."""
    if prov is not None:
        if not prov.get("gated"):
            return None
        c_share = prov.get("c_share")
    elif not gated_share(c_share):
        return None
    size = ("more than the whole of its equity" if c_share is None or c_share >= 1.0
            else f"{c_share:.0%} of the size of its equity")
    return (f"revenue set by brokers', aggregators' or the consensus's figures carries "
            f"{size}, so a call or a comparison with the street would restate the street's "
            f"own view as the book's (roadmap R5: above {GATE:.0%} the value is no view of "
            "the street)")
