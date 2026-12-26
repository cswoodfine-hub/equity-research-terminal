"""What happens when several assets are each given the whole of the same patient pool.

``forecast.build`` values one asset at a time, which is right for almost everything and
wrong for a crowded indication. The pool identity in ``derive_new_patients`` starts from
the prevalence, takes this drug's share of it, and depletes the pool by this drug's
patients alone. Run eight times for eight competitors it hands each of them a private
copy of the same population.

Obesity is where that bites. Eight modelled assets share one pool of 107,592,242 US
adults, and the sum of what they claim is not checked anywhere, because nothing in the
engine sees more than one asset. Measured on the book as it stands, the eight together
start 29.8mm patients in 2045, 27.7% of the pool in a single year, and hold a treated
stock of 45.8mm, 42.6% of every obese adult in the United States. That is before the
marketed incumbents, which treat perhaps 7 to 8% of the same pool today and are modelled
separately off their own reported revenue.

This module does not decide how large the class will get. No free source publishes that,
and inventing one would be the fabrication this repository forbids. It does something
narrower and defensible: it runs the same identity once over one shared pool instead of
once per asset, so the population is depleted a single time. Each analyst's curve keeps
its shape and its size relative to the others; what goes is the arithmetic in which one
patient is available to eight drugs at once.

Where the claims exceed what is left in a year, every claimant is scaled by the same
factor. That is the neutral rule: it expresses that the pool ran out, not a view about
which competitor wins, which would be a judgement and is not one this module is entitled
to make.

The module reports rather than mutates. ``solve`` returns each asset's crowded and
uncrowded series and the ratio between them, so the cost of the correction can be read
before it is taken.

A rival counts in proportion to its odds of reaching the market. An asset's forecast is
its success case, which rNPV then risks by its own probability; in that case its rivals
are still uncertain, so each takes patients at its own probability rather than in full.
Crowding on unrisked curves charged Vertex's VX-670 the whole of Dyne's DYNE-101, a launch
the engine itself prices at 0.46. Where every claimant is certain the rule is the old one.

Since 2026-12-09 (step 8 of docs/plans/2026-12-08-news-to-valuation.md) the groups reach
beyond obesity (migration 130: lung cancer, lipoprotein(a), painful diabetic neuropathy,
transthyretin amyloidosis, Alzheimer's), every figure two or more claimants in a group
share is a pool of its own rather than only the one most of them share, and each
claimant's order of entry is reported, with a hook (order_of_entry.py, on unless switched off)
that lets it split a short year.

THE MARKETED INCUMBENTS (2026-12-26, roadmap R5, audit W3-05). The modelled obesity and
incretin class reached $314bn unrisked in 2035 with nothing checking the total, because
the incumbents stood outside the pool. They join it now. Each marketed incretin listed in
``data/pool_incumbents.csv`` holds a stock of patients each year: its US revenue, as its
own forecast carries it with its layers left out (a layer on its own population is a
claimant already), over a net price a patient-year sourced in the register, times the share
of its patients who belong to the pool (a diabetes brand's patients with obesity). Those
patients are out of the untreated pool the pipeline draws on. An incumbent with no
sourced price stays out, and the register says why. Its stock is the analyst's forecast,
so the pool changes it only in a year the claims run past what is left, when it is cut by
the same factor as everyone else (``incumbent_kept``); no book has had such a year yet.

Two rules changed with it, because without them the incumbents raised the class instead
of bounding it (measured on the 2026-12-26 book, +1.4% in 2035):

- The factor a claimant keeps was its crowded peak over its uncrowded peak. The obesity
  pipeline peaks in the 2040s, after tirzepatide and semaglutide lose US exclusivity and
  their patients are back in the pool, so the years the incumbents crowd never set it. It
  is now the crowded starts over the uncrowded, year by year, each year weighted by the
  claimant's own discount rate: the share of its forecast's value the shared pool leaves
  it. The peak ratio is still reported, as ``peak_ratio``.
- Nobody on drug left the population, and the untreated pool refilled to the full
  prevalence whatever was on drug, so a stock on drug was extra people. Where a pool has
  an exit (a carryover between nought and one: an inferred or stated exit, such as death),
  the treated now leave at the same rate as the untreated, so the untreated pool is the
  population less everyone on drug. A line of therapy (carryover nought, the year's
  diagnoses) and a closed pool (carryover one, no exit) are as before.

Zepbound's capture anchor, the base of most obesity penetrations, is measured against the
same pool (capture_anchor.py, ``pool="shared"``), so "parity with Zepbound" stays parity.
"""

from __future__ import annotations

import copy
import csv
import pathlib

import db
import epidemiology
import forecast

# Funnel factors the pool identity multiplies through, in the engine's own order.
_FUNNEL = ("diagnosed_pct", "referred_pct", "payer_approved_pct", "accepts_pct")


def _inputs(scalars: dict) -> dict | None:
    """The pool identity's inputs for one asset, or None where it has no funnel."""
    need = ("prevalence", "eligible_pct", "incidence", "penetration_peak_pct",
            "ramp_midpoint_year", "ramp_steepness")
    if any(scalars.get(k) is None for k in need):
        return None
    funnel = 1.0
    for key in _FUNNEL:
        if scalars.get(key) is not None:
            funnel *= scalars[key]
    multiple = 1.0 + (scalars.get("exus_multiple") or 0.0)
    return {"prevalence": scalars["prevalence"], "eligible_pct": scalars["eligible_pct"],
            "incidence": scalars["incidence"], "peak": scalars["penetration_peak_pct"],
            "midpoint": scalars["ramp_midpoint_year"],
            "steepness": scalars["ramp_steepness"], "funnel": funnel,
            "multiple": multiple,
            "carryover": scalars.get("untreated_carryover_pct")}


