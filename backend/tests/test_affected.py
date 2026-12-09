"""Which companies a change moves through the model (affected.py)."""
import db
import affected


def test_a_change_reaches_its_partner_and_its_pool_rivals(tmp_path):
    path = str(tmp_path / "b.db")
    db.init(path)
    c = db.get_connection(path)
    for i, t in enumerate(("STOK", "BIIB", "LLY", "NVO", "AZN"), 1):
        c.execute("INSERT INTO companies (id, ticker, name) VALUES (?, ?, ?)", (i, t, t))
        c.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                  " VALUES (?, ?, ?, 0)", (i, i, f"drug{i}"))
    c.execute("INSERT INTO indications (id, name) VALUES (1, 'Obesity'), (2, 'Dravet')")
    # STOK's drug names BIIB as partner; LLY and NVO share the obesity pool.
    c.execute("INSERT INTO assumptions (asset_id, region, scenario, key, text_value)"
              " VALUES (1, 'US', 'base', 'partner_ticker', 'BIIB')")
    for asset, ind in ((1, 2), (3, 1), (4, 1), (5, 2)):
        c.execute("INSERT INTO assumptions (asset_id, indication_id, region, scenario, key,"
                  " value) VALUES (?, ?, 'US', 'base', 'prevalence', 1000)", (asset, ind))
    c.execute("INSERT INTO assumption_edits (asset_id, region, scenario, key, op, changed_at,"
              " ticker) VALUES (1, 'US', 'base', 'pos', 'update', '2026-12-08 14:00:00', 'STOK')")
    c.commit()
    hit = affected.touched(c, "2026-12-08 13:00:00")
    assert hit == {"STOK"}
    got = affected.reach(c, hit)
    assert got[0] == "STOK" and "BIIB" in got and "AZN" in got     # partner, Dravet rival
    assert "LLY" not in got and "NVO" not in got
    assert affected.reach(c, {"LLY"})[:1] == ["LLY"] and "NVO" in affected.reach(c, {"LLY"})
