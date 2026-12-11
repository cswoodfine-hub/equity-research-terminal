"""An unapproved layer on a selling product launches after its readout and review
(layer_launch.py, 2026-12-11), not in the forecast's first year."""
import datetime as dt
import sqlite3

import pytest

import forecast
import layer_launch as L

TODAY = dt.date(2026, 12, 11)


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.executescript("""
        CREATE TABLE asset_indications (id INTEGER PRIMARY KEY, asset_id INT, indication_id INT, phase TEXT);
        CREATE TABLE catalysts (id INTEGER PRIMARY KEY, asset_indication_id INT, catalyst_type TEXT,
                                expected_date TEXT, title TEXT, nct_id TEXT, status TEXT,
                                resolved_event_date TEXT);
        INSERT INTO asset_indications VALUES (1, 10, 100, 'Phase 3'), (2, 10, 200, 'Phase 2'),
                                             (3, 10, 300, 'Phase 2'), (4, 10, 400, NULL);""")
    return c


def test_a_phase_3_readout_is_filed_on_the_day_and_reviewed_in_ten_months(conn):
    conn.execute("INSERT INTO catalysts VALUES (1, 1, 'data readout', '2027-05-01', 'Phase 3, X', 'NCT1', 'pending', NULL)")
    year, basis = L.for_layer(conn, 10, 100, "Oncology", TODAY)
    assert year == 2028 and "10 months" in basis            # 2027-05 + 10 months = 2028-03


def test_a_phase_2_readout_needs_a_phase_3_first(conn):
    conn.execute("INSERT INTO catalysts VALUES (2, 2, 'data readout', '2027-01-01', 'Phase 2, X', 'NCT2', 'pending', NULL)")
    year, basis = L.for_layer(conn, 10, 200, "Oncology", TODAY)
    assert year >= 2032 and "Phase 3 of" in basis


def test_a_pending_fda_decision_is_the_launch(conn):
    conn.execute("INSERT INTO catalysts VALUES (3, 1, 'PDUFA', '2027-08-30', 'sBLA decision', NULL, 'pending', NULL)")
    assert L.for_layer(conn, 10, 100, "Oncology", TODAY)[0] == 2027


def test_an_overdue_readout_counts_from_today(conn):
    conn.execute("INSERT INTO catalysts VALUES (4, 1, 'data readout', '2025-03-01', 'Phase 3, X', 'NCT1', 'pending', NULL)")
    assert L.for_layer(conn, 10, 100, "Oncology", TODAY)[0] == 2027  # 2026-12 + 10 months


def test_with_nothing_pending_the_pairings_phase_dates_it_and_none_keeps_year_one(conn):
    assert L.for_layer(conn, 10, 100, "Oncology", TODAY)[0] == 2027  # Phase 3: today + review
    assert L.for_layer(conn, 10, 300, "Oncology", TODAY)[0] >= 2031  # Phase 2: + a Phase 3
    assert L.for_layer(conn, 10, 400, "Oncology", TODAY)[0] is None


def test_a_met_readout_is_filed_the_day_it_landed(conn):
    conn.execute("INSERT INTO catalysts VALUES (5, 3, 'data readout', '2026-06-01', 'Phase 2, X', 'NCT3', 'met', '2026-06-15')")
    assert L.for_layer(conn, 10, 300, "Oncology", TODAY)[0] == 2027  # 2026-06-15 + 10 months


def test_the_derived_series_starts_in_the_launch_year():
    ind = {"name": "x", "scalars": {"prevalence": 1000.0, "incidence": 1000.0, "eligible_pct": 0.5,
                                    "penetration_peak_pct": 0.2, "ramp_midpoint_year": 2.15,
                                    "ramp_steepness": 1.005}, "series": {}}
    years = list(range(2026, 2036))
    now = forecast.patients_for_indication(dict(ind), years, [])["used"]
    later = forecast.patients_for_indication(dict(ind, launch_year=2029), years, [])["used"]
    assert later[:3] == [0.0, 0.0, 0.0] and later[3:] == pytest.approx(now[:7])


def test_a_layer_at_filing_odds_with_nothing_pending_is_a_review_away(conn):
    assert L.for_layer(conn, 10, 300, "Oncology", TODAY, odds=0.92)[0] == 2027
    assert L.for_layer(conn, 10, 300, "Oncology", TODAY, odds=0.4)[0] >= 2031


def test_a_month_only_readout_is_read_as_mid_month(conn):
    conn.execute("INSERT INTO catalysts VALUES (9, 1, 'data readout', '2027-10', 'Phase 3, X', 'NCT9', 'pending', NULL)")
    assert L._day("2027-10") == dt.date(2027, 10, 15)
    assert L.for_layer(conn, 10, 100, "Oncology", TODAY)[0] == 2028     # 2027-10 + 10 months


def test_a_crowding_claimant_is_carried_at_its_layers_own_rate():
    import pool_crowding as P
    asset = {"discontinuation_pct": 0.77, "price_basis": "labelled_year"}
    assert P.claimant_stop(asset, {"discontinuation_pct": 0.218}) == pytest.approx(min(1.0, -__import__("math").log(1 - 0.218)))
    assert P.claimant_stop({"discontinuation_pct": 0.3}, {}) == 0.3
