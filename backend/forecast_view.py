"""The forecast endpoints' builder: engine plus database, per asset and per company.

``forecast.py`` is pure and ``assumptions.py`` is the layer it computes from; this module
is the glue the API calls. A refusal from the engine is returned as data rather than
raised, because "these three keys are missing" is the empty state the tab shows, not a
server error.
"""

from __future__ import annotations

import copy
import datetime as dt
import json
import logging
import math
import re

import asset_revenue
import assumption_log
import assumptions as assumptions_module
import catalyst_scenarios
import company_lines
import db
import discontinued
import forecast
import approved_indications
import indication_layer
import indication_mapping
import launch_timing
import other_claims
import loe_link
import pos_granular
import settled_readouts

_log = logging.getLogger(__name__)


def _company(conn, ticker: str):
    return conn.execute("SELECT id, ticker, name FROM companies WHERE ticker = ?",
                        (ticker.upper(),)).fetchone()


def _accessible(conn, company_id: int, asset_id: int, ticker: str):
    """The asset row if this company may see its forecast: the owner always, and a
    partner named in the economics rows (CRISPR sees Casgevy through its 40%)."""
    row = conn.execute(
        "SELECT id, owner_company_id, brand_name, generic_name, modality FROM assets"
        " WHERE id = ?", (asset_id,)).fetchone()
    if row is None:
        return None
    if row["owner_company_id"] == company_id:
        return row
    partner = conn.execute(
        "SELECT 1 FROM assumptions WHERE asset_id = ? AND key = 'partner_ticker'"
        "   AND UPPER(COALESCE(text_value, '')) = ?", (asset_id, ticker.upper())
    ).fetchone()
    return row if partner else None


def assets_for(db_path, ticker: str):
    """The picker's list: this company's assets with assumptions first, then marketed
    assets a forecast could be started on, then partnered assets."""
    conn = db.get_connection(db_path)
    try:
        company = _company(conn, ticker)
        if company is None:
            return None
        rows = [dict(r) for r in conn.execute(
            """SELECT a.id AS asset_id, COALESCE(a.brand_name, a.generic_name) AS name,
                      a.modality, a.is_marketed,
                      (SELECT COUNT(*) FROM assumptions s
                        WHERE s.asset_id = a.id) AS assumption_rows
                 FROM assets a
                WHERE a.owner_company_id = ?
                  AND (a.is_marketed = 1 OR EXISTS
                       (SELECT 1 FROM assumptions s WHERE s.asset_id = a.id))
                ORDER BY assumption_rows > 0 DESC, a.is_marketed DESC, name""",
            (company["id"],))]
        partnered = [dict(r) for r in conn.execute(
            """SELECT a.id AS asset_id, COALESCE(a.brand_name, a.generic_name) AS name,
                      a.modality, a.is_marketed, c.ticker AS owner,
                      (SELECT COUNT(*) FROM assumptions s
                        WHERE s.asset_id = a.id) AS assumption_rows
                 FROM assumptions p
                 JOIN assets a ON a.id = p.asset_id
                 JOIN companies c ON c.id = a.owner_company_id
                WHERE p.key = 'partner_ticker'
                  AND UPPER(COALESCE(p.text_value, '')) = ?""", (ticker.upper(),))]
        return {"ticker": company["ticker"], "assets": rows, "partnered": partnered}
    finally:
        conn.close()


def asset_forecast(db_path, ticker: str, asset_id: int, scenario: str = "base", *,
                   with_legs: bool = False):
    """One asset's forecast, or the named gaps that stop it. None = not this company's.

    ``with_legs`` also returns the next gate's legs the launch floor was read with, under
    ``legs``, so company_rollup can price the line's gate without working them out again.
    The API never asks for them."""
    conn = db.get_connection(db_path)
    try:
        company = _company(conn, ticker)
        if company is None:
            return None
        asset = _accessible(conn, company["id"], asset_id, ticker)
        if asset is None:
            return None
        inputs = assumptions_module.load(conn, asset_id, scenario)
        rows = assumptions_module.rows(conn, asset_id, scenario)
        base = {
            "ticker": company["ticker"], "asset_id": asset_id,
            "name": asset["brand_name"] or asset["generic_name"],
            "modality": asset["modality"], "scenario": scenario,
            "assumptions": rows,
            "unsourced": [r["key"] for r in rows if not (r["source"] or "").strip()],
        }
        if not rows and scenario == "base":
            return {**base, "ok": False, "missing": ["no assumptions on file"],
                    "template": _template()}
        try:
            result = forecast.build(inputs)
        except forecast.ForecastError as err:
            return {**base, "ok": False, "missing": err.missing,
                    "template": _template()}
        # The full years the product actually reported, in the engine's millions, so
        # the path can be drawn from where it came rather than from where it starts.
        actuals = [{"fiscal_year": a["fiscal_year"], "value": a["value"]}
                   for a in inputs.get("actuals") or []
                   if a.get("period") == "FY" and a.get("value") is not None]
        # The earliest approval the evidence allows, beside the seeded start: a flag,
        # read after the build and never fed into it.
        legs = _legs_or_none(conn, asset_id, inputs)
        launch = _launch_or_none(conn, asset_id, scenario, legs)
        # The scalars the engine actually ran on, base and scenario merged, so a control
        # that moves one starts from the value in force rather than from a scenario's
        # partial restatement of it.
        return {**base, "ok": True, "result": result, "actuals": actuals,
                "scalars": inputs.get("scalars") or {},
                # What the gate views gather the placement's legs from.
                "phase": inputs.get("phase"),
                "therapeutic_area": inputs.get("therapeutic_area"),
                "launch": launch, **({"legs": legs} if with_legs else {})}
    finally:
        conn.close()


def _legs_or_none(conn, asset_id: int, inputs: dict):
    """The next gate's legs for a forecast assumptions.load has built, or None where
    the asset has no placement: a marketed product, an early asset, a smaller company's.

    The legs are a view beside the value, so a failure here is logged and reads as no
    gate: it must never take a forecast, a rollup or a rating down with it."""
    if not inputs.get("pos_granular"):
        return None
    try:
        legs, _ = pos_granular.legs_for_inputs(conn, asset_id, inputs)
    except Exception:  # noqa: BLE001  a view must not take the value down
        _log.exception("next-gate legs failed for asset %s", asset_id)
        return None
    return legs


def _launch_or_none(conn, asset_id: int, scenario: str, legs):
    """The launch floor, or None where it could not be read. A flag and nothing more,
    so a failure is logged and leaves the forecast, the verdict and the rollup whole."""
    try:
        return launch_timing.for_asset(conn, asset_id, scenario=scenario, legs=legs)
    except Exception:  # noqa: BLE001  a flag must not take the value down
        _log.exception("launch floor failed for asset %s", asset_id)
        return None


# The two numbers the data cannot settle. Steepness falls out of a launch's early growth
# and incidence out of a cohort study, but a ceiling cannot be read off a curve that has
# not reached one, and the midpoint is coupled to the ceiling. They are the analyst's, and
# this is how the analyst is given something to point at while choosing them.
CURVE_KEYS = ("penetration_peak_pct", "ramp_midpoint_year")


def shape_curve(db_path, ticker: str, asset_id: int, scenario: str = "base",
                peak=None, midpoint=None, plateau=None):
    """Run the engine with a proposed ceiling and midpoint, without saving either.

    An asset blocked on these two shows nothing at all, which makes the hardest judgement
    in the model the one made with the least feedback. This lets the curve be moved and
    watched before it is committed: same engine, same inputs, two values injected into
    every indication that has a pool but no ramp.

    Returns None when the asset is not this company's, and the usual missing-key shape
    when something other than the ramp is absent, so a caller cannot mistake a blocked
    forecast for a shaped one.
    """
    conn = db.get_connection(db_path)
    try:
        company = _company(conn, ticker)
        if company is None or _accessible(conn, company["id"], asset_id,
                                          ticker) is None:
            return None
        inputs = assumptions_module.load(conn, asset_id, scenario)
        # The indications that have a pool, by id, so a caller that likes what it sees
        # can write the two values back against the right rows.
        pooled = [dict(r) for r in conn.execute(
            """SELECT DISTINCT s.indication_id AS id, i.name
                 FROM assumptions s JOIN indications i ON i.id = s.indication_id
                WHERE s.asset_id = ? AND s.key = 'prevalence'
                  AND s.indication_id IS NOT NULL""", (asset_id,))]
    finally:
        conn.close()

    # A franchise member has one judgement in it and it is not a curve: the share the
    # product settles at. Everything else is read off a filing, so this is the handle
    # that matters, and moving it moves the other member the opposite way.
    scalars = inputs.get("scalars") or {}
    is_franchise = (scalars.get("therapy_mode") or "").strip() == "franchise"
    if is_franchise and plateau is not None:
        now, ramp = scalars.get("share_now"), scalars.get("share_ramp_pct")
        # The first forecast year is not a judgement: it is guided and half reported, and
        # the seeded ramp is the rate that reaches it. So moving the plateau must leave
        # that year where it is and re-solve the ramp around it, or the slider would
        # walk the model off the one number in it that is already known.
        first = (plateau if now is None or ramp is None
                 else scalars["share_plateau"]
                 + (now - scalars["share_plateau"]) * math.exp(-ramp))
        gap_now, gap_first = now - plateau, first - plateau
        if gap_now * gap_first > 0:      # the plateau is still on the far side of year one
            scalars["share_ramp_pct"] = -math.log(gap_first / gap_now)
            scalars["share_plateau"] = plateau
        else:
            # A plateau at or inside the first year cannot be approached from where the
            # product already is. Refused rather than clamped: a slider that silently
            # stops meaning what it says is worse than one that says it cannot go there.
            return {"ok": False, "shaped_indications": 0, "pooled": pooled,
                    "missing": [f"share_plateau of {plateau:.0%} is not reachable: the "
                                f"product already holds {first:.1%} in the first "
                                f"forecast year, which guidance sets"]}

    shaped = 0
    for ind in inputs.get("indications") or []:
        scalars = ind.setdefault("scalars", {})
        if scalars.get("prevalence") is None:
            continue                    # no pool here, so no ramp to give it
        if peak is not None and scalars.get("penetration_peak_pct") is None:
            scalars["penetration_peak_pct"] = peak
        if midpoint is not None and scalars.get("ramp_midpoint_year") is None:
            scalars["ramp_midpoint_year"] = midpoint
        shaped += 1
    try:
        result = forecast.build(inputs)
    except forecast.ForecastError as err:
        return {"ok": False, "missing": err.missing, "shaped_indications": shaped,
                "pooled": pooled}
    return {"ok": True, "shaped_indications": shaped, "pooled": pooled,
            "peak": peak, "midpoint": midpoint,
            "franchise": result.get("franchise"), "is_franchise": is_franchise,
            "plateau": scalars.get("share_plateau") if is_franchise else None,
            "years": result["years"], "patients": result["patients"],
            "revenue": result["revenue_after_loe"],
            "rnpv": result["rnpv"], "npv": result["npv"],
            "wacc": result["wacc"], "pos": result["pos"],
            "loe_year": result.get("loe_year")}


def _template():
    return [{"key": key, "hint": hint, "kind": kind}
            for key, hint, kind in assumptions_module.TEMPLATE["one_time"]]


def save_assumptions(db_path, ticker: str, asset_id: int, rows: list[dict],
                     scenario: str = "base", *, reason: str | None = None,
                     rationale: str | None = None, trigger_ref: str | None = None,
                     changed_by: str | None = None, event_id: str | None = None,
                     rule_id: str | None = None):
    """Write the editor's rows, snapshot the resulting forecast, return the new state.

    Scoped to the ticker first, the save_product_notes idiom: a row cannot be written
    against another company's asset by id alone.

    The write goes in the ledger as one batch (assumption_log), with the valuation on
    either side of it. The rNPV before is read first, because once the rows are written
    the number that stood before them cannot be recovered: that is the whole reason the
    ledger exists.
    """
    before = asset_forecast(db_path, ticker, asset_id, scenario)
    rnpv_before = ((before or {}).get("result") or {}).get("rnpv") if (
        before and before.get("ok")) else None
    batch = assumption_log.new_batch()
    conn = db.get_connection(db_path)
    try:
        company = _company(conn, ticker)
        if company is None:
            return None
        if _accessible(conn, company["id"], asset_id, ticker) is None:
            return None
        written = assumptions_module.save(
            conn, asset_id, rows, reason=reason, rationale=rationale,
            trigger_ref=trigger_ref, changed_by=changed_by, batch_id=batch,
            event_id=event_id, rule_id=rule_id)
        conn.commit()
    finally:
        conn.close()
    state = asset_forecast(db_path, ticker, asset_id, scenario)
    rnpv_after = ((state or {}).get("result") or {}).get("rnpv") if (
        state and state.get("ok")) else None
    conn = db.get_connection(db_path)
    try:
        assumption_log.price_batch(conn, batch, rnpv_before, rnpv_after)
        if state and state.get("ok"):
            assumptions_module.snapshot(conn, asset_id, scenario, state["result"])
        conn.commit()
    finally:
        conn.close()
    return {"written": written, "state": state, "batch_id": batch,
            "rnpv_before": rnpv_before, "rnpv_after": rnpv_after}


RATE_STEPS = (-0.06, -0.03, 0.0, 0.03, 0.06)
LEVEL_FACTORS = (0.78, 0.89, 1.0, 1.11, 1.22)


def _sig(value: float, digits: int = 4) -> float:
    """A grid value rounded to significant figures, not decimal places, so a net price
    of a few thousand dollars (0.004mm) keeps five distinct steps."""
    return float(f"{value:.{digits}g}")


def grid_axis(mode, scalars: dict, price) -> dict:
    """The input a build's mode makes its revenue from, and five values around it.

    The workbook's grid is WACC x net price, and a net price is what a patient build
    multiplies. The other modes never read one: a marketed product grows reported
    revenue at its own rate, a franchise member takes a share of a pool that grows at
    the pool's rate, and a launch climbs to a published peak. A grid over a price those
    builds ignore is the same figure twenty-five times, so the axis follows the mode.

    Returns {"key", "values", "kind", "basis", "label", "reason"}: a rate moves by three
    and six points either way, a level by 11% and 22%. The centre is the value the
    build read, unrounded, so the middle cell is the model's own figure. Where that
    value is not on file, ``values`` is None and ``reason`` says why: the axis is
    refused rather than centred on nought. Pure.
    """
    scalars = scalars or {}
    if mode == "marketed":
        key, kind = "revenue_growth_pct", "rate"
        basis, label = "near-term revenue growth, before erosion", "growth"
        centre = scalars.get(key)
    elif mode == "franchise":
        key, kind = "franchise_growth_pct", "rate"
        basis, label = "growth of the franchise pool, before erosion", "pool growth"
        centre = scalars.get(key)
    elif mode == "launch":
        key, kind = "peak_revenue_musd", "level"
        basis, label = "published peak sales", "peak, mm"
        centre = scalars.get(key)
    elif mode in ("chronic", "one_time"):
        key, kind = "net_price_per_patient", "level"
        basis, label = "net price per patient", "net price, mm"
        centre = price
    else:
        return {"key": None, "values": None, "kind": None, "basis": None, "label": None,
                "reason": f"no second axis for therapy mode '{mode}'"}
    out = {"key": key, "values": None, "kind": kind, "basis": basis, "label": label,
           "reason": None}
    if centre is None:
        return {**out, "reason": f"{key} is not on file, so the {label} axis has no "
                                 "centre"}
    if kind == "rate":
        values = [centre if step == 0 else round(centre + step, 4) for step in RATE_STEPS]
    else:
        values = [centre if factor == 1.0 else _sig(centre * factor)
                  for factor in LEVEL_FACTORS]
    return {**out, "values": values}


def sensitivity(db_path, ticker: str, asset_id: int, scenario: str = "base",
                preset: str = "price"):
    """The two grids the roadmap names, over the asset's live assumptions.

    "price" is the workbook's WACC x net price, with the second axis the input the
    build's mode makes revenue from (``grid_axis``): net price for a patient build,
    growth for a marketed product, pool growth for a franchise member and the published
    peak for a launch. "loe" is LOE year x year-one erosion, the axis pair that cannot
    be pinned from owned data, which is why it is a grid.
    """
    conn = db.get_connection(db_path)
    try:
        company = _company(conn, ticker)
        if company is None or _accessible(conn, company["id"], asset_id,
                                          ticker) is None:
            return None
        inputs = assumptions_module.load(conn, asset_id, scenario)
    finally:
        conn.close()
    try:
        built = forecast.build(inputs)
    except forecast.ForecastError as err:
        return {"ok": False, "missing": err.missing}
    if preset == "loe" and built.get("loe_in_base"):
        # The record puts the loss in the reported revenue already, where neither its year
        # nor its first-year fall can move the value, so a grid would be one figure
        # repeated.
        reason = (f"the loss of exclusivity on file ({built.get('loe_year') or 'already past'}) "
                  "is already in the reported revenue, so neither its year nor the year-one "
                  "erosion moves the value")
        return {"ok": False, "missing": [reason], "reason": reason}
    if preset == "loe":
        loe_year = built["loe_year"] or (built["dcf_years"][-1])
        xs = [loe_year - offset for offset in (6, 4, 2, 0)]
        grid = forecast.sensitivity(inputs, "loe_year", xs,
                                    "erosion_year1_pct", [0.25, 0.40, 0.60, 0.80])
        bases = {"x": built["loe_basis"] or "assumed",
                 "y": built["erosion_basis"] or "assumed"}
    else:
        rate = built["wacc"]
        # The second axis is whatever the mode builds revenue from, chosen by the mode
        # rather than by whether a price happens to be on file: Journavx carries a price
        # and is grown from reported revenue, so a price axis left it flat.
        axis = grid_axis(built.get("mode"), inputs["scalars"],
                         forecast.net_price(inputs["scalars"]))
        if axis["values"] is None:
            return {"ok": False, "missing": [axis["reason"]]}
        # The centre of each axis is the live value itself, unrounded, so the middle
        # cell is the model's own figure and can be marked as such.
        xs = [rate if step == 0 else round(rate + step, 4)
              for step in (-0.02, -0.01, 0.0, 0.01, 0.02)]
        grid = forecast.sensitivity(inputs, "wacc", xs, axis["key"], axis["values"])
        bases = {"x": built["wacc_basis"], "y": axis["basis"]}
        labels = {"x": "WACC", "y": axis["label"]}
    if preset == "loe":
        labels = {"x": "LOE year", "y": "year-one erosion"}
    return {"ok": True, "preset": preset, "bases": bases, "labels": labels, **grid}


def whatif(db_path, ticker: str, asset_id: int, scenario: str = "base",
           volume=None, price=None, wacc=None, pos=None, growth=None,
           terminal_growth=None, loe_year=None, erosion=None):
    """The slider endpoint: the engine run twice, base beside the variation.

    Each lever is a real driver rather than a scaler of the answer, and which ones
    apply depends on how the product is built. A patient-built forecast has four:
    volume multiplies the patient curve, which is the acceptance lever the CASGEVY
    audit surfaced and the one the workbook's own scenario block varies; price sets the
    net price per patient; WACC and PoS replace the derived values outright, PoS
    stripping the composite factors first because factors beat a stated value in the
    engine.

    A product anchored on reported revenue has no patient curve and no price, so
    volume and price move nothing on it, and 297 of the 323 forecasts on file are
    built that way. Its levers are the ones its mode reads: the near-term growth rate,
    the long-run rate it fades to, the year exclusivity ends and how much goes in the
    year after. Those four are here for exactly that reason.

    Growth and volume follow the mode the way the sensitivity grid does (``grid_axis``).
    Growth sets the rate the build grows from: the product's own for a marketed product,
    the pool's for a franchise member, whose own revenue growth the engine never reads.
    A launch has neither a patient curve nor a rate; its size is the published peak, so
    volume is the multiple on that peak. A lever the build does not read is named in
    ``ignored`` with the reason, rather than returned as a variation that did nothing.

    Everything is recomputed by the same engine as the base, so a slider cannot say
    anything the model itself would not.
    """
    conn = db.get_connection(db_path)
    try:
        company = _company(conn, ticker)
        if company is None or _accessible(conn, company["id"], asset_id,
                                          ticker) is None:
            return None
        inputs = assumptions_module.load(conn, asset_id, scenario)
    finally:
        conn.close()

    def slim(result):
        return {"years": result["years"], "revenue": result["revenue_after_loe"],
                "revenue_pre_loe": result["revenue"],
                "patients": result["patients"]["total"],
                "rnpv": result["rnpv"], "npv": result["npv"],
                "owner_rnpv": result["owner_rnpv"],
                "partner_rnpv": result["partner_rnpv"],
                "pv_fcff": result["pv_fcff"], "terminal_pv": result["terminal_pv"],
                "wacc": result["wacc"], "pos": result["pos"],
                "loe_year": result.get("loe_year"), "pnl": result.get("pnl")}

    try:
        base = forecast.build(inputs)
    except forecast.ForecastError as err:
        return {"ok": False, "missing": err.missing}

    varied_inputs = copy.deepcopy(inputs)
    scalars = varied_inputs["scalars"]
    mode = base.get("mode")
    axis = grid_axis(mode, inputs.get("scalars") or {},
                     forecast.net_price(inputs.get("scalars") or {}))
    ignored: dict = {}
    if volume is not None:
        for ind in varied_inputs.get("indications") or []:
            series = (ind.get("series") or {}).get("new_patients")
            if series:
                for year in series:
                    series[year] = series[year] * volume
            if (ind.get("scalars") or {}).get("penetration_peak_pct") is not None:
                ind["scalars"]["penetration_peak_pct"] *= volume
        if mode == "launch" and scalars.get("peak_revenue_musd") is not None:
            # A launch builds no patient curve: its size is the published peak, the
            # level its sensitivity grid also scales, so volume is the multiple on it.
            scalars["peak_revenue_musd"] = scalars["peak_revenue_musd"] * volume
        elif mode in ("marketed", "franchise"):
            ignored["volume"] = (f"a {mode} build is anchored on reported revenue and "
                                 "has no patient curve to scale")
    if price is not None:
        scalars["net_price_per_patient"] = price
        if mode not in ("chronic", "one_time"):
            ignored["price"] = f"a {mode} build reads no net price per patient"
        # A layer priced on its own moves by the same proportion as the asset's price:
        # the axis is the price of the product, and TAR-210's intravesical course on
        # Balversa carries a price of its own, so the grid read flat once it had one.
        centre = forecast.net_price(inputs.get("scalars") or {})
        if centre:
            factor = price / centre
            for ind in varied_inputs.get("indications") or []:
                own = ind.get("scalars") or {}
                for key in ("net_price_per_patient", "list_price_per_patient"):
                    if own.get(key) is not None:
                        own[key] = own[key] * factor
    if wacc is not None:
        scalars["wacc"] = wacc
    if pos is not None:
        for key in ("pos_regulatory", "pos_launch", "pos_reimbursement",
                    "pos_durability"):
            scalars.pop(key, None)
        scalars["pos"] = pos
    if growth is not None:
        if axis["kind"] == "rate":
            # The rate the mode grows from: the product's own, or its pool's.
            scalars[axis["key"]] = growth
        elif mode == "launch":
            ignored["growth"] = ("a launch build climbs to a published peak and reads "
                                 "no growth rate; volume scales the peak")
        else:
            ignored["growth"] = (f"a {mode} build is made from patients and a net "
                                 "price and reads no growth rate")
    if terminal_growth is not None:
        scalars["terminal_growth_pct"] = terminal_growth
    if loe_year is not None:
        # A scalar loe_year moves the cliff the record puts ahead, which is the point: the
        # slider asks what the product is worth if the cliff comes earlier or later. A loss
        # the record already puts in the reported revenue cannot be moved, and the engine
        # keeps the record's year there, so the lever is named as one that did nothing.
        scalars["loe_year"] = int(loe_year)
        if base.get("loe_in_base"):
            ignored["loe_year"] = (f"the loss of exclusivity on file "
                                   f"({base.get('loe_year') or 'already past'}) is already in "
                                   "the reported revenue, so moving its year changes nothing")
    if erosion is not None:
        scalars["erosion_year1_pct"] = erosion
        if scalars.get("erosion_decay_pct") is None:
            # The default pair travels together. Overriding only the first year would
            # leave the decay at nothing, and a cliff with no slope after it is not
            # what any erosion evidence describes.
            default = forecast.erosion_default(inputs)[0]
            if default:
                scalars["erosion_decay_pct"] = default["decay_pct"]
    try:
        varied = forecast.build(varied_inputs)
    except forecast.ForecastError as err:
        return {"ok": False, "missing": err.missing}
    return {"ok": True, "base": slim(base), "varied": slim(varied),
            "overrides": {"volume": volume, "price": price, "wacc": wacc,
                          "pos": pos, "growth": growth,
                          "terminal_growth": terminal_growth,
                          "loe_year": loe_year, "erosion": erosion},
            "growth_key": axis["key"] if axis["kind"] == "rate" else None,
            "ignored": ignored}


