"""Revenue a company reports that no asset carries, forecast beside the assets.

Vertex reports Kalydeco, Orkambi and Symdeko as one line and never splits it. Biogen
books Ocrevus royalties that are not a product of its own. A company call measured only
against the product rows on file read a name as fully modelled while a third of its
revenue was invisible, and the model could never reconcile to the reported total.

A line is a marketed forecast without an asset. It carries a reported base, a growth
rate, margins and a discount rate, and runs through ``forecast.build`` unchanged, so it
fades, discounts and reports its notes exactly as a product does. Seeds live under
``data/company_lines/`` and follow the assumptions convention: one row per key, a source
on every row, and the file bootstraps without overwriting what is already on file.
"""

from __future__ import annotations

import csv
import pathlib

import evidence
import forecast

DATA_DIR = pathlib.Path(__file__).resolve().parent.parent / "data"
SEED_DIR = DATA_DIR / "company_lines"

# What a line may carry. The marketed vocabulary. Most lines are not one molecule and
# have no patent to lose, and a negative growth rate is how they run off. A line that is
# one molecule's revenue booked another way (Biogen's Ocrevus royalty) does lose it, so
# it may carry the year and the erosion shape a product would.
KEYS = ("therapy_mode", "base_revenue", "revenue_growth_pct", "terminal_growth_pct",
        "growth_fade_years", "revenue_ceiling_musd", "cogs_pct", "sga_pct", "rd_pct",
        "other_costs_pct",
        "tax_rate", "wacc", "risk_free", "erp", "beta", "cost_of_debt", "debt_weight",
        "forecast_start_year", "forecast_years", "pos",
        "loe_year", "erosion_year1_pct", "erosion_decay_pct",
        # A royalty on a product its own seller means to replace (forecast.succeeded): the year
        # the newer drug is launched, the chance it is approved, and how fast the old one
        # falls if it is. Alnylam's nucresiran pays Sanofi nothing; its Amvuttra does.
        "successor_year", "successor_odds", "successor_year1_pct", "successor_decay_pct",
        # Text: C where a broker's, an aggregator's or the consensus's figure sets the
        # line's level (provenance.py). A line without it is read as its own reported
        # revenue carried on.
        "revenue_class",
        # 0 for revenue that is not a medicine the filer sells or co-sells: royalties,
        # and profit or revenue shares on a medicine another company sells; contract
        # manufacturing; distribution and other services; devices (Johnson & Johnson's
        # MedTech); medicines for animals. None earns the filer a human drug approval,
        # which is what the launch rate is measured on, so its revenue is not part of
        # the book the launches refill and its margins do not cost them. It is still
        # valued. The R&D the line is charged still buys launches wherever the launch
        # rate divides by the company's whole R&D, since that R&D is inside the rate;
        # only where it divides by a medicines segment's R&D (Johnson & Johnson's) does
        # it buy none.
        # A medicine the filer co-sells and books as alliance or collaboration revenue
        # (Merck's Lynparza, Biogen's Leqembi) is not on the list: the launch rate
        # counts a co-development's revenue as what R&D buys
        # (data/partner_funded_launches.csv). The same rule and the same key apply to
        # an asset seed (Pfizer CentreOne). Absent means 1.
        "buys_launches",
        # 0 for a line the filer earns outside the revenue total it reports as its top
        # line: Sanofi's and Novartis's other revenues sit beside net sales, not in
        # them, so counting them in coverage would read past 100%. Absent means 1.
        "in_reported_revenue",
        # Text: the asset whose reported revenue is this line's, named as its own seed file
        # names it, with ";" between two. GSK's Seretide/Advair row is written to its
        # Advair Diskus 500/50 asset for the launch record (data/product_revenue.csv) and
        # valued here, so coverage counted it once as a stream and again as a product
        # valued at nothing. Coverage leaves that asset's row to the line
        # (forecast_view._revenue_coverage), and a product built from patients leaves its
        # approved business to it (carrier, forecast._risk_patient_layers).
        "carries_product")


