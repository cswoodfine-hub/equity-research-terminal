"""An asset a covered company has agreed to buy, modelled automatically and reviewed after.

Decided by the analyst on 2026-12-10 ("write, review after"), extending the decision of
2026-12-08 on news (docs/plans/2026-12-08-news-to-valuation.md): an agreed acquisition the
watch reads reaches the register and the price ledger the same hour (company_events), and
until the bought asset has a model the deal is left out of the value, because its price
would come off the equity with nothing beside it (forecast_view._pending_deals). This is
the model.

The research is not done here. The app's own reader cannot search, so a scheduled Claude
Code task on the analyst's Mac (deploy/acquired_models_task.md) reads ``todo``, drafts the
product's inputs from cited sources with a second, independent read, and hands the draft
to ``write``. Everything that decides whether it goes in is code:

- ``check``: the asset is in the book and has no model, the deal has a price on the
  ledger, every input the engine needs is there with a source, each share is a share, the
  odds are a row of the book's published table, and the second read agreed;
- the company's own rows (discount rate, tax, cost lines) are copied verbatim from one of
  the acquirer's seeds, as every hand-written seed does, so the model never sets them;
- a dry run on a copy of the book values it, and a modelled value far from the price the
  acquirer agreed (``BAND``) is held for a person rather than written: the price is the
  one independent figure for what the asset is worth;
- the model is a seed file in ``MODELS_DIR``, outside iCloud and outside the repository,
  loaded with ``assumptions.load_seeds`` and carried up with the Mac's other decisions
  (one_writer), so the published book loads it too; it is on the review list as a change
  of rule ``acquired:model``, and its Reverse is ``withdraw``, which takes the rows out
  here and lists the asset so the run takes them out there.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import os
import pathlib
import re
import shutil
import sqlite3
import tempfile

import db
import events

RULE = "acquired:model"
MARK = "(acquired_models.py)"
# The modelled value against the price agreed. A buyer pays for more than the book risks
# (its own odds, synergies, the bidding), so the band is wide; outside it the draft is
# more likely wrong than the price.
BAND = (0.25, 4.0)
COMPANY_KEYS = ("beta", "cogs_pct", "cost_of_debt", "debt_weight", "erp", "other_costs_pct",
                "rd_pct", "risk_free", "sga_pct", "tax_rate")
PRODUCT_KEYS = ("therapy_mode", "forecast_start_year", "list_price_per_patient",
                "gross_to_net_pct")
# The engine builds a patient series from the pool identity only with all of these
# (forecast.patients_for_indication): prevalence and incidence both, not either.
INDICATION_KEYS = ("prevalence", "incidence", "eligible_pct", "penetration_peak_pct",
                   "ramp_midpoint_year", "ramp_steepness")
SHARES = ("eligible_pct", "penetration_peak_pct", "gross_to_net_pct", "discontinuation_pct",
          "base_pool_overlap_pct", "untreated_carryover_pct", "pos", "pos_given_lead")
MODES = ("one_time", "chronic")
HEADER = ["ticker", "brand", "indication", "region", "scenario", "key", "year", "value",
          "text_value", "unit", "source", "note"]
_ACCESSION = re.compile(r"\b\d{10}-\d{2}-\d{6}\b")


def models_dir() -> pathlib.Path:
    got = os.getenv("ER_TOOL_MODELS_DIR")
    return pathlib.Path(got) if got else (
        pathlib.Path.home() / "Library" / "Application Support" / "NovatalisLens" / "models")


def _repo_data() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parent.parent / "data"


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def names_in(asset: str) -> list:
    """The names a register's asset cell gives: 'ofirnoflast (HT-6184)' is two."""
    return [p.strip() for p in re.split(r"[(),/;]| or ", asset or "") if p.strip()]


