"""The readout reader's effect fields reach the clinical scorecard, beside the scores and
never in them (landscape._readout_quotes, landscape_score.announced)."""
import landscape
import landscape_score as S
from test_catalyst_outcomes import _book
from test_landscape_score import _by, _cand, _land

EFFECT = "Remibrutinib cut UAS7 by 20.0 points against 13.0 on placebo (hazard ratio 0.62)."


def _rows(conn):
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                 " VALUES (20, 1, 'otherinib', 0)")
    conn.execute(
        "INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome, event_date,"
        " quote, source_url, endpoint, comparator, hazard_ratio, effect_quote, analysis,"
        " endpoint_role, design, study_named, nct_id, asset_id) VALUES"
        " ('A-1', 1, 'Rhapsido', 3, 'positive', '2026-12-08', 'REMIX-1 met its primary endpoint.',"
        "  'https://x/1', 'UAS7 at week 12', 'placebo', 0.62, ?, 'final', 'primary',"
        "  'superiority', 'REMIX-1', 'NCT00000001', 10)", (EFFECT,))
    # Untied, naming the drug: the drug's by its name, as before; no effect stated.
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote) VALUES ('A-2', 1, 'remibrutinib', 2, 'positive',"
                 " '2026-06-01', 'A Phase 2 study of remibrutinib met its endpoint.')")
    # Tied by the reader to another asset of the company, though it names this drug in
    # passing: not this drug's.
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote, asset_id) VALUES ('A-3', 1, 'otherinib', 3, 'negative',"
                 " '2026-11-01', 'Otherinib, unlike remibrutinib, missed.', 20)")
    conn.commit()


def test_readouts_carry_the_stated_effect_and_follow_the_readers_tie(tmp_path):
    path, conn = _book(tmp_path)
    _rows(conn)
    got = landscape._readout_quotes(conn, {10: {"_names": ["remibrutinib", "Rhapsido"],
                                                "ticker": "AAA"}})[10]
    assert [r["date"] for r in got] == ["2026-12-08", "2026-06-01"]
    first = got[0]
    assert first["hazard_ratio"] == 0.62 and first["effect_quote"] == EFFECT
    assert (first["endpoint"], first["analysis"], first["endpoint_role"], first["design"]) == (
        "UAS7 at week 12", "final", "primary", "superiority")
    assert first["nct_id"] == "NCT00000001" and first["study_named"] == "REMIX-1"
    assert got[1]["hazard_ratio"] is None and got[1]["effect_quote"] is None
    conn.close()


def test_the_scorecard_shows_the_announced_effect_and_scores_without_it():
    readout = {"date": "2026-12-08", "outcome": "positive", "phase": 3, "quote": "met",
               "url": "https://x/1", "endpoint": "UAS7 at week 12", "comparator": "placebo",
               "hazard_ratio": 0.62, "effect_quote": EFFECT, "analysis": "final",
               "endpoint_role": "primary", "design": "superiority", "study_named": "REMIX-1",
               "nct_id": "NCT00000001"}
    plain, told = _cand(1, "Alpha"), dict(_cand(1, "Alpha"), readouts=[readout])
    without = _by(S.scorecard(_land([], [plain])))["Alpha"]
    with_ = _by(S.scorecard(_land([], [told])))["Alpha"]
    assert with_["announced"] == [readout]
    assert without["announced"] == []
    for key in ("efficacy", "safety", "evidence", "overall", "placed"):
        assert with_[key] == without[key], key
    # A field the reader did not state is None, never filled.
    assert S.announced({"readouts": [{"date": "2026-01-01", "quote": "q"}]})[0]["hazard_ratio"] is None
