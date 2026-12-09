"""Asset events written by rule, with no model (asset_rules.py), on a stand-in book."""

import pytest

import asset_rules as AR
import assumptions
import db
from test_catalyst_outcomes import _book, _catalyst

SINCE = "2026-12-08"


@pytest.fixture
def rules_book(tmp_path, monkeypatch):
    """A book with one marketed product (11, Fabhalta) beside the pipeline drug (10), and
    the write stubbed as the sizer's tests stub it: assumptions.save with the rule, priced."""
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    path, conn = _book(tmp_path)
    conn.execute("UPDATE companies SET reporting_currency = 'USD' WHERE id = 1")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name, is_marketed)"
                 " VALUES (11, 1, 'Fabhalta', 'iptacopan', 1)")
    assumptions.save(conn, 11, [
        {"key": "therapy_mode", "text_value": "marketed", "source": "seed"},
        {"key": "base_revenue", "value": 400.0, "unit": "mm USD",
         "source": "FY2025 10-K product revenue table"},
        {"key": "forecast_start_year", "value": 2026, "source": "seed"}], reason="initial_seed")
    assumptions.save(conn, 10, [
        {"key": "therapy_mode", "text_value": "launch", "source": "seed"},
        {"key": "pos", "value": 0.6, "source": "seed"},
        {"key": "forecast_start_year", "value": 2026, "unit": "year", "source": "seed"},
        {"key": "loe_year", "value": 2031, "unit": "year", "source": "seed"}],
        reason="initial_seed")
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, period_end, value,"
                 " unit, source, note, is_curated) VALUES (11, 2025, 'FY', '2025-12-31',"
                 " 400000000, 'USD', 'mdna_10k', 'filed 2026-02-20', 0)")
    conn.commit()
    import forecast_view

    def save(db_path, ticker, asset_id, rows, **kw):
        c = db.get_connection(db_path)
        assumptions.save(c, asset_id, rows, reason=kw["reason"], rationale=kw["rationale"],
                         changed_by=kw["changed_by"], event_id=kw["event_id"],
                         rule_id=kw["rule_id"])
        c.commit()
        c.close()
        return {"rnpv_before": 100.0, "rnpv_after": 120.0}
    monkeypatch.setattr(forecast_view, "save_assumptions", save)
    return path, conn


def _quarter(conn, year, period, end, value_mm, filed="2026-10-29", asset_id=11):
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, period_end, value,"
                 " unit, source, note, is_curated) VALUES (?, ?, ?, ?, ?, 'USD',"
                 " 'earnings_exhibit', ?, 0)",
                 (asset_id, year, period, end, value_mm * 1e6, f"8-K exhibit X, filed {filed}"))
    conn.commit()


def _four(conn, q3_filed="2026-12-09", q3=150.0):
    _quarter(conn, 2025, "Q4", "2025-12-31", 110.0, filed="2026-02-04")
    _quarter(conn, 2026, "Q1", "2026-03-31", 120.0, filed="2026-04-29")
    _quarter(conn, 2026, "Q2", "2026-06-30", 130.0, filed="2026-07-29")
    _quarter(conn, 2026, "Q3", "2026-09-30", q3, filed=q3_filed)


def _value(conn, asset_id, key):
    return conn.execute("SELECT value FROM assumptions WHERE asset_id = ? AND key = ?"
                        " AND indication_id IS NULL", (asset_id, key)).fetchone()[0]


def _changes(conn, rule):
    return [dict(r) for r in conn.execute(
        "SELECT * FROM input_changes WHERE rule_id = ? ORDER BY created_at", (rule,))]