def find_asset(conn, ticker: str, asset: str):
    """The acquirer's asset the register names, by brand, generic, code or alias."""
    want = {_norm(n) for n in names_in(asset)} - {""}
    if not want:
        return None
    for r in conn.execute(
            "SELECT a.id, a.brand_name, a.generic_name, a.internal_code FROM assets a"
            "  JOIN companies c ON c.id = a.owner_company_id WHERE c.ticker = ?", (ticker,)):
        mine = {_norm(r["brand_name"]), _norm(r["generic_name"]), _norm(r["internal_code"])}
        mine |= {_norm(x[0]) for x in conn.execute(
            "SELECT internal_code FROM asset_aliases WHERE asset_id = ?", (r["id"],))}
        if want & (mine - {""}):
            return dict(r)
    return None


def _price(ticker: str, target: str) -> float | None:
    import acquisitions
    for r in acquisitions.rows():
        if (r["ticker"].upper() == ticker.upper() and acquisitions.same_target(r["target"], target)
                and r["status"].lower() not in ("completed",) + acquisitions.REMOVED):
            for key in ("total_musd", "upfront_musd"):
                try:
                    return float(r[key])
                except (TypeError, ValueError):
                    continue
    return None


def modelled(conn, asset_id: int) -> bool:
    """Whether the asset already carries a model: any odds, mode or price row."""
    return bool(conn.execute(
        "SELECT 1 FROM assumptions WHERE asset_id = ? AND key IN ('pos', 'therapy_mode',"
        " 'list_price_per_patient', 'net_price_per_patient') LIMIT 1", (asset_id,)).fetchone())


def todo(db_path=None) -> list:
    """Each open deal in the register and what it waits on: 'to model', 'no asset yet'
    (the target's studies have not been read as the acquirer's), 'no price' or 'modelled'."""
    import pending_acquisitions
    out = []
    conn = db.get_connection(db_path)
    try:
        for r in pending_acquisitions.rows():
            asset = find_asset(conn, r["acquirer"].upper(), r["asset"])
            price = _price(r["acquirer"], r["target"])
            if asset is None:
                state = "no asset yet"
            elif modelled(conn, asset["id"]):
                state = "modelled"
            elif price is None:
                state = "no price"
            else:
                state = "to model"
            trials = [dict(t) for t in conn.execute(
                "SELECT nct_id, phase, overall_status, primary_completion_date, title"
                "  FROM trials WHERE asset_id = ?", (asset["id"],))] if asset else []
            out.append({"ticker": r["acquirer"].upper(), "target": r["target"],
                        "register_asset": r["asset"], "announced": r["announced"],
                        "terms": r["terms"], "price_musd": price, "state": state,
                        "asset_id": asset["id"] if asset else None,
                        "asset": (asset["brand_name"] or asset["generic_name"]
                                  or asset["internal_code"]) if asset else None,
                        "trials": trials})
    finally:
        conn.close()
    return out


def _pos_rows() -> dict:
    rows = {}
    with open(_repo_data() / "pos_by_area.csv", encoding="utf-8") as h:
        for r in csv.reader(line for line in h if not line.startswith("#")):
            if len(r) >= 3:
                try:
                    rows[(r[0].strip(), r[1].strip())] = float(r[2])
                except ValueError:
                    pass
    return rows


def _cited(source: str) -> bool:
    return bool(source) and ("http" in source or "data/" in source or _ACCESSION.search(source))


