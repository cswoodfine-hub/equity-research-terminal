"""Folding a derived compound into the marketed product it turns out to be."""

import pytest

import asset_merge
import db
from fetchers.approvals_openfda import parse_drugsfda


def _seed(tmp_path):
    path = str(tmp_path / "merge.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (ticker, name) VALUES ('LLY', 'Eli Lilly')")
    conn.execute("INSERT INTO companies (ticker, name) VALUES ('MRK', 'Merck')")
    conn.commit()
    return path, conn


def _asset(conn, ticker, brand=None, generic=None, marketed=0, code=None):
    cid = conn.execute("SELECT id FROM companies WHERE ticker = ?",
                       (ticker,)).fetchone()["id"]
    cur = conn.execute(
        "INSERT INTO assets (owner_company_id, brand_name, generic_name,"
        "                    internal_code, is_marketed) VALUES (?, ?, ?, ?, ?)",
        (cid, brand, generic, code, marketed))
    conn.commit()
    return cur.lastrowid


def _trial(conn, asset_id, nct):
    conn.execute("INSERT INTO trials (nct_id, asset_id, title, phase)"
                 " VALUES (?, ?, 'A study', 'Phase 4')", (nct, asset_id))
    conn.commit()


def test_reads_the_generic_name_off_the_payload():
    payload = {"results": [{
        "application_number": "NDA216059",
        "products": [{"brand_name": "JAYPIRCA", "marketing_status": "Prescription",
                      "active_ingredients": [{"name": "PIRTOBRUTINIB",
                                              "strength": "50MG"}]}],
        "submissions": [{"submission_type": "ORIG", "submission_status": "AP",
                         "submission_status_date": "20230127"}],
    }]}
    row = parse_drugsfda(payload, "LLY")[0]
    assert row["brand"] == "Jaypirca"
    assert row["generic"] == "Pirtobrutinib"


def test_falls_back_to_the_openfda_block():
    payload = {"results": [{
        "application_number": "BLA125469",
        "openfda": {"generic_name": ["DULAGLUTIDE"]},
        "products": [{"brand_name": "TRULICITY"}],
        "submissions": [{"submission_type": "ORIG", "submission_status": "AP",
                         "submission_status_date": "20140918"}],
    }]}
    assert parse_drugsfda(payload, "LLY")[0]["generic"] == "Dulaglutide"


def test_states_no_generic_when_the_payload_gives_none():
    payload = {"results": [{
        "application_number": "NDA000001",
        "products": [{"brand_name": "SOMETHING"}],
        "submissions": [{"submission_type": "ORIG", "submission_status": "AP",
                         "submission_status_date": "20200101"}],
    }]}
    assert parse_drugsfda(payload, "LLY")[0]["generic"] is None


def test_merges_the_derived_row_into_the_marketed_one(tmp_path):
    path, conn = _seed(tmp_path)
    marketed = _asset(conn, "LLY", brand="Jaypirca", generic="Pirtobrutinib",
                      marketed=1, code="NDA216059")
    derived = _asset(conn, "LLY", generic="Pirtobrutinib")
    _trial(conn, derived, "NCT0001")
    _trial(conn, derived, "NCT0002")
    conn.close()

    got = asset_merge.merge(path)
    assert (got["merged"], got["trials_moved"], got["by_code"], got["by_brand"]) \
        == (1, 2, 0, 0)

    conn = db.get_connection(path)
    assert conn.execute("SELECT COUNT(*) FROM assets WHERE id = ?",
                        (derived,)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM trials WHERE asset_id = ?",
                        (marketed,)).fetchone()[0] == 2
    conn.close()

    # A second run has nothing left to do.
    got = asset_merge.merge(path)
    assert (got["merged"], got["trials_moved"], got["by_code"], got["by_brand"]) \
        == (0, 0, 0, 0)


def test_never_merges_across_companies(tmp_path):
    path, conn = _seed(tmp_path)
    _asset(conn, "MRK", brand="Keytruda", generic="Pembrolizumab", marketed=1)
    derived = _asset(conn, "LLY", generic="Pembrolizumab")
    _trial(conn, derived, "NCT0003")
    conn.close()

    # Two firms can name the same molecule; a merge across owners would invent a
    # relationship the data does not state.
    assert asset_merge.merge(path)["merged"] == 0


def test_leaves_an_ambiguous_name_alone(tmp_path):
    path, conn = _seed(tmp_path)
    _asset(conn, "LLY", brand="Brand one", generic="Shared", marketed=1)
    _asset(conn, "LLY", brand="Brand two", generic="Shared", marketed=1)
    derived = _asset(conn, "LLY", generic="Shared")
    _trial(conn, derived, "NCT0004")
    conn.close()

    # A name held by two marketed rows identifies neither.
    assert asset_merge.merge(path)["merged"] == 0


def test_moves_the_rows_that_hang_off_the_derived_asset(tmp_path):
    path, conn = _seed(tmp_path)
    marketed = _asset(conn, "LLY", brand="Jaypirca", generic="Pirtobrutinib",
                      marketed=1)
    derived = _asset(conn, "LLY", generic="Pirtobrutinib")
    _trial(conn, derived, "NCT0005")
    conn.execute("INSERT INTO product_notes (asset_id, thesis) VALUES (?, 'mine')",
                 (derived,))
    conn.execute("INSERT INTO trial_asset_map (nct_id, asset_id) VALUES ('NCT0005', ?)",
                 (derived,))
    conn.commit()
    conn.close()

    assert asset_merge.merge(path)["merged"] == 1

    conn = db.get_connection(path)
    note = conn.execute("SELECT asset_id, thesis FROM product_notes").fetchone()
    mapped = conn.execute("SELECT asset_id FROM trial_asset_map").fetchone()
    conn.close()
    assert note["asset_id"] == marketed and note["thesis"] == "mine"
    assert mapped["asset_id"] == marketed