def _to_price_units(conn, company_id: int, ordinary: float):
    """A count of ordinary shares, turned into the divisor described above.

    Two steps. The depositary ratio, because a share and a share are not the same thing:
    AstraZeneca's ADS is half an ordinary share and GSK's is two, so dividing an rNPV by
    ordinary shares puts one at twice the price it should be compared with and the other
    at half. Then the exchange rate, folded into the divisor rather than applied to the
    rNPV, so that every caller dividing by this gets dollars without knowing it needs to.
    A dollar filer has neither a ratio nor a rate and comes back unchanged.
    """
    company = conn.execute(
        "SELECT ticker, reporting_currency FROM companies WHERE id = ?",
        (company_id,)).fetchone()
    ratio = conn.execute(
        "SELECT ordinary_per_adr FROM adr_ratios WHERE ticker = ?",
        (company["ticker"],)).fetchone() if company else None
    per_adr = ratio["ordinary_per_adr"] if ratio and ratio["ordinary_per_adr"] else 1.0
    shares = ordinary / per_adr
    currency = (company["reporting_currency"] or "USD") if company else "USD"
    if currency == "USD":
        return shares
    # Through fx, not raw SQL. This was the one place in the app that read fx_rates
    # directly, so the module that owns every other rate did not own the largest
    # per-unit sensitivity in the valuation: a 2% stronger krone is 2% more dollars of
    # Novo per share against an unchanged dollar price. It also reported no date, so a
    # per-share figure could not say which day's rate made it.
    import fx as fx_module
    rates = fx_module.latest_usd_rates(None if conn is None else _db_of(conn))
    rate = rates.get(currency)
    if not rate:
        return None            # an rNPV in kroner divided by shares is not a dollar figure
    return shares / rate


def _db_of(conn):
    """The file a connection is open on, so a module read can join a caller's database.

    fx takes a path rather than a connection, and every caller here holds a connection
    to a database a test may have put somewhere temporary.
    """
    row = conn.execute("PRAGMA database_list").fetchone()
    return (row["file"] or None) if row is not None else None


def price_unit_rate(conn, company_id: int) -> dict:
    """{currency, rate, as_of} for the translation a per-share figure used.

    Split out so the figure can say which day's rate made it. A dollar filer needs no
    rate and says so rather than reporting one it did not use.
    """
    company = conn.execute(
        "SELECT reporting_currency FROM companies WHERE id = ?",
        (company_id,)).fetchone()
    currency = (company["reporting_currency"] or "USD") if company else "USD"
    if currency == "USD":
        return {"currency": "USD", "rate": None, "as_of": None}
    import fx as fx_module
    rates = fx_module.latest_usd_rates(_db_of(conn))
    return {"currency": currency, "rate": rates.get(currency),
            "as_of": rates.get("as_of")}


# The limit comps_valuation already applies when it compares two share counts for the
# market cap: beyond it they are not two measurements of one thing and one is in the
# wrong scale. It belongs here as well, because the divisor the rNPV is read through is
# the same count. Iovance tags its weighted diluted shares in thousands, 450,189 against
# 452,971,432 outstanding, and comps caught that while the sum of the parts did not: it
# divided by the smaller and put Iovance's cash at $833 a share against a $9.56 close.
SHARE_SCALE_LIMIT = 5


def share_count_pick(conn, company_id: int):
    """(metric, row, scaled) for the filed share count the divisor is read from, or
    (None, None, False).

    The rule: the newest weighted average diluted count the company has filed, the
    quarter's or the year's, whichever period ended later, and the quarter's where both
    end on one day. The cover page only where no weighted count is filed, or where the
    two cannot both be share counts (SHARE_SCALE_LIMIT). ``scaled`` is True where that
    exception is what chose the cover count, which is why comps has no second count to
    read the market cap against.

    The quarter's count is the same concept as the year's and three to twelve months
    fresher. Before this rule only the year's was read, so on 2026-12-01 the divisor
    was the 2025 average while net cash was the 30 September 2026 balance sheet: a
    company that raised money in between had the cash counted and the shares not.
    Measured that day on the 60 companies that move from the year's count to the
    quarter's: the quarter's is a median 5.4% above the year's, more than 10% above it
    for 24 and more than 50% above it for 7 (Century 139%, Altimmune 133%, Korro 90%),
    and below it for 11, where shares were bought back or a profitable year's option
    dilution fell away in a loss-making quarter (Exelixis 9%, Abeona 13%).

    Not the cover page, though it is newer still. It is one class of stock where there
    are two, it is dated weeks after the balance sheet and so counts shares whose cash
    is not in it, it leaves out pre-funded warrants (Solid Biosciences: 111.6mm on the
    cover against 151.0mm weighted, which counts the 40.1mm warrants), it carries no
    option dilution, and it can be years old (Regeneron's is from 2012).

    A nine-month or six-month average is never read: it is staler than the quarter that
    ends it. A filer with no quarterly XBRL (a 20-F filer, Roche, Bayer) has no
    quarter's row and stays on what it had.

    What the rule does not reach. An average over the quarter carries only part of the
    shares issued inside it: Cabaletta's warrants were exercised around 12 September
    2026 and its quarter's average is 186.8mm against 215.7mm on the cover. And from the
    10-K until the first quarter's 10-Q the newest period is the year again.
    """
    weighted = conn.execute(
        """SELECT value, period_type, period_end FROM financials
            WHERE company_id = ? AND metric = 'WeightedAverageDilutedShares'
              AND period_type IN ('FY', 'Q') AND value > 0
            ORDER BY period_end DESC,
                     CASE period_type WHEN 'Q' THEN 0 ELSE 1 END LIMIT 1""",
        (company_id,)).fetchone()
    outstanding = conn.execute(
        """SELECT value, period_type, period_end FROM financials
            WHERE company_id = ? AND metric = 'SharesOutstanding'
              AND period_type IN ('FY', 'instant') ORDER BY fiscal_year DESC,
            period_end DESC LIMIT 1""", (company_id,)).fetchone()
    if not (outstanding and outstanding["value"]):
        outstanding = None
    if (weighted and outstanding
            and outstanding["value"] / weighted["value"] > SHARE_SCALE_LIMIT):
        return "SharesOutstanding", outstanding, True
    if weighted:
        return "WeightedAverageDilutedShares", weighted, False
    if outstanding:
        return "SharesOutstanding", outstanding, False
    return None, None, False


def _share_count_row(conn, company_id: int):
    """The filed share count the divisor is read from, {value, period_end}, or None where
    only the earnings-per-share route is left."""
    return share_count_pick(conn, company_id)[1]


def _diluted_shares(conn, company_id: int):
    """The divisor that turns an rNPV into a figure per share the price can be read against.

    Not simply a share count, and the difference matters for a filer that does not report
    in dollars. An rNPV is in the currency of the accounts it was built from, Sanofi's in
    euro and Novo's in kroner, while the price on file is what the American depositary
    share trades at in dollars. Two conversions stand between them, and both are folded
    in here so every caller gets a figure that can be compared with the price rather than
    one that is out by an exchange rate, a depositary ratio, or both.

    A foreign private issuer tags neither a diluted share count nor a shares outstanding:
    AstraZeneca and Novartis file neither, so their rNPV had nowhere to go and the company
    call showed nothing at all for two of the largest names in the universe. Every filer
    states earnings per share though, and net income over it is the share count that
    produced it.

    Then the unit. The price on file is what the ADR trades at, and the count derived from
    a foreign filer's accounts is of ordinary shares, which are not the same thing:
    AstraZeneca's ADS is half an ordinary share, so dividing by ordinary shares would put
    its per-share figure at twice the number the price can be compared with. The curated
    ADR ratio converts one to the other.
    """
    row = _share_count_row(conn, company_id)
    ordinary = row["value"] if row else None
    if ordinary:
        # Shares the filed count does not hold yet: an issue since it, or a security that
        # is common stock in all but name and has not converted (issued_after.py).
        ordinary += _issued_since(conn, company_id, row)
        return _to_price_units(conn, company_id, ordinary)
    income = conn.execute(
        """SELECT value, fiscal_year FROM financials WHERE company_id = ?
            AND metric = 'NetIncomeLoss' AND period_type = 'FY'
            ORDER BY fiscal_year DESC LIMIT 1""", (company_id,)).fetchone()
    if not (income and income["value"]):
        return None
    eps = conn.execute(
        """SELECT value FROM financials WHERE company_id = ? AND metric =
            'EarningsPerShareDiluted' AND period_type = 'FY' AND fiscal_year = ?""",
        (company_id, income["fiscal_year"])).fetchone()
    if not (eps and eps["value"]):
        return None
    ordinary = income["value"] / eps["value"]
    return _to_price_units(conn, company_id, ordinary) if ordinary > 0 else None


AWARDS_MAX_LAG_DAYS = 400      # award counts older than this before the share count are not read


def award_overhang(conn, company_id: int):
    """{options, strike, units, as_of, options_as_of}: the share awards the divisor leaves
    out, or None where it leaves none out or the book holds no count of them.

    A diluted average counts options and units by the treasury method, but only in a
    period with a profit: in a loss every award is anti-dilutive, and the filer leaves it
    out. So a loss-maker's divisor is its basic count, and a value read against it gives
    the holders of its options and units a share of the company for nothing (audit W1-15,
    W5-14: Praxis's 1.87mm options at $103.06 and 0.66mm units, all outside its 29.18mm).
    The cover count holds no awards either. Dollar filers whose price is a share, not a
    depositary receipt, only: a strike per ordinary share in the reporting currency is
    compared with a value in the price's units, and those are the same only there.
    """
    import datetime as dt
    metric, row, _scaled = share_count_pick(conn, company_id)
    if row is None:
        return None
    company = conn.execute("SELECT reporting_currency FROM companies WHERE id = ?",
                           (company_id,)).fetchone()
    if (company is None or (company["reporting_currency"] or "USD") != "USD"
            or abs(_to_price_units(conn, company_id, 1e6) / 1e6 - 1.0) > 1e-9):
        return None
    if metric == "WeightedAverageDilutedShares":
        income = conn.execute(
            """SELECT value FROM financials WHERE company_id = ? AND metric = 'NetIncomeLoss'
                AND period_type = ? AND period_end = ?""",
            (company_id, row["period_type"], row["period_end"])).fetchone()
        if income is None or income["value"] is None or income["value"] >= 0:
            return None                      # a profit: the awards are in the count already

    def newest(name):
        return conn.execute(
            """SELECT value, period_end FROM financials WHERE company_id = ? AND metric = ?
                AND period_type = 'instant' AND value IS NOT NULL
                ORDER BY period_end DESC LIMIT 1""", (company_id, name)).fetchone()

    def fresh(found):
        try:
            gap = (dt.date.fromisoformat(str(row["period_end"])[:10])
                   - dt.date.fromisoformat(str(found["period_end"])[:10])).days
        except (TypeError, ValueError):
            return False
        return gap <= AWARDS_MAX_LAG_DAYS
    options, units = newest("OptionsOutstanding"), newest("UnvestedShareUnits")
    out = {"options": None, "strike": None, "units": None, "as_of": None,
           "options_as_of": None}
    if options and options["value"] > 0 and fresh(options):
        # The strike of the same population: the average price on the options' own date.
        strike = conn.execute(
            """SELECT value FROM financials WHERE company_id = ? AND period_type = 'instant'
                AND metric = 'OptionsExercisePrice' AND period_end = ?""",
            (company_id, options["period_end"])).fetchone()
        if strike and strike["value"] is not None and strike["value"] >= 0:
            out.update(options=options["value"], strike=strike["value"],
                       options_as_of=options["period_end"])
    if units and units["value"] > 0 and fresh(units):
        out.update(units=units["value"], as_of=units["period_end"])
    if out["options"] is None and out["units"] is None:
        return None
    out["as_of"] = out["as_of"] or out["options_as_of"]
    return out


def value_per_share(equity_mm, shares, awards=None):
    """Equity a share with the awards the divisor leaves out counted, by the treasury
    method at the model's own value. Units are shares. Options are exercised where the
    value a share is above their average strike, and their proceeds join the equity.

    With E equity, S shares, U units and N options at strike K, that is (E + N K) /
    (S + U + N) where E / (S + U) is above K, and E / (S + U) otherwise. Closed form, so
    the value is never iterated against itself.
    """
    if equity_mm is None or not shares:
        return None
    equity = equity_mm * 1e6
    units = (awards or {}).get("units") or 0.0
    options = (awards or {}).get("options") or 0.0
    strike = (awards or {}).get("strike")
    base = equity / (shares + units)
    if options and strike is not None and base > strike:
        return (equity + options * strike) / (shares + units + options)
    return base


def _issued_since(conn, company_id: int, count) -> float:
    """Common shares, as converted, the register holds for this company beyond its filed
    count. Nought for a company with no row, which is nearly all of them."""
    import issued_after
    row = conn.execute("SELECT ticker FROM companies WHERE id = ?", (company_id,)).fetchone()
    if row is None:
        return 0.0
    return issued_after.shares(row["ticker"], count["period_end"] if count else None)["total"] or 0.0


# --- what a catalyst is worth ---------------------------------------------------------
# A catalyst is priced from one of two places. Stated legs are an analyst's pos_success and
# pos_failure rows, and they always win, priced once, on the event the analyst tied them
# to. Derived legs are the gate pos_granular computes for a big pharma Phase 2 or 3 asset:
# the probability if its next gate passes, and nil if it fails, graded convention. A
# derived leg is priced only on the event that is that gate, and every other catalyst on
# the asset says why it is not.

_NCT = re.compile(r"NCT\d{8}")
_CTGOV_URL = "https://clinicaltrials.gov/study/"
LEGS = ("pos_success", "pos_failure")
# The FDA decision itself, and the regulatory events that only inform it.
DECISION_KINDS = ("PDUFA", "regulatory decision")
ADVISORY_KINDS = ("AdCom", "EMA decision")
# Whether a priced derived row can be resolved by a click. Recording a derived outcome
# writes a resolved catalyst the daily refresh has to keep, and the 06:00 job runs the
# main branch. It was off while main's derive_readouts deleted a resolved derived row once
# its trial left the window. Main has kept resolved rows, and their recorded day, since
# d6dba2f and 8e09039 merged with #3 on 2026-10-30. The switch and its note stay, so it
# can be turned off again without touching the views.
DERIVED_RESOLVE = True
DERIVED_RESOLVE_NOTE = ("Recording this outcome is switched off until the daily refresh "
                        "keeps resolved readouts.")
RESOLVE_NOTES = {
    "p2_to_p3": ("A Phase 2 result moves the model when its Phase 3 starts or the "
                 "programme is retired."),
    "nda_to_approval": "An FDA decision resolves when openFDA lists the approval.",
}
# Every reason a catalyst carries no stake, in the order they are tested.
STAKE_REASONS = ("no_forecast", "stated_elsewhere", "legs_spent", "nil", "no_gate",
                 "regulatory_not_gate", "not_a_gate", "no_trial_link", "past_gate",
                 "not_gate_phase", "phase_ahead_of_book", "other_indication",
                 "same_gate_later", "already_approved", "needs_layer", "in_the_base",
                 "no_indication_link", "programme_stopped", "settled_nil", "no_free_data")


# Columns a stake row is read with that are not part of the payload.
_ROW_ONLY = ("owner_company_id", "own_asset_id")


# A registry readout belongs to the asset its study is mapped to. The refresh keeps that
# mapping current; the catalyst's own asset_id is written once, when the row is derived,
# and 273 readouts on the book carry none while their study is mapped (MariTide's
# Phase 3, Retatrutide's TRIUMPH-1). Other catalysts keep their own.
_TRIAL_JOIN = (f"LEFT JOIN trials t ON cat.source_url LIKE '{_CTGOV_URL}%'"
               f" AND t.nct_id = substr(cat.source_url, {len(_CTGOV_URL) + 1})")
_ASSET_OF = "COALESCE(t.asset_id, cat.asset_id)"
# The day a catalyst is expected: the company's date where it has given one (migration
# 110), else the register's own.
_DUE = "COALESCE(cat.guided_date, cat.expected_date)"


def _stake_rows(conn, company, ticker: str, *, asset_id=None, include_id=None) -> list:
    """Pending catalysts on the company's own or partnered assets dated from today, or
    one asset's; ``include_id`` adds that catalyst whatever its date, so a readout
    resolved after its estimated day is read by the same rule as the calendar."""
    # A readout the company has dated is expected on the company's date: that is the
    # day it is listed, ordered and priced by here, and why a study past its registry
    # date is still on the calendar. The registry's own date rides beside it.
    query = f"""SELECT cat.id, cat.catalyst_type,
                       {_DUE} AS expected_date,
                       CASE WHEN cat.guided_date IS NOT NULL THEN cat.guided_confidence
                            ELSE cat.date_confidence END AS date_confidence,
                       cat.expected_date AS registry_date, cat.guided_date,
                       cat.guided_confidence, cat.guided_source_url, cat.guided_note,
                       cat.guided_basis, cat.timing_checked_on, cat.result_due_by,
                       cat.title, cat.description, cat.source_url,
                       cat.is_curated, {_ASSET_OF} AS asset_id, cat.asset_indication_id,
                       cat.asset_id AS own_asset_id,
                       COALESCE(a.brand_name, a.generic_name) AS asset_name,
                       a.owner_company_id
                  FROM catalysts cat {_TRIAL_JOIN}
                  JOIN assets a ON a.id = {_ASSET_OF}
                 WHERE cat.status = 'pending'
                   AND ({_DUE} >= date('now') OR cat.id = ?)
                   AND (a.owner_company_id = ? OR a.id IN
                        (SELECT asset_id FROM assumptions WHERE key = 'partner_ticker'
                           AND UPPER(COALESCE(text_value, '')) = ?))"""
    params = [include_id, company["id"], ticker.upper()]
    if asset_id is not None:
        query += " AND a.id = ?"
        params.append(asset_id)
    return [dict(r) for r in conn.execute(query + f" ORDER BY {_DUE}, cat.id", params)]


def _legs_state(conn, asset_id: int) -> dict:
    """What every catalyst on one asset is priced from: the base forecast built once,
    and its stated legs or its derived ones."""
    inputs = assumptions_module.load(conn, asset_id)
    scalars = inputs.get("scalars") or {}
    try:
        built, missing = forecast.build(inputs), None
    except forecast.ForecastError as err:
        built, missing = None, list(err.missing or [])
    state = {"built": built, "missing": missing, "share": scalars.get("economics_share"),
             "placement": inputs.get("pos_granular"), "stated": None, "legs": None,
             "gathered": None, "ignored": None, "asset_id": asset_id, "cited": []}
    on_file = {key: scalars.get(key) for key in LEGS}
    if all(v is not None for v in on_file.values()):
        state["stated"] = on_file
        state["cited"] = _cited_studies(conn, asset_id)
        state["spent"] = _legs_spent(conn, asset_id)
        return state
    lone = [key for key, v in on_file.items() if v is not None]
    if lone:
        other = next(key for key in LEGS if key not in lone)
        state["ignored"] = (f"{lone[0]} is on file without {other}, so it is not used "
                            f"and the derived legs price the gate")
    if built is not None and state["placement"]:
        state["legs"], state["gathered"] = pos_granular.legs_for_inputs(
            conn, asset_id, inputs)
    return state


# The stamp ``_resolve_stated`` leaves on the asset's pos row when it steps it to a leg.
_RESOLVED_STAMP = re.compile(r"^catalyst (\d+) resolved (met|missed)\b")


def _legs_spent(conn, asset_id: int) -> dict | None:
    """{catalyst_id, outcome} where the stated legs on file have already been applied.

    Stated legs are one event's answer. Resolving that event steps the asset's pos to
    the leg that happened and stamps the row, and the legs stay on file. Read again,
    they priced the asset's next catalyst as though they were written for it: on
    2026-11-30 Summit's HARMONi-3 squamous readout resolved met, pos went to its success
    leg of 0.4841, and the non-squamous readout of 2027 was then priced on the same
    pair, a success worth nothing and a failure worth the squamous failure. Until new
    legs are stated the next event has none."""
    row = conn.execute(
        """SELECT source FROM assumptions WHERE asset_id = ? AND scenario = 'base'
              AND key = 'pos' AND indication_id IS NULL AND year IS NULL
            ORDER BY id DESC LIMIT 1""", (asset_id,)).fetchone()
    hit = _RESOLVED_STAMP.match((row["source"] if row else None) or "")
    return {"catalyst_id": int(hit.group(1)), "outcome": hit.group(2)} if hit else None


def _cited_studies(conn, asset_id: int) -> list:
    """The registry studies the stated legs cite in their own sources, in the order
    first cited: the event the analyst priced them on."""
    out = []
    for r in conn.execute(
            """SELECT source FROM assumptions WHERE asset_id = ? AND scenario = 'base'
                  AND key IN ('pos_success', 'pos_failure') AND indication_id IS NULL
                  AND year IS NULL AND value IS NOT NULL ORDER BY key DESC, id""",
            (asset_id,)):
        for nct in _NCT.findall(r["source"] or ""):
            if nct not in out:
                out.append(nct)
    return out


def _stated_choice(conn, rows: list, state: dict) -> tuple:
    """(the id of the one catalyst the stated legs are priced on or None, {id: why} for
    every other row of the asset).

    Stated legs are one event's answer, the analyst's, so they price one catalyst: one
    that names a study the legs' sources cite, else one the analyst tied to the asset
    itself (the catalyst's own asset id), the earliest first. A readout that reaches the
    asset only through its study is another trial's result: pricing the legs on it lists
    one risk once per study and lets that study's result step the asset's probability."""
    cited, asset_id = state["cited"], state["asset_id"]
    ranked = []
    for row in rows:
        nct, _ = _catalyst_trial(conn, row)
        if nct and nct in cited:
            ranked.append(((0, row["expected_date"] or "", row["id"]), row))
        elif row.get("own_asset_id") == asset_id:
            ranked.append(((1, row["expected_date"] or "", row["id"]), row))
    ranked.sort(key=lambda pair: pair[0])
    lead = ranked[0][1] if ranked else None
    tied = {row["id"] for _, row in ranked}
    said = _and(cited) if cited else None
    why = {}
    for row in rows:
        if lead is not None and row["id"] == lead["id"]:
            continue
        if row["id"] in tied:
            why[row["id"]] = (f"The stated legs on file are priced once, on catalyst "
                              f"{lead['id']} ({lead['expected_date']}), so this one is not "
                              f"priced twice.")
        elif lead is not None:
            why[row["id"]] = (f"The stated legs on file are tied to catalyst {lead['id']}"
                              + (f" ({said})" if said else "") + ", and this event reaches "
                              f"the asset only through its study, so it is not priced "
                              f"against them.")
        else:
            why[row["id"]] = ("The stated legs on file are tied to no event in the "
                              "calendar" + (f" (they cite {said})" if said else "")
                              + ", and this one reaches the asset only through its study, "
                              "so it is not priced against them.")
    return (lead["id"] if lead is not None else None), why


def _and(words: list) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _catalyst_trial(conn, row: dict) -> tuple:
    """(nct_id, trials row) behind a catalyst: the registry page it points at, else an
    NCT number in its link or its text."""
    url = row.get("source_url") or ""
    nct = url[len(_CTGOV_URL):] if url.startswith(_CTGOV_URL) else None
    if not nct:
        found = _NCT.search(url) or _NCT.search(row.get("description") or "")
        nct = found.group(0) if found else None
    if not nct:
        return None, None
    trial = conn.execute(
        "SELECT nct_id, asset_id, phase, primary_completion_date FROM trials"
        " WHERE nct_id = ?", (nct,)).fetchone()
    return nct, (dict(trial) if trial else None)


def _filing_in_model(conn, row: dict, gathered: dict) -> tuple:
    """(True, None) where a regulatory catalyst is for an indication the forecast
    values, else (False, why). The test applications.filed_for applies to a filing."""
    link = row.get("asset_indication_id")
    if link is None:
        return False, "the filing names no indication this asset carries"
    if link == gathered.get("lead_indication_id"):
        return True, None
    found = conn.execute(
        "SELECT i.name, i.mesh_id FROM asset_indications ai"
        "  JOIN indications i ON i.id = ai.indication_id WHERE ai.id = ?",
        (link,)).fetchone()
    if found and found["mesh_id"] in set(gathered.get("modelled_mesh") or ()):
        return True, None
    name = found["name"] if found else "an indication"
    return False, f"the filing is for {name}, which the forecast does not value"


