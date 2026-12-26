"""A regulator's decision reaches the odds the same pass (roadmap R7, 2026-12-24).

Relutrigine's complete response letter closed its PDUFA gate within the hour on
2026-12-16 and its odds stayed at the filing's 0.867 until a seed correction three days
later: the stepper never found a closed catalyst, the legs written for the decision were
tied to a readout dated "2026-12", no rule knew what a letter does, and the sizer's step
was held for being 0.007 past its cap."""
import datetime as dt

import pytest

import approval_tree as T
import asset_rules as AR
import assumptions
import db
import run_health
import stepper
from test_catalyst_outcomes import _book, _catalyst

TODAY = dt.date.today().isoformat()


# --------------------------------------------------------------------------- the tree
def test_a_letter_leaves_the_chance_of_approval_after_one_and_never_raises_it():
    # CDER's novel approvals 2021-2025, chosen with the analyst on 2026-12-24.
    record = T.first_cycle_record()
    assert (record["first_cycle"], record["approvals"]) == (193, 238)
    assert record["years"] == [2021, 2022, 2023, 2024, 2025]
    s = 193 / 238
    assert T.FIRST_CYCLE_SHARE == pytest.approx(s)
    # Neurology's filed rate, relutrigine's odds before its letter.
    assert T.after_crl(0.867) == pytest.approx(0.867 * (1 - s) / (1 - 0.867 * s))
    assert T.after_crl(0.867) == pytest.approx(0.5521, abs=1e-4)
    for p in (0.0, 0.05, 0.46, 0.9, 1.0):
        assert T.after_crl(p) <= p + 1e-12
    # The two branches add back to the eventual odds.
    p = 0.906
    assert T.first_cycle(p) + (1 - T.first_cycle(p)) * T.after_crl(p) == pytest.approx(p)
    assert T.after_crl(1.0, first_cycle_share=1.0) == 0.0
    assert T.launch_move_years() == 1


