"""P1 over the last year: the backtest registered in PREREGISTRATION.md ("P1, a backtest").

A: the part of P1 that has history (momentum, funding, steadiness), rebuilt at each month
end from November 2025 on what was knowable that day, held to the next month end.
B: today's 20 holdings at today's weights, rebalanced monthly, over the same year. B looks
ahead (its momentum signal is this year's return) and is shown as an illustration only.
Both against each month's XLV/XBI blend and a placebo of random 20-name sets sized by the
same rule. Writes research/edge/portfolio_backtest_<date>.json. Research, not advice.

    backend/.venv/bin/python research/edge/portfolio_backtest.py
"""

from __future__ import annotations

import bisect
import datetime as dt
import importlib.util
import json
import math
import pathlib
import random
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import db  # noqa: E402

_spec = importlib.util.spec_from_file_location("portfolio", HERE / "portfolio.py")
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

FIRST, LAST = dt.date(2025, 11, 30), dt.date(2026, 11, 30)
PART = {"momentum": 0.20, "funding": 0.15, "steadiness": 0.10}
WEIGHTS = {k: v / sum(PART.values()) for k, v in PART.items()}
COST = 0.002                  # a side, on turnover
PLACEBO_REPS = 1000
SEED = 11
_PARTIALS = ("3M", "6M", "9M", "12M")


# --- inputs ----------------------------------------------------------------------------------
def load_prices(conn) -> dict:
    out = {}
    for cid, day, close, vol in conn.execute(
            "SELECT company_id, substr(as_of, 1, 10), close, volume FROM prices WHERE "
            "interval = '1d' AND close IS NOT NULL AND close > 0 ORDER BY company_id, as_of"):
        s = out.setdefault(cid, {"days": [], "close": [], "vol": []})
        s["days"].append(day)
        s["close"].append(float(close))
        s["vol"].append(float(vol or 0))
    return out


def load_bench(conn, symbol: str) -> dict:
    rows = conn.execute("SELECT substr(as_of, 1, 10), close FROM benchmark_prices WHERE "
                        "symbol = ? ORDER BY as_of", (symbol,)).fetchall()
    return {"days": [r[0] for r in rows], "close": [float(r[1]) for r in rows]}


def close_on(series: dict, day: str):
    """The last close on or before ``day``, and its index; None before the series starts."""
    i = bisect.bisect_right(series["days"], day) - 1
    return (series["close"][i], i) if i >= 0 else (None, None)


def funding_history(conn) -> dict:
    """Each company's balance sheets as they became public: (known day, months of cash, or
    None where cash flow was positive). Dated as signal_test.short_runway dates them."""
    cash, has_cash = {}, set()
    for cid, pe, metric, value in conn.execute(
            "SELECT company_id, period_end, metric, value FROM financials WHERE metric IN "
            "('CashAndEquivalents','ShortTermInvestments','LongTermInvestments') "
            "AND value IS NOT NULL"):
        cash[(cid, pe)] = cash.get((cid, pe), 0.0) + value
        if metric == "CashAndEquivalents":
            has_cash.add((cid, pe))
    flows = {}
    for cid, fy, fp, pe, value in conn.execute(
            "SELECT company_id, fiscal_year, fiscal_period, period_end, value FROM financials "
            "WHERE metric = 'CashFlowOperating' AND value IS NOT NULL AND fiscal_year IS NOT NULL"):
        fp = "12M" if fp in ("12M", "FY") else fp
        if fp in _PARTIALS:
            flows.setdefault(cid, {}).setdefault(fy, {})[fp] = (pe, value)
    out = {}
    for cid, years in flows.items():
        for fy, parts in years.items():
            for fp, (pe, value) in parts.items():
                if fp == "12M":
                    burn = value
                else:
                    prior = years.get(fy - 1, {})
                    if "12M" not in prior or fp not in prior:
                        continue
                    burn = prior["12M"][1] - prior[fp][1] + value
                known = (dt.date.fromisoformat(pe) + dt.timedelta(
                    days=90 if fp == "12M" else 60)).isoformat()
                if burn >= 0:
                    months = None                      # cash generative
                elif (cid, pe) in has_cash and cash.get((cid, pe), 0) > 0:
                    months = cash[(cid, pe)] / (-burn / 12.0)
                else:
                    continue
                out.setdefault(cid, []).append((known, pe, months))
    for cid in out:
        out[cid].sort()
    return out


def funding_on(history: list | None, day: str):
    """(score, months, burning) from the newest balance sheet public by ``day``."""
    known = [h for h in (history or []) if h[0] <= day]
    if not known:
        return 0.5, None, False
    newest = max(known, key=lambda h: h[1])            # the latest period, not the latest filing
    months = newest[2]
    if months is None or months >= 36:
        return 1.0, months, months is not None
    if months >= 24:
        return 0.67, months, True
    if months >= P.MIN_RUNWAY:
        return 0.33, months, True
    return 0.0, months, True


