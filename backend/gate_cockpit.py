"""The gate cockpit: one priced gate, the odds the price pays for, and what moves them.

``gate_odds`` turns a gate's three recorded legs and the price round: not "what is the
company worth" but "what probability of passing does the price pay for". That figure is
also the breakeven odds, the odds at which the book's value equals the price, because
both come from one identity::

    price = rest + failure + p * (success - failure)

so the page shows one number under both names rather than two that always agree.

What the cockpit adds is the question a bid simulator asks: which of the book's inputs
would have to be wrong for the gap to close. The legs are the asset's unrisked NPV times
a probability less the development it still has to spend (``forecast.leg_value``), so the
commercial part of each leg moves in proportion to that NPV while the development and the
odds at each leg stay where the book holds them. Each lever re-runs the forecast engine on
the asset's own assumptions (``forecast.build``), takes the ratio of the varied NPV to the
base one, and moves the legs' commercial share by it (``_commercial``: today's, exact for
today's value and close for the legs either side, since the development a programme has
left is a small part of most legs). The rest of the company is held: a discount rate
moved here is moved for this asset alone, and the page says so.

Indicative, like the slider it is built on. It saves nothing, records nothing and feeds
no value; whether the book's odds beat the market's is what ``call_log.score`` measures,
and until ``odds_calibration`` shows the odds calibrated every payload here carries its
line: a gap is a question about the book's inputs, not an edge.
"""

from __future__ import annotations

import copy
import datetime as dt

import assumptions as assumptions_module
import db
import forecast
import gate_odds

# Each lever, its label, how a setting is written and the two ends the tornado draws.
# Multiples scale the input; the launch moves by whole years; the discount rate by points.
LEVERS = {
    "peak": {"label": "Peak sales", "kind": "multiple", "low": 0.8, "high": 1.2},
    "price": {"label": "Net price", "kind": "multiple", "low": 0.8, "high": 1.2},
    "launch": {"label": "Launch year", "kind": "years", "low": 1, "high": -1},
    "wacc": {"label": "Discount rate", "kind": "points", "low": 0.01, "high": -0.01},
}
# The bounds a setting is held to, so a typed value cannot ask the engine for nonsense.
BOUNDS = {"peak": (0.1, 10.0), "price": (0.1, 10.0), "launch": (-5, 10),
          "wacc": (0.01, 0.30)}


class CockpitError(ValueError):
    """A setting outside what the cockpit will run."""


def gates(db_path=None, today=None) -> dict:
    """Every gate that carries a fifth of its company, soonest first."""
    got = gate_odds.build(db_path, today=today)
    rows = sorted(got["rows"], key=lambda r: (r.get("due_passed"),
                                              str(r.get("expected_date") or "9999")))
    for r in rows:
        r["breakeven"] = r["p_mkt"]
    # The same events ordered by what the options market prices, so a gate the book
    # sizes under a fifth of its company is still on the page (gate_calibration.market).
    import gate_calibration
    conn = db.get_connection(db_path)
    try:
        market = gate_calibration.market(conn, today=today)
    finally:
        conn.close()
    return {"as_of": got["as_of"], "min_share": got["min_share"], "rows": rows,
            "regimes": got["regimes"], "reason": got["reason"], "market": market,
            # Until the odds are shown calibrated, a gap is the model's arithmetic.
            "calibration": got.get("calibration")}


def _shift_years(series: dict, years: int) -> dict:
    return {int(y) + years: v for y, v in series.items()}


