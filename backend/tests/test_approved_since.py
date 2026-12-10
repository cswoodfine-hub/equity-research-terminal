"""An indication approved after the base year stays a layer (approved_indications)."""
import approved_indications as AI
from test_catalyst_outcomes import _book


def test_an_approval_after_the_base_year_is_found_by_its_words(tmp_path):
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO indications (id, name) VALUES (452, 'Polymyalgia Rheumatica'),"
                 " (453, 'Psoriasis')")
    conn.execute("INSERT INTO asset_indications (asset_id, indication_id, phase) VALUES"
                 " (10, 452, 'Phase 3'), (10, 453, 'Phase 4')")
    conn.execute("INSERT INTO regulatory_events (event_key, source, ticker, asset_id, kind, indication,"
                 " event_date, read_at) VALUES ('url:a', 'press_ir', 'AAA', 10, 'approval', 'adult patients"
                 " with polymyalgia rheumatica (PMR)', '2026-11-17', '2026-12-08')")
    conn.commit()
    assert AI.approved_since(conn, 10, "2025-12-31") == {452: "2026-11-17"}
    # Once a full year containing the approval is the base, it is in the base.
    assert AI.approved_since(conn, 10, "2026-12-31") == {}


def test_the_register_dates_an_approval_the_release_reader_never_saw(tmp_path, monkeypatch):
    """Regulatory events live in one book and began on 2026-11-18; the register is read too."""
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO indications (id, name) VALUES (460, 'Vitiligo')")
    conn.execute("INSERT INTO asset_indications (asset_id, indication_id, phase) VALUES (10, 460, 'Phase 3')")
    conn.commit()
    reg = tmp_path / "indication_approvals.csv"
    reg.write_text("# test\nticker,brand,indication,approval_date,application,quote,source_url\n"
                   "AAA,Rhapsido,Vitiligo,2026-11-23,NDA1/S-1,x,y\n"
                   "BBB,Rhapsido,Vitiligo,2026-01-02,NDA2,x,y\n")
    monkeypatch.setattr(AI, "REGISTER", reg)
    assert AI.approved_since(conn, 10, "2025-12-31") == {460: "2026-11-23"}
    assert AI.approved_since(conn, 10, "2026-12-31") == {}


def test_a_layer_outside_the_label_stays_a_layer_where_the_seed_says_so(tmp_path):
    """Trodelvy: the label's metastatic TNBC covers the words of the early TNBC layer."""
    import assumptions
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO indications (id, name) VALUES (470, 'Triple Negative Breast Neoplasms'),"
                 " (471, 'Hodgkin Disease')")
    conn.execute("INSERT INTO asset_indications (asset_id, indication_id, phase) VALUES"
                 " (10, 470, 'Phase 3'), (10, 471, 'Phase 3')")
    conn.execute("INSERT INTO labels (asset_id, setid, effective_time, indications_text) VALUES"
                 " (10, 's1', 'Jun 29, 2026', 'indicated for unresectable locally advanced or"
                 " metastatic triple negative breast cancer and for classical Hodgkin lymphoma"
                 " (Hodgkin disease).')")
    for ind, overlap in ((470, 0.0), (471, 1.0)):
        for key, value in (("base_pool_overlap_pct", overlap), ("pos", 0.439)):
            conn.execute("INSERT INTO assumptions (asset_id, indication_id, region, scenario, key,"
                         " value, source) VALUES (10, ?, 'US', 'base', ?, ?, 's')", (ind, key, value))
    # An approved indication that states an overlap and no odds is the product's own.
    conn.execute("INSERT INTO indications (id, name) VALUES (472, 'Breast Neoplasms')")
    conn.execute("INSERT INTO asset_indications (asset_id, indication_id, phase) VALUES (10, 472, 'Phase 3')")
    conn.execute("UPDATE labels SET indications_text = indications_text || ' And breast cancer.'")
    conn.execute("INSERT INTO assumptions (asset_id, indication_id, region, scenario, key, value,"
                 " source) VALUES (10, 472, 'US', 'base', 'base_pool_overlap_pct', 0.0, 's')")
    conn.commit()
    got = assumptions.load(conn, 10)
    inds = got["indications"]
    inds = inds.values() if isinstance(inds, dict) else inds
    by = {e["indication_id"]: e for e in inds}
    assert by[470]["approved"] is False and by[470].get("outside_label")
    assert by[471]["approved"] is True
    assert by[472]["approved"] is True


def test_a_recorded_approval_outranks_the_seeds_overlap_once_it_is_in_the_base(tmp_path, monkeypatch):
    """Rinvoq vitiligo: the seed says none of the pool is in the base, written before the
    approval; once a full year containing the approval is the base, it is in the base."""
    import assumptions
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO indications (id, name) VALUES (460, 'Vitiligo')")
    conn.execute("INSERT INTO asset_indications (asset_id, indication_id, phase) VALUES (10, 460, 'Phase 3')")
    conn.execute("INSERT INTO labels (asset_id, setid, effective_time, indications_text) VALUES"
                 " (10, 's1', 'Nov 23, 2026', 'indicated for nonsegmental vitiligo.')")
    conn.execute("INSERT INTO assumptions (asset_id, indication_id, region, scenario, key, value,"
                 " source) VALUES (10, 460, 'US', 'base', 'base_pool_overlap_pct', 0.0, 's')")
    conn.commit()
    reg = tmp_path / "indication_approvals.csv"
    reg.write_text("ticker,brand,indication,approval_date,application,quote,source_url\n"
                   "AAA,Rhapsido,Vitiligo,2026-11-23,NDA1/S-1,x,y\n")
    monkeypatch.setattr(AI, "REGISTER", reg)
    inds = assumptions.load(conn, 10)["indications"]
    entry = next(e for e in (inds.values() if isinstance(inds, dict) else inds) if e["indication_id"] == 460)
    assert entry["approved"] is True and not entry.get("outside_label")
