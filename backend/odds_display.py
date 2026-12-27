"""Probabilities as a page prints them: two significant figures, with the sampling
interval the published table's own counts support (roadmap R7, audit W2-10).

Every probability in the book comes from one source, BIO / Informa / QLS 2011-2020:
``data/pos_by_area.csv`` holds the likelihood of approval from each phase and
``data/pos_transitions.csv`` the transitions it is the product of, each with the n the
report prints beside it. Printed to four or eight decimals, a 0.4604 read as known to a
hundredth of a point. It is known to about six points either way: Neurology from Phase 3
rests on 226 Phase 3 transitions and 165 filings.

So a page prints "46% (40-52%)": the figure to two significant figures (``sig2``) and the
95% interval the report's counts allow. Only a figure the published table makes carries
an interval. An interpolated row of ``pos_by_area.csv`` (the combined phases, whose note
says "interpolated") has no n behind it, and an analyst's stated figure, a composite of
factors, the phase ramp or the model's rule after a negative readout are judgements; each
says so instead ("judgement, no sampling interval").

Method. Each transition is Beta(k + 0.5, n - k + 0.5), Jeffreys' prior on k = round(rate
x n) passes in n. A likelihood of approval is the product of the transitions still ahead,
and its interval is the 2.5th and 97.5th percentiles of ``DRAWS`` draws of that product
from one seeded generator (numpy PCG64, ``SEED``), so every run prints the same figures.
Neurology from Phase 3 (0.531 on 226, then 0.867 on 165) reads 39.6% to 52.1%, against
the audit's 39.8% to 52.3% by a normal approximation.

pos_granular's point for a big pharma asset is the geometric mean of the area's chain and
the chain under every cut the asset qualifies for (modality, tumour type, prevalence,
biomarker). Its interval is the geometric mean of each chain's interval ends. The cuts
count the same programmes, so their sampling errors move together; taking them as moving
together is the wider of the readings and claims no precision the cuts do not have.

A regulator's decision is priced on its first cycle (R7, ``approval_tree``): the gate's own
odds are the published NDA/BLA-to-approval rate times CDER's first-cycle share of novel
approvals, 193 of 238 for 2021-2025 (``data/first_cycle_approvals.csv``). The share is a
count as well, so it is drawn as one more step of the product, Beta(193.5, 45.5): the
Neurology filed rate of 0.867 on 165 reads 70% (64-76%) on the first cycle. Odds that are
not the published rate at the book's share (an analyst's PoS, a share of the drug's own,
the model's figure after a negative readout) are the figure they rest on, with no interval.

Stored values keep their full precision and nothing computational changes: this module
describes a figure, it never feeds one.
"""

from __future__ import annotations

import csv
import functools
import math
import pathlib
from decimal import ROUND_HALF_UP, Decimal

DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"
BY_AREA = DATA_DIR / "pos_by_area.csv"
TRANSITIONS = DATA_DIR / "pos_transitions.csv"

DRAWS = 20_000
SEED = 20261224
LEVEL = 0.95
NO_DATA = "no free data"

# The transitions still ahead of an asset at each phase, in order.
CHAIN = ("p1_to_p2", "p2_to_p3", "p3_to_nda", "nda_to_approval")
FROM_PHASE = {"Phase 1": "p1_to_p2", "Phase 2": "p2_to_p3", "Phase 3": "p3_to_nda",
              "Filed": "nda_to_approval"}

KINDS = ("published", "interpolated", "judgement", "stated")
NOTES = {
    "published": "95% sampling interval from the published counts",
    "interpolated": "interpolated, no sampling interval",
    "judgement": "judgement, no sampling interval",
    "stated": "stated, no sampling interval",
}
UNCOMPUTED = "published, no interval computed"
# A regulator's decision's own odds (R7), as forecast_view.decision_evidence labels them.
FIRST_CYCLE = "first cycle"
FIRST_CYCLE_NOTE = ("95% sampling interval from the published counts and CDER's "
                    "first-cycle record")


# --- formatting ---------------------------------------------------------------------
def _digits(exact: Decimal) -> str:
    """A non-negative decimal to two significant figures, as text: 46, 5.3, 0.71, 100."""
    if exact == 0:
        return "0"
    magnitude = exact.adjusted()
    places = 1 - magnitude
    rounded = exact.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    if rounded.adjusted() > magnitude:
        # 9.96 rounds to 10.0, an order up, where two figures leave no decimal.
        places -= 1
        rounded = exact.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    return f"{rounded:.{max(places, 0)}f}"


