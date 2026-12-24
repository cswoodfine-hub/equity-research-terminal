"""Plan step 6: the lenses (A8, A9, A10, B5), each logged as a forecaster of its own.

Registered in research/edge/PREREGISTRATION.md ("Step 6") before this was run. For every
company the book values: the book's equity a share, and beside it L1 (erosion at the
measured curve), L2 (discount rates capped at an industry beta of 0.9), L3 (the cash
floor) and L4 (the positioning flag). Appends one dated row a company to
research/edge/lenses_ledger.ndjson and, where it is not on file yet, the registered run's
summary research/edge/lenses_2026-12-07.json (ledger_io.write_once). Nothing is written to
the book.

    backend/.venv/bin/python research/edge/lenses.py
"""

from __future__ import annotations

import datetime as dt
import json
import math
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import breakpoints as B  # noqa: E402
import db  # noqa: E402
import fair_value  # noqa: E402
import forecast  # noqa: E402
import forecast_view as V  # noqa: E402
import insiders  # noqa: E402
import positioning  # noqa: E402
import runway  # noqa: E402
sys.path.insert(1, str(HERE))    # after backend/, so a backend name is never shadowed
import ledger_io  # noqa: E402

LEDGER = HERE / "lenses_ledger.ndjson"
OUT = HERE / "lenses_2026-12-07.json"
BETA = 0.9
MODALITIES = ("small molecule", "biologic")
INSIDER_DAYS = 90
SHORT_TOP = 0.8               # the top fifth of days to cover


def erosion_trial(part, inputs):
    """L1: the measured default row for the asset's modality, over any stated value."""
    if inputs.get("modality") not in MODALITIES:
        return None
    row, _chosen = forecast.erosion_default(inputs)
    if not row or row.get("year1_pct") is None:
        return None
    scalars = dict(inputs.get("scalars") or {})
    want = {"erosion_year1_pct": row.get("year1_pct"), "erosion_decay_pct": row.get("decay_pct"),
            "erosion_late_decay_pct": row.get("late_decay_pct"),
            "erosion_late_from_year": row.get("late_from_year")}
    stated = {k: scalars.get(k) for k in want}
    if all(stated[k] is None for k in want):
        return None                    # the engine already takes the default row
    if all(stated[k] == want[k] for k in want if want[k] is not None):
        return None
    for k, v in want.items():
        if v is None:
            scalars.pop(k, None)
        else:
            scalars[k] = v
    return {**inputs, "scalars": scalars}


def _capped(scalars: dict, current: float | None) -> float | None:
    rf, erp = scalars.get("risk_free"), scalars.get("erp")
    if current is None or rf is None or erp is None:
        return None
    w = scalars.get("debt_weight") or 0.0
    kd, tax = scalars.get("cost_of_debt") or 0.0, scalars.get("tax_rate") or 0.0
    cap = (1 - w) * (rf + BETA * erp) + w * kd * (1 - tax)
    return min(current, cap)


def wacc_trials(company_scalars: dict):
    """L2: each product's and line's rate, the lower of its own and the beta-0.9 rate."""
    def asset_trial(part, inputs):
        new = _capped(inputs.get("scalars") or {}, part.get("wacc"))
        if new is None or new >= (part.get("wacc") or 0) - 1e-9:
            return None
        return V.apply_lever(inputs, "wacc", new)

    def line_trial(part, scalars):
        merged = {**company_scalars, **scalars}
        new = _capped(merged, part.get("wacc"))
        if new is None or new >= (part.get("wacc") or 0) - 1e-9:
            return None
        return {**scalars, "wacc": new}
    return asset_trial, line_trial


def cash_floor(b, rw: dict | None) -> dict:
    """L3: net cash less a year's trailing burn, a share, for a clinical-stage filer in
    dollars; None elsewhere."""
    sotp = b.sotp or {}
    if not rw or rw.get("stage") != "clinical":
        return {"floor": None, "why": "not clinical stage"}
    if (sotp.get("fx") or {}).get("currency") not in (None, "USD"):
        return {"floor": None, "why": "not a dollar filer"}
    burn = rw.get("burn_annual")
    burn_mm = max(0.0, -burn / 1e6) if burn is not None else None
    if burn_mm is None or sotp.get("net_cash") is None:
        return {"floor": None, "why": "no burn or net cash on file"}
    floor_mm = max(0.0, sotp["net_cash"] - burn_mm)
    # A share the way the headline is read (forecast_view.value_per_share: the filed count,
    # and the awards a loss leaves out at the floor's own value). The floor used to borrow
    # the headline's divisor as equity a share over equity, which has no answer where the
    # equity is nil or below. After the cost rebuild of 2026-12-23 (R2 to R4) 15 companies
    # stand there on the 2026-12-24 book, 10 of them clinical-stage dollar filers: the
    # names the floor is for, which had none.
    per_share = V.value_per_share(floor_mm, b.shares_filed, b.awards)
    return {"floor": per_share, "floor_mm": floor_mm, "burn_mm": burn_mm, "why": None}


