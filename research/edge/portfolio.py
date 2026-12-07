"""P1, the Investment Portfolio: the rule registered in PREREGISTRATION.md ("P1").

Four sourced signals ranked within cohort (street target, L5 value, momentum, funding)
and one across all (steadiness), blended, the top 20 sized by Grinold's rule (weight in
proportion to the standard score over volatility) under caps. Appends one dated row a
holding to research/edge/portfolio_ledger.ndjson and writes portfolio_<date>.json, with
a date-matched placebo. Nothing is written to the book. Research, not advice.

    backend/.venv/bin/python research/edge/portfolio.py
"""

from __future__ import annotations

import datetime as dt
import json
import math
import pathlib
import random
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "backend"))

import breakpoints as B  # noqa: E402
import db  # noqa: E402
import fair_value  # noqa: E402
import runway  # noqa: E402

LEDGER = HERE / "portfolio_ledger.ndjson"
WEIGHTS = {"street": 0.30, "value": 0.25, "momentum": 0.20, "funding": 0.15,
           "steadiness": 0.10}
MIN_TRADED = 5e6
MIN_CLOSE = 3.0
MIN_SESSIONS = 250
MIN_RUNWAY = 12.0
HOLD = 20
CAP, FLOOR = 0.08, 0.025
CELLGENE_CAP, COHORT_CAP = 0.20, 0.50
COHORT_MIN = 5
PLACEBO_REPS = 1000
# Inputs the book already records as wrong read neutral, never estimated (P1 correction).
NEUTRAL = {
    ("GSK", "value"): "product revenue barely on file ($0.8bn); the gap measures missing data",
    ("IONS", "value"): "product revenue barely on file ($0.1bn); the gap measures missing data",
    ("SNY", "street"): "targets range 57 to 136.32, ordinary-share and ADR figures mixed",
}


# --- inputs --------------------------------------------------------------------------
def closes(conn, company_id: int) -> list[tuple[str, float, float]]:
    rows = conn.execute(
        "SELECT as_of, close, volume FROM prices WHERE company_id = ? AND interval = '1d' "
        "AND close IS NOT NULL ORDER BY as_of", (company_id,)).fetchall()
    return [(r[0][:10], float(r[1]), float(r[2] or 0)) for r in rows]


def market(series):
    """Volatility, 12-1 momentum and median traded value from the daily closes."""
    if len(series) < MIN_SESSIONS:
        return None
    px = [c for _, c, _ in series]
    last = px[-253:]
    rets = [math.log(b / a) for a, b in zip(last, last[1:]) if a > 0 and b > 0]
    vol = statistics.pstdev(rets) * math.sqrt(252) if len(rets) > 20 else None
    mom = px[-22] / px[-253] - 1 if px[-253] > 0 else None
    traded = statistics.median(c * v for _, c, v in series[-60:])
    return {"close": px[-1], "price_date": series[-1][0], "vol": vol, "momentum": mom,
            "traded": traded}


def street_target(conn, company_id: int):
    row = conn.execute(
        "SELECT value, as_of, note FROM consensus_estimates WHERE company_id = ? AND "
        "metric = 'PriceTarget' AND value IS NOT NULL ORDER BY as_of DESC LIMIT 1",
        (company_id,)).fetchone()
    return (float(row[0]), row[1], row[2]) if row else (None, None, None)


def funding_score(rw: dict | None) -> tuple[float, str]:
    if not rw:
        return 0.5, "no runway on file"
    burn = rw.get("burn_annual")
    months = rw.get("runway_months")
    if burn is None or burn >= 0:
        return 1.0, "cash generative"
    if months is None:
        return 0.5, "runway not computed"
    if months >= 36:
        return 1.0, f"{months:.0f} months of cash"
    if months >= 24:
        return 0.67, f"{months:.0f} months of cash"
    if months >= MIN_RUNWAY:
        return 0.33, f"{months:.0f} months of cash"
    return 0.0, f"{months:.0f} months of cash"


# --- ranks and weights ---------------------------------------------------------------
def pct_ranks(values: dict) -> dict:
    """Percentile rank in 0 to 1 (ties share a mean rank); missing values read 0.5."""
    have = {k: v for k, v in values.items() if v is not None}
    out = {k: 0.5 for k in values}
    if len(have) < 2:
        return out
    order = sorted(have, key=lambda k: have[k])
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and have[order[j + 1]] == have[order[i]]:
            j += 1
        r = ((i + j) / 2) / (len(order) - 1)
        for k in order[i:j + 1]:
            out[k] = r
        i = j + 1
    return out


