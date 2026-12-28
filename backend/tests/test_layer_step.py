"""A result on an indication layer's own study steps that layer's odds (audit OG-4).

Rhapsido's two hidradenitis studies met on 2026-11-30 and the layer stood at its
pre-readout 0.614 a month later: a layer's odds are its own row, and nothing but the sizer
or a person could move it. The dry run of the first draft on the 2026-12-27 book is why
the rule holds as often as it does: it would have stepped Imfinzi's ovarian layer on a
2023 result its judgement already cites, revived a Jemperli layer the research had written
to nil, and read a Phase 2/3 study's dose-ranging part as its Phase 3."""
import datetime as dt

import pytest

import asset_rules as AR
import book_data
import catalyst_outcomes as CO
import db
import pos_granular as PG
from test_catalyst_stakes import _spanning_book

TODAY = dt.date.today().isoformat()
CHAIN = 0.614473          # Autoimmune: 0.653 Phase 3 to NDA/BLA x 0.941 NDA/BLA to approval


def _filing(area="Autoimmune"):
    return PG.transitions()[("area", area, "nda_to_approval")]["pos"]


@pytest.fixture
def layer_book(tmp_path, monkeypatch):
    """Saphnelo on sale, dermatomyositis (indication 1, pair 10) carried as a layer at the
    Autoimmune chain, written long before any result below."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    path = _spanning_book(tmp_path, ["Dermatomyositis"], seed_both=False)
    conn = db.get_connection(path)
    conn.execute("DELETE FROM catalysts")
    conn.execute("UPDATE assumptions SET value = ? WHERE indication_id = 1 AND key = 'pos'",
                 (CHAIN,))
    conn.execute("UPDATE assumption_edits SET changed_at = '2026-11-01 06:00:00'")
    conn.commit()
    return path, conn


def _result(conn, cid, outcome, *, nct=None, phase="Phase 3", day=TODAY, pair=10,
            title="A Study of the Efficacy and Safety of Anifrolumab in Dermatomyositis",
            closed=True, event_id=None):
    nct = nct or f"NCT0000{cid:04d}"
    conn.execute("INSERT INTO trials (nct_id, asset_id, sponsor_company_id, title, phase,"
                 " overall_status) VALUES (?, 1, 1, ?, ?, 'Completed')", (nct, title, phase))
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, asset_indication_id,"
                 " catalyst_type, expected_date, title, description, source_url, status)"
                 " VALUES (?, 1, 1, ?, 'data readout', ?, ?, ?, ?, ?)",
                 (cid, pair, day, f"{phase}, Saphnelo", nct,
                  f"https://clinicaltrials.gov/study/{nct}", outcome if closed else "pending"))
    if closed:
        conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                     " resolved_at, source, evidence, basis, dedupe, event_id) VALUES"
                     " (?, ?, ?, ?, 'trial_readouts', ?, 'the company announced it', ?, ?)",
                     (cid, outcome, day, day + " 12:00:00", f"ev {cid}", f"ev {cid}", event_id))
    conn.commit()


def _layer(conn):
    return conn.execute("SELECT value FROM assumptions WHERE asset_id = 1 AND indication_id = 1"
                        " AND key = 'pos' AND scenario = 'base'").fetchone()[0]


def _rows(conn):
    return [dict(r) for r in conn.execute(
        "SELECT status, key, old_value, new_value, reason, change_key FROM input_changes"
        " WHERE rule_id = ? ORDER BY rowid", (AR.LAYER,))]


def test_a_met_study_takes_the_layer_to_the_filing_rate_of_its_own_chain(layer_book):
    path, conn = layer_book
    _result(conn, 1, "met", event_id="url:release")
    got = AR.layer_step(path)
    assert (got["events"], got["applied"], got["errors"]) == (1, 1, []), got
    assert _layer(conn) == pytest.approx(_filing())
    row = _rows(conn)[0]
    assert row["status"] == "applied" and row["key"] == "pos"
    assert row["old_value"] == pytest.approx(CHAIN) and "pos@1" in row["change_key"]
    edit = conn.execute("SELECT origin, reason, rule_id, event_id, indication_id, old_value,"
                        " new_value, new_source FROM assumption_edits WHERE asset_id = 1"
                        " AND key = 'pos' AND indication_id = 1 ORDER BY id DESC LIMIT 1"
                        ).fetchone()
    assert tuple(edit)[:5] == ("rule", "readout", AR.LAYER, "url:release", 1)
    assert edit["old_value"] == pytest.approx(CHAIN)
    assert "rule:layer_step" in edit["new_source"] and "Autoimmune" in edit["new_source"]
    # The drug-level odds, the product's own, are untouched.
    assert conn.execute("SELECT value FROM assumptions WHERE asset_id = 1 AND key = 'pos'"
                        " AND indication_id IS NULL").fetchone()[0] == 1.0
    # One answer to one event, and it runs with the other rules.
    assert AR.layer_step(path)["events"] == 0
    assert "layer_step" in AR.run(path)


def test_the_twin_study_of_one_release_finds_the_layer_already_there(layer_book):
    """Rhapsido's two hidradenitis studies closed on one release. The first steps the
    layer; the second is recorded as having nothing left to move."""
    path, conn = layer_book
    _result(conn, 1, "met")
    _result(conn, 2, "met")
    got = AR.layer_step(path)
    assert (got["applied"], got["nil"], got["held"]) == (1, 1, 0), got
    assert _layer(conn) == pytest.approx(_filing())


def test_a_missed_study_takes_the_layer_to_nil(layer_book):
    path, conn = layer_book
    _result(conn, 1, "missed")
    assert AR.layer_step(path)["applied"] == 1
    assert _layer(conn) == 0.0


def test_a_result_older_than_the_ledger_is_not_stepped(layer_book):
    """Imfinzi's ovarian layer is a judgement of 0.35 that cites DUO-O's 2023 result. The
    catalyst was closed met by hand in November 2026; the result was not news."""
    path, conn = layer_book
    _result(conn, 1, "met", day="2023-04-05")
    conn.execute("UPDATE catalyst_resolutions SET resolved_at = ?", (TODAY + " 09:00:00",))
    conn.commit()
    assert AR.layer_events(conn) == []
    assert AR.layer_step(path)["events"] == 0 and _layer(conn) == pytest.approx(CHAIN)


def test_odds_written_after_the_result_already_carry_it(layer_book):
    """Whoever wrote them: a person, a seed, the sizer or a backfill (Icotyde's Crohn's
    layer was stepped by the Phase 1 backfill on the result's own sentence)."""
    path, conn = layer_book
    day = (dt.date.today() - dt.timedelta(days=5)).isoformat()
    _result(conn, 1, "met", day=day)
    conn.execute("INSERT INTO assumption_edits (asset_id, indication_id, region, scenario,"
                 " key, op, old_value, new_value, reason, origin, changed_by, changed_at)"
                 " VALUES (1, 1, 'US', 'base', 'pos', 'update', 0.2, ?, 'correction', 'rule',"
                 " 'phase1', ?)", (CHAIN, TODAY + " 08:00:00"))
    conn.commit()
    got = AR.layer_step(path)
    assert (got["applied"], got["nil"]) == (0, 1)
    assert _layer(conn) == pytest.approx(CHAIN)
    assert "written after it by phase1" in _rows(conn)[0]["reason"]


@pytest.mark.parametrize("case, wants", [
    ("second study", "another study at the same gate"),
    ("phase 2/3", "reads out in parts"),
    ("extension", "passes or fails nothing"),
    ("phase 2", "the layer is carried as Phase 3"),
])
def test_a_doubt_the_rule_cannot_settle_waits_for_a_person(layer_book, case, wants):
    path, conn = layer_book
    if case == "second study":
        _result(conn, 1, "met")
        _result(conn, 2, "met", closed=False)
    elif case == "phase 2/3":
        _result(conn, 1, "met", phase="Phase 2/3")
        conn.execute("UPDATE asset_indications SET phase = 'Phase 2/3' WHERE id = 10")
        conn.commit()
    elif case == "extension":
        _result(conn, 1, "met", title="A Long-term Extension Study of Anifrolumab")
        # And by the registry's own words: a title that says "Efficacy, Safety and
        # Tolerability" is a pivotal study's (Rhapsido's), not a safety study.
        assert not AR.not_pivotal("A Phase 3 Study to Assess Efficacy Safety and "
                                  "Tolerability of Remibrutinib", "Change in HiSCR")
        assert AR.not_pivotal("A Clinical Study to Investigate the Safety and Tolerability "
                              "of Efimosfermin Alfa Injection",
                              "Number of participants with treatment-emergent adverse events")
    else:
        # A Phase 2 result on a layer at a judgement below the Phase 3 chain.
        conn.execute("UPDATE assumptions SET value = 0.3 WHERE indication_id = 1"
                     " AND key = 'pos'")
        _result(conn, 1, "met", phase="Phase 2")
    before = _layer(conn)
    got = AR.layer_step(path)
    assert (got["applied"], got["held"]) == (0, 1), got
    assert _layer(conn) == before
    row = _rows(conn)[0]
    assert row["status"] == "held" and wants in row["reason"]
    assert "waits for a person" in row["reason"]
    # Held with the step it would make, on the review list.
    assert row["new_value"] is not None
    import review
    assert any(i["kind"] == "waiting" and i["rule"] == AR.LAYER
               for i in review.unreviewed(conn, since="2026-01-01"))


def test_a_layer_written_to_nil_is_not_revived_and_a_past_one_is_not_zeroed(layer_book):
    path, conn = layer_book
    conn.execute("UPDATE assumptions SET value = 0.0 WHERE indication_id = 1 AND key = 'pos'")
    _result(conn, 1, "met")
    assert AR.layer_step(path)["held"] == 1 and _layer(conn) == 0.0
    conn.execute("UPDATE assumptions SET value = ? WHERE indication_id = 1 AND key = 'pos'",
                 (_filing(),))
    _result(conn, 2, "missed")
    got = AR.layer_step(path)
    assert got["held"] == 1 and _layer(conn) == pytest.approx(_filing())


def test_an_indication_the_label_covers_or_the_value_leaves_out_is_left_alone(layer_book):
    """An approved indication carries a pos of one for its business (Wilserdly's breast
    cancer row), which a missed study in another setting must never take to nil."""
    path, conn = layer_book
    conn.execute("UPDATE labels SET indications_text = 'SAPHNELO is indicated for adult "
                 "patients with dermatomyositis.'")
    conn.execute("UPDATE assumptions SET value = 1.0 WHERE indication_id = 1 AND key = 'pos'")
    _result(conn, 1, "missed")
    got = AR.layer_step(path)
    assert (got["applied"], got["held"], got["nil"]) == (0, 0, 1)
    assert _layer(conn) == 1.0
    # And a layer with no overlap stated is not in the value at all.
    conn.execute("UPDATE assumptions SET value = 0.5 WHERE indication_id = 1 AND key = 'pos'")
    conn.execute("DELETE FROM assumptions WHERE indication_id = 1"
                 " AND key = 'base_pool_overlap_pct'")
    _result(conn, 2, "missed")
    got = AR.layer_step(path)
    assert (got["applied"], got["held"], got["nil"]) == (0, 0, 1)
    assert _layer(conn) == 0.5


# --------------------------------------------------------------------------- the held queue
def _hold(conn, rid, cid, held_at, basis="an announced result that names this study, held "
          "for a person: the document reports other trials' results as well"):
    conn.execute("INSERT INTO catalyst_resolutions (id, catalyst_id, outcome, event_date,"
                 " resolved_at, source, evidence, basis, dedupe) VALUES"
                 " (?, ?, 'held', ?, ?, 'trial_readouts', ?, ?, ?)",
                 (rid, cid, held_at, held_at + " 10:00:00", f"readout news:{rid}: met, held",
                  basis, f"held {rid}"))
    conn.commit()


def test_the_held_queue_gives_each_holds_age_and_the_tile_the_oldest(layer_book):
    """Tulisokibart's own study sat held for twelve days beside correct holds and no view
    gave an age."""
    _path, conn = layer_book
    today = dt.date(2026, 12, 28)
    _result(conn, 1, "met", closed=False)
    _result(conn, 2, "met", closed=False)
    assert book_data._held_tile(conn, today)["state"] == "ok"
    _hold(conn, 501, 1, "2026-12-16")
    _hold(conn, 502, 2, "2026-12-27")
    queue = CO.held_queue(conn, today)
    assert [(r["id"], r["age_days"]) for r in queue] == [(501, 12), (502, 1)]
    tile = book_data._held_tile(conn, today)
    assert tile["key"] == "held_results" and tile["state"] == "warn"
    assert (tile["count"], tile["whole"], tile["value"]) == (1, 2, 12)
    assert "oldest has waited 12 day(s)" in tile["note"]
    assert "catalyst 1" in tile["items"][0]["why"]
    # Answered by a later close, or by a person marking it on the review list.
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                 " resolved_at, source, dedupe) VALUES (1, 'met', '2026-12-15',"
                 " '2026-12-28 09:00:00', 'hand', 'x')")
    import review
    review.mark(conn, "resolution:502", "stands", by="analyst")
    conn.commit()
    assert CO.held_queue(conn, today) == []
    assert book_data._held_tile(conn, today)["state"] == "ok"