def test_a_readout_on_a_pair_both_rows_hold_follows_the_survivor(tmp_path):
    """Osavampator and NBI-1065845 each carried major depression with a readout linked
    to it. Folding one into the other deleted the loser's copy of the pair while the
    readout still pointed at it, and the foreign key stopped the merge."""
    path, conn = _seed(tmp_path)
    marketed = _asset(conn, "LLY", brand="Jaypirca", generic="Pirtobrutinib",
                      marketed=1)
    derived = _asset(conn, "LLY", generic="Pirtobrutinib")
    _trial(conn, derived, "NCT0006")
    conn.execute("INSERT INTO indications (id, name) VALUES (3, 'Lymphoma')")
    keep = conn.execute("INSERT INTO asset_indications (asset_id, indication_id, region)"
                        " VALUES (?, 3, 'US')", (marketed,)).lastrowid
    gone = conn.execute("INSERT INTO asset_indications (asset_id, indication_id, region)"
                        " VALUES (?, 3, 'US')", (derived,)).lastrowid
    cid = conn.execute("SELECT id FROM companies WHERE ticker = 'LLY'").fetchone()[0]
    conn.execute("INSERT INTO catalysts (company_id, asset_id, catalyst_type, title,"
                 " status, asset_indication_id) VALUES (?, ?, 'readout', 'r',"
                 " 'pending', ?)", (cid, derived, gone))
    conn.commit()
    conn.close()

    assert asset_merge.merge(path)["merged"] == 1

    conn = db.get_connection(path)
    row = conn.execute("SELECT asset_id, asset_indication_id FROM catalysts").fetchone()
    conn.close()
    assert row["asset_id"] == marketed and row["asset_indication_id"] == keep


# --- the second pass: two derived rows for one programme -------------------------------

def _codes(name):
    return asset_merge.development_codes(name)


def test_a_code_is_read_out_of_a_parenthetical():
    """canonical() strips parentheticals, which is right for a study's own abbreviation
    and wrong for the development code Dyne registers its Phase 3 under."""
    assert _codes("zeleciment basivarsen (DYNE-101)") == {"DYNE-101"}


def test_a_target_is_not_a_development_code():
    """"KYV-101 anti-CD19 CAR-T cell therapy" names one programme, not two."""
    assert _codes("KYV-101 anti-CD19 CAR-T cell therapy") == {"KYV-101"}


def test_a_growth_factor_is_not_a_development_code():
    """Ultragenyx's 10-Q says a competitor could 'target FGF23', the hormone Crysvita
    binds, and the filing reader wrote FGF23 as an Ultragenyx programme."""
    assert _codes("approaches that target FGF23 in Latin America") == set()


def test_an_isotope_is_not_a_development_code():
    assert _codes("[177Lu]Lu-PSMA-617") == {"PSMA-617"}


def test_two_spellings_of_one_programme_merge(tmp_path):
    """Dyne's Phase 1/2 registers DYNE-101 and its Phase 3 registers the same drug under
    its INN with the code in brackets. The pipeline showed four programmes for two."""
    path, conn = _seed(tmp_path)
    bare = _asset(conn, "LLY", generic="DYNE-101")
    named = _asset(conn, "LLY", generic="zeleciment basivarsen (DYNE-101)")
    _trial(conn, bare, "NCT0101")
    _trial(conn, named, "NCT0102")
    conn.close()

    result = asset_merge.merge(path)
    assert result["by_code"] == 1
    assert result["trials_moved"] == 1

    conn = db.get_connection(path)
    rows = conn.execute("SELECT id, generic_name, internal_code FROM assets").fetchall()
    trials = conn.execute("SELECT COUNT(*) FROM trials WHERE asset_id = ?",
                          (named,)).fetchone()[0]
    conn.close()
    assert len(rows) == 1
    # The survivor is the name that carries both the INN and the code, and the code that
    # identified the merge is written down.
    assert rows[0]["generic_name"] == "zeleciment basivarsen (DYNE-101)"
    assert rows[0]["internal_code"] == "DYNE-101"
    assert trials == 2

    assert asset_merge.merge(path)["by_code"] == 0


def test_the_row_with_the_most_trials_survives(tmp_path):
    path, conn = _seed(tmp_path)
    busy = _asset(conn, "LLY", generic="AZD6234")
    quiet = _asset(conn, "LLY", generic="AZD6234 Formulation 1 given weekly")
    _trial(conn, busy, "NCT0201")
    _trial(conn, busy, "NCT0202")
    _trial(conn, quiet, "NCT0203")
    conn.close()

    asset_merge.merge(path)
    conn = db.get_connection(path)
    rows = conn.execute("SELECT id FROM assets").fetchall()
    conn.close()
    assert [r["id"] for r in rows] == [busy]


def test_a_combination_is_not_a_duplicate(tmp_path):
    """"MET233 and MET097" is two compounds. Folding it into MET097 would attribute one
    drug's study to the other."""
    path, conn = _seed(tmp_path)
    single = _asset(conn, "LLY", generic="MET097")
    combo = _asset(conn, "LLY", generic="MET233 and MET097")
    _trial(conn, single, "NCT0301")
    _trial(conn, combo, "NCT0302")
    conn.close()

    assert asset_merge.merge(path)["by_code"] == 0


def test_a_diagnostic_and_a_therapeutic_are_not_one_programme(tmp_path):
    """Novartis develops [68Ga]Ga-DWJ155 for imaging and [177Lu]Lu-DWJ155 to treat. Same
    targeting molecule, two products."""
    path, conn = _seed(tmp_path)
    imaging = _asset(conn, "LLY", generic="[68Ga]Ga-DWJ155")
    therapy = _asset(conn, "LLY", generic="[177Lu]Lu-DWJ155")
    _trial(conn, imaging, "NCT0401")
    _trial(conn, therapy, "NCT0402")
    conn.close()

    assert asset_merge.merge(path)["by_code"] == 0