def sig2(p, missing: str = NO_DATA, unit: str = "%") -> str:
    """A probability as a percent to two significant figures: "46%", "87%", "5.3%",
    "0.71%", "100%", "0%". ``missing`` stands in for a figure that is not there."""
    if p is None or isinstance(p, bool):
        return missing
    try:
        value = float(p)
    except (TypeError, ValueError):
        return missing
    if math.isnan(value) or math.isinf(value):
        return missing
    # From the shortest decimal that names the float, so 0.575 reads 58, not 57.
    percent = Decimal(repr(value)) * 100
    text = _digits(abs(percent))
    if text == "0" or not text.strip("0."):
        return "0" + unit
    return ("−" if percent < 0 else "") + text + unit


def interval_text(interval) -> str | None:
    """"40-52%" for an interval, both ends to two significant figures."""
    if not interval or len(interval) != 2 or None in interval:
        return None
    return f"{sig2(interval[0], unit='')}-{sig2(interval[1], unit='')}%"


# --- the published table --------------------------------------------------------------
def _rows(path: pathlib.Path) -> list:
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(line for line in handle if not line.startswith("#")))


@functools.lru_cache(maxsize=None)
def transitions() -> dict:
    """{(cut, group, transition): (rate, n)} from ``data/pos_transitions.csv``."""
    out = {}
    for r in _rows(TRANSITIONS):
        try:
            out[(r["cut"], r["group"], r["transition"])] = (float(r["pos"]), int(r["n"]))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _n(text: str | None) -> int | None:
    digits = "".join(ch for ch in str(text or "") if ch.isdigit())
    return int(digits) if digits else None


@functools.lru_cache(maxsize=None)
def by_area() -> dict:
    """{(area, phase): {pos, n, interpolated, note}} from ``data/pos_by_area.csv``. A row
    is interpolated where its note says so; such a row carries no n."""
    out = {}
    for r in _rows(BY_AREA):
        try:
            pos = float(r["pos"])
        except (KeyError, TypeError, ValueError):
            continue
        note = r.get("note") or ""
        out[(r["area"], r["phase"])] = {
            "pos": pos, "n": _n(r.get("sample_size")),
            "interpolated": "interpolated" in note.lower(), "note": note}
    return out


def _report_area(area: str | None) -> str:
    """The report's area for this model's (pos_granular's map); All indications where the
    report has none, as the table itself reads."""
    if area in (None, "", "All indications", "all indications"):
        return "All indications"
    from pos_granular import AREA_TO_REPORT
    return AREA_TO_REPORT.get(area, "All indications")


@functools.lru_cache(maxsize=4096)
def chain_interval(steps: tuple, level: float = LEVEL) -> tuple | None:
    """The ``level`` interval of a product of published rates, ``steps`` being ((rate, n),
    ...). Each rate is Beta(k + 0.5, n - k + 0.5) with k = round(rate x n); the product
    is drawn ``DRAWS`` times from one generator seeded ``SEED``."""
    try:
        steps = tuple((float(rate), int(n)) for rate, n in steps)
    except (TypeError, ValueError):
        return None
    if not steps or any(n <= 0 or not 0.0 <= rate <= 1.0 for rate, n in steps):
        return None
    import numpy as np
    rng = np.random.Generator(np.random.PCG64(SEED))
    product = np.ones(DRAWS)
    for rate, n in steps:
        k = min(max(round(rate * n), 0), n)
        product *= rng.beta(k + 0.5, n - k + 0.5, DRAWS)
    tail = (1.0 - level) / 2.0 * 100.0
    low, high = np.percentile(product, [tail, 100.0 - tail])
    return float(low), float(high)


def _chain_steps(group: str, gates: tuple, cut: str = "area") -> tuple | None:
    table = transitions()
    steps = []
    for gate in gates:
        row = table.get((cut, group, gate))
        if row is None:
            return None
        steps.append(row)
    return tuple(steps)


