"""What a company's research costs and returns, where that has been worked out for the company
itself (``data/research_view.csv``).

Two things the shared rules cannot see for a large company with a named pipeline:

- **named_trials**: what it spends a year on studies of medicines whose sales are in the
  forecast already. Each pipeline asset is charged its own remaining stages (dev_costs.py), and
  a product on sale nothing, so for Bristol that came to $0.5bn in all where the audit of 31
  December 2026 put it at $5.3bn in 2026 alone. The rest was read as research that buys new
  launches, and credited with them, though the sales it buys were counted on the assets.
- **research_return**: what a dollar spent on research with no named medicine earns back, both
  sides after tax at today's value. The launch rate gives Bristol about 120 cents; the
  audit's three valuations and review gave 76.

Both are estimates and are said to be on the page. A company with no rows reads as it did."""

from __future__ import annotations

import csv
import functools
import pathlib

PATH = pathlib.Path(__file__).resolve().parent.parent / "data" / "research_view.csv"
KEYS = ("named_trials", "research_return")


@functools.lru_cache(maxsize=4)
def _read(path: str, _stamp: float) -> dict:
    out: dict = {}
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(line for line in handle if not line.startswith("#")):
            key = row["key"].strip()
            if key not in KEYS:
                raise ValueError(f"'{key}' is not something data/research_view.csv carries")
            entry = out.setdefault(row["ticker"].strip().upper(), {
                "named_trials": {}, "research_return": None, "as_of": row["as_of"].strip(),
                "basis": {}})
            if key == "named_trials":
                entry[key][int(row["year"])] = float(row["value"])
            else:
                entry[key] = float(row["value"])
            if row["source"].strip():
                entry["basis"].setdefault(key, row["source"].strip())
    return out


def for_company(ticker, path=None) -> dict | None:
    file = pathlib.Path(path or PATH)
    if not file.exists():
        return None
    return _read(str(file), file.stat().st_mtime).get((ticker or "").upper())


def uncharged(view: dict | None, development: dict) -> dict:
    """{year: the named trials' cost no asset carries}: the year's figure less what the
    assets' own remaining stages charge, never below nil."""
    held = (view or {}).get("named_trials") or {}
    gaps = {y: cost - (development.get(y) or 0.0) for y, cost in held.items()}
    return {y: gap for y, gap in gaps.items() if gap > 0.0}


def said(view: dict | None, *, spend: float, named: float, worth: float | None,
         scale: float | None) -> str | None:
    """The sentence every page prints beside the research line, so an estimate is never read
    as a filed figure: what was judged, and what the book's own rule would have given."""
    if not view or not (named or scale):
        return None
    parts = []
    if named and spend:
        parts.append(f"{named / spend:.0%} of the spend is studies of medicines already in "
                     "the forecast, which buy no new launch")
    if scale:
        parts.append(f"each dollar of the rest is taken to earn back {worth * 100:.0f} cents, "
                     f"where the launch rate alone would give {worth / scale * 100:.0f}")
    return (f"A judgement of the independent audit of {view['as_of']}, not a filed figure: "
            + ", and ".join(parts))