def carried(text) -> set:
    """The products a ``carries_product`` value names, lower-cased."""
    return {name.strip().lower() for name in str(text or "").split(";")} - {""}


def carrier(conn, company_id: int, *names) -> str | None:
    """The company line whose reported revenue already holds a product, asked by any of
    the product's own names, or None."""
    wanted = {(name or "").strip().lower() for name in names} - {""}
    for row in conn.execute(
            "SELECT line, text_value FROM company_lines WHERE company_id = ?"
            " AND scenario = 'base' AND key = 'carries_product' ORDER BY line",
            (company_id,)):
        if wanted & carried(row["text_value"]):
            return row["line"]
    return None


def rows(conn, company_id: int, scenario: str = "base") -> list[dict]:
    return [dict(r) for r in conn.execute(
        """SELECT line, scenario, key, value, text_value, unit, source, note, evidence,
                  evidence_reviewed
             FROM company_lines WHERE company_id = ? AND scenario = ?
            ORDER BY line, key""", (company_id, scenario))]


def load(conn, company_id: int, scenario: str = "base") -> list[dict]:
    """[{line, scalars, unsourced}] for every line the company has, scenario over base.

    The scalars stand at the exchange rates the value is read in dollars at
    (exchange_basis): ``base_revenue_reported`` keeps the base as filed, and ``exchange``
    says what moved."""
    merged: dict = {}
    for row in rows(conn, company_id, "base") + (
            rows(conn, company_id, scenario) if scenario != "base" else []):
        merged[(row["line"], row["key"])] = row
    import assumptions as assumptions_module
    lines: dict = {}
    for (line, key), row in merged.items():
        entry = lines.setdefault(line, {"line": line, "scalars": {}, "unsourced": []})
        entry["scalars"][key] = (row["value"] if row["value"] is not None
                                 else row["text_value"])
        if key in assumptions_module.DATED_KEYS:
            when = assumptions_module.dated(row["source"])
            if when:
                entry["scalars"][f"{key}_as_of"] = when
        if not (row["source"] or "").strip():
            entry["unsourced"].append(key)
    # Always marketed. The key is accepted in a seed for symmetry with an asset file
    # and ignored otherwise, because a line has no patients to build from.
    #
    # The fetched rates replace the seeded ones here for the same reason they do on an
    # asset: all 58 line rows carry the same CAPM legs, and a line discounting at the
    # rate somebody typed while the product beside it discounts at the market's would
    # put two rates inside one sum of the parts.
    #
    # And a line is discounted from the year the book stands at, like every asset. Built
    # without one, its periods ran 0.5, 1.5... from its own first year, so the six lines
    # that open in 2027 were valued as if they opened in 2026 (audit W1-04: Lilly's five
    # and AbbVie's one, about 7% each).
    valuation_year = assumptions_module.valuation_year(conn)
    import cost_of_debt
    import cost_structure
    owner = conn.execute("SELECT ticker, reporting_currency FROM companies WHERE id = ?",
                         (company_id,)).fetchone()
    ticker, reporting = (owner[0], owner[1]) if owner else (None, None)
    general, _ = cost_structure.ga_share_for(ticker)
    import exchange_basis
    for entry in lines.values():
        # The line's own reported figures at today's rates, as a product's are.
        entry["base_revenue_reported"] = entry["scalars"].get("base_revenue")
        sold_where, said = exchange_basis.mix_of(
            (), ticker, (entry["line"],),
            medicine=entry["scalars"].get("buys_launches", 1) != 0)
        entry["exchange"] = exchange_basis.restate(
            conn, reported=reporting, scalars=entry["scalars"],
            words={(None, key): (row["source"], row["note"])
                   for (line, key), row in merged.items() if line == entry["line"]},
            mix=sold_where, said=said)
        # A line pays the company's tax like the products beside it: the guided rate where
        # its filings give one, never below the floor (cost_structure.tax_rate_for).
        taxed, why = cost_structure.tax_rate_for(ticker, entry["scalars"].get("tax_rate"))
        if why:
            entry["scalars"]["tax_rate_seed"] = entry["scalars"]["tax_rate"]
            entry["scalars"]["tax_rate"] = taxed
            entry["scalars"]["tax_basis"] = why
        # The other-costs charge is the company's, so every line of it takes the rebuilt one
        # (cost_structure.charge_for), a line that sells no medicine included.
        charge, why = cost_structure.charge_for(ticker, entry["scalars"].get("other_costs_pct"))
        if why:
            entry["scalars"]["other_costs_pct_seed"] = entry["scalars"]["other_costs_pct"]
            entry["scalars"]["other_costs_pct"] = charge
            entry["scalars"]["other_costs_basis"] = why
        if entry["scalars"].get("cogs_pct") is not None:
            usual = cost_structure.usual_cost_of_sales(
                ticker, entry["scalars"]["cogs_pct"], entry["line"])
            entry["scalars"]["cogs_pct"] = cost_structure.own_cost_of_sales(
                ticker, entry["scalars"]["cogs_pct"], entry["line"])
            if entry["scalars"]["cogs_pct"] != usual:
                entry["scalars"]["cogs_usual"] = usual
            if cost_structure.partner_booked_share(ticker, entry["line"]):
                entry["scalars"]["partner_booked"] = cost_structure.partner_booked_share(
                    ticker, entry["line"])
        entry["scalars"]["therapy_mode"] = "marketed"
        entry["scalars"].setdefault("pos", 1.0)
        # Sales entered year by year in place of a growth rate (sales_paths.py).
        import sales_paths
        parts = sales_paths.for_name(ticker, entry["line"])
        if parts:
            entry["sales_path"] = sales_paths.resolve(parts, _odds_followed(conn, parts))
            sales_paths.attach(entry["scalars"], entry["sales_path"])
        entry["scalars"] = assumptions_module.live_rates(conn, entry["scalars"])
        # The issuer's own cost of debt, as its products carry it (roadmap R9). A line has
        # no regional split, so its cash stays at the dollar rate (currency_rates.py).
        entry["scalars"] = cost_of_debt.issuer(conn, company_id, entry["scalars"])
        entry["valuation_year"] = valuation_year
        # A line that sells medicines is costed like the products beside it (roadmap R2,
        # 2026-12-23): no R&D ratio, since research is the company's budget, and no
        # general and administrative share, which the company carries in dollars. A line
        # that is not a medicine (a device, crop or consumer business) keeps its own
        # stack, R&D included: it is a business of its own.
        scalars = entry["scalars"]
        if scalars.get("buys_launches", 1) != 0:
            for key in ("rd_pct", "sga_pct"):
                if scalars.get(key) is not None:
                    scalars[f"{key}_seed"] = scalars[key]
            if scalars.get("rd_pct") is not None:
                scalars["rd_pct"] = 0.0
            cash_sga, charge = cost_structure.cash_costs(
                ticker, scalars.get("sga_pct"), scalars.get("other_costs_pct"))
            if cash_sga is not None:
                scalars["sga_pct"] = (1.0 - general) * cash_sga
            if charge is not None:
                scalars["other_costs_pct"] = charge
    return list(lines.values())


