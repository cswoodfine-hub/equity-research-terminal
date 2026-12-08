"""Plan step 2: score the book's existing gate odds, frozen as the before-state.

Registered in research/edge/PREREGISTRATION.md before this was run. Reads the book and
writes nothing to it. Output: research/edge/baseline_2026-12-07.json.

    backend/.venv/bin/python research/edge/score_gates.py

Reactions come from the book's own daily closes against XBI (no LSE data).
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import json
import math
import pathlib
import random
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent
BACKEND = HERE.parent.parent / "backend"
sys.path.insert(0, str(BACKEND))

import backtest  # noqa: E402
import benchmark_series  # noqa: E402
import comparable_readouts  # noqa: E402
import db  # noqa: E402
import gate_calibration as GC  # noqa: E402
import market_session  # noqa: E402
import pos_granular as PG  # noqa: E402
import product_areas  # noqa: E402

# research/edge/labels.py, loaded by path: backend has a labels.py of its own.
_spec = importlib.util.spec_from_file_location("edge_labels", HERE / "labels.py")
L = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(L)

SINCE = "2024-01-01"
SEED = 20261207
RESAMPLES = 2000
FLAT_FROM = 20
CLIP = (0.01, 0.99)
OUT = HERE / "baseline_2026-12-07.json"


# --- events ------------------------------------------------------------------------

def events(conn) -> list:
    """Signed readouts from SINCE, folded as gate_calibration.build folds them, with the
    primary-endpoint label over every row of the fold (missed if any row is missed, else
    met if any is met, else unclear)."""
    series = backtest._series(conn)
    bars = benchmark_series.series(conn, benchmark_series.BENCHMARK)
    found = conn.execute(
        """SELECT r.id, r.company_id, c.ticker, r.drug, r.phase, r.outcome, r.event_date,
                  r.quote, r.endpoint, f.accepted_at
             FROM trial_readouts r JOIN companies c ON c.id = r.company_id
             LEFT JOIN filings f ON f.accession = r.accession
            WHERE r.outcome IN ('positive', 'negative') AND r.event_date >= ?
            ORDER BY r.event_date DESC, r.id""", (SINCE,)).fetchall()
    out, index = [], {}
    for r in found:
        day = r["event_date"] or ""
        news = market_session.news_window(day, r["accepted_at"])
        key = (r["ticker"], news["anchor"] if news else day,
               (GC.drug_names(r["drug"]) or [""])[0])
        lab = L.label(r["quote"], r["endpoint"], r["outcome"])
        if key in index:
            ev = index[key]
            ev["labels"].append(lab)
            ev["signs"].append(r["outcome"])
            continue
        reaction = comparable_readouts._abnormal(
            series, bars, r["company_id"], day, r["accepted_at"])[GC.REACTION]
        ev = {"readout_id": r["id"], "company_id": r["company_id"], "ticker": r["ticker"],
              "drug": r["drug"], "phase": r["phase"], "event_date": day[:10],
              "reaction": reaction, "labels": [lab], "signs": [r["outcome"]]}
        index[key] = ev
        out.append(ev)
    for ev in out:
        labs = ev.pop("labels")
        ev["label"] = ("conflict" if "conflict" in labs else "missed" if "missed" in labs
                       else "met" if "met" in labs else "unclear")
        signs = ev.pop("signs")
        ev["sign"] = "negative" if "negative" in signs else "positive"
    return sorted(out, key=lambda e: (e["event_date"], e["readout_id"]))


# --- F1: the book's base-rate gate odds, replayed -------------------------------------

def _asset_for(conn, ev) -> int | None:
    rows = conn.execute("SELECT id, brand_name, generic_name, internal_code FROM assets"
                        " WHERE owner_company_id = ?", (ev["company_id"],)).fetchall()
    hits = [r["id"] for r in rows
            if GC.same_drug(ev["drug"], r["brand_name"] or r["generic_name"],
                            [n for n in (r["generic_name"], r["internal_code"]) if n])]
    return hits[0] if hits else None


def gate_rate(conn, table, ev) -> tuple:
    """(p, basis) for the event's gate, as pos_granular builds the rate: the area row and
    the geometric mean with every cut the asset qualifies for."""
    gate = PG.FROM_PHASE.get(f"Phase {ev['phase']}")
    if gate is None:
        return None, "no gate for this phase"
    gates = (gate,)
    asset_id = _asset_for(conn, ev)
    if asset_id is None:
        point, used, label = PG._area_chain(table, None, gates)
        return (point, "no asset matched: all indications") if point else (None, "no rate")
    area = product_areas.area_for(conn, asset_id)
    report_area = PG.AREA_TO_REPORT.get(area or "")
    point, used, label = PG._area_chain(table, report_area, gates)
    if point is None:
        return None, "no rate"
    a = conn.execute("SELECT generic_name, brand_name, internal_code, modality"
                     " FROM assets WHERE id = ?", (asset_id,)).fetchone()
    names = [n for n in (a["generic_name"], a["brand_name"], a["internal_code"]) if n]
    also = [r[0] for r in conn.execute(
        "SELECT internal_code FROM asset_aliases WHERE asset_id = ?", (asset_id,))]
    prev = conn.execute(
        """SELECT a.value FROM assumptions a
             JOIN asset_indications ai ON ai.asset_id = a.asset_id
                                      AND ai.indication_id = a.indication_id
            WHERE a.asset_id = ? AND a.key = 'prevalence' AND a.region = 'US'
              AND a.scenario = 'base' AND a.year IS NULL AND a.value IS NOT NULL
              AND a.unit = 'patients'
            ORDER BY ai.is_lead DESC, a.value DESC LIMIT 1""", (asset_id,)).fetchone()
    lead = PG._lead_indication(conn, asset_id)
    mesh = PG.modelled_mesh(conn, asset_id, lead["indication_id"] if lead else None)
    cuts, _refused = PG._cuts(
        table, gates, names=names, stored_modality=a["modality"], report_area=report_area,
        conditions_text=PG.conditions_text(conn, asset_id, mesh),
        prevalence_us=(prev["value"] if prev else None), biomarker_selected=False,
        also_known=also)
    split = PG._split(used, cuts)
    groups = ", ".join(c["group"] for c in cuts) or "no cuts"
    return split[0]["pos"], f"{label}; {groups}"


# --- F2 and F4: the live record -------------------------------------------------------

def live(conn, ev) -> dict | None:
    calls = GC._calls_before(conn, ev["ticker"], ev["event_date"])
    on_drug = [c for c in calls if GC.same_drug(
        ev["drug"], c.get("asset_name"), GC._asset_names(conn, c.get("asset_id")))]
    if not on_drug:
        return None
    call = GC._nearest(on_drug, ev["event_date"])
    mc = conn.execute("SELECT fair_value FROM model_calls WHERE ticker = ? AND as_of = ?",
                      (ev["ticker"], call["as_of"])).fetchone()
    p_mkt = None
    if mc and mc["fair_value"] is not None and call.get("price") and \
            None not in (call.get("per_share_now"), call.get("per_share_success"),
                         call.get("per_share_failure")):
        rest = mc["fair_value"] - call["per_share_now"]
        vs, vf = rest + call["per_share_success"], rest + call["per_share_failure"]
        p_mkt = (call["price"] - vf) / (vs - vf) if vs != vf else None
    return {"call_date": call["as_of"], "p_gate": call.get("p_gate"), "p_mkt_book_legs": p_mkt}


# --- F3: the market's priced odds from the tape ---------------------------------------

def tape_odds(evs: list, key: str) -> None:
    """q = |d| / (u + |d|): the event's own reaction is one leg, the median reaction of the
    other outcome among other companies' events is the other (leave-company-out)."""
    for ev in evs:
        y = ev.get(key)
        r = ev["reaction"]
        if y is None or r is None:
            ev[f"f3_{key}"] = None
            continue
        others = [o["reaction"] for o in evs if o.get(key) == 1 - y
                  and o["reaction"] is not None and o["company_id"] != ev["company_id"]]
        if not others:
            ev[f"f3_{key}"] = None
            continue
        other = statistics.median(others)
        if y == 1:
            u, d = max(r, 0.001), min(other, -0.001)
        else:
            u, d = max(other, 0.001), min(r, -0.001)
        ev[f"f3_{key}"] = abs(d) / (u + abs(d))


