"""The analyst's corrections to the marketed register: additions and withdrawals."""

import csv

import curated_register as R
import db


def _write(path, header, rows):
    with path.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return path


def _db(tmp_path):
    path = str(tmp_path / "reg.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.executescript("""
        INSERT INTO companies (id, ticker, name) VALUES (1, 'ABBV', 'AbbVie'), (2, 'PFE', 'Pfizer');
        INSERT INTO assets (id, owner_company_id, brand_name, internal_code, is_marketed)
        VALUES (10, 2, 'BEQVEZ', 'BLA125786', 1);
    """)
    conn.commit()
    conn.close()
    return path


def _files(tmp_path):
    adds = _write(tmp_path / "adds.csv",
                  ["ticker", "brand", "generic", "internal_code", "modality", "licensed_on", "source"],
                  [["ABBV", "Elahere", "mirvetuximab soravtansine-gynx", "BLA761310", "biologic",
                    "2022-11-14", "FDA approval letter"]])
    gone = _write(tmp_path / "gone.csv",
                  ["ticker", "brand", "internal_code", "withdrawn_on", "source"],
                  [["PFE", "BEQVEZ", "BLA125786", "2025-02", "Pfizer statement"]])
    return adds, gone


def _none(tmp_path):
    return tmp_path / "no_pipeline.csv", tmp_path / "no_others.csv"


def test_an_addition_is_marketed_with_its_statutory_floor(tmp_path):
    path = _db(tmp_path)
    adds, gone = _files(tmp_path)
    got = R.apply(path, adds, gone, *_none(tmp_path))
    conn = db.get_connection(path)
    row = conn.execute("SELECT a.is_marketed, e.expiry_date, e.source FROM assets a"
                       " JOIN exclusivities e ON e.asset_id = a.id"
                       " WHERE a.internal_code = 'BLA761310'").fetchone()
    conn.close()
    assert got == {"added": 1, "retired": 1, "pipeline": 0, "not_ours": 0}
    assert row["is_marketed"] == 1
    assert row["expiry_date"] == "2034-11-14" and row["source"] == "curated_register"


def test_a_withdrawn_product_is_unmarketed_and_the_change_is_snapshotted(tmp_path):
    path = _db(tmp_path)
    adds, gone = _files(tmp_path)
    R.apply(path, adds, gone, *_none(tmp_path))
    conn = db.get_connection(path)
    marketed = conn.execute("SELECT is_marketed FROM assets WHERE id = 10").fetchone()[0]
    snaps = conn.execute("SELECT COUNT(*) FROM snapshots WHERE source = 'curated_register'"
                         " AND entity_key = 'BLA125786'").fetchone()[0]
    conn.close()
    assert marketed == 0 and snaps == 1


def test_a_second_run_changes_nothing(tmp_path):
    path = _db(tmp_path)
    adds, gone = _files(tmp_path)
    R.apply(path, adds, gone, *_none(tmp_path))
    assert R.apply(path, adds, gone, *_none(tmp_path)) == {"added": 0, "retired": 0, "pipeline": 0, "not_ours": 0}
    conn = db.get_connection(path)
    floors = conn.execute("SELECT COUNT(*) FROM exclusivities").fetchone()[0]
    conn.close()
    assert floors == 1


def test_the_committed_files_cite_a_source_on_every_row():
    for path in (R.ADDITIONS, R.WITHDRAWN, R.PIPELINE, R.NOT_OURS):
        rows = R._rows(path)
        assert rows, path
        assert all(r["source"].strip() for r in rows), path


def test_a_product_with_no_application_is_named_by_its_brand(tmp_path):
    """TechneLite: made from Lantheus's revenue table, sold on 1 January 2026."""
    path = _db(tmp_path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (11, 1, 'Techne Lite', 1), (12, 1, 'Definity', 1)")
    conn.commit(); conn.close()
    gone = _write(tmp_path / "sold.csv",
                  ["ticker", "brand", "internal_code", "withdrawn_on", "source"],
                  [["ABBV", "Techne Lite", "", "2026-01-01", "10-Q"]])
    R.apply(path, tmp_path / "no.csv", gone, *_none(tmp_path))
    conn = db.get_connection(path)
    assert [tuple(r) for r in conn.execute(
        "SELECT id, is_marketed FROM assets WHERE id > 10 ORDER BY id")] == [(11, 0), (12, 1)]
    conn.close()


def test_a_pipeline_addition_is_made_once(tmp_path):
    path = _db(tmp_path)
    adds = _write(tmp_path / "pipe.csv",
                  ["ticker", "name", "internal_code", "modality", "source"],
                  [["ABBV", "tabelecleucel", "tab-cel", "cell therapy", "10-Q"]])
    none = tmp_path / "no.csv"
    assert R.apply(path, none, none, adds, none)["pipeline"] == 1
    assert R.apply(path, none, none, adds, none)["pipeline"] == 0


def test_a_product_the_company_never_owned_is_taken_out(tmp_path):
    """Rylaze sat under Axsome. One that carries revenue is left for a person."""
    path = _db(tmp_path)
    conn = db.get_connection(path)
    conn.executescript("""
        INSERT INTO assets (id, owner_company_id, brand_name, internal_code, is_marketed)
        VALUES (20, 1, 'Rylaze', 'BLA761179', 1), (21, 1, 'Xyrem', 'NDA21196', 1);
        INSERT INTO approvals (asset_id, region) VALUES (20, 'US');
        INSERT INTO asset_revenue (asset_id, fiscal_year, period, value) VALUES (21, 2025, 'FY', 1);
    """)
    conn.commit(); conn.close()
    wrong = _write(tmp_path / "wrong.csv",
                   ["ticker", "brand", "internal_code", "owner", "source"],
                   [["ABBV", "Rylaze", "BLA761179", "Jazz", "x"],
                    ["ABBV", "Xyrem", "NDA21196", "Jazz", "x"]])
    none = tmp_path / "no.csv"
    assert R.apply(path, none, none, none, wrong)["not_ours"] == 1
    conn = db.get_connection(path)
    assert not conn.execute("SELECT 1 FROM assets WHERE id = 20").fetchone()
    assert conn.execute("SELECT 1 FROM assets WHERE id = 21").fetchone()
    assert conn.execute("SELECT COUNT(*) FROM snapshots WHERE entity_key = 'ABBV:20'"
                        ).fetchone()[0] == 1
    conn.close()
