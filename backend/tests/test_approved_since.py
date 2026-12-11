"""An indication approved after the base year stays a layer (approved_indications)."""
import approved_indications as AI
import pytest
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


def test_a_register_row_dates_only_the_indication_it_names(tmp_path, monkeypatch):
    """A row for triple-negative breast cancer must not date the plain Breast Neoplasms
    layer: by words it did, and TROPION-Breast03 would have dropped out of Datroway."""
    import sqlite3
    import approved_indications as AI
    conn = sqlite3.connect(":memory:"); conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE companies (id INTEGER PRIMARY KEY, ticker TEXT);
        CREATE TABLE assets (id INTEGER PRIMARY KEY, owner_company_id INT, brand_name TEXT, generic_name TEXT);
        CREATE TABLE indications (id INTEGER PRIMARY KEY, name TEXT);
        CREATE TABLE asset_indications (asset_id INT, indication_id INT);
        INSERT INTO companies VALUES (1, 'AZN');
        INSERT INTO assets VALUES (781, 1, 'Datroway', 'datopotamab deruxtecan');
        INSERT INTO indications VALUES (61, 'Triple Negative Breast Neoplasms'), (140, 'Breast Neoplasms');
        INSERT INTO asset_indications VALUES (781, 61), (781, 140);""")
    register = tmp_path / "indication_approvals.csv"
    register.write_text("ticker,brand,indication,approval_date,application,quote,source_url\n"
                        "AZN,Datroway,Triple Negative Breast Neoplasms,2026-05-22,BLA,q,u\n")
    monkeypatch.setattr(AI, "REGISTER", register)
    assert AI.approved_since(conn, 781, "2025-12-31") == {61: "2026-05-22"}


def test_a_trailing_base_ends_with_its_last_quarter():
    import sqlite3
    import assumptions as A
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE assumptions (id INTEGER PRIMARY KEY, asset_id INT, key TEXT, indication_id INT, scenario TEXT, source TEXT)")
    conn.execute("INSERT INTO assumptions (asset_id, key, scenario, source) VALUES (277, 'base_revenue', 'base', "
                 "'trailing four quarters as filed, Q4 2025 to Q3 2026, 1 + 2 + 3 + 4 = 10mm USD')")
    conn.execute("INSERT INTO assumptions (asset_id, key, scenario, source) VALUES (1, 'base_revenue', 'base', 'FY2025 10-K')")
    assert A.base_period_end(conn, 277, "2025-12-31") == "2026-09-30"
    assert A.base_period_end(conn, 1, "2025-12-31") == "2025-12-31"


@pytest.mark.parametrize("day, approved", [("2020-03-01", True), ("2099-03-01", False)])
def test_a_registered_approval_the_label_cannot_read_retires_its_layer_once_in_the_base(
        tmp_path, monkeypatch, day, approved):
    """Keytruda's cystectomy bladder cancer is a sub-population the label test never reads
    as approved: once the base holds the approval, the register must retire the layer."""
    import assumptions
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO financials (company_id, period_end, period_type, metric, value, fiscal_year)"
                 " VALUES (1, '2025-12-31', 'FY', 'Revenues', 1.0, 2025)")
    conn.execute("INSERT INTO indications (id, name) VALUES (461, 'Muscle-invasive bladder cancer treated with radical cystectomy')")
    conn.execute("INSERT INTO asset_indications (asset_id, indication_id, phase) VALUES (10, 461, 'Phase 3')")
    conn.execute("INSERT INTO assumptions (asset_id, indication_id, region, scenario, key, value,"
                 " source) VALUES (10, 461, 'US', 'base', 'base_pool_overlap_pct', 0.0, 's')")
    conn.commit()
    reg = tmp_path / "indication_approvals.csv"
    reg.write_text("ticker,brand,indication,approval_date,application,quote,source_url\n"
                   f"AAA,Rhapsido,Muscle-invasive bladder cancer treated with radical cystectomy,{day},BLA1/S-1,x,y\n")
    monkeypatch.setattr(AI, "REGISTER", reg)
    inds = assumptions.load(conn, 10)["indications"]
    entry = next(e for e in (inds.values() if isinstance(inds, dict) else inds) if e["indication_id"] == 461)
    assert bool(entry["approved"]) is approved


@pytest.mark.parametrize("label, youngest, reaches", [
    ("Leqvio is indicated in adults and pediatric patients 12 years of age and older with heterozygous familial hypercholesterolemia.", 6, False),
    ("Leqvio is indicated in adults and pediatric patients 12 years of age and older with heterozygous familial hypercholesterolemia.", 12, True),
    ("Rinvoq is indicated for ulcerative colitis in adults. Rinvoq is indicated for pediatric patients 2 years and older with polyarticular juvenile idiopathic arthritis.", 2, False),
    ("Dojolvi is indicated as a source of calories for pediatric and adult patients with long-chain fatty acid oxidation disorders.", 0, True),
])
def test_a_paediatric_pairing_needs_the_disease_and_the_age_in_one_sentence(label, youngest, reaches):
    import indication_mapping as M
    disease = {"Leqvio": "heterozygous familial hypercholesterolemia", "Rinvoq": "ulcerative colitis",
               "Dojolvi": "long-chain fatty acid oxidation disorders"}[label.split()[0]]
    assert AI._label_reaches(label, set(M.tokens(disease)), youngest) is reaches


def test_two_products_sharing_a_paediatric_term_keep_their_own_ages():
    ages = AI.paediatric_ages()
    term = "pediatric homozygous familial hypercholesterolemia"
    assert ages[("nvs", "leqvio", term)] == 2 and ages[("arwr", "zodasiran", term)] == 12


@pytest.mark.parametrize("label", [
    "VRAYLAR is indicated for: • Treatment of schizophrenia in adult and pediatric patients 13 years of age and older "
    "• Treatment of depressive episodes associated with bipolar I disorder (bipolar depression) in adult patients",
    "Treatment of schizophrenia in adults and pediatric patients 10 years of age and older (1) Treatment of depressive "
    "episodes associated with bipolar I disorder (bipolar depression) in adults (1)",
    "Moderately to severely active ulcerative colitis (UC), XELJANZ (tablets and oral solution) are indicated for the "
    "treatment of pediatric patients 2 years of age and older with: active polyarticular course juvenile idiopathic arthritis",
])
def test_a_claim_ends_at_a_bullet_a_section_marker_or_a_new_indicated(label):
    import indication_mapping as M
    disease = "ulcerative colitis" if "colitis" in label else "bipolar depression"
    assert AI._label_reaches(label, set(M.tokens(disease)), 10) is False