def vary(inputs: dict, mode: str | None, settings: dict) -> tuple[dict, dict]:
    """(the inputs with each setting applied, {lever: why it moved nothing}).

    ``settings``: {peak: multiple, price: multiple, launch: years later (+) or earlier,
    wacc: the rate itself}. A lever the build does not read is named, never applied
    silently, which is how ``forecast_view.whatif`` treats the same levers."""
    out = copy.deepcopy(inputs)
    scalars = out.setdefault("scalars", {})
    ignored: dict = {}
    peak = settings.get("peak")
    if peak is not None and peak != 1.0:
        if mode == "launch" and scalars.get("peak_revenue_musd") is not None:
            scalars["peak_revenue_musd"] *= peak
        elif mode in ("chronic", "one_time"):
            for ind in out.get("indications") or []:
                series = (ind.get("series") or {}).get("new_patients")
                if series:
                    for year in series:
                        series[year] = series[year] * peak
                if (ind.get("scalars") or {}).get("penetration_peak_pct") is not None:
                    ind["scalars"]["penetration_peak_pct"] *= peak
        else:
            ignored["peak"] = (f"a {mode or 'unbuilt'} model is anchored on reported "
                               "revenue and has no peak to scale")
    price = settings.get("price")
    if price is not None and price != 1.0:
        base_price = forecast.net_price(scalars)
        if mode in ("chronic", "one_time") and base_price is not None:
            scalars["net_price_per_patient"] = base_price * price
        else:
            ignored["price"] = f"a {mode or 'unbuilt'} model reads no net price per patient"
    launch = settings.get("launch")
    if launch:
        start = scalars.get("forecast_start_year")
        if inputs.get("is_marketed"):
            ignored["launch"] = "the product is already on sale"
        elif not start:
            ignored["launch"] = "the model names no launch year"
        else:
            scalars["forecast_start_year"] = int(start) + int(launch)
            for ind in out.get("indications") or []:
                ind["series"] = {name: _shift_years(series, int(launch))
                                 for name, series in (ind.get("series") or {}).items()}
    rate = settings.get("wacc")
    if rate is not None:
        scalars["wacc"] = rate
    return out, ignored


def _npv(inputs: dict) -> float:
    return forecast.build(inputs)["npv"]


def _commercial(ratio: float, base: dict) -> float:
    """The factor the legs move by when the asset's NPV moves by ``ratio``: only the
    commercial share of the value moves, NPV times the probability over the rNPV, which
    is one where the asset carries no development (dev_costs, 2026-12-23)."""
    rnpv = base.get("rnpv")
    if not base.get("development") or not rnpv or rnpv <= 0 or ratio is None:
        return ratio
    share = base["npv"] * (base.get("pos") or 0.0) / rnpv
    return 1.0 + (ratio - 1.0) * share


def breakeven(price, rest, failure, success, ratio: float = 1.0):
    """The odds at which the book's value equals the price, with the legs moved by
    ``ratio``. None where the legs cannot be read."""
    if None in (price, rest, failure, success) or ratio is None or ratio <= 0:
        return None
    span = (success - failure) * ratio
    if span <= 0:
        return None
    return (price - rest - failure * ratio) / span


def _settings(raw: dict, base_launch, base_wacc) -> dict:
    """Typed settings to the engine's: the launch as a shift, the rate as a rate."""
    out = {}
    for key in ("peak", "price"):
        if raw.get(key) is not None:
            value = float(raw[key])
            lo, hi = BOUNDS[key]
            if not lo <= value <= hi:
                raise CockpitError(f"{key} must be between {lo} and {hi} times the book's")
            out[key] = value
    if raw.get("launch") is not None and base_launch:
        shift = int(raw["launch"]) - int(base_launch)
        lo, hi = BOUNDS["launch"]
        if not lo <= shift <= hi:
            raise CockpitError(f"the launch can move from {lo} to {hi} years")
        out["launch"] = shift
    if raw.get("wacc") is not None:
        value = float(raw["wacc"])
        lo, hi = BOUNDS["wacc"]
        if not lo <= value <= hi:
            raise CockpitError(f"the discount rate must be between {lo:.0%} and {hi:.0%}")
        out["wacc"] = value
    elif base_wacc is not None:
        out["wacc"] = base_wacc
    return out