def test_the_same_isotope_written_two_ways_still_merges(tmp_path):
    path, conn = _seed(tmp_path)
    one = _asset(conn, "LLY", generic="68Ga-NNS309")
    two = _asset(conn, "LLY", generic="[68Ga]Ga-NNS309")
    _trial(conn, one, "NCT0501")
    _trial(conn, two, "NCT0502")
    conn.close()

    assert asset_merge.merge(path)["by_code"] == 1


def test_the_code_pass_never_crosses_companies(tmp_path):
    path, conn = _seed(tmp_path)
    mine = _asset(conn, "LLY", generic="ABC-101")
    theirs = _asset(conn, "MRK", generic="ABC-101")
    _trial(conn, mine, "NCT0601")
    _trial(conn, theirs, "NCT0602")
    conn.close()

    assert asset_merge.merge(path)["by_code"] == 0


def test_a_marketed_row_is_left_to_the_first_pass(tmp_path):
    """The code pass only folds derived rows. Two marketed products can share a token,
    and Novartis markets both Locametz and Netspot as gallium Ga-68 agents."""
    path, conn = _seed(tmp_path)
    _asset(conn, "LLY", generic="Gallium Ga-68 Gozetotide", marketed=1)
    _asset(conn, "LLY", generic="Gallium Dotatate Ga-68", marketed=1)
    conn.close()

    got = asset_merge.merge(path)
    assert (got["merged"], got["trials_moved"], got["by_code"], got["by_brand"]) \
        == (0, 0, 0, 0)


# --- one product filed under several application numbers -------------------

def test_a_salt_is_the_same_molecule():
    """Calquence is filed as acalabrutinib and acalabrutinib maleate, Mekinist as
    trametinib and trametinib dimethyl sulfoxide. A salt is how a molecule is formulated,
    not which molecule it is."""
    same = asset_merge.canonical_generic
    assert same("Acalabrutinib") == same("Acalabrutinib Maleate")
    assert same("Trametinib") == same("Trametinib Dimethyl Sulfoxide")
    assert same("Lenacapavir") == same("Lenacapavir Sodium")
    assert same("Ivabradine") == same("Ivabradine Hydrochloride")


def test_a_different_active_is_not_a_salt():
    """Emend covers aprepitant and fosaprepitant, an oral drug and an intravenous prodrug.
    They differ before any salt is stripped, so they stay apart."""
    same = asset_merge.canonical_generic
    assert same("Aprepitant") != same("Fosaprepitant Dimeglumine")


def test_seven_applications_for_one_drug_become_one_product(tmp_path):
    """Zithromax is seven NDAs for azithromycin, one per formulation and strength. Left
    alone the universe counts one product as seven, and every revenue, exclusivity and
    indication lookup sees a fraction of it."""
    path, conn = _seed(tmp_path)
    ids = [_asset(conn, "LLY", brand="Zithromax", generic="Azithromycin", marketed=1,
                  code=f"NDA5071{n}") for n in range(7)]
    conn.commit()
    out = asset_merge.merge(path)
    assert out["by_formulation"] == 6
    conn = db.get_connection(path)
    rows = conn.execute("SELECT id FROM assets WHERE brand_name = 'Zithromax'").fetchall()
    assert [r["id"] for r in rows] == [min(ids)]      # the oldest survives, stably
    conn.close()


def test_two_brands_of_one_molecule_are_left_alone(tmp_path):
    """Same molecule, different brand, is two products. Folding them would merge a
    company's own competitor into it."""
    path, conn = _seed(tmp_path)
    _asset(conn, "LLY", brand="Brandone", generic="Azithromycin", marketed=1, code="NDA1")
    _asset(conn, "LLY", brand="Brandtwo", generic="Azithromycin", marketed=1, code="NDA2")
    conn.commit()
    assert asset_merge.merge(path)["by_formulation"] == 0


def test_one_brand_covering_two_molecules_is_left_alone(tmp_path):
    path, conn = _seed(tmp_path)
    _asset(conn, "LLY", brand="Emend", generic="Aprepitant", marketed=1, code="NDA1")
    _asset(conn, "LLY", brand="Emend", generic="Fosaprepitant Dimeglumine",
           marketed=1, code="NDA2")
    conn.commit()
    assert asset_merge.merge(path)["by_formulation"] == 0


def test_two_companies_are_never_merged(tmp_path):
    path, conn = _seed(tmp_path)
    _asset(conn, "LLY", brand="Same", generic="Azithromycin", marketed=1, code="NDA1")
    _asset(conn, "MRK", brand="Same", generic="Azithromycin", marketed=1, code="NDA2")
    conn.commit()
    assert asset_merge.merge(path)["by_formulation"] == 0


# --- the merge has to survive the next refresh -----------------------------

def test_an_absorbed_application_number_still_resolves(tmp_path):
    """A product is looked up by application number, so a folded row would be recreated by
    the next openFDA or Orange Book refresh and the merge would undo itself daily."""
    import assets_util
    path, conn = _seed(tmp_path)
    keep = _asset(conn, "LLY", brand="Zithromax", generic="Azithromycin", marketed=1,
                  code="NDA1")
    _asset(conn, "LLY", brand="Zithromax", generic="Azithromycin", marketed=1, code="NDA2")
    conn.commit()
    asset_merge.merge(path)
    conn = db.get_connection(path)
    company = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    again = assets_util.upsert_asset(conn, company, "NDA2", "Zithromax",
                                     "Azithromycin", "small molecule")
    assert again == keep
    assert conn.execute("SELECT COUNT(*) FROM assets WHERE brand_name='Zithromax'"
                        ).fetchone()[0] == 1
    conn.close()


