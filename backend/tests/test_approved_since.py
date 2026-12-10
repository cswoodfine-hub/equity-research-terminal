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