def _pool_rule(claim: dict) -> tuple[float, float]:
    """(carryover, opening pool) for a claimant, by the rule forecast.py applies.

    The answer is forecast.pool_rule's, not a copy of it. A seed can state its carryover.
    Where it does not, a pool stated equal to its own inflow is the year's diagnoses, how
    every cancer line and the COPD rows are written, so nothing carries into the next year
    and there is no opening stock on top of the first year's diagnoses; a pool with an
    inflow loses patients as fast as it gains them; a pool with none keeps them all. When
    the two copies of this rule disagreed, reading a missing carryover as 1.0 here where
    the engine read it as 0 crowded felcorekibart and lunsekimig by 5% and 7% on a pool
    the engine never lets run short.
    """
    carry, opening, _basis = forecast.pool_rule(
        claim["prevalence"], claim["incidence"], claim.get("carryover"))
    return carry, (claim["prevalence"] if opening else 0.0)


# Everything the pool identity needs, and where the engine reads each from. Pool factors
# are per indication; the rest are asset-level scalars.
_PER_INDICATION = ("prevalence", "eligible_pct", "incidence", "penetration_peak_pct",
                   "ramp_midpoint_year", "ramp_steepness", "untreated_carryover_pct",
                   "exus_multiple") + _FUNNEL
_PER_ASSET = ("discontinuation_pct", "forecast_start_year")


def group_of(conn, indication_id: int) -> str:
    """The population an indication belongs to. Its own id where it is in no group, so
    an indication nobody has grouped competes only with itself."""
    row = conn.execute(
        """SELECT g.group_key FROM indication_groups g
             JOIN indications i ON i.name = g.indication_name
            WHERE i.id = ?""", (indication_id,)).fetchone()
    return row["group_key"] if row else f"indication:{indication_id}"


def claimants(conn, indication_id: int, scenario: str = "base") -> list[dict]:
    """Every modelled asset drawing on the same population, with the inputs it draws with.

    Keyed on the asset-indication pair, through ``indication_groups`` so that one
    population written under several names is one population. It used to match on an
    identical prevalence figure, which worked by luck: the obesity assets happen to carry
    the same CDC row to the digit. Two drugs treating one disease from differently
    sourced prevalence rows would not have pooled, and two treating different diseases
    whose populations round the same way would.

    Reads the rows directly rather than through ``assumptions.load``. That is deliberate
    and load-bearing: load applies the crowding factor this module computes, so going
    through it here would be a cycle, and the ratio has to be derived from what each
    analyst wrote rather than from an already-adjusted number.
    """
    group = group_of(conn, indication_id)
    members = [r["id"] for r in conn.execute(
        """SELECT i.id FROM indication_groups g
             JOIN indications i ON i.name = g.indication_name
            WHERE g.group_key = ?""", (group,))]
    if not members:
        members = [indication_id]
    marks = ",".join("?" * len(members))
    # A claimant is an asset that draws a share of the pool, which is what a penetration
    # says. It used to be an asset that STATED the pool, and those are no longer the same
    # thing: data/epidemiology.csv now carries obesity, non-small-cell lung carcinoma and
    # IgA nephropathy, and an asset that takes its prevalence from there rather than
    # writing its own would have been invisible here and claimed an uncrowded share of a
    # population eight other drugs are already rationed on.
    rows = conn.execute(
        f"""SELECT DISTINCT s.asset_id, s.indication_id, a.generic_name, c.ticker
              FROM assumptions s
              JOIN assets a ON a.id = s.asset_id
              JOIN companies c ON c.id = a.owner_company_id
             WHERE s.key = 'penetration_peak_pct' AND s.scenario = ?
               AND s.indication_id IN ({marks})
             ORDER BY c.ticker, a.generic_name""", (scenario, *members)).fetchall()
    out = []
    for row in rows:
        per_ind = {r["key"]: (r["value"] if r["value"] is not None else r["text_value"])
                   for r in conn.execute(
            "SELECT key, value, text_value FROM assumptions WHERE asset_id = ? AND indication_id = ?"
            "   AND scenario = ? AND year IS NULL",
            (row["asset_id"], row["indication_id"], scenario))}
        # The pool from the disease file where the asset states none, per figure, which is
        # what assumptions.load does. Its own row still wins, so a deliberate narrower
        # population is kept.
        disease = conn.execute("SELECT name FROM indications WHERE id = ?",
                               (row["indication_id"],)).fetchone()
        filled = epidemiology.for_indication(disease["name"]) if disease else None
        for field in ("prevalence", "incidence"):
            if per_ind.get(field) is None and filled and filled.get(field) is not None:
                per_ind[field] = filled[field]
        per_asset = {r["key"]: (r["value"] if r["value"] is not None else r["text_value"])
                     for r in conn.execute(
            "SELECT key, value, text_value FROM assumptions WHERE asset_id = ? AND indication_id IS"
            "  NULL AND scenario = ? AND year IS NULL", (row["asset_id"], scenario))}
        got = _inputs(per_ind)
        if not got:
            continue
        name = conn.execute("SELECT name FROM indications WHERE id = ?",
                            (row["indication_id"],)).fetchone()
        out.append({"asset_id": row["asset_id"], "name": row["generic_name"],
                    "ticker": row["ticker"], "indication": name["name"] if name else None,
                    "indication_id": row["indication_id"],
                    "start": per_asset.get("forecast_start_year"),
                    "stop": claimant_stop(per_asset, per_ind),
                    "pos": claimant_pos(conn, row["asset_id"], per_asset),
                    "rate": claimant_rate(per_asset), **got})
    return out