def test_the_earliest_paragraph_iv_is_the_one_kept(tmp_path):
    """Two formulations are challenged separately and the table holds one row per asset,
    so the merge has to choose. Keeping the survivor's own date put Ozempic's first
    challenge two and a half years late and Nexium's eight years late."""
    path, conn = _seed(tmp_path)
    keep = _asset(conn, "LLY", brand="Ozempic", generic="Semaglutide", marketed=1,
                  code="NDA1")
    other = _asset(conn, "LLY", brand="Ozempic", generic="Semaglutide", marketed=1,
                   code="NDA2")
    conn.execute("INSERT INTO patent_challenges (asset_id, application_number,"
                 " first_submission) VALUES (?, 'NDA1', '2024-07-15')", (keep,))
    conn.execute("INSERT INTO patent_challenges (asset_id, application_number,"
                 " first_submission) VALUES (?, 'NDA2', '2021-12-06')", (other,))
    conn.commit()
    asset_merge.merge(path)
    conn = db.get_connection(path)
    rows = conn.execute("SELECT asset_id, first_submission FROM patent_challenges").fetchall()
    assert len(rows) == 1
    assert rows[0]["first_submission"] == "2021-12-06"
    conn.close()


def test_a_collapse_that_drops_a_row_says_so(tmp_path):
    """A row that will not move collided with one the survivor already holds. Reported,
    because a real loss would look exactly the same in silence."""
    path, conn = _seed(tmp_path)
    a = _asset(conn, "LLY", brand="Zithromax", generic="Azithromycin", marketed=1, code="N1")
    b = _asset(conn, "LLY", brand="Zithromax", generic="Azithromycin", marketed=1, code="N2")
    for asset_id in (a, b):
        conn.execute("INSERT INTO patent_challenges (asset_id, application_number,"
                     " first_submission) VALUES (?, 'X', '2024-01-01')", (asset_id,))
    conn.commit()
    out = asset_merge.merge(path)
    assert out["duplicate_rows_collapsed"].get("patent_challenges") == 1


def test_folding_is_idempotent(tmp_path):
    path, conn = _seed(tmp_path)
    for n in range(4):
        _asset(conn, "LLY", brand="Neoral", generic="Cyclosporine", marketed=1,
               code=f"NDA{n}")
    conn.commit()
    assert asset_merge.merge(path)["by_formulation"] == 3
    assert asset_merge.merge(path)["by_formulation"] == 0


# --- the self-reference that stopped the daily refresh ---------------------
# Molecule grouping points a row at the head of its own molecule, in
# assets.molecule_id. Nothing moved that pointer on a merge, so absorbing a head
# broke a foreign key and every scheduled run died on it for five days, on Otezla.

def test_the_schema_walk_finds_the_assets_table_pointing_at_itself(tmp_path):
    import assets_util
    path, conn = _seed(tmp_path)
    columns = assets_util.referring_columns(conn)
    assert ("assets", "molecule_id") in columns
    assert ("trials", "asset_id") in columns
    # The older helper still answers the question its callers ask: other tables,
    # keyed by asset_id, which is the shape their SQL is written around.
    tables = assets_util.referring_tables(conn)
    assert "assets" not in tables and "trials" in tables
    conn.close()


def test_absorbing_a_molecule_head_repoints_its_siblings(tmp_path):
    path, conn = _seed(tmp_path)
    marketed = _asset(conn, "MRK", brand="Otezla", generic="Apremilast",
                      marketed=1, code="NDA205437")
    derived = _asset(conn, "MRK", generic="Apremilast")
    # The row about to be absorbed is the head of the molecule, and the row absorbing
    # it is one of the rows naming it. That is the Otezla case exactly, and it raised
    # IntegrityError: FOREIGN KEY constraint failed on every scheduled run.
    conn.execute("UPDATE assets SET molecule_id = ? WHERE id IN (?, ?)",
                 (derived, derived, marketed))
    conn.commit()
    conn.close()

    assert asset_merge.merge(path)["merged"] == 1

    conn = db.get_connection(path)
    assert conn.execute("SELECT COUNT(*) FROM assets WHERE id = ?",
                        (derived,)).fetchone()[0] == 0
    # The survivor heads the molecule it just absorbed the head of, which is the
    # convention the rest of the table already keeps.
    head = conn.execute("SELECT molecule_id FROM assets WHERE id = ?",
                        (marketed,)).fetchone()["molecule_id"]
    assert head == marketed
    conn.close()


def test_the_orphan_prune_will_not_delete_a_row_another_asset_names(tmp_path):
    import trial_mapping
    path, conn = _seed(tmp_path)
    head = _asset(conn, "LLY", generic="Retatrutide")
    sibling = _asset(conn, "LLY", generic="Retatrutide", marketed=1)
    conn.execute("UPDATE assets SET molecule_id = ? WHERE id = ?", (head, sibling))
    conn.commit()
    conn.close()

    trial_mapping.prune_orphan_pipeline_assets(path)

    conn = db.get_connection(path)
    assert conn.execute("SELECT COUNT(*) FROM assets WHERE id = ?",
                        (head,)).fetchone()[0] == 1
    conn.close()