# --- scores ---------------------------------------------------------------------------

def brier(p, y):
    return sum((a - b) ** 2 for a, b in zip(p, y)) / len(y)


def log_loss(p, y):
    lo, hi = CLIP
    return -sum(b * math.log(min(max(a, lo), hi)) + (1 - b) * math.log(1 - min(max(a, lo), hi))
                for a, b in zip(p, y)) / len(y)


def auc(p, y):
    pos = [a for a, b in zip(p, y) if b == 1]
    neg = [a for a, b in zip(p, y) if b == 0]
    if not pos or not neg:
        return None
    wins = sum(1.0 if a > c else 0.5 if a == c else 0.0 for a in pos for c in neg)
    return wins / (len(pos) * len(neg))


def murphy(p, y, bins=5):
    pairs = sorted(zip(p, y))
    n, obar = len(pairs), sum(y) / len(y)
    rel = res = 0.0
    for k in range(bins):
        chunk = pairs[k * n // bins:(k + 1) * n // bins]
        if not chunk:
            continue
        pk = sum(a for a, _ in chunk) / len(chunk)
        ok = sum(b for _, b in chunk) / len(chunk)
        rel += len(chunk) * (pk - ok) ** 2 / n
        res += len(chunk) * (ok - obar) ** 2 / n
    return {"reliability": rel, "resolution": res, "uncertainty": obar * (1 - obar)}


def pav(p, y):
    """Isotonic (non-decreasing in p) fit of y, ties in p pooled: CORP's recalibration."""
    order = sorted(range(len(p)), key=lambda i: p[i])
    blocks = []                                    # [sum y, count, p value of group]
    i = 0
    while i < len(order):
        j, s, c = i, 0.0, 0
        while j < len(order) and p[order[j]] == p[order[i]]:
            s += y[order[j]]; c += 1; j += 1
        blocks.append([s, c, [order[k] for k in range(i, j)]])
        while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
            s2, c2, m2 = blocks.pop()
            blocks[-1][0] += s2; blocks[-1][1] += c2; blocks[-1][2] += m2
        i = j
    fit = [0.0] * len(p)
    for s, c, members in blocks:
        for m in members:
            fit[m] = s / c
    return fit


def corp(p, y):
    obar = sum(y) / len(y)
    fit = pav(p, y)
    bs, bs_iso, bs_flat = brier(p, y), brier(fit, y), brier([obar] * len(y), y)
    return {"miscalibration": bs - bs_iso, "discrimination": bs_flat - bs_iso,
            "uncertainty": bs_flat}


def _logit(v):
    v = min(max(v, CLIP[0]), CLIP[1])
    return math.log(v / (1 - v))


def _solve(a, b):
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[piv] = m[piv], m[c]
        if abs(m[c][c]) < 1e-12:
            return None
        for r in range(n):
            if r != c:
                f = m[r][c] / m[c][c]
                m[r] = [x - f * z for x, z in zip(m[r], m[c])]
    return [m[i][n] / m[i][i] for i in range(n)]


def _inverse(a):
    n = len(a)
    cols = []
    for j in range(n):
        e = [1.0 if i == j else 0.0 for i in range(n)]
        col = _solve(a, e)
        if col is None:
            return None
        cols.append(col)
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def logistic(x, y, groups, iters=50):
    """Logistic regression by Newton's method, with company-clustered sandwich errors.
    None where it does not converge (separation, a constant column)."""
    k = len(x[0])
    beta = [0.0] * k
    for _ in range(iters):
        eta = [sum(b * v for b, v in zip(beta, row)) for row in x]
        mu = [1 / (1 + math.exp(-min(max(e, -30), 30))) for e in eta]
        grad = [sum((yi - mi) * row[j] for yi, mi, row in zip(y, mu, x)) for j in range(k)]
        hess = [[sum(mi * (1 - mi) * row[i] * row[j] for mi, row in zip(mu, x))
                 for j in range(k)] for i in range(k)]
        step = _solve(hess, grad)
        if step is None:
            return None
        beta = [b + s for b, s in zip(beta, step)]
        if max(abs(s) for s in step) < 1e-8:
            break
    else:
        return None
    if max(abs(b) for b in beta) > 25:
        return None
    eta = [sum(b * v for b, v in zip(beta, row)) for row in x]
    mu = [1 / (1 + math.exp(-e)) for e in eta]
    hess = [[sum(mi * (1 - mi) * row[i] * row[j] for mi, row in zip(mu, x))
             for j in range(k)] for i in range(k)]
    bread = _inverse(hess)
    if bread is None:
        return None
    meat = [[0.0] * k for _ in range(k)]
    by = {}
    for yi, mi, row, g in zip(y, mu, x, groups):
        s = by.setdefault(g, [0.0] * k)
        for j in range(k):
            s[j] += (yi - mi) * row[j]
    for s in by.values():
        for i in range(k):
            for j in range(k):
                meat[i][j] += s[i] * s[j]
    g = len(by)
    adj = g / (g - 1) if g > 1 else 1.0
    cov = [[adj * sum(bread[i][a] * meat[a][b] * bread[b][j] for a in range(k)
                      for b in range(k)) for j in range(k)] for i in range(k)]
    se = [math.sqrt(max(cov[i][i], 0.0)) for i in range(k)]
    return {"coef": beta, "se": se, "t": [b / s if s else None for b, s in zip(beta, se)],
            "clusters": g}


def calibration(p, y, groups):
    fit = logistic([[1.0, _logit(v)] for v in p], y, groups)
    if fit is None:
        return None
    return {"intercept": fit["coef"][0], "slope": fit["coef"][1],
            "slope_se": fit["se"][1], "intercept_se": fit["se"][0]}


def differential(p1, p2, y, groups):
    """Mean Brier loss of p1 less p2 (negative: p1 better), company-clustered t."""
    d = [(a - b0) ** 2 - (c - b0) ** 2 for a, c, b0 in zip(p1, p2, y)]
    n, mean = len(d), sum(d) / len(d)
    by = {}
    for v, g in zip(d, groups):
        by[g] = by.get(g, 0.0) + (v - mean)
    gcount = len(by)
    var = sum(s * s for s in by.values()) / n ** 2 * (gcount / (gcount - 1) if gcount > 1 else 1)
    se = math.sqrt(var)
    return {"mean": mean, "se": se, "t": mean / se if se else None, "clusters": gcount}


def auc_interval(p, y, groups):
    rng = random.Random(SEED)
    by = {}
    for a, b, g in zip(p, y, groups):
        by.setdefault(g, []).append((a, b))
    keys = sorted(by)
    vals = []
    for _ in range(RESAMPLES):
        pick = [by[rng.choice(keys)] for _ in keys]
        pp = [a for grp in pick for a, _ in grp]
        yy = [b for grp in pick for _, b in grp]
        v = auc(pp, yy)
        if v is not None:
            vals.append(v)
    vals.sort()
    if len(vals) < 100:
        return None
    return [vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]]