def loa_interval(area: str | None, phase: str | None) -> tuple | None:
    """The 95% interval of the likelihood of approval from ``phase`` for ``area`` (this
    model's vocabulary), or None where the phase has no published chain."""
    first = FROM_PHASE.get(phase or "")
    if not first:
        return None
    gates = CHAIN[CHAIN.index(first):]
    steps = _chain_steps(_report_area(area), gates) or _chain_steps("All indications", gates)
    return chain_interval(steps) if steps else None


def _geometric(values: list) -> float:
    return math.exp(sum(math.log(max(v, 1e-12)) for v in values) / len(values))


def _central(intervals: list) -> tuple | None:
    """The interval of a geometric mean of chains whose errors move together: the
    geometric mean of each end. None where any chain has no interval."""
    if not intervals or any(i is None for i in intervals):
        return None
    return (_geometric([i[0] for i in intervals]), _geometric([i[1] for i in intervals]))


def placement_interval(placement: dict | None) -> tuple | None:
    """The interval of pos_granular's point: the area chain it carries and every cut it
    took, each over the same gates. None after a negative readout, where the point is the
    model's rule rather than a published rate."""
    if not placement or placement.get("stage") in ("mixed", "negative"):
        return None
    chain = placement.get("chain") or []
    if not chain:
        return None
    gates = tuple(step.get("gate") for step in chain)
    try:
        intervals = [chain_interval(tuple((step["pos"], step["n"]) for step in chain))]
    except (KeyError, TypeError):
        return None
    for cut in placement.get("cuts") or []:
        steps = _chain_steps(cut.get("group") or "", gates, cut.get("cut") or "")
        intervals.append(chain_interval(steps) if steps else None)
    return _central(intervals)


@functools.lru_cache(maxsize=None)
def first_cycle_step() -> tuple | None:
    """CDER's first-cycle share as a published step, (share, approvals): 193 of 238 novel
    approvals for 2021-2025 (approval_tree.first_cycle_record), drawn like a transition.
    None where the record cannot be read."""
    try:
        import approval_tree
        record = approval_tree.first_cycle_record()
    except (ImportError, OSError, ValueError, KeyError):
        return None
    return (record["first_cycle"] / record["approvals"], record["approvals"])


def _gate_read(gate: str | None, placement: dict | None = None, area: str | None = None,
               extra: tuple = ()) -> tuple | None:
    """(rate, interval) of one published gate rate: the placement's first gate and every
    cut's at that gate, whose geometric mean pos_granular's split takes, else the area's
    transition. Each chain is drawn with the ``extra`` steps beside its own. None where
    the gate is not a transition of the table."""
    if gate not in CHAIN:
        return None
    extra = tuple(extra)
    chain = (placement or {}).get("chain") or []
    first = chain[0] if chain else {}
    if (placement and placement.get("stage") not in ("mixed", "negative")
            and first.get("gate") == gate and first.get("n")):
        rows = [(first["pos"], first["n"])] + [
            transitions().get((cut.get("cut") or "", cut.get("group") or "", gate))
            for cut in placement.get("cuts") or []]
        intervals = [chain_interval((row,) + extra) if row else None for row in rows]
        rate = _geometric([row[0] for row in rows]) if all(rows) else None
        return rate, _central(intervals)
    row = (transitions().get(("area", _report_area(area), gate))
           or transitions().get(("area", "All indications", gate)))
    return (row[0], chain_interval((row,) + extra)) if row else None


def gate_interval(gate: str | None, placement: dict | None = None,
                  area: str | None = None, extra: tuple = ()) -> tuple | None:
    """The interval of one published gate rate: the area's transition and every cut's at
    that gate, whose geometric mean pos_granular's split takes. ``extra`` are published
    steps ((rate, n), ...) the odds are that rate times: CDER's first-cycle share for a
    regulator's decision. Each chain draws them alongside its own."""
    read = _gate_read(gate, placement, area, extra)
    return read[1] if read else None


# --- the description --------------------------------------------------------------------
def _shown(p, kind: str, interval=None, note: str | None = None) -> dict:
    """{display, short, interval, kind, note} for one figure. ``note`` says what a
    published figure's interval is drawn from, where it is more than the table."""
    if p is None:
        return {"display": NO_DATA, "short": NO_DATA, "interval": None, "kind": None,
                "note": None}
    point = sig2(p)
    if kind != "published":
        return {"display": f"{point} ({NOTES[kind]})", "short": point, "interval": None,
                "kind": kind, "note": NOTES[kind]}
    span = interval_text(interval)
    if span is None:
        return {"display": f"{point} ({UNCOMPUTED})", "short": point, "interval": None,
                "kind": "published", "note": UNCOMPUTED}
    return {"display": f"{point} ({span})", "short": f"{point} ({span})",
            "interval": [round(interval[0], 4), round(interval[1], 4)],
            "kind": "published", "note": note or NOTES["published"]}


