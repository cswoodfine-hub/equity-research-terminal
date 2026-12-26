"""A crowded class against one population: its revenue by year and the share of the
population it holds on drug, beside outside forecasts that never bind (roadmap R5, audit
W3-05). Obesity and the incretins first: the Class view of the Comps tab's indication
landscape, offered where the indication's population has a class (``available``). It sat
under the Universe tab's front page until the owner moved it there on 2026-12-26.

The bound comes from the population, not from a forecast of the class. pool_crowding counts
every drug, marketed or in development, against one pool of US adults with obesity, and
the class total here is what the book's own forecasts come to once it has. An outside
forecast used as the bound would make every member's revenue a broker's figure,
provenance C, the thing R5 removes; so the outside rows (data/class_outside_forecasts.csv)
are drawn beside the total and never applied to it.

Members: every asset with a claim on the group's population (the pipeline claimants, the
paediatric layers' products included) and every marketed product the incumbents register
lists for the group, priced or not. A register row with no sourced price is in the class
total and out of the pool, with the reason; a row marked excluded is in neither. Revenue is
each asset's whole forecast, in dollars at the book's rate: a market total, not a holder's
share. Risked revenue multiplies a pipeline line by its odds; a marketed line is on the
market.

Nothing here computes a value of its own: every figure is a forecast the book already
builds, a solve pool_crowding already runs, or a row of a register with its source.
"""

from __future__ import annotations

import csv
import pathlib

import db
import pool_crowding

GROUP = "obesity"
FIRST_YEAR, LAST_YEAR = 2026, 2040
OUTSIDE = db.BACKEND_DIR.parent / "data" / "class_outside_forecasts.csv"
LABELS = {"obesity": "Obesity and incretins"}


def outside_forecasts(group: str = GROUP, path: pathlib.Path | None = None) -> list[dict]:
    """The outside forecasts of a class, each with its scope, its source and the day it was
    read. Drawn beside the total; never a bound."""
    target = path or OUTSIDE
    if not target.exists():
        return []
    with target.open(newline="", encoding="utf-8") as handle:
        lines = [line for line in handle if line.strip() and not line.startswith("#")]
    out = []
    for row in csv.DictReader(lines):
        if (row.get("group_key") or "").strip() != group:
            continue

        def num(key):
            text = (row.get(key) or "").strip()
            try:
                return float(text) if text else None
            except ValueError:
                return None
        try:
            year = int(row.get("year"))
        except (TypeError, ValueError):
            continue
        out.append({"publisher": row.get("publisher"), "published": row.get("published"),
                    "year": year, "low": num("low_usd_bn"), "base": num("base_usd_bn"),
                    "high": num("high_usd_bn"), "scope": row.get("scope"),
                    "us_treated_pct": num("us_treated_pct"), "url": row.get("url"),
                    "read_on": row.get("read_on"), "note": row.get("note")})
    return out


def available(group: str) -> bool:
    """Whether a population has a class to draw: marketed incumbents on the register or an
    outside forecast for it. Obesity alone, for now; every other population is a landscape
    without a Class view."""
    return bool(outside_forecasts(group)
                or any(r["group_key"] == group for r in pool_crowding.incumbent_rows()))


def for_indication(db_path, indication_id: int) -> dict | None:
    """The class of the population an indication belongs to, or None where it has none."""
    conn = db.get_connection(db_path)
    try:
        if conn.execute("SELECT 1 FROM indications WHERE id = ?", (indication_id,)).fetchone() is None:
            return None
        group = pool_crowding.group_of(conn, indication_id)
    finally:
        conn.close()
    return build(db_path, group) if available(group) else None


def _group_indication(conn, group: str) -> int | None:
    row = conn.execute(
        """SELECT i.id FROM indication_groups g JOIN indications i ON i.name = g.indication_name
            WHERE g.group_key = ? ORDER BY i.id LIMIT 1""", (group,)).fetchone()
    return row["id"] if row else None


def _forecast(conn, asset_id: int) -> dict | None:
    """(years, revenue after LOE, odds, marketed, currency rate) of one asset, as the book
    builds it, or None where it cannot be built."""
    import assumptions
    import forecast
    try:
        built = forecast.build(assumptions.load(conn, asset_id, "base"))
    except Exception:                       # noqa: BLE001 - a member that cannot be built
        return None                         # is listed with its reason, not summed
    return built