def claimant_rate(per_asset: dict):
    """The discount rate a claimant's own rows give (forecast.wacc), which weights its
    crowded years as its value does. None where the rows give none; its years then weigh
    alike. Read off the rows as written: the loader swaps in the live ten-year yield and
    cost of debt, which moves a weight by a hair and the factor by less."""
    nums = {k: v for k, v in per_asset.items() if isinstance(v, (int, float))}
    try:
        rate, _basis = forecast.wacc(nums)
    except Exception:                       # noqa: BLE001 - a weight, never a refusal
        return None
    return rate if rate is not None and rate > -1.0 else None


# The marketed incumbents of each pool and the price that turns their revenue into
# patients, with sources (see the module docstring).
REGISTER = pathlib.Path(__file__).resolve().parent.parent / "data" / "pool_incumbents.csv"


def _register_stamp(path: pathlib.Path | None = None):
    """The register's modification time, so an edit to it is a new solve."""
    try:
        return (path or REGISTER).stat().st_mtime_ns
    except OSError:
        return 0


def incumbent_rows(path: pathlib.Path | None = None) -> list[dict]:
    """Every row of the register, a price of None where it states none (a product with no
    sourced price stays out of the pool, and ``note`` and ``price_source`` say why)."""
    target = path or REGISTER
    if not target.exists():
        return []
    with target.open(newline="", encoding="utf-8") as handle:
        lines = [line for line in handle if line.strip() and not line.startswith("#")]
    out = []
    for row in csv.DictReader(lines):
        def num(key):
            text = (row.get(key) or "").strip()
            try:
                return float(text) if text else None
            except ValueError:
                return None
        out.append({"group_key": (row.get("group_key") or "").strip(),
                    "ticker": (row.get("ticker") or "").strip().upper(),
                    "brand": (row.get("brand") or "").strip(),
                    "label": (row.get("label") or "").strip(),
                    "price": num("net_price_usd"),
                    "price_basis": (row.get("price_basis") or "").strip(),
                    "price_source": (row.get("price_source") or "").strip(),
                    # The share of its patients who belong to the pool: a diabetes brand's
                    # patients with obesity (2026-12-26). One where a row states none.
                    "pool_share": 1.0 if num("pool_share") is None else num("pool_share"),
                    "pool_share_source": (row.get("pool_share_source") or "").strip(),
                    "stop": num("stopping_pct"),
                    "stop_source": (row.get("stopping_source") or "").strip(),
                    "note": (row.get("note") or "").strip()})
    return out


def incumbent_asset(conn, ticker: str, brand: str) -> int | None:
    """The asset a register row names: the filer's product of that brand, matched on brand
    and never on generic (Mounjaro and Zepbound are one molecule, two products)."""
    row = conn.execute(
        """SELECT a.id FROM assets a JOIN companies c ON c.id = a.owner_company_id
            WHERE UPPER(c.ticker) = ? AND LOWER(TRIM(a.brand_name)) = LOWER(?)
            ORDER BY a.is_marketed DESC, a.id LIMIT 1""", (ticker.upper(), brand)).fetchone()
    return row["id"] if row else None


def _usd_per_unit(conn, asset_id: int) -> float | None:
    import capture_anchor
    return capture_anchor.usd_per_unit(conn, asset_id)


def base_us_revenue(conn, asset_id: int, scenario: str = "base") -> dict | None:
    """{year: US revenue in millions of dollars} of a marketed product's approved business,
    from its own forecast with its unapproved layers left out, and the year before the
    forecast from what it reported. None where the product cannot be built.

    The layers come out because each sits on a population of its own and is a claimant
    there already (Zepbound's and Foundayo's paediatric layers). A franchise ceiling is
    the line with its layers inside it, so without them the approved business is held to
    what the layers leave of it, as the engine holds it. The US part is the line less
    every region split off it at its filed share, each after its own loss of exclusivity.
    """
    import assumptions
    try:
        inputs = assumptions.load(conn, asset_id, scenario)
        full = forecast.build(inputs)
    except Exception:                       # noqa: BLE001 - a product that cannot be built
        return None                         # stays out of the pool, and is named so
    layer_peak = full.get("layer_peak") or 0.0
    built = full
    if layer_peak:
        bare = copy.deepcopy(inputs)
        bare["indications"] = [e for e in bare.get("indications") or []
                               if e.get("approved") is not False]
        scalars = bare.get("scalars") or {}
        ceiling = scalars.get("revenue_ceiling_musd")
        scope = (scalars.get("revenue_ceiling_scope") or "franchise").strip().lower()
        if ceiling is not None and scope != "approved":
            run_rate, _label = forecast.latest_run_rate(inputs.get("actuals"))
            top = max(ceiling, run_rate) if run_rate is not None else ceiling
            scalars["revenue_ceiling_musd"] = max(0.0, top - layer_peak)
            scalars["revenue_ceiling_scope"] = "approved"
        try:
            built = forecast.build(bare)
        except Exception:                   # noqa: BLE001
            return None
    usd = _usd_per_unit(conn, asset_id)
    if not usd:
        return None
    regions = built.get("regions") or []
    out = {}
    for i, year in enumerate(built["years"]):
        total = built["revenue_after_loe"][i]
        split = sum((r.get("revenue_after_loe") or [0.0] * (i + 1))[i] for r in regions)
        out[int(year)] = max(0.0, total - split) * usd
    first = min(out) if out else None
    us_share = built.get("us_share")
    us_share = 1.0 if us_share is None else us_share
    if first is not None:
        # The years before the forecast, from what the product reported, at the filed US
        # share; a year it did not sell in is absent, and absent is nought.
        for a in inputs.get("actuals") or []:
            year, value = a.get("fiscal_year"), a.get("value")
            if a.get("period") == "FY" and value is not None and year is not None \
                    and int(year) < first:
                out[int(year)] = max(0.0, value) * us_share * usd
        scalars = inputs.get("scalars") or {}
        end = str(inputs.get("base_period_end") or "")[:4]
        if (first - 1) not in out and scalars.get("base_revenue") is not None \
                and (not end.isdigit() or int(end) <= first - 1):
            # The level the forecast grows a whole year from stands for the year before
            # it: Foundayo's 2026 run rate, with its forecast starting in 2027. A trailing
            # base that ends inside the first forecast year is not a level for the year
            # before, and a product with one reports that year anyway.
            out[first - 1] = max(0.0, scalars["base_revenue"]) * us_share * usd
    return out or None