def cockpit(db_path, ticker: str, asset_id: int, settings: dict | None = None,
            today=None) -> dict | None:
    """One gate in the cockpit. None where no gate on that asset carries its company."""
    ticker = (ticker or "").upper()
    listed = gates(db_path, today=today)
    gate = next((r for r in listed["rows"]
                 if r["ticker"] == ticker and r.get("asset_id") == asset_id), None)
    if gate is None:
        return None
    price, rest = gate["price"], gate["rest"]
    span = gate["span"]
    now = gate["fair_value"] - rest
    failure = now - gate["p_book"] * span
    success = failure + span
    legs = {"price": price, "rest": rest, "failure": failure, "now": now,
            "success": success, "fair_value": gate["fair_value"]}

    out = {"gate": gate, "legs": legs, "as_of": gate["as_of"],
           "breakeven": gate["p_mkt"], "p_book": gate["p_book"],
           "regime": gate["regime"], "needs": _needs(price, rest, failure, success),
           "levers": [], "tornado": [], "settings": {}, "inputs": {},
           "reason": None,
           "held": "the rest of the company and the odds at each leg are held",
           "calibration": listed.get("calibration")}

    conn = db.get_connection(db_path)
    try:
        inputs = assumptions_module.load(conn, asset_id, "base")
    finally:
        conn.close()
    try:
        base = forecast.build(inputs)
    except forecast.ForecastError as err:
        out["reason"] = ("the asset's model does not build, so nothing can be moved: "
                         + ", ".join(err.missing))
        return out
    mode = base.get("mode")
    scalars = inputs.get("scalars") or {}
    base_launch = scalars.get("forecast_start_year")
    base_wacc = base.get("wacc")
    out["inputs"] = {"mode": mode, "launch": base_launch, "wacc": base_wacc,
                     "net_price": forecast.net_price(scalars),
                     "peak_revenue_musd": scalars.get("peak_revenue_musd"),
                     "npv": base["npv"]}
    if not base["npv"] or base["npv"] <= 0:
        out["reason"] = "the asset's unrisked value is not positive, so it has no legs to move"
        return out

    chosen = _settings(settings or {}, base_launch, base_wacc)
    varied, ignored = vary(inputs, mode, chosen)
    try:
        ratio = _commercial(_npv(varied) / base["npv"], base)
    except forecast.ForecastError as err:
        raise CockpitError("those settings stop the model: " + ", ".join(err.missing))
    moved = {k: v for k, v in chosen.items()
             if not (k == "wacc" and base_wacc is not None and abs(v - base_wacc) < 1e-12)}
    out["settings"] = {"peak": chosen.get("peak", 1.0), "price": chosen.get("price", 1.0),
                       "launch": (int(base_launch) + chosen.get("launch", 0))
                       if base_launch else None,
                       "wacc": chosen.get("wacc")}
    out["moved"] = bool(moved)
    out["ratio"] = ratio
    out["breakeven_set"] = breakeven(price, rest, failure, success, ratio)
    out["needs_set"] = _needs(price, rest, failure * ratio, success * ratio)
    out["ignored"] = ignored

    rows = []
    for key, lever in LEVERS.items():
        ends = {}
        why = None
        for side in ("low", "high"):
            step = lever[side]
            trial = dict(chosen)
            if lever["kind"] == "multiple":
                trial[key] = chosen.get(key, 1.0) * step
            elif lever["kind"] == "years":
                trial[key] = chosen.get(key, 0) + step
            else:
                if chosen.get("wacc") is None:
                    why = "the model states no discount rate to move"
                    break
                trial[key] = chosen["wacc"] + step
            moved_inputs, skipped = vary(inputs, mode, trial)
            if key in skipped:
                why = skipped[key]
                break
            try:
                r = _commercial(_npv(moved_inputs) / base["npv"], base)
            except forecast.ForecastError:
                why = "the model does not build at that setting"
                break
            ends[side] = breakeven(price, rest, failure, success, r)
        rows.append({"key": key, "label": label(key, mode), "kind": lever["kind"],
                     "low_step": lever["low"], "high_step": lever["high"],
                     "low": ends.get("low"), "high": ends.get("high"), "why": why})
    # Widest first, the way a tornado reads; a lever the model does not read goes last.
    rows.sort(key=lambda r: (r["why"] is not None,
                             -abs((r["high"] or 0) - (r["low"] or 0))))
    out["tornado"] = rows
    out["levers"] = [{"key": k, "label": label(k, mode), "kind": v["kind"],
                      "bounds": BOUNDS[k]} for k, v in LEVERS.items()]
    return out


def label(key: str, mode: str | None) -> str:
    """A lever's name for the model it moves. A launch model's size is its published
    peak; a patient-built model's is the share of patients it reaches, which moves
    revenue less than in proportion where the uptake curve has not reached its peak
    inside the window, so it is not called peak sales there."""
    if key == "peak" and mode in ("chronic", "one_time"):
        return "Peak share of patients"
    return LEVERS[key]["label"]


def _needs(price, rest, failure, success) -> dict:
    """What the price needs, in the regime it is in. Odds inside nought and one need
    nothing more; outside them, the payoff the price needs is the figure."""
    p = breakeven(price, rest, failure, success)
    if p is None:
        return {"kind": None}
    if p > 1.0:
        # price = rest + success * m: the value the asset must be worth if it passes.
        return {"kind": "above success",
                "multiple": (price - rest) / success if success > 0 else None,
                "gap": price - rest - success}
    if p < 0.0:
        return {"kind": "below failure", "gap": price - rest - failure}
    return {"kind": "odds"}
