"""Book data defects the 2026-12-18 audit found (roadmap R10a): a committed seed value the
book never took (W5-11), a bought product on sale and valued at nil (W6-08), and a pending
deal's contingent payment taken at face (W6-10)."""
import pytest

from test_forecast import _sotp_db

SEED_HEADER = "ticker,brand,indication,region,scenario,key,year,value,text_value,unit,source,note\n"


def _kept_by_the_book(tmp_path):
    """The seed wrote 2.7 and the ledger says so; the row now holds 0.37 with no entry for
    it, and the file has moved on to 0.4: relutrigine's price row as the audit found it."""
    import assumptions as A
    import db
    path = _sotp_db(tmp_path)
    conn = db.get_connection(path)
    A.save(conn, 1, [{"key": "list_price_per_patient", "value": 2.7, "source": "s"}],
           reason="initial_seed")
    conn.execute("UPDATE assumptions SET value = 0.37 WHERE asset_id = 1"
                 " AND key = 'list_price_per_patient'")
    conn.commit()
    seeds = tmp_path / "seeds"
    seeds.mkdir()
    (seeds / "tst_tagrisso.csv").write_text(
        SEED_HEADER + "TST,Tagrisso,,US,base,list_price_per_patient,,0.4,,mm,company,\n")
    return conn, seeds


def test_a_row_the_file_now_states_differently_is_named_not_passed_over(tmp_path):
    import assumptions as A
    conn, seeds = _kept_by_the_book(tmp_path)
    try:
        got = A.reconcile_seeds(conn, seeds, dry_run=True)
    finally:
        conn.close()
    held = [w for w in got["withheld"] if w["key"] == "list_price_per_patient"]
    assert held == [{"asset_id": 1, "indication_id": None, "region": "US",
                     "scenario": "base", "key": "list_price_per_patient", "year": None,
                     "book": 0.37, "file": 0.4, "why": "changed since the seed wrote it"}]
    assert not any(c[1][4] == "list_price_per_patient" for c in got["changes"])


def test_an_adoption_hands_the_row_back_to_the_file(tmp_path, monkeypatch):
    import assumptions as A
    conn, seeds = _kept_by_the_book(tmp_path)
    adoptions = tmp_path / "adoptions.csv"
    adoptions.write_text("ticker,brand,region,key,held_value,reason,indication\n"
                         "TST,Tagrisso,US,list_price_per_patient,0.37,why,\n")
    monkeypatch.setattr(A, "ADOPTIONS", adoptions)
    try:
        got = A.reconcile_seeds(conn, seeds, dry_run=True)
    finally:
        conn.close()
    assert ("correct", (1, None, "US", "base", "list_price_per_patient", None)) in got["changes"]
    assert not [w for w in got["withheld"] if w["key"] == "list_price_per_patient"]


def test_relutrigine_takes_the_price_its_seed_states(book):
    """W5-11 on the book itself: the adoption hands Praxis's committed $400K back to the
    file, so the next load corrects it."""
    import assumptions as A
    row = book.execute(
        "SELECT value FROM assumptions WHERE asset_id = 2959 AND indication_id IS NULL"
        " AND key = 'list_price_per_patient' AND COALESCE(scenario, 'base') = 'base'"
        " ORDER BY id DESC LIMIT 1").fetchone()
    if row is None or abs((row[0] or 0) - 0.37) > 1e-9:
        pytest.skip("this book does not hold relutrigine at 0.37")
    got = A.reconcile_seeds(book, dry_run=True)
    assert any(kind == "correct" and ident[0] == 2959 and ident[4] == "list_price_per_patient"
               for kind, ident in got["changes"])


def _deal(monkeypatch, **price):
    import acquisitions
    import pending_acquisitions
    monkeypatch.setattr(pending_acquisitions, "for_company", lambda t: [
        {"asset": "Imcivree", "target": "Rhythm Pharmaceuticals, Inc.",
         "announced": "2026-12-14", "terms": "t"}])
    monkeypatch.setattr(acquisitions, "rows", lambda: [
        {"ticker": "AZN", "target": "Rhythm Pharmaceuticals, Inc.", "status": "agreed",
         "upfront_musd": "", "contingent_musd": "", "total_musd": "", **price}])
    import forecast_view as V
    return V._pending_deals("AZN", [{"asset_id": 9, "name": "Imcivree",
                                     "rnpv_share": 2800.0}])["deals"][0]


def test_a_contingent_price_is_listed_not_deducted(monkeypatch):
    """W6-10: AstraZeneca's Rhythm CVR pays on an approval the book does not value."""
    deal = _deal(monkeypatch, upfront_musd="10100.0", contingent_musd="1100.0",
                 total_musd="11200.0")
    assert deal["price_musd"] == 10100.0 and deal["contingent_musd"] == 1100.0


def test_a_price_with_no_contingent_part_is_unchanged(monkeypatch):
    assert _deal(monkeypatch, total_musd="1500")["price_musd"] == 1500.0
    assert _deal(monkeypatch, upfront_musd="1275")["price_musd"] == 1275.0
    both = _deal(monkeypatch, upfront_musd="41000", total_musd="41000")
    assert both["price_musd"] == 41000.0 and both["contingent_musd"] is None
    implied = _deal(monkeypatch, upfront_musd="2200", total_musd="3325")
    assert implied["price_musd"] == 2200.0 and implied["contingent_musd"] == 1125.0


def test_a_bought_product_on_sale_and_refused_is_named(tmp_path, monkeypatch):
    """W6-08: Vertex's price for Crinetics left net cash and Palsonify counted nil."""
    import assumptions as A
    import db
    import forecast_view as V
    path = _sotp_db(tmp_path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed,"
                 " modality) VALUES (3, 1, 'Palsonify', 1, 'small molecule')")
    A.save(conn, 3, [{"key": k, "value": v, "source": "t"} for k, v in (
        ("base_revenue", 82.42), ("cogs_pct", 0.1), ("sga_pct", 0.3), ("rd_pct", 0.2),
        ("tax_rate", 0.2), ("forecast_start_year", 2026), ("forecast_years", 5),
        ("risk_free", 0.04), ("beta", 1.0), ("erp", 0.05), ("pos", 1.0))]
        + [{"key": "therapy_mode", "text_value": "marketed", "source": "t"}])
    conn.commit()
    conn.close()
    calls = []

    def bought(conn, company_id, ticker, lines, as_of):
        calls.append([l.get("asset_id") for l in lines])
        return {3: {"target": "Crinetics Pharmaceuticals", "closed": "2026-09-01"}}
    monkeypatch.setattr(V, "_acquired", bought)
    v = V.company_verdict(path, "TST")
    assert any(r["asset_id"] == 3 for r in v["refused"])
    named = v["sotp"]["bought_not_valued"]
    assert [(u["asset_id"], u["target"], u["closed"]) for u in named] == [
        (3, "Crinetics Pharmaceuticals", "2026-09-01")]
    assert any(m.startswith("Palsonify: bought with Crinetics Pharmaceuticals (closed "
                            "2026-09-01) and on sale, but not valued")
               for m in v["sotp"]["missing"])