_INCUMBENTS: dict = {}


def incumbents(conn, group: str, scenario: str = "base", first: int | None = None) -> list[dict]:
    """The incumbent claims on a group's pool: one a priced register row whose product the
    book carries and can build, with the patients it holds each year from ``first`` (its
    US revenue over the register's price) and those it held the year before as its opening
    stock, nought where it sold nothing that year. ``first`` defaults to the first year of
    its forecast. The pool inputs are the caller's to attach (``group_claims``).

    Kept for the book's version, like the solve: each one is two builds of a forecast, and
    the landscape views ask for the group's claims as well as the valuation."""
    key = (db.version(conn), group, scenario, first, _register_stamp())
    if key in _INCUMBENTS:
        return copy.deepcopy(_INCUMBENTS[key])
    if _INCUMBENTS and not any(k[0] == key[0] for k in _INCUMBENTS):
        _INCUMBENTS.clear()
    out = []
    for row in incumbent_rows():
        if row["group_key"] != group or not row["price"]:
            continue
        asset_id = incumbent_asset(conn, row["ticker"], row["brand"])
        if asset_id is None:
            continue
        revenue = base_us_revenue(conn, asset_id, scenario)
        if not revenue:
            continue
        years = sorted(revenue)
        start = first if first is not None else _forecast_start(conn, asset_id, years)
        share = row["pool_share"]
        patients = {y: revenue[y] * 1e6 / row["price"] * share for y in years}
        opening = patients.get(start - 1, 0.0)
        stock = {y: v for y, v in patients.items() if y >= start}
        if not stock:
            continue
        approved = conn.execute(
            "SELECT MIN(approval_date) FROM approvals WHERE asset_id = ? AND region = 'US'"
            " AND approval_date IS NOT NULL", (asset_id,)).fetchone()
        try:
            entry = int(str(approved[0])[:4]) if approved and approved[0] else None
        except ValueError:
            entry = None
        out.append({"kind": "incumbent", "asset_id": asset_id, "name": row["brand"],
                    "ticker": row["ticker"], "indication": None, "indication_id": None,
                    "start": start, "entry_year": entry or start, "pos": 1.0,
                    "stop": row["stop"] or 0.0, "rate": None, "stock": stock,
                    "opening": opening, "price": row["price"], "pool_share": share,
                    "price_basis": row["price_basis"], "price_source": row["price_source"],
                    "revenue_us": {y: revenue[y] for y in years}})
    _INCUMBENTS[key] = copy.deepcopy(out)
    return out


def _forecast_start(conn, asset_id: int, years: list) -> int:
    """The product's own first forecast year, else the year after its earliest on file."""
    row = conn.execute(
        "SELECT value FROM assumptions WHERE asset_id = ? AND key = 'forecast_start_year'"
        " AND indication_id IS NULL AND scenario = 'base' AND year IS NULL", (asset_id,)).fetchone()
    try:
        return int(row["value"]) if row and row["value"] is not None else years[0] + 1
    except (TypeError, ValueError):
        return years[0] + 1


def group_claims(conn, indication_id: int, scenario: str = "base") -> list[dict]:
    """Every claim on the population an indication belongs to: the pipeline claimants and,
    where the group has a pool most of them share, the marketed incumbents of the group,
    each given that pool's inputs so it is solved in it. Incumbents alone are not a
    crowd: with no pipeline claimant there is nothing for them to crowd."""
    claims = claimants(conn, indication_id, scenario)
    if not claims:
        return claims
    sizes: dict = {}
    for claim in claims:
        sizes.setdefault(round(claim["prevalence"] * claim["eligible_pct"], 2), []).append(claim)
    lead = sizes[max(sizes, key=lambda k: (len(sizes[k]), -k))][0]
    pool = {k: lead.get(k) for k in ("prevalence", "eligible_pct", "incidence", "carryover",
                                    "multiple")}
    starts = [int(c["start"]) for c in claims if c.get("start")]
    held = incumbents(conn, group_of(conn, indication_id), scenario,
                      first=min(starts) if starts else None)
    for claim in held:
        claim.update(pool)
        claim.update({"peak": 0.0, "midpoint": 0.0, "steepness": 0.0, "funnel": 1.0,
                      "indication": lead.get("indication")})
    return claims + held


def claimant_stop(per_asset: dict, per_ind: dict):
    """The stopping rate the forecast carries this claimant's stock at: the layer's own
    where it states one, read for the basis of the price it meets (forecast.layer_terms).
    Read off the product alone, Inluriyo's adjuvant layer, a five-year course, was crowded
    at the metastatic rate (2026-12-11)."""
    import forecast
    def num(d, k):
        v = d.get(k)
        return v if isinstance(v, (int, float)) else None
    own_price = any(num(per_ind, k) is not None for k in ("net_price_per_patient",
                                                          "list_price_per_patient"))
    stop = num(per_ind, "discontinuation_pct")
    if stop is None:
        stop = num(per_asset, "discontinuation_pct")
    basis = per_ind.get("price_basis") if own_price else (per_ind.get("price_basis")
                                                          or per_asset.get("price_basis"))
    return forecast.billed_stopping(stop, basis)