def check(conn, draft: dict) -> list:
    """What stops the draft going in, each in words. Empty: it may be written."""
    problems = []
    ticker, rows = (draft.get("ticker") or "").upper(), draft.get("rows") or []
    asset = find_asset(conn, ticker, draft.get("asset") or "")
    if asset is None:
        problems.append(f"no asset named {draft.get('asset')!r} on {ticker}")
    elif modelled(conn, asset["id"]):
        problems.append("the asset already carries a model; a person's model stands")
    if _price(ticker, draft.get("target") or "") is None:
        problems.append("the ledger holds no price for this deal")
    if not (draft.get("second_read") or {}).get("agree"):
        problems.append(f"the second read did not agree: {(draft.get('second_read') or {}).get('why')}")
    top = {r["key"]: r for r in rows if not r.get("indication")}
    for key in PRODUCT_KEYS:
        if key not in top:
            problems.append(f"no {key}")
    mode = (top.get("therapy_mode") or {}).get("text_value")
    if mode not in MODES:
        problems.append(f"therapy_mode {mode!r} is not one of {MODES}")
    if mode == "chronic" and "discontinuation_pct" not in top:
        problems.append("a chronic therapy needs discontinuation_pct")
    indications = {r["indication"] for r in rows if r.get("indication")}
    if not indications:
        problems.append("no indication")
    for ind in sorted(indications):
        mine = {r["key"] for r in rows if r.get("indication") == ind}
        for key in INDICATION_KEYS:
            if key not in mine:
                problems.append(f"{ind}: no {key}")
    if not any(r["key"] == "pos" for r in rows):
        problems.append("no pos")
    table = _pos_rows()
    this_year = dt.date.today().year
    for r in rows:
        where = f"{r.get('indication') or 'asset'} {r['key']}"
        if r["key"] in COMPANY_KEYS:
            problems.append(f"{where}: a company row is copied from the acquirer's seed, not drafted")
            continue
        if r["key"] != "therapy_mode" and not _cited(r.get("source") or ""):
            problems.append(f"{where}: no source with a link, an accession or a data/ file")
        value = r.get("value")
        if r["key"] == "therapy_mode":
            continue
        if value is None:
            problems.append(f"{where}: no value")
            continue
        if r["key"] in SHARES and not 0.0 <= float(value) <= 1.0:
            problems.append(f"{where}: {value} is not a share")
        if r["key"] in ("prevalence", "incidence", "list_price_per_patient") and float(value) <= 0:
            problems.append(f"{where}: {value} is not positive")
        if r["key"] == "forecast_start_year" and not this_year <= float(value) <= this_year + 15:
            problems.append(f"{where}: {value} is not a launch year in the next fifteen")
        if r["key"] in ("pos", "pos_given_lead"):
            m = re.search(r"'([^',]+),(Phase [123]|Filed),([0-9.]+)", r.get("source") or "")
            if not m:
                problems.append(f"{where}: the source does not name a row of data/pos_by_area.csv")
            elif table.get((m.group(1), m.group(2))) is None:
                problems.append(f"{where}: no row {m.group(1)},{m.group(2)} in data/pos_by_area.csv")
            elif abs(table[(m.group(1), m.group(2))] - float(value)) > 1e-6:
                problems.append(f"{where}: {value} is not the table's {table[(m.group(1), m.group(2))]}")
    return problems


def company_block(ticker: str, seed_dir: pathlib.Path | None = None) -> list:
    """The acquirer's company rows, copied verbatim from the first of its seeds that holds
    all of them, with the file named in the note."""
    seed_dir = seed_dir or (_repo_data() / "assumptions")
    for path in sorted(seed_dir.glob(f"{ticker.lower()}_*.csv")):
        with path.open(encoding="utf-8") as h:
            got = {r["key"]: r for r in csv.DictReader(line for line in h if not line.startswith("#"))
                   if not (r.get("indication") or "").strip() and r.get("key") in COMPANY_KEYS}
        if len(got) == len(COMPANY_KEYS):
            return [{**{k: got[key].get(k) for k in HEADER},
                     "note": f"copied verbatim from data/assumptions/{path.name}; {got[key].get('note') or ''}".strip()}
                    for key in COMPANY_KEYS]
    return []


