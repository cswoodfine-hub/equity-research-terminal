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
"""

from __future__ import annotations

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
        per_ind = {r["key"]: r["value"] for r in conn.execute(
            "SELECT key, value FROM assumptions WHERE asset_id = ? AND indication_id = ?"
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
        per_asset = {r["key"]: r["value"] for r in conn.execute(
            "SELECT key, value FROM assumptions WHERE asset_id = ? AND indication_id IS"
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
                    "stop": per_asset.get("discontinuation_pct"),
                    "pos": claimant_pos(conn, row["asset_id"], per_asset), **got})
    return out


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


def clear_cache() -> None:
    _CACHE.clear()


def ratios(conn, indication_id: int, scenario: str = "base") -> dict:
    """{asset_id: the share of its own forecast this asset keeps once the pool is
    counted once}. Empty where nothing shares the population, so the common case costs
    one query and changes nothing."""
    key = (db.version(conn), group_of(conn, indication_id), scenario)
    if key in _CACHE:
        return _CACHE[key]
    if _CACHE and not any(k[0] == key[0] for k in _CACHE):
        _CACHE.clear()                          # the book moved: older versions are dead
    claims = claimants(conn, indication_id, scenario)
    if len(claims) < 2:
        _CACHE[key] = {}
        return _CACHE[key]
    starts = [c["start"] for c in claims if c["start"]]
    first = int(min(starts)) if starts else 0
    last = int(max(starts)) if starts else 0
    got = solve(claims, years=(last - first) + 22, first_year=first)
    out = {a["asset_id"]: a["ratio"] for a in got["assets"]
           if a["pooled"] and a["ratio"] < 1.0 - 1e-9}
    _CACHE[key] = out
    return out


def solve(claims: list[dict], years: int = 30, first_year: int | None = None,
          recycle: bool = True) -> dict:
    """One pool, depleted once, against the same pool depleted once per asset.

    Returns {"years": [...], "assets": [{name, crowded, uncrowded, ratio, ...}],
    "shared": {...}}. ``ratio`` is the crowded peak over the uncrowded peak, which is the
    share of its own forecast an asset keeps once the population is only counted once.

    ``recycle`` returns the patients who stop to the untreated pool, at the asset's own
    discontinuation rate. It matters more here than anywhere else in the book: these
    drugs are stopped by 64.8% of starters within a year, so without it a patient who
    takes one month of therapy in 2032 is treated for ever and the pool drains to nothing.
    The engine does not recycle, because for most products the rate is small and the
    forecast is short. Run over eight competitors and thirty years it is neither, and
    leaving it off charges the whole of a depletion that does not happen to whichever
    asset launches last. Both runs use the same rule, so the comparison is fair either
    way; the default is on because it is the more defensible reading of these assets.
    """
    if not claims:
        return {"years": [], "assets": [], "shared": {}}
    starts = [c["start"] for c in claims if c["start"]]
    first = first_year or (min(starts) if starts else 0)
    calendar = [first + i for i in range(years)]

    def curve(claim, year):
        """This asset's penetration in a calendar year, nil before it launches."""
        offset = year - (claim["start"] or first)
        if offset < 0:
            return 0.0
        mid = claim["midpoint"]
        mid = mid - (claim["start"] or first) if mid > 100 else mid
        return forecast.s_curve(offset, claim["peak"] * claim["funnel"], mid,
                                claim["steepness"])

    # Uncrowded: the engine's own answer, one private pool each.
    uncrowded = {}
    for claim in claims:
        carry, opening = _pool_rule(claim)
        pool = opening * claim["eligible_pct"]
        inc = claim["incidence"] * claim["eligible_pct"]
        stop = (claim["stop"] or 0.0) if recycle else 0.0
        remaining, series, treated = pool, [], 0.0
        for year in calendar:
            eligible = max(0.0, remaining + inc)
            new = min(curve(claim, year) * eligible, eligible)
            series.append(new)
            quitting = treated * stop
            treated = treated + new - quitting
            remaining = max(0.0, remaining + inc - new + quitting) * carry
        uncrowded[claim["asset_id"]] = series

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
    sizes = {}
    for claim in claims:
        size = round(claim["prevalence"] * claim["eligible_pct"], 2)
        sizes.setdefault(size, []).append(claim)
    shared_size = max(sizes, key=lambda k: (len(sizes[k]), -k))
    pooled = sizes[shared_size]
    unpooled = [c for c in claims if c not in pooled]
    lead = pooled[0]
    carry, opening = _pool_rule(lead)
    pool = opening * lead["eligible_pct"]
    inc = lead["incidence"] * lead["eligible_pct"]
    claims_in = pooled
    stops = {c["asset_id"]: ((c["stop"] or 0.0) if recycle else 0.0) for c in claims}

    def run(weights):
        """The shared pool over the calendar with each claimant present at its weight:
        what it would start is scaled by its weight before the pool is rationed, and
        only the weighted starts deplete the pool. (crowded series, shared rows)."""
        crowded = {c["asset_id"]: [] for c in claims}
        held = {c["asset_id"]: 0.0 for c in claims}
        remaining, shared = pool, []
        for year in calendar:
            eligible = max(0.0, remaining + inc)
            wanted = {c["asset_id"]: curve(c, year) * eligible for c in claims_in}
            total = sum(wanted[a] * weights[a] for a in wanted)
            scale = min(1.0, eligible / total) if total > 0 else 1.0
            quitting = 0.0
            for asset_id, value in wanted.items():
                new = value * scale
                crowded[asset_id].append(new)
                leaving = held[asset_id] * stops[asset_id]
                held[asset_id] = held[asset_id] + new - leaving
                quitting += leaving * weights[asset_id]
            taken = total * scale
            shared.append({"year": year, "started": taken, "pool": eligible,
                           "share": taken / eligible if eligible else 0.0,
                           "treated": sum(held[a] * weights[a] for a in held),
                           "rationed": scale < 1.0 - 1e-9})
            remaining = max(0.0, remaining + inc - taken + quitting) * carry
        return crowded, shared

    # The pool as the book draws it, every claimant in full: what the landscape views
    # report. Each asset's own crowding is then its success case, its rivals at their
    # odds; with every claimant certain that is this same run.
    crowded, shared = run({c["asset_id"]: 1.0 for c in claims})
    odds = {c["asset_id"]: c.get("pos", 1.0) for c in claims}
    if any(odds[c["asset_id"]] < 1.0 - 1e-9 for c in claims_in):
        for claim in claims_in:
            me = claim["asset_id"]
            own, _rows = run({a: (1.0 if a == me else p) for a, p in odds.items()})
            crowded[me] = own[me]

    assets = []
    for claim in claims:
        up = uncrowded[claim["asset_id"]]
        cp = crowded[claim["asset_id"]]
        in_pool = claim in claims_in
        assets.append({**{k: claim[k] for k in ("asset_id", "name", "ticker",
                                                "indication", "peak", "start")},
                       "uncrowded": up, "crowded": cp if in_pool else up,
                       "pooled": in_pool,
                       "ratio": (max(cp) / max(up)) if (in_pool and max(up)) else 1.0})
    # The population the pooled claimants draw on: the standing pool where there is one,
    # else, for a pool of the year's own diagnoses (every cancer line), a year's eligible
    # diagnoses. That pool has no opening stock, and reporting the stock gave every
    # oncology landscape a pool of nil and every share of it nil with it.
    size, per_year = (pool, False) if pool > 0 else (inc, True)
    return {"years": calendar, "assets": assets, "shared": shared, "pool": size,
            "pool_per_year": per_year, "pooled": len(claims_in),
            "unpooled": [{"name": c["name"], "ticker": c["ticker"],
                          "pool": round(c["prevalence"] * c["eligible_pct"], 2)}
                         for c in unpooled],
            "rationed_years": sum(1 for s in shared if s["rationed"])}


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