def _curated_unvalued(conn, row: dict, gathered: dict) -> str | None:
    """The name of the curated sub-population the catalyst is linked to, where the
    forecast carries no base rows for it; else None."""
    link = row.get("asset_indication_id")
    if link is None or link == gathered.get("lead_indication_id"):
        return None
    pair = conn.execute(
        "SELECT ai.indication_id, i.name FROM asset_indications ai"
        "  JOIN indications i ON i.id = ai.indication_id WHERE ai.id = ?",
        (link,)).fetchone()
    if pair is None:
        return None
    # The general file only. A paediatric row is often valued on its parent row (PCV21's
    # infants, GSK's varicella vaccine), so a link to it says nothing about value.
    curated = {term for (asset_id, term) in indication_mapping.curated_subpopulations(
                   conn, [indication_mapping.SUBPOPULATION_CSV])
               if asset_id == row.get("asset_id")}
    if pair["name"] not in curated:
        return None
    valued = conn.execute(
        "SELECT 1 FROM assumptions WHERE asset_id = ? AND indication_id = ?"
        "   AND scenario = 'base' LIMIT 1",
        (row.get("asset_id"), pair["indication_id"])).fetchone()
    return None if valued else pair["name"]


def _gate_reason(conn, row: dict, state: dict) -> tuple:
    """(reason, why, nct, trial) for one catalyst on an asset with derived legs; the
    reason is None where the catalyst is the gate event."""
    import applications
    legs, gathered = state["legs"], state["gathered"]
    gate, label = legs["gate"], legs["label"]
    kind = row.get("catalyst_type") or ""
    if kind in DECISION_KINDS or kind in ADVISORY_KINDS:
        if kind in ADVISORY_KINDS:
            return ("regulatory_not_gate", "An advisory committee or an EMA opinion "
                    "informs the FDA decision but is not the gate the model prices.",
                    None, None)
        if gate != "nda_to_approval":
            return ("regulatory_not_gate", f"The asset's next gate is its "
                    f"{label.lower()}, so a regulatory date is not the event that "
                    f"decides it.", None, None)
        supplemental, why = applications.is_supplemental(
            conn, row["asset_id"], row.get("title"), row.get("description"))
        if supplemental:
            return ("regulatory_not_gate", f"The application expands a label rather "
                    f"than seeking a first approval: {why}.", None, None)
        ok, why = _filing_in_model(conn, row, gathered)
        if not ok:
            return "other_indication", f"Not the modelled decision: {why}.", None, None
        return None, None, None, None
    if kind != "data readout":
        return ("not_a_gate", f"A {kind or 'catalyst of no stated kind'} is not an event "
                "the gate model prices.", None, None)
    nct, trial = _catalyst_trial(conn, row)
    if trial is None or trial["asset_id"] != row["asset_id"]:
        return ("no_trial_link", "The catalyst names no registry study of this asset, so "
                "it cannot be tied to the gate.", nct, None)
    phase = trial["phase"] or "an unphased"
    if gate == "nda_to_approval":
        why = ("The stated PoS implies a filing, so the asset is read at the FDA decision "
               "and a readout is past its gate." if legs.get("placed") else
               "The asset is already at the FDA decision, so a readout is past its gate.")
        return "past_gate", why, nct, trial
    if trial["phase"] not in pos_granular.GATE_PHASES.get(gate, ()):
        if gate == "p2_to_p3" and trial["phase"] == "Phase 3":
            return ("phase_ahead_of_book", "The book holds this asset at Phase 2, so a "
                    "Phase 3 readout is ahead of the gate the model prices.", nct, trial)
        return ("not_gate_phase", f"A {phase} readout does not decide the asset's "
                f"{label.lower()}.", nct, trial)
    # A study an analyst has filed as a sub-population the forecast does not value is in
    # that sub-population, whatever broader descriptor the registry also gives it: the
    # chronic low back pain study of LY4065967 files 'Chronic Pain' too, and priced the
    # gate of the neuropathic pain the seed models.
    outside = _curated_unvalued(conn, row, gathered)
    if outside:
        return ("other_indication", f"The study is filed as {outside}, a sub-population "
                f"the forecast does not value, so its result does not decide the modelled "
                f"value.", nct, trial)
    modelled, indications = pos_granular.in_modelled(conn, nct, gathered["modelled_mesh"])
    if not modelled:
        blind = pos_granular.unread(indications, pos_granular.mesh_on_file(conn, nct))
        if blind:
            return ("other_indication", f"The study {blind}, so it cannot be matched to an "
                    f"indication the forecast values and its result does not decide the "
                    f"modelled value.", nct, trial)
        return ("other_indication", f"The study is in {', '.join(indications[:3])}, which "
                f"the forecast does not value, so its result does not decide the modelled "
                f"value.", nct, trial)
    return None, None, nct, trial


def _programme_stopped(conn, pair_id) -> str | None:
    """The analyst's own nil on one asset-indication pair, with the source they filed.

    A pair written to ``pos = 0`` is a programme its research has closed, and 46 of them
    carry one: Trodelvy's lung work after EVOKE-01 missed its overall survival endpoint
    and Gilead impaired the whole NSCLC intangible, Jemperli's after belrestotug was
    terminated, Vyvgart's Sjogren's after argenx discontinued UNITY. Their readouts read
    "needs_layer" before this, which asks the reader for a pool that would be built on a
    programme its own owner has written off, and counts them as research still to do.
    Asset-wide stops are a separate thing the view already drops (``retired_programmes``);
    this is the one indication of a product that still sells.
    """
    if not pair_id:
        return None
    pair = conn.execute("SELECT asset_id, indication_id FROM asset_indications"
                        " WHERE id = ?", (pair_id,)).fetchone()
    if pair is None:
        return None
    row = conn.execute("SELECT source FROM assumptions WHERE asset_id = ?"
                       "   AND indication_id = ? AND key = 'pos' AND value = 0.0",
                       (pair["asset_id"], pair["indication_id"])).fetchone()
    return ((row["source"] or "").strip() or None) if row is not None else None


def _indication_gap(conn, row: dict) -> str | None:
    """Why a catalyst carries no indication of the book's, or None where it does.

    Without one there is nothing to value: no layer, no pool, no label test. The row
    read "marketed or outside the gate model", which says nothing a reader can act on
    and is untrue of a marketed product. Each case here names what is missing instead.
    """
    if row.get("asset_indication_id"):
        return None
    # Only where the indication is the binding gap. A pipeline asset outside the gate
    # model is outside it for its own reasons, which the caller's words already give;
    # a marketed product's only route is the layer, and the layer needs an indication.
    marketed = conn.execute("SELECT is_marketed FROM assets WHERE id = ?",
                            (row.get("asset_id"),)).fetchone() if row.get("asset_id") else None
    if not (marketed and marketed["is_marketed"]):
        return None
    nct, trial = _catalyst_trial(conn, row)
    if trial is None:
        # A catalyst with no study of its own is already named by the reasons above: a
        # marketed asset is outside the gate model whether or not it carries a disease,
        # and that is the more useful half of the answer.
        return None
    study = conn.execute(
        "SELECT conditions, mesh_terms FROM trials WHERE nct_id = ?", (nct,)).fetchone()
    try:
        terms = indication_mapping.indications_for(
            study["conditions"],
            indication_mapping.parse_browse(study["mesh_terms"])) if study else []
    except Exception:                                      # noqa: BLE001 messy payload
        terms = []
    if not terms:
        return ("The study's conditions name no disease the book holds, so it cannot be "
                "tied to an indication and nothing can be valued against it.")
    held = {r["indication_id"] for r in conn.execute(
        "SELECT indication_id FROM asset_indications WHERE asset_id = ?",
        (row.get("asset_id"),))} if row.get("asset_id") else set()
    by_mesh = {r["mesh_id"]: r["id"] for r in conn.execute(
        "SELECT id, mesh_id FROM indications WHERE mesh_id IS NOT NULL")}
    hits = {by_mesh[t["id"]] for t in terms if t["id"] in by_mesh} & held
    if len(hits) > 1:
        return (f"The study spans {len(hits)} of the asset's indications, so it decides "
                f"no single one and the book has nowhere to put its result.")
    if not hits:
        return (f"The asset carries no indication for {terms[0]['term']}, the disease "
                f"the study is in.")
    return ("The study names one of the asset's indications but the catalyst was never "
            "tied to it.")


def _no_gate_reason(state: dict) -> tuple:
    """(reason, why) for an asset with no legs to price."""
    built, placement = state["built"], state["placement"]
    if not placement:
        return "no_gate", ("No success and failure legs are on file, and the asset is "
                           "outside the gate model: marketed, outside Phase 2 or 3, or "
                           "not a big pharma asset.")
    if built is None:
        return "no_forecast", ("No forecast can be built for this asset yet, so nothing "
                               "is at stake.")
    return "nil", ("The model already holds this asset at nil, so no gate is left to win "
                   "or lose.")


def _gate_note(legs: dict, gate_trial, gate_has_catalyst: bool) -> str:
    """Why the priced readout is not the study next_gate named."""
    if not gate_trial:
        return ("No open study in a modelled indication is dated at this gate, so the "
                "soonest dated readout at it is priced.")
    if legs.get("due"):
        return (f"The gate study {gate_trial} passed its completion date with no readout "
                f"on file, so the next dated readout at the same gate is priced.")
    if not gate_has_catalyst:
        return (f"The gate study {gate_trial} has no pending catalyst on file, so the "
                f"soonest dated readout at the same gate is priced.")
    return (f"This readout is dated ahead of the gate study {gate_trial}, so it is priced "
            f"as the gate.")


_LAYER_GATE_PHASES = {"Phase 3": "p3_to_nda", "Phase 2/3": "p3_to_nda",
                      "Phase 2": "p2_to_p3"}


def _one_population_legs(conn, row: dict) -> list:
    """The asset's indications a catalyst decides together, or [] where it decides none.

    A readout the registry files under several of an asset's diseases is normally left
    unlinked, because choosing one of them would be a guess. Sometimes it is not a
    choice: Saphnelo's NCT06455449 enrols idiopathic inflammatory myopathies, one
    randomised population with one endpoint, and the book holds dermatomyositis and
    polymyositis as two seeded layers. The readout decides both and is worth their sum.

    The registry says which it is. A study that treats its diseases as one population
    files them as one condition string, "Polymyositis, Dermatomyositis"; a basket or a
    master protocol lists them separately, as KEYNOTE-158 lists twenty-four and
    orforglipron's lists obesity, overweight and type 2 diabetes. That single entry is
    the whole test here, and on the book as it stands it admits one study of the
    fourteen that span: the other thirteen are baskets, master protocols, and roll-over
    or long-term extension studies, none of which decides anything together.

    Parent and child are collapsed first (``drop_parent_matches``), so a study indexed under both a
    disease and its own broader term is one leg rather than two counts of the same
    patients.
    """
    if row.get("asset_indication_id") or not row.get("asset_id"):
        return []
    nct, trial = _catalyst_trial(conn, row)
    if trial is None:
        return []
    study = conn.execute(
        "SELECT conditions, mesh_terms FROM trials WHERE nct_id = ?", (nct,)).fetchone()
    if study is None:
        return []
    try:
        named = json.loads(study["conditions"] or "[]")
    except (TypeError, ValueError):
        return []
    if not isinstance(named, list) or len(named) != 1:
        return []
    try:
        terms = indication_mapping.indications_for(
            study["conditions"], indication_mapping.parse_browse(study["mesh_terms"]))
    except Exception:                                      # noqa: BLE001 messy payload
        return []
    held = {r["indication_id"]: r["id"] for r in conn.execute(
        "SELECT id, indication_id FROM asset_indications WHERE asset_id = ?",
        (row["asset_id"],))}
    by_mesh = {r["mesh_id"]: r["id"] for r in conn.execute(
        "SELECT id, mesh_id FROM indications WHERE mesh_id IS NOT NULL")}
    hits = {held[by_mesh[t["id"]]] for t in terms
            if t["id"] in by_mesh and by_mesh[t["id"]] in held}
    if len(hits) < 2:
        return []
    names = {pid: (conn.execute(
        "SELECT i.name FROM asset_indications ai JOIN indications i"
        "    ON i.id = ai.indication_id WHERE ai.id = ?", (pid,)).fetchone()[0]
        or "").strip().lower() for pid in hits}
    kept = sorted(indication_mapping.drop_parent_matches(names))
    return kept if len(kept) > 1 else []


def _published_odds(table: dict, gate: str, area) -> tuple | None:
    """(the gate's own transition, everything still ahead of it) from the published
    table, or None where any step of the chain is unpublished for the area.

    The chain is read the way a pipeline asset's is: the gate the study sits at and
    every transition between it and approval. Shared by the two places that risk a
    marketed product's expansion, because an indication layer and a scenario are the
    same bet at the same gate and must not be risked two different ways.
    """
    ahead = pos_granular.CHAIN[pos_granular.CHAIN.index(gate):]
    odds = [(table.get(("area", area, step))
             or table.get(("area", "All indications", step)) or {}).get("pos")
            for step in ahead]
    if any(p is None for p in odds):
        return None
    after = 1.0
    for p in odds[1:]:
        after *= p
    return odds[0], after


def _layer_gate(conn, rows: list, approved: set) -> list:
    """[(row, priced)] for readouts that decide an unapproved indication on a product
    that already sells something else.

    The expansion is valued as its own bottom-up build (``indication_layer``) and the
    odds are the published transitions, taken the way any pipeline asset's are: the
    chain ahead of the indication's phase. A Phase 3 readout leaves the FDA decision, so
    the success leg is that transition alone and the failure leg is nil, which is the
    convention the derived legs already use everywhere else.

    One readout per indication. Several studies can read out in the same disease and
    the layer is worth what it is worth once; the earliest decides it and the rest are
    left for the caller to refuse as it refuses any other same-gate repeat.
    """
    table = pos_granular.transitions()
    area = None
    priced, seen = [], set()
    for row in sorted(rows, key=lambda r: r.get("expected_date") or ""):
        # One pair where the catalyst names a disease, several where one randomised
        # population covers several of them. Every leg has to clear every test: the
        # readout is worth the sum only if the sum is actually built.
        pair_ids = ([row["asset_indication_id"]] if row.get("asset_indication_id")
                    else _one_population_legs(conn, row))
        if not pair_ids or any(p in approved or p in seen for p in pair_ids):
            continue
        legs = []
        for pair_id in pair_ids:
            pair = conn.execute(
                "SELECT ai.asset_id, ai.indication_id, ai.phase, i.therapeutic_area"
                "  FROM asset_indications ai JOIN indications i ON i.id = ai.indication_id"
                " WHERE ai.id = ?", (pair_id,)).fetchone()
            if pair is None:
                break
            leg_gate = _LAYER_GATE_PHASES.get(pair["phase"] or "")
            if leg_gate is None:
                break
            built = indication_layer.build(conn, pair["asset_id"], pair["indication_id"])
            if not built or not built.get("ok") or not built.get("npv"):
                break
            legs.append((pair, leg_gate, built))
        if len(legs) != len(pair_ids):
            continue
        # The legs are one event, so they have to be at one gate. Two diseases of the
        # same asset at different phases are not decided by one readout.
        gates = {g for _p, g, _b in legs}
        if len(gates) != 1:
            continue
        pair, gate, built = legs[0]
        npv = sum(b["npv"] for _p, _g, b in legs)
        peak = sum((b.get("peak_revenue") or 0.0) for _p, _g, b in legs) or None
        binds = any(b.get("ceiling_binds") for _p, _g, b in legs)
        if area is None:
            area = pair["therapeutic_area"] or _asset_area(conn, pair["asset_id"])
        odds = _published_odds(table, gate, area)
        if odds is None:
            continue
        p_gate, after = odds
        seen.update(pair_ids)
        priced.append((row, {
            "npv": npv, "pos_now": p_gate * after,
            # The gate passing leaves what is still ahead of it; failing leaves nothing,
            # because an indication that misses its pivotal readout does not launch.
            "pos_success": after, "pos_failure": 0.0,
            "card": {
                "legs_basis": "indication layer",
                "gate": gate, "gate_label": pos_granular.GATE_LABELS.get(gate),
                "p_gate": p_gate, "p_gate_published": p_gate, "held": None,
                "basis": ((f"{len(legs)} unapproved indications of a marketed product "
                           f"that one randomised population covers, each valued "
                           f"bottom-up over its own pool and risked together at the "
                           f"published {area or 'All indications'} transitions")
                          if len(legs) > 1 else
                          (f"an unapproved indication on a marketed product, valued "
                           f"bottom-up over its own pool and risked at the published "
                           f"{area or 'All indications'} transitions")),
                "layer_peak_revenue": peak,
                "layer_ceiling_binds": binds,
                "resolvable": False,
                "resolve_note": ("The layer is derived, so there is no stated "
                                 "probability to step."),
            }}))
    return priced


def _lead_layers(conn, asset_id: int) -> dict:
    """{indication_id: pos_given_lead} for an unapproved asset's indications that the
    research marks as layers on its lead (``forecast._risk_patient_layers``): an overlap
    stated short of the whole pool and the odds given the lead's approval."""
    marked: dict = {}
    for r in conn.execute(
            """SELECT indication_id, key, value FROM assumptions
                WHERE asset_id = ? AND scenario = 'base' AND indication_id IS NOT NULL
                  AND year IS NULL AND value IS NOT NULL
                  AND key IN ('pos_given_lead', 'base_pool_overlap_pct')""", (asset_id,)):
        marked.setdefault(r["indication_id"], {})[r["key"]] = r["value"]
    return {iid: keys["pos_given_lead"] for iid, keys in marked.items()
            if keys.get("pos_given_lead") is not None
            and keys.get("base_pool_overlap_pct") is not None
            and keys["base_pool_overlap_pct"] < 1.0}


def _lead_layer_gate(conn, rows: list, state: dict) -> list:
    """[(row, priced)] for readouts in a layer on an asset not yet approved.

    The forecast carries such a layer at its odds given the lead's approval times the
    asset's own odds (``forecast._risk_patient_layers``), so the readout is a gate of its
    own: the layer's value between its legs, at the published transitions from the
    study's phase, each leg times the asset's own probability, because the layer sells
    only if the lead is approved. Without it the readout was the stated legs' second
    date and staked nothing, though it decides a pool twenty times the lead's.

    One readout per layer; a later one in the same layer is the same gate again.
    """
    asset_id, built = state["asset_id"], state["built"]
    if built is None or built.get("pos") is None:
        return []
    asset = conn.execute("SELECT is_marketed FROM assets WHERE id = ?",
                         (asset_id,)).fetchone()
    if asset is None or asset["is_marketed"]:
        return []
    marked = _lead_layers(conn, asset_id)
    if not marked:
        return []
    table = pos_granular.transitions()
    lead_pos = built["pos"]
    priced, seen = [], set()
    for row in sorted(rows, key=lambda r: (r.get("expected_date") or "", r["id"])):
        pair_id = row.get("asset_indication_id")
        if not pair_id or pair_id in seen:
            continue
        pair = conn.execute(
            "SELECT ai.asset_id, ai.indication_id, ai.phase, i.therapeutic_area"
            "  FROM asset_indications ai JOIN indications i ON i.id = ai.indication_id"
            " WHERE ai.id = ?", (pair_id,)).fetchone()
        if pair is None or pair["asset_id"] != asset_id \
                or pair["indication_id"] not in marked:
            continue
        gate = _LAYER_GATE_PHASES.get(pair["phase"] or "")
        if gate is None:
            continue
        layer = indication_layer.build(conn, asset_id, pair["indication_id"])
        if not layer or not layer.get("ok") or not layer.get("npv"):
            continue
        area = (pair["therapeutic_area"] or pos_granular.AREA_TO_REPORT.get(
            assumptions_module.load(conn, asset_id).get("therapeutic_area") or ""))
        odds = _published_odds(table, gate, area)
        if odds is None:
            continue
        p_gate, after = odds
        given = marked[pair["indication_id"]]
        seen.add(pair_id)
        priced.append((row, {
            "npv": layer["npv"], "pos_now": given * lead_pos,
            "pos_success": after * lead_pos, "pos_failure": 0.0,
            "card": {
                "legs_basis": "indication layer",
                "gate": gate, "gate_label": pos_granular.GATE_LABELS.get(gate),
                "p_gate": p_gate, "p_gate_published": p_gate, "held": None,
                "basis": (f"an indication layered on an asset not yet approved, valued "
                          f"bottom-up over its own pool at {given:.1%} odds given the "
                          f"lead's approval and the asset's own {lead_pos:.1%} on top; the "
                          f"legs are the published {area or 'All indications'} "
                          f"transitions after the gate, times the asset's own odds"),
                "layer_peak_revenue": layer.get("peak_revenue"),
                "layer_ceiling_binds": layer.get("ceiling_binds"),
                "resolvable": False,
                "resolve_note": ("The layer is derived, so there is no stated "
                                 "probability to step."),
            }}))
    return priced


def _asset_area(conn, asset_id: int):
    row = conn.execute(
        "SELECT i.therapeutic_area FROM asset_indications ai"
        "  JOIN indications i ON i.id = ai.indication_id"
        " WHERE ai.asset_id = ? AND i.therapeutic_area IS NOT NULL LIMIT 1",
        (asset_id,)).fetchone()
    return row["therapeutic_area"] if row else None


def _scenario_stake(conn, row: dict, state: dict, named: dict, pair) -> dict | None:
    """What a readout inside the base is worth: the named case's NPV over base's.

    The layer gate values an expansion by building a pool the marketed line is not
    already sold to. Where the pool is wholly inside that line there is nothing to build,
    and the old reading was that the readout decides nothing. It plainly does: Tezspire
    reading out again in asthma, Abrysvo again in RSV, Keytruda again in bladder each
    decide how fast a product already selling keeps growing, and the book held all of
    them at nil.

    What the engine cannot derive it can still carry. ``assumptions.load`` merges a named
    scenario over base, so an analyst restates the two or three figures a win would move
    and the engine recomputes everything else itself; the stake is the difference between
    the two builds. Nothing is estimated here, and a scenario with nothing written against
    it is refused at the file rather than priced as a zero.

    Risked exactly as a layer is, and deliberately so: the gate the study sits at and the
    transitions between it and approval, because a case that needs a label change is only
    worth its delta if the label changes. Failure leaves base, which is nil on the delta
    rather than nil on the product.
    """
    asset_id, base = row.get("asset_id"), state["built"]
    if asset_id is None or base is None or pair is None:
        return None
    gate = _LAYER_GATE_PHASES.get(pair["phase"] or "")
    if gate is None:
        # A Phase 4 study has no regulatory gate ahead of it and so no published
        # transition to risk the case at. The scenario stands; the odds do not.
        return None
    area = pair["therapeutic_area"] or _asset_area(conn, asset_id)
    odds = _published_odds(pos_granular.transitions(), gate, area)
    if odds is None:
        return None
    p_gate, after = odds
    try:
        case = forecast.build(assumptions_module.load(conn, asset_id,
                                                      named["scenario"]))
    except forecast.ForecastError:
        return None
    delta = case["npv"] - base["npv"]
    if not delta:
        return None
    return {
        "npv": delta, "pos_now": p_gate * after,
        "pos_success": after, "pos_failure": 0.0,
        "card": {
            "legs_basis": "scenario",
            "gate": gate, "gate_label": pos_granular.GATE_LABELS.get(gate),
            "p_gate": p_gate, "p_gate_published": p_gate, "held": None,
            "basis": (f"a readout inside the business the product already sells, worth "
                      f"the difference between the '{named['scenario']}' case and base "
                      f"and risked at the published "
                      f"{area or 'All indications'} transitions"),
            "scenario": named["scenario"],
            "scenario_basis": named["basis"],
            "scenario_npv": case["npv"],
            "base_npv": base["npv"],
            "resolvable": False,
            "resolve_note": ("The case is the analyst's own, so there is no stated "
                             "probability to step."),
        }}