def seed_text(draft: dict, brand: str, today: dt.date) -> str:
    """The model as a seed file: the company block, then the drafted rows."""
    ticker = draft["ticker"].upper()
    note = f"acquired model, written automatically on {today.isoformat()} {MARK}; on the review list"
    out = io.StringIO()
    out.write(f"# {brand} ({ticker}), bought with {draft.get('target')}: an acquired model written "
              f"automatically on {today.isoformat()} {MARK}.\n# Drafted from the cited sources, "
              "agreed by a second read, checked and valued by code; reviewed after on the review "
              "list, where Reverse withdraws it.\n")
    w = csv.DictWriter(out, fieldnames=HEADER, lineterminator="\n")
    w.writeheader()
    for r in company_block(ticker):
        w.writerow({**r, "brand": brand, "note": f"{r['note']} | {note}"})
    for r in draft["rows"]:
        w.writerow({"ticker": ticker, "brand": brand, "indication": r.get("indication") or "",
                    "region": r.get("region") or "US", "scenario": "base", "key": r["key"],
                    "year": r.get("year") or "", "value": "" if r.get("value") is None else r["value"],
                    "text_value": r.get("text_value") or "", "unit": r.get("unit") or "",
                    "source": r.get("source") or "", "note": f"{r.get('note') or ''} | {note}".strip(" |")})
    return out.getvalue()


def _value(db_path: str, ticker: str) -> dict:
    """The company's sum on the book at db_path: equity a share, the modelled assets'
    value, a pending deal's among them though the headline holds it at its price, and the
    deals agreed."""
    import forecast_view
    s = (forecast_view.company_verdict(db_path, ticker) or {}).get("sotp") or {}
    return {"equity_per_share": s.get("equity_per_share"),
            "assets_rnpv": (sum((s.get(k) or {}).get("rnpv") or 0.0 for k in ("pipeline", "marketed"))
                            + ((s.get("pending") or {}).get("assets_rnpv") or 0.0)),
            "pending": s.get("pending") or {}}


def _file_name(ticker: str, brand: str) -> str:
    return f"{ticker.lower()}_{re.sub(r'[^a-z0-9]+', '_', brand.lower()).strip('_')}.csv"


def _record(conn, ticker: str, asset_id: int, status: str, reason: str, effect=None) -> str:
    key = f"model:{ticker}:{asset_id}|{RULE}|{ticker}|asset:{asset_id}|model"
    conn.execute(
        "INSERT OR REPLACE INTO input_changes (change_key, event_id, rule_id, rule_version, ticker,"
        " asset_name, key, new_value, effect_per_share, status, reason, created_at, decided_at,"
        " decided_by) VALUES (?, ?, ?, '2026-12-10', ?, ?, 'model', ?, ?, ?, ?, ?, ?, 'acquired_models')",
        (key, f"model:{ticker}:{asset_id}", RULE, ticker, str(asset_id), effect, effect, status,
         reason[:900], events.now(), events.now()))
    return key