# --------------------------------------------------------------------------- (a) revenue
def test_a_new_quarter_rebases_a_marketed_product_on_its_trailing_four_quarters(rules_book):
    path, conn = rules_book
    _four(conn)
    got = AR.revenue_rebase(path, since=SINCE)
    assert got["applied"] == 1 and got["events"] == 1
    assert _value(conn, 11, "base_revenue") == 510.0          # 110 + 120 + 130 + 150
    edit = conn.execute("SELECT origin, rule_id, reason, event_id, new_source FROM assumption_edits"
                        " WHERE key = 'base_revenue' ORDER BY id DESC LIMIT 1").fetchone()
    assert tuple(edit)[:4] == ("rule", AR.REBASE, "revenue_rebase", "revenue:11:2026-09-30")
    assert "Q4 2025 to Q3 2026" in edit["new_source"]
    change = _changes(conn, AR.REBASE)[0]
    assert (change["status"], change["key"], change["old_value"], change["new_value"]) == (
        "applied", "base_revenue", 400.0, 510.0)
    assert "rNPV 100 to 120" in change["reason"]
    # It shows on the review list as an unread step.
    import review
    assert [i["rule"] for i in review.unreviewed(conn)] == [AR.REBASE]
    # Decided once.
    assert AR.revenue_rebase(path, since=SINCE)["events"] == 0


def test_without_four_quarters_on_file_the_rule_records_a_nil(rules_book):
    path, conn = rules_book
    _quarter(conn, 2026, "Q2", "2026-06-30", 130.0, filed="2026-07-29")
    _quarter(conn, 2026, "Q3", "2026-09-30", 150.0, filed="2026-12-09")
    got = AR.revenue_rebase(path, since=SINCE)
    assert got["nil"] == 1 and got["applied"] == 0
    assert _value(conn, 11, "base_revenue") == 400.0
    change = _changes(conn, AR.REBASE)[0]
    assert change["status"] == "nil" and change["key"] == "*"
    assert "not on file" in change["reason"] and "Q3 2026, Q2 2026" in change["reason"]


def test_a_gap_in_the_quarters_is_not_a_trailing_year(rules_book):
    path, conn = rules_book
    _quarter(conn, 2025, "Q3", "2025-09-30", 100.0, filed="2025-10-29")
    _quarter(conn, 2026, "Q1", "2026-03-31", 120.0, filed="2026-04-29")
    _quarter(conn, 2026, "Q2", "2026-06-30", 130.0, filed="2026-07-29")
    _quarter(conn, 2026, "Q3", "2026-09-30", 150.0, filed="2026-12-09")
    assert AR.revenue_rebase(path, since=SINCE)["nil"] == 1
    assert _value(conn, 11, "base_revenue") == 400.0


def test_a_quarter_filed_before_the_rule_began_is_not_news(rules_book):
    path, conn = rules_book
    _four(conn, q3_filed="2026-10-29")
    assert AR.revenue_rebase(path, since=SINCE)["events"] == 0
    # By hand, from an earlier day, it is.
    assert AR.revenue_rebase(path, since="2026-10-01")["applied"] == 1


def test_a_value_a_person_set_after_the_filing_stands(rules_book):
    path, conn = rules_book
    _four(conn)
    assumptions.save(conn, 11, [{"key": "base_revenue", "value": 450.0, "unit": "mm USD",
                                 "source": "analyst"}], reason="correction",
                     changed_by="analyst")
    conn.execute("UPDATE assumption_edits SET changed_at = '2026-12-09 12:00:00'"
                 " WHERE key = 'base_revenue' AND reason = 'correction'")
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, period_end, value,"
                 " unit, source, is_curated) VALUES (11, 2024, 'FY', '2024-12-31', 450000000,"
                 " 'USD', 'x', 0)")
    conn.commit()
    got = AR.revenue_rebase(path, since=SINCE)
    assert got["held"] == 1 and _value(conn, 11, "base_revenue") == 450.0
    change = _changes(conn, AR.REBASE)[0]
    assert change["status"] == "held" and "their value stands" in change["reason"]


def test_a_base_struck_on_another_definition_is_left_for_a_person(rules_book):
    path, conn = rules_book
    _four(conn)
    conn.execute("UPDATE assumptions SET value = 640.0 WHERE asset_id = 11 AND key = 'base_revenue'")
    conn.commit()
    got = AR.revenue_rebase(path, since=SINCE)
    assert got["nil"] == 1 and _value(conn, 11, "base_revenue") == 640.0
    assert "another definition" in _changes(conn, AR.REBASE)[0]["reason"]