def _close(a, b, tol: float = 5e-4) -> bool:
    return a is not None and b is not None and abs(float(a) - float(b)) <= tol


def describe(pos, basis_text: str | None = None, area: str | None = None,
             phase: str | None = None, placement: dict | None = None) -> dict:
    """A likelihood of approval as a page prints it.

    {display, short, interval, kind, note}: ``display`` is "46% (40-52%)" for a figure
    the published table makes and "65% (judgement, no sampling interval)" for one it does
    not; ``short`` drops the words; ``interval`` is [low, high] or None; ``kind`` is one
    of KINDS. ``basis_text`` is the forecast's pos_basis, ``placement`` pos_granular's
    placement where the figure is its point."""
    if pos is None:
        return _shown(None, "judgement")
    low = (basis_text or "").strip().lower()
    if low == "stated":
        return _shown(pos, "stated")
    if low == "composite factors" or low.startswith(("phase default", "nil")):
        return _shown(pos, "judgement")
    if placement and placement.get("pos") is not None and _close(placement["pos"], pos, 5e-5):
        if placement.get("stage") in ("mixed", "negative"):
            return _shown(pos, "judgement")
        return _shown(pos, "published", placement_interval(placement))
    key = "All indications" if "all indications" in low else (area or "All indications")
    row = by_area().get((key, phase or "")) or by_area().get(("All indications", phase or ""))
    if row and (low.startswith("published likelihood of approval")
                or (not low and _close(row["pos"], pos))):
        if row["interpolated"] or not row["n"]:
            return _shown(pos, "interpolated")
        if _close(row["pos"], pos):
            return _shown(pos, "published", loa_interval(key, phase))
    return _shown(pos, "judgement")


def describe_gate(p, gate: str | None = None, area: str | None = None,
                  evidence: str | None = None, placement: dict | None = None,
                  stated_legs: bool = False, published: float | None = None) -> dict:
    """A gate's odds as a page prints them, in the shape ``describe`` gives.

    Published where the odds are the placement's first gate (``evidence`` "published"),
    with that gate's interval. Odds read off stated legs, or implied by a stated
    probability, are the analyst's (stated); odds left over after a negative readout are
    the model's rule (judgement). With no evidence named, published only where the odds
    are the area's own transition. A regulator's decision's odds (``evidence`` "first
    cycle") are ``published``, the gate's published rate, times CDER's first-cycle share:
    see ``first_cycle``."""
    if p is None:
        return _shown(None, "judgement")
    if stated_legs:
        return _shown(p, "stated")
    if evidence == FIRST_CYCLE:
        return first_cycle(p, gate, area, placement, published)
    if evidence == "implied":
        mixed = bool(placement and placement.get("stage") == "mixed")
        return _shown(p, "judgement" if mixed else "stated")
    if evidence == "published":
        return _shown(p, "published", gate_interval(gate, placement, area))
    if evidence is None and gate in CHAIN:
        row = (transitions().get(("area", _report_area(area), gate))
               or transitions().get(("area", "All indications", gate)))
        if row and _close(row[0], p):
            return _shown(p, "published", chain_interval((row,)))
    return _shown(p, "judgement")


def first_cycle(p, gate: str | None = None, area: str | None = None,
                placement: dict | None = None, published: float | None = None) -> dict:
    """A regulator's decision's own odds as a page prints them (R7): approval on the
    first cycle, the gate's published rate ``published`` times CDER's first-cycle share.
    Where the odds are exactly that, both factors are counts and the interval is the
    product's, the share drawn beside the draws of the rate itself: the placement's gate
    and cuts where they make it (``gate_interval``), else the area transition whose rate
    it is. Odds that are not (an analyst's PoS, a drug's own share) are the analyst's,
    and after a negative readout the model's rule; neither has an interval."""
    step = first_cycle_step()
    if (published is not None and step is not None
            and _close(p, float(published) * step[0], 5e-5)):
        read = _gate_read(gate, placement, area, extra=(step,))
        if read and _close(read[0], published, 5e-5):
            return _shown(p, "published", read[1], note=FIRST_CYCLE_NOTE)
        # The placement or area given does not make this rate: the table row that does.
        rate = _published_rate(float(published), gate)
        return _shown(p, "published", chain_interval((rate, step)) if rate else None,
                      note=FIRST_CYCLE_NOTE)
    mixed = bool(placement and placement.get("stage") == "mixed")
    return _shown(p, "judgement" if mixed else "stated")