def _price_asset(conn, rows: list, state: dict, company_id: int, shares) -> tuple:
    """(priced, unpriced) for one asset's catalysts."""
    built = state["built"]
    priced, unpriced = [], []

    def portion(row):
        share = state["share"]
        if row["owner_company_id"] == company_id:
            return share if share is not None else 1.0
        return 1.0 - (share if share is not None else 1.0)

    def missing(reason):
        # What would price it: the forecast's own gaps where it cannot be built, else
        # the stated legs, which outrank any gate.
        if reason == "no_forecast" and state["missing"]:
            return state["missing"]
        return [key for key in LEGS if (state["stated"] or {}).get(key) is None]

    def money(row, pos_success, pos_failure, npv=None, pos_now=None):
        # ``npv`` overrides the asset's own for an indication layer, whose stake is the
        # layer's value and not the marketed line's. The marketed line does not move on
        # this readout at all, which is the whole point of valuing the layer apart.
        own = npv is not None
        npv = built["npv"] if npv is None else npv
        up, down = npv * pos_success, npv * pos_failure
        cut = portion(row)
        share_swing = (up - down) * cut
        now = pos_now if own else built["pos"]
        return {"pos_now": now, "pos_success": pos_success,
                "pos_failure": pos_failure,
                "rnpv_now": (npv * now if own and now is not None else built["rnpv"]),
                "rnpv_success": up, "rnpv_failure": down, "swing": up - down,
                "share": cut, "share_swing": share_swing,
                "per_share": (share_swing * 1e6 / shares) if shares else None}

    def out(row):
        clean = {k: v for k, v in row.items() if k not in _ROW_ONLY}
        if state["ignored"]:
            clean["ignored"] = state["ignored"]
        return clean

    def refuse(row, reason, why, missing_keys=None, priced_on=None):
        # ``priced_on`` names the catalyst that does carry this event's stake. Three of
        # the reasons are not refusals at all: they are the second and third dates of one
        # event, 129 rows of the 522 on the book, and counting them as work outstanding
        # overstated the queue by a quarter. The id lets the tab hang them under the row
        # they belong to instead of listing them beside genuine gaps.
        unpriced.append({**out(row), "priced": False, "reason": reason, "why": why,
                         "priced_on": priced_on,
                         "missing": missing(reason) if missing_keys is None
                         else list(missing_keys)})

    # Before anything else, because an approval that has already happened outranks every
    # other reading of the event. A readout in an indication the label covers decides
    # nothing the revenue does not already carry, whatever the legs or the phase say.
    asset_id = next((r["asset_id"] for r in rows if r.get("asset_id")), None)
    approved = approved_indications.for_asset(conn, asset_id) if asset_id else set()
    # The label covers a disease in a setting, and a study in a setting it does not state
    # is an expansion whatever the disease: Etcamah is approved in metastatic breast
    # cancer and reads out in early breast cancer after adjuvant therapy. Those pairs are
    # taken out of the approved set here, so the layer gate below may price them and the
    # row says what it needs rather than that it decides nothing.
    open_pairs: set = set()
    gap_of: dict = {}
    for row in rows:
        if row.get("asset_indication_id") in approved:
            gap = approved_indications.setting_gap(conn, asset_id, row.get("description"))
            gap_of[row["id"]] = gap
            if gap:
                open_pairs.add(row["asset_indication_id"])
    # The gap is one study's, not the whole indication's. A sibling's expansion opens the
    # pair so the layer below may value it, but must not carry the studies the label
    # covers outright: two of Trodelvy's three triple-negative readouts are first-line
    # metastatic, which the label states in as many words, and the third is adjuvant
    # after surgery. Judging the pair rather than the study put all three in the queue.
    covered = {row["id"] for row in rows
               if row.get("asset_indication_id") in approved and not gap_of.get(row["id"])}
    approved = approved - open_pairs
    if covered:
        for row in [r for r in rows if r["id"] in covered]:
            refuse(row, "already_approved",
                   "The label already covers this indication, so the approval is in "
                   "the reported revenue the forecast is grown from and the readout "
                   "decides nothing further.")
        rows = [r for r in rows if r["id"] not in covered]
        if not rows:
            return priced, unpriced

    # Read and found to decide nothing, which is not the same state as nobody having
    # looked. Both are worth nil and only one of them is work, and the difference is a
    # quarter of the queue. Asked here rather than inside any one refusal, because the
    # judgement is about the study and holds whichever reason the row would otherwise
    # take: a roll-over extension, a basket and a readout inside the business already
    # sold to are settled for different reasons and settled all the same. After the
    # approved pass above, which is a stronger statement and keeps its own wording.
    settled = settled_readouts.load(conn)
    if settled:
        said = []
        for row in rows:
            nct, _study = _catalyst_trial(conn, row)
            read = settled.get((row.get("asset_id"), (nct or "").upper()))
            if read:
                refuse(row, settled_readouts.reason(read), settled_readouts.why(read), [])
                said.append(row["id"])
        if said:
            rows = [r for r in rows if r["id"] not in said]
            if not rows:
                return priced, unpriced

    # A layer on an asset not yet approved is its own gate, whatever prices the lead:
    # the stated legs are one event's answer and the layer is another event.
    led = _lead_layer_gate(conn, rows, state)
    if led:
        for row, got in led:
            priced.append({**out(row), "priced": True, **money(
                row, got["pos_success"], got["pos_failure"],
                npv=got["npv"], pos_now=got["pos_now"]), **got["card"]})
        gated = {r.get("asset_indication_id"): r["id"] for r, _ in led}
        done = {r["id"] for r, _ in led}
        for row in [r for r in rows if r["id"] not in done
                    and r.get("asset_indication_id") in gated]:
            refuse(row, "same_gate_later",
                   "An earlier readout in the same indication carries this layer, so it "
                   "is priced there once rather than again here.",
                   priced_on=gated[row["asset_indication_id"]])
        rows = [r for r in rows if r.get("asset_indication_id") not in gated]
        if not rows:
            return priced, unpriced

    if state["stated"] is not None:
        # The analyst's own legs, once, on the event they are tied to: linear in the
        # probability, so one build stands for the two runs whatif would make.
        lead, elsewhere = _stated_choice(conn, rows, state)
        spent = state.get("spent")
        for row in rows:
            if built is None:
                refuse(row, "no_forecast", "No forecast can be built for this asset yet, "
                       "so nothing is at stake.")
                continue
            if spent:
                refuse(row, "legs_spent",
                       f"The stated legs on file were written for catalyst "
                       f"{spent['catalyst_id']}, which resolved {spent['outcome']}, and "
                       f"the odds already stand on that leg. This event has no legs of "
                       f"its own until new ones are stated.")
                continue
            if row["id"] != lead:
                refuse(row, "stated_elsewhere", elsewhere[row["id"]], priced_on=lead)
                continue
            priced.append({**out(row), "priced": True, "legs_basis": "stated",
                           **money(row, state["stated"]["pos_success"],
                                   state["stated"]["pos_failure"]),
                           "gate": None, "gate_label": None, "p_gate": None,
                           "p_gate_published": None, "held": None,
                           "basis": "stated success and failure legs on file",
                           "resolvable": True, "resolve_note": None})
        return priced, unpriced

    legs = state["legs"]
    if not legs:
        # Before giving up: a marketed product reaches here because pos_granular is for
        # unapproved Phase 2 and 3 assets, and this one is selling. That is true of the
        # business it has and says nothing about the indication it does not. Where the
        # readout is in an indication the label does not cover and the layer can be
        # built, the expansion is priced as the pipeline asset it is.
        # Before the layer is asked for: the research has already answered some of these
        # and the answer was nil. A readout left in an indication its analyst wrote to
        # zero decides nothing the book values, whatever pool could be built for it.
        stopped = []
        for row in rows:
            basis = _programme_stopped(conn, row.get("asset_indication_id"))
            if basis:
                # The filed sources are written as notes and none of them ends in a full
                # stop, so the sentence is closed here rather than in forty-six rows.
                tail = basis if basis.endswith((".", "!", "?")) else basis + "."
                refuse(row, "programme_stopped",
                       "The research has written this indication to nil, so the readout "
                       "decides nothing the book values. " + tail, [])
                stopped.append(row["id"])
        if stopped:
            rows = [r for r in rows if r["id"] not in stopped]
        layered = _layer_gate(conn, rows, approved)
        if layered:
            for row, got in layered:
                priced.append({**out(row), "priced": True, **money(
                    row, got["pos_success"], got["pos_failure"],
                    npv=got["npv"], pos_now=got["pos_now"]), **got["card"]})
            done = {id(r) for r, _ in layered}
            rows = [r for r in rows if id(r) not in done]
            # A second readout in an indication the layer gate has just priced is the
            # same gate again, not one with no gate: Cobenfy's five Alzheimer's readouts
            # carry one layer, priced on the earliest, and the other four read as having
            # nothing to price, which counted them as work still to do.
            gated = {r.get("asset_indication_id"): r["id"] for r, _ in layered}
            for row in [r for r in rows if r.get("asset_indication_id") in gated]:
                refuse(row, "same_gate_later",
                       "An earlier readout in the same indication carries this layer, so "
                       "it is priced there once rather than again here.",
                       priced_on=gated[row["asset_indication_id"]])
            rows = [r for r in rows if r.get("asset_indication_id") not in gated]
        # A readout on an indication the label does not cover is an expansion, and where
        # no pool is on file to value it the row is work waiting rather than an asset
        # outside the gate model. The layer's own refusal says which keys it lacks; a
        # layer that refuses on the evidence instead, because the pool is already inside
        # the business being sold to, is left to the reasons below.
        layers: dict = {}
        pairs: dict = {}
        scenarios = catalyst_scenarios.load(conn)
        # One case is worth its delta once. Tezspire has two asthma readouts and Abrysvo
        # five in RSV; where the analyst has written one case for several of them, the
        # earliest carries it and the rest are the same gate again, exactly as a repeat
        # of a layer is. Two readouts naming two different cases are two bets and both
        # are priced.
        cased: dict = {}
        answered = set()
        for row in rows:
            pair_id = row.get("asset_indication_id")
            if not pair_id or pair_id in approved:
                continue
            if pair_id not in layers:
                pair = conn.execute(
                    "SELECT ai.asset_id, ai.indication_id, ai.phase, i.therapeutic_area"
                    "  FROM asset_indications ai"
                    "  JOIN indications i ON i.id = ai.indication_id"
                    " WHERE ai.id = ?", (pair_id,)).fetchone()
                pairs[pair_id] = pair
                layers[pair_id] = (indication_layer.build(conn, pair["asset_id"],
                                                          pair["indication_id"])
                                   if pair else None)
            layer = layers[pair_id]
            gaps = list((layer or {}).get("missing") or [])
            if layer is not None and not gaps:
                # The layer refused on the evidence rather than for want of a seed: the
                # research has already said this indication is the product's own
                # business. That is a readout deciding nothing, not an asset outside the
                # gate model, which is what it read as before and is plainly untrue of a
                # marketed big pharma product.
                # What the pool cannot say: a result inside the business still moves
                # share, and a head-to-head inside an approved use is the clearest case
                # of it. The book has no way to derive how much share an evidence win
                # takes, so the route is the analyst's stated legs, and the row names
                # that rather than reading as worth nothing.
                # Where an analyst has written that case, it is priced. The pool is
                # still the product's own; what moves is the rate the line it already
                # sells grows at, and the scenario says by how much and on what basis.
                nct, _study = _catalyst_trial(conn, row)
                named = scenarios.get((row.get("asset_id"), (nct or "").upper()))
                if named and named["scenario"] in cased:
                    refuse(row, "same_gate_later",
                           f"An earlier readout carries the '{named['scenario']}' case, "
                           f"so it is priced there once rather than again here.",
                           priced_on=cased[named["scenario"]])
                    answered.add(row["id"])
                    continue
                got = (_scenario_stake(conn, row, state, named, pairs.get(pair_id))
                       if named else None)
                if got:
                    cased[named["scenario"]] = row["id"]
                    priced.append({**out(row), "priced": True, **money(
                        row, got["pos_success"], got["pos_failure"],
                        npv=got["npv"], pos_now=got["pos_now"]), **got["card"]})
                    answered.add(row["id"])
                    continue
                refuse(row, "in_the_base", (layer.get("why") or
                       "The research marks this indication the product's own business.")
                       + " A result here moves share rather than pool, which the book "
                         "prices from a named scenario restating what a win changes, and "
                         "none is on file for this readout.", [])
                answered.add(row["id"])
                continue
            gap = approved_indications.setting_gap(conn, asset_id, row.get("description"))
            lead = (f"The label covers this disease but not the {gap} setting this study "
                    f"is in" if gap else "The label does not cover this indication")
            # The layer's own why is a clause, not always a sentence: some of them end
            # in a full stop and the engine's "missing required assumptions: ..." does
            # not. The book guard reads every reason as prose, so the sentence is closed
            # here rather than in each of the places that can write one.
            said = ((layer or {}).get("why")
                    or "No assumptions are on file for this indication.")
            refuse(row, "needs_layer",
                   f"{lead}, so the readout decides an expansion the book does not value "
                   f"yet. " + (said if said.endswith((".", "!", "?")) else said + "."),
                   gaps or ["the indication's own assumptions"])
            answered.add(row["id"])
        if answered:
            rows = [r for r in rows if r["id"] not in answered]
        reason, why = _no_gate_reason(state)
        for row in rows:
            # Only in place of the generic reason. "nil" and "no forecast" are statements
            # about the value and say more than a missing indication would.
            gap = _indication_gap(conn, row) if reason == "no_gate" else None
            if gap:
                refuse(row, "no_indication_link", gap, [])
                continue
            refuse(row, reason, why)
        return priced, unpriced

    found = [(row, *_gate_reason(conn, row, state)) for row in rows]
    gate_trial = (legs.get("trial") or {}).get("nct_id")
    eligible = sorted((f for f in found if f[1] is None),
                      key=lambda f: (f[0]["expected_date"] or "", f[3] != gate_trial,
                                     f[0]["id"]))
    lead = eligible[0][0]["id"] if eligible else None
    for row, reason, why, nct, trial in found:
        if reason is None and row["id"] != lead:
            refuse(row, "same_gate_later",
                   f"An earlier catalyst ({eligible[0][0]['expected_date']}) decides the "
                   f"same {legs['label'].lower()}, so this one is not priced twice.",
                   priced_on=lead)
            continue
        if reason is not None:
            refuse(row, reason, why)
            continue
        held, gate_note = legs.get("held"), None
        if nct and nct != gate_trial and legs["gate"] != "nda_to_approval":
            gate_note = _gate_note(legs, gate_trial,
                                   any(f[3] == gate_trial for f in found))
            if legs["gate"] == "p3_to_nda":
                # Priced on a study other than the one next_gate named: hold from this.
                held = pos_granular.held_after(
                    conn, row["asset_id"], state["placement"], nct,
                    (trial or {}).get("primary_completion_date"), stated=legs["stated"],
                    modelled_mesh=state["gathered"]["modelled_mesh"])
        priced.append({**out(row), "priced": True, "legs_basis": "derived",
                       **money(row, legs["pos_success"], legs["pos_failure"]),
                       "gate": legs["gate"], "gate_label": legs["label"],
                       "p_gate": legs["p_gate"],
                       "p_gate_published": legs["p_gate_published"],
                       "placed": legs.get("placed"), "evidence": legs["evidence"],
                       "held": held, "basis": legs["basis"], "trial": nct,
                       "gate_trial": gate_trial, "gate_note": gate_note,
                       "stated_pos": legs["stated"],
                       "resolvable": DERIVED_RESOLVE and legs["gate"] == "p3_to_nda",
                       "resolve_note": (RESOLVE_NOTES.get(legs["gate"])
                                        or (None if DERIVED_RESOLVE
                                            else DERIVED_RESOLVE_NOTE))})
    return priced, unpriced


def catalyst_stakes(db_path, ticker: str):
    """The catalyst calendar ranked by dollars at stake rather than by date.

    The stake is the rNPV if the event goes one way less the rNPV if it goes the other,
    at this company's share of the economics, and per share where diluted shares are on
    file. rNPV is NPV times the probability, so one build per asset prices every leg.

    The legs are stated where the asset carries both ``pos_success`` and
    ``pos_failure`` rows, priced once per asset, on the catalyst naming a study their
    sources cite, else the earliest the analyst tied to the asset itself; a readout
    reaching the asset only through its study is not priced on them. Otherwise they are
    derived where pos_granular places a big pharma Phase 2 or 3 asset at its gate: the
    probability if the next gate passes, nil if it fails, priced only on the catalyst
    that is that gate (the earliest qualifying one). Every other catalyst names its
    reason (``STAKE_REASONS``), why in one sentence, and the keys that would price it.
    """
    conn = db.get_connection(db_path)
    try:
        company = _company(conn, ticker)
        if company is None:
            return None
        rows = _stake_rows(conn, company, ticker)
        shares = _diluted_shares(conn, company["id"])
        # A programme the company has stopped has no readout left to price. Amlitelimab,
        # zimberelimab and camlipixant were retired with filed reasons on 2026-10-10 and
        # still read "no forecast" here, as if a model were all they lacked.
        retired = {r[0] for r in conn.execute("SELECT asset_id FROM retired_programmes")}
        by_asset: dict = {}
        for row in rows:
            if row["asset_id"] in retired:
                continue
            by_asset.setdefault(row["asset_id"], []).append(row)
        priced, unpriced = [], []
        for asset_id, asset_rows in by_asset.items():
            got = _price_asset(conn, asset_rows, _legs_state(conn, asset_id),
                               company["id"], shares)
            priced += got[0]
            unpriced += got[1]
    finally:
        conn.close()
    priced.sort(key=lambda r: (-abs(r["share_swing"]), r["expected_date"]))
    unpriced.sort(key=lambda r: (r["expected_date"] or "", r["id"]))
    return {"ticker": company["ticker"], "priced": priced, "unpriced": unpriced,
            "diluted_shares": shares}


OUTCOMES = {"met": "pos_success", "missed": "pos_failure"}


def resolve_catalyst(db_path, ticker: str, catalyst_id: int, outcome: str, *,
                     event_id: str | None = None, rule_id: str | None = None,
                     already_closed: bool = False):
    """One click after the readout: the model steps to the leg that happened.

    Stated legs: only the catalyst the stakes price them on; a readout that reaches
    the asset only through its study is refused, so another trial's result never steps
    the analyst's probability. The pre-event forecast is snapshotted first, then the
    stated pos is written through save_assumptions, which snapshots the post-event state
    itself, and only then does the catalyst leave the calendar with the outcome and the
    applied pos noted on its row.

    Derived legs: only the catalyst the stakes price at a Phase 3 gate. No assumption row
    is written and no derived number is stored. The resolved catalyst is itself the
    evidence pos_granular reads, so the asset is re-placed by its own chain: a met lands
    on the success leg, a miss on nil, or where other Phase 3s stay open on the model's
    held point. Pre-event snapshot, status, the note on the row, then the post-event
    snapshot of the rebuilt forecast. History is never overwritten.
    """
    if outcome not in OUTCOMES:
        raise ValueError(f"outcome must be met or missed, got '{outcome}'")
    conn = db.get_connection(db_path)
    try:
        company = _company(conn, ticker)
        if company is None:
            return None
        catalyst = conn.execute(
            f"SELECT cat.id, {_ASSET_OF} AS asset_id, cat.status FROM catalysts cat"
            f" {_TRIAL_JOIN} WHERE cat.id = ?", (catalyst_id,)).fetchone()
        if catalyst is None or catalyst["asset_id"] is None:
            return None
        if _accessible(conn, company["id"], catalyst["asset_id"], ticker) is None:
            return None
        # The stepper (stepper.py) steps a catalyst something else has closed: the
        # resolver, a regulatory decision, a carried resolution. It must already stand
        # at the outcome being stepped to.
        if already_closed and catalyst["status"] != outcome:
            raise ValueError(f"catalyst {catalyst_id} is {catalyst['status']}, not {outcome}")
        if not already_closed and catalyst["status"] != "pending":
            raise ValueError(f"catalyst {catalyst_id} is already {catalyst['status']}")
        asset_id = catalyst["asset_id"]
        state = _legs_state(conn, asset_id)
        rows = _stake_rows(conn, company, ticker, asset_id=asset_id,
                           include_id=catalyst_id)
        if state["stated"] is None:
            priced, unpriced = _price_asset(conn, rows, state, company["id"], None)
            mine = next((r for r in priced + unpriced if r["id"] == catalyst_id), None)
        else:
            lead, elsewhere = _stated_choice(conn, rows, state)
    finally:
        conn.close()

    if state["stated"] is not None:
        if state.get("spent"):
            raise ValueError(
                f"the stated legs on file were applied when catalyst "
                f"{state['spent']['catalyst_id']} resolved {state['spent']['outcome']}; "
                f"state new legs for this event before resolving it")
        if catalyst_id != lead:
            raise ValueError(elsewhere.get(catalyst_id) or
                             "this catalyst is not the event the stated legs price")
        return _resolve_stated(db_path, ticker, catalyst_id, outcome, asset_id,
                               state["stated"][OUTCOMES[outcome]], event_id=event_id,
                               rule_id=rule_id, already_closed=already_closed)
    if mine is None or not mine.get("priced"):
        raise ValueError((mine or {}).get("why") or
                         "this catalyst is not the gate the model prices")
    if not mine.get("resolvable"):
        raise ValueError(mine.get("resolve_note") or "this gate does not resolve by hand")
    if already_closed:
        # Derived odds are never stored: the closed catalyst is itself the evidence
        # pos_granular reads, so there is nothing to step.
        raise ValueError("derived odds read the closed catalyst themselves; no step to write")
    return _resolve_derived(db_path, ticker, catalyst_id, outcome, asset_id, mine)


def _snapshot(db_path, ticker: str, asset_id: int):
    """The forecast as it stands, written to snapshots; the result, or None."""
    state = asset_forecast(db_path, ticker, asset_id)
    if not (state and state.get("ok")):
        return None
    conn = db.get_connection(db_path)
    try:
        assumptions_module.snapshot(conn, asset_id, "base", state["result"])
        conn.commit()
    finally:
        conn.close()
    return state["result"]


def _note_outcome(db_path, catalyst_id: int, outcome: str, note: str,
                  set_status: bool = True) -> None:
    import catalysts as catalysts_module
    if set_status:
        catalysts_module.set_status(db_path, catalyst_id, outcome)
    conn = db.get_connection(db_path)
    try:
        conn.execute(
            "UPDATE catalysts SET description = COALESCE(description, '') || ? WHERE id = ?",
            (f" | resolved {outcome}, {note}", catalyst_id))
        conn.commit()
    finally:
        conn.close()


def _resolve_stated(db_path, ticker, catalyst_id, outcome, asset_id, applied, *,
                    event_id=None, rule_id=None, already_closed=False):
    # The pre-event record first, then the write (which snapshots post-event itself).
    before = _snapshot(db_path, ticker, asset_id)
    saved = save_assumptions(db_path, ticker, asset_id, [{
        "key": "pos", "value": applied,
        "source": f"catalyst {catalyst_id} resolved {outcome}",
        "note": f"stepped to {OUTCOMES[outcome]} on resolution",
    }], reason="readout", trigger_ref=f"catalyst:{catalyst_id}",
        rationale=f"stepped to {OUTCOMES[outcome]} on resolution",
        event_id=event_id, rule_id=rule_id)
    _note_outcome(db_path, catalyst_id, outcome, f"pos -> {applied:g}",
                  set_status=not already_closed)
    # What the resolve did to the valuation, not only to the odds. The page that records
    # an outcome is the page that should say what recording it was worth.
    return {"catalyst_id": catalyst_id, "outcome": outcome, "route": "stated legs",
            "pos_before": (before or {}).get("pos"), "pos_applied": applied,
            "rnpv_before": (saved or {}).get("rnpv_before"),
            "rnpv_after": (saved or {}).get("rnpv_after"),
            "batch_id": (saved or {}).get("batch_id"),
            "state": saved["state"] if saved else None}


def _resolve_derived(db_path, ticker, catalyst_id, outcome, asset_id, priced):
    before = _snapshot(db_path, ticker, asset_id)
    _note_outcome(db_path, catalyst_id, outcome, "recorded as gate evidence")
    after = _snapshot(db_path, ticker, asset_id)
    held = priced.get("held") if outcome == "missed" else None
    return {"catalyst_id": catalyst_id, "outcome": outcome, "route": "gate evidence",
            "pos_before": (before or {}).get("pos"),
            "pos_applied": (after or {}).get("pos"),
            "leg": priced[OUTCOMES[outcome]], "held": held,
            "stage": ((after or {}).get("pos_placement") or {}).get("stage"),
            "stated_pos_governs": bool(priced.get("stated_pos"))}


def _is_marketed(db_path, asset_id: int) -> bool:
    conn = db.get_connection(db_path)
    try:
        row = conn.execute("SELECT is_marketed FROM assets WHERE id = ?",
                           (asset_id,)).fetchone()
        return bool(row and row["is_marketed"])
    finally:
        conn.close()


def _line_gate(legs, state: dict, shares, share):
    """The verdict's gate for one rollup line, from the forecast asset_forecast built and
    the legs it read the launch floor with: its own placement and scalars, so the same
    legs the verdict would work out."""
    return _gate(legs, state["result"], shares, share, state.get("scalars") or {})


def _shared_company_read(build):
    """Share a rollup between the hosted forecast, verdict and valuation routes.

    Only cache the default book. Return private copies because callers annotate
    nested values. Keep the last result per ticker and retire on a revision change.
    """
    import functools
    import os
    import threading
    import response_cache

    saved = {}
    locks = [threading.RLock() for _ in range(32)]

    @functools.wraps(build)
    def read(db_path, ticker):
        if db_path is not None or not os.getenv("RAILWAY_SERVICE_ID") or not response_cache.enabled():
            return build(db_path, ticker)
        with locks[hash(ticker) % len(locks)]:
            version = response_cache.stamp()
            hit = saved.get(ticker)
            if hit and hit[0] == version:
                return copy.deepcopy(hit[1])
            import time
            started = time.monotonic()
            result = build(db_path, ticker)
            elapsed = time.monotonic() - started
            if elapsed > 1:
                logging.getLogger(__name__).warning("%s took %.1fs", build.__name__, elapsed)
            if result is not None and response_cache.stamp() == version:
                saved[ticker] = (version, copy.deepcopy(result))
            return result
    return read


