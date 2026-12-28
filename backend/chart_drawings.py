"""The lines, levels, zones and notes a reader has drawn on a company's price chart, kept
on this machine.

A drawing is the reader's own mark and nothing the book computes, so it is kept the way
the Trading tab's boards are (``desk_layout``): one JSON file under ``backend/cache/``,
outside ``data/`` and the database, where a save moves no stamp and no value is worked out
again for it. Each point is a time in minutes and a price, so a mark holds its place at
every time frame.

What comes in is checked for shape and nothing is repaired: a mark that is not one of the
kinds below, or that carries a point that is not two finite numbers, is left out.
"""

from __future__ import annotations

import json
import math
import os
import re
from pathlib import Path

import db

# kind -> how many points it is made of
KINDS = {"line": (2, 2), "level": (1, 1), "zone": (2, 2), "measure": (2, 2), "note": (1, 1),
         "pen": (2, 600)}
MAX_DRAWINGS = 200               # per company
MAX_NOTE = 60
_TICKER = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}$")
_COLOUR = re.compile(r"^#[0-9A-Fa-f]{6}$")


def path() -> Path:
    """Where the drawings are kept. ``ER_TOOL_DRAWINGS`` moves it, for a test or a copy."""
    return Path(os.getenv("ER_TOOL_DRAWINGS") or db.BACKEND_DIR / "cache" / "price_drawings.json")


def _number(value) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and abs(value) < 1e12)


def clean(drawings) -> list[dict]:
    """The drawings reduced to their shape, those that are not drawings left out."""
    out = []
    for raw in drawings if isinstance(drawings, list) else ():
        if not isinstance(raw, dict) or raw.get("k") not in KINDS:
            continue
        least, most = KINDS[raw["k"]]
        points = raw.get("p")
        if (not isinstance(points, list) or not least <= len(points) <= most
                or not all(isinstance(p, list) and len(p) == 2 and all(map(_number, p))
                           for p in points)):
            continue
        if not isinstance(raw.get("c"), str) or not _COLOUR.match(raw["c"]):
            continue
        entry = {"k": raw["k"], "c": raw["c"], "p": [[round(t, 3), round(v, 6)] for t, v in points]}
        if raw["k"] == "note":
            words = " ".join(str(raw.get("s") or "").split())[:MAX_NOTE]
            if not words:
                continue
            entry["s"] = words
        out.append(entry)
        if len(out) >= MAX_DRAWINGS:
            break
    return out


def _held() -> tuple[dict, str | None]:
    try:
        got = json.loads(path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}, None
    except (OSError, ValueError) as exc:
        return {}, f"the saved drawings could not be read: {exc}"
    companies = got.get("companies") if isinstance(got, dict) else None
    return (companies if isinstance(companies, dict) else {}), None


def load(ticker: str) -> dict:
    """{"ticker", "drawings": [...], "problem": why or None}. A file that cannot be read is
    no drawings and the reason, and it is left as it is."""
    companies, problem = _held()
    return {"ticker": ticker.upper(), "drawings": clean(companies.get(ticker.upper())),
            "problem": problem}


def save(ticker: str, drawings) -> dict:
    """Keep one company's drawings in place of the ones it had. No other company's move."""
    ticker = str(ticker or "").upper()
    if not _TICKER.match(ticker):
        return {"ok": False, "reason": "That is not a ticker."}
    if not isinstance(drawings, list):
        return {"ok": False, "reason": "That is not a list of drawings."}
    companies, problem = _held()
    if problem:
        return {"ok": False, "reason": problem}
    kept = clean(drawings)
    if kept:
        companies[ticker] = kept
    else:
        companies.pop(ticker, None)
    file = path()
    try:
        # The whole file at once, by way of a second beside it, so a write cut short leaves
        # the drawings as they were.
        file.parent.mkdir(parents=True, exist_ok=True)
        spare = file.with_name(file.name + ".writing")
        spare.write_text(json.dumps({"version": 1, "companies": companies}, sort_keys=True),
                         encoding="utf-8")
        os.replace(spare, file)
    except OSError as exc:
        return {"ok": False, "reason": f"the drawings could not be written: {exc}"}
    return {"ok": True, **load(ticker)}