def _odds_followed(conn, parts: list) -> dict:
    """{name: odds the book holds} for the products a line's sales path follows: a medicine
    a partner's own row carries, whose result has to reach this company's half too."""
    import assumptions as assumptions_module
    import forecast
    held = {}
    for name in {p["follows"] for p in parts} - {None}:
        row = conn.execute(
            "SELECT id, is_marketed FROM assets WHERE LOWER(generic_name) = LOWER(?)"
            " OR LOWER(brand_name) = LOWER(?) ORDER BY id LIMIT 1", (name, name)).fetchone()
        if row is None:
            continue
        if conn.execute("SELECT 1 FROM retired_programmes WHERE asset_id = ?",
                        (row["id"],)).fetchone():
            held[name] = 0.0            # stopped by its owner, so this half goes with it
            continue
        got = assumptions_module.load(conn, row["id"])
        held[name] = 1.0 if row["is_marketed"] else forecast.pos(
            got["scalars"], got["phase"], got["pos_defaults"], area=got["therapeutic_area"],
            by_area=got["pos_by_area"], granular=got["pos_granular"])[0]
    return held


def reported(conn, company_id: int, scenario: str = "base") -> list[dict]:
    """What each line says it earned, and the year it earned it in.

    The forecast reads these lines as streams. The portfolio does not: it shows reported
    revenue for one fiscal year, and until this existed it could only show the money no
    product carried as a single anonymous wedge. The wedge is not anonymous any more, and
    naming it is the whole point of writing the lines down.

    ``base_revenue`` is the last completed year as the filer reported it, which is the year
    before the forecast starts. A line with no start year cannot be placed against a
    fiscal year, so it is returned with ``base_year`` None and the caller leaves it out
    rather than guessing.
    """
    detail = {}
    for row in rows(conn, company_id, "base") + (
            rows(conn, company_id, scenario) if scenario != "base" else []):
        detail[(row["line"], row["key"])] = row
    out = []
    for entry in load(conn, company_id, scenario):
        base = entry["base_revenue_reported"]
        if base is None:
            continue
        start = entry["scalars"].get("forecast_start_year")
        source = detail.get((entry["line"], "base_revenue"))
        out.append({"line": entry["line"], "base_revenue": base,
                    "base_year": int(start) - 1 if start else None,
                    "unit": (source or {}).get("unit"),
                    "source": (source or {}).get("source"),
                    "note": (source or {}).get("note")})
    return sorted(out, key=lambda r: -r["base_revenue"])


