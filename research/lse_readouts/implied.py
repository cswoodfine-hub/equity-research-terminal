"""What the options priced for each readout: its own move, the odds, the drug's value.

Per event (PREREGISTRATION.md, study 1 and its amendment), from the option trades of the
sessions named, read through London Strategic Edge's options flow:

- **The book's formula.** The last expiry before the news (E1) and the first after it
  (E2), measured at the last session from which E1 still has a session to run (no more
  than ten before the news), through ``event_moves.priced_variance``.
- **Two expiries after.** E2 and the next (E3) at the pre-news close, the diffusive rate
  flat between them.
- **Two outcomes.** On E2's smile at the pre-news close: the share jumps up by u with
  probability q, or down so the mean holds, then diffuses at sigma. Fitted in volatility
  units to the out-of-the-money contracts traded that session; kept where it beats one
  lognormal by an F-test at 5% with six or more strikes between 0.6 and 1.6 times the
  price. q's interval comes from resampling the strikes. (e^u - e^d) is the gap between
  the share's value on success and on failure, as a share of the price.

At-the-money volatility is interpolated in strike between the traded strikes either side
of the price, each strike the mean of its call and put, each contract at its last trade of
the session.

Writes ``STORE/implied.json``.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import random
import sys
from zoneinfo import ZoneInfo

import stats as S
from lse import ROOT, STORE, Client

sys.path.insert(0, str(ROOT / "backend"))
import event_moves  # noqa: E402

NY = ZoneInfo("America/New_York")
MAX_LEAD_SESSIONS = 10
MIN_STRIKES = 6
BOOT = 100


def _close_of(day: str) -> dt.datetime:
    return dt.datetime.combine(dt.date.fromisoformat(day), dt.time(16, 0), NY)


def _years(a: dt.datetime, b: dt.datetime) -> float:
    return (b - a).total_seconds() / (365 * 86400)


def news_time(t: dict, day: str) -> dt.datetime:
    if t.get("status") == "jump":
        return dt.datetime.fromisoformat(t["onset_ny"])
    return dt.datetime.combine(dt.date.fromisoformat(day), dt.time(9, 30), NY)


def trades(client: Client, und: str, day: str, expiry: str, spot_hint: float | None,
           lo: float = 0.3, hi: float = 3.0) -> list:
    filters = {"expiry": expiry}
    if spot_hint:
        filters.update(strike_min=round(spot_hint * lo, 2), strike_max=round(spot_hint * hi, 2))
    return client.flow(und, day, day, **filters) or []


def spot_of(rows: list) -> float | None:
    prices = [r["underlying_price"] for r in rows if r.get("underlying_price")]
    if not prices:
        return None
    tail = sorted(prices[-30:])
    return tail[len(tail) // 2]


def smile(rows: list) -> dict:
    """{strike: {"call": iv, "put": iv}} from each contract's last trade with a volatility."""
    out: dict = {}
    for r in rows:
        if r.get("iv") and r["iv"] > 0.01 and r.get("strike"):
            out.setdefault(float(r["strike"]), {})[r["contract_type"]] = float(r["iv"])
    return out


def atm(sm: dict, spot: float) -> dict | None:
    below = [k for k in sm if k <= spot]
    above = [k for k in sm if k >= spot]
    if not below or not above:
        return None
    lo, hi = max(below), min(above)
    if lo < 0.8 * spot or hi > 1.25 * spot:
        return None

    def at(k):
        v = list(sm[k].values())
        return sum(v) / len(v)
    w = 0.0 if hi == lo else (spot - lo) / (hi - lo)
    iv = at(lo) + w * (at(hi) - at(lo))
    used = list(sm[lo].values()) + (list(sm[hi].values()) if hi != lo else [])
    err = (max(used) - min(used)) / 2 / math.sqrt(len(used)) if len(used) > 1 else None
    return {"iv": iv, "iv_error": err, "strikes": (lo, hi), "quotes": len(used)}


# --- two outcomes ---------------------------------------------------------------------
def _points(sm: dict, spot: float, t: float) -> list:
    pts = []
    for k, sides in sm.items():
        typ = "call" if k >= spot else "put"
        iv = sides.get(typ)
        if iv is None:
            continue
        v = S.vega(spot, k, t, iv)
        if v <= 1e-6:
            continue
        pts.append((k, typ == "call", S.bs(spot, k, t, iv, typ == "call"), v))
    return pts


def _mix(spot, k, t, call, q, u, sig):
    up = math.exp(u)
    if q * up >= 1:
        return None
    d = math.log((1 - q * up) / (1 - q))
    return q * S.bs(spot * up, k, t, sig, call) + (1 - q) * S.bs(spot * math.exp(d), k, t, sig, call)


