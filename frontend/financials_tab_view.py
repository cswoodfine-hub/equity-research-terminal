"""What the Financials tab's frame is given, built from the API's answers. Pure.

The drawing is ``components/financials``. The figures are the statements as filed, the
periods ``business.prepare`` already works out for the older figure, and the terminal's own
reads of the report, the cash, the runway and the street: nothing here values anything.
Periods run oldest first, which is the order they are drawn in.
"""

from __future__ import annotations

import business

STATEMENTS = ("income", "balance", "cashflow")
ENGINES = ("pharma", "biotech", "cellgene")


def basis(built: dict, wanted: str, reports: dict) -> dict | None:
    """One basis, or None where the filer has none: ``st`` the three statements, ``s`` each
    period with the series the chart stacks, ``f`` the filing behind each period."""
    if not built or built.get("basis") != wanted:
        return None
    if wanted == "quarterly" and not built.get("has_interim"):
        return None
    held = built.get("statements") or {}
    out, ends = {"st": {}}, set()
    for name in STATEMENTS:
        block = held.get(name) or {}
        periods = list(reversed(block.get("periods") or []))
        ends.update(p["period_end"] for p in periods)
        lines = []
        for line in block.get("lines") or []:
            cells = list(reversed(line["cells"]))
            if any(c["value"] is not None for c in cells):
                lines.append([line["key"], line["label"], line["unit"], line["role"],
                              [c["value"] for c in cells], [1 if c["derived"] else 0 for c in cells],
                              line.get("note") or ""])
        out["st"][name] = {
            "p": [[p["label"], p["period_end"], p.get("months")] for p in periods],
            "base": list(reversed((block.get("base") or {}).get("values") or [])), "l": lines}
    if not ends:
        return None
    out["s"] = [{k: v for k, v in row.items() if v is not None}
                for row in business.prepare(held, built.get("trend"))["periods"]]
    out["f"] = {end: [r["form"], r["filed"], r["url"]] for end, r in (reports or {}).items()
                if end in ends and str(r.get("url") or "").startswith("https://")}
    return out


def products(held: dict) -> dict:
    return {key: {"label": block["label"], "prev": block["prev"], "end": block.get("end"),
                  "cols": block["columns"],
                  "rows": [{"n": r["name"], "v": r["value"], "was": r["was"], "run": r["run"],
                            "u": r["unit"], "src": r["source"] or "", "note": r["note"]}
                           for r in block["rows"]]}
            for key, block in (held or {}).items() if block.get("rows")}


def year(held: dict | None) -> dict | None:
    """The year so far: ``fy`` the last full year, ``now`` and ``ago`` the same months."""
    if not held or not held.get("full"):
        return None
    pack = lambda r: ({"e": r["end"], "m": r["months"], "y": r["year"], "v": r["value"]}
                      if r else None)
    return {"fy": pack(held["full"]), "now": pack(held.get("now")), "ago": pack(held.get("ago")),
            "qs": held.get("quarters") or []}


def payload(quarterly: dict, annual: dict, extra: dict, report: dict, cash: dict, run: dict,
            failed: list | None = None) -> dict:
    """Everything the frame draws for one company. A read that failed is an empty dict here
    and is named in ``failed``, so its panel says so rather than reading as no data."""
    reports = extra.get("reports") or {}
    group = extra.get("group") or {}
    engine = group.get("engine")
    built = annual or quarterly or {}
    clinical = group.get("clinical")
    if clinical is None:
        clinical = run.get("stage") == "clinical"
    return {
        "t": built.get("ticker") or extra.get("ticker") or "",
        "n": extra.get("name") or built.get("name") or built.get("ticker") or "",
        "e": engine if engine in ENGINES else None,
        "ccy": built.get("currency") or cash.get("currency") or "USD",
        "clin": bool(clinical),
        "Q": basis(quarterly, "quarterly", reports), "A": basis(annual, "annual", reports),
        "prod": products(extra.get("products")), "ytd": year(extra.get("year")),
        "rep": {"report": report.get("report"), "day": report.get("day"),
                "history": report.get("history") or [], "verdict": report.get("verdict"),
                "sentence": report.get("sentence") or []},
        "guid": report.get("guidance") or [],
        "gpath": [{"m": g["metric"], "p": g["period"], "v": g["value"], "lo": g["low"],
                   "hi": g["high"], "d": g["as_of"]} for g in extra.get("guidance") or []],
        "eps": [{"p": e["period"], "v": e["value"], "d": e["as_of"], "note": e["note"] or ""}
                for e in extra.get("expected_eps") or []],
        "cash": {k: cash.get(k) for k in ("fiscal_year", "ebitda", "fcf", "net_debt",
                                          "net_debt_ebitda", "cash_conversion", "inputs")},
        "run": run, "group": {"n": group.get("count") or 0, "m": group.get("measures") or {}},
        "failed": failed or [],
    }
