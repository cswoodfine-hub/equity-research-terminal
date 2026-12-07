"""Step 10c: the give-back after met readouts, split by an offering (PREREGISTRATION.md).

The events of readout_positive_lag (study 7's panel: met, the share up over the reaction),
each marked by whether the company filed a 424B4 or 424B5 prospectus on EDGAR from the
reaction session to 30 calendar days after it. Each group measured by signal_test.measure
at 63 sessions, underperform, against XBI and a same-day placebo, after one spread a round
trip; and the difference in mean excess over XBI with a company-clustered t.

The prospectus dates are public and cached in research/edge/offerings_424b.json. The
events' timing comes from London Strategic Edge data, so the per-event rows stay in the
local store; only the counts and aggregates are written here.

    backend/.venv/bin/python research/edge/offering_split.py
"""

from __future__ import annotations

import datetime as dt
import json
import pathlib
import statistics
import sys
import time
import urllib.error
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "research" / "lse_readouts"))

import benchmark_series  # noqa: E402
import db  # noqa: E402
import signal_test as T  # noqa: E402

STORE = pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens" / "lse"
CACHE = HERE / "offerings_424b.json"
SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FORMS = ("424B4", "424B5")
WINDOW_DAYS = 30
HORIZON = 63
PAUSE_S = 0.2                      # well under EDGAR's ten requests a second


def _get(url: str) -> dict:
    import contact
    req = urllib.request.Request(url, headers={"User-Agent": contact.user_agent()})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def prospectus_dates(submissions: dict) -> list[str]:
    """Filing dates of 424B4 and 424B5 forms in EDGAR's recent list, oldest first."""
    recent = ((submissions or {}).get("filings") or {}).get("recent") or {}
    forms, days = recent.get("form") or [], recent.get("filingDate") or []
    return sorted({d for f, d in zip(forms, days) if f in FORMS})


def fetch(conn, refresh: bool = False) -> dict:
    """{company_id: [dates]} from EDGAR, cached; a company EDGAR does not answer for is
    listed under "missing" rather than read as having no offering."""
    if CACHE.exists() and not refresh:
        return json.loads(CACHE.read_text())
    out = {"fetched": dt.date.today().isoformat(), "forms": list(FORMS), "companies": {},
           "missing": []}
    for cid, ticker, cik in conn.execute(
            "SELECT id, ticker, cik FROM companies WHERE cik IS NOT NULL ORDER BY ticker"):
        try:
            got = _get(SUBMISSIONS.format(cik=int(cik)))
            out["companies"][str(cid)] = {"ticker": ticker, "dates": prospectus_dates(got)}
        except (urllib.error.URLError, ValueError, TimeoutError) as exc:
            out["missing"].append({"ticker": ticker, "why": str(exc)[:120]})
        time.sleep(PAUSE_S)
    CACHE.write_text(json.dumps(out, indent=1))
    return out


def offered_after(dates: list[str], day: str, window: int = WINDOW_DAYS) -> bool:
    end = (dt.date.fromisoformat(day) + dt.timedelta(days=window)).isoformat()
    return any(day <= d <= end for d in dates)


def clustered_t(rows: list[dict], key: str = "v") -> float | None:
    by: dict = {}
    for r in rows:
        by.setdefault(r["company_id"], []).append(r[key])
    means = [statistics.mean(v) for v in by.values()]
    if len(means) < 3:
        return None
    sd = statistics.stdev(means)
    return statistics.mean(means) / (sd / len(means) ** 0.5) if sd else None


def difference_t(a: list[dict], b: list[dict]) -> float | None:
    """Welch's t on company means: the offering group's mean excess less the other's."""
    def means(rows):
        by: dict = {}
        for r in rows:
            by.setdefault(r["company_id"], []).append(r["v"])
        return [statistics.mean(v) for v in by.values()]
    ma, mb = means(a), means(b)
    if len(ma) < 3 or len(mb) < 3:
        return None
    se = (statistics.variance(ma) / len(ma) + statistics.variance(mb) / len(mb)) ** 0.5
    return (statistics.mean(ma) - statistics.mean(mb)) / se if se else None


def main() -> dict:
    import drift
    conn = db.get_connection()
    offerings = fetch(conn)
    prices = T.load_prices(conn)
    bars = benchmark_series.series(conn)
    conn.close()
    bench = ([d for d, _ in bars], [c for _, c in bars])
    panel = json.loads((STORE / "panel.json").read_text())
    tim = json.loads((STORE / "timing.json").read_text())
    events = []
    for e in panel:
        t = tim.get(str(e["id"])) or {}
        pre, post = t.get("pre_session"), t.get("react_session")
        if e["outcome"] != "met" or not pre or not post:
            continue
        r = drift.reaction(prices, bench, e["company_id"], pre, post)
        if r is None or r <= 0:
            continue
        info = offerings["companies"].get(str(e["company_id"]))
        events.append({"company_id": e["company_id"], "ticker": e["ticker"], "day": post,
                       "known": info is not None,
                       "offered": bool(info) and offered_after(info["dates"], post)})
    groups = {"offering": [e for e in events if e["offered"]],
              "no offering": [e for e in events if e["known"] and not e["offered"]],
              "unknown": [e for e in events if not e["known"]]}
    out = {"registered": "research/edge/PREREGISTRATION.md, step 10c",
           "run": dt.date.today().isoformat(), "forms": list(FORMS),
           "window_days": WINDOW_DAYS, "horizon": HORIZON, "events": len(events),
           "groups": {}, "missing_companies": offerings.get("missing", [])}
    values: dict = {}
    for name, ev in groups.items():
        m = T.measure(prices, bench, [{"company_id": e["company_id"], "day": e["day"]}
                                      for e in ev], side="underperform", horizon=HORIZON,
                      basis="searched", written="2026-12-05")
        vals = []
        for e in ev:
            s = prices.get(e["company_id"])
            v = T.forward(s, bench, e["day"], HORIZON) if s else None
            if v is not None:
                vals.append({"company_id": e["company_id"], "v": v})
        values[name] = vals
        out["groups"][name] = {
            "events": len(ev), "companies": len({e["company_id"] for e in ev}),
            "with_63_sessions": len(vals),
            "mean_against_xbi": statistics.mean([v["v"] for v in vals]) if vals else None,
            "median_against_xbi": statistics.median([v["v"] for v in vals]) if vals else None,
            "t_by_company": clustered_t(vals),
            "harness": {k: m.get(k) for k in ("measured", "median_against_xbi",
                                              "over_placebo_net", "verdict", "dropped")}}
    out["difference_t"] = difference_t(values["offering"], values["no offering"])
    out["difference_mean"] = (
        statistics.mean([v["v"] for v in values["offering"]])
        - statistics.mean([v["v"] for v in values["no offering"]])
        if values["offering"] and values["no offering"] else None)
    (STORE / "offering_split_events.json").write_text(json.dumps(events, indent=1))
    (HERE / f"offering_split_{out['run']}.json").write_text(
        json.dumps(out, indent=1, default=float))
    return out


if __name__ == "__main__":
    res = main()
    for name, g in res["groups"].items():
        net = (g["harness"].get("over_placebo_net") or {})
        print(f"{name:12} events {g['events']:3} companies {g['companies']:3} "
              f"63s {g['with_63_sessions']:3} mean {g['mean_against_xbi']} "
              f"median {g['median_against_xbi']} t_co {g['t_by_company']} | net mean "
              f"{net.get('mean')} t_month {net.get('t_by_month')} t_co {net.get('t_by_company')}")
    print("difference", res["difference_mean"], "t", res["difference_t"],
          "missing", len(res["missing_companies"]))