@_shared_company_read
def company_rollup(db_path, ticker: str):
    """Every forecast this company has economics in, summed against reported revenue.

    The owner takes economics_share (or all of it); a partner named in the rows takes
    the remainder. Reported company revenue sits beside the sum for scale, and diluted
    shares turn the rNPV into a per-share figure.
    """
    conn = db.get_connection(db_path)
    try:
        company = _company(conn, ticker)
        if company is None:
            return None
        owned = [r["id"] for r in conn.execute(
            """SELECT DISTINCT a.id FROM assets a JOIN assumptions s
                 ON s.asset_id = a.id WHERE a.owner_company_id = ?""",
            (company["id"],))]
        partnered = [r["asset_id"] for r in conn.execute(
            """SELECT DISTINCT asset_id FROM assumptions
                WHERE key = 'partner_ticker'
                  AND UPPER(COALESCE(text_value, '')) = ?""", (ticker.upper(),))]
        revenue_actuals = [dict(r) for r in conn.execute(
            """SELECT fiscal_year, value / 1e6 AS value FROM financials
                WHERE company_id = ? AND metric = 'Revenues' AND period_type = 'FY'
                ORDER BY fiscal_year""", (company["id"],))]
        # The same helper the company call uses, so a filer that tags no share count is
        # not silently left without a per-share figure here while the call finds one.
        shares = _diluted_shares(conn, company["id"])
        stream_inputs = company_lines.load(conn, company["id"])
        # One reported line modelled under two assets is counted twice below. Named
        # rather than dropped, since which of the two is the copy is the analyst's call.
        shared = asset_revenue.shared_lines(conn, company["id"])
        stopped = discontinued.retired(conn)
    finally:
        conn.close()

    lines, refused, placeholders = [], [], []
    combined: dict[int, float] = {}
    rnpv_total = 0.0
    for asset_id in dict.fromkeys(owned + partnered):
        state = asset_forecast(db_path, ticker, asset_id, with_legs=True)
        legs = (state or {}).pop("legs", None)
        # A programme its company has stopped is worth nothing whatever its rows say, and
        # is named with the reason rather than valued (backend/discontinued.py).
        if asset_id in stopped:
            when = stopped[asset_id]["stopped_on"] or "date not stated"
            refused.append({"asset_id": asset_id, "name": (state or {}).get("name"),
                            "missing": [f"programme discontinued ({when}): "
                                        f"{stopped[asset_id]['basis']}"]})
            continue
        if not state or not state.get("ok"):
            if state:
                refused.append({"asset_id": asset_id, "name": state.get("name"),
                                "missing": state.get("missing")})
            continue
        result = state["result"]
        share = result.get("economics_share")
        if asset_id in owned:
            share = share if share is not None else 1.0
        else:
            share = 1.0 - (share if share is not None else 1.0)
        # An asset drawn on a placeholder curve is shown and not counted. Its revenue
        # goes into the build, hatched, so the analyst can see the shape they are being
        # asked to replace; its rNPV stays out of the per-share number, because a figure
        # built on a value chosen to be visibly wrong is not a view of anything.
        counted = not (result.get("curve_basis") or "").startswith("placeholder")
        for year, value in zip(result["years"], result["revenue_after_loe"]):
            combined[year] = combined.get(year, 0.0) + value * share
        if counted:
            rnpv_total += result["rnpv"] * share
        else:
            placeholders.append({"asset_id": asset_id, "name": state["name"],
                                 "rnpv_share": result["rnpv"] * share})
        revenue = result["revenue_after_loe"]
        peak = max(revenue) if revenue else None
        marketed = _is_marketed(db_path, asset_id)
        # The next gate of a counted pipeline line, at this company's share. Beside the
        # value, never in it: rnpv_share above is untouched.
        gate = (_line_gate(legs, state, shares, share)
                if counted and not marketed and result.get("pos_placement") else None)
        lines.append({"asset_id": asset_id, "name": state["name"], "share": share,
                      "rnpv_share": result["rnpv"] * share,
                      "npv_share": result["npv"] * share, "counted": counted,
                      "mode": result.get("mode"), "pos": result.get("pos"),
                      "is_marketed": marketed, "gate": gate,
                      # The most advanced trial phase, for the value by phase chart.
                      "phase": state.get("phase"),
                      # The launch floor's compact form; read by nothing on the value path.
                      "launch": launch_timing.summary(state.get("launch")),
                      "loe_year": result.get("loe_year"),
                      "loe_in_base": result.get("loe_in_base"),
                      "terminal_tail": result.get("terminal_tail"),
                      # Each region's own date and share, without its revenue series.
                      "regions": [{key: region.get(key) for key in
                                   ("region", "label", "share", "loe_year", "in_base")}
                                  for region in result.get("regions") or []],
                      "long_run_growth": (state.get("scalars") or {}).get(
                          "terminal_growth_pct"),
                      # A device a drug company sells (Abiomed at Johnson & Johnson) is
                      # flagged the way a device line is, so its R&D buys no drug launches.
                      "buys_launches": (state.get("scalars") or {}).get(
                          "buys_launches", 1) != 0,
                      "peak_revenue": peak,
                      "peak_year": (result["years"][revenue.index(peak)]
                                    if peak is not None else None),
                      "years": result["years"],
                      # The P&L at this company's share, for the lines the book's own
                      # R&D and cost ratios are read off.
                      "dcf_years": result.get("dcf_years") or [],
                      "pnl_share": [{k: (v * share if isinstance(v, (int, float)) else v)
                                     for k, v in row.items()}
                                    for row in result.get("pnl") or []],
                      "wacc": result.get("wacc"),
                      "revenue_share": [v * share for v in revenue]})
    # Streams: lines the company reports that no asset carries, run through the same
    # engine as a marketed product. They count in full; a stream is the company's own.
    #
    # Unless a product model carries it. A line is written for revenue no asset holds,
    # and the asset often arrives later: Elahere and Livdelzi each had a line and then a
    # seed file, and on 2026-11-28 both were being valued twice, $690mm and $706mm of
    # base revenue counted as a product and again as a line. The product model wins and
    # the line is named with the reason, so the file can be trimmed.
    streams, stream_refused = [], []
    modelled = {(line.get("name") or "").strip().lower() for line in lines}
    for entry in stream_inputs:
        if (entry["line"] or "").strip().lower() in modelled:
            stream_refused.append({"line": entry["line"], "missing": [
                "carried by the product model of the same name, so the line is not "
                "counted a second time"]})
            continue
        built = company_lines.build(entry)
        if not built["ok"]:
            stream_refused.append({"line": built["line"], "missing": built["missing"]})
            continue
        result = built["result"]
        for year, value in zip(result["years"], result["revenue_after_loe"]):
            combined[year] = combined.get(year, 0.0) + value
        rnpv_total += result["rnpv"]
        streams.append({"line": built["line"], "rnpv": result["rnpv"],
                        "base_revenue": entry["scalars"].get("base_revenue"),
                        "buys_launches": entry["scalars"].get("buys_launches", 1) != 0,
                        "in_reported_revenue":
                            entry["scalars"].get("in_reported_revenue", 1) != 0,
                        "carries_product": entry["scalars"].get("carries_product"),
                        "loe_year": entry["scalars"].get("loe_year"),
                        "terminal_tail": result.get("terminal_tail"),
                        "years": result["years"], "revenue": result["revenue_after_loe"],
                        "dcf_years": result.get("dcf_years") or [],
                      "pnl_share": [{k: (v * 1.0 if isinstance(v, (int, float)) else v)
                                     for k, v in row.items()}
                                    for row in result.get("pnl") or []],
                      "wacc": result.get("wacc"),
                        "unsourced": built.get("unsourced") or [],
                        "notes": result.get("notes") or []})
    per_share = (rnpv_total * 1e6 / shares) if shares else None
    return {"ticker": company["ticker"], "lines": lines, "refused": refused,
            "placeholders": placeholders, "streams": streams,
            "stream_refused": stream_refused,
            "combined": sorted(combined.items()),
            "rnpv_total": rnpv_total, "rnpv_per_share": per_share,
            "reported_revenue": revenue_actuals, "shared_lines": shared}


# --- the call ---------------------------------------------------------------
# What the tab is for. Everything above computes a number in millions; this is where the
# number meets a share price, which is the only form in which a forecast is a view.

# How far each lever is pushed to rank what the answer actually rests on. A fifth is
# large enough to separate the drivers and small enough that the engine stays in the
# region the assumptions describe.
_LEVER_STEP = 0.20


def _last_close(conn, company_id: int):
    row = conn.execute(
        """SELECT close, as_of FROM prices WHERE company_id = ? AND interval = '1d'
            AND close IS NOT NULL ORDER BY as_of DESC LIMIT 1""",
        (company_id,)).fetchone()
    return (row["close"], row["as_of"]) if row else (None, None)


def _next_catalyst(conn, asset_id: int):
    row = conn.execute(
        """SELECT catalyst_type, COALESCE(guided_date, expected_date) AS expected_date,
                  title FROM catalysts
            WHERE asset_id = ? AND status = 'pending'
              AND COALESCE(guided_date, expected_date) >= date('now')
            ORDER BY COALESCE(guided_date, expected_date) LIMIT 1""", (asset_id,)).fetchone()
    return dict(row) if row else None


def _levers(inputs, built):
    """What the answer rests on, ranked by how far each moves it.

    A tornado rather than a grid. The grid crosses two axes; this asks the narrower and
    more useful question an analyst is actually asked, which is what would have to be
    wrong for the number to be wrong.

    Which levers exist depends on how the product is built. A patient-built forecast
    rests on its net price, its persistence, its PoS and the discount rate. A product
    anchored on reported revenue has none of the first two and an approved product's
    PoS is one, so on 297 of the 323 forecasts on file the old list came back with the
    discount rate and a PoS that could only fall. What such a product rests on is its
    growth rate, the long-run rate it fades to, the year exclusivity ends and the drop
    in the year after, so those are its levers.

    Each lever is pushed by overriding the computed value, not the raw input, because
    WACC arrives from CAPM components and PoS from composite factors, and perturbing a
    scalar that is not there moves nothing. PoS strips its factors first, since factors
    beat a stated value in the engine. A fifth either way for a rate or a price; two
    years either way for a date, because a fifth of a year number is nonsense. Each row
    says which, so the sentence written from it can too.
    """
    base_rnpv = built["rnpv"]
    out = []
    for label, key, current, kind, step in lever_specs(inputs, built):
        swings = []
        if kind == "year":
            trials = (current - 2, current + 2)
        elif kind == "years":
            trials = (max(1, current - 2), current + 2)
        else:
            trials = (current * (1 - _LEVER_STEP), current * (1 + _LEVER_STEP))
        for pushed in trials:
            try:
                moved = forecast.build(apply_lever(inputs, key, pushed))["rnpv"]
            except forecast.ForecastError:
                continue
            swings.append(moved - base_rnpv)
        if len(swings) == 2:
            out.append({"lever": label, "key": key, "value": current, "step": step,
                        "down": min(swings), "up": max(swings),
                        "span": max(swings) - min(swings)})
    out.sort(key=lambda r: -abs(r["span"]))
    return out


def lever_specs(inputs, built) -> list:
    """(label, key, current, kind, step) for every lever this product's value rests on.

    Shared by the tornado and the break-points, so the two always ask about the same
    assumptions. A lever with no current value, or a rate at nil, is left out: there is
    nothing to push.
    """
    scalars = inputs.get("scalars") or {}
    mode = built.get("mode")
    fifth = "a fifth either way"
    levers = [("discount rate", "wacc", built["wacc"], "rate", fifth)]
    if mode in ("marketed", "franchise"):
        # A loss the record puts in the base does not erode again, and the engine keeps the
        # record's year whatever year is stated, so neither lever can move it.
        loe_year = None if built.get("loe_in_base") else built.get("loe_year")
        # A cliff that takes nothing, no year-one drop and no decay, is worth the same in
        # any year: Pfizer's Prevnar, whose seed says a vaccine's patent date is not a
        # cliff, read the same at an LOE of 2027 or 2043, and the break-points named 2025
        # as the nearest it came to the price, a bound the value never moved toward.
        if not (built.get("erosion_year1_pct") or built.get("erosion_decay_pct")):
            loe_year = None
        default = forecast.erosion_default(inputs)[0]
        year1 = scalars.get("erosion_year1_pct")
        if year1 is None and default:
            year1 = default["year1_pct"]
        # How long near-term growth lasts, and the level it stops at: the two a price
        # that reads above the book is usually a bet on. A fade only exists where the
        # product fades to a long-run rate; the engine reads a missing one as five years.
        fades = scalars.get("terminal_growth_pct") is not None
        levers += [
            ("near-term growth", "revenue_growth_pct",
             scalars.get("revenue_growth_pct"), "rate", fifth),
            ("long-run growth", "terminal_growth_pct",
             scalars.get("terminal_growth_pct"), "rate", fifth),
            ("growth fade", "growth_fade_years",
             int(scalars.get("growth_fade_years") or 5) if fades else None, "years",
             "two years either way"),
            ("LOE year", "loe_year", loe_year, "year", "two years either way"),
            ("year-one erosion", "erosion_year1_pct", year1 if loe_year else None,
             "rate", fifth),
        ]
        if mode == "marketed":
            levers.append(("revenue ceiling", "revenue_ceiling_musd",
                           scalars.get("revenue_ceiling_musd"), "level", fifth))
        if built["pos"] is not None and built["pos"] < 1.0:
            levers.append(("probability of success", "pos", built["pos"], "rate", fifth))
    else:
        levers += [
            ("net price", "net_price_per_patient", forecast.net_price(scalars), "rate",
             fifth),
            ("probability of success", "pos", built["pos"], "rate", fifth),
            ("persistence", "discontinuation_pct", scalars.get("discontinuation_pct"),
             "rate", fifth),
        ]
    return [lever for lever in levers
            if lever[2] is not None and not (lever[3] == "rate" and lever[2] == 0)]


def apply_lever(inputs, key: str, value):
    """The inputs with one lever set, overriding the computed value rather than the raw
    input: WACC arrives from CAPM components and PoS from composite factors, and
    perturbing a scalar that is not there moves nothing. PoS strips its factors first,
    since factors beat a stated value in the engine; erosion takes the default decay with
    its year-one drop where the product states neither."""
    scalars = dict(inputs.get("scalars") or {})
    scalars[key] = value
    if key == "pos":
        scalars[key] = min(scalars[key], 1.0)
        for factor in ("pos_regulatory", "pos_launch", "pos_reimbursement",
                       "pos_durability"):
            scalars.pop(factor, None)
    if key == "erosion_year1_pct":
        scalars[key] = min(scalars[key], 1.0)
        default = forecast.erosion_default(inputs)[0]
        if scalars.get("erosion_decay_pct") is None and default:
            scalars["erosion_decay_pct"] = default["decay_pct"]
    if key == "growth_fade_years":
        scalars[key] = max(1, int(round(scalars[key])))
    if key == "revenue_ceiling_musd":
        solved = _resolved_growth(inputs.get("scalars") or {}, value)
        if solved is not None:
            scalars["revenue_growth_pct"] = solved
    return {**inputs, "scalars": scalars}


def _resolved_growth(scalars: dict, ceiling: float):
    """The growth rate that reaches ``ceiling`` by the end of the fade, where the product's
    own rate was solved to reach its stated ceiling that way; None where it was not.

    A launch product's growth is not observed. It is the rate that carries its run rate
    to a published peak by a year, fading to nought as it arrives (Kisunla, Foundayo). A
    higher ceiling alone moves nothing there, since the path stops growing exactly at the
    old one, so asking what peak the price needs has to move the rate with it. A product
    whose growth is read off its filings (Mounjaro) keeps its rate, and the ceiling binds
    or does not."""
    base, growth = scalars.get("base_revenue"), scalars.get("revenue_growth_pct")
    old, fade_to = scalars.get("revenue_ceiling_musd"), scalars.get("terminal_growth_pct")
    fade = int(scalars.get("growth_fade_years") or 5)
    if None in (base, growth, old, fade_to) or not base or old <= base or ceiling <= 0:
        return None
    reach = forecast.grown_revenue(base, growth, fade, fade_to=fade_to, fade_years=fade)[-1]
    if abs(reach / old - 1.0) > 0.005:
        return None
    lo, hi = -0.99, 10.0
    for _ in range(80):
        mid = (lo + hi) / 2.0
        got = forecast.grown_revenue(base, mid, fade, fade_to=fade_to, fade_years=fade)[-1]
        lo, hi = (mid, hi) if got < ceiling else (lo, mid)
    return (lo + hi) / 2.0


# A PoS band narrower than this is one number printed twice, so the verdict does not draw
# it beside the gate's outcome range.
GATE_BAND_MIN = 0.005


def _gate(legs: dict | None, built: dict, shares, share, scalars: dict | None = None):
    """The next gate as a view: what the asset is worth now, if the gate passes, if it
    fails and, where other Phase 3s stay open, where the model would hold it after one
    miss, each per share at ``share`` of the economics. Derived beside the valuation:
    the legs are NPV times a probability, and nothing here feeds the value.

    Stated legs on file outrank the derived ones, as they do in the stakes; the gate's
    event stays the one next_gate names. ``band`` is the PoS band in money, drawn only
    where the placement sets the probability, never for a mixed stage, and only where
    it spans GATE_BAND_MIN or more: estimation spread, kept apart from outcome risk."""
    if not legs:
        return None
    cut = share if share is not None else 1.0
    npv = built["npv"]

    def per_share(pos):
        return (npv * pos * cut * 1e6 / shares) if (shares and pos is not None) else None

    scalars = scalars or {}
    stated = all(scalars.get(key) is not None for key in LEGS)
    pos_success = scalars["pos_success"] if stated else legs["pos_success"]
    pos_failure = scalars["pos_failure"] if stated else legs["pos_failure"]
    held = legs.get("held")
    if held and not stated:
        held = {**held, "per_share": per_share(held["pos"])}
    elif stated:
        held = None
    placement = built.get("pos_placement") or {}
    band = None
    if (not stated and placement and built.get("pos_basis") == placement.get("basis")
            and placement.get("stage") != "mixed"
            and placement.get("low") is not None and placement.get("high") is not None
            and placement["high"] - placement["low"] >= GATE_BAND_MIN):
        band = {"pos_low": placement["low"], "pos_high": placement["high"],
                "per_share_low": per_share(placement["low"]),
                "per_share_high": per_share(placement["high"])}
    trial = legs.get("trial")
    return {
        "gate": legs["gate"], "label": legs["label"], "date": legs.get("date"),
        "date_basis": legs.get("date_basis"), "due": legs.get("due"),
        "why": legs.get("why"),
        "registry_date": legs.get("registry_date"), "guided": legs.get("guided"),
        "trial": ({"nct_id": trial["nct_id"],
                   "indication": (trial.get("indications") or [None])[0],
                   "indications": trial.get("indications") or [],
                   "phase": trial.get("phase"),
                   "primary_completion": trial.get("primary_completion")}
                  if trial else None),
        "legs_basis": "stated" if stated else "derived",
        "pos_now": built["pos"], "pos_success": pos_success, "pos_failure": pos_failure,
        "p_gate": None if stated else legs["p_gate"],
        "p_gate_published": None if stated else legs["p_gate_published"],
        "placed": None if stated else legs.get("placed"),
        "evidence": None if stated else legs.get("evidence"),
        "stated_pos": legs.get("stated"),
        "share": cut,
        "rnpv_now": built["rnpv"] * cut, "rnpv_success": npv * pos_success * cut,
        "rnpv_failure": npv * pos_failure * cut,
        "per_share_now": per_share(built["pos"]),
        "per_share_success": per_share(pos_success),
        "per_share_failure": per_share(pos_failure),
        "held": held,
        "basis": ("stated success and failure legs on file" if stated
                  else legs["basis"]),
        "band": band,
    }


def verdict(db_path, ticker: str, asset_id: int, scenario: str = "base"):
    """One asset's forecast expressed as a view: per share, against the market, ranked.

    The rNPV is the model's answer and nobody trades a number in millions. This turns it
    into the three things a note has to carry: what the asset is worth per share, how that
    sits against what the share costs today, and which assumption the answer depends on
    most. The scenario spread comes from the same engine run three times, so the range is
    the model's own and not a decoration on it.

    A single asset is not a company, and the share of the price it explains is reported as
    exactly that rather than as a target.
    """
    conn = db.get_connection(db_path)
    try:
        company = _company(conn, ticker)
        if company is None:
            return None
        asset = _accessible(conn, company["id"], asset_id, ticker)
        if asset is None:
            return None
        shares = _diluted_shares(conn, company["id"])
        close, close_date = _last_close(conn, company["id"])
        catalyst = _next_catalyst(conn, asset_id)
        name = asset["brand_name"] or asset["generic_name"]
        inputs = assumptions_module.load(conn, asset_id, scenario)
        rows = assumptions_module.rows(conn, asset_id, scenario)
        # The next gate's legs for this scenario's own placement and scalars.
        legs = _legs_or_none(conn, asset_id, inputs)
        # The earliest approval from the same gate, beside the seeded start.
        launch = _launch_or_none(conn, asset_id, scenario, legs)
        # A scenario inherits base and restates only what it changes, so one with no
        # rows of its own is base wearing another name. Counting them is how the range
        # can decline to draw itself rather than showing a spread of nothing.
        by_scenario, defined = {}, {}
        for other in ("bear", "base", "bull"):
            defined[other] = len(assumptions_module.rows(conn, asset_id, other)) > 0
            try:
                by_scenario[other] = forecast.build(
                    assumptions_module.load(conn, asset_id, other))["rnpv"]
            except forecast.ForecastError:
                continue
    finally:
        conn.close()

    try:
        built = forecast.build(inputs)
    except forecast.ForecastError as err:
        return {"ok": False, "missing": err.missing, "name": name}

    share = built.get("economics_share")
    owner = built["owner_rnpv"] if share is not None else built["rnpv"]
    per_share = (owner * 1e6 / shares) if shares else None
    revenue = built["revenue_after_loe"]
    peak = max(revenue) if revenue else None
    peak_year = built["years"][revenue.index(peak)] if peak is not None else None

    spread = {}
    for label, rnpv in by_scenario.items():
        owned = rnpv * (share if share is not None else 1.0)
        spread[label] = {"rnpv": rnpv, "defined": defined.get(label, False),
                         "per_share": (owned * 1e6 / shares) if shares else None}
    # Only a real spread counts. Bear and bull that merely inherit base produce the same
    # number three times, and a range drawn across it would claim work nobody did.
    has_range = bool(defined.get("bear") or defined.get("bull"))
    # The range the next gate sets, derived beside it: never a scenario, so neither
    # spread nor has_range reads it.
    gate = _gate(legs, built, shares, share, inputs.get("scalars"))

    return {
        "ok": True, "ticker": company["ticker"], "asset_id": asset_id, "name": name,
        "scenario": scenario, "mode": built.get("mode"),
        "horizon_end": (built.get("dcf_years") or [None])[-1],
        "price_basis": (inputs.get("scalars") or {}).get("price_basis"),
        # A product valued off revenue never uses its price, so dividing one by the
        # other turns the price into a check: the patient count it implies is a number
        # an analyst can hold against a registry.
        "implied_patients": (
            (built["revenue"][0] / forecast.net_price(inputs["scalars"]))
            if built.get("mode") in ("marketed", "franchise") and built.get("revenue")
            and forecast.net_price(inputs["scalars"]) else None),
        "rnpv": built["rnpv"], "npv": built["npv"], "owner_rnpv": owner,
        "economics_share": share,
        "diluted_shares": shares, "per_share": per_share,
        "close": close, "close_date": close_date,
        "pct_of_price": (per_share / close) if (per_share and close) else None,
        "peak_revenue": peak, "peak_year": peak_year,
        "terminal_share": (built["terminal_pv"] / built["npv"]
                           if built.get("npv") else None),
        "wacc": built["wacc"], "wacc_basis": built.get("wacc_basis"),
        "pos": built["pos"], "pos_basis": built.get("pos_basis"),
        "loe_year": built.get("loe_year"), "loe_basis": built.get("loe_basis"),
        "loe_in_base": built.get("loe_in_base"),
        "spread": spread, "has_range": has_range,
        "gate": gate,
        "gate_range": bool(gate and gate.get("per_share_success") is not None),
        "levers": _levers(inputs, built),
        "next_catalyst": catalyst,
        "launch": launch,
        "unsourced": [r["key"] for r in rows if not (r["source"] or "").strip()],
        "notes": built.get("notes") or [],
    }