def market_on(series: dict, day: str):
    _, i = close_on(series, day)
    if i is None or i + 1 < P.MIN_SESSIONS:
        return None
    px = series["close"][: i + 1]
    last = px[-253:]
    rets = [math.log(b / a) for a, b in zip(last, last[1:])]
    traded = statistics.median(c * v for c, v in zip(series["close"][i - 59:i + 1],
                                                      series["vol"][i - 59:i + 1]))
    return {"close": px[-1], "vol": statistics.pstdev(rets) * math.sqrt(252),
            "momentum": px[-22] / px[-253] - 1, "traded": traded}


# --- one month -------------------------------------------------------------------------------
def month_ends() -> list[str]:
    out, y, m = [], FIRST.year, FIRST.month
    while (y, m) <= (LAST.year, LAST.month):
        nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
        out.append((nxt - dt.timedelta(days=1)).isoformat())
        y, m = nxt.year, nxt.month
    return out


def eligible_on(day: str, companies, prices, funding, cohorts) -> list[dict]:
    rows = []
    for cid, ticker in companies:
        series = prices.get(cid)
        if not series:
            continue
        mk = market_on(series, day)
        if mk is None or mk["traded"] < P.MIN_TRADED or mk["close"] < P.MIN_CLOSE:
            continue
        score, months, burning = funding_on(funding.get(cid), day)
        if burning and months is not None and months < P.MIN_RUNWAY:
            continue
        rows.append({"ticker": ticker, "cid": cid, "cohort": cohorts.get(ticker, "biotech"),
                     "funding": score, **mk})
    return rows


def score_part(rows: list[dict]) -> None:
    mom = P.within_cohort(rows, "momentum")
    steady = P.pct_ranks({r["ticker"]: r["vol"] for r in rows})
    for r in rows:
        r["ranks"] = {"momentum": mom[r["ticker"]], "funding": r["funding"],
                      "steadiness": 1 - steady[r["ticker"]]}
        r["score"] = sum(WEIGHTS[k] * r["ranks"][k] for k in WEIGHTS)
    mu = statistics.mean(r["score"] for r in rows)
    sd = statistics.pstdev(r["score"] for r in rows) or 1.0
    for r in rows:
        r["z"] = (r["score"] - mu) / sd


def period_return(prices, cid, start: str, end: str):
    a, _ = close_on(prices[cid], start)
    b, _ = close_on(prices[cid], end)
    return b / a - 1 if a and b else None


def bench_return(series, start, end):
    a, _ = close_on(series, start)
    b, _ = close_on(series, end)
    return b / a - 1


def run_book(weights_by_month, prices, ids, ends, xlv, xbi, cohort_of) -> dict:
    """Monthly returns of a sequence of weights, after costs, and the blend each month."""
    months, held_prev = [], {}
    for k, (start, end) in enumerate(zip(ends, ends[1:])):
        w = weights_by_month[k]
        rets = {t: period_return(prices, ids[t], start, end) for t in w}
        live = {t: v for t, v in w.items() if rets[t] is not None}
        norm = sum(live.values()) or 1.0
        gross = sum(v / norm * rets[t] for t, v in live.items())
        turnover = sum(abs(w.get(t, 0) - held_prev.get(t, 0))
                       for t in set(w) | set(held_prev))
        net = gross - COST * turnover
        pharma = sum(v for t, v in w.items() if cohort_of.get(t) == "pharma")
        rx, rb = bench_return(xlv, start, end), bench_return(xbi, start, end)
        blend = pharma * rx + (1 - pharma) * rb
        months.append({"start": start, "end": end, "gross": gross, "net": net,
                       "turnover": turnover, "pharma": pharma, "blend": blend,
                       "xlv": rx, "xbi": rb, "excess": net - blend})
        # Drift to the month end so next month's turnover is measured from what was held.
        total = 1 + gross
        held_prev = {t: v / norm * (1 + rets[t]) / total for t, v in live.items()}
    return {"months": months, **stats(months)}


def stats(months: list[dict]) -> dict:
    compound = lambda xs: math.prod(1 + x for x in xs) - 1
    net = [m["net"] for m in months]
    ex = [m["excess"] for m in months]
    level, peak, dd = 1.0, 1.0, 0.0
    for x in net:
        level *= 1 + x
        peak = max(peak, level)
        dd = min(dd, level / peak - 1)
    sd_ex = statistics.stdev(ex) if len(ex) > 1 else None
    return {"total": compound(net), "blend": compound([m["blend"] for m in months]),
            "xbi": compound([m["xbi"] for m in months]),
            "xlv": compound([m["xlv"] for m in months]),
            "excess_total": compound(net) - compound([m["blend"] for m in months]),
            "vol": statistics.stdev(net) * math.sqrt(12) if len(net) > 1 else None,
            "tracking_error": sd_ex * math.sqrt(12) if sd_ex else None,
            "information_ratio": (statistics.mean(ex) / sd_ex * math.sqrt(12)) if sd_ex else None,
            "max_drawdown_monthly": dd, "months_ahead": sum(1 for x in ex if x > 0),
            "turnover_mean": statistics.mean(m["turnover"] for m in months[1:])
            if len(months) > 1 else None}