def test_a_write_the_checks_refuse_is_a_recorded_nil(rules_book):
    path, conn = rules_book
    _four(conn, q3=-900.0)                # a sum below nothing: validate.refuse_if_bad
    got = AR.revenue_rebase(path, since=SINCE)
    assert got["nil"] == 1 and _value(conn, 11, "base_revenue") == 400.0
    assert "refused by the checks" in _changes(conn, AR.REBASE)[0]["reason"]


def test_a_demoted_rule_holds_its_writes(rules_book):
    path, conn = rules_book
    for n in (1, 2):
        conn.execute("INSERT INTO input_changes (change_key, event_id, rule_id, key, status,"
                     " created_at) VALUES (?, ?, ?, 'base_revenue', 'applied', '2026-12-08')",
                     (f"old{n}", f"revenue:9:{n}", AR.REBASE))
        conn.execute("INSERT INTO reviews (item_key, verdict, reviewed_at) VALUES (?, 'reversed',"
                     " '2026-12-08')", (f"change:old{n}",))
    conn.commit()
    _four(conn)
    got = AR.revenue_rebase(path, since=SINCE)
    assert got["held"] == 1 and _value(conn, 11, "base_revenue") == 400.0
    assert "demoted" in [c for c in _changes(conn, AR.REBASE) if c["event_id"].startswith(
        "revenue:11")][0]["reason"]


def test_the_rules_run_on_the_runner_too_and_decide_once(rules_book, monkeypatch):
    """No model, so both books reach one answer: the run applies the rule as the Mac
    would, and the content key keeps a second run from deciding again."""
    path, conn = rules_book
    _four(conn)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.delenv("ER_TOOL_SIZE_ON_RUNNER", raising=False)
    assert AR.run(path)["revenue_rebase"]["applied"] == 1
    assert _value(conn, 11, "base_revenue") == 510.0
    assert AR.run(path)["revenue_rebase"]["applied"] == 0


# --------------------------------------------------------------------------- (b) delay
def _extended(conn, decision="2027-02-28", asset_id=10, key="url:ext"):
    conn.execute("INSERT INTO regulatory_events (event_key, source, company_id, ticker, asset_id,"
                 " kind, drug, event_date, decision_date, quote, read_at) VALUES (?, 'company', 1,"
                 " 'AAA', ?, 'review_extended', 'Rhapsido', '2026-12-08', ?, 'The FDA extended"
                 " the review of Rhapsido to a new target action date.', '2026-12-08T12:00:00Z')",
                 (key, asset_id, decision))
    conn.commit()


def test_an_extended_review_into_a_later_year_moves_the_launch(rules_book):
    path, conn = rules_book
    _catalyst(conn, 1, "PDUFA", "2027-02-28", "Rhapsido PDUFA")
    _extended(conn)
    got = AR.launch_delay(path, since=SINCE)
    assert got["applied"] == 1 and _value(conn, 10, "forecast_start_year") == 2027
    edit = conn.execute("SELECT rule_id, reason, origin FROM assumption_edits"
                        " WHERE key = 'forecast_start_year' ORDER BY id DESC LIMIT 1").fetchone()
    assert tuple(edit) == (AR.DELAY, "trial_delay", "rule")
    # The model does not size the same delay again.
    import sizer

    def ask(*a, **k):
        raise AssertionError("the sizer asked the model about a delay the rule decided")
    got = sizer.run(path, ask=ask)
    assert got["events"] == 0 and not got["errors"]


def test_a_launch_already_after_the_decision_does_not_move(rules_book):
    path, conn = rules_book
    conn.execute("UPDATE assumptions SET value = 2028 WHERE asset_id = 10 AND key = 'forecast_start_year'")
    conn.commit()
    _extended(conn)
    got = AR.launch_delay(path, since=SINCE)
    assert got["nil"] == 1 and _value(conn, 10, "forecast_start_year") == 2028
    assert "already modelled in 2028" in _changes(conn, AR.DELAY)[0]["reason"]


