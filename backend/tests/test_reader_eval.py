"""The readers' evaluation on hand-ruled cases (reader_eval.py), with a stand-in model."""
import json

import reader_eval as RE
from test_catalyst_outcomes import _book


def _reply(outcome, analysis="final", study=None):
    return json.dumps({"found": True, "drug": "remibrutinib", "phase": 3, "outcome": outcome,
                       "quote": "The study met its primary endpoint of urticaria activity.",
                       "endpoint": None, "comparator": None, "hazard_ratio": None,
                       "effect_quote": None, "study": study, "analysis": analysis,
                       "endpoint_role": "primary", "design": None, "other_results": 0})


def test_the_close_decision_is_scored_against_the_hand_rulings(tmp_path):
    path, conn = _book(tmp_path)
    text = ("Remibrutinib: the study met its primary endpoint of urticaria activity. "
            "This was a planned interim look.")
    cases = [
        {"source": "announced", "ticker": "AAA", "url": None, "nct_id": "NCT1",
         "expect": "close", "outcome": "positive", "quote": text},
        {"source": "announced", "ticker": "AAA", "url": None, "nct_id": "NCT2",
         "expect": "close", "outcome": "positive", "quote": text + " interim"},
        {"source": "misread", "ticker": "AAA", "url": None, "nct_id": "NCT3",
         "expect": "hold", "outcome": None, "quote": text + " cohort"},
    ]
    replies = {0: _reply("positive"), 1: _reply("positive", "interim"),
               2: _reply("positive", "cohort")}
    seen = {"n": 0}

    def complete(system, user, max_tokens=1024, prefer=None, thinking_budget=None, schema=None):
        i = seen["n"]
        seen["n"] += 1
        return replies[i]
    got = RE.run(complete, conn=conn, only=cases)
    s = got["score"]
    assert s["ran"] == 3 and s["close_precision"] == 1.0 and s["close_recall"] == 0.5
    assert s["outcome_right"] == 1.0 and s["wrong_closes"] == []
    assert len(s["held_true_results"]) == 1 and "interim" in s["held_true_results"][0]


def test_the_cases_come_from_the_hand_labels_and_the_misreads():
    got = RE.cases()
    sources = {c["source"] for c in got}
    assert {"announced", "set_aside", "misread"} <= sources
    assert all(c["expect"] in ("close", "no_close", "hold") for c in got)


def test_the_replay_sets_today_s_tie_beside_what_happened(tmp_path):
    import replay
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type, expected_date,"
                 " title, description, status) VALUES (9, 1, 10, 'data readout', '2026-11-01',"
                 " 'Phase 2, FREEDOM2', 'NCT06667453', 'met')")
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote) VALUES ('A-1', 1, 'x', 2, 'positive', '2026-11-10',"
                 " 'positive results from the 10 mg/kg cohort of the ongoing FREEDOM2 trial')")
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
                 " source, evidence, basis, dedupe) VALUES (9, 'met', '2026-11-10', '2026-11-24',"
                 " 'trial_readouts', 'readout A-1: x', 'an announced result that names this study',"
                 " 'readout A-1: x')")
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
                 " source, evidence, basis, automated, dedupe) VALUES (9, 'reopened', '2026-11-10',"
                 " '2026-12-08', 'hand', 'a cohort', 'b', 0, 'a cohort')")
    conn.commit()
    got = replay.replay("2026-11-01", "2026-11-30", conn=conn)
    assert got["closes"] == 1 and got["errors_on_record"] == 1 and got["errors_now_caught"] == 1


def test_the_replay_takes_only_the_closes_of_the_result_it_replays(tmp_path):
    """news:3 is not news:396: "readout news:3%" took the other release's close."""
    import replay
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type, expected_date,"
                 " title, description, status) VALUES (9, 1, 10, 'data readout', '2026-11-01',"
                 " 'Phase 3, X', 'NCT1', 'met')")
    for acc in ("news:3", "news:396"):
        conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                     " event_date, quote, source_url) VALUES (?, 1, 'x', 3, 'positive',"
                     " '2026-11-10', 'met its primary endpoint', ?)",
                     (acc, f"https://example.com/{acc[5:]}"))
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
                 " source, evidence, basis, dedupe) VALUES (9, 'met', '2026-11-10', '2026-11-24',"
                 " 'trial_readouts', 'readout news:396: x', 'b', 'readout news:396: x')")
    conn.commit()
    got = replay.replay("2026-11-01", "2026-11-30", conn=conn)
    assert got["closes"] == 1 and got["rows"][0]["accession"] == "news:396"
