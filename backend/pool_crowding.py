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
                    "pos": claimant_pos(conn, row["asset_id"], per_asset), **got})
    return out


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


def clear_cache() -> None:
    _CACHE.clear()


def ratios(conn, indication_id: int, scenario: str = "base") -> dict:
    """{asset_id: the share of its own forecast this asset keeps once the pool is
    counted once}, for the claims on this indication. Empty where nothing shares the
    population, so the common case costs one query and changes nothing.

    Solved once a group and kept by (asset, indication): since 2026-12-09 a group can
    hold one asset under two names (ivonescimab on lung cancer and on lung
    adenocarcinoma), each its own claim on its own population, and keyed by the asset
    alone the second claim's ratio overwrote the first's."""
    import order_of_entry
    exponent = order_of_entry.exponent()
    key = (db.version(conn), group_of(conn, indication_id), scenario, exponent)
    if key not in _CACHE:
        if _CACHE and not any(k[0] == key[0] for k in _CACHE):
            _CACHE.clear()                      # the book moved: older versions are dead
        claims = claimants(conn, indication_id, scenario)
        got_ratios: dict = {}
        if len(claims) >= 2:
            if exponent is not None:
                order_of_entry.annotate(conn, claims)
            starts = [c["start"] for c in claims if c["start"]]
            first = int(min(starts)) if starts else 0
            last = int(max(starts)) if starts else 0
            got = solve(claims, years=(last - first) + 22, first_year=first,
                        entry_exponent=exponent)
            got_ratios = {(a["asset_id"], a.get("indication_id")): a["ratio"]
                          for a in got["assets"]
                          if a.get("shares_pool", a["pooled"]) and a["ratio"] < 1.0 - 1e-9}
        _CACHE[key] = got_ratios
    return {asset: ratio for (asset, ind), ratio in _CACHE[key].items()
            if ind == indication_id}


def solve(claims: list[dict], years: int = 30, first_year: int | None = None,
          recycle: bool = True, entry_exponent: float | None = None) -> dict:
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

    ``entry_exponent`` is the order-of-entry hook (order_of_entry.py). None, the
    default, keeps the neutral rule: where a pool runs short every claimant is cut by the
    same factor. Given, a short year is split by what each claimant wants times its
    entry position to the power of minus the exponent, so an earlier entrant keeps more.
    A pool where any claimant has no entry year keeps the neutral rule.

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
    for i, claim in enumerate(claims):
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
    stops = {i: ((claims[i]["stop"] or 0.0) if recycle else 0.0) for i in idx}
    positions = entry_positions(claims)

    def run(members, weights, rationed_by_entry):
        """The shared pool of ``members`` over the calendar with each claimant present at
        its weight: what it would start is scaled by its weight before the pool is
        rationed, and only the weighted starts deplete the pool. (crowded series, shared
        rows)."""
        lead = claims[members[0]]
        carry, opening = _pool_rule(lead)
        remaining = opening * lead["eligible_pct"]
        inc = lead["incidence"] * lead["eligible_pct"]
        crowded = {i: [] for i in members}
        held = {i: 0.0 for i in members}
        shared = []
        for year in calendar:
            eligible = max(0.0, remaining + inc)
            wanted = {i: curve(claims[i], year) * eligible for i in members}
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
                leaving = held[i] * stops[i]
                held[i] = held[i] + new - leaving
                quitting += leaving * weights[i]
            taken = sum(kept[i] * weights[i] for i in members)
            shared.append({"year": year, "started": taken, "pool": eligible,
                           "share": taken / eligible if eligible else 0.0,
                           "treated": sum(held[i] * weights[i] for i in held),
                           "rationed": scale < 1.0 - 1e-9})
            remaining = max(0.0, remaining + inc - taken + quitting) * carry
        return crowded, shared

    # The pool as the book draws it, every claimant in full: what the landscape views
    # report. Each asset's own crowding is then its success case, its rivals at their
    # odds; with every claimant certain that is this same run.
    crowded: dict = {}
    cluster_rows = []
    lead_shared: list = []
    for members in clusters:
        by_entry = (entry_exponent is not None
                    and all(positions.get(i) is not None for i in members))
        got, shared = run(members, {i: 1.0 for i in members}, by_entry)
        crowded.update(got)
        if members is lead_members:
            lead_shared = shared
        odds = {i: claims[i].get("pos", 1.0) for i in members}
        if any(odds[i] < 1.0 - 1e-9 for i in members):
            for i in members:
                me = claims[i]["asset_id"]
                own, _rows = run(members, {j: (1.0 if claims[j]["asset_id"] == me else p)
                                           for j, p in odds.items()}, by_entry)
                crowded[i] = own[i]
        cluster_rows.append({"pool": round(claims[members[0]]["prevalence"]
                                           * claims[members[0]]["eligible_pct"], 2),
                             "assets": [claims[i]["name"] for i in members],
                             "rationed_years": sum(1 for s in shared if s["rationed"]),
                             "by_entry": by_entry})

    in_lead = set(lead_members)
    sharing = {i for members in clusters if len(members) > 1 for i in members} | in_lead
    assets = []
    for i, claim in enumerate(claims):
        up = uncrowded[i]
        shares = i in sharing
        cp = crowded[i] if shares else up
        assets.append({**{k: claim[k] for k in ("asset_id", "name", "ticker",
                                                "indication", "peak", "start")},
                       "indication_id": claim.get("indication_id"),
                       "uncrowded": up, "crowded": cp,
                       # In the population the views report (the one most claimants
                       # share); shares_pool is true in any shared population.
                       "pooled": i in in_lead, "shares_pool": shares,
                       "entry_position": positions.get(i),
                       "ratio": (max(cp) / max(up)) if (shares and max(up)) else 1.0})
    lead = claims[lead_members[0]]
    carry, opening = _pool_rule(lead)
    pool = opening * lead["eligible_pct"]
    inc = lead["incidence"] * lead["eligible_pct"]
    # The population the pooled claimants draw on: the standing pool where there is one,
    # else, for a pool of the year's own diagnoses (every cancer line), a year's eligible
    # diagnoses. That pool has no opening stock, and reporting the stock gave every
    # oncology landscape a pool of nil and every share of it nil with it.
    size, per_year = (pool, False) if pool > 0 else (inc, True)
    return {"years": calendar, "assets": assets, "shared": lead_shared, "pool": size,
            "pool_per_year": per_year, "pooled": len(lead_members),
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