def score(p, y, groups) -> dict:
    n = len(y)
    obar = sum(y) / n
    return {"n": n, "met": sum(y), "missed": n - sum(y), "companies": len(set(groups)),
            "brier": brier(p, y), "brier_flat_in_sample": obar * (1 - obar),
            "log_loss": log_loss(p, y), "auc": auc(p, y),
            "auc_interval": auc_interval(p, y, groups),
            "murphy": murphy(p, y), "corp": corp(p, y),
            "calibration": calibration(p, y, groups),
            "mean_forecast": sum(p) / n}


def flat_forecasts(evs: list, key: str) -> None:
    """F0: the mean label of every earlier event, from the 21st event on."""
    seen = []
    for ev in evs:
        y = ev.get(key)
        if y is None:
            ev[f"f0_{key}"] = None
            continue
        earlier = [v for d, v in seen if d < ev["event_date"]]
        ev[f"f0_{key}"] = (sum(earlier) / len(earlier)) if len(earlier) >= FLAT_FROM else None
        seen.append((ev["event_date"], y))


def compare(evs: list, key: str) -> dict:
    """Every registered score on the events where all of F0, F1 and F3 exist."""
    rows = [e for e in evs if e.get(key) is not None and e.get("f1") is not None
            and e.get(f"f0_{key}") is not None and e.get(f"f3_{key}") is not None]
    if len(rows) < 10:
        return {"n": len(rows), "note": "too few events"}
    y = [e[key] for e in rows]
    g = [e["company_id"] for e in rows]
    f0 = [e[f"f0_{key}"] for e in rows]
    f1 = [e["f1"] for e in rows]
    f3 = [e[f"f3_{key}"] for e in rows]
    enc = logistic([[1.0, _logit(a), _logit(b)] for a, b in zip(f1, f3)], y, g)
    return {
        "n": len(rows), "first": rows[0]["event_date"], "last": rows[-1]["event_date"],
        "F0_flat": score(f0, y, g), "F1_book_rate": score(f1, y, g),
        "F3_market_tape": score(f3, y, g),
        "brier_skill_F1_vs_F0": 1 - brier(f1, y) / brier(f0, y),
        "brier_skill_F1_vs_F3": 1 - brier(f1, y) / brier(f3, y),
        "differential_F1_minus_F0": differential(f1, f0, y, g),
        "differential_F1_minus_F3": differential(f1, f3, y, g),
        "encompassing": (None if enc is None else {
            "terms": ["intercept", "logit F1 book", "logit F3 market"],
            "coef": enc["coef"], "se": enc["se"], "t": enc["t"], "clusters": enc["clusters"]}),
    }