def _read_twice(conn, company_id: int, rows: list) -> set:
    """Assets whose full-year figure is another asset's, read from a second filing.

    Pfizer's Inflectra arrives twice: the 10-K product axis files it as "Inflectra /
    Remsima" and the results exhibit as "Inflectra", the name the FDA holds the BLA under.
    Both rows said $646mm for FY2025, so the tagged total counted it twice and the untagged
    remainder read $646mm short. ``data/loe_link.csv`` already says the application is the
    revenue line's, so another asset of the company holding that application and reporting
    the same figure is the same revenue. A different figure is left alone: that is two
    products sharing an application, not one product read twice. The rule lives in
    loe_link.read_twice, which the launch record and the cost-of-sales mix apply too.
    """
    return loe_link.read_twice(conn, {r["id"]: r["value"] for r in rows})


def _revenue_coverage(conn, company_id: int, modelled_ids: list, streams=None):
    """What share of last year's reported revenue the model accounts for.

    The number that keeps a company call honest, and it was measured against the wrong
    denominator: the product rows on file rather than what the company reported. Those
    rows are only what the data sets tag. For Vertex that is 94.4% of revenue, for
    Johnson & Johnson 64.4%, so a fully modelled J&J would have read 100% with a third
    of the company invisible. The denominator is now ``financials.Revenues`` for the
    same year, and the gap between it and the rows is named rather than dropped.

    Three kinds of revenue count as covered: assets that compute, and streams, which are
    lines the company reports that no asset carries (company_lines). What remains is
    ``untagged``: revenue with neither a product row nor a stream, which is the work
    queue nobody had a name for.
    """
    year = conn.execute(
        """SELECT MAX(ar.fiscal_year) FROM asset_revenue ar JOIN assets a
             ON a.id = ar.asset_id
            WHERE a.owner_company_id = ? AND ar.period = 'FY'""",
        (company_id,)).fetchone()[0]
    if not year:
        return None
    rows = [dict(r) for r in conn.execute(
        """SELECT a.id, a.brand_name, ar.value FROM asset_revenue ar
             JOIN assets a ON a.id = ar.asset_id
            WHERE a.owner_company_id = ? AND ar.period = 'FY'
              AND ar.fiscal_year = ? AND ar.value IS NOT NULL
            ORDER BY ar.value DESC""", (company_id, year))]
    twice = _read_twice(conn, company_id, rows)
    # A product row whose revenue a company line carries is the line's, named on the
    # line (company_lines "carries_product"): counted once, as the stream, and not listed
    # as revenue valued at nothing beside the line that values it.
    carried = {s["carries_product"].strip().lower() for s in (streams or [])
               if isinstance(s.get("carries_product"), str)} - {""}
    rows = [r for r in rows if r["id"] not in twice
            and (r["brand_name"] or "").strip().lower() not in carried]
    tagged = sum(r["value"] for r in rows)
    reported = conn.execute(
        """SELECT value FROM financials WHERE company_id = ? AND metric = 'Revenues'
            AND period_type = 'FY' AND fiscal_year = ?""",
        (company_id, year)).fetchone()
    reported = reported["value"] if reported and reported["value"] else None
    covered = sum(r["value"] for r in rows if r["id"] in set(modelled_ids))
    # Streams run in millions, everything in asset_revenue and financials in dollars.
    # A line the filer earns outside its reported top line (Sanofi's other revenues sit
    # beside net sales) is valued and named, but it is not coverage of that total.
    stream_rows = [{"name": s["line"], "revenue": s["base_revenue"] * 1e6}
                   for s in (streams or []) if s.get("base_revenue") is not None
                   and s.get("in_reported_revenue", True)]
    outside = [{"name": s["line"], "revenue": s["base_revenue"] * 1e6}
               for s in (streams or []) if s.get("base_revenue") is not None
               and not s.get("in_reported_revenue", True)]
    from_streams = sum(s["revenue"] for s in stream_rows)
    denominator = reported if reported else tagged
    if not denominator:
        return None
    untagged = (reported - tagged - from_streams) if reported else None
    return {
        "fiscal_year": year, "basis": "reported total" if reported else "tagged rows",
        "reported_revenue": reported, "tagged_revenue": tagged,
        "modelled_revenue": covered, "stream_revenue": from_streams,
        # Can go slightly negative where a stream overlaps a tagged row; that is a
        # seeding error and is left visible rather than clamped away.
        "untagged_revenue": untagged,
        "outside_reported_revenue": sum(s["revenue"] for s in outside),
        "outside_lines": outside,
        "share": (covered + from_streams) / denominator,
        "streams": stream_rows,
        # A nil year is no revenue, so none is carried at nothing: Merck files Remicade's
        # 2025 as a dash, its rights having gone back to Johnson & Johnson in 2024.
        "unmodelled": [{"name": r["brand_name"], "revenue": r["value"],
                        "share": r["value"] / denominator}
                       for r in rows if r["id"] not in set(modelled_ids)
                       and r["value"]][:6],
    }


def _franchises(conn, asset_ids: list) -> list:
    """Every franchise among the modelled assets, and whether its members agree.

    The split is an identity only while the members hold to it: one pool, one ramp, and
    shares that sum to one. Each asset carries its own copy of those numbers because the
    engine values one asset at a time, so nothing stops two members disagreeing. This is
    what notices when they do.
    """
    groups = {}
    for asset_id in asset_ids:
        scalars = (assumptions_module.load(conn, asset_id) or {}).get("scalars") or {}
        if (scalars.get("therapy_mode") or "").strip() != "franchise":
            continue
        pool = scalars.get("franchise_revenue")
        row = conn.execute(
            "SELECT COALESCE(brand_name, generic_name) AS nm FROM assets WHERE id = ?",
            (asset_id,)).fetchone()
        groups.setdefault(pool, []).append({
            "asset_id": asset_id, "name": row["nm"] if row else str(asset_id),
            "growth": scalars.get("franchise_growth_pct"),
            "ramp": scalars.get("share_ramp_pct"),
            "share_now": scalars.get("share_now"),
            "share_plateau": scalars.get("share_plateau")})
    out = []
    for pool, members in groups.items():
        def total(key):
            got = [m[key] for m in members if m[key] is not None]
            return sum(got) if got else None

        def one(key):
            got = {round(m[key], 9) for m in members if m[key] is not None}
            return got.pop() if len(got) == 1 else None

        now, plateau = total("share_now"), total("share_plateau")
        # A share that sums to one at the base year and at the plateau sums to one in
        # every year between, but only while every member decays at the same rate.
        problems = []
        if one("ramp") is None:
            problems.append("members disagree on share_ramp_pct")
        if one("growth") is None:
            problems.append("members disagree on franchise_growth_pct")
        for label, got in (("share_now", now), ("share_plateau", plateau)):
            if got is not None and abs(got - 1.0) > 0.005:
                problems.append(f"{label} sums to {got:.1%}, not 100%")
        out.append({"pool": pool, "members": [m["name"] for m in members],
                    "share_now": now, "share_plateau": plateau,
                    "ramp": one("ramp"), "problems": problems,
                    # Complete only when the shares account for the whole pool. A
                    # franchise missing a member is not wrong, it is partial, and the
                    # products in it are worth less than the pool they sit in.
                    "complete": now is not None and abs(now - 1.0) <= 0.005})
    return out


# --- the sum of the parts ------------------------------------------------------------
# The company as a whole: what the marketed book is worth, what the pipeline adds once
# its probability is taken off, what the lines no asset carries add, and then the
# balance sheet, because an rNPV is an enterprise figure and a share price is an equity
# one. Every part is on file or it is named as missing; nothing is filled in.

ANCHORED = ("marketed", "franchise")


# The window beta.compute wants. A fresh series covering less than this is not used
# for anything, because a beta measured over two years of a five-year window is a
# different statistic wearing the same name.
BETA_WEEKS = 261


def measured_beta(conn, ticker: str, stored: float | None = None) -> dict:
    """The beta the price history says, beside the one on file. Reported, not adopted.

    The stored figures are not stale: recomputed on 2026-09-22 all nineteen came back
    within 0.01 of the value on file, mean absolute difference 0.004, which at 0.1 of
    beta to 50bp of cost of equity is about 5bp. So there is nothing to adopt today.
    What this buys is that drift becomes visible the moment it appears, rather than
    after somebody thinks to check.

    Adoption stays a decision, following this branch's own precedent of a measured
    rate reported and not taken. A partial series reports nothing at all rather than a
    number that would quietly move a discount rate if anyone did adopt it.
    """
    import beta as beta_module

    out = {"stored": stored, "measured": None, "basis": None, "adopted": False,
           "reason": None}
    try:
        value, basis = beta_module.compute(conn, ticker.upper(), weeks=BETA_WEEKS)
    except Exception as exc:
        out["reason"] = f"not measured: {type(exc).__name__}"
        return out
    if value is None:
        out["reason"] = "not enough overlapping weekly history to measure"
        return out
    out["measured"], out["basis"] = value, basis
    if stored is not None:
        out["drift"] = round(value - stored, 4)
    return out


def _cost_of_equity(conn, asset_ids):
    """(ke, basis) from the CAPM components the modelled assets carry, which are the
    company's: risk_free + beta x erp. Falls back to the first WACC on file, and says
    so, where the components are not stated."""
    for asset_id in asset_ids:
        scalars = (assumptions_module.load(conn, asset_id) or {}).get("scalars") or {}
        needed = ("risk_free", "beta", "erp")
        if all(scalars.get(k) is not None for k in needed):
            return (scalars["risk_free"] + scalars["beta"] * scalars["erp"],
                    "CAPM: risk-free plus beta times the equity risk premium"
                    + forecast._vintages(scalars))
        rate, basis = forecast.wacc(scalars)
        if rate is not None:
            return rate, f"WACC ({basis}), no equity components on file"
    return None, None


def _stored_beta(conn, counted: list):
    """The beta the discount rate used, from the first counted asset that carries one."""
    for line in counted:
        scalars = (assumptions_module.load(conn, line["asset_id"]) or {}).get(
            "scalars") or {}
        if scalars.get("beta") is not None:
            return scalars["beta"]
    return None


def _balance_sheet(conn, db_path, ticker: str, company_id: int):
    """Net cash in the reporting currency's millions, dated, from the cash-flow view
    the Financials tab already shows, so the two never disagree. Positive is cash.

    Plus the equity raised after the balance sheet date whose shares the divisor already
    counts (financings.inside_share_count), so cash and shares stand on one date. Dyne's
    July 2026 offering was in its share count and not its cash, which read $2.17 a share
    short. Stated filed proceeds in dollars only; the Financials tab is not changed.

    And the proceeds of an issue the register holds that closed after the balance sheet
    (issued_after.py), whose shares the divisor adds on the same rule, so the two move
    together. A raise entered there is not also taken from the filing text."""
    import financings
    import issued_after
    try:
        import cashflow
        built = cashflow.build_cashflow(db_path, ticker)
    except Exception:
        built = None
    if not built:
        return None
    inputs = built.get("inputs") or {}
    if inputs.get("cash") is None:
        return None
    net_debt = built.get("net_debt")
    as_of = inputs.get("balance_sheet_as_of") or built.get("fiscal_year")
    raised = {"total": None, "rows": []}
    if (built.get("currency") or "USD") == "USD" and isinstance(as_of, str):
        count = _share_count_row(conn, company_id)
        raised = financings.inside_share_count(
            conn, company_id, as_of, count["period_end"] if count else None)
    if (built.get("currency") or "USD") == "USD" and isinstance(as_of, str):
        entered = issued_after.cash(ticker, as_of)
        taken = issued_after.month_closed(ticker)
        kept = [r for r in raised["rows"] if r.get("closed_month") not in taken]
        listed = [{"closed_month": r["closed"][:7], "amount_usd": r["proceeds_usd"],
                   "kind": r["security"], "evidence": r["quote"], "filed_date": None,
                   "form_type": "register"} for r in entered["rows"]]
        raised = {"total": (sum(r["amount_usd"] for r in kept + listed) or None),
                  "rows": kept + listed}
    extra = (raised["total"] or 0.0) / 1e6
    paid = _paid_after(conn, db_path, ticker, as_of, built.get("currency") or "USD")
    spent = paid["total"] or 0.0
    return {"net_cash": (-net_debt / 1e6 + extra - spent) if net_debt is not None else None,
            "cash": inputs["cash"] / 1e6 + extra, "currency": built.get("currency"),
            "as_of": as_of, "debt_basis": inputs.get("debt_basis"),
            "raised_after": extra or None, "raised_rows": raised["rows"],
            "paid_after": paid["total"], "paid_rows": paid["rows"]}


def _paid_after(conn, db_path, ticker: str, as_of, currency: str) -> dict:
    """{total, rows}: the upfront paid on deals that closed after the balance sheet, in
    the reporting currency's millions, to come off net cash.

    Net cash only, not cash: a deal paid with new borrowing leaves cash where it was and
    adds debt the filing does not yet show, and either way net cash is lower by the price.

    The ledger states the price in dollars. A euro or sterling filer's is turned into its
    own currency at the rate the per-share figure is translated back at
    (fx.latest_usd_rates, as _shares_in_price_units uses), so the dollar price comes off
    the dollar value per share exactly. The rate on the closing day would be the filer's
    own book figure; the reference history starts on 2026-07-24, after most of this
    year's closings, and a mix of two rates would move the per-share figure by the
    currency's change rather than by the price. No rate, nothing netted, and the row
    says so."""
    import acquisitions
    got = acquisitions.paid_after(ticker, as_of)
    if not got:
        return {"total": None, "rows": []}
    rate, rate_as_of = 1.0, None
    if currency != "USD":
        import fx as fx_module
        rates = fx_module.latest_usd_rates(db_path or _db_of(conn))
        rate, rate_as_of = rates.get(currency), rates.get("as_of")
    rows, total = [], 0.0
    for r in got:
        local = (r["upfront_musd"] / rate) if (r["upfront_musd"] is not None and rate) else None
        rows.append({**r, "amount": local, "currency": currency,
                     "rate": None if currency == "USD" else rate, "rate_as_of": rate_as_of})
        total += local or 0.0
    return {"total": total or None, "rows": rows}


# How long a bought asset is shown apart from the company's own, in months from the
# closing of the deal that brought it. After that it is part of the business it joined.
ACQUIRED_MONTHS = 24


def _acquired(conn, company_id: int, ticker: str, lines: list, as_of) -> dict:
    """{asset_id: {target, closed}} for the counted assets that came with a deal closed
    within ACQUIRED_MONTHS of ``as_of``. An asset that changed hands twice is dated by
    its first closing: Biogen bought felzartamab with HI-Bio in 2024, and the 2026
    greater China licence from TJ Bio does not make it newly acquired."""
    import datetime as dt
    import acquisitions
    import deal_dossier
    try:
        day = dt.date.fromisoformat(str(as_of)[:10]) if as_of else dt.date.today()
    except ValueError:
        day = dt.date.today()
    since = day - dt.timedelta(days=round(ACQUIRED_MONTHS * 30.44))
    held = {l["asset_id"] for l in lines if l.get("asset_id") is not None}
    first: dict = {}
    for r in acquisitions.rows():
        if (r["ticker"].upper() != ticker.upper()
                or (r.get("status") or "").lower() != "completed"
                or len(r.get("event_date") or "") < 10):
            continue
        for a in deal_dossier._assets(conn, company_id, r["target"], r.get("asset") or ""):
            if a["asset_id"] not in held:
                continue
            seen = first.get(a["asset_id"])
            if seen is None or r["event_date"] < seen["closed"]:
                first[a["asset_id"]] = {"target": r["target"], "closed": r["event_date"][:10]}
    return {k: v for k, v in first.items() if v["closed"] >= since.isoformat()}


def _pending_deals(ticker: str, lines: list) -> dict:
    """{asset_ids, deals}: the counted lines held for a deal agreed and not completed
    (pending_acquisitions.py, which drops a deal the closing watcher found completed),
    grouped by target, each with the price the acquisition ledger states."""
    import acquisitions
    import pending_acquisitions
    rows = pending_acquisitions.for_company(ticker)
    if not rows:
        return {"asset_ids": set(), "deals": []}
    by_name = {(l.get("name") or "").strip().lower(): l for l in lines}
    ledger = acquisitions.rows()
    deals: dict = {}
    import acquired_models
    for r in rows:
        line = by_name.get(r["asset"].strip().lower())
        if line is None:
            # The register names the asset as the release does, 'ofirnoflast (HT-6184)',
            # and the book as its studies do: either name finds it.
            wanted = {acquired_models._norm(n) for n in acquired_models.names_in(r["asset"])}
            line = next((l for name, l in by_name.items()
                         if acquired_models._norm(name) in wanted - {""}), None)
        deal = deals.setdefault(r["target"], {
            "target": r["target"], "announced": r["announced"], "terms": r["terms"],
            "assets": [], "rnpv": 0.0, "price_musd": None})
        if line is not None:
            deal["assets"].append({"asset_id": line["asset_id"], "name": line.get("name"),
                                   "rnpv_share": line["rnpv_share"]})
            deal["rnpv"] += line["rnpv_share"]
    for deal in deals.values():
        agreed = next((x for x in ledger if x["ticker"].upper() == ticker.upper()
                       and acquisitions.same_target(x["target"], deal["target"])
                       and x["status"].lower() not in ("completed",) + acquisitions.REMOVED),
                      None)
        if agreed is not None:
            # The upfront is the price. A contingent part pays on an event, and like a
            # closed deal's tranches (deal_owed.py) it belongs off the equity only where
            # the book values that event, which a ledger row cannot say. So it is listed
            # with the deal and not taken off: AstraZeneca's $1.1bn Rhythm CVR pays on an
            # approval in Prader-Willi syndrome the book does not model, and taken at face
            # it charged AstraZeneca for an upside it was never credited with (audit W6-10,
            # W4-14). A contingent the book can place is a tranche in deal_payments.csv.
            def amount(key):
                try:
                    return float(agreed.get(key))
                except (TypeError, ValueError):
                    return None
            upfront, total = amount("upfront_musd"), amount("total_musd")
            contingent = amount("contingent_musd")
            if upfront is not None:
                deal["price_musd"] = upfront
                if contingent is None and total is not None and total > upfront:
                    contingent = total - upfront
                deal["contingent_musd"] = contingent or None
            elif total is not None:
                deal["price_musd"] = total
    ids = {a["asset_id"] for d in deals.values() for a in d["assets"]}
    return {"asset_ids": ids, "deals": list(deals.values())}


def _pending_view(conn, db_path, pending: dict, currency: str) -> dict:
    """{assets_rnpv, price_local, price_rate, rate_as_of}: the pending deals' assets at
    their rNPV, and their prices in the reporting currency at the rate _paid_after uses.
    A deal with no price on the ledger leaves the price None, and no value with the
    deal is stated."""
    assets = sum(d["rnpv"] for d in pending["deals"])
    prices = [d["price_musd"] for d in pending["deals"]]
    if not pending["deals"] or any(p is None for p in prices):
        return {"assets_rnpv": assets, "price_local": None, "price_rate": None,
                "rate_as_of": None, "currency": currency or "USD"}
    rate, rate_as_of = 1.0, None
    if currency and currency != "USD":
        import fx as fx_module
        rates = fx_module.latest_usd_rates(db_path or _db_of(conn))
        rate, rate_as_of = rates.get(currency), rates.get("as_of")
    price_local = (sum(prices) / rate) if rate else None
    return {"assets_rnpv": assets, "price_local": price_local, "currency": currency or "USD",
            "price_rate": None if (currency or "USD") == "USD" else rate,
            "rate_as_of": rate_as_of}


def _owed_on_deals(conn, db_path, ticker: str, lines: list, currency: str) -> dict:
    """{total, rows}: the risk-weighted contingent payments owed on closed deals
    (deal_owed.for_company), in the reporting currency's millions at the valuation
    anchor. A euro or sterling filer's is turned at the rate _paid_after uses; no rate,
    nothing deducted, and the rows say why."""
    import deal_owed
    try:
        got = deal_owed.for_company(ticker, lines, _valuation_anchor(conn))
    except Exception:
        return {"total": None, "rows": []}
    rate, rate_as_of = 1.0, None
    if currency and currency != "USD":
        import fx as fx_module
        rates = fx_module.latest_usd_rates(db_path or _db_of(conn))
        rate, rate_as_of = rates.get(currency), rates.get("as_of")
    rows = []
    for r in got["rows"]:
        local = (r["pv_musd"] / rate) if (r.get("pv_musd") is not None and rate) else None
        # ``rate`` on a row is the exchange rate from here on; the tranche's own discount
        # rate is kept apart, since the carry to the price date rolls at it.
        rows.append({**r, "pv": local, "currency": currency or "USD",
                     "discount_rate": r.get("rate"),
                     "rate": None if (currency or "USD") == "USD" else rate,
                     "rate_as_of": rate_as_of})
    total = sum(r["pv"] for r in rows if r["status"] == "owed" and r.get("pv"))
    return {"total": total or None, "rows": rows}


def _dividends(conn, company_id: int):
    """The last full year's dividends paid, in millions, and the year. Filers sign the
    outflow both ways, so the magnitude is taken."""
    # Only a dividend from the last completed year or the one before counts. GSK's only
    # row is FY2017, paid by a group that still held Haleon, and taking it off a 2026
    # value made the twelve-month figure fall.
    latest = conn.execute(
        """SELECT MAX(fiscal_year) FROM financials WHERE company_id = ?
            AND metric = 'Revenues' AND period_type = 'FY'""", (company_id,)).fetchone()[0]
    if not latest:
        return None, None
    row = conn.execute(
        """SELECT value, fiscal_year FROM financials WHERE company_id = ?
            AND metric = 'DividendsPaid' AND period_type = 'FY' AND value IS NOT NULL
            AND fiscal_year >= ? ORDER BY fiscal_year DESC LIMIT 1""",
        (company_id, latest - 1)).fetchone()
    if not row or not row["value"]:
        return None, None
    return abs(row["value"]) / 1e6, row["fiscal_year"]


def _valuation_anchor(conn):
    """The date every rNPV stands at: 31 December of the valuation year, the same year
    assumptions.load hands the engine as its valuation base (assumptions.valuation_year,
    pinned by ANCHOR_YEAR and never read from the calendar). Cash flows are discounted to
    it, so a figure read against today's price has to be carried forward from it first."""
    year = assumptions_module.valuation_year(conn)
    return f"{year}-12-31" if year else None


# What a raise costs the holders it dilutes, as a share of the cash it brings in: the
# direct costs of a US seasoned equity offering, 7.1% of proceeds (Lee, Lochhead, Ritter
# and Zhao, "The costs of raising capital", Journal of Financial Research 19(1), 1996,
# offerings of 1990 to 1994), and the offer priced 3.2% under the prior close
# (Altinkilic and Hansen, 1990s offerings; Corwin, Journal of Finance 2003, read 2.2%
# for 1980 to 1998 and the discount rising). Neither is biotech's own figure and both
# are old; later studies read both higher, so this is a floor.
ISSUE_COST = 0.071 + 0.032


def _signed_years(start: str | None, end: str | None) -> float | None:
    import datetime as dt
    try:
        return (dt.date.fromisoformat(end[:10]) - dt.date.fromisoformat(start[:10])).days / 365.25
    except (TypeError, ValueError):
        return None


def _burn_to_launch(conn, company_id: int, marketed: list, pipeline: list,
                    balance: dict | None, ke: float | None, close_date) -> dict:
    """The cash a clinical-stage company spends before its first modelled launch, and
    the cost of raising what its net cash does not cover, both in the reporting
    currency's millions at the price date.

    A pipeline product's cash flows start in its launch year, and every cost they carry
    is a ratio of its own revenue. So the money spent getting there, the research and the
    company around it, was charged nowhere, and a company burning $962mm a year for three
    years before its first launch was valued as if it reached market for free (Vaxcyte,
    2026-12-07). This is that spend: the trailing twelve months of operating cash flow
    (runway.trailing_burn), from the balance sheet date to 1 January of the first year a
    modelled pipeline product sells, discounted at the cost of equity. Full burn to that
    date, not risked: the spending comes before the readouts that would cut it.

    Then the raise. The cash to launch less net cash is the shortfall, which has to come
    from new shares, and a raise costs the holders it dilutes ISSUE_COST of what it
    brings in. Discounted from the day the cash runs out at the current burn. A raise at
    fair value is otherwise neutral, since the spend is already charged above.

    Only a company the filings show selling nothing (runway.stage), with no marketed
    product modelled, a negative trailing operating cash flow in dollars, and a modelled
    launch to spend towards. Anything else returns nil with the reason."""
    import runway
    out = {"value": 0.0, "issue_cost": 0.0, "burn_annual": None, "basis": None,
           "from": None, "launch_year": None, "cash_needed": None, "shortfall": None,
           "reason": None}
    if marketed:
        out["reason"] = "a marketed product is modelled; its costs are in its own lines"
        return out
    if runway.stage(conn, company_id) != runway.CLINICAL:
        out["reason"] = "the filings show product sales"
        return out
    if not balance or balance.get("net_cash") is None or ke is None:
        out["reason"] = "no balance sheet or cost of equity on file"
        return out
    if (balance.get("currency") or "USD") != "USD":
        out["reason"] = "not a dollar filer"
        return out
    burn = runway.trailing_burn(conn, company_id)
    if burn.get("burn") is None or burn["burn"] >= 0:
        out["reason"] = "no negative operating cash flow on file"
        return out
    launches = []
    for part in pipeline:
        for year, row in zip(part.get("dcf_years") or [], part.get("pnl_share") or []):
            if (row.get("revenue") or 0) > 0:
                launches.append(year)
                break
    if not launches:
        out["reason"] = "no modelled launch to spend towards"
        return out
    rate = burn["burn"] / -1e6
    start = balance.get("as_of")
    launch = f"{min(launches)}-01-01"
    span = _signed_years(start, launch)
    to_price = _signed_years(close_date, start)
    if span is None or to_price is None:
        out["reason"] = "no balance sheet date"
        return out
    out.update(burn_annual=rate, basis=burn.get("basis"), **{"from": start},
               launch_year=min(launches))
    if span <= 0:
        out["reason"] = "the first modelled launch is before the balance sheet date"
        return out
    g = math.log(1.0 + ke)
    # sum of rate * (1+ke)^-(t - price) over t from start to launch, continuously
    out["value"] = rate * math.exp(-g * to_price) * (1.0 - math.exp(-g * span)) / g
    need = rate * span
    short = max(0.0, need - balance["net_cash"])
    out["cash_needed"], out["shortfall"] = need, short
    if short > 0:
        runs_out = to_price + max(balance["net_cash"], 0.0) / rate
        out["issue_cost"] = (short * ISSUE_COST / (1.0 - ISSUE_COST)
                             * math.exp(-g * max(runs_out, 0.0)))
    return out