def build(entry: dict) -> dict:
    """The engine's result for one line, or {"ok": False, "missing": [...]}."""
    import assumptions as assumptions_module
    try:
        result = forecast.build({"scalars": entry["scalars"], "indications": [],
                                 "loe": None, "actuals": [], "phase": None,
                                 "erosion_defaults": assumptions_module.erosion_defaults(),
                                 "growth_investment": entry.get("growth_investment"),
                                 "exchange": entry.get("exchange"),
                                 "sales_path": entry.get("sales_path"),
                                 "valuation_year": entry.get("valuation_year")})

    except forecast.ForecastError as err:
        return {"ok": False, "line": entry["line"], "missing": err.missing}
    return {"ok": True, "line": entry["line"], "result": result,
            "unsourced": entry.get("unsourced") or []}


def save(conn, company_id: int, line: str, incoming: list[dict],
         scenario: str = "base") -> int:
    """Upsert rows for one line. A row with neither value nor text is a delete."""
    written = 0
    for row in incoming:
        key = (row.get("key") or "").strip()
        if key not in KEYS:
            raise ValueError(f"'{key}' is not something a revenue line carries")
        value, text = row.get("value"), (row.get("text_value") or "").strip() or None
        if value is None and text is None:
            conn.execute("DELETE FROM company_lines WHERE company_id = ? AND line = ?"
                         "  AND scenario = ? AND key = ?", (company_id, line, scenario, key))
            continue
        conn.execute(
            """INSERT INTO company_lines
                   (company_id, line, scenario, key, value, text_value, unit, source,
                    note, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT(company_id, line, scenario, key)
               DO UPDATE SET value = excluded.value, text_value = excluded.text_value,
                             unit = excluded.unit, source = excluded.source,
                             note = excluded.note, updated_at = datetime('now')""",
            (company_id, line, scenario, key, value, text, row.get("unit"),
             row.get("source"), row.get("note")))
        written += 1
    return written