def within_cohort(rows: list[dict], key: str) -> dict:
    by = {}
    for r in rows:
        by.setdefault(r["cohort"], []).append(r)
    pooled = pct_ranks({r["ticker"]: r[key] for r in rows})
    out = {}
    for cohort, members in by.items():
        if len(members) >= COHORT_MIN:
            out.update(pct_ranks({r["ticker"]: r[key] for r in members}))
        else:
            out.update({r["ticker"]: pooled[r["ticker"]] for r in members})
    return out


def score(rows: list[dict]) -> None:
    raw_key = {"value": "value_upside", "street": "street_upside"}
    for r in rows:
        for (who, key), _why in NEUTRAL.items():
            if who == r["ticker"]:
                r[raw_key[key]] = None      # out of everyone's ranks, and 0.5 for its own
    ranks = {"street": within_cohort(rows, "street_upside"),
             "value": within_cohort(rows, "value_upside"),
             "momentum": within_cohort(rows, "momentum")}
    steady = pct_ranks({r["ticker"]: r["vol"] for r in rows})
    for r in rows:
        t = r["ticker"]
        r["ranks"] = {"street": ranks["street"][t], "value": ranks["value"][t],
                      "momentum": ranks["momentum"][t], "funding": r["funding"],
                      "steadiness": 1 - steady[t]}
        r["neutral"] = {}
        for (who, key), why in NEUTRAL.items():
            if who == t:
                r["ranks"][key] = 0.5
                r["neutral"][key] = why
        r["score"] = sum(WEIGHTS[k] * r["ranks"][k] for k in WEIGHTS)
    mu = statistics.mean(r["score"] for r in rows)
    sd = statistics.pstdev(r["score"] for r in rows) or 1.0
    for r in rows:
        r["z"] = (r["score"] - mu) / sd


COHORT_CAPS = {"cellgene": CELLGENE_CAP, "pharma": COHORT_CAP, "biotech": COHORT_CAP}


def weigh(held: list[dict]) -> dict:
    """z over volatility, by a bounded fill: each name in [2.5%, 8%], cell and gene at most
    20% and no cohort over 50%, the weights summing to one (the P1 correction)."""
    raw = {r["ticker"]: max(r["z"], 0.05) / max(r["vol"], 0.10) for r in held}
    cohort = {r["ticker"]: r["cohort"] for r in held}
    w = {t: v / sum(raw.values()) for t, v in raw.items()}
    for _ in range(2000):
        w = {t: min(max(v, FLOOR), CAP) for t, v in w.items()}
        for name, cap in COHORT_CAPS.items():
            members = [t for t in w if cohort[t] == name]
            total = sum(w[t] for t in members)
            if total > cap + 1e-12:
                over = total - cap
                room = {t: w[t] - FLOOR for t in members}
                spare = sum(room.values()) or 1.0
                for t in members:
                    w[t] -= over * room[t] / spare
        gap = 1 - sum(w.values())
        if abs(gap) < 1e-10:
            break
        if gap > 0:
            used = {c: sum(w[t] for t in w if cohort[t] == c) for c in COHORT_CAPS}
            room = {t: min(CAP - w[t], COHORT_CAPS.get(cohort[t], 1) - used.get(cohort[t], 0))
                    for t in w}
            room = {t: v for t, v in room.items() if v > 1e-12}
            if not room:
                break                          # infeasible: report what holds
            base = sum(raw[t] for t in room)
            for t in room:
                w[t] += min(room[t], gap * raw[t] / base)
        else:
            room = {t: w[t] - FLOOR for t in w if w[t] > FLOOR + 1e-12}
            spare = sum(room.values())
            for t in room:
                w[t] -= -gap * room[t] / spare
    return w


def placebo(rows: list[dict], reps: int = PLACEBO_REPS, seed: int = 7) -> dict:
    """The same rule on random scores: the bar the portfolio's record must clear."""
    rng = random.Random(seed)
    pharma_share, names = [], []
    for _ in range(reps):
        pick = rng.sample(rows, HOLD)
        fake = [{**r, "z": rng.gauss(1.0, 0.5)} for r in pick]
        w = weigh(fake)
        pharma_share.append(sum(v for t, v in w.items()
                                if next(r for r in fake if r["ticker"] == t)["cohort"] == "pharma"))
        names.append(sorted(w))
    return {"reps": reps, "seed": seed,
            "pharma_share_median": statistics.median(pharma_share)}