def main() -> dict:
    conn = db.get_connection()
    table = PG.transitions()
    evs = events(conn)
    for ev in evs:
        ev["f1"], ev["f1_basis"] = gate_rate(conn, table, ev)
        lv = live(conn, ev)
        ev["live"] = lv
        ev["y_primary"] = L.binary(ev["label"])
        ev["y_sign"] = 1 if ev["sign"] == "positive" else 0
    conn.close()
    out = {"registered": "research/edge/PREREGISTRATION.md", "run": dt.date.today().isoformat(),
           "since": SINCE, "events": len(evs), "populations": {}}
    for phase in (3, 2):
        mine = [e for e in evs if e["phase"] == phase]
        counts = {lab: sum(1 for e in mine if e["label"] == lab)
                  for lab in ("met", "missed", "unclear", "conflict")}
        block = {"events": len(mine), "labels": counts,
                 "reaction_missing": sum(1 for e in mine if e["reaction"] is None),
                 "f1_missing": sum(1 for e in mine if e["f1"] is None)}
        if phase == 3:
            for key in ("y_primary", "y_sign"):
                flat_forecasts(mine, key)
                tape_odds(mine, key)
            block["primary_label"] = compare(mine, "y_primary")
            block["S1_reader_sign"] = compare(mine, "y_sign")
        out["populations"][f"P{phase}"] = block
    lv = [e for e in evs if e["live"]]
    out["populations"]["L"] = {
        "events": len(lv),
        "labels": {lab: sum(1 for e in lv if e["label"] == lab)
                   for lab in ("met", "missed", "unclear", "conflict")},
        "rows": [{"ticker": e["ticker"], "drug": e["drug"], "phase": e["phase"],
                  "event_date": e["event_date"], "label": e["label"],
                  "call_date": e["live"]["call_date"], "F2_p_gate": e["live"]["p_gate"],
                  "F4_p_mkt_book_legs": e["live"]["p_mkt_book_legs"], "F1": e["f1"],
                  "reaction": e["reaction"]} for e in lv],
    }
    out["event_rows"] = [{k: e.get(k) for k in (
        "ticker", "drug", "phase", "event_date", "label", "sign", "reaction", "f1",
        "f1_basis", "f0_y_primary", "f3_y_primary")} for e in evs]
    OUT.write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    res = main()
    p3 = res["populations"]["P3"]
    print(json.dumps({k: v for k, v in p3.items() if k not in ("primary_label", "S1_reader_sign")}))
    print("written", OUT)
