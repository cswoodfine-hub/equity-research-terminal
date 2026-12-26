"""Programmes that share a molecule fail together (roadmap R7, audit W7-19).

Each programme was failed alone: Lilly's "if eloralintide fails" figure left EloraTZP,
eloralintide with tirzepatide, whole, $6.29 a share too high. ``data/molecule_links.csv``
names each combination built on another modelled programme's molecule; a component's
failure takes its combinations, never the reverse, and never a combination already
approved.
"""
from __future__ import annotations

import csv
import functools
import pathlib

DATA = pathlib.Path(__file__).resolve().parent.parent / "data" / "molecule_links.csv"


@functools.lru_cache(maxsize=1)
def rows() -> tuple:
    if not DATA.exists():
        return ()
    with DATA.open(newline="", encoding="utf-8") as handle:
        return tuple(dict(r) for r in csv.DictReader(
            line for line in handle if not line.lstrip().startswith("#")))


def _asset(conn, ticker: str, name: str):
    got = conn.execute(
        """SELECT a.id, a.is_marketed FROM assets a JOIN companies c ON c.id = a.owner_company_id
            WHERE c.ticker = ? AND (LOWER(a.brand_name) = LOWER(?) OR LOWER(a.generic_name) = LOWER(?))
            ORDER BY a.id LIMIT 1""", (ticker, name, name)).fetchone()
    return got


def _approved(conn, asset) -> bool:
    if asset["is_marketed"]:
        return True
    import assumptions
    return (assumptions._decided(conn, asset["id"]) or {}).get("outcome") == "met"


def combinations(conn, asset_id: int) -> list:
    """The asset ids of the unapproved combinations built on ``asset_id``'s molecule."""
    out = []
    for r in rows():
        comp = _asset(conn, r["component_ticker"], r["component"])
        if comp is None or comp["id"] != asset_id:
            continue
        combo = _asset(conn, r["combination_ticker"], r["combination"])
        if combo is not None and not _approved(conn, combo):
            out.append(combo["id"])
    return out


def all_links(conn) -> dict:
    """{component asset id: [unapproved combination asset ids]} for every row resolved."""
    out: dict = {}
    for r in rows():
        comp = _asset(conn, r["component_ticker"], r["component"])
        combo = _asset(conn, r["combination_ticker"], r["combination"])
        if comp is None or combo is None or _approved(conn, combo):
            continue
        out.setdefault(comp["id"], []).append(combo["id"])
    return out