def test_one_brand_under_one_application_number_is_one_product(tmp_path):
    """Novartis had Kesimpta twice, both BLA125326, both seeded and both counted, which
    put $4,426mm of revenue and a whole forecast into the company twice. Two identified
    rows are normally left alone because choosing between them would throw one away on a
    spelling; where they carry the same application number there is no spelling to
    choose between."""
    path = str(tmp_path / "m.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'NVS', 'Novartis')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name,"
                 " internal_code, is_marketed) VALUES"
                 " (1, 1, 'Kesimpta', 'Ofatumumab', 'BLA125326', 1)")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name,"
                 " internal_code, is_marketed) VALUES"
                 " (2, 1, 'Kesimpta', NULL, 'BLA125326', 1)")
    conn.execute("INSERT INTO approvals (asset_id, region, agency, approval_date,"
                 " application_number) VALUES (1, 'US', 'FDA', '2020-08-20', 'BLA125326')")
    conn.commit()
    assert asset_merge.find_brand_duplicates(conn, 1) == [(1, [2])]
    conn.close()


def test_the_application_number_is_read_from_the_approval_where_the_row_has_no_code(
        tmp_path):
    """Novartis's second Kesimpta row carries no code and no generic, only an approval,
    so it reads as identified and the codes it shared with the first were {BLA125326, ""}.
    The number is the same either way it is written down."""
    path = str(tmp_path / "m3.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'NVS', 'Novartis')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name,"
                 " internal_code, is_marketed) VALUES"
                 " (1, 1, 'Kesimpta', 'Ofatumumab', 'BLA125326', 1)")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name,"
                 " internal_code, is_marketed) VALUES (2, 1, 'Kesimpta', NULL, NULL, 1)")
    for asset in (1, 2):
        conn.execute("INSERT INTO approvals (asset_id, region, agency, approval_date,"
                     " application_number) VALUES (?, 'US', 'FDA', '2020-08-20',"
                     " 'BLA125326')", (asset,))
    conn.commit()
    assert asset_merge.find_brand_duplicates(conn, 1) == [(1, [2])]
    conn.close()


def test_a_leading_zero_does_not_make_a_second_application(tmp_path):
    """Lantheus files Definity's as NDA021064 on one row and NDA21064 on the other, which
    is one application written two ways, and left two rows for one product."""
    path = str(tmp_path / "m4.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'LNTH', 'Lantheus')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name,"
                 " internal_code, is_marketed) VALUES"
                 " (1, 1, 'Definity', 'Perflutren', 'NDA21064', 1)")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name,"
                 " internal_code, is_marketed) VALUES"
                 " (2, 1, 'Definity', NULL, 'NDA021064', 1)")
    conn.execute("INSERT INTO approvals (asset_id, region, agency, approval_date,"
                 " application_number) VALUES (1, 'US', 'FDA', '2001-07-31', 'NDA021064')")
    conn.commit()
    assert asset_merge.find_brand_duplicates(conn, 1) == [(1, [2])]
    assert asset_merge.canonical_application("NDA021064") == "NDA21064"
    conn.close()


def test_a_stereo_descriptor_belongs_to_the_salt_and_not_the_molecule():
    """Exelixis files Cabometyx's ingredient as "Cabozantinib S-Malate". Taking the salt
    alone left "cabozantinibs", which no longer matched the plain compound row."""
    assert asset_merge.canonical_generic("Cabozantinib S-Malate") == "cabozantinib"
    assert asset_merge.canonical_generic("Cabozantinib") == "cabozantinib"


def test_a_lone_letter_that_names_the_molecule_is_kept():
    """The rule is for a descriptor against a salt, not for every single letter: these
    are different molecules and collapsing them would merge two products."""
    assert (asset_merge.canonical_generic("Penicillin G Potassium")
            != asset_merge.canonical_generic("Penicillin V Potassium"))
    assert asset_merge.canonical_generic("Amphotericin B") == "amphotericinb"


def test_two_products_sharing_a_brand_and_not_a_code_are_left_alone(tmp_path):
    """The rule it relaxes still holds everywhere else: two rows that share a brand and
    carry different applications are two products, and picking one would lose the other."""
    path = str(tmp_path / "m2.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'NVS', 'Novartis')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name,"
                 " internal_code, is_marketed) VALUES"
                 " (1, 1, 'Emend', 'Aprepitant', 'NDA21549', 1)")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name,"
                 " internal_code, is_marketed) VALUES"
                 " (2, 1, 'Emend', 'Fosaprepitant', 'NDA22023', 1)")
    conn.commit()
    assert asset_merge.find_brand_duplicates(conn, 1) == []
    conn.close()


# --- a programme answers to its INN -------------------------------------------------

def _names_file(tmp_path, rows):
    path = tmp_path / "programme_names.csv"
    path.write_text("# test\nticker,name,inn,source\n"
                    + "".join(f"{t},{n},{i},a filing\n" for t, n, i in rows))
    return path


def test_a_derived_row_takes_the_inn_and_keeps_its_old_spelling_as_an_alias(tmp_path):
    """Praxis files relutrigine as "1.0mg/kg/day PRAX-562" and the code pass keeps that
    spelling. A seed and a decision date join on the name, so neither reached it."""
    path, conn = _seed(tmp_path)
    row = _asset(conn, "LLY", generic="1.0mg/kg/day PRAX-562", code="PRAX-562")
    names = _names_file(tmp_path, [("LLY", "PRAX-562", "relutrigine")])

    assert asset_merge.name_programmes(conn, names)["renamed"] == 1
    assert conn.execute("SELECT generic_name FROM assets WHERE id = ?",
                        (row,)).fetchone()[0] == "relutrigine"
    alias = conn.execute("SELECT asset_id, note FROM asset_aliases"
                         " WHERE internal_code = '1.0mg/kg/day PRAX-562'").fetchone()
    assert alias["asset_id"] == row and alias["note"].startswith("curated:")
    # Idempotent: the row already carries its INN.
    assert asset_merge.name_programmes(conn, names) == {"renamed": 0, "skipped": []}
    conn.close()