def claimant_pos(conn, asset_id: int, scalars: dict) -> float:
    """The probability the engine values this asset at, read the way assumptions.load
    reads it: a stated value or factors, then pos_granular's gate for a big pharma Phase 2
    or 3 asset, then the published rate for its area and phase. 1.0 where none resolves
    (a marketed product states no probability; it is on the market)."""
    import assumptions
    import forecast
    import pos_granular
    import product_areas

    phase = conn.execute(
        """SELECT phase FROM asset_indications WHERE asset_id = ?
            ORDER BY CASE phase WHEN 'Phase 4' THEN 6 WHEN 'Phase 3' THEN 5
                     WHEN 'Phase 2/3' THEN 4 WHEN 'Phase 2' THEN 3
                     WHEN 'Phase 1/2' THEN 2 WHEN 'Phase 1' THEN 1 ELSE 0 END DESC
            LIMIT 1""", (asset_id,)).fetchone()
    phase = phase["phase"] if phase else None
    area = product_areas.area_for(conn, asset_id)
    try:
        granular = pos_granular.for_asset(conn, asset_id, area=area, phase=phase,
                                          scalars=scalars)
    except Exception:                       # a gate that cannot place is the table's case
        granular = None
    value, _basis = forecast.pos(scalars, phase, assumptions.pos_defaults(), area=area,
                                 by_area=assumptions.pos_by_area(), granular=granular)
    return 1.0 if value is None else max(0.0, min(1.0, float(value)))


# {(book version, group, scenario): {asset_id: ratio}}. The solve is cheap but it runs
# once per asset build, and a book-wide valuation builds hundreds. Keyed on the book's
# version (db.version) since 2026-12-08: keyed on the group alone it lived as long as the
# process, so a rival's odds step or a hand edit never reached its co-claimants'
# penetration until the API restarted, and it outlived a swap of the book.
_CACHE: dict = {}
# The groups being solved right now. Solving a group builds its incumbents' forecasts,
# and building Zepbound asks for the crowding of its own paediatric layer, which is in the
# same group: that inner ask is answered with nothing (the layer is left out of the
# incumbent's US path in any case) rather than solving the group inside itself.
_SOLVING: set = set()


def clear_cache() -> None:
    _CACHE.clear()
    _INCUMBENTS.clear()


def _key(conn, indication_id: int, scenario: str):
    import order_of_entry
    exponent = order_of_entry.exponent()
    return (db.version(conn), group_of(conn, indication_id), scenario, exponent,
            _register_stamp()), exponent


def group_solve(conn, indication_id: int, scenario: str = "base") -> dict | None:
    """The solve of the population an indication belongs to, every claim on it included,
    marketed incumbents too: what ``ratios`` reads, what the class view draws. Solved
    once a group and kept for the book's version. None where fewer than two claims share
    it, or while the group is being solved (see ``_SOLVING``)."""
    key, exponent = _key(conn, indication_id, scenario)
    if key in _SOLVING:
        return None
    if key not in _CACHE:
        if _CACHE and not any(k[0] == key[0] for k in _CACHE):
            _CACHE.clear()                      # the book moved: older versions are dead
        _SOLVING.add(key)
        try:
            claims = group_claims(conn, indication_id, scenario)
            got = None
            if len(claims) >= 2:
                if exponent is not None:
                    import order_of_entry
                    order_of_entry.annotate(conn, claims)
                starts = [c["start"] for c in claims if c["start"]]
                first = int(min(starts)) if starts else 0
                last = int(max(starts)) if starts else 0
                got = solve(claims, years=(last - first) + 22, first_year=first,
                            entry_exponent=exponent)
            _CACHE[key] = got
        finally:
            _SOLVING.discard(key)
    return _CACHE[key]


def ratios(conn, indication_id: int, scenario: str = "base") -> dict:
    """{asset_id: the share of its own forecast this asset keeps once the pool is
    counted once}, for the pipeline claims on this indication. Empty where nothing shares
    the population, so the common case costs one query and changes nothing.

    Solved once a group and kept by (asset, indication): since 2026-12-09 a group can
    hold one asset under two names (ivonescimab on lung cancer and on lung
    adenocarcinoma), each its own claim on its own population, and keyed by the asset
    alone the second claim's ratio overwrote the first's. An incumbent's share is not a
    penetration factor: it is ``incumbent_kept``'s, year by year."""
    got = group_solve(conn, indication_id, scenario)
    if not got:
        return {}
    return {a["asset_id"]: a["ratio"] for a in got["assets"]
            if a.get("kind") != "incumbent" and a.get("indication_id") == indication_id
            and a.get("shares_pool", a["pooled"]) and a["ratio"] < 1.0 - 1e-9}


def incumbent_kept(conn, asset_id: int, scenario: str = "base") -> dict:
    """{year: the share of its forecast patients a marketed incumbent keeps} for the years
    its pool runs short, and nothing otherwise. The stock is the analyst's forecast, so it
    is cut only where the claims on the pool run past what is left in a year, by the same
    factor as every claimant, and the cut carries into the years after as those patients
    are not on drug. Empty for anything not on the register."""
    for row in incumbent_rows():
        if not row["price"] or incumbent_asset(conn, row["ticker"], row["brand"]) != asset_id:
            continue
        member = conn.execute(
            """SELECT i.id FROM indication_groups g JOIN indications i
                 ON i.name = g.indication_name WHERE g.group_key = ?""",
            (row["group_key"],)).fetchone()
        if not member:
            return {}
        got = group_solve(conn, member["id"], scenario)
        if not got:
            return {}
        mine = next((a for a in got["assets"]
                     if a.get("kind") == "incumbent" and a["asset_id"] == asset_id), None)
        if not mine:
            return {}
        return {year: kept for year, kept in zip(got["years"], mine.get("kept") or [])
                if kept < 1.0 - 1e-9}
    return {}


