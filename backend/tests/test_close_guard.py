"""The one guard every automatic readout close passes (catalyst_outcomes.hold_reason).

Stage 0 of docs/plans/2026-12-08-backend-for-news-pipeline.md: on 2026-12-08, 10 of 28
automated closures read against their studies were wrong or of the wrong class. A
result stated for part of a study, or an announcement that names another study of the
company, is held for a person instead of closing.
"""
import datetime as dt

import catalyst_outcomes as CO
import db
from test_catalyst_outcomes import TODAY, _book, _catalyst


def _trial(conn, nct, acronym, phase="Phase 3", asset_id=10):
    conn.execute("INSERT INTO trials (nct_id, sponsor_company_id, asset_id, acronym, title, phase,"
                 " overall_status) VALUES (?, 1, ?, ?, ?, ?, 'Active, not recruiting')",
                 (nct, asset_id, acronym, f"{acronym} study", phase))
    conn.commit()


def test_partial_words_are_a_reason_to_hold(tmp_path):
    path, conn = _book(tmp_path)
    for quote in ("At the interim analysis the study met its primary endpoint.",
                  "In the 10 mg/kg cohort the primary endpoint was met.",
                  "A prespecified subgroup showed a benefit.",
                  "Part B met its primary endpoint."):
        assert CO.hold_reason(conn, 1, quote) is not None, quote
    assert CO.hold_reason(conn, 1, "The study met its primary endpoint.") is None
    # "part of" in ordinary prose is not a Part A.
    assert CO.hold_reason(conn, 1, "Remibrutinib, part of our immunology portfolio, met"
                                   " its primary endpoint.") is None


def test_another_study_of_the_company_named_is_a_reason_to_hold(tmp_path):
    path, conn = _book(tmp_path)
    _trial(conn, "NCT00000001", "REMIX-1")
    _trial(conn, "NCT00000002", "REMIX-2")
    quote = "REMIX-2 met its primary endpoint."
    why = CO.hold_reason(conn, 1, quote, own_nct="NCT00000001")
    assert why and "REMIX-2" in why
    assert CO.hold_reason(conn, 1, quote, own_nct="NCT00000002") is None
    # Twins named together are one result for both.
    assert CO.hold_reason(conn, 1, "REMIX-1 and REMIX-2 met their primary endpoints.",
                          own_nct={"NCT00000001", "NCT00000002"}) is None


def test_a_registry_pinned_interim_result_is_held_not_closed(tmp_path):
    path, conn = _book(tmp_path)
    _catalyst(conn, 1, "data readout", "2026-10-01", "Phase 3, Rhapsido", "NCT00000001")
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote, nct_id) VALUES ('A-1', 1, 'remibrutinib', 3, 'positive',"
                 " '2026-10-05', 'A planned interim analysis showed the study met its"
                 " primary endpoint.', 'NCT00000001')")
    conn.commit()
    got = CO.resolve(path, today=TODAY, fetch=False)
    assert got["held"] == 1 and got["met"] == 0
    assert conn.execute("SELECT status FROM catalysts WHERE id = 1").fetchone()[0] == "pending"
    led = CO.ledger(path)[0]
    assert led["outcome"] == "held" and "interim" in led["evidence"]
    # A second run does not record it twice.
    assert CO.resolve(path, today=TODAY, fetch=False)["held"] == 0


def test_a_named_result_whose_opening_names_another_study_is_held(tmp_path):
    path, conn = _book(tmp_path)
    _trial(conn, "NCT00000001", "REMIX-1")
    _trial(conn, "NCT00000003", "OTHERSTUDY")
    _catalyst(conn, 1, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT00000001")
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote, lead) VALUES ('A-2', 1, 'remibrutinib', 3, 'positive',"
                 " '2026-11-01', 'REMIX-1 met its primary endpoint.',"
                 " 'Topline results from REMIX-1 and an update on OTHERSTUDY.')")
    conn.commit()
    got = CO.resolve(path, today=TODAY, fetch=False)
    assert got["met"] == 0
    held = [r for r in CO.ledger(path) if r["outcome"] == "held"]
    assert held and "OTHERSTUDY" in held[0]["evidence"]
    assert conn.execute("SELECT status FROM catalysts WHERE id = 1").fetchone()[0] == "pending"