def test_a_marketed_row_a_shared_spelling_and_an_existing_inn_are_each_left_alone(tmp_path):
    path, conn = _seed(tmp_path)
    sold = _asset(conn, "LLY", brand="Jaypirca", generic="LOXO-305", marketed=1)
    first = _asset(conn, "LLY", generic="vormatrogine")
    second = _asset(conn, "LLY", generic="20 mg vormatrogine", code="vormatrogine")
    holder = _asset(conn, "MRK", generic="elsunersen")
    arm = _asset(conn, "MRK", generic="1mg elsunersen")
    names = _names_file(tmp_path, [("LLY", "LOXO-305", "pirtobrutinib"),
                                   ("LLY", "vormatrogine", "vormatrigine"),
                                   ("MRK", "1mg elsunersen", "elsunersen"),
                                   ("ZZZ", "X-1", "nothing")])

    got = asset_merge.name_programmes(conn, names)
    assert got["renamed"] == 0
    assert [s[2] for s in got["skipped"]] == [
        "a marketed product keeps its own name", "2 rows answer to the name",
        "another row already carries elsunersen", "no such company"]
    assert {r[0] for r in conn.execute(
        "SELECT generic_name FROM assets WHERE id IN (?, ?, ?, ?, ?)",
        (sold, first, second, holder, arm))} == {
        "LOXO-305", "vormatrogine", "20 mg vormatrogine", "elsunersen", "1mg elsunersen"}
    conn.close()


def test_a_split_model_is_named_in_the_alias_map():
    """A molecule under two rows, the assumptions on one and a pending readout on the
    other, prices that readout against nothing. Four were found by accident in one night
    and every one was silent. The merge collapses a pair once an alias names it, so the
    rule here is not that no split exists, it is that every split has been named: a new
    one fails until somebody writes the row that joins it.

    Skipped, with the reason, where no built database is on file.
    """
    import csv as _csv
    import pathlib as _pathlib
    if not db.DB_PATH.exists():
        pytest.skip(f"no built database at {db.DB_PATH}")
    conn = db.get_connection()
    try:
        splits = asset_merge.split_models(conn)
    finally:
        conn.close()
    named = set()
    # db.BACKEND_DIR, not a relative path: the pre-push hook runs the suite from
    # backend/ and a path relative to the repo root is not found there.
    path = db.BACKEND_DIR.parent / "data" / "asset_alias_map.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        for row in _csv.DictReader(line for line in handle
                                   if not line.lstrip().startswith("#")):
            named.add(((row.get("ticker") or "").strip().upper(),
                       asset_merge.molecule_key(row.get("programme_name"))))
    unnamed = []
    for group in splits:
        for stray in group["stranded"]:
            key = (group["ticker"], asset_merge.molecule_key(stray["name"]))
            if key not in named:
                unnamed.append(f"{group['ticker']} {stray['name']} "
                               f"({stray['catalysts']} pending readouts) belongs with "
                               f"{group['modelled'][0]['name']}")
    assert not unnamed, "split models with no alias row: " + "; ".join(unnamed)


# --- one application, two products -----------------------------------------

def test_a_second_brand_on_one_application_is_its_own_asset(tmp_path):
    """NDA213051 holds RYBELSUS at 3, 7 and 14mg and OZEMPIC at 1.5, 4 and 9mg, because
    Novo added oral Ozempic to oral semaglutide's own application. They are two products
    with two labels and two reported revenue lines.

    Keyed by the application number alone the second brand resolves onto the first
    brand's asset, so only one of them is ever created. That is what happened: Rybelsus
    had no asset, and data/assumptions/nvo_rybelsus.csv, which anchors on the 22,093mm
    DKK Novo reports for it, never loaded a row.
    """
    import assets_util
    path, conn = _seed(tmp_path)
    company = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    first = assets_util.upsert_asset(conn, company, "NDA213051", "Ozempic",
                                     "Semaglutide", "small molecule", brand_key=True)
    second = assets_util.upsert_asset(conn, company, "NDA213051", "Rybelsus",
                                      "Semaglutide", "small molecule", brand_key=True)
    assert first != second
    assert sorted(r[0] for r in conn.execute(
        "SELECT brand_name FROM assets WHERE internal_code = 'NDA213051'")) \
        == ["Ozempic", "Rybelsus"]
    # And it is stable: the same brand twice is the same asset, whatever order openFDA
    # returns the application's products in.
    assert assets_util.upsert_asset(conn, company, "NDA213051", "Rybelsus",
                                    "Semaglutide", "small molecule",
                                    brand_key=True) == second
    conn.close()


def test_the_second_brand_does_not_rename_the_first(tmp_path):
    """The failure that would have been worse than the missing asset. upsert_asset writes
    brand_name = COALESCE(?, brand_name), so an application resolving onto another
    product's row renames it, and openFDA does not order its products: whichever brand
    came last would own a 127,089mm DKK revenue line."""
    import assets_util
    path, conn = _seed(tmp_path)
    company = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    keep = assets_util.upsert_asset(conn, company, "NDA213051", "Ozempic",
                                    "Semaglutide", "small molecule", brand_key=True)
    assets_util.upsert_asset(conn, company, "NDA213051", "Rybelsus",
                             "Semaglutide", "small molecule", brand_key=True)
    assert conn.execute("SELECT brand_name FROM assets WHERE id = ?",
                        (keep,)).fetchone()[0] == "Ozempic"
    conn.close()