def build(db_path=None, group: str = GROUP) -> dict:
    """The class panel's payload: members, revenue by year (marketed, pipeline unrisked and
    risked, and the obesity lines alone), the pool's occupancy by year, and the outside
    forecasts."""
    conn = db.get_connection(db_path)
    try:
        indication = _group_indication(conn, group)
        solve = pool_crowding.group_solve(conn, indication) if indication else None
        claims = pool_crowding.claimants(conn, indication) if indication else []
        register = [r for r in pool_crowding.incumbent_rows() if r["group_key"] == group]
        assets = (solve or {}).get("assets") or []
        pipeline = {(a["asset_id"], a.get("indication_id")): a for a in assets
                    if a.get("kind") != "incumbent"}
        incumbent = {a["asset_id"]: a for a in assets if a.get("kind") == "incumbent"}
        members: dict = {}
        for claim in claims:
            members.setdefault(claim["asset_id"], {"asset_id": claim["asset_id"],
                                                   "name": claim["name"],
                                                   "ticker": claim["ticker"], "kind": "pipeline",
                                                   "label": "obesity", "claims": []})
            got = pipeline.get((claim["asset_id"], claim.get("indication_id"))) or {}
            members[claim["asset_id"]]["claims"].append(
                {"indication": claim["indication"], "pos": claim.get("pos"),
                 "kept": got.get("ratio"), "pooled": got.get("pooled")})
        excluded = []
        for row in register:
            asset_id = pool_crowding.incumbent_asset(conn, row["ticker"], row["brand"])
            entry = {"asset_id": asset_id, "name": row["brand"], "ticker": row["ticker"],
                     "kind": "marketed", "label": row["label"], "price": row["price"],
                     "pool_share": row.get("pool_share", 1.0),
                     "price_basis": row["price_basis"], "price_source": row["price_source"],
                     "note": row["note"]}
            if row["price_basis"] == "excluded":
                excluded.append(entry)
                continue
            if asset_id is None:
                entry["missing"] = "not in the book"
                excluded.append(entry)
                continue
            held = incumbent.get(asset_id)
            entry["in_pool"] = held is not None
            if held is not None:
                entry["patients"] = {y: p for y, p in zip(solve["years"], held.get("stock") or [])
                                     if FIRST_YEAR <= y <= LAST_YEAR}
                entry["kept"] = min(held.get("kept") or [1.0])
            elif row["price"]:
                entry["missing"] = "its forecast cannot be built"
            members[asset_id] = {**members.get(asset_id, {}), **entry}
        years = list(range(FIRST_YEAR, LAST_YEAR + 1))
        totals = {y: {"marketed": 0.0, "pipeline": 0.0, "pipeline_risked": 0.0,
                      "obesity": 0.0, "obesity_risked": 0.0} for y in years}
        rows = []
        for asset_id, m in members.items():
            if asset_id is None:
                continue
            built = _forecast(conn, asset_id)
            usd = pool_crowding._usd_per_unit(conn, asset_id)
            if built is None or not usd:
                m["missing"] = m.get("missing") or "its forecast cannot be built"
                rows.append(m)
                continue
            pos = 1.0 if m["kind"] == "marketed" else float(built.get("pos") or 0.0)
            by_year = {int(y): v * usd for y, v in zip(built["years"], built["revenue_after_loe"])}
            m["pos"] = pos
            # Nought before the forecast starts (not yet selling); none past its last year.
            first_year = min(by_year) if by_year else None
            m["revenue"] = {y: by_year.get(y, 0.0 if first_year is not None and y < first_year
                                           else None) for y in years}
            for y in years:
                v = by_year.get(y) or 0.0
                if m["kind"] == "marketed":
                    totals[y]["marketed"] += v
                else:
                    totals[y]["pipeline"] += v
                    totals[y]["pipeline_risked"] += v * pos
                if m.get("label") == "obesity":
                    totals[y]["obesity"] += v
                    totals[y]["obesity_risked"] += v * pos
            rows.append(m)
        series = [{"year": y, "marketed": totals[y]["marketed"],
                   "pipeline": totals[y]["pipeline"],
                   "pipeline_risked": totals[y]["pipeline_risked"],
                   "unrisked": totals[y]["marketed"] + totals[y]["pipeline"],
                   "risked": totals[y]["marketed"] + totals[y]["pipeline_risked"],
                   "obesity": totals[y]["obesity"], "obesity_risked": totals[y]["obesity_risked"]}
                  for y in years]
        pool = None
        if solve:
            population = solve.get("pool")
            occupancy = []
            for row in solve.get("shared_at_odds") or []:
                if FIRST_YEAR <= row["year"] <= LAST_YEAR:
                    occupancy.append({"year": row["year"], "incumbents": row.get("incumbents"),
                                      "pipeline": (row.get("treated") or 0.0)
                                      - (row.get("incumbents") or 0.0),
                                      "untreated": row.get("untreated"),
                                      "share": ((row.get("treated") or 0.0) / population
                                                if population else None)})
            pool = {"population": population, "indication": (claims[0]["indication"]
                                                             if claims else None),
                    "conserved": solve.get("conserved"),
                    "rationed_years": solve.get("rationed_years"), "by_year": occupancy}
        as_of = conn.execute("SELECT MAX(started_at) FROM refresh_runs").fetchone()[0] \
            if _has_table(conn, "refresh_runs") else None
    finally:
        conn.close()
    rows.sort(key=lambda m: (m["kind"] != "marketed", -(((m.get("revenue") or {}).get(2035))
                                                        or 0.0), m.get("ticker") or ""))
    return {"group": group, "label": LABELS.get(group, group), "years": years,
            "series": series, "members": rows, "excluded": excluded, "pool": pool,
            "outside": outside_forecasts(group), "as_of": as_of,
            "basis": ("each member's whole forecast in dollars at the book's rate; risked "
                      "multiplies a pipeline line by its odds. The outside forecasts are "
                      "drawn beside the total and never bound it")}


def _has_table(conn, name: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                        (name,)).fetchone() is not None