def _sse_mix(pts, spot, t, q, u, sig):
    total = 0.0
    for k, call, price, v in pts:
        m = _mix(spot, k, t, call, q, u, sig)
        if m is None:
            return 1e9
        total += ((m - price) / v) ** 2
    return total


def _unpack(x):
    q = 1 / (1 + math.exp(-x[0]))
    return q, math.exp(x[1]), math.exp(x[2])


def fit(pts: list, spot: float, t: float, atm_iv: float, starts=None) -> dict | None:
    def f(x):
        q, u, sig = _unpack(x)
        if not (0.02 <= q <= 0.98) or u > 4 or sig > 4:
            return 1e9
        return _sse_mix(pts, spot, t, q, u, sig)
    best = None
    grid = starts or [(q, u, s) for q in (0.2, 0.5, 0.8) for u in (0.1, 0.35, 0.9)
                      for s in (0.5, 0.9)]
    for q0, u0, s0 in grid:
        x0 = [math.log(q0 / (1 - q0)), math.log(u0), math.log(max(0.05, s0 * atm_iv))]
        x, v = S.nelder_mead(f, x0, [0.7, 0.5, 0.4], iters=400)
        if best is None or v < best[1]:
            best = (x, v)
    q, u, sig = _unpack(best[0])
    up = math.exp(u)
    d = math.log((1 - q * up) / (1 - q))
    return {"q": q, "u": u, "d": d, "sigma": sig, "sse": best[1], "x": best[0],
            "gap": up - math.exp(d)}


def lognormal_sse(pts, spot, t, atm_iv):
    best = None
    for s0 in (0.3, 0.6, 1.0, 1.5):
        x, v = S.nelder_mead(lambda x: sum(((S.bs(spot, k, t, math.exp(x[0]), c) - p) / vg) ** 2
                                           for k, c, p, vg in pts),
                             [math.log(max(0.05, s0 * atm_iv * 1.0))], [0.3], iters=200)
        if best is None or v < best:
            best = v
    return best


def two_outcomes(sm: dict, spot: float, t: float, atm_iv: float, seed: int) -> dict:
    pts = _points(sm, spot, t)
    core = sorted({k for k, *_ in pts if 0.6 * spot <= k <= 1.6 * spot})
    out = {"points": len(pts), "core_strikes": len(core)}
    if len(core) < MIN_STRIKES or len(pts) < 5:
        out["why"] = f"{len(core)} strikes between 0.6 and 1.6 times the price"
        return out
    m = fit(pts, spot, t, atm_iv)
    sse0 = lognormal_sse(pts, spot, t, atm_iv)
    n = len(pts)
    if m["sse"] <= 0 or n <= 3:
        f_stat, p = float("inf"), 0.0
    else:
        f_stat = ((sse0 - m["sse"]) / 2) / (m["sse"] / (n - 3))
        p = S.f_sf(f_stat, 2, n - 3)
    out.update({k: m[k] for k in ("q", "u", "d", "sigma", "gap")}, sse=m["sse"],
               sse_lognormal=sse0, f=f_stat, p_value=p, kept=p < 0.05)
    if not out["kept"]:
        # The interval is reported for kept fits only; a fit no better than one
        # lognormal has no q to put an interval on.
        return out
    rng = random.Random(seed)
    qs, gaps = [], []
    q0, u0, s0 = m["q"], math.exp(m["u"]) - 1 or 0.1, m["sigma"] / max(atm_iv, 1e-6)
    for _ in range(BOOT):
        sample = [rng.choice(pts) for _ in pts]
        if len({k for k, *_ in sample}) < 4:
            continue
        b = fit(sample, spot, t, atm_iv, starts=[(min(0.97, max(0.03, q0)), max(0.02, m["u"]),
                                                  max(0.05, m["sigma"] / max(atm_iv, 1e-6)))])
        qs.append(b["q"])
        gaps.append(b["gap"])
    if qs:
        qs.sort()
        gaps.sort()
        out["q_interval"] = (qs[int(0.025 * len(qs))], qs[int(0.975 * len(qs)) - 1])
        out["gap_interval"] = (gaps[int(0.025 * len(gaps))], gaps[int(0.975 * len(gaps)) - 1])
    return out


# --- per event --------------------------------------------------------------------------
def sessions(book: str) -> list[str]:
    import timing
    return timing.sessions(book)


