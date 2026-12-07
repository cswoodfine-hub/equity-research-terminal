"""Livsayis (cemdisiran), approved 2026-11-18: the row the registry derived from NIMBLE
folds into the product, and the seed's corrections reach the rows the fold carried.

Run on a scratch book with the repository's own files: the alias map, the seed file, the
adoption register and the announced readouts. The nightly order is reproduced: the merge,
then the seed load, then the announced results.
"""

import datetime as dt
import shutil

import announced_readouts
import asset_merge
import assumptions as A
import db
import seed

SEED_FILE = A.SEED_DIR / "regn_livsayis.csv"
COMPOUND = "Pozelimab + Cemdisiran"
# What the book held on these rows before approval, which the adoption register names.
BEFORE = {"pos": "0.9385", "forecast_start_year": "2027",
          "list_price_per_patient": "0.354417", "economics_share": "0.712409"}


def _old_file(tmp_path):
    """The seed as it stood before approval: the compound's name, the filed-stage pos,
    and no forecast_years row. Built from the file so the two cannot drift."""
    import csv
    import io
    lines = SEED_FILE.read_text(encoding="utf-8").splitlines(keepends=True)
    body = "".join(line for line in lines if not line.startswith("#"))
    reader = csv.DictReader(io.StringIO(body))
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=reader.fieldnames, lineterminator="\n")
    writer.writeheader()
    for row in reader:
        if row["key"] == "forecast_years":
            continue
        row["brand"] = COMPOUND
        if row["key"] in BEFORE:
            row["value"] = BEFORE[row["key"]]
            row["source"], row["note"] = "as filed before approval", ""
        writer.writerow(row)
    folder = tmp_path / "old"
    folder.mkdir()
    (folder / "regn_pozelimab_cemdisiran.csv").write_text(out.getvalue(), encoding="utf-8")
    return folder


def _book(tmp_path):
    """The book on 2026-12-07: the compound with its trial, readout and seeded rows, and
    the product openFDA added on 2026-12-03 with nothing else."""
    path = tmp_path / "livsayis.db"
    db.init(path)
    seed.load_companies(path)
    conn = db.get_connection(path)
    regn = conn.execute("SELECT id FROM companies WHERE ticker = 'REGN'").fetchone()[0]
    conn.execute("INSERT INTO indications (name) VALUES ('Myasthenia Gravis')")
    compound = conn.execute(
        "INSERT INTO assets (owner_company_id, generic_name, is_marketed) VALUES (?, ?, 0)",
        (regn, COMPOUND)).lastrowid
    conn.execute(
        "INSERT INTO trials (nct_id, asset_id, sponsor_company_id, title, phase)"
        " VALUES ('NCT05070858', ?, ?, 'A Study to Test How Safe Pozelimab and Cemdisiran"
        " Combination Therapy and Cemdisiran Alone Are', 'Phase 3')", (compound, regn))
    conn.execute(
        "INSERT INTO catalysts (company_id, asset_id, catalyst_type, expected_date,"
        " date_confidence, title, description, is_curated, source_url, status)"
        " VALUES (?, ?, 'data readout', '2025-07-08', 'estimated', 'NIMBLE',"
        " 'NCT05070858', 0, 'https://clinicaltrials.gov/study/NCT05070858', 'unknown')",
        (regn, compound))
    product = conn.execute(
        "INSERT INTO assets (owner_company_id, brand_name, generic_name, internal_code,"
        " modality, is_marketed) VALUES (?, 'Livsayis', 'Cemdisiran Sodium', 'NDA221251',"
        " 'small molecule', 1)", (regn,)).lastrowid
    conn.commit()
    A.load_seeds(conn, _old_file(tmp_path))
    return path, conn, compound, product


def _value(conn, asset_id, key):
    row = conn.execute("SELECT value FROM assumptions WHERE asset_id = ? AND key = ?"
                       " AND scenario = 'base' AND indication_id IS NULL",
                       (asset_id, key)).fetchone()
    return row and row[0]


