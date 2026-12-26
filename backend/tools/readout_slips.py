"""How often a study's primary completion slips a year, on the book's own registry record.

The approval tree's readout branch (forecast.readout_slip, roadmap R7) needs the chance
that a readout an unlaunched drug's launch waits on comes a year or more late. The book
has snapshotted every registry study it follows since 2026-07-18, so the rate is read
from that record and not assumed (the audit's tree took 0.20 with no source).

Method, registered with the analyst on 2026-12-24: for each study, its consecutive
snapshots are intervals; an interval counts as time at risk where the study was
recruiting, active or not yet recruiting and its primary completion was still ahead;
a slip is an interval over which the date moved 365 days or more later. The rate is
slips over trial-years at risk, by the phase the study first reported, Phase 2/3 counted
with Phase 3; its 95% interval is the normal approximation to a Poisson count.

    backend/.venv/bin/python backend/tools/readout_slips.py --db <copy of a book>

prints the rows of data/readout_slips.csv. Write them only after reading them.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import math
import sqlite3

ACTIVE = ("RECRUITING", "ACTIVE_NOT_RECRUITING", "NOT_YET_RECRUITING",
          "ENROLLING_BY_INVITATION")
GROUPS = {"Phase 3": ("phase 3", "phase 2/3", "phase3", "phase2/phase3", "phase2, phase3"),
          "Phase 2": ("phase 2", "phase2")}
SLIP_DAYS = 365


def _day(text):
    if not text:
        return None
    text = str(text)[:10]
    if len(text) == 7:
        text += "-15"
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        return None


def measure(conn, end: dt.date | None = None) -> list:
    series = collections.defaultdict(list)
    for key, captured, payload in conn.execute(
            "SELECT entity_key, captured_at, payload FROM snapshots WHERE entity_type = 'trial'"
            " ORDER BY entity_key, captured_at"):
        try:
            p = json.loads(payload)
        except (TypeError, ValueError):
            continue
        series[key].append((_day(captured), str(p.get("phase") or ""),
                            str(p.get("overall_status") or ""),
                            _day(p.get("primary_completion_date"))))
    last = max((s[-1][0] for s in series.values() if s and s[-1][0]), default=None)
    end = end or last
    first = min((s[0][0] for s in series.values() if s and s[0][0]), default=None)
    out = []
    for group, phases in GROUPS.items():
        exposure, slips, studies = 0.0, 0, 0
        for snaps in series.values():
            if snaps[0][1].strip().lower() not in phases:
                continue
            studies += 1
            for (d0, _p, status, p0), (d1, _q, _s, p1) in zip(
                    snaps, snaps[1:] + [(end, None, None, None)]):
                status = status.upper().replace(" ", "_").replace(",", "")
                if d0 is None or p0 is None or p0 <= d0 or status not in ACTIVE:
                    continue
                exposure += ((d1 or end) - d0).days / 365.25
                if p1 and d1 and d1 < end and (p1 - p0).days >= SLIP_DAYS:
                    slips += 1
        rate = slips / exposure if exposure else 0.0
        half = 1.96 * math.sqrt(slips) / exposure if exposure else 0.0
        out.append({"phase": group, "rate_per_year": round(rate, 4), "slips": slips,
                    "trial_years": round(exposure, 1), "studies": studies,
                    "low": round(max(0.0, rate - half), 4), "high": round(rate + half, 4),
                    "window_from": first.isoformat() if first else None,
                    "window_to": end.isoformat() if end else None})
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--db", required=True)
    args = ap.parse_args()
    # A copy of a book, read as it stands: nothing is written to it.
    conn = sqlite3.connect(f"file:{args.db}?immutable=1", uri=True)
    for row in measure(conn):
        print(",".join(str(row[k]) for k in ("phase", "rate_per_year", "slips", "trial_years",
                                             "studies", "low", "high", "window_from",
                                             "window_to")))


if __name__ == "__main__":
    main()