def one(client: Client, e: dict, t: dict, days: list[str], expiries: list[str]) -> dict:
    und = e["underlying"]
    pre = t.get("pre_session")
    news = news_time(t, e["day"])
    out = {"pre_session": pre}
    if not pre or not expiries:
        out["why"] = "no pre-news session or no listed options"
        return out
    after = [x for x in expiries if _close_of(x) > news]
    before = [x for x in expiries if _close_of(x) <= news]
    # Two expiries after, at the pre-news close.
    if len(after) >= 2:
        rows2 = trades(client, und, pre, after[0], None)
        spot = spot_of(rows2)
        if spot:
            sm2 = smile(rows2)
            rows3 = trades(client, und, pre, after[1], spot, 0.5, 2.0)
            a2, a3 = atm(sm2, spot), atm(smile(rows3), spot)
            t2 = _years(_close_of(pre), _close_of(after[0]))
            t3 = _years(_close_of(pre), _close_of(after[1]))
            out.update(spot=spot, e2=after[0], e3=after[1], t2=t2, t3=t3,
                       iv2=a2 and a2["iv"], iv3=a3 and a3["iv"])
            if a2 and a3 and t3 > t2:
                sig2 = (a3["iv"] ** 2 * t3 - a2["iv"] ** 2 * t2) / (t3 - t2)
                var = a2["iv"] ** 2 * t2 - max(sig2, 0.0) * t2
                out["two_after_variance"] = var
                out["two_after_move"] = math.sqrt(var) if var > 0 else 0.0
                out["two_after_base"] = math.sqrt(max(sig2, 0.0))
            if a2:
                out["to_expiry_move"] = a2["iv"] * math.sqrt(t2)
                out["two_outcomes"] = two_outcomes(sm2, spot, t2, a2["iv"], e["id"])
    # The book's formula, from the last session E1 still has one to run.
    if before and after:
        e1 = before[-1]
        live = [d for d in days if d < e1]
        if live:
            as_of = live[-1]
            lead = len([d for d in days if as_of < d <= pre])
            if lead <= MAX_LEAD_SESSIONS:
                r1 = trades(client, und, as_of, e1, None)
                s1 = spot_of(r1)
                r2 = trades(client, und, as_of, after[0], s1, 0.5, 2.0) if s1 else []
                if s1:
                    a1, a2b = atm(smile(r1), s1), atm(smile(r2), s1)
                    out.update(book_as_of=as_of, book_lead_sessions=lead, e1=e1)
                    if a1 and a2b:
                        t1 = _years(_close_of(as_of), _close_of(e1))
                        t2b = _years(_close_of(as_of), _close_of(after[0]))
                        pv = event_moves.priced_variance(
                            {"expiry": dt.date.fromisoformat(e1), "iv": a1["iv"], "t": t1,
                             "iv_error": a1["iv_error"]},
                            {"expiry": dt.date.fromisoformat(after[0]), "iv": a2b["iv"],
                             "t": t2b, "iv_error": a2b["iv_error"]},
                            as_of=dt.date.fromisoformat(as_of))
                        out["book_formula"] = {"variance": pv.get("variance"),
                                               "error": pv.get("error"), "why": pv.get("why"),
                                               "iv1": a1["iv"], "iv2": a2b["iv"],
                                               "t1": t1, "t2": t2b}
                        if pv.get("variance") is not None:
                            out["book_formula_move"] = math.sqrt(max(pv["variance"], 0.0))
            else:
                out["book_formula_why"] = f"E1 expired {lead} sessions before the news"
    return out


def main(book: str):
    client = Client()
    days = sessions(book)
    panel = json.loads((STORE / "panel.json").read_text())
    timing = json.loads((STORE / "timing.json").read_text())
    path = STORE / "implied.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    expiries: dict = {}
    for e in panel:
        key = str(e["id"])
        if key in done:
            continue
        t = timing.get(key) or {}
        und = e["underlying"]
        if und not in expiries:
            status, d = client.json("/v3/pairs", market="us_options", underlying=und, limit=1)
            expiries[und] = (d or {}).get("expiries") or []
        try:
            res = one(client, e, t, days, expiries[und])
        except Exception as exc:                              # noqa: BLE001
            res = {"why": f"{type(exc).__name__}: {exc}"}
        done[key] = res
        path.write_text(json.dumps(done, indent=1, default=str))
        two = res.get("two_outcomes") or {}
        print(e["id"], e["ticker"], e["day"], "move", round(res.get("two_after_move") or 0, 3),
              "book", round(res.get("book_formula_move") or 0, 3),
              "q", round(two.get("q") or 0, 2), "kept", two.get("kept"), res.get("why") or "",
              flush=True)
    print("calls", client.calls)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