def officer_bought(ticker: str) -> bool | None:
    try:
        r = insiders.for_company(None, ticker, days=INSIDER_DAYS)
    except Exception:                                            # noqa: BLE001
        return None
    rows = r.get("transactions") or []
    return any(t.get("code") == "P" and "officer" in (t.get("role") or "").lower()
               for t in rows)


def main() -> dict:
    run = dt.date.today().isoformat()
    conn = db.get_connection()
    tickers = [r[0] for r in conn.execute("SELECT ticker FROM companies ORDER BY ticker")]
    conn.close()
    runways = {}
    for r in runway.build(None, stage_filter=None):
        runways[r.get("ticker")] = r
    rows, refused = [], []
    for t in tickers:
        try:
            b = B.Book(None, t)
        except Exception as exc:                                  # noqa: BLE001
            refused.append({"ticker": t, "reason": f"error: {exc}"})
            continue
        if b.verdict is None or not b.ok:
            refused.append({"ticker": t, "reason": getattr(b, "reason", None)})
            continue
        company_scalars = {}
        for inputs in (b.inputs_by_asset or {}).values():
            company_scalars = inputs.get("scalars") or {}
            if company_scalars.get("risk_free") is not None:
                break
        # The recompute path can differ from the stated value (Sanofi: the pending
        # Insmed price is not carried), so each lens is read against a no-change rerun.
        base = b.equity_with(lambda part, inputs: None, lambda part, scalars: None)
        l1 = b.equity_with(erosion_trial, lambda part, scalars: None)
        l2 = b.equity_with(*wacc_trials(company_scalars))
        floor = cash_floor(b, runways.get(t))
        l3 = max(b.equity, floor["floor"]) if floor["floor"] is not None else None
        try:
            short = positioning._short(t)
        except Exception:                                         # noqa: BLE001
            short = {}
        dtc = ((short or {}).get("latest") or {}).get("days_to_cover")
        # L5, the sourced corrections (PREREGISTRATION.md, "L5"): fair_value's lens.
        try:
            l5 = fair_value.sourced_corrections(b) or {}
        except Exception:                                         # noqa: BLE001
            l5 = {}
        rows.append({"run": run, "ticker": t, "close": b.close, "book": b.equity,
                     "recompute_base": base,
                     "l1_erosion": None if (l1 is None or math.isnan(l1)) else l1,
                     "l2_beta_cap": None if (l2 is None or math.isnan(l2)) else l2,
                     "l3_cash_floor": l3, "cash_floor_share": floor["floor"],
                     "cash_floor_why": floor["why"], "officer_bought_90d": officer_bought(t),
                     "days_to_cover": dtc,
                     "l5_low": l5.get("low"), "l5_mid": l5.get("mid"),
                     "l5_high": l5.get("high")})
    dtcs = sorted(r["days_to_cover"] for r in rows if r["days_to_cover"] is not None)
    cut = dtcs[int(SHORT_TOP * (len(dtcs) - 1))] if dtcs else None
    for r in rows:
        heavy = (r["days_to_cover"] is not None and cut is not None
                 and r["days_to_cover"] >= cut)
        r["short_top_fifth"] = heavy
        r["l4_flag"] = (1 if r["officer_bought_90d"] else 0) - (1 if heavy else 0)
    done = set()
    if LEDGER.exists():
        for line in LEDGER.read_text().splitlines():
            if line.strip():
                o = json.loads(line)
                done.add((o["run"], o["ticker"]))
    with open(LEDGER, "a") as fh:
        for r in rows:
            if (r["run"], r["ticker"]) not in done:
                fh.write(json.dumps(r, default=float) + "\n")

    def moved(key):
        ref = "book" if key == "l3_cash_floor" else "recompute_base"
        ch = [(r[key] / r[ref] - 1) for r in rows
              if r.get(key) is not None and r[ref] and abs(r[key] - r[ref]) > 1e-6]
        return {"companies_moved": len(ch),
                "median_change": statistics.median(ch) if ch else None,
                "min": min(ch) if ch else None, "max": max(ch) if ch else None}
    out = {"registered": "research/edge/PREREGISTRATION.md, Step 6", "run": run,
           "valued": len(rows), "refused": len(refused), "short_cut_days": cut,
           "L1_erosion": moved("l1_erosion"), "L2_beta_cap": moved("l2_beta_cap"),
           "L3_cash_floor": moved("l3_cash_floor"),
           "recompute_differs": [r["ticker"] for r in rows
                                 if abs(r["recompute_base"] - r["book"]) > 1e-6 * max(1, abs(r["book"]))],
           "L4_flag": {"plus": sum(r["l4_flag"] > 0 for r in rows),
                       "minus": sum(r["l4_flag"] < 0 for r in rows),
                       "officer_buyers": [r["ticker"] for r in rows if r["officer_bought_90d"]],
                       "short_top_fifth": [r["ticker"] for r in rows if r["short_top_fifth"]]},
           "rows": rows, "refused_rows": refused}
    ledger_io.write_once(OUT, json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    res = main()
    print(json.dumps({k: v for k, v in res.items() if k not in ("rows", "refused_rows")},
                     indent=1, default=float))