def test_a_register_naming_the_other_product_does_not_rename_the_asset(tmp_path):
    """What put Kesimpta in the book twice. BLA125326 is ofatumumab under two brands:
    Arzerra, withdrawn from sale, and Kesimpta, selling 4.4bn. A register that knows the
    application and not the brands (the Purple Book lists it under both) resolved onto
    the one asset and wrote its own name over it, so the row holding Kesimpta's revenue
    and forecast was called Arzerra and Kesimpta was created again beside it."""
    import assets_util
    path, conn = _seed(tmp_path)
    company = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    kesimpta = _asset(conn, "LLY", brand="Kesimpta", generic="Ofatumumab", marketed=1,
                      code="BLA125326")
    conn.commit()
    # The other product's name arrives without a brand key: the asset is found, kept,
    # and still called what it was.
    assert assets_util.upsert_asset(conn, company, "BLA125326", "Arzerra", "Ofatumumab",
                                    "biologic") == kesimpta
    assert conn.execute("SELECT brand_name FROM assets WHERE id = ?",
                        (kesimpta,)).fetchone()[0] == "Kesimpta"
    # A presentation of the same product still tidies the name, as it always did.
    assert assets_util.upsert_asset(conn, company, "BLA125326", "KESIMPTA", "Ofatumumab",
                                    "biologic") == kesimpta
    assert conn.execute("SELECT brand_name FROM assets WHERE id = ?",
                        (kesimpta,)).fetchone()[0] == "KESIMPTA"
    conn.close()


def test_an_application_reached_through_an_alias_does_not_rename_the_survivor(tmp_path):
    """What emptied four seed files on 2026-11-25. J&J reports amivantamab and
    lazertinib as one line, so the book holds "Rybrevant / Lazcluze" and the merge
    folded BLA761210 (RYBREVANT) into it as an alias. The approvals refresh then found
    the row through that alias, read RYBREVANT as a tidier spelling of the same family
    and renamed the row "Rybrevant", and every seed, readout and landscape row naming
    the combined line named nothing."""
    import assets_util
    path, conn = _seed(tmp_path)
    company = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    combined = _asset(conn, "LLY", brand="Rybrevant / Lazcluze",
                      generic="Amivantamab-Vmjw", marketed=1)
    conn.execute("INSERT INTO asset_aliases (internal_code, asset_id, note)"
                 " VALUES ('BLA761210', ?, 'absorbed by merge')", (combined,))
    conn.commit()
    assert assets_util.upsert_asset(conn, company, "BLA761210", "RYBREVANT",
                                    "Amivantamab-Vmjw", "biologic") == combined
    assert conn.execute("SELECT brand_name FROM assets WHERE id = ?",
                        (combined,)).fetchone()[0] == "Rybrevant / Lazcluze"
    # A survivor with no name yet still takes one.
    unnamed = _asset(conn, "LLY", brand=None, generic="Lazertinib", marketed=1)
    conn.execute("INSERT INTO asset_aliases (internal_code, asset_id, note)"
                 " VALUES ('NDA219008', ?, 'absorbed by merge')", (unnamed,))
    conn.commit()
    assets_util.upsert_asset(conn, company, "NDA219008", "LAZCLUZE", "Lazertinib",
                             "small molecule")
    assert conn.execute("SELECT brand_name FROM assets WHERE id = ?",
                        (unnamed,)).fetchone()[0] == "LAZCLUZE"
    conn.close()


def test_a_register_naming_a_presentation_does_not_rename_a_reported_line(tmp_path):
    """The weekly register pass of 2026-11-28. Johnson & Johnson reports "Rybrevant /
    Lazcluze" as one line, the asset is named for it and jnj_rybrevant_lazcluze.csv binds
    by that name. The Purple Book's "Rybrevant Faspro" shares a first word, passed the
    same-family test and was written over it, as "Nurtec Odt", "Vijoice" and "Simponi"
    were over three more, and four seed files loaded nothing."""
    import assets_util
    path, conn = _seed(tmp_path)
    company = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    line = _asset(conn, "LLY", brand="Rybrevant / Lazcluze", marketed=1, code="BLA761210")
    conn.commit()
    assert assets_util.upsert_asset(conn, company, "BLA761210", "Rybrevant Faspro",
                                    "Amivantamab And Hyaluronidase-Lpuj", "biologic") == line
    assert conn.execute("SELECT brand_name FROM assets WHERE id = ?",
                        (line,)).fetchone()[0] == "Rybrevant / Lazcluze"
    # A row with no name is still given one.
    bare = _asset(conn, "LLY", generic="Rimegepant", marketed=1, code="NDA212728")
    conn.commit()
    assert assets_util.upsert_asset(conn, company, "NDA212728", "Nurtec Odt",
                                    "Rimegepant Sulfate", "small molecule") == bare
    assert conn.execute("SELECT brand_name FROM assets WHERE id = ?",
                        (bare,)).fetchone()[0] == "Nurtec Odt"
    conn.close()


def test_with_both_products_on_file_each_register_row_finds_its_own(tmp_path):
    """Once the application's two products are two assets, a row naming one of them goes
    to that one, not to whichever has the lower id."""
    import assets_util
    path, conn = _seed(tmp_path)
    company = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    arzerra = _asset(conn, "LLY", brand="Arzerra", generic="Ofatumumab", marketed=1,
                     code="BLA125326")
    kesimpta = _asset(conn, "LLY", brand="Kesimpta", generic="Ofatumumab", marketed=1,
                      code="BLA125326")
    conn.commit()
    assert assets_util.upsert_asset(conn, company, "BLA125326", "Kesimpta", "Ofatumumab",
                                    "biologic") == kesimpta
    assert assets_util.upsert_asset(conn, company, "BLA125326", "Arzerra", "Ofatumumab",
                                    "biologic") == arzerra
    assert sorted(r[0] for r in conn.execute(
        "SELECT brand_name FROM assets WHERE internal_code = 'BLA125326'")) \
        == ["Arzerra", "Kesimpta"]
    conn.close()


