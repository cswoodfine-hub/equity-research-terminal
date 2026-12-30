"""The studies an FDA clinical hold has stopped, so the calendar does not date them as if they ran.

The registry is told of a hold late or never: every RESET study read recruiting a week after
the FDA stopped them all, with a completion date set before anyone died. The company's filing
says it the day it happens. ``data/clinical_holds.csv`` holds one row a study with the
filing's words, and ``in_force`` is what the calendar reads.

Display only. A hold's effect on an asset's odds is a judgement stated in the asset's seed.
"""

from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "clinical_holds.csv"


def rows(path: Path | None = None) -> list[dict]:
    """The register's rows, comments skipped. A missing file is an empty register."""
    source = Path(path or CSV_PATH)
    if not source.exists():
        return []
    with source.open(newline="", encoding="utf-8") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    return [r for r in csv.DictReader(lines) if (r.get("nct_id") or "").strip()]


def in_force(today: dt.date | None = None, path: Path | None = None) -> dict:
    """{study: its row} for each study on hold on the day."""
    day = (today or dt.date.today()).isoformat()
    return {r["nct_id"]: r for r in rows(path)
            if r["placed_on"] <= day and not ((r.get("lifted_on") or "") and r["lifted_on"] <= day)}


def words(row: dict) -> str:
    """"On FDA clinical hold since 22 Dec 2026"."""
    day = dt.date.fromisoformat(row["placed_on"])
    return f"On FDA clinical hold since {day.day} {day:%b %Y}"
