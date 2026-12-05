"""Option trading before the news: the leak diagnostic (PREREGISTRATION.md, study 2).

For each event, every option trade of at least ``MIN_PREMIUM`` in contracts expiring
within ``MAX_DTE`` days, over the 25 sessions before the news, summed by session into call
and put premium. The pre-window is the last five sessions, the baseline the twenty
before them. The same is read for placebo windows: for each event, ``PLACEBOS`` windows of
the same company ending on sessions drawn at random at least ``CLEAR`` sessions from any of
its panel events and inside the span the option data covers.

Nothing here is a trading rule: the news day is known only afterwards.

Writes ``STORE/flow.json``: per event and per placebo, the daily sums.
"""

from __future__ import annotations

import json
import random
import sys

from lse import ROOT, STORE, Client

MIN_PREMIUM = 5000
MAX_DTE = 60
PRE, BASE = 5, 20
PLACEBOS = 2
CLEAR = 30
FIRST_SESSION = "2024-07-15"


def window(days: list[str], end: str) -> list[str] | None:
    i = days.index(end) if end in days else None
    if i is None or i < PRE + BASE - 1:
        return None
    return days[i - PRE - BASE + 1: i + 1]


def sums(client: Client, und: str, span: list[str]) -> dict | None:
    rows = client.flow(und, span[0], span[-1], min_premium=MIN_PREMIUM, max_dte=MAX_DTE)
    if rows is None:
        return None
    out = {d: {"call": 0.0, "put": 0.0, "n": 0} for d in span}
    for r in rows:
        d = (r.get("ts") or "")[:10]
        if d in out:
            out[d][r["contract_type"]] += float(r.get("premium") or 0)
            out[d]["n"] += 1
    return out


def main(book: str):
    import timing
    client = Client()
    days = timing.sessions(book)
    days = [d for d in days if d >= FIRST_SESSION]
    panel = json.loads((STORE / "panel.json").read_text())
    tim = json.loads((STORE / "timing.json").read_text())
    path = STORE / "flow.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    by_company: dict = {}
    for e in panel:
        t = tim.get(str(e["id"])) or {}
        if t.get("pre_session"):
            by_company.setdefault(e["company_id"], []).append(t["pre_session"])
    rng = random.Random(2026)
    for e in panel:
        key = str(e["id"])
        if key in done:
            continue
        t = tim.get(key) or {}
        rec = {"pre_session": t.get("pre_session"), "event": None, "placebos": []}
        span = window(days, t.get("pre_session")) if t.get("pre_session") else None
        if span:
            rec["event"] = sums(client, e["underlying"], span)
            busy = {days.index(d) for d in by_company.get(e["company_id"], []) if d in days}
            pool = [i for i in range(PRE + BASE, len(days) - 1)
                    if all(abs(i - b) >= CLEAR for b in busy)]
            for i in rng.sample(pool, min(PLACEBOS, len(pool))):
                w = days[i - PRE - BASE + 1: i + 1]
                rec["placebos"].append({"end": days[i], "sums": sums(client, e["underlying"], w)})
        done[key] = rec
        path.write_text(json.dumps(done))
        n = sum(v["n"] for v in (rec["event"] or {}).values())
        print(e["id"], e["ticker"], t.get("pre_session"), "trades", n, flush=True)
    print("calls", client.calls)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "backend" / "er_tool.db"))