def test_a_single_brand_application_is_looked_up_the_way_it_always_was(tmp_path):
    """The change is confined to the application that needs it. Nearly every one carries
    one brand across several strengths, and an absorbed number must still resolve to the
    product that absorbed it or the merge undoes itself on the next refresh."""
    import assets_util
    path, conn = _seed(tmp_path)
    keep = _asset(conn, "LLY", brand="Zithromax", generic="Azithromycin", marketed=1,
                  code="NDA1")
    _asset(conn, "LLY", brand="Zithromax", generic="Azithromycin", marketed=1, code="NDA2")
    conn.commit()
    asset_merge.merge(path)
    conn = db.get_connection(path)
    company = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    assert assets_util.upsert_asset(conn, company, "NDA2", "Zithromax", "Azithromycin",
                                    "small molecule", brand_key=False) == keep
    conn.close()


# --- an alias folds its own product, never another one on the same application ---

def _semaglutide_book(tmp_path):
    """The state the nightly run restores: Ozempic on its own NDA, and the merge's alias
    recording that NDA213051 - oral Ozempic's application - belongs to it."""
    path, conn = _seed(tmp_path)
    ozempic = _asset(conn, "LLY", brand="Ozempic", generic="Semaglutide", marketed=1,
                     code="NDA209637")
    conn.execute("INSERT INTO asset_aliases (internal_code, asset_id, note)"
                 " VALUES ('NDA213051', ?, 'absorbed by merge')", (ozempic,))
    conn.commit()
    return path, conn, ozempic


def test_the_alias_does_not_fold_a_second_brand_on_its_application(tmp_path):
    """The loop that kept Rybelsus out of the published book. NDA213051 carries oral
    Ozempic and Rybelsus. The fetcher now creates Rybelsus as its own asset, but the
    alias the merge wrote for oral Ozempic matched Rybelsus's application number and
    folded it straight back in, every night. Deleting the alias by hand fixed one laptop
    and not the database the nightly run restores."""
    path, conn, ozempic = _semaglutide_book(tmp_path)
    rybelsus = _asset(conn, "LLY", brand="Rybelsus", generic="Semaglutide", marketed=1,
                      code="NDA213051")
    conn.commit()
    assert all(loser != rybelsus for loser, _ in asset_merge.find_alias_duplicates(conn))
    conn.close()
    asset_merge.merge(path)
    conn = db.get_connection(path)
    assert conn.execute("SELECT brand_name FROM assets WHERE id = ?",
                        (rybelsus,)).fetchone()[0] == "Rybelsus"
    conn.close()


def test_the_alias_still_folds_its_own_product(tmp_path):
    """What the alias is for, and what must keep working: a row of the same product
    carrying the absorbed number folds into it."""
    path, conn, ozempic = _semaglutide_book(tmp_path)
    oral = _asset(conn, "LLY", brand="Ozempic", generic="Semaglutide", marketed=1,
                  code="NDA213051")
    conn.commit()
    assert (oral, ozempic) in asset_merge.find_alias_duplicates(conn)
    conn.close()


def test_the_brand_key_resolves_the_alias_only_for_its_own_family(tmp_path):
    """So oral Ozempic lands on Ozempic instead of being created again each night, and
    Rybelsus gets a row of its own instead of landing on Ozempic."""
    import assets_util
    path, conn, ozempic = _semaglutide_book(tmp_path)
    cid = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    assert assets_util.upsert_asset(conn, cid, "NDA213051", "Ozempic", "Semaglutide",
                                    "small molecule", brand_key=True) == ozempic
    rybelsus = assets_util.upsert_asset(conn, cid, "NDA213051", "Rybelsus",
                                        "Semaglutide", "small molecule", brand_key=True)
    assert rybelsus != ozempic
    assert conn.execute("SELECT brand_name FROM assets WHERE id = ?",
                        (ozempic,)).fetchone()[0] == "Ozempic"
    conn.close()


def test_one_brand_family_rule_for_the_fetcher_and_the_merge():
    """Pens are one product, Ozempic and Rybelsus are two, and an unbranded programme is
    never a rival brand."""
    import assets_util
    same = assets_util.same_brand_family
    assert same("ZEPBOUND", "ZEPBOUND KWIKPEN") and same("TOUJEO MAX SOLOSTAR", "TOUJEO SOLOSTAR")
    assert same("ACTIVASE", "CATHFLO ACTIVASE") and same("Ozempic", None)
    assert not same("OZEMPIC", "RYBELSUS") and not same("PROLIA", "XGEVA")


def test_a_capsid_is_not_a_development_code():
    """AAVAnc80 is Akouos's capsid, carried by AK-OTOF and AK-antiVEGF alike (Akouos FY2021
    10-K 0001558370-22-004606), and reading it as a shared code folded the two programmes."""
    import asset_merge
    assert "AAVANC80" not in asset_merge.development_codes(
        "AAVAnc80-hOTOF via Akouos Delivery Device")


def test_the_code_pass_keeps_the_row_whose_name_is_a_compound(tmp_path):
    """The radiolabel arm had the more trials and survived, and the programme took the
    arm's name; the row named for the compound survives now whatever the trial count."""
    path = str(tmp_path / "survivor.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.executescript("""
        INSERT INTO companies (id, ticker, name) VALUES (1, 'LLY', 'Eli Lilly');
        INSERT INTO assets (id, owner_company_id, generic_name, is_marketed) VALUES
               (10, 1, '[14C]-LY4515100 IV', 0),
               (11, 1, 'LY4515100 via SAD', 0),
               (12, 1, 'LY4515100', 0);
        INSERT INTO trials (nct_id, asset_id, sponsor_company_id, phase, overall_status) VALUES
               ('NCT07339722', 10, 1, 'Phase 1', 'Recruiting'),
               ('NCT07867327', 10, 1, 'Phase 1', 'Recruiting'),
               ('NCT07511816', 12, 1, 'Phase 2', 'Recruiting');
    """)
    conn.commit()
    found = asset_merge.find_code_duplicates(conn, 1)
    conn.close()
    assert found == [(12, [10, 11], "LY4515100")]
