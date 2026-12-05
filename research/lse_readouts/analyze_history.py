"""Study 5, described: how the priced move builds into an event.

Reads ``STORE/history.json`` (history.py) and writes ``STORE/results_history.json``.
Descriptive only, as registered: no test, no rule. For each past event with a series, the
at-the-money volatility and the one standard deviation move on each session before it,
as a ratio of the same figure on the last session before the event, by sessions to go;
and the coverage, past and pending.
"""

from __future__ import annotations

import json

import stats as S
from lse import STORE

BUCKETS = ((1, 1), (2, 5), (6, 10), (11, 20), (21, 40), (41, 60))


def main():
    hist = json.loads((STORE / "history.json").read_text())
    out = {"past": {}, "pending": {}}
    by_bucket = {f"{a}-{b}": {"iv": [], "move": []} for a, b in BUCKETS}
    ramps, lengths = [], []
    for key, h in hist.items():
        kind = key.split(":")[0]
        rows = h["rows"] if isinstance(h.get("rows"), list) else []
        part = out["past" if kind == "event" else "pending"]
        part["gates"] = part.get("gates", 0) + 1
        part["with_series"] = part.get("with_series", 0) + (1 if rows else 0)
        part["errors"] = part.get("errors", 0) + (0 if isinstance(h.get("rows"), list) else 1)
        if kind != "event" or len(rows) < 2:
            continue
        lengths.append(len(rows))
        last = rows[-1]
        if last["iv"] <= 0 or last["move"] <= 0:
            continue
        for back, r in enumerate(reversed(rows), start=1):
            for a, b in BUCKETS:
                if a <= back <= b:
                    by_bucket[f"{a}-{b}"]["iv"].append(r["iv"] / last["iv"])
                    by_bucket[f"{a}-{b}"]["move"].append(r["move"] / last["move"])
        early = [r for r in rows[:-1] if len(rows) - rows.index(r) >= 20]
        if early and early[-1]["expiry"] == last["expiry"]:
            ramps.append(last["iv"] / early[-1]["iv"])
    out["past"]["sessions_per_series_median"] = S.median(lengths) if lengths else None
    out["by_sessions_before"] = {
        k: {"n": len(v["iv"]), "iv_ratio_median": S.median(v["iv"]) if v["iv"] else None,
            "move_ratio_median": S.median(v["move"]) if v["move"] else None}
        for k, v in by_bucket.items()}
    out["iv_ramp_20_sessions_same_expiry"] = {
        "n": len(ramps), "median": S.median(ramps) if ramps else None,
        "share_rising": sum(1 for x in ramps if x > 1) / len(ramps) if ramps else None}
    (STORE / "results_history.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