def write(draft: dict, db_path=None, dry: bool = False, today: dt.date | None = None,
          directory: pathlib.Path | None = None) -> dict:
    """Check the draft, value it on a copy of the book, and write it or hold it."""
    import assumptions
    today = today or dt.date.today()
    live = str(db_path or db.DB_PATH)
    directory = directory or models_dir()
    ticker = (draft.get("ticker") or "").upper()
    conn = db.get_connection(live)
    try:
        problems = check(conn, draft)
        asset = find_asset(conn, ticker, draft.get("asset") or "")
    finally:
        conn.close()
    if asset is None:
        return {"status": "refused", "problems": problems}
    brand = asset["brand_name"] or asset["generic_name"] or asset["internal_code"]
    out = {"ticker": ticker, "asset_id": asset["id"], "asset": brand, "problems": problems}
    if not (asset["brand_name"] or asset["generic_name"]):
        problems.append("the asset has no brand or generic name, which is what a seed is loaded by")
    text = seed_text(draft, brand, today)
    if len(company_block(ticker)) != len(COMPANY_KEYS):
        problems.append(f"no seed of {ticker} holds the whole company block to copy")
    # Valued on a copy whatever the checks found, so a held draft shows the person what
    # it would have been worth.
    elif asset["brand_name"] or asset["generic_name"]:
        with tempfile.TemporaryDirectory() as tmp:
            scratch, seeds = pathlib.Path(tmp) / "book.db", pathlib.Path(tmp) / "seeds"
            seeds.mkdir()
            src, dst = sqlite3.connect(live), sqlite3.connect(str(scratch))
            src.backup(dst)
            src.close()
            dst.close()
            before = _value(str(scratch), ticker)
            (seeds / _file_name(ticker, brand)).write_text(text, encoding="utf-8")
            c = db.get_connection(str(scratch))
            try:
                out["loaded"] = assumptions.load_seeds(c, seeds)["written"]
                c.commit()
            finally:
                c.close()
            after = _value(str(scratch), ticker)
        price = _price(ticker, draft.get("target") or "")
        modelled_rnpv = after["assets_rnpv"] - before["assets_rnpv"]
        counted = [d for d in (after["pending"].get("deals") or [])
                   if any(a.get("asset_id") == asset["id"] for a in d.get("assets") or [])]
        out.update(before=before["equity_per_share"], after=after["equity_per_share"],
                   modelled_rnpv=modelled_rnpv, price_musd=price)
        rate = after["pending"].get("price_rate") or 1.0
        ratio = (modelled_rnpv * rate / price) if price else None
        out["ratio"] = ratio
        if out.get("loaded") == 0:
            problems.append("the seed loaded no rows")
        elif not modelled_rnpv:
            problems.append("the model loads but values at nothing: the engine could not build it")
        elif not counted:
            problems.append("valued, but the deal does not count it: the register's asset does not match")
        elif ratio is None or not BAND[0] <= ratio <= BAND[1]:
            problems.append(f"the model values the asset at {modelled_rnpv:,.0f}mm against a price "
                            f"of {price:,.0f}mm ({(ratio or 0):.2f}x), outside {BAND[0]}x to {BAND[1]}x")
    out["problems"] = problems
    if dry:
        out["status"] = "would hold" if problems else "would write"
        return out
    conn = db.get_connection(live)
    try:
        if problems:
            (directory / "held").mkdir(parents=True, exist_ok=True)
            (directory / "held" / _file_name(ticker, brand)).write_text(text, encoding="utf-8")
            worth = (f" (on the draft as it stands: rNPV {out['modelled_rnpv']:,.0f}mm against a price of "
                     f"{out['price_musd']:,.0f}mm, equity a share {out['before']:.2f} to {out['after']:.2f})"
                     if out.get("modelled_rnpv") and out.get("price_musd") and out.get("before") is not None
                     and out.get("after") is not None else "")
            out["change_key"] = _record(conn, ticker, asset["id"], "held",
                                        f"acquired model held for a person: {'; '.join(problems)}{worth}")
            out["status"] = "held"
        else:
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / _file_name(ticker, brand)
            path.write_text(text, encoding="utf-8")
            out["loaded"] = assumptions.load_seeds(conn, directory)["written"]
            effect = (out["after"] - out["before"]) if out.get("before") is not None and out.get("after") is not None else None
            out["change_key"] = _record(
                conn, ticker, asset["id"], "applied",
                f"acquired model of {brand} ({draft.get('target')}) written: rNPV {out['modelled_rnpv']:,.0f}mm "
                f"against a price of {out['price_musd']:,.0f}mm ({out['ratio']:.2f}x); equity a share "
                f"{out['before']:.2f} to {out['after']:.2f}; {path.name}", effect)
            out["status"] = "written"
        conn.commit()
    finally:
        conn.close()
    return out


def _withdrawn_path(directory: pathlib.Path) -> pathlib.Path:
    return directory / "withdrawn.json"


def withdrawn(directory: pathlib.Path | None = None) -> list:
    try:
        return json.loads(_withdrawn_path(directory or models_dir()).read_text())
    except (OSError, ValueError):
        return []