# --------------------------------------------------------------------------- the rules
@pytest.fixture
def decision_book(tmp_path, monkeypatch):
    """Drug 10 (unlaunched, stated odds 0.867, launch 2027) beside a product on sale (11);
    the write stubbed as the rules' own tests stub it."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name,"
                 " is_marketed) VALUES (11, 1, 'Fabhalta', 'iptacopan', 1)")
    assumptions.save(conn, 10, [
        {"key": "therapy_mode", "text_value": "launch", "source": "seed"},
        {"key": "pos", "value": 0.867, "source": "Neurology NDA/BLA to approval"},
        {"key": "forecast_start_year", "value": 2027, "unit": "year", "source": "seed"}],
        reason="initial_seed")
    assumptions.save(conn, 11, [
        {"key": "therapy_mode", "text_value": "marketed", "source": "seed"},
        {"key": "pos", "value": 1.0, "source": "seed"}], reason="initial_seed")
    # Seeded long before any decision below.
    conn.execute("UPDATE assumption_edits SET changed_at = '2026-11-01 06:00:00'")
    conn.commit()
    import forecast_view

    def save(db_path, ticker, asset_id, rows, **kw):
        c = db.get_connection(db_path)
        assumptions.save(c, asset_id, rows, reason=kw["reason"], rationale=kw["rationale"],
                         changed_by=kw["changed_by"], event_id=kw["event_id"],
                         rule_id=kw["rule_id"])
        c.commit()
        c.close()
        return {"rnpv_before": 100.0, "rnpv_after": 80.0}
    monkeypatch.setattr(forecast_view, "save_assumptions", save)
    return path, conn


def _decide(conn, cid, outcome, *, kind="PDUFA", title=None, asset_id=10, day=TODAY,
            event_id=None, resolved=None):
    _catalyst(conn, cid, kind, day, title or f"{kind} {cid}", asset_id=asset_id)
    conn.execute("UPDATE catalysts SET status = ? WHERE id = ?", (outcome, cid))
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                 " resolved_at, source, evidence, basis, dedupe, event_id) VALUES"
                 " (?, ?, ?, ?, 'regulatory_events', ?, 'the company announced it', ?, ?)",
                 (cid, outcome, day, resolved or day, f"ev {cid}", f"ev {cid}", event_id))
    conn.commit()


def _value(conn, asset_id, key):
    return conn.execute("SELECT value FROM assumptions WHERE asset_id = ? AND key = ?"
                        " AND indication_id IS NULL AND scenario = 'base'",
                        (asset_id, key)).fetchone()[0]


def _decisions(conn, rule):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM input_changes WHERE rule_id = ? ORDER BY created_at, change_key",
        (rule,))]


def test_a_letter_steps_the_odds_and_the_launch_by_rule_the_same_pass(decision_book):
    path, conn = decision_book
    _decide(conn, 1, "missed", event_id="url:letter")
    got = AR.crl_branch(path)
    assert got["applied"] == 2 and got["events"] == 1, got
    assert _value(conn, 10, "pos") == pytest.approx(T.after_crl(0.867), abs=1e-6)
    assert _value(conn, 10, "forecast_start_year") == 2028
    rows = {r["key"]: r for r in _decisions(conn, AR.CRL)}
    assert rows["pos"]["status"] == rows["forecast_start_year"]["status"] == "applied"
    edit = conn.execute("SELECT origin, reason, rule_id, event_id, new_source FROM"
                        " assumption_edits WHERE asset_id = 10 AND key = 'pos'"
                        " ORDER BY id DESC LIMIT 1").fetchone()
    assert tuple(edit)[:4] == ("rule", "regulatory", AR.CRL, "url:letter")
    assert "193 of 238 on the first cycle" in edit["new_source"]
    # The sizer then reads the letter from the rule's value, and a second pass decides
    # nothing.
    assert AR.crl_branch(path)["events"] == 0
    # The decision has reached the odds.
    assert AR.stale_decisions(conn, today=dt.date.today() + dt.timedelta(days=3)) == []


def test_a_letter_already_answered_by_a_seed_or_a_person_is_not_counted_twice(decision_book):
    """Relutrigine's seed correction of 2026-12-19 restated the odds after the letter;
    stepping the letter again from 0.46 would take them to 0.21."""
    path, conn = decision_book
    yesterday = (dt.date.today() - dt.timedelta(days=1)).isoformat()
    _decide(conn, 1, "missed", day=yesterday, resolved=TODAY)
    assumptions.save(conn, 10, [{"key": "pos", "value": 0.460377, "source": "back at Phase 3"},
                                {"key": "forecast_start_year", "value": 2028, "source": "x"}],
                     reason="seed_correction")
    conn.commit()
    got = AR.crl_branch(path)
    assert got["applied"] == 0 and got["nil"] == 2
    assert _value(conn, 10, "pos") == 0.460377
    assert all("restated after it by the seed file" in r["reason"]
               for r in _decisions(conn, AR.CRL))


def test_letters_before_the_rule_and_on_products_on_sale_are_left_alone(decision_book):
    path, conn = decision_book
    _decide(conn, 1, "missed", day="2026-12-16")             # relutrigine's day
    _decide(conn, 2, "missed", asset_id=11)
    got = AR.crl_branch(path)
    assert got["events"] == 1 and got["applied"] == 0 and got["nil"] == 1
    assert _value(conn, 10, "pos") == 0.867
    assert "on sale" in _decisions(conn, AR.CRL)[0]["reason"]


def test_the_company_release_and_fdas_own_letter_are_one_decision(decision_book):
    path, conn = decision_book
    _decide(conn, 1, "missed", event_id="url:release")
    conn.execute("INSERT INTO regulatory_events (event_key, source, company_id, ticker,"
                 " asset_id, kind, event_date, quote, read_at) VALUES ('openfda-crl:x',"
                 " 'openfda_crl', 1, 'AAA', 10, 'crl', ?, 'FDA complete response letter x',"
                 " ?)", (TODAY, TODAY + "T12:00:00Z"))
    conn.commit()
    got = AR.crl_branch(path)
    assert got["events"] == 2 and got["applied"] == 2
    assert _value(conn, 10, "pos") == pytest.approx(T.after_crl(0.867), abs=1e-6)
    assert any("the same letter as url:release" in r["reason"]
               for r in _decisions(conn, AR.CRL))


def test_an_approval_takes_the_odds_to_one_and_a_filing_decision_does_not(decision_book):
    path, conn = decision_book
    _decide(conn, 3, "met", kind="regulatory decision", title="AMT-130 BLA filing decision")
    assert AR.approval_step(path)["events"] == 0
    _decide(conn, 4, "met", title="relutrigine PDUFA")
    got = AR.approval_step(path)
    assert got["applied"] == 1
    assert _value(conn, 10, "pos") == 1.0


def test_a_decision_with_no_step_is_named_and_makes_the_run_abnormal(decision_book):
    path, conn = decision_book
    day = (dt.date.today() - dt.timedelta(days=3)).isoformat()
    _decide(conn, 1, "missed", day=day, resolved=TODAY)
    stale = AR.stale_decisions(conn)
    assert [(r["asset_id"], r["outcome"], r["held"]) for r in stale] == [(10, "missed", False)]
    health = run_health.summarise("2026-12-24 06:10:00", [], model="anthropic",
                                  decisions=stale)
    assert health["abnormal"] and "regulatory decision" in health["reasons"][0]
    AR.crl_branch(path)
    assert AR.stale_decisions(conn) == []


# --------------------------------------------------------------------------- the stepper
def _stakes_book(tmp_path, legs, *, marketed=0):
    """test_catalyst_stakes' Casgevy book, unlaunched, with the given stated legs."""
    from test_catalyst_stakes import _seed
    path = _seed(tmp_path)
    conn = db.get_connection(path)
    conn.execute("UPDATE assets SET is_marketed = ? WHERE id = 1", (marketed,))
    assumptions.save(conn, 1, [{"key": "pos_success", "value": legs[0], "source": "x"},
                               {"key": "pos_failure", "value": legs[1], "source": "x"}],
                     reason="correction")
    conn.commit()
    return path, conn