# --- the run ---------------------------------------------------------------------------------
def main() -> dict:
    conn = db.get_connection()
    companies = conn.execute("SELECT id, ticker FROM companies ORDER BY ticker").fetchall()
    ids = {t: cid for cid, t in companies}
    cohorts = {t: c for t, c in conn.execute(
        "SELECT ticker, cohort FROM model_calls WHERE as_of = (SELECT MAX(as_of) FROM model_calls)")}
    cohort_of = {t: cohorts.get(t, "biotech") for t in ids}
    prices = load_prices(conn)
    funding = funding_history(conn)
    xlv, xbi = load_bench(conn, "XLV"), load_bench(conn, "XBI")
    conn.close()
    ends = month_ends()
    last_close = min(xbi["days"][-1], xlv["days"][-1])
    if ends[-1] > last_close:
        ends[-1] = last_close

    # A: rebuilt each month on that day's data.
    weights_a, pools, picks = [], [], []
    for day in ends[:-1]:
        rows = eligible_on(day, companies, prices, funding, cohorts)
        score_part(rows)
        held = sorted(rows, key=lambda r: -r["score"])[:P.HOLD]
        w = P.weigh(held)
        weights_a.append(w)
        pools.append(rows)
        picks.append({"day": day, "eligible": len(rows),
                      "holdings": sorted(((t, round(v, 4)) for t, v in w.items()),
                                         key=lambda x: -x[1])})
    a = run_book(weights_a, prices, ids, ends, xlv, xbi, cohort_of)

    # B: today's holdings at today's weights, rebalanced monthly (looks ahead).
    today = json.loads(sorted(HERE.glob("portfolio_????-??-??.json"))[-1].read_text())
    wb = {r["ticker"]: r["weight"] for r in today["holdings"]}
    b = run_book([wb] * (len(ends) - 1), prices, ids, ends, xlv, xbi, cohort_of)

    # The placebo: random 20-name sets from each month's eligible names, same sizing.
    rng = random.Random(SEED)
    totals, excesses = [], []
    for _ in range(PLACEBO_REPS):
        seq = []
        for rows in pools:
            pick = rng.sample(rows, min(P.HOLD, len(rows)))
            seq.append(P.weigh([{**r, "z": rng.gauss(1.0, 0.5)} for r in pick]))
        got = run_book(seq, prices, ids, ends, xlv, xbi, cohort_of)
        totals.append(got["total"])
        excesses.append(got["excess_total"])
    rank = lambda xs, x: sum(1 for v in xs if v < x) / len(xs)
    q = lambda xs, f: sorted(xs)[int(f * (len(xs) - 1))]
    placebo = {"reps": PLACEBO_REPS, "seed": SEED,
               "excess_median": statistics.median(excesses),
               "excess_q05": q(excesses, 0.05), "excess_q95": q(excesses, 0.95),
               "total_median": statistics.median(totals),
               "A_percentile": rank(excesses, a["excess_total"]),
               "B_percentile": rank(excesses, b["excess_total"])}

    # The eligible names equal weighted, for scale only (the memory's warning applies).
    ew = run_book([{r["ticker"]: 1 / len(rows) for r in rows} for rows in pools],
                  prices, ids, ends, xlv, xbi, cohort_of)
    out = {"registered": "research/edge/PREREGISTRATION.md, P1 backtest",
           "run": dt.date.today().isoformat(), "period": [ends[0], ends[-1]],
           "signal_weights_A": WEIGHTS, "cost_a_side": COST,
           "A": a, "B": b, "equal_weight_eligible": {k: v for k, v in ew.items()
                                                     if k != "months"},
           "placebo": placebo, "A_holdings_by_month": picks}
    (HERE / f"portfolio_backtest_{out['run']}.json").write_text(
        json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    res = main()
    for key in ("A", "B"):
        print(key, json.dumps({k: (round(v, 4) if isinstance(v, float) else v)
                               for k, v in res[key].items() if k != "months"}))
    print("EW", json.dumps({k: (round(v, 4) if isinstance(v, float) else v)
                            for k, v in res["equal_weight_eligible"].items()}))
    print("placebo", json.dumps({k: round(v, 4) if isinstance(v, float) else v
                                 for k, v in res["placebo"].items()}))
    for m in res["A"]["months"]:
        print(m["start"], f"A {m['net']:+.3f} blend {m['blend']:+.3f} ex {m['excess']:+.3f} "
                          f"xbi {m['xbi']:+.3f} xlv {m['xlv']:+.3f} pharma {m['pharma']:.2f} "
                          f"turn {m['turnover']:.2f}")
    for p in res["A_holdings_by_month"][::3]:
        print(p["day"], p["eligible"], [t for t, _ in p["holdings"][:8]])
