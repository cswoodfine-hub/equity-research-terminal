"""data/seed_row_adoptions.csv can name an indication's row as well as the product's own
(2026-12-11): Imaavy's myasthenia gravis uptake had no ledger entry and could not take
its re-solve from the seed file."""
import sqlite3

import assumptions as A


def test_an_adoption_names_the_indication_row_or_the_products(tmp_path):
    conn = sqlite3.connect(":memory:"); conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE companies (id INTEGER PRIMARY KEY, ticker TEXT);
        CREATE TABLE assets (id INTEGER PRIMARY KEY, owner_company_id INT, brand_name TEXT, generic_name TEXT);
        CREATE TABLE indications (id INTEGER PRIMARY KEY, name TEXT);
        INSERT INTO companies VALUES (1, 'JNJ');
        INSERT INTO assets VALUES (514, 1, 'Imaavy', 'nipocalimab');
        INSERT INTO indications VALUES (7, 'Myasthenia Gravis');""")
    path = tmp_path / "adoptions.csv"
    path.write_text("ticker,brand,region,key,held_value,reason,indication\n"
                    "JNJ,Imaavy,US,penetration_peak_pct,0.11162,why,Myasthenia Gravis\n"
                    "JNJ,Imaavy,US,base_revenue,100,why,\n"
                    "JNJ,Imaavy,US,pos,0.5,why,Nowhere\n")
    got = A.seed_row_adoptions(conn, path)
    assert got == {(514, 7, "US", "penetration_peak_pct"): 0.11162, (514, None, "US", "base_revenue"): 100.0}