def remove_rows(conn, ticker: str, brand: str) -> int:
    """Delete every row an acquired model wrote on the asset, through the ledger."""
    import assumptions
    asset = find_asset(conn, ticker.upper(), brand)
    if asset is None:
        return 0
    rows = conn.execute("SELECT indication_id, region, scenario, key, year FROM assumptions"
                        " WHERE asset_id = ? AND note LIKE ?", (asset["id"], f"%{MARK}%")).fetchall()
    if not rows:
        return 0
    assumptions.save(conn, asset["id"], [
        {"indication_id": r["indication_id"], "region": r["region"], "scenario": r["scenario"],
         "key": r["key"], "year": r["year"], "value": None, "text_value": None} for r in rows],
        changed_by="acquired_models", reason="correction",
        rationale="acquired model withdrawn on the review list", rule_id=RULE)
    return len(rows) - conn.execute("SELECT COUNT(*) FROM assumptions WHERE asset_id = ? AND note LIKE ?",
                                    (asset["id"], f"%{MARK}%")).fetchone()[0]


def withdraw(change: dict, by: str, note: str | None, db_path=None,
             directory: pathlib.Path | None = None) -> str:
    """Reverse on the review list: the model's rows out of this book, the file put aside,
    and the asset listed so the published book takes them out too."""
    directory = directory or models_dir()
    ticker = change["ticker"].upper()
    conn = db.get_connection(db_path)
    try:
        asset_id = int(change["change_key"].split("|")[0].rsplit(":", 1)[1])
        asset = conn.execute("SELECT brand_name, generic_name, internal_code FROM assets WHERE id = ?",
                             (asset_id,)).fetchone()
        brand = (asset["brand_name"] or asset["generic_name"] or asset["internal_code"]) if asset else ""
        gone = remove_rows(conn, ticker, brand)
        conn.commit()
    finally:
        conn.close()
    path = directory / _file_name(ticker, brand)
    if path.exists():
        (directory / "withdrawn").mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(directory / "withdrawn" / path.name))
    listed = withdrawn(directory) + [{"ticker": ticker, "brand": brand, "at": events.now(),
                                      "by": by, "note": note}]
    directory.mkdir(parents=True, exist_ok=True)
    _withdrawn_path(directory).write_text(json.dumps(listed, indent=1))
    return f"acquired model of {brand} withdrawn: {gone} rows out"


def apply_folder(conn, folder: pathlib.Path) -> dict:
    """The models and withdrawals that travelled, into this book (one_writer.apply, and the
    Mac's carry at the swap)."""
    import assumptions
    got = {"model_rows": 0, "withdrawn_rows": 0}
    seeds = folder / "assumptions"
    if seeds.exists() and any(seeds.glob("*.csv")):
        got["model_rows"] = assumptions.load_seeds(conn, seeds)["written"]
        assumptions.reconcile_seeds(conn, seeds)
    try:
        gone = json.loads((folder / "withdrawn_models.json").read_text())
    except (OSError, ValueError):
        gone = []
    for w in gone:
        got["withdrawn_rows"] += remove_rows(conn, w.get("ticker") or "", w.get("brand") or "")
    return got


def export_into(folder: pathlib.Path, directory: pathlib.Path | None = None) -> int:
    """The Mac's models and withdrawals into the folder that travels."""
    directory = directory or models_dir()
    folder.mkdir(parents=True, exist_ok=True)
    files = sorted(directory.glob("*.csv")) if directory.exists() else []
    if files:
        (folder / "assumptions").mkdir(parents=True, exist_ok=True)
        for path in files:
            shutil.copy(path, folder / "assumptions" / path.name)
    gone = withdrawn(directory)
    if gone:
        (folder / "withdrawn_models.json").write_text(json.dumps(gone, indent=1))
    return len(files)


if __name__ == "__main__":
    import sys
    cmd = sys.argv[1] if len(sys.argv) > 1 else "todo"
    if cmd == "todo":
        print(json.dumps(todo(), indent=1, default=str))
    elif cmd in ("write", "dry"):
        draft = json.loads(pathlib.Path(sys.argv[2]).read_text())
        print(json.dumps(write(draft, dry=(cmd == "dry")), indent=1, default=str))
    elif cmd == "block":
        print(json.dumps(company_block(sys.argv[2]), indent=1))