def solve(claims: list[dict], years: int = 30, first_year: int | None = None,
          recycle: bool = True, entry_exponent: float | None = None,
          conserve: bool = True) -> dict:
    """One pool, depleted once, against the same pool depleted once per asset.

    Returns {"years": [...], "assets": [{name, crowded, uncrowded, ratio, ...}],
    "shared": {...}}. ``ratio`` is the share of its own forecast an asset keeps once the
    population is only counted once: its crowded starts over its uncrowded, year by year,
    each year weighted by its own discount rate (``rate`` on the claim; alike where it has
    none), so a crowded year counts as much as it is worth. Until 2026-12-26 it was the
    crowded peak over the uncrowded peak, still reported as ``peak_ratio``: a drug that
    peaks after its rivals have lost exclusivity kept a factor its crowded years never set.

    ``recycle`` returns the patients who stop to the untreated pool, at the asset's own
    discontinuation rate. It matters more here than anywhere else in the book: these
    drugs are stopped by 64.8% of starters within a year, so without it a patient who
    takes one month of therapy in 2032 is treated for ever and the pool drains to nothing.
    The engine does not recycle, because for most products the rate is small and the
    forecast is short. Run over eight competitors and thirty years it is neither, and
    leaving it off charges the whole of a depletion that does not happen to whichever
    asset launches last. Both runs use the same rule, so the comparison is fair either
    way; the default is on because it is the more defensible reading of these assets.

    ``conserve`` makes the treated leave the population at the pool's own exit rate, as
    the untreated do, where the pool has one (a carryover between nought and one). Without
    it the untreated pool refilled to the full prevalence whatever was on drug, so the
    treated were extra people. A line of therapy, whose nought is the line's turnover and
    not a death, and a closed pool, which has no exit, are unchanged by it.

    ``entry_exponent`` is the order-of-entry hook (order_of_entry.py). None, the
    default, keeps the neutral rule: where a pool runs short every claimant is cut by the
    same factor. Given, a short year is split by what each claimant wants times its
    entry position to the power of minus the exponent, so an earlier entrant keeps more.
    A pool where any claimant has no entry year keeps the neutral rule.

    A claim of kind ``incumbent`` (``group_claims``) is a marketed product: in place of a
    penetration it carries ``stock``, the patients its own forecast holds each year, and
    ``opening``, those it held the year before the first. Its opening patients are out of
    the untreated pool from the start, and each year it starts what it needs to hold its
    stock, those leaving it as its revenue falls going back to the pool. It is cut only in
    a year the pool runs short, by the same rule as every claimant; ``kept`` is the share
    of its forecast stock it then holds, year by year.

    Claims are keyed by their place in ``claims``, not by asset: one asset can hold two
    claims in a group (two names for two of its populations), and keyed by asset the
    second overwrote the first.
    """
    if not claims:
        return {"years": [], "assets": [], "shared": {}}
    starts = [c["start"] for c in claims if c["start"]]
    first = first_year or (min(starts) if starts else 0)
    calendar = [first + i for i in range(years)]
    idx = list(range(len(claims)))
    incumbent = {i for i in idx if claims[i].get("kind") == "incumbent"}

    def curve(claim, year):
        """This asset's penetration in a calendar year, nil before it launches."""
        offset = year - (claim["start"] or first)
        if offset < 0:
            return 0.0
        mid = claim["midpoint"]
        mid = mid - (claim["start"] or first) if mid > 100 else mid
        return forecast.s_curve(offset, claim["peak"] * claim["funnel"], mid,
                                claim["steepness"])

    def keeps(claim) -> float:
        """The share of the treated still in the population a year on: the pool's own
        carryover where it has an exit and the population is conserved, else all."""
        carry, _opening = _pool_rule(claim)
        return carry if (conserve and 0.0 < carry < 1.0) else 1.0

    def target(claim, year) -> float:
        """The patients an incumbent's forecast holds in a year: its opening stock before
        its forecast, its last year's after it."""
        stock = claim.get("stock") or {}
        if not stock:
            return 0.0
        if year < min(stock):
            return claim.get("opening") or 0.0
        return stock[min(year, max(stock))]

    def step(claim, year, held, keep, stop):
        """(starts it needs, extra patients leaving it): the starts that hold its stock
        after the year's stopping and exit; where its forecast falls faster than its
        patients stop, the rest leave it and go back to the untreated pool."""
        carried = held * (1.0 - stop)
        need = target(claim, year) / keep
        return max(0.0, need - carried), max(0.0, carried - need)

    stops = {i: ((claims[i]["stop"] or 0.0) if recycle else 0.0) for i in idx}

    def weights_for(claim) -> list:
        rate = claim.get("rate")
        if rate is None:
            return [1.0] * len(calendar)
        return [(1.0 + rate) ** -k for k in range(len(calendar))]

    def kept_share(crowded_series, uncrowded_series, weights) -> float:
        den = sum(u * w for u, w in zip(uncrowded_series, weights))
        if den <= 0:
            return 1.0
        return sum(c * w for c, w in zip(crowded_series, weights)) / den

    # Uncrowded: the engine's own answer, one private pool each; for an incumbent, the
    # starts its own forecast needs, the pool aside.
    uncrowded = {}
    for i, claim in enumerate(claims):
        keep = keeps(claim)
        if i in incumbent:
            series, held = [], claim.get("opening") or 0.0
            for year in calendar:
                new, extra = step(claim, year, held, keep, stops[i])
                series.append(new)
                held = (held * (1.0 - stops[i]) - extra + new) * keep
            uncrowded[i] = series
            continue
        carry, opening = _pool_rule(claim)
        pool = opening * claim["eligible_pct"]
        inc = claim["incidence"] * claim["eligible_pct"]
        stop = stops[i]
        remaining, series, treated = pool, [], 0.0
        for year in calendar:
            eligible = max(0.0, remaining + inc)
            new = min(curve(claim, year) * eligible, eligible)
            series.append(new)
            quitting = treated * stop
            treated = (treated + new - quitting) * keep
            remaining = max(0.0, remaining + inc - new + quitting) * carry
        uncrowded[i] = series

    # Crowded: one pool for all of them. Where the claims exceed what is left, every
    # claimant is scaled by the same factor, which says the pool ran out without saying
    # who wins.
    #
    # Only assets whose pool is the same population may share it, and the population is
    # the domestic one: prevalence times the eligible share, WITHOUT the ex-US multiple.
    #
    # That exclusion is load-bearing. The multiple is a filed ex-US to US revenue ratio,
    # so an asset carrying one sells to the same contested US patients and to others
    # abroad who are not contested by anybody here. Folding it into the grouping key put
    # every asset with a multiple in a pool of its own, which dissolved the crowding
    # correction exactly when an ex-US figure was added: storing a multiple on the seven
    # would have quietly handed back most of what counting the population once took away.
    # Crowding is solved on the US pool; the engine applies the ex-US uplift afterwards.
    #
    # Every population two or more claimants share is a pool (2026-12-09). Until then only
    # the one most claimants shared was solved and every other claimant was left alone,
    # which worked for obesity, where all eight share one figure, and nowhere else: in
    # lung cancer 28 claimants wrote 20 figures, and the pairs that copied one line's
    # figure from each other's seeds (PF-08634404 and ivonescimab, imzokitug and BNT327)
    # each kept a private copy of the same patients because a third line had three.
    sizes: dict = {}
    for i, claim in enumerate(claims):
        size = round(claim["prevalence"] * claim["eligible_pct"], 2)
        sizes.setdefault(size, []).append(i)
    shared_size = max(sizes, key=lambda k: (len(sizes[k]), -k))
    lead_members = sizes[shared_size]
    clusters = [lead_members] + [sizes[k] for k in sorted(sizes)
                                 if k != shared_size and len(sizes[k]) > 1]
    positions = entry_positions(claims)

    def run(members, weights, rationed_by_entry):
        """The shared pool of ``members`` over the calendar with each claimant present at
        its weight: what it would start is scaled by its weight before the pool is
        rationed, and only the weighted starts deplete the pool. An incumbent is present
        in full. (crowded series, shared rows, each claimant's stock by year)."""
        lead = claims[next((i for i in members if i not in incumbent), members[0])]
        carry, opening = _pool_rule(lead)
        keep = keeps(lead)
        remaining = max(0.0, opening * lead["eligible_pct"]
                        - sum(claims[i].get("opening") or 0.0
                              for i in members if i in incumbent))
        inc = lead["incidence"] * lead["eligible_pct"]
        crowded = {i: [] for i in members}
        stocks = {i: [] for i in members}
        held = {i: ((claims[i].get("opening") or 0.0) if i in incumbent else 0.0)
                for i in members}
        shared = []
        for year in calendar:
            eligible = max(0.0, remaining + inc)
            wanted, extra = {}, {}
            for i in members:
                if i in incumbent:
                    wanted[i], extra[i] = step(claims[i], year, held[i], keep, stops[i])
                else:
                    wanted[i], extra[i] = curve(claims[i], year) * eligible, 0.0
            total = sum(wanted[i] * weights[i] for i in wanted)
            scale = min(1.0, eligible / total) if total > 0 else 1.0
            if scale < 1.0 - 1e-12 and rationed_by_entry:
                # A claim whose seed already cut its peak by entry order is pulled as
                # the pioneer is, so the solve does not charge it a second time.
                kept = _split_by_entry(wanted, weights, eligible,
                                       {i: 1.0 if claims[i].get("entry_applied")
                                        else positions[i] ** -entry_exponent
                                        for i in members})
            else:
                kept = {i: wanted[i] * scale for i in members}
            quitting = 0.0
            for i in members:
                new = kept[i]
                crowded[i].append(new)
                leaving = held[i] * stops[i] + extra[i]
                held[i] = (held[i] - leaving + new) * keep
                stocks[i].append(held[i])
                quitting += leaving * weights[i]
            taken = sum(kept[i] * weights[i] for i in members)
            shared.append({"year": year, "started": taken, "pool": eligible,
                           "share": taken / eligible if eligible else 0.0,
                           "treated": sum(held[i] * weights[i] for i in held),
                           "incumbents": sum(held[i] for i in held if i in incumbent),
                           "untreated": remaining,
                           "rationed": scale < 1.0 - 1e-9})
            remaining = max(0.0, remaining + inc - taken + quitting) * carry
        return crowded, shared, stocks

    # The pool as the book draws it, every claimant in full: what the landscape views
    # report. Each asset's own crowding is then its success case, its rivals at their
    # odds; with every claimant certain that is this same run.
    crowded: dict = {}
    stocks: dict = {}
    cluster_rows = []
    lead_shared: list = []
    lead_at_odds: list = []
    for members in clusters:
        by_entry = (entry_exponent is not None
                    and all(positions.get(i) is not None for i in members))
        got, shared, held = run(members, {i: 1.0 for i in members}, by_entry)
        crowded.update(got)
        stocks.update(held)
        odds = {i: claims[i].get("pos", 1.0) for i in members}
        if members is lead_members:
            lead_shared = shared
            lead_at_odds = (shared if all(odds[i] >= 1.0 - 1e-9 for i in members)
                            else run(members, odds, by_entry)[1])
        if any(odds[i] < 1.0 - 1e-9 for i in members):
            for i in members:
                me = claims[i]["asset_id"]
                own, _rows, own_held = run(
                    members, {j: (1.0 if claims[j]["asset_id"] == me else p)
                              for j, p in odds.items()}, by_entry)
                crowded[i] = own[i]
                stocks[i] = own_held[i]
        cluster_rows.append({"pool": round(claims[members[0]]["prevalence"]
                                           * claims[members[0]]["eligible_pct"], 2),
                             "assets": [claims[i]["name"] for i in members],
                             "incumbents": sum(1 for i in members if i in incumbent),
                             "rationed_years": sum(1 for s in shared if s["rationed"]),
                             "by_entry": by_entry})

    in_lead = set(lead_members)
    sharing = {i for members in clusters if len(members) > 1 for i in members} | in_lead
    assets = []
    for i, claim in enumerate(claims):
        up = uncrowded[i]
        shares = i in sharing
        cp = crowded[i] if shares else up
        row = {**{k: claim.get(k) for k in ("asset_id", "name", "ticker", "indication",
                                            "peak", "start")},
               "kind": claim.get("kind") or "pipeline",
               "indication_id": claim.get("indication_id"),
               "uncrowded": up, "crowded": cp,
               # In the population the views report (the one most claimants share);
               # shares_pool is true in any shared population.
               "pooled": i in in_lead, "shares_pool": shares,
               "entry_position": positions.get(i),
               "peak_ratio": (max(cp) / max(up)) if (shares and up and max(up)) else 1.0,
               "ratio": kept_share(cp, up, weights_for(claim)) if shares else 1.0}
        if i in incumbent:
            wanted_stock = [target(claim, y) for y in calendar]
            held_stock = stocks.get(i) or wanted_stock
            kept = [min(1.0, h / w) if w > 0 else 1.0
                    for h, w in zip(held_stock, wanted_stock)]
            row.update({"stock": wanted_stock, "held": held_stock, "kept": kept,
                        "ratio": (sum(held_stock) / sum(wanted_stock)
                                  if sum(wanted_stock) > 0 else 1.0),
                        "price": claim.get("price"), "pool_share": claim.get("pool_share"),
                        "price_basis": claim.get("price_basis")})
        assets.append(row)
    lead = claims[next((i for i in lead_members if i not in incumbent), lead_members[0])]
    carry, opening = _pool_rule(lead)
    pool = opening * lead["eligible_pct"]
    inc = lead["incidence"] * lead["eligible_pct"]
    # The population the pooled claimants draw on: the standing pool where there is one,
    # else, for a pool of the year's own diagnoses (every cancer line), a year's eligible
    # diagnoses. That pool has no opening stock, and reporting the stock gave every
    # oncology landscape a pool of nil and every share of it nil with it.
    size, per_year = (pool, False) if pool > 0 else (inc, True)
    return {"years": calendar, "assets": assets, "shared": lead_shared,
            # The same pool with every claimant at its odds: the treated the book's
            # risked values imply, incumbents in full.
            "shared_at_odds": lead_at_odds, "pool": size,
            "pool_per_year": per_year, "pooled": len(lead_members),
            "conserved": keeps(lead) < 1.0,
            "unpooled": [{"name": claims[i]["name"], "ticker": claims[i]["ticker"],
                          "pool": round(claims[i]["prevalence"] * claims[i]["eligible_pct"], 2)}
                         for i in idx if i not in in_lead],
            "pools": cluster_rows,
            "rationed_years": sum(1 for s in lead_shared if s["rationed"])}


