"""The launch productivity test, as registered in
docs/research/2026-12-10-launch-productivity-test.md (Part 1, R2 and R3).

Run on a copy of a book, never the live one:

    python3 research/launch_productivity/study.py --db /path/to/copy.db --out results.json

Every rate is read through backend/future_pipeline.py itself: the 2019 anchor through
``pooled(year=2019)``, the realised cohorts from the 2025 anchor's launch list and R&D by
year, so the exclusions (acquired, partner funded, switch forms) are the module's own.
Nothing here writes to the book.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

import approval_dates  # noqa: E402
import assumptions  # noqa: E402
import db  # noqa: E402
import future_pipeline as FP  # noqa: E402
import fx  # noqa: E402

THEN, NOW = 2019, 2025
LIFE = 12                      # the earning life the simulation grants a cohort
FLOOR = 0.02                   # predicted and realised rates floored here before logs
K_GRID = (1, 2, 3, 5, 8, 12, 20, 30, 50, 80, 130, 200, math.inf)
DRAWS = 2000
SEED = 20261210


# ---------------------------------------------------------------- the ramp correction

def _curve():
    ramp = assumptions.launch_ramp()
    return ramp["curve"], ramp["years_to_peak"]


def share_of_peak(x: float, curve) -> float:
    """The ramp at a share of the climb, interpolated, held at its last point past it."""
    if x <= curve[0][0]:
        return curve[0][1]
    for (x0, y0), (x1, y1) in zip(curve, curve[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return curve[-1][1]


def life_level(revenue: float, age: int, curve, years: int) -> float:
    """A launch's FY revenue converted to its average level over the earning life:
    revenue / curve(age / years) x mean over ages 0..LIFE-1 of min(curve(age / years), 1)."""
    mean = sum(min(share_of_peak(a / years, curve), 1.0) for a in range(LIFE)) / LIFE
    return revenue / share_of_peak(age / years, curve) * mean


# ---------------------------------------------------------------- reading the book

def _instant(conn, company_id, metric, period_end):
    row = conn.execute(
        """SELECT value FROM financials WHERE company_id = ? AND metric = ?
            AND period_type = 'instant' AND period_end = ? AND value IS NOT NULL
            ORDER BY id DESC LIMIT 1""", (company_id, metric, period_end)).fetchone()
    return row[0] if row else None


def _fy(conn, company_id, metric, year):
    row = conn.execute(
        """SELECT value, period_end FROM financials WHERE company_id = ? AND metric = ?
            AND period_type = 'FY' AND fiscal_year = ? AND value IS NOT NULL
            ORDER BY period_end DESC LIMIT 1""", (company_id, metric, year)).fetchone()
    return (row[0], row[1]) if row else (None, None)


def factors(conn, company_id) -> dict:
    """F1 to F3 at FY2019, each a ratio of the filer's own figures in one currency."""
    revenue, end = _fy(conn, company_id, "Revenues", THEN)
    rd, _ = _fy(conn, company_id, "ResearchAndDevelopmentExpense", THEN)
    cfo, _ = _fy(conn, company_id, "CashFlowOperating", THEN)
    capex, _ = _fy(conn, company_id, "CapitalExpenditure", THEN)
    debt = _instant(conn, company_id, "TotalDebt", end) if end else None
    cash = _instant(conn, company_id, "CashAndEquivalents", end) if end else None
    return {
        "F1": rd / revenue if rd is not None and revenue else None,
        "F2": (cfo - abs(capex)) / revenue if None not in (cfo, capex) and revenue else None,
        "F3": (debt - cash) / cfo if None not in (debt, cash) and cfo else None,
    }


def realised(now: dict, curve, years, first: int, last: int, rd_first: int,
             rd_last: int) -> dict:
    """Ramp-corrected FY2025 revenue of the launches approved first..last, over R&D
    rd_first..rd_last, from the 2025 anchor's read."""
    level, launches = 0.0, []
    for launch in now["launch_detail"]:
        year = int(launch["approved"][:4])
        if first <= year <= last:
            lv = life_level(launch["revenue"], NOW - year, curve, years)
            level += lv
            launches.append({**launch, "level": lv})
    by_year = now["rd_by_year"]
    missing = [y for y in range(rd_first, rd_last + 1) if not by_year.get(y)]
    rd = sum(by_year.get(y, 0.0) for y in range(rd_first, rd_last + 1))
    return {"level": level, "rd": rd, "rate": level / rd if rd else None,
            "rd_years_missing": missing, "launches": launches}