def test_a_named_result_with_nothing_else_named_still_closes(tmp_path):
    path, conn = _book(tmp_path)
    _trial(conn, "NCT00000001", "REMIX-1")
    _catalyst(conn, 1, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT00000001")
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote) VALUES ('A-3', 1, 'remibrutinib', 3, 'positive',"
                 " '2026-11-01', 'REMIX-1 met its primary endpoint.')")
    conn.commit()
    got = CO.resolve(path, today=TODAY, fetch=False)
    assert got["met"] == 1 and got["held"] == 0
    assert conn.execute("SELECT status FROM catalysts WHERE id = 1").fetchone()[0] == "met"


def test_a_window_tied_close_is_not_evidence_until_a_person_reads_it(tmp_path):
    path, conn = _book(tmp_path)
    for cid in (1, 2, 3):
        _catalyst(conn, cid, "data readout", "2026-10-01", "Phase 3, Rhapsido", f"NCT0000000{cid}")
        conn.execute("UPDATE catalysts SET status = 'met' WHERE id = ?", (cid,))
    rows = [(1, CO.WINDOW_BASIS.split(", held")[0]),          # the old window close
            (2, "one of several pending catalysts, singled out by tokens"),
            (3, "an announced result that names this study, read whatever the registry's date")]
    for cid, basis in rows:
        conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                     " resolved_at, source, evidence, basis, dedupe) VALUES (?, 'met',"
                     " '2026-10-02', '2026-10-03', 'trial_readouts', ?, ?, ?)",
                     (cid, f"readout X-{cid}", basis, f"readout X-{cid}"))
    conn.commit()
    tied = {r[0] for r in conn.execute(
        f"SELECT id FROM catalysts cat WHERE {CO.tied_by_window()}")}
    assert tied == {1, 2}
    # A person's later met on the same catalyst stands over the window's.
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
                 " source, evidence, basis, automated, dedupe) VALUES (1, 'met', '2026-10-02',"
                 " '2026-11-01', 'hand', 'read by hand', 'hand', 0, 'read by hand')")
    conn.commit()
    tied = {r[0] for r in conn.execute(
        f"SELECT id FROM catalysts cat WHERE {CO.tied_by_window()}")}
    assert tied == {2}


# --- stage 2: what the reader says the result is ------------------------------------
def test_the_tie_holds_anything_but_a_final_primary_whole_study_result(tmp_path):
    path, conn = _book(tmp_path)
    _trial(conn, "NCT00000001", "REMIX-1")
    _trial(conn, "NCT00000002", "REMIX-2")
    base = {"quote": "The study met its primary endpoint.", "outcome": "positive",
            "phase": 3, "analysis": "final", "endpoint_role": "primary"}
    assert CO.tie_hold(conn, 1, base, "NCT00000001") is None
    for change, word in (({"analysis": "interim"}, "interim"),
                         ({"analysis": "cohort"}, "cohort"),
                         ({"endpoint_role": "secondary"}, "secondary"),
                         ({"design": "non_inferiority", "outcome": "negative"}, "non-inferiority"),
                         ({"asset_match": "matched; the document reports 2 other result(s)"},
                          "other trials"),
                         ({"study_named": "REMIX-2"}, "REMIX-2")):
        why = CO.tie_hold(conn, 1, {**base, **change}, "NCT00000001")
        assert why and word in why, (change, why)
    # The study it names is its own: no hold.
    assert CO.tie_hold(conn, 1, {**base, "study_named": "REMIX-1"}, "NCT00000001") is None
    # A Phase 2 result from a Phase 2/3 study.
    assert "Phase 2/3" in CO.tie_hold(conn, 1, {**base, "phase": 2}, "NCT00000001",
                                      cat_title="Phase 2/3, REMIX-1")


def test_the_reader_says_what_kind_of_result_it_is_and_only_from_the_document():
    import trial_readouts as TR
    doc = "In the HARMONi-3 trial, at a planned interim analysis, the primary endpoint was met."
    got = TR.shape({"study": "HARMONi-3", "analysis": "interim", "endpoint_role": "primary",
                    "design": "bogus", "other_results": 1}, doc)
    assert got == {"study_named": "HARMONi-3", "analysis": "interim",
                   "endpoint_role": "primary", "design": None, "other_results": 1}
    # A study the document does not carry is not kept.
    assert TR.shape({"study": "HARMONi-7"}, doc)["study_named"] is None