def bare(p) -> dict:
    """A figure to two significant figures with nothing said of its interval: what a page
    prints where the description itself could not be made."""
    point = sig2(p)
    return {"display": point, "short": point, "interval": None, "kind": None, "note": None}


def text(odds: dict | None) -> str:
    """The display string of a description, or "no free data"."""
    return (odds or {}).get("display") or NO_DATA


def legs_odds(row: dict) -> float | None:
    """A gate's odds: its p_gate, else read off its legs where p_gate is null (a stated-leg
    gate), pos_now = p x success + (1 - p) x failure, as the call log reads them."""
    if row.get("p_gate") is not None:
        return float(row["p_gate"])
    now, win, lose = row.get("pos_now"), row.get("pos_success"), row.get("pos_failure")
    if None in (now, win, lose) or win == lose:
        return None
    p = (now - lose) / (win - lose)
    return p if 0.0 <= p <= 1.0 else None


def _published_rate(p: float, gate: str | None) -> tuple | None:
    """The published area transition a layer's or a scenario's odds were read from: All
    indications first, then any area whose rate it is."""
    table = transitions()
    first = table.get(("area", "All indications", gate or ""))
    if first and _close(first[0], p):
        return first
    return next((row for (cut, _group, g), row in sorted(table.items())
                 if cut == "area" and g == gate and _close(row[0], p)), None)


def gate_fields(row: dict | None, area: str | None = None,
                placement: dict | None = None) -> dict:
    """The display fields set beside a gate's floats, for a verdict's gate or a priced
    stake: ``p_gate_odds`` (the description), ``p_gate_display`` and the legs to two
    significant figures. The floats themselves are never touched."""
    row = row or {}
    p = legs_odds(row)
    basis = row.get("legs_basis")
    evidence = (row.get("evidence") or {}).get("p_gate") if isinstance(
        row.get("evidence"), dict) else None
    if basis == "stated":
        odds = describe_gate(p, row.get("gate"), area, stated_legs=True)
    elif (basis == "indication layer" and p is not None
          and row.get("gate") == "nda_to_approval"):
        # A regulator's decision on a layer: the odds the value carries it at times
        # CDER's first-cycle share. Published where those odds are a filing rate of the
        # table, else the research's own figure with no sampling interval.
        held, step = row.get("layer_value_odds"), first_cycle_step()
        rate = _published_rate(float(held), "nda_to_approval") if held is not None else None
        odds = (_shown(p, "published", chain_interval((rate, step)), note=FIRST_CYCLE_NOTE)
                if rate and step and _close(p, float(held) * step[0], 5e-5)
                else _shown(p, "judgement"))
    elif basis in ("indication layer", "scenario") and p is not None:
        # A layer's odds are the value's own over what the gate leaves, so they sit a
        # rounding away from the published rate the research wrote them from (0.557 for
        # 0.636 x 0.875): the gate names that rate and its row gives the interval.
        named = row.get("p_gate_published")
        rate = _published_rate(float(named) if named is not None
                               and abs(float(named) - p) <= 2e-3 else p, row.get("gate"))
        odds = (_shown(p, "published", chain_interval((rate,))) if rate
                else _shown(p, "judgement"))
    else:
        if evidence is None and row.get("p_gate_published") is not None and _close(
                row.get("p_gate_published"), p, 5e-5):
            evidence = "published"
        odds = describe_gate(p, row.get("gate"), area, evidence, placement,
                             published=row.get("p_gate_published"))
    return {"p_gate_odds": odds, "p_gate_display": odds["display"],
            "pos_now_display": sig2(row.get("pos_now")),
            "pos_success_display": sig2(row.get("pos_success")),
            "pos_failure_display": sig2(row.get("pos_failure"))}