def _tonight(tmp_path, path):
    """The merge, then the seeds from the real file, as the nightly run orders them."""
    merged = asset_merge.merge(path)
    seeds = tmp_path / "new"
    seeds.mkdir(exist_ok=True)
    shutil.copy(SEED_FILE, seeds / SEED_FILE.name)
    conn = db.get_connection(path)
    return merged, conn, A.load_seeds(conn, seeds), seeds


def test_before_the_fix_the_compound_carries_the_forecast_at_filed_odds(tmp_path):
    _path, conn, compound, product = _book(tmp_path)
    assert _value(conn, compound, "pos") == 0.9385
    assert _value(conn, product, "pos") is None
    conn.close()


def test_the_compound_folds_into_the_product(tmp_path):
    path, conn, compound, product = _book(tmp_path)
    conn.close()
    merged, conn, _loaded, _seeds = _tonight(tmp_path, path)
    assert merged["by_alias"] == 1
    assert conn.execute("SELECT COUNT(*) FROM assets WHERE id = ?", (compound,)).fetchone()[0] == 0
    assert conn.execute("SELECT asset_id FROM trials WHERE nct_id = 'NCT05070858'"
                        ).fetchone()[0] == product
    assert conn.execute("SELECT asset_id FROM catalysts WHERE description = 'NCT05070858'"
                        ).fetchone()[0] == product
    conn.close()


def test_the_seed_corrections_reach_the_rows_the_fold_carried(tmp_path):
    path, conn, _compound, product = _book(tmp_path)
    conn.close()
    _merged, conn, loaded, seeds = _tonight(tmp_path, path)
    # The four rows the adoption register names are corrected, and the new row inserted.
    assert loaded["corrected"] == 4 and loaded["written"] == 1 and loaded["retracted"] == 0
    assert SEED_FILE.name not in loaded["unresolved_files"]
    assert _value(conn, product, "pos") == 1.0
    assert _value(conn, product, "forecast_years") == 20
    assert _value(conn, product, "forecast_start_year") == 2027
    source = conn.execute("SELECT source FROM assumptions WHERE asset_id = ? AND key = 'pos'",
                          (product,)).fetchone()[0]
    assert source.startswith("approved: FDA approval 2026-11-18") and "NDA 221251" in source
    # From here the ledger owns the row under the product, so the file can correct it again.
    assert conn.execute(
        "SELECT reason FROM assumption_edits WHERE asset_id = ? AND key = 'pos'"
        " ORDER BY id DESC LIMIT 1", (product,)).fetchone()[0] == "seed_correction"
    # And a second night changes nothing.
    again = A.load_seeds(conn, seeds)
    assert (again["written"], again["corrected"], again["retracted"]) == (0, 0, 0)
    assert asset_merge.merge(path)["merged"] == 0
    conn.close()


def test_an_analysts_edit_on_a_folded_row_is_left_alone(tmp_path):
    path, conn, compound, _product = _book(tmp_path)
    conn.execute("UPDATE assumptions SET value = 0.9 WHERE asset_id = ? AND key = 'pos'",
                 (compound,))
    conn.commit()
    conn.close()
    _merged, conn, _loaded, _seeds = _tonight(tmp_path, path)
    product = conn.execute("SELECT id FROM assets WHERE brand_name = 'Livsayis'").fetchone()[0]
    assert _value(conn, product, "pos") == 0.9
    conn.close()


def test_nimble_closes_met_on_the_day_regeneron_announced_it(tmp_path):
    path, conn, _compound, _product = _book(tmp_path)
    conn.close()
    _merged, conn, _loaded, _seeds = _tonight(tmp_path, path)
    out = announced_readouts.load(conn, today=dt.date(2026, 12, 7))
    conn.commit()
    assert not [s for s in out["skipped"] if s["nct_id"] == "NCT05070858"]
    status, day = conn.execute("SELECT status, updated_at FROM catalysts"
                               " WHERE description = 'NCT05070858'").fetchone()
    assert (status, day) == ("met", "2025-08-26")
    conn.close()