# --- the run -------------------------------------------------------------------------
def build(today: dt.date | None = None) -> dict:
    run = (today or dt.date.today()).isoformat()
    conn = db.get_connection()
    companies = conn.execute("SELECT id, ticker FROM companies ORDER BY ticker").fetchall()
    cohorts = {}
    for t, c in conn.execute(
            "SELECT ticker, cohort FROM model_calls WHERE as_of = "
            "(SELECT MAX(as_of) FROM model_calls)"):
        cohorts[t] = c
    runways = {r.get("ticker"): r for r in runway.build(None, stage_filter=None)}
    rows, refused = [], []
    for company_id, t in companies:
        why = None
        mk = market(closes(conn, company_id))
        if mk is None:
            refused.append({"ticker": t, "reason": "under 250 sessions of closes"})
            continue
        try:
            b = B.Book(None, t)
        except Exception as exc:                                  # noqa: BLE001
            refused.append({"ticker": t, "reason": f"book error: {exc}"})
            continue
        if b.verdict is None or not b.ok:
            refused.append({"ticker": t, "reason": f"book: {getattr(b, 'reason', None)}"})
            continue
        try:
            l5 = fair_value.sourced_corrections(b) or {}
        except Exception:                                         # noqa: BLE001
            l5 = {}
        target, target_as_of, target_note = street_target(conn, company_id)
        fund, fund_why = funding_score(runways.get(t))
        rw = runways.get(t) or {}
        burning = (rw.get("burn_annual") or 0) < 0
        months = rw.get("runway_months")
        if mk["traded"] < MIN_TRADED:
            why = f"traded ${mk['traded'] / 1e6:.1f}mm a day"
        elif mk["close"] < MIN_CLOSE:
            why = f"close {mk['close']:.2f}"
        elif not l5.get("mid") or l5["mid"] <= 0:
            why = "L5 midpoint at or below nil"
        elif burning and months is not None and months < MIN_RUNWAY:
            why = f"{months:.0f} months of runway"
        # The book's close and the street's target are per the same US-listed share only
        # when the book's close is the US close; L5 is read against the book's own close.
        street_up = target / mk["close"] - 1 if target else None
        row = {"run": run, "ticker": t, "name": b.name, "cohort": cohorts.get(t) or "biotech",
               "close": mk["close"], "price_date": mk["price_date"], "book_close": b.close,
               "book": b.equity, "l5_low": l5.get("low"), "l5_mid": l5.get("mid"),
               "l5_high": l5.get("high"),
               "value_upside": (l5["mid"] / b.close - 1) if l5.get("mid") and b.close else None,
               "book_upside": (b.equity / b.close - 1) if b.close else None,
               "street_target": target, "street_as_of": target_as_of,
               "street_note": target_note, "street_upside": street_up,
               "momentum": mk["momentum"], "vol": mk["vol"], "traded": mk["traded"],
               "funding": fund, "funding_why": fund_why}
        if why:
            refused.append({"ticker": t, "reason": why, "row": row})
        else:
            rows.append(row)
    conn.close()
    score(rows)
    ranked = sorted(rows, key=lambda r: -r["score"])
    held = ranked[:HOLD]
    weights = weigh(held)
    for r in rows:
        r["weight"] = weights.get(r["ticker"], 0.0)
        r["rank"] = ranked.index(r) + 1
    mix = {}
    for r in held:
        mix[r["cohort"]] = mix.get(r["cohort"], 0) + r["weight"]
    out = {"registered": "research/edge/PREREGISTRATION.md, P1", "run": run,
           "eligible": len(rows), "refused": len(refused), "weights": WEIGHTS,
           "cohort_mix": mix,
           "benchmark": {"XLV": mix.get("pharma", 0.0), "XBI": 1 - mix.get("pharma", 0.0)},
           "portfolio_vol_naive": math.sqrt(sum((r["weight"] * r["vol"]) ** 2 for r in held)),
           "placebo": placebo(rows),
           "holdings": [r for r in ranked if r["weight"] > 0],
           "ranked": ranked, "refused_rows": refused}
    done = set()
    if LEDGER.exists():
        for line in LEDGER.read_text().splitlines():
            if line.strip():
                o = json.loads(line)
                done.add((o["run"], o["ticker"]))
    with open(LEDGER, "a") as fh:
        for r in out["holdings"]:
            if (run, r["ticker"]) not in done:
                fh.write(json.dumps({k: r[k] for k in (
                    "run", "ticker", "cohort", "close", "price_date", "weight", "score",
                    "z", "ranks", "vol")}, default=float) + "\n")
    (HERE / f"portfolio_{run}.json").write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    res = build()
    for r in res["holdings"]:
        print(f"{r['ticker']:6} {r['cohort']:8} w {r['weight']:.3f} score {r['score']:.3f} "
              f"st {r['ranks']['street']:.2f} va {r['ranks']['value']:.2f} "
              f"mo {r['ranks']['momentum']:.2f} fu {r['ranks']['funding']:.2f} "
              f"sd {r['ranks']['steadiness']:.2f} vol {r['vol']:.2f}")
    print(json.dumps({k: v for k, v in res.items()
                      if k not in ("holdings", "ranked", "refused_rows")}, indent=1,
                     default=float))
