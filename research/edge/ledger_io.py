"""What the edge scripts share: the committed record as the scheduled run left it, and an
append that writes a row only when its figures have changed.

The record. The scheduled run commits ``data/history`` to ``main`` each day, while this
checkout may sit on a working branch days behind it, so ``history`` reads
``origin/main``'s copy (as fetched; ``git fetch`` is the runner's job) and falls back to
the working copy where git has none.

The cut. A forecast counts for an event only where it was logged strictly before the day
of the event, as ``call_log`` dates it: the day the company or the regulator said so,
never the day the book resolved the row or last changed it, which can follow by days or,
for a result the book caught up with late, by months. ``outcomes`` and ``in_force`` are
that rule for every scorer here. Until 2026-12-27 step 5 cut at the resolution's time and
step 10b at the catalyst's last change, so a row logged after the news and before the
book caught up counted as a forecast of it: 8 of 14 scored rows differed between the two
cuts on the record to 26 December (accuracy swarm, finding SC-5).

The append. A ledger row stands for its key (a gate, a company) from the day it is
written until a later row replaces it, so a gate's figures on any day are its newest row
on or before that day. Writing every gate every day would add about 240 KB a day across
the four ledgers and say nothing new; ``append_changed`` writes a row only for a key not
yet on the ledger or whose compared fields differ from its newest row.
"""

from __future__ import annotations

import json
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent


def history_text(name: str) -> str:
    path = f"data/history/{name}"
    try:
        got = subprocess.run(["git", "show", f"origin/main:{path}"], cwd=ROOT,
                             capture_output=True, text=True, timeout=120)
        if got.returncode == 0 and got.stdout.strip():
            return got.stdout
    except (OSError, subprocess.SubprocessError):
        pass
    return (ROOT / path).read_text()


def history(name: str) -> list:
    return [json.loads(l) for l in history_text(name).splitlines() if l.strip()]


def outcomes(conn) -> dict:
    """{catalyst id: what became of it}: each catalyst's standing met or missed
    resolution with the day the market knew (``date``), whether it passed, and for a
    result read from the registry the trial's own due date, after which a row is no
    forecast (``late``). ``call_log._gate_outcomes``, which the track record scores on:
    a resolution with no event day dates nothing and is not here."""
    import call_log
    return {o["catalyst_id"]: o for o in call_log._gate_outcomes(conn)}


def in_force(rows: list, outcome: dict, day_key: str = "run") -> dict | None:
    """The forecast in force for an event: the newest of ``rows`` logged strictly before
    the day of the event (and before the trial's due date, for a registry-read result).
    None where no row was logged in time, and the event then scores nothing."""
    import call_log
    before = [r for r in rows
              if call_log._before({"as_of": str(r.get(day_key) or "")[:10]}, outcome)]
    return max(before, key=lambda r: str(r.get(day_key))) if before else None


def newest_by_key(path: pathlib.Path, key: str) -> dict:
    out: dict = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                out[row.get(key)] = row
    return out


def write_once(path: pathlib.Path, text: str) -> bool:
    """Write a dated summary only where none is on file. A summary named for a registered
    run (legs_2026-12-07.json, lenses_2026-12-07.json) is that run's figures, cited by its
    note; the daily run used to write over it every morning, so the working copy read the
    newest run under the registered date. A later run's rows are on the ledger."""
    if path.exists():
        return False
    path.write_text(text)
    return True


def _same(a: dict, b: dict, compare, ignore) -> bool:
    fields = compare if compare is not None else (set(a) | set(b)) - set(ignore)
    return all(a.get(f) == b.get(f) for f in fields)


def append_changed(path: pathlib.Path, rows: list, key: str, compare=None,
                   ignore=("run", "call_as_of", "call_day")) -> int:
    """Append each row whose key is new to the ledger or whose ``compare`` fields (all but
    ``ignore`` where ``compare`` is None) differ from that key's newest row. Rows are
    JSON-normalised before comparing, so a float that round-trips compares equal."""
    last = newest_by_key(path, key)
    written = 0
    with open(path, "a") as fh:
        for row in rows:
            row = json.loads(json.dumps(row, default=float))
            old = last.get(row.get(key))
            if old is not None and _same(row, old, compare, ignore):
                continue
            fh.write(json.dumps(row) + "\n")
            last[row.get(key)] = row
            written += 1
    return written