def _slip(conn, nct, phase, old, new, asset_id=10, cid=5):
    conn.execute("INSERT INTO trials (nct_id, title, phase) VALUES (?, 'A study', ?)", (nct, phase))
    _catalyst(conn, cid, "data readout", old, f"{phase}, Rhapsido", nct, asset_id=asset_id)
    conn.execute("UPDATE catalysts SET is_curated = 0, nct_id = ? WHERE id = ?", (nct, cid))
    conn.execute("INSERT INTO changes (entity_type, entity_key, field, old_value, new_value,"
                 " change_type, detected_at) VALUES ('trial', ?, 'primary_completion_date', ?, ?,"
                 " 'date_slip', '2026-12-09 06:00:00')", (nct, old, new))
    conn.commit()


def test_a_phase_3_slip_into_a_later_year_moves_the_launch_to_that_year(rules_book):
    path, conn = rules_book
    _slip(conn, "NCT00000009", "Phase 3", "2026-06-30", "2028-03-31")
    got = AR.launch_delay(path, since=SINCE)
    assert got["applied"] == 1 and _value(conn, 10, "forecast_start_year") == 2028
    change = _changes(conn, AR.DELAY)[0]
    assert change["event_id"] == "registry:NCT00000009:2028-03-31"
    assert "NCT00000009 (Phase 3) moved its primary completion" in change["reason"]


def test_another_late_gate_sooner_keeps_the_launch_where_it_is(rules_book):
    path, conn = rules_book
    _slip(conn, "NCT00000009", "Phase 3", "2026-06-30", "2028-03-31")
    _catalyst(conn, 6, "regulatory submission", "2027-01-15", "Rhapsido NDA filing")
    conn.execute("UPDATE assumptions SET value = 2027 WHERE asset_id = 10 AND key = 'forecast_start_year'")
    conn.commit()
    got = AR.launch_delay(path, since=SINCE)
    assert got["nil"] == 1 and _value(conn, 10, "forecast_start_year") == 2027


def test_a_step_past_three_years_waits_for_a_person(rules_book):
    path, conn = rules_book
    _slip(conn, "NCT00000009", "Phase 3", "2026-06-30", "2031-03-31")
    got = AR.launch_delay(path, since=SINCE)
    assert got["held"] == 1 and _value(conn, 10, "forecast_start_year") == 2026
    change = _changes(conn, AR.DELAY)[0]
    assert change["status"] == "held" and change["new_value"] == 2031


def test_an_early_phase_slip_or_a_marketed_drug_moves_nothing(rules_book):
    path, conn = rules_book
    _slip(conn, "NCT00000008", "Phase 2", "2026-06-30", "2028-03-31")
    assert AR.launch_delay(path, since=SINCE)["events"] == 0
    # A marketed drug's study slipping is a label expansion running late: not an event.
    _slip(conn, "NCT00000007", "Phase 3", "2026-06-30", "2028-03-31", asset_id=11, cid=7)
    assert AR.launch_delay(path, since=SINCE)["events"] == 0
    # Its extended review is, and says why it moves nothing.
    _extended(conn, asset_id=11, key="url:ext11")
    got = AR.launch_delay(path, since=SINCE)
    assert got["nil"] == 1 and _value(conn, 11, "forecast_start_year") == 2026
    assert "is marketed" in _changes(conn, AR.DELAY)[0]["reason"]


def test_a_launch_a_person_set_after_the_news_stands(rules_book):
    path, conn = rules_book
    _extended(conn)
    assumptions.save(conn, 10, [{"key": "forecast_start_year", "value": 2026, "unit": "year",
                                 "source": "analyst"}], reason="correction", changed_by="analyst")
    conn.execute("UPDATE assumption_edits SET changed_at = '2026-12-09 09:00:00'"
                 " WHERE key = 'forecast_start_year' AND reason = 'correction'")
    conn.commit()
    got = AR.launch_delay(path, since=SINCE)
    assert got["held"] == 1 and _value(conn, 10, "forecast_start_year") == 2026