def _years_between(start: str | None, end: str | None) -> float:
    import datetime as dt
    if not (start and end):
        return 0.0
    try:
        days = (dt.date.fromisoformat(end[:10]) - dt.date.fromisoformat(start[:10])).days
    except ValueError:
        return 0.0
    return max(days, 0) / 365.25


def _redated(value: float, rate, flows: list, anchor, sheet_date, to_price: float):
    """(rolled, realised) for one part of the sum: its value carried from the valuation
    anchor to the price date at its own rate, and the share of it the balance sheet
    already holds.

    ``value`` stands at the anchor, 31 December of the valuation year, and counts every
    cash flow of the years after it; ``flows`` is [(year, risked cash flow)], each spread
    evenly over its calendar year. A flow that fell between the anchor and the balance
    sheet is in the cash that balance sheet reports, or was paid out before it, so it is
    in net cash already and is taken off the enterprise value here: ``realised`` is what
    those flows are worth at the price date, rolled from the middle of the stretch each
    fell in. Until 2026-12-22 nothing was taken off, and a company valued on a September
    balance sheet counted nine months of its own 2026 cash twice (audit W1-01, W4-06,
    W6-04, W7-06: Bristol Myers 4.4% of its value, Pfizer 6.8%).

    Each part rolls at the rate it was discounted at, not the cost of equity (W1-05).
    """
    r = rate or 0.0
    rolled = value * (1.0 + r) ** to_price
    to_sheet = _years_between(anchor, sheet_date)
    realised = 0.0
    if to_sheet > 0:
        for year, flow in flows:
            if not flow:
                continue
            low = _years_between(anchor, f"{year - 1}-12-31")
            high = _years_between(anchor, f"{year}-12-31")
            top = min(high, to_sheet)
            if high <= low or top <= low:
                continue
            realised += (flow * (top - low) / (high - low)
                         * (1.0 + r) ** (to_price - (low + top) / 2.0))
    return rolled, realised


_LAUNCH_RECORD: dict = {}


def _launch_record(db_path, ticker: str, anchor: str, lag: int) -> dict:
    """{history_rd, launched}: the R&D the company spent in the ``lag`` years to the
    valuation year, and the ids of its products already selling or approved by then.
    Cached for an hour, since a break-point revalues the book many times."""
    import time
    import approval_dates
    import future_pipeline as FP
    key = (str(db_path), ticker.upper(), anchor, lag)
    hit = _LAUNCH_RECORD.get(key)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    base_year = int(anchor[:4])
    conn = db.get_connection(db_path)
    try:
        company = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                               (ticker.upper(),)).fetchone()
        out = {"history_rd": {}, "launched": set()}
        if company is not None:
            out["history_rd"] = FP.rd_history(conn, company["id"], base_year - lag + 1,
                                              base_year)
            for row in conn.execute(
                    """SELECT a.id, COALESCE(a.brand_name, a.generic_name) AS name,
                              EXISTS (SELECT 1 FROM asset_revenue r WHERE r.asset_id = a.id
                                        AND r.fiscal_year <= ? AND r.value > 0) AS sold
                         FROM assets a WHERE a.owner_company_id = ?""",
                    (base_year, company["id"])):
                if row["sold"]:
                    out["launched"].add(row["id"])
                    continue
                approved, _route = approval_dates.first_approval(conn, row["id"], row["name"])
                if approved and approved[:10] <= anchor[:10]:
                    out["launched"].add(row["id"])
    finally:
        conn.close()
    _LAUNCH_RECORD[key] = (time.time(), out)
    return out


def _future_pipeline(db_path, parts: list, anchor: str | None, ticker: str = "",
                     rate_override: float | None = None) -> dict:
    """The launches the book's R&D buys, valued. {value, reason, ...}; value is None
    with a reason wherever an input is not on file. ``rate_override`` replaces the blended
    launch productivity, for a break-point asking what rate the price assumes."""
    import future_pipeline as FP
    if not anchor:
        return {"value": None, "reason": "no valuation year on file"}
    base_year = int(anchor[:4])
    book_rd: dict = {}
    totals = {"revenue": 0.0, "cogs": 0.0, "sga": 0.0, "rd": 0.0, "other": 0.0,
              "ebit": 0.0, "tax": 0.0}
    waccs, growths, book_parts, named_parts, tails = [], [], [], [], []
    not_medicines = []
    # Every line's cash before R&D and its R&D, each year of its forecast, for the
    # funding diagnostic: the company's cash pays for research whatever line earns it.
    company_cash: dict = {}
    company_rd: dict = {}
    for part in parts:
        # Expected values: a pipeline product's P&L is unrisked, so its whole row is taken
        # at its probability, once. A book that counted the revenue in full would leave
        # its launches too little room, and R&D that is only spent if the asset reaches
        # market buys launches only in that case. Nothing is counted twice: the launch
        # rate prices attrition per dollar spent, and the probability prices whether the
        # dollar is spent at all. Every row is risked together, revenue with it, so the
        # cost ratios the launches are charged are a ratio of expected values: risking
        # the R&D alone would lower the R&D ratio and raise the launches' margin.
        odds = part.get("pos") if part.get("pos") is not None else 1.0
        rows = [{k: (v * odds if isinstance(v, (int, float)) else v)
                 for k, v in row.items()} for row in part.get("pnl_share") or []]
        entry = {"revenue": {year: (row.get("revenue") or 0.0)
                             for year, row in zip(part.get("dcf_years") or [], rows)},
                 "loe_year": part.get("loe_year"),
                 "loe_in_base": part.get("loe_in_base"),
                 "growth": part.get("long_run_growth"),
                 # Carried past its forecast as its own terminal value carries it,
                 # products and company lines alike.
                 **({"tail": part["terminal_tail"]} if "terminal_tail" in part else {})}
        # The R&D ratio its terminal value charges past the forecast: the final year's.
        for year, row in zip(part.get("dcf_years") or [], rows):
            company_cash[year] = company_cash.get(year, 0.0) + (
                (row.get("revenue") or 0.0) - (row.get("cogs") or 0.0)
                - (row.get("sga") or 0.0) - (row.get("other") or 0.0)
                - (row.get("tax") or 0.0))
            company_rd[year] = company_rd.get(year, 0.0) + (row.get("rd") or 0.0)
        last_row = rows[-1] if rows else {}
        rd_ratio = ((last_row.get("rd") or 0.0) / last_row["revenue"]
                    if last_row.get("revenue") else None)
        # Revenue that is not a medicine the filer sells (company_lines.KEYS): it is not
        # part of the book the launches refill, and its margins are not the ones a future
        # drug would earn. The R&D it is charged is settled below, by what the launch rate
        # divides by.
        if part.get("buys_launches") is False:
            not_medicines.append((part, rows, entry, rd_ratio))
            continue
        book_parts.append(entry)
        if part.get("asset_id") is not None:
            named_parts.append((part["asset_id"], book_parts[-1]))
        for year, row in zip(part.get("dcf_years") or [], rows):
            book_rd[year] = book_rd.get(year, 0.0) + (row.get("rd") or 0.0)
        if rd_ratio:
            tails.append((book_parts[-1], rd_ratio))
        if rows:
            first = rows[0]
            for k in totals:
                totals[k] += first.get(k) or 0.0
            if part.get("wacc") is not None and first.get("revenue"):
                waccs.append((first["revenue"], part["wacc"]))
            if part.get("long_run_growth") is not None and first.get("revenue"):
                growths.append((first["revenue"], part["long_run_growth"]))
    if not book_rd or not totals["revenue"]:
        return {"value": None, "reason": "no R&D in the modelled book's P&L"}
    pool = FP.pooled(db_path)
    if pool.get("rate") is None:
        return {"value": None, "reason": "no pooled launch productivity on file"}
    bounds = FP.defaults()
    loe_default = (assumptions_module.loe_defaults().get("unknown") or {})
    erosion = (assumptions_module.erosion_defaults().get("unknown") or {})
    if not (loe_default.get("years_from_launch") and erosion.get("year1_pct") is not None):
        return {"value": None, "reason": "no exclusivity or erosion default on file"}
    revenue = totals["revenue"]
    ratios = {"cogs": totals["cogs"] / revenue, "sga": totals["sga"] / revenue,
              "rd": totals["rd"] / revenue, "other": totals["other"] / revenue,
              "tax": (totals["tax"] / totals["ebit"]) if totals["ebit"] > 0 else 0.0}
    wacc = sum(r * w for r, w in waccs) / sum(r for r, _ in waccs) if waccs else None
    if wacc is None:
        return {"value": None, "reason": "no discount rate in the modelled book"}
    lag = int(bounds["lag_years"]["value"])
    own = next((f for f in pool.get("filers") or [] if f["ticker"] == ticker.upper()), None)
    # A line that sells no medicine is still charged the company's R&D ratio, and the
    # launch rate divides launch revenue by the company's whole R&D, that line's share
    # included. So its R&D buys launches as every other dollar the rate counts does:
    # charging it and crediting nothing took Biogen's Ocrevus royalty, charged 18% of
    # its revenue in R&D like every Biogen line, out of the launches the rate says that
    # R&D buys, the asymmetry the future pipeline exists to remove. Only where the rate
    # divides by a medicines segment's R&D (Johnson & Johnson, whose MedTech R&D is
    # outside it) does such a line's R&D buy nothing.
    # Nor where the filer's own record is too short to count in the pool. Its rate is
    # then the pool's in all but a sliver of credibility, and the pool divides other
    # filers' launches by their R&D, which holds no seed or consumer research: crediting
    # Bayer's Crop Science R&D, EUR 2.0bn a year, with drug launches at the pooled rate
    # would buy medicines with money spent on corn traits.
    if own and own.get("counted") and not own.get("rd_segment"):
        for part, rows, entry, rd_ratio in not_medicines:
            for year, row in zip(part.get("dcf_years") or [], rows):
                book_rd[year] = book_rd.get(year, 0.0) + (row.get("rd") or 0.0)
            if rd_ratio:
                tails.append((entry, rd_ratio))
    # The filer's own record at its credibility, the pool for the rest. A filer with no
    # launch record on file takes the pool outright.
    rate_used = own["blended"] if own and own.get("blended") is not None else pool["rate"]
    if rate_override is not None:
        rate_used = rate_override
    # The franchise holds its real size: its room and its renewal grow at expected
    # inflation (future_pipeline_defaults.csv says why). Without that row it grows no
    # faster than the book says its own products do in the long run.
    # Expected inflation as the market last quoted it, so the franchise's long-run
    # growth moves with the same rates its discount rate does. The defaults file carries
    # the reasoning and the fallback where the series has not been fetched.
    from fetchers import rates_fred
    breakeven = rates_fred.latest(db_path, "T10YIE")
    if breakeven:
        long_run = breakeven["value"]
        long_run_basis = (f"{breakeven['description']} (FRED T10YIE), {breakeven['as_of']}: "
                          f"{breakeven['value']:.2%}, the same rates the discount rate reads")
    elif bounds.get("franchise_growth") is not None:
        long_run = bounds["franchise_growth"]["value"]
        long_run_basis = bounds["franchise_growth"]["source"]
    else:
        long_run = (sum(r * g for r, g in growths) / sum(r for r, _ in growths)
                    if growths else 0.0)
        long_run_basis = ("the book's revenue-weighted long-run growth" if growths
                          else "no long-run growth on file, so replacement only")
    horizon = int(bounds["horizon_years"]["value"])
    span = list(range(base_year + 1, base_year + 1 + horizon))
    book = FP.book_revenue(book_parts, span, erosion["year1_pct"],
                           erosion.get("decay_pct") or 0.0)
    # The R&D a product's terminal value charges past its forecast buys launches, as the
    # R&D inside the forecast does: its terminal value counts the cost, so the line that
    # counts the return has to count it too. Without it a product whose exclusivity moved
    # past its forecast took R&D the launches would have spent and bought nothing with
    # it, and equity fell as the exclusivity lengthened (Vertex's Alyftrek, LOE 2043 to
    # 2050: the launches ran short from 2056 for want of the cohorts it had displaced).
    for entry, ratio in tails:
        last = max((y for y, v in entry["revenue"].items() if v), default=None)
        if last is None:
            continue
        later = [y for y in span if y > last]
        for year, value in FP.book_revenue([entry], later, erosion["year1_pct"],
                                           erosion.get("decay_pct") or 0.0).items():
            book_rd[year] = book_rd.get(year, 0.0) + value * ratio
    space, peak, peak_year = FP.room(book, long_run)
    # Launches the R&D already spent will buy, less the ones the book names: a product
    # neither selling nor approved by the valuation date is one of those launches.
    record = (_launch_record(db_path, ticker, anchor, lag) if ticker
              else {"history_rd": {}, "launched": set()})
    # Its whole revenue as the book carries it, the tail past its forecast included: the
    # launch is one of those cohorts' products for as long as it sells. Counted over its
    # forecast years alone, the tail sat in the book and in the cohorts both, and a later
    # LOE, which stretches an unlaunched product's forecast, moved revenue from the tail
    # into the years that come off, so the launches lost more than the product gained:
    # Amgen's Maridebart Cafraglutide from 2031 to 2034 added 6.50 a share and took 7.38
    # off the launches.
    named: dict = {}
    for asset_id, entry in named_parts:
        if asset_id in record["launched"]:
            continue
        for year, value in FP.book_revenue([entry], span, erosion["year1_pct"],
                                           erosion.get("decay_pct") or 0.0).items():
            named[year] = named.get(year, 0.0) + value
    # The launches are charged the capital their growth takes, as the book's own
    # products are: a franchise that grows builds the plant to make what it sells.
    import growth_investment as GI
    conn_gi = db.get_connection(db_path)
    try:
        charge = conn_gi.execute(
            """SELECT a.source FROM assumptions a JOIN assets s ON s.id = a.asset_id
                 JOIN companies c ON c.id = s.owner_company_id
                WHERE c.ticker = ? AND a.key = 'other_costs_pct' LIMIT 1""",
            (ticker.upper(),)).fetchone() if ticker else None
        invest = ((GI.for_company(conn_gi, ticker, charge["source"] if charge else None)
                   .get("value") or 0.0) if ticker else 0.0)
    finally:
        conn_gi.close()
    got = FP.simulate(book_rd, rate_used, lag, int(loe_default["years_from_launch"]),
                      erosion["year1_pct"], erosion.get("decay_pct") or 0.0, ratios,
                      wacc, base_year, horizon, long_run_growth=long_run, room=space,
                      history_rd=record["history_rd"], named=named,
                      growth_investment=invest, book=book,
                      book_charged=_charged_growth(book_parts))
    dividends, interest = _payouts(db_path, ticker)
    return {"value": got["value"], "reason": None, "rate": pool["rate"],
            "rate_used": rate_used,
            "funding": FP.funding(company_cash, company_rd, got["flows"], ratios,
                                  dividends, interest),
            "own_rate": own["rate"] if own else None,
            "own_launches": own["launch_count"] if own else 0,
            "credibility": own["credibility"] if own else 0.0,
            "credibility_k": (pool.get("credibility") or {}).get("k"),
            "own_counted": bool(own and own["counted"]),
            "pooled_filers": pool["n"], "lag_years": lag,
            "lag_source": bounds["lag_years"]["source"],
            "life_years": int(loe_default["years_from_launch"]),
            "first_launch_year": got["first_launch_year"], "cohorts": got["cohorts"],
            "replacement": got["replacement"], "wacc": wacc, "ratios": ratios,
            "renewal": got["renewal"], "credited_share": got["credited_share"],
            "long_run_growth": long_run, "long_run_basis": long_run_basis,
            "book_rd_first": book_rd.get(base_year + 1),
            "book_peak": peak, "book_peak_year": peak_year,
            # The ceiling the launches are held to, named rather than left implicit.
            # It is the single strongest claim in the sum: the company's revenue never
            # exceeds its own best modelled year in real terms, so the launches refill
            # erosion and never make the business bigger. It is also the binding
            # constraint on the gap to any price above the book. For Lilly the future
            # pipeline asymptotes near $315bn however productive its research is, where
            # closing the gap to the market would take $764bn, so no launch rate reaches
            # it and the break-point on that lever correctly reports no answer.
            "cap": {
                "peak": peak, "peak_year": peak_year, "growth": long_run,
                "basis": "the book's own best year in real terms, grown at the long-run "
                         "rate from it: the launches refill what erodes and do not make "
                         "the company larger than it has ever modelled being. Measured, "
                         "not assumed: ten-year real revenue growth for US large-cap "
                         "pharma from 2007 to 2025 is nil once purchases are held out, "
                         "and the one prior organic breakout of this shape, Gilead on "
                         "hepatitis C, gave back a third of its peak within a decade "
                         "(docs/perpetuity.md)",
                "capped_share": got.get("capped_share"),
                "binds": bool((got.get("capped_share") or 0) > 0.01),
            },
            "growth_investment": invest,
            "history_rd": record["history_rd"], "history_cohorts": got.get("history_cohorts"),
            "named_launch_revenue": sum(named.values()),
            "named_overlap": got.get("named_overlap"),
            "capped_from": got.get("capped_from"), "capped_share": got.get("capped_share"),
            "flows": [f for f in got["flows"] if f["revenue"]][:40]}


def _payouts(db_path, ticker: str) -> tuple:
    """(dividends, interest) of the last full year, in millions, each None where not on
    file: what the company pays out before any research is paid for."""
    if not ticker:
        return None, None
    conn = db.get_connection(db_path)
    try:
        company = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                               (ticker.upper(),)).fetchone()
        if company is None:
            return None, None
        dividends, _ = _dividends(conn, company["id"])
        latest = conn.execute(
            """SELECT MAX(fiscal_year) FROM financials WHERE company_id = ?
                AND metric = 'Revenues' AND period_type = 'FY'""",
            (company["id"],)).fetchone()[0]
        interest = None
        if latest:
            for metric in ("InterestPaidOperating", "InterestPaidFinancing"):
                row = conn.execute(
                    """SELECT value FROM financials WHERE company_id = ? AND metric = ?
                        AND period_type = 'FY' AND fiscal_year = ? AND value IS NOT NULL
                        ORDER BY period_end DESC LIMIT 1""",
                    (company["id"], metric, latest)).fetchone()
                if row and row["value"]:
                    interest = (interest or 0.0) + abs(row["value"]) / 1e6
        return dividends, interest
    finally:
        conn.close()


def _charged_growth(book_parts: list) -> dict:
    """{year: the book's rise that year}, on the forecast years alone, as growth_charge
    charges it: what the launches' charge must not charge again. A part's tail past its
    forecast is not charged there, so it is not taken off here."""
    revenue: dict = {}
    for part in book_parts:
        for year, value in (part.get("revenue") or {}).items():
            revenue[year] = revenue.get(year, 0.0) + (value or 0.0)
    years = sorted(revenue)
    return {y: max(0.0, revenue[y] - revenue[p]) for p, y in zip(years, years[1:])}


def growth_share(conn, ticker: str) -> dict:
    """What a dollar of revenue added has cost the filers, and where that came from.

    A company constant measured from the filers' own history, so it does not move with
    a forecast. Split out from the charge itself because a break-point trial rebuilds
    the revenue path hundreds of times and must not re-read this for each one.
    """
    import growth_investment as GI
    charge = conn.execute(
        """SELECT a.source FROM assumptions a JOIN assets s ON s.id = a.asset_id
             JOIN companies c ON c.id = s.owner_company_id
            WHERE c.ticker = ? AND a.key = 'other_costs_pct' LIMIT 1""",
        (ticker.upper(),)).fetchone() if ticker else None
    return GI.for_company(conn, ticker, charge["source"] if charge else None)


def growth_charge(parts: list, anchor, wacc, got: dict, opening=None) -> dict:
    """The present value of the capital the book's net revenue growth takes.

    Charged on the book's own net growth, year by year, discounted at the rate its
    products carry. A year that adds nothing is charged nothing, and a year that
    shrinks is not credited.

    Pure, given ``got`` from ``growth_share``. It has to be, because the break-points
    engine rebuilds the book on every trial and has to charge the trial's own revenue
    path: freezing this at the base book made a trial that halves a product still pay
    for the plant that product no longer needs.
    """
    if not anchor or wacc is None:
        return {"value": None, "opening": opening,
                "reason": "no valuation year or discount rate on file"}
    share = got.get("value")
    if not share:
        return {"value": 0.0, "share": share, "basis": got.get("basis"),
                "reason": got.get("reason"), "opening": opening}
    revenue: dict = {}
    for part in parts:
        odds = part.get("pos") if part.get("pos") is not None else 1.0
        for year, row in zip(part.get("dcf_years") or [], part.get("pnl_share") or []):
            revenue[year] = revenue.get(year, 0.0) + (row.get("revenue") or 0.0) * odds
    if not revenue:
        return {"value": 0.0, "share": share, "basis": got.get("basis"),
                "opening": opening}
    # The first forecast year's growth is measured against what the company already
    # sells, so the step from the reported year into the book is charged like any other.
    base_year, pv, previous, charges = int(anchor[:4]), 0.0, opening, []
    for year in sorted(revenue):
        if previous is not None and revenue[year] > previous:
            charge = share * (revenue[year] - previous)
            pv += charge / (1.0 + wacc) ** ((year - base_year) - 0.5)
            charges.append((year, charge))
        previous = revenue[year]
    # The opening rides back out so a caller rebuilding this book charges its growth
    # from the same starting point rather than from the first modelled year. The charge
    # of each year rides out too, so the part of it spent before the balance sheet can
    # come off with the rest of the cash that sheet already reflects (_redated).
    return {"value": pv, "share": share, "basis": got.get("basis"),
            "peak_revenue": max(revenue.values()), "opening": opening,
            "charges": charges}


def _growth_investment(conn, ticker: str, parts: list, anchor, wacc, opening=None):
    """Read the share, then charge it. The two steps kept together for one caller."""
    if not anchor or wacc is None:
        return {"value": None, "opening": opening,
                "reason": "no valuation year or discount rate on file"}
    return growth_charge(parts, anchor, wacc, growth_share(conn, ticker), opening)