def load_seeds(conn, directory=None) -> dict:
    """Load every CSV under data/company_lines/. Bootstraps, and corrects.

    Until 2026-11-27 this only inserted, and nothing else writes a line: the terminal has
    no edit path for company lines, so the file is the one record. An anchor re-struck in
    the file therefore never reached a book that already held the line, and the nightly
    run restores yesterday's book, so Lilly's five lines sat on their first-half anchors
    for as long as the file said otherwise. A row whose value, text, unit, source or note
    differs from the file's is now brought into line with it; the evidence grade and its
    review flag are left alone, since those are the reviewer's.

    A row the file no longer states comes out of the book too, for each company the files
    name. Until 2026-12-28 a line taken out of its file stayed in every book that already
    held it, so Sanofi's launches line, which repeated two products with models of their
    own, could be deleted here and go on being valued. A company no file names is left as
    it stands. Returns counts, with ``corrected`` for the rows moved and ``retracted`` for
    the rows taken out.
    """
    source_dir = pathlib.Path(directory) if directory else SEED_DIR
    written = skipped = corrected = retracted = 0
    stated_rows: dict = {}
    if not source_dir.exists():
        return {"written": 0, "skipped": 0, "corrected": 0, "retracted": 0}
    for path in sorted(source_dir.glob("*.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            lines = [line for line in handle if not line.lstrip().startswith("#")]
        for row in csv.DictReader(lines):
            company = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                                   ((row.get("ticker") or "").strip().upper(),)).fetchone()
            line = (row.get("line") or "").strip()
            key = (row.get("key") or "").strip()
            if not company or not line or key not in KEYS:
                skipped += 1
                continue
            scenario = (row.get("scenario") or "base").strip() or "base"
            value = (row.get("value") or "").strip()
            stated_rows.setdefault(company["id"], set()).add((line, scenario, key))
            held = conn.execute(
                "SELECT value, text_value, unit, source, note FROM company_lines"
                " WHERE company_id = ? AND line = ? AND scenario = ? AND key = ?",
                (company["id"], line, scenario, key)).fetchone()
            if held is not None:
                wanted = (float(value) if value else None,
                          (row.get("text_value") or "").strip() or None,
                          row.get("unit") or None, row.get("source") or None,
                          row.get("note") or None)
                have = (held["value"], held["text_value"], held["unit"] or None,
                        held["source"] or None, held["note"] or None)
                if wanted != have:
                    conn.execute(
                        "UPDATE company_lines SET value = ?, text_value = ?, unit = ?,"
                        "  source = ?, note = ?, updated_at = datetime('now')"
                        " WHERE company_id = ? AND line = ? AND scenario = ? AND key = ?",
                        wanted + (company["id"], line, scenario, key))
                    corrected += 1
                continue
            stated = (row.get("evidence") or "").strip().lower() or None
            if stated is not None and stated not in evidence.GRADES:
                raise ValueError(f"'{stated}' is not an evidence grade ({path.name})")
            conn.execute(
                """INSERT INTO company_lines (company_id, line, scenario, key, value,
                       text_value, unit, source, note, evidence, evidence_reviewed)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (company["id"], line, scenario, key, float(value) if value else None,
                 (row.get("text_value") or "").strip() or None, row.get("unit"),
                 row.get("source"), row.get("note"),
                 stated or evidence.grade(row.get("source"), row.get("note"), key),
                 1 if stated else 0))
            written += 1
    for company_id, rows in stated_rows.items():
        for r in conn.execute("SELECT line, scenario, key FROM company_lines"
                              " WHERE company_id = ?", (company_id,)).fetchall():
            if (r["line"], r["scenario"], r["key"]) in rows:
                continue
            conn.execute("DELETE FROM company_lines WHERE company_id = ? AND line = ?"
                         "  AND scenario = ? AND key = ?",
                         (company_id, r["line"], r["scenario"], r["key"]))
            retracted += 1
    conn.commit()
    return {"written": written, "skipped": skipped, "corrected": corrected,
            "retracted": retracted}