def _close(conn, cid, outcome):
    conn.execute("UPDATE catalysts SET status = ? WHERE id = ?", (outcome, cid))
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                 " resolved_at, source, evidence, basis, dedupe) VALUES (?, ?, ?, ?,"
                 " 'press_readouts', ?, 'an announced result that names this study', ?)",
                 (cid, outcome, TODAY, TODAY, f"ev {cid}", f"ev {cid}"))
    conn.commit()


def test_the_stepper_now_finds_a_catalyst_something_else_closed(tmp_path):
    """Until R7 the stepper's resolve looked only at pending rows, so a close made by the
    resolver, a regulatory reader or a carried resolution was never stepped."""
    path, conn = _stakes_book(tmp_path, (0.95, 0.40))
    _close(conn, 10, "met")
    got = stepper.run(path)
    assert got["stepped"] == 1, got
    assert conn.execute("SELECT value FROM assumptions WHERE asset_id = 1 AND key = 'pos'"
                        " AND indication_id IS NULL").fetchone()[0] == 0.95


def test_a_nil_failure_leg_on_a_decision_is_not_applied_on_a_letter(tmp_path):
    path, conn = _stakes_book(tmp_path, (1.0, 0.0))
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                 " expected_date, title, status) VALUES (13, 1, 1, 'PDUFA', ?, 'decision',"
                 " 'pending')", (TODAY,))
    conn.commit()
    _close(conn, 13, "missed")
    got = stepper.run(path)
    assert got["stepped"] == 0 and got["nil"] == 1
    why = conn.execute("SELECT reason FROM input_changes WHERE rule_id = 'legs_step'"
                       " AND catalyst_id = 13").fetchone()[0]
    assert "not a final failure" in why
    assert conn.execute("SELECT value FROM assumptions WHERE asset_id = 1 AND key = 'pos'"
                        " AND indication_id IS NULL").fetchone()[0] == 0.8