def _sotp(conn, db_path, ticker: str, company_id: int, lines: list, streams: list,
          shares, close, reported_revenue: list, coverage, close_date=None,
          count_pending: bool = True):
    """The sum of the parts, and the twelve-month value it rolls to.

    Marketed products count at their rNPV, which for an approved product is its NPV.
    Pipeline assets count at their rNPV, the NPV cut by the probability of success,
    and the unrisked figure is kept beside it so the haircut is visible. Lines no
    asset carries count in full. That sum is the modelled enterprise value; net cash
    turns it into equity; diluted shares turn equity into a figure per share.

    The twelve-month value is the standard roll-forward: a DCF's value grows at the
    cost of equity over the year, and the dividend paid out during it is subtracted,
    since it has left the company by then. It is a mechanical consequence of the
    model, not a target, and it is only as good as the parts above it. Whatever the
    model does not reach is named beside the figure rather than filled in.
    """
    def per_share(mm):
        return (mm * 1e6 / shares) if (shares and mm is not None) else None

    counted = [l for l in lines if l.get("counted", True)]
    # A deal agreed and not completed counts in the headline: its assets, held in this
    # company's name, are valued as the company's, and the price agreed comes off the
    # equity as a claim of its own (pending_price below), so the value is the business
    # the company will own and not the business plus a free purchase. The value without
    # the deal is stated beside it. A deal whose price the ledger does not state is left
    # out altogether, since its assets cannot be counted without the price.
    pending = _pending_deals(ticker, counted)
    out_ids = {a["asset_id"] for d in pending["deals"]
               if not count_pending or d["price_musd"] is None for a in d["assets"]}
    counted = [l for l in counted if l.get("asset_id") not in out_ids]
    # And a deal none of whose assets the book models is left out too: its price would
    # come off the equity with nothing beside it (Halia, 2026-12-10, before ofirnoflast
    # had a seed). It is listed in ``left_out`` until an asset is modelled.
    priced = {**pending, "deals": [d for d in pending["deals"]
                                   if count_pending and d["price_musd"] is not None
                                   and d["assets"]]}
    # Approved against not yet approved, not how revenue is built: Casgevy is on sale
    # and patient-built, and its 81% is durability and reimbursement, not approval.
    marketed = [l for l in counted if l.get("is_marketed")]
    pipeline = [l for l in counted if not l.get("is_marketed")]
    m_rnpv = sum(l["rnpv_share"] for l in marketed)
    p_rnpv = sum(l["rnpv_share"] for l in pipeline)
    p_npv = sum(l.get("npv_share") or 0.0 for l in pipeline)
    s_rnpv = sum(s["rnpv"] for s in streams)
    # The research the book is charged buys launches beyond the modelled pipeline, and
    # this is what that has historically been worth. Built over the counted assets and
    # the lines, which are what pays the R&D.
    future = _future_pipeline(db_path, counted + list(streams), _valuation_anchor(conn),
                              ticker)
    f_value = future.get("value") or 0.0
    # The capital the book's own growth takes. Charged once over the book rather than
    # inside each product, because the share was measured against each filer's net
    # revenue growth: a franchise moving from one product to the next builds capacity
    # for the difference, not for the whole of the new one. The launch line charges its
    # own growth inside the simulation.
    reported_now = next((r["value"] for r in sorted(reported_revenue,
                                                    key=lambda r: -r["fiscal_year"])
                         if r.get("value") is not None), None)
    # Revenue the book carries that the reported total never held (Sanofi's other
    # revenues, the products an acquisition brought) is part of where the book starts,
    # not growth it has to build for.
    outside = sum(s["base_revenue"] for s in streams
                  if s.get("base_revenue") is not None
                  and not s.get("in_reported_revenue", True))
    growth = _growth_investment(conn, ticker, counted + list(streams),
                                _valuation_anchor(conn), future.get("wacc"),
                                opening=(reported_now + outside) if reported_now else None)
    g_value = growth.get("value") or 0.0
    ev = m_rnpv + p_rnpv + s_rnpv + f_value - g_value
    balance = _balance_sheet(conn, db_path, ticker, company_id)
    net_cash = balance["net_cash"] if balance else None
    cash = balance["cash"] if balance else None
    ke, ke_basis = _cost_of_equity(conn, [l["asset_id"] for l in counted])
    # The rNPV stands at the last fiscal year end and the price at the last close. Each
    # part is carried across that gap at its own discount rate before it is read against
    # the price: Amgen's gap is eight months, about 5.6% of the value, and labelling the
    # year-end figure "today" left it uncredited. The balance sheet is the latest one
    # filed, usually later than the anchor, so the cash flow the model puts between the
    # two is in its net cash already and comes off here (_redated). Net cash is added
    # after the carry, uncarried.
    anchor = _valuation_anchor(conn)
    # A filer with no dated balance sheet is read at its fiscal year, a bare number: the
    # year's end, which is where its annual sheet stands.
    sheet = balance.get("as_of") if balance else None
    sheet_date = (f"{sheet}-12-31" if isinstance(sheet, int)
                  else str(sheet)[:10] if sheet else None)
    years_to_price = _years_between(anchor, close_date) if ke is not None else 0.0

    def risked(part, odds=1.0):
        return [(year, (row.get("fcff") or 0.0) * odds)
                for year, row in zip(part.get("dcf_years") or [],
                                     part.get("pnl_share") or [])]
    parts = ([(l["rnpv_share"], l.get("wacc"),
               risked(l, l.get("pos") if l.get("pos") is not None else 1.0))
              for l in marketed + pipeline]
             + [(s["rnpv"], s.get("wacc"), risked(s)) for s in streams]
             + [(f_value, future.get("wacc"),
                 [(f["year"], f.get("fcff") or 0.0) for f in future.get("flows") or []]),
                (-g_value, future.get("wacc"),
                 [(year, -charge) for year, charge in growth.get("charges") or []])])
    rolled = realised = 0.0
    for value, rate, flows in parts:
        part_rolled, part_realised = _redated(value, rate if rate is not None else ke,
                                              flows, anchor, sheet_date, years_to_price)
        rolled += part_rolled
        realised += part_realised
    carry = rolled - ev
    enterprise_today = ev + carry - realised
    # Cash and debt are not the only claims between the enterprise and the shareholders.
    # A pension deficit, a deal instalment still owed, a minority's slice of a
    # consolidated subsidiary and a business held at equity are all filed, and all sit
    # outside net cash (other_claims).
    claims = other_claims.for_company(conn, ticker)
    claims_total = claims["total"] if not claims.get("reason") else 0.0
    # What the company still owes on its closed deals, each tranche risk-weighted on the
    # bought asset's own line (deal_owed.py). It stands at the valuation anchor like an
    # rNPV, so it is carried to the price date as the parts are, each tranche at the
    # rate it was discounted at (a deferred payment, at face, at the cost of equity).
    owed = _owed_on_deals(conn, db_path, ticker, counted,
                          balance.get("currency") if balance else "USD")
    owed_today = sum(
        r["pv"] * (1.0 + (r["discount_rate"] if r.get("discount_rate") is not None
                          else (ke or 0.0))) ** years_to_price
        for r in owed["rows"] if r.get("status") == "owed" and r.get("pv"))
    # The assets bought in the last two years, shown apart from the company's own in the
    # bridge. Inside the marketed and pipeline sums above, not added to them.
    bought = _acquired(conn, company_id, ticker, counted, close_date)
    # The assets of a deal agreed and counted are bought assets too, not yet closed.
    for d in priced["deals"]:
        for a in d["assets"]:
            bought.setdefault(a["asset_id"], {"target": d["target"], "closed": None,
                                              "pending": True})
    acquired_rows = [{"asset_id": l["asset_id"], "name": l.get("name"),
                      "is_marketed": bool(l.get("is_marketed")),
                      "rnpv_share": l["rnpv_share"], **bought[l["asset_id"]]}
                     for l in counted if l.get("asset_id") in bought]
    a_marketed = sum(r["rnpv_share"] for r in acquired_rows if r["is_marketed"])
    a_pipeline = sum(r["rnpv_share"] for r in acquired_rows if not r["is_marketed"])
    paid = (balance.get("paid_after") or 0.0) if balance else 0.0
    # A company that sells things and whose products are all unmodelled has no sum to
    # take to a share price. The parts are cash, a pipeline and nothing for the business
    # the company actually runs, so the figure reads as a company worth its balance
    # sheet: BioMarin came out at minus $16.78 a share against $57.49 on $3.2bn of
    # revenue, Neurocrine at $6.00 against $146.38 on $2.9bn. That is not a smaller sum,
    # it is the wrong one, which is the refusal the engine already makes of a layer it
    # cannot fully specify.
    #
    # Nil, not thin. A book covering part of a company is reported with its coverage
    # share and read as thin, which is what that number is for; Ionis covers 12% of its
    # revenue and its modelled products are still worth $18.19 a share.
    # Products it sells and does not model, not merely nil product value: a clinical
    # stage company with collaboration revenue and no marketed product at all is valued
    # correctly as a pipeline and cash, and Beam, Moderna and Korro were refused by a
    # reading that only asked whether the product value was nil.
    sells_unmodelled = (bool((coverage or {}).get("unmodelled"))
                        and (m_rnpv + s_rnpv) == 0)
    # The price of the deals counted, in the reporting currency at the rate the netting
    # uses, off the equity like the upfront of a deal closed after the balance sheet. A
    # price that cannot be turned into the reporting currency (no rate on file) cannot be
    # taken off, so the sum is the one without the deal.
    pending_view = _pending_view(conn, db_path, priced,
                                 balance.get("currency") if balance else "USD")
    if priced["deals"] and pending_view["price_local"] is None:
        return _sotp(conn, db_path, ticker, company_id, lines, streams, shares, close,
                     reported_revenue, coverage, close_date=close_date, count_pending=False)
    pending_price = pending_view["price_local"] or 0.0
    # The spending before the first launch, and the cost of raising what net cash does
    # not cover (_burn_to_launch): charged nowhere else.
    to_launch = _burn_to_launch(conn, company_id, marketed, pipeline, balance, ke,
                                close_date)
    launch_cost = to_launch["value"] + to_launch["issue_cost"]
    # The dividends paid between the balance sheet and the close have left the company
    # and the price no longer holds them, at the last full year's rate. A 20-F filer
    # valued on its year-end sheet kept a year of them: AstraZeneca about 3 a share.
    dividends, div_year = _dividends(conn, company_id)
    paid_out = ((dividends or 0.0) * _years_between(sheet_date, close_date)
                if dividends else 0.0)
    equity = ((enterprise_today + net_cash + claims_total - owed_today - pending_price
               - launch_cost - paid_out)
              if net_cash is not None and not sells_unmodelled else None)
    # The share awards a loss-maker's own count leaves out (award_overhang), counted by
    # the treasury method at the model's own value. Every figure a share below is read
    # against the divisor that puts the headline there, so the bridge still ends on it.
    shares_filed = shares
    awards = award_overhang(conn, company_id) if (shares and equity) else None
    if awards:
        value = value_per_share(equity, shares_filed, awards)
        base = equity * 1e6 / (shares_filed + (awards.get("units") or 0.0))
        if value:
            shares = equity * 1e6 / value
            awards = {**awards, "shares_added": shares - shares_filed,
                      "exercised": bool(awards.get("options")
                                        and awards.get("strike") is not None
                                        and base > awards["strike"])}
    equity_ps = per_share(equity)
    # The value without the deals agreed: the whole sum again with their assets left out
    # and no price. The whole sum, not the assets' rNPV taken off: the bought products
    # also size the book's future pipeline and its growth charge, so on 2026-12-04
    # Insmed's three assets are 5.21 a Sanofi share at their rNPV and 6.97 of the sum.
    # The target's own cash and debt are not added: the book does not hold its balance
    # sheet, and the price is the equity value the filing states.
    without = None
    if priced["deals"] and equity is not None:
        without = _sotp(conn, db_path, ticker, company_id, lines, streams, shares_filed,
                        close, reported_revenue, coverage, close_date=close_date,
                        count_pending=False).get("equity")
    pending_view["value"] = ((equity + pending_price - without)
                             if without is not None else None)
    dps = per_share(dividends)
    forward = None
    if equity_ps is not None and ke is not None:
        forward = equity_ps * (1.0 + ke) - (dps or 0.0)

    # Revenue by year, split the same way, for the next three years beside the last
    # reported one. Pipeline revenue is shown before and after its probability.
    by_year: dict = {}
    for group, items in (("marketed", marketed), ("pipeline", pipeline)):
        for l in items:
            pos = l.get("pos") if l.get("pos") is not None else 1.0
            for year, value in zip(l.get("years") or [], l.get("revenue_share") or []):
                entry = by_year.setdefault(year, {"marketed": 0.0, "pipeline": 0.0,
                                                  "pipeline_risked": 0.0, "lines": 0.0})
                entry[group] += value
                if group == "pipeline":
                    entry["pipeline_risked"] += value * pos
    for s in streams:
        for year, value in zip(s.get("years") or [], s.get("revenue") or []):
            by_year.setdefault(year, {"marketed": 0.0, "pipeline": 0.0,
                                      "pipeline_risked": 0.0, "lines": 0.0})["lines"] += value
    last = next((r for r in sorted(reported_revenue, key=lambda r: -r["fiscal_year"])
                 if r.get("value") is not None), None)
    first_year = (last["fiscal_year"] + 1) if last else min(by_year, default=None)
    path = []
    if first_year is not None:
        for year in range(first_year, first_year + 3):
            entry = by_year.get(year)
            if not entry:
                continue
            path.append({"year": year, **entry,
                         "total": entry["marketed"] + entry["pipeline"] + entry["lines"],
                         "total_risked": (entry["marketed"] + entry["pipeline_risked"]
                                          + entry["lines"])})
    not_valued = [{"name": u["name"], "revenue": u["revenue"] / 1e6}
                  for u in ((coverage or {}).get("unmodelled") or [])]
    return {
        "marketed": {"n": len(marketed), "rnpv": m_rnpv, "per_share": per_share(m_rnpv)},
        "pipeline": {"n": len(pipeline), "rnpv": p_rnpv, "npv": p_npv,
                     "per_share": per_share(p_rnpv),
                     "per_share_unrisked": per_share(p_npv)},
        "lines": {"n": len(streams), "rnpv": s_rnpv, "per_share": per_share(s_rnpv)},
        "future": {**{k: v for k, v in future.items() if k != "flows"},
                   "per_share": per_share(future.get("value")),
                   "flows": future.get("flows") or []},
        # What the book's own growth costs in plant and working capital, charged once
        # over the book: a cost, so the per-share figure is negative.
        "growth_investment": {**growth, "per_share": per_share(-g_value)},
        # The sum without the future pipeline, so the run-off value stays readable.
        "enterprise_book_only": ev - f_value,
        "enterprise": ev, "enterprise_per_share": per_share(ev),
        # The translation the per-share figures used, so a reader of a Novo figure in
        # dollars can see the krone rate and its day rather than infer them.
        "fx": price_unit_rate(conn, company_id),
        # What the price history says the beta is, beside the one the discount rate
        # actually used. Nothing here changes a valuation.
        "beta": measured_beta(conn, ticker, _stored_beta(conn, counted)),
        "valuation_anchor": anchor, "price_date": close_date,
        "years_to_price": years_to_price, "carry": carry,
        "carry_per_share": per_share(carry),
        # The roll before anything is taken off, which the break-points engine scales.
        "enterprise_rolled": ev + carry,
        # The model's own cash flow between the anchor and the balance sheet, already in
        # net cash, at the price date: off the enterprise value.
        "years_to_balance_sheet": _years_between(anchor, sheet_date),
        "realised_since_anchor": realised,
        "realised_per_share": per_share(-realised) if realised else None,
        # Dividends paid since the balance sheet, off the equity.
        "paid_out_since_balance_sheet": paid_out,
        "paid_out_per_share": per_share(-paid_out) if paid_out else None,
        "enterprise_today": enterprise_today,
        "enterprise_today_per_share": per_share(enterprise_today),
        "net_cash": net_cash, "net_cash_per_share": per_share(net_cash),
        "other_claims": claims, "other_claims_total": claims_total,
        "other_claims_per_share": per_share(claims_total),
        "cash": cash, "cash_per_share": per_share(cash),
        "balance_sheet_as_of": balance["as_of"] if balance else None,
        "debt_basis": balance.get("debt_basis") if balance else None,
        "raised_after_balance_sheet": balance.get("raised_after") if balance else None,
        "raised_after_rows": balance.get("raised_rows") if balance else [],
        "paid_after_balance_sheet": balance.get("paid_after") if balance else None,
        "paid_after_rows": balance.get("paid_rows") if balance else [],
        # Risk-weighted contingent payments still owed on closed deals, in the reporting
        # currency at the price date, and every tranche with how it stands.
        # The assets bought within ACQUIRED_MONTHS, a part of marketed and pipeline above:
        # a bridge draws them as a bar of their own and those two bars less them.
        "acquired": {"n": len(acquired_rows), "months": ACQUIRED_MONTHS,
                     "rnpv": a_marketed + a_pipeline,
                     "per_share": per_share(a_marketed + a_pipeline) if acquired_rows else None,
                     "marketed_per_share": per_share(a_marketed) if acquired_rows else None,
                     "pipeline_per_share": per_share(a_pipeline) if acquired_rows else None,
                     "rows": acquired_rows},
        # Net cash before the price of deals closed after the balance sheet, and that
        # price as a step of its own: the two add to net_cash_per_share.
        "net_cash_filed_per_share": (per_share(net_cash + paid)
                                     if net_cash is not None else None),
        "paid_after_per_share": per_share(-paid) if paid else None,
        # Deals agreed and not completed, counted: their assets in the value (and in the
        # acquired bar), their price a step of its own after net cash, and the value
        # without them beside it. A deal with no price on the ledger is listed in
        # ``left_out`` and not counted.
        "pending": {**pending_view, "deals": priced["deals"],
                    "left_out": [d["target"] for d in pending["deals"]
                                 if d not in priced["deals"]],
                    "value_per_share": per_share(pending_view["value"])
                    if pending_view["value"] is not None else None,
                    "assets_per_share": per_share(pending_view["assets_rnpv"])
                    if priced["deals"] else None,
                    "price_per_share": per_share(pending_view["price_local"])
                    if pending_view["price_local"] is not None else None},
        "pending_price_per_share": per_share(-pending_price) if pending_price else None,
        # The cash spent before the first launch and the cost of raising the shortfall,
        # each a step of its own after net cash; the basis says what was charged and why.
        "burn_to_launch": to_launch["value"] or None,
        "burn_to_launch_per_share": (per_share(-to_launch["value"])
                                     if to_launch["value"] else None),
        "issue_cost": to_launch["issue_cost"] or None,
        "issue_cost_per_share": (per_share(-to_launch["issue_cost"])
                                 if to_launch["issue_cost"] else None),
        "burn_to_launch_basis": to_launch,
        "without_pending_per_share": per_share(without) if without is not None else None,
        "owed_on_deals": owed_today or None,
        "owed_on_deals_per_share": per_share(-owed_today) if owed_today else None,
        "owed_rows": owed["rows"],
        "equity": equity, "equity_per_share": equity_ps,
        "cost_of_equity": ke, "cost_of_equity_basis": ke_basis,
        "dividends": dividends, "dividends_year": div_year, "dps": dps,
        # The divisor every figure a share is read against: the filed count, and the
        # awards it leaves out where a loss kept them out of it (award_overhang).
        "diluted_shares": shares, "diluted_shares_filed": shares_filed,
        "award_overhang": awards,
        "forward_12m": forward, "close": close,
        "upside": (forward / close - 1.0) if (forward is not None and close) else None,
        "upside_today": (equity_ps / close - 1.0)
        if (equity_ps is not None and close) else None,
        "revenue_path": path,
        "last_reported": ({"fiscal_year": last["fiscal_year"], "value": last["value"]}
                          if last else None),
        # The modelled book's own revenue in the reported year, the like-for-like base
        # for a growth rate. Dividing the modelled forecast by the whole company's total
        # showed Sanofi falling 21.5% when the book it models grows 15%.
        "last_modelled": ((((coverage or {}).get("modelled_revenue") or 0.0)
                           + ((coverage or {}).get("stream_revenue") or 0.0)) / 1e6
                          if (coverage or {}).get("fiscal_year") else None),
        "not_valued": not_valued,
        "missing": [what for what, ok in (
            ("net cash: no balance sheet on file" if cash is None else
             "net cash: no debt line filed near the balance sheet, so the sum stops "
             "at enterprise value", net_cash is not None),
            ("diluted shares: no share count on file", bool(shares)),
            ("cost of equity: no CAPM components on file", ke is not None),
            ("dividend: no recent dividends-paid line on file, so nothing is taken off "
             "the roll-forward", dividends is not None),
            ("marketed products: none of what the company reports selling is modelled, "
             "so the sum stops at enterprise value rather than reporting an equity "
             "value its own business is missing from", not sells_unmodelled),
            (f"future pipeline: {future.get('reason')}", future.get("value") is not None),
            ("share price: none on file", bool(close))) if not ok],
    }


@_shared_company_read
def company_verdict(db_path, ticker: str):
    """Every modelled asset in one name, per share, against what the share costs.

    An analyst covers a company, not a compound, so this is where the per-asset calls add
    up. It reports three things together and refuses to report the first without the
    other two: what the modelled pipeline is worth per share, what fraction of today's
    price that explains, and how much of the business it actually covers.

    The last one is the guard. A model over one product of six will always look small
    against a market capitalisation, and reading that as "the market is wrong" rather
    than "the model is thin" is the easiest mistake this page could invite.
    """
    rollup = company_rollup(db_path, ticker)
    if rollup is None:
        return None
    conn = db.get_connection(db_path)
    try:
        company = _company(conn, ticker)
        shares = _diluted_shares(conn, company["id"])
        close, close_date = _last_close(conn, company["id"])
        modelled_ids = [line["asset_id"] for line in rollup["lines"]]
        coverage = _revenue_coverage(conn, company["id"],
                                     [l["asset_id"] for l in rollup["lines"]
                                      if l.get("counted", True)],
                                     streams=rollup.get("streams"))
        franchises = _franchises(conn, modelled_ids)
        catalyst = None
        for asset_id in modelled_ids:
            found = _next_catalyst(conn, asset_id)
            if found and (catalyst is None
                          or found["expected_date"] < catalyst["expected_date"]):
                catalyst = found
    finally:
        conn.close()

    per_share = rollup.get("rnpv_per_share")
    lines = []
    for line in rollup["lines"]:
        gate = line.get("gate") or {}
        lines.append({**line,
                      "per_share": (line["rnpv_share"] * 1e6 / shares)
                      if shares else None,
                      # What the next gate leaves the line worth if it passes and if it
                      # fails, per share; None for a marketed or uncounted line.
                      "per_share_success": gate.get("per_share_success"),
                      "per_share_failure": gate.get("per_share_failure")})
    lines.sort(key=lambda r: -(r["rnpv_share"] or 0))
    streams = [{**s, "per_share": (s["rnpv"] * 1e6 / shares) if shares else None}
               for s in rollup.get("streams") or []]
    conn = db.get_connection(db_path)
    try:
        sotp = _sotp(conn, db_path, rollup["ticker"], company["id"], lines, streams,
                     shares, close, rollup["reported_revenue"], coverage,
                     close_date=close_date)
        # A product the company bought in the last two years, on sale and refused by the
        # engine, is the one gap that is not neutral: the price paid has left net cash and
        # nothing it bought is in the value. Vertex paid $9.0bn net for Crinetics on
        # 2026-09-01 and Palsonify, refused for want of a published peak, counted nil, so
        # Vertex read low by whatever Palsonify is worth (audit W6-08). Named, not filled.
        refused = rollup.get("refused") or []
        bought = _acquired(conn, company["id"], rollup["ticker"],
                           [{"asset_id": r.get("asset_id")} for r in refused], close_date)
        unvalued = [{"asset_id": r["asset_id"], "name": r.get("name"),
                     **bought[r["asset_id"]], "missing": r.get("missing") or []}
                    for r in refused
                    if r.get("asset_id") in bought and _is_marketed(db_path, r["asset_id"])]
        if unvalued and isinstance(sotp, dict):
            sotp["bought_not_valued"] = unvalued
            sotp.setdefault("missing", []).extend(
                f"{u['name']}: bought with {u['target']} (closed {u['closed']}) and on "
                f"sale, but not valued ({'; '.join(u['missing']) or 'refused'}). The price "
                "paid is out of net cash and the product is not in the value, so the value "
                "is low by what it is worth" for u in unvalued)
    finally:
        conn.close()
    return {
        "ok": True, "ticker": rollup["ticker"], "name": company["name"],
        "sotp": sotp,
        "modelled": lines, "refused": rollup.get("refused") or [],
        "rnpv_total": rollup["rnpv_total"], "per_share": per_share,
        # The divisor the headline is read against, the awards a loss kept out of the
        # filed count included (award_overhang); the filed count beside it.
        "diluted_shares": ((sotp or {}).get("diluted_shares") or shares),
        "diluted_shares_filed": shares,
        "close": close, "close_date": close_date,
        "pct_of_price": (per_share / close) if (per_share and close) else None,
        "market_cap": (shares * close) if (shares and close) else None,
        "coverage": coverage, "next_catalyst": catalyst, "franchises": franchises,
        "streams": streams, "stream_refused": rollup.get("stream_refused") or [],
        "placeholders": rollup.get("placeholders") or [],
        "shared_lines": rollup.get("shared_lines") or [],
        "combined": rollup["combined"], "reported_revenue": rollup["reported_revenue"],
        # An agreed cash bid for the company itself (pending_takeovers.py): the price is
        # the bid less the chance it fails, so pct_of_price is no longer a read on the
        # drugs. None where no bid is on file.
        "takeover_bid": _takeover_bid(rollup["ticker"], close, company["name"]),
    }


def _takeover_bid(ticker: str, close, name: str | None):
    import pending_acquisitions
    import pending_takeovers
    try:
        return pending_takeovers.bid(ticker, close, pending_acquisitions.short_name(name))
    except Exception:
        return None