# ---------------------------------------------------------------- the estimators

def err(pred: float, real: float) -> float:
    return abs(math.log(max(pred, FLOOR)) - math.log(max(real, FLOOR)))


def loo_k(panel, pool) -> list:
    """E3: for each held-out filer, the k from the grid that best predicts the others."""
    out = []
    for i, held in enumerate(panel):
        rest = [f for j, f in enumerate(panel) if j != i]

        def loss(k):
            return sum(err(FP.blend(f["own"], f["n"], pool, None if math.isinf(k) else k)[0],
                           f["real"]) for f in rest) / len(rest)
        best = min(K_GRID, key=loss)
        pred = FP.blend(held["own"], held["n"], pool, None if math.isinf(best) else best)[0]
        out.append({"ticker": held["ticker"], "k": best, "pred": pred})
    return out


def loo_factor(panel, name) -> list | None:
    """F: E2 x exp(c x z), c fitted without intercept on the other filers."""
    values = [f[name] for f in panel]
    if any(v is None for v in values):
        return None
    mean = sum(values) / len(values)
    sd = math.sqrt(sum((v - mean) ** 2 for v in values) / (len(values) - 1))
    if not sd:
        return None
    zs = [(v - mean) / sd for v in values]
    ys = [math.log(max(f["real"], FLOOR)) - math.log(max(f["e2"], FLOOR)) for f in panel]
    out = []
    for i, f in enumerate(panel):
        num = sum(zs[j] * ys[j] for j in range(len(panel)) if j != i)
        den = sum(zs[j] ** 2 for j in range(len(panel)) if j != i)
        c = num / den if den else 0.0
        out.append({"ticker": f["ticker"], "c": c, "z": zs[i],
                    "pred": f["e2"] * math.exp(c * zs[i])})
    return out


def bootstrap_gain(base_errs, cand_errs, rng) -> tuple:
    """95% interval of mean(base error) - mean(candidate error), resampling filers."""
    n = len(base_errs)
    gains = []
    for _ in range(DRAWS):
        idx = [rng.randrange(n) for _ in range(n)]
        gains.append(sum(base_errs[i] - cand_errs[i] for i in idx) / n)
    gains.sort()
    return gains[int(0.025 * DRAWS)], gains[int(0.975 * DRAWS) - 1]


def decline(rows, rng) -> dict:
    """R3: d = 1 - (late / early) ^ (1/6), pooled, with a bootstrap over filers."""
    def d_of(sample):
        e_lv = sum(r["early"]["level"] for r in sample)
        e_rd = sum(r["early"]["rd"] for r in sample)
        l_lv = sum(r["late"]["level"] for r in sample)
        l_rd = sum(r["late"]["rd"] for r in sample)
        if not (e_lv and e_rd and l_rd):
            return None, None, None
        early, late = e_lv / e_rd, l_lv / l_rd
        return early, late, (1 - (late / early) ** (1 / 6) if late > 0 else 1.0)
    early, late, d = d_of(rows)
    draws = []
    for _ in range(DRAWS):
        got = d_of([rows[rng.randrange(len(rows))] for _ in rows])[2]
        if got is not None:
            draws.append(got)
    draws.sort()
    lo, hi = draws[int(0.025 * len(draws))], draws[int(0.975 * len(draws)) - 1]
    return {"early": early, "late": late, "d": d, "interval": [lo, hi],
            "filers": [r["ticker"] for r in rows], "passes": lo > 0}


# ---------------------------------------------------------------- the run