# --------------------------------------------------------------------------- (c) LOE
def test_a_stated_generic_entry_sets_the_loss_of_exclusivity_year(rules_book):
    path, conn = rules_book
    conn.execute("INSERT INTO regulatory_events (event_key, source, company_id, ticker, asset_id,"
                 " kind, drug, event_date, decision_date, quote, read_at) VALUES ('url:gx',"
                 " 'company', 1, 'AAA', 10, 'patent_settlement', 'Rhapsido', '2026-12-09',"
                 " '2029-03-01', 'Under the settlement the generic may enter on March 1, 2029.',"
                 " '2026-12-09T08:00:00Z')")
    conn.commit()
    got = AR.loss_of_exclusivity(path, since=SINCE)
    assert got["applied"] == 1 and _value(conn, 10, "loe_year") == 2029
    edit = conn.execute("SELECT rule_id, reason FROM assumption_edits WHERE key = 'loe_year'"
                        " ORDER BY id DESC LIMIT 1").fetchone()
    assert tuple(edit) == (AR.LOE, "loss_of_exclusivity")
    assert "a patent settlement dated 2029-03-01" in _changes(conn, AR.LOE)[0]["reason"]


def test_the_loe_rule_has_no_live_feed_yet(rules_book):
    """The reader hook is in place and nothing writes its kinds: no event, no write."""
    path, conn = rules_book
    got = AR.loss_of_exclusivity(path, since=SINCE)
    assert got == {"events": 0, "applied": 0, "held": 0, "nil": 0, "lines": [], "errors": []}


def test_the_watch_and_the_refresh_call_the_rules_before_the_sizer():
    import inspect

    import refresh
    import watch
    src = inspect.getsource(watch.read)
    assert src.index('"asset_rules"') < src.index('("sizer"')
    full = inspect.getsource(refresh)
    assert full.count('mapped["asset_rules"]') == 2
    assert full.count('drugsfda_confirm.confirm_approvals(db_path)') == 2


def test_a_quarter_from_a_filing_table_is_dated_by_its_filing_not_by_the_refresh(rules_book):
    path, conn = rules_book
    _quarter(conn, 2025, "Q4", "2025-12-31", 110.0, filed="2026-02-04")
    _quarter(conn, 2026, "Q1", "2026-03-31", 120.0, filed="2026-04-29")
    _quarter(conn, 2026, "Q2", "2026-06-30", 130.0, filed="2026-07-29")
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, period_end, value,"
                 " unit, source, note, is_curated, updated_at) VALUES (11, 2026, 'Q3',"
                 " '2026-09-30', 150000000, 'USD', 'filing table 0000000001-26-000009',"
                 " 'Fabhalta $ 150', 0, '2026-12-09 06:00:00')")
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession) VALUES"
                 " (1, '10-Q', '2026-11-03', '0000000001-26-000009')")
    conn.commit()
    # Rewritten by this morning's refresh, filed in November: not news since 8 December.
    assert AR.revenue_rebase(path, since=SINCE)["events"] == 0
    assert AR.revenue_rebase(path, since="2026-11-01")["applied"] == 1


def test_a_cliff_inside_the_trailing_year_is_left_for_a_person(rules_book):
    """Eroded from the LOE year by the forecast, a base that already fell would fall twice."""
    path, conn = rules_book
    assumptions.save(conn, 11, [{"key": "loe_year", "value": 2026, "unit": "year",
                                 "source": "seed"}], reason="initial_seed")
    conn.commit()
    _four(conn)
    got = AR.revenue_rebase(path, since=SINCE)
    assert got["nil"] == 1 and _value(conn, 11, "base_revenue") == 400.0
    assert "falls inside the trailing four quarters" in _changes(conn, AR.REBASE)[0]["reason"]