def entry_positions(claims: list[dict]) -> dict:
    """{claim index: its order of entry among the claims sharing its population}, 1 the
    first. The entry year is ``entry_year`` where order_of_entry.annotate set one (the
    first US approval for a claim on its label), else the launch year the forecast uses.
    Entrants in the same year share a place, and the next takes the place after all of
    them (1, 1, 3). A claim with no year has no place."""
    out: dict = {}
    by_size: dict = {}
    for i, claim in enumerate(claims):
        size = round(claim["prevalence"] * claim["eligible_pct"], 2)
        by_size.setdefault(size, []).append(i)
    for members in by_size.values():
        years = {i: claims[i].get("entry_year") or claims[i].get("start") for i in members}
        for i in members:
            if years[i] is None:
                out[i] = None
                continue
            out[i] = 1 + sum(1 for j in members
                             if years[j] is not None and years[j] < years[i])
    return out


def _split_by_entry(wanted: dict, weights: dict, eligible: float, pull: dict) -> dict:
    """A short year's pool split by what each claimant wants times its entry pull, no
    claimant given more than it wants, what a capped claimant leaves going to the rest
    in the same proportions. ``weights`` are the claimants' odds in the success case of
    one of them: a rival present at a share of itself draws at that share."""
    kept = {i: 0.0 for i in wanted}
    open_ = {i for i in wanted if wanted[i] * weights[i] > 0}
    left = eligible
    while open_ and left > 1e-12:
        mass = sum(wanted[i] * pull[i] * weights[i] for i in open_)
        if mass <= 0:
            break
        capped = set()
        for i in open_:
            offer = left * wanted[i] * pull[i] / mass
            if kept[i] + offer >= wanted[i] - 1e-12:
                capped.add(i)
        if not capped:
            for i in open_:
                kept[i] += left * wanted[i] * pull[i] / mass
            left = 0.0
            break
        for i in capped:
            left -= (wanted[i] - kept[i]) * weights[i]
            kept[i] = wanted[i]
        open_ -= capped
    return kept


def summary(got: dict) -> dict:
    """The two numbers a reader needs: what the uncrowded book claims of the pool, and
    what one pool can actually supply."""
    if not got.get("shared"):
        return {}
    pool = got["pool"]
    per_year = []
    for i, row in enumerate(got["shared"]):
        want = sum(a["uncrowded"][i] for a in got["assets"] if a.get("pooled", True))
        per_year.append({"year": row["year"], "uncrowded": want, "crowded": row["started"],
                         "uncrowded_share": want / pool if pool else 0.0,
                         "crowded_share": row["started"] / pool if pool else 0.0})
    worst = max(per_year, key=lambda r: r["uncrowded_share"])
    return {"peak_year": worst["year"], "uncrowded_share": worst["uncrowded_share"],
            "crowded_share": worst["crowded_share"], "by_year": per_year,
            "rationed_years": got["rationed_years"]}