def run(db_path: str, label: str | None = None) -> dict:
    curve, years = _curve()
    then = FP.pooled(db_path, refresh=True, year=THEN)
    now = FP.pooled(db_path, refresh=True)
    pool = then["rate"]
    k_then = then["credibility"]["k"]
    counted_then = {f["ticker"] for f in then["filers"] if f["counted"]}
    counted_now = {f["ticker"] for f in now["filers"] if f["counted"]}
    sample = sorted(counted_then & counted_now)
    by_ticker = {f["ticker"]: f for f in then["filers"]}

    conn = db.get_connection(db_path)
    rates = fx.latest_usd_rates(db_path)
    index = approval_dates.build_name_index(conn)
    panel, cohorts = [], []
    try:
        for ticker in sample:
            cid = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                               (ticker,)).fetchone()[0]
            read_now = FP.filer_productivity(conn, cid, rates, index)
            read_then = FP.filer_productivity(conn, cid, rates, index, year=THEN)
            late = realised(read_now, curve, years, 2020, 2025, 2019, 2024)
            early = realised(read_now, curve, years, 2014, 2019, 2013, 2018)
            f = by_ticker[ticker]
            bought = sum(r["revenue"] for r in read_then["acquired"])
            fac = factors(conn, cid)
            fac["F4"] = (bought / (bought + read_then["fresh_revenue"])
                         if bought + read_then["fresh_revenue"] else None)
            panel.append({"ticker": ticker, "own": f["rate"], "n": f["launch_count"],
                          "e0": pool, "e1": f["rate"], "e2": f["blended"],
                          "real": late["rate"], **fac,
                          "late_launches": [(l["name"], l["approved"],
                                             round(l["revenue"] / 1e6), round(l["level"] / 1e6))
                                            for l in late["launches"]],
                          "late_rd": late["rd"], "late_rd_missing": late["rd_years_missing"]})
            cohorts.append({"ticker": ticker, "early": early, "late": late})
    finally:
        conn.close()

    rng = random.Random(SEED)
    errors = {"E0": [err(f["e0"], f["real"]) for f in panel],
              "E1": [err(f["e1"], f["real"]) for f in panel],
              "E2": [err(f["e2"], f["real"]) for f in panel]}
    e3 = loo_k(panel, pool)
    errors["E3"] = [err(p["pred"], f["real"]) for p, f in zip(e3, panel)]
    fitted = {}
    for name in ("F1", "F2", "F3", "F4"):
        got = loo_factor(panel, name)
        fitted[name] = got
        if got is not None:
            errors[name] = [err(p["pred"], f["real"]) for p, f in zip(got, panel)]

    table = {}
    for name, errs in errors.items():
        mean = sum(errs) / len(errs)
        row = {"error": mean}
        if name != "E2":
            lo, hi = bootstrap_gain(errors["E2"], errs, rng)
            row.update({"gain": sum(errors["E2"]) / len(errs) - mean, "interval": [lo, hi],
                        "passes": mean < sum(errors["E2"]) / len(errs) and lo > 0})
        table[name] = row
    passed = sorted((n for n, r in table.items() if r.get("passes")),
                    key=lambda n: table[n]["error"])
    full_k = None
    if "E3" in passed:
        def loss(k):
            return sum(err(FP.blend(f["own"], f["n"], pool, None if math.isinf(k) else k)[0],
                           f["real"]) for f in panel) / len(panel)
        full_k = min(K_GRID, key=loss)

    wide = sorted(counted_now)
    conn = db.get_connection(db_path)
    try:
        wide_rows = []
        for ticker in wide:
            cid = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                               (ticker,)).fetchone()[0]
            read_now = FP.filer_productivity(conn, cid, rates, index)
            wide_rows.append({"ticker": ticker,
                              "early": realised(read_now, curve, years, 2014, 2019, 2013, 2018),
                              "late": realised(read_now, curve, years, 2020, 2025, 2019, 2024)})
    finally:
        conn.close()

    return {
        "book": label or Path(db_path).name,
        "then": {"pool": pool, "n": then["n"], "credibility": then["credibility"],
                 "counted": sorted(counted_then),
                 "not_counted": [{"ticker": f["ticker"], "rate": f["rate"],
                                  "reported_coverage": f["reported_coverage"],
                                  "launches": f["launch_count"]}
                                 for f in then["filers"]
                                 if not f["counted"] and f["launch_count"]]},
        "now": {"pool": now["rate"], "n": now["n"], "k": now["credibility"]["k"],
                "counted": sorted(counted_now)},
        "sample": sample,
        "panel": panel,
        "e3": e3,
        "factors": fitted,
        "table": table,
        "adopted": passed[0] if passed else None,
        "full_panel_k": full_k,
        "k_then": k_then,
        "r3": decline(cohorts, random.Random(SEED + 1)),
        "r3_all_counted_now": decline(wide_rows, random.Random(SEED + 2)),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", required=True)
    parser.add_argument("--out")
    parser.add_argument("--label", help="what the book is, for the results file")
    args = parser.parse_args()
    out = run(args.db, args.label)
    text = json.dumps(out, indent=1, default=lambda o: None if o is math.inf else str(o))
    if args.out:
        Path(args.out).write_text(text)
    print(json.dumps({k: out[k] for k in ("sample", "table", "adopted", "r3",
                                          "r3_all_counted_now")},
                     indent=1, default=str))


if __name__ == "__main__":
    main()
