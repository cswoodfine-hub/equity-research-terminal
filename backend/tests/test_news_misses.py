"""The misses found by the audit of the first live fortnight (2026-12-08), each pinned:
Summit's HARMONi-3 cohort readout, Litfulo's filing, Vertex's extended review, Ionis's
brand, the FDA feed's company matching and the duplicate decision."""
import datetime as dt

import applications
import catalyst_outcomes as CO
import landed_readouts as LR
import regulatory_events as RE
import rssfeed
import sizer
from test_catalyst_outcomes import _book

SQUAMOUS = ("In the primary PFS analysis of the HARMONi-3 squamous cohort, ivonescimab plus "
            "chemotherapy reduced the risk of disease progression or death by 30%.")


def _harmoni(conn):
    conn.execute("INSERT INTO trials (nct_id, asset_id, sponsor_company_id, title, phase)"
                 " VALUES ('NCT05899608', 10, 1, 'Clinical Study of Ivonescimab', 'Phase 3')")
    for cid, title in ((1592, "Ivonescimab HARMONi-3 squamous cohort primary PFS analysis"),
                       (1593, "Ivonescimab HARMONi-3 non-squamous cohort primary PFS analysis"),
                       (1594, "Ivonescimab HARMONi-3 interim overall survival analysis")):
        conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                     " expected_date, title, description, is_curated, status) VALUES"
                     " (?, 1, 10, 'data readout', '2026-12-31', ?, 'HARMONi-3 (NCT05899608),"
                     " ivonescimab with chemotherapy', 1, 'pending')", (cid, title))
    conn.commit()


def test_a_hand_written_gate_joins_its_study_under_the_name_it_gives(tmp_path):
    path, conn = _book(tmp_path)
    _harmoni(conn)
    study = next(s for s in LR.studies(conn, {}) if s["nct_id"] == "NCT05899608")
    assert "HARMONi-3" in study["names"] and len(study["catalysts"]) == 3
    assert [s["nct_id"] for s, _ in LR.named(SQUAMOUS, 1, LR.studies(conn, {}))] == ["NCT05899608"]


def test_a_cohort_result_closes_only_the_gate_that_names_it(tmp_path):
    path, conn = _book(tmp_path)
    _harmoni(conn)
    gates = next(s for s in LR.studies(conn, {}) if s["nct_id"] == "NCT05899608")["catalysts"]
    assert [g["id"] for g in LR.pick_gate(gates, SQUAMOUS)] == [1592]
    # Words that single out no one gate close none.
    assert LR.pick_gate(gates, "HARMONi-3 met its primary endpoint.") is None
    # The cohort guard stands aside for a gate that is that cohort's analysis...
    assert CO.hold_reason(conn, 1, SQUAMOUS, cat_title=gates[0]["title"]) is None
    # ...and holds for a gate that is the whole study.
    assert "part of a study" in CO.hold_reason(conn, 1, SQUAMOUS, cat_title="Phase 3, HARMONi-3")


def test_a_filing_may_move_the_odds_to_the_published_filed_rate(monkeypatch):
    import assumptions
    monkeypatch.setattr(assumptions, "load", lambda conn, asset_id: {
        "therapeutic_area": "Immunology and inflammation",
        "pos_by_area": {("Immunology and inflammation", "Filed"): {"pos": 0.941},
                        ("Immunology and inflammation", "Phase 3"): {"pos": 0.614}}})
    assert sizer._is_stage_rate(None, 28, "Filed", 0.941)
    assert not sizer._is_stage_rate(None, 28, "Filed", 0.95)
    lines = sizer.stage_rates(None, 28)
    assert any("Filed: 0.941" in line for line in lines)


def test_an_extended_review_moves_the_pending_decision_gate(tmp_path):
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type, expected_date,"
                 " title, status) VALUES (7, 1, 10, 'PDUFA', '2026-11-30', 'PDUFA', 'pending')")
    conn.commit()
    ev = {"kind": "review_extended", "asset_id": 10, "event_date": "2026-11-25",
          "decision_date": "2027-02-28", "event_key": "url:v", "url": "https://v.test",
          "quote": "the revised target action date is no later than February 28, 2027"}
    assert RE.move_gate(conn, ev) == 7
    row = conn.execute("SELECT guided_date, status FROM catalysts WHERE id = 7").fetchone()
    assert tuple(row) == ("2027-02-28", "pending")
    assert RE.SIZER_KIND["review_extended"] == "delay"


def test_the_same_decision_from_a_second_document_is_a_duplicate(tmp_path):
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO regulatory_events (event_key, source, ticker, asset_id, kind,"
                 " event_date, read_at) VALUES ('url:a', 'company', 'AAA', 10,"
                 " 'filing_accepted', '2026-11-30', '2026-12-08')")
    conn.commit()
    ev = {"event_key": "url:b", "ticker": "AAA", "kind": "filing_accepted", "asset_id": 10,
          "event_date": "2026-11-30"}
    assert RE.duplicate_of(conn, ev) == "url:a"


def test_a_brand_in_brackets_or_with_its_salt_still_matches(tmp_path):
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name)"
                 " VALUES (132, 1, 'Tryngolza (Autoinjector)', 'Olezarsen Sodium')")
    conn.commit()
    assert applications.match_asset(conn, 1, "TRYNGOLZA (olezarsen)")[0] == 132


def test_a_ticker_that_is_a_word_and_the_trades_words_credit_no_one():
    tokens = {1: rssfeed.company_tokens("Ultragenyx Pharmaceutical Inc.", "RARE", ["Crysvita"]),
              2: rssfeed.company_tokens("Solid Biosciences Inc.", "SLDB", []),
              3: rssfeed.company_tokens("Roche Holding AG", "ROG", ["Tecentriq"])}
    assert rssfeed.match_company("FDA Rare Disease Innovation Hub", tokens) is None
    assert rssfeed.match_company("Draft guidance on solid tumors", tokens) is None
    assert rssfeed.match_company("FDA approves Tecentriq for lung cancer", tokens) == 3
    assert rssfeed.match_company("Ultragenyx (RARE) and Roche", tokens) is None   # two
