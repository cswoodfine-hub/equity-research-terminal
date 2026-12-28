"""Catalysts with stakes: the calendar ranked by dollars rather than by date.

The stake is the rNPV under one leg less the rNPV under the other, and rNPV is NPV times
the probability, so one build prices both and a stake can never say anything the model
would not. Stated legs (both rows on file) win; otherwise a big pharma Phase 2 or 3
asset is priced from the legs its gate derives, on the one catalyst that is that gate.
"""

import datetime as dt
import json

import pytest

import assumptions as A
import catalysts as C
import db
import approved_indications as AI
import forecast_view as V
import pos_granular as PG


@pytest.fixture(autouse=True)
def _derived_resolve_on(monkeypatch):
    # These tests cover the resolve path itself; the switch that keeps it off on the
    # live book until main carries the derivation fix is tested on its own below.
    monkeypatch.setattr(V, "DERIVED_RESOLVE", True)


def _seed(tmp_path):
    path = str(tmp_path / "stakes.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'VRTX', 'Vertex')")
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (2, 'CRSP', 'CRISPR')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Casgevy', 1)")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (2, 1, 'Unpriced', 1)")
    conn.execute("INSERT INTO indications (id, name) VALUES (1, 'Anemia, Sickle Cell')")
    rows = [{"key": k, "value": v, "source": "t"} for k, v in (
        ("net_price_per_patient", 1.8), ("cogs_per_patient", 0.75),
        ("sga_pct", 0.2), ("rd_pct", 0.1), ("tax_rate", 0.15),
        ("wacc", 0.10), ("pos", 0.8), ("economics_share", 0.6),
        ("pos_success", 0.95), ("pos_failure", 0.40),
        ("forecast_start_year", 2026), ("forecast_years", 3))]
    rows.append({"key": "therapy_mode", "text_value": "one_time", "source": "t"})
    rows.append({"key": "partner_ticker", "text_value": "CRSP", "source": "t"})
    for year, patients in ((2026, 100), (2027, 200), (2028, 300)):
        rows.append({"key": "new_patients", "indication_id": 1, "year": year,
                     "value": patients, "source": "t"})
    A.save(conn, 1, rows)
    conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                 " value, period_end) VALUES (1, 'WeightedAverageDilutedShares', 'FY',"
                 " 2025, 258000000, '2025-12-31')")
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                 " expected_date, title, description, status) VALUES"
                 " (10, 1, 1, 'data readout', date('now', '+90 days'),"
                 " 'Phase 3 long-term follow-up', 'NCT1', 'pending')")
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                 " expected_date, title, description, status) VALUES"
                 " (11, 1, 2, 'data readout', date('now', '+30 days'),"
                 " 'A readout on an unpriced asset', 'NCT2', 'pending')")
    conn.commit(); conn.close()
    return path


# --- the ranking ------------------------------------------------------------

def test_a_priced_catalyst_carries_its_swing_and_the_unpriced_says_what_would(tmp_path):
    path = _seed(tmp_path)
    out = V.catalyst_stakes(path, "VRTX")
    assert [r["id"] for r in out["priced"]] == [10]
    row = out["priced"][0]
    # the stake is the arithmetic of the two legs, at the company's share
    up = V.whatif(path, "VRTX", 1, pos=0.95)["varied"]["rnpv"]
    down = V.whatif(path, "VRTX", 1, pos=0.40)["varied"]["rnpv"]
    assert row["swing"] == pytest.approx(up - down)
    assert row["share"] == 0.6
    assert row["share_swing"] == pytest.approx((up - down) * 0.6)
    assert row["per_share"] == pytest.approx((up - down) * 0.6 * 1e6 / 258e6)
    unpriced = out["unpriced"]
    assert [r["id"] for r in unpriced] == [11]
    assert set(unpriced[0]["missing"]) == {"pos_success", "pos_failure"}


def test_a_retired_programmes_readout_is_not_on_the_list(tmp_path):
    """Amlitelimab, zimberelimab and camlipixant were retired with filed reasons and still
    read "no forecast", as if a model were all they lacked."""
    path = _seed(tmp_path)
    assert 11 in [r["id"] for r in V.catalyst_stakes(path, "VRTX")["unpriced"]]
    conn = db.get_connection(path)
    conn.execute("INSERT INTO retired_programmes (asset_id, stopped_on, basis)"
                 " VALUES (2, '2026-07-24', 'development discontinued')")
    conn.commit(); conn.close()
    out = V.catalyst_stakes(path, "VRTX")
    assert 11 not in [r["id"] for r in out["unpriced"] + out["priced"]]
    assert 10 in [r["id"] for r in out["priced"]]


def test_the_partner_prices_the_same_event_at_its_share(tmp_path):
    path = _seed(tmp_path)
    out = V.catalyst_stakes(path, "CRSP")
    assert [r["id"] for r in out["priced"]] == [10]
    assert out["priced"][0]["share"] == pytest.approx(0.4)
    # the unpriced asset belongs to Vertex alone and has no partner row
    assert out["unpriced"] == []


def test_priced_rank_by_size_not_date(tmp_path):
    """A second priced catalyst on a nearer date but a smaller swing sorts second."""
    path = _seed(tmp_path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (3, 1, 'Smaller', 1)")
    rows = [{"key": k, "value": v, "source": "t"} for k, v in (
        ("net_price_per_patient", 0.2), ("cogs_per_patient", 0.05),
        ("sga_pct", 0.2), ("rd_pct", 0.1), ("tax_rate", 0.15),
        ("wacc", 0.10), ("pos", 0.5), ("pos_success", 0.6), ("pos_failure", 0.4),
        ("forecast_start_year", 2026), ("forecast_years", 3))]
    rows.append({"key": "therapy_mode", "text_value": "one_time", "source": "t"})
    rows.append({"key": "new_patients", "indication_id": 1, "year": 2026,
                 "value": 50, "source": "t"})
    A.save(conn, 3, rows)
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                 " expected_date, title, status) VALUES (12, 1, 3, 'data readout',"
                 " date('now', '+10 days'), 'Sooner but smaller', 'pending')")
    conn.commit(); conn.close()
    out = V.catalyst_stakes(path, "VRTX")
    assert [r["id"] for r in out["priced"]] == [10, 12]     # size first, not date


# --- resolve ----------------------------------------------------------------

def test_resolve_steps_the_pos_and_keeps_both_sides_of_history(tmp_path):
    path = _seed(tmp_path)
    before = V.asset_forecast(path, "VRTX", 1)["result"]["rnpv"]
    out = V.resolve_catalyst(path, "VRTX", 10, "missed")
    assert out["pos_applied"] == 0.40
    after = V.asset_forecast(path, "VRTX", 1)["result"]
    assert after["pos"] == 0.40
    assert after["pos_basis"] == "stated"
    assert after["rnpv"] == pytest.approx(before * 0.40 / 0.80)
    conn = db.get_connection(path)
    # the catalyst left the calendar with the outcome on its row
    assert conn.execute("SELECT status FROM catalysts WHERE id = 10"
                        ).fetchone()[0] == "missed"
    assert "resolved missed" in conn.execute(
        "SELECT description FROM catalysts WHERE id = 10").fetchone()[0]
    assert C.list_catalysts(path, within_days=365, ticker="VRTX") == [
        r for r in C.list_catalysts(path, within_days=365, ticker="VRTX")
        if r["id"] != 10]
    # both sides of the event are on file: the pre snapshot and the post one
    snaps = [json.loads(r[0]) for r in conn.execute(
        "SELECT payload FROM snapshots WHERE source = 'forecast'"
        " AND entity_key = '1' ORDER BY id")]
    conn.close()
    assert len(snaps) >= 2
    assert snaps[-2]["pos"] == pytest.approx(0.80)      # pre-event
    assert snaps[-1]["pos"] == pytest.approx(0.40)      # post-event


def test_resolve_refuses_what_it_should(tmp_path):
    path = _seed(tmp_path)
    with pytest.raises(ValueError):                      # not an outcome
        V.resolve_catalyst(path, "VRTX", 10, "maybe")
    with pytest.raises(ValueError):                      # no priced leg on file
        V.resolve_catalyst(path, "VRTX", 11, "met")
    assert V.resolve_catalyst(path, "LLY", 10, "met") is None    # unknown ticker
    V.resolve_catalyst(path, "VRTX", 10, "met")
    with pytest.raises(ValueError):                      # already resolved
        V.resolve_catalyst(path, "VRTX", 10, "missed")


def test_the_partner_can_resolve_too(tmp_path):
    """CRISPR watches the same readout; either side of the economics may record it."""
    path = _seed(tmp_path)
    out = V.resolve_catalyst(path, "CRSP", 10, "met")
    assert out["pos_applied"] == 0.95


def test_a_resolved_catalyst_leaves_list_catalysts(tmp_path):
    path = _seed(tmp_path)
    assert {r["id"] for r in C.list_catalysts(path, 365, "VRTX")} == {10, 11}
    V.resolve_catalyst(path, "VRTX", 10, "met")
    assert {r["id"] for r in C.list_catalysts(path, 365, "VRTX")} == {11}


def test_list_catalysts_now_carries_the_asset_handle(tmp_path):
    path = _seed(tmp_path)
    row = C.list_catalysts(path, 365, "VRTX")[0]
    assert "asset_id" in row and "status" in row



# --- stated legs stay on the event they are tied to ---------------------------

def _casgevy(tmp_path):
    """Casgevy's book: the stated legs cite the long-term follow-up NCT05356195, which
    is catalyst 10. Two more readouts (the sickle cell studies NCT05329649 and
    NCT05477563) reach the asset only through their studies: the catalysts carry no
    asset id."""
    path = _seed(tmp_path)
    conn = db.get_connection(path)
    conn.execute("UPDATE assumptions SET source = 'durability (NCT05356195)'"
                 " WHERE key IN ('pos_success', 'pos_failure')")
    for nct in ("NCT05356195", "NCT05329649", "NCT05477563"):
        conn.execute("INSERT INTO trials (nct_id, asset_id, sponsor_company_id, phase,"
                     " overall_status, primary_completion_date) VALUES (?, 1, 1,"
                     " 'Phase 3', 'Recruiting', date('now', '+200 days'))", (nct,))
    conn.execute("UPDATE catalysts SET source_url ="
                 " 'https://clinicaltrials.gov/study/NCT05356195' WHERE id = 10")
    for cid, nct, days in ((217, "NCT05329649", 60), (219, "NCT05477563", 70)):
        conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                     " expected_date, title, description, is_curated, source_url, status)"
                     " VALUES (?, 1, NULL, 'data readout', date('now', ?), 'Phase 3,"
                     " Casgevy', ?, 0, ?, 'pending')",
                     (cid, f"+{days} days", nct, f"https://clinicaltrials.gov/study/{nct}"))
    conn.commit(); conn.close()
    return path


def test_stated_legs_price_once_on_the_study_they_cite(tmp_path):
    path = _casgevy(tmp_path)
    for ticker, share in (("VRTX", 0.6), ("CRSP", 0.4)):
        out = V.catalyst_stakes(path, ticker)
        assert [r["id"] for r in out["priced"]] == [10], ticker
        assert out["priced"][0]["share"] == pytest.approx(share)
        got = _by_id(out)
        for cid in (217, 219):
            assert got[cid]["priced"] is False
            assert got[cid]["reason"] == "stated_elsewhere", ticker
            assert got[cid]["why"] == (
                "The stated legs on file are tied to catalyst 10 (NCT05356195), and this "
                "event reaches the asset only through its study, so it is not priced "
                "against them.")
            assert "own_asset_id" not in got[cid] and "owner_company_id" not in got[cid]
            _house_style(got[cid]["why"])
    assert set(V.STAKE_REASONS) >= {"stated_elsewhere"}


def test_a_stated_resolve_is_refused_on_a_study_the_legs_do_not_cite(tmp_path):
    path = _casgevy(tmp_path)
    for cid in (217, 219):
        with pytest.raises(ValueError, match="only through its study"):
            V.resolve_catalyst(path, "VRTX", cid, "missed")
    conn = db.get_connection(path)
    assert conn.execute("SELECT COUNT(*) FROM catalysts WHERE status != 'pending'"
                        ).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM assumptions WHERE key = 'pos'"
                        " AND source LIKE 'catalyst %'").fetchone()[0] == 0
    conn.close()
    assert V.resolve_catalyst(path, "CRSP", 10, "missed")["pos_applied"] == 0.40


def test_stated_legs_tied_to_two_events_are_priced_on_the_first_once(tmp_path):
    """With no study cited, the analyst's own asset link ties the legs; two such events
    are one risk, priced on the earlier. Readout legs (a success leg below one) never
    price a regulator's decision (R7)."""
    path = _seed(tmp_path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                 " expected_date, title, status) VALUES (12, 1, 1, 'data readout',"
                 " date('now', '+150 days'), 'Phase 3 second cohort', 'pending')")
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                 " expected_date, title, status) VALUES (13, 1, 1, 'PDUFA',"
                 " date('now', '+200 days'), 'Casgevy decision', 'pending')")
    conn.commit(); conn.close()
    got = _by_id(V.catalyst_stakes(path, "VRTX"))
    assert got[10]["priced"] and not got[12]["priced"] and not got[13]["priced"]
    assert got[12]["reason"] == got[13]["reason"] == "stated_elsewhere"
    assert got[12]["why"].startswith("The stated legs on file are priced once, on "
                                     "catalyst 10 (")
    assert "a regulator's decision is not priced against them" in got[13]["why"]
    with pytest.raises(ValueError, match="priced once"):
        V.resolve_catalyst(path, "VRTX", 12, "met")
    with pytest.raises(ValueError, match="regulator's decision"):
        V.resolve_catalyst(path, "VRTX", 13, "met")


def test_approval_legs_price_the_decision_whatever_a_month_only_readout_says(tmp_path):
    """Relutrigine, 2026-12-16: legs written for the PDUFA (success one, failure nil) were
    tied to the EMERALD readout, dated "2026-12", which sorted before "2026-12-27" as
    text. Legs whose success leg is one price the decision; a month sorts at its end."""
    path = _seed(tmp_path)
    conn = db.get_connection(path)
    A.save(conn, 1, [{"key": "pos_success", "value": 1.0, "source": "approval"},
                     {"key": "pos_failure", "value": 0.0, "source": "convention"}],
           reason="correction")
    month = conn.execute("SELECT strftime('%Y-%m', date('now', '+40 days'))").fetchone()[0]
    day = conn.execute("SELECT date(? || '-01', '+1 month', '-10 days')",
                       (month,)).fetchone()[0]
    conn.execute("UPDATE catalysts SET expected_date = ? WHERE id = 10", (month,))
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                 " expected_date, title, status) VALUES (13, 1, 1, 'PDUFA', ?,"
                 " 'Casgevy decision', 'pending')", (day,))
    conn.commit(); conn.close()
    got = _by_id(V.catalyst_stakes(path, "VRTX"))
    assert got[13]["priced"] and not got[10]["priced"]
    assert "tied to the asset's decision gate" in got[10]["why"]
    assert V._due_day(month) > day and V._due_day("2027") == "2027-12-31"


def test_legs_applied_on_one_event_do_not_price_the_next(tmp_path):
    """Stated legs are one event's answer. Once that event resolves and pos stands on a
    leg, the asset's next catalyst is not priced on the same pair: Summit's 2027
    non-squamous readout was, after the squamous one resolved on 2026-11-30."""
    path = _seed(tmp_path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                 " expected_date, title, status) VALUES (13, 1, 1, 'PDUFA',"
                 " date('now', '+200 days'), 'Casgevy decision', 'pending')")
    conn.commit(); conn.close()
    done = V.resolve_catalyst(path, "VRTX", 10, "met")
    assert done["route"] == "stated legs"
    got = _by_id(V.catalyst_stakes(path, "VRTX"))
    assert not got[13]["priced"] and got[13]["reason"] == "legs_spent"
    assert "catalyst 10, which resolved met" in got[13]["why"]
    with pytest.raises(ValueError, match="state new legs"):
        V.resolve_catalyst(path, "VRTX", 13, "met")


# --- derived legs ------------------------------------------------------------
BANNED = ("additionally", "highlight", "underscore", "pivotal", "showcase", "testament")
MYELOMA = ("D009101", "Multiple Myeloma")
FOLLICULAR = ("D008224", "Lymphoma, Follicular")


def _day(days):
    return (dt.date.today() + dt.timedelta(days=days)).isoformat()


def _house_style(text):
    assert "—" not in text and "–" not in text, text
    assert not any(word in text.lower() for word in BANNED), text


@pytest.fixture
def big(monkeypatch):
    """Every owner reads as big pharma, which is what puts an asset on the gate."""
    monkeypatch.setattr(PG, "big_pharma", lambda *a, **k: True)


def _pipeline(tmp_path, phase="Phase 3", extra=(), share=None, partner=None):
    """An antibody in Phase 3 for multiple myeloma at a big pharma owner, with a forecast
    the engine can build and no probability of its own, so its placement governs."""
    path = str(tmp_path / "gate.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, 'ABBV', 'AbbVie', 'USD')")
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (2, 'GMAB', 'Genmab', 'USD')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                 " VALUES (7, 1, 'etentamig', 0)")
    conn.execute("INSERT INTO indications (id, name, mesh_id) VALUES (3, ?, ?)", MYELOMA[::-1])
    conn.execute("INSERT INTO indications (id, name, mesh_id) VALUES (4, ?, ?)",
                 FOLLICULAR[::-1])
    conn.execute("INSERT INTO asset_indications (id, asset_id, indication_id, phase,"
                 " is_lead, region) VALUES (30, 7, 3, ?, 1, 'US')", (phase,))
    conn.execute("INSERT INTO asset_indications (id, asset_id, indication_id, phase,"
                 " is_lead, region) VALUES (31, 7, 4, 'Phase 2', 0, 'US')")
    rows = [{"key": k, "value": v, "source": "t"} for k, v in (
        ("net_price_per_patient", 0.3), ("cogs_per_patient", 0.05),
        ("sga_pct", 0.2), ("rd_pct", 0.1), ("tax_rate", 0.15), ("wacc", 0.09),
        ("forecast_start_year", 2028), ("forecast_years", 6), *extra)]
    rows.append({"key": "therapy_mode", "text_value": "one_time", "source": "t"})
    if share is not None:
        rows.append({"key": "economics_share", "value": share, "source": "t"})
    if partner:
        rows.append({"key": "partner_ticker", "text_value": partner, "source": "t"})
    for year, patients in ((2028, 400), (2029, 900), (2030, 1500)):
        rows.append({"key": "new_patients", "indication_id": 3, "year": year,
                     "value": patients, "source": "t"})
    A.save(conn, 7, rows)
    conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                 " value, period_end) VALUES (1, 'WeightedAverageDilutedShares', 'FY',"
                 " 2025, 1770000000, '2025-12-31')")
    conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year,"
                 " value, period_end) VALUES (2, 'WeightedAverageDilutedShares', 'FY',"
                 " 2025, 64000000, '2025-12-31')")
    conn.commit()
    return path, conn


def _trial(conn, nct, phase, completion, term, status="Recruiting", enrollment=500,
           asset_id=7):
    conn.execute(
        "INSERT INTO trials (nct_id, asset_id, sponsor_company_id, phase, overall_status,"
        " primary_completion_date, enrollment, title, conditions, mesh_terms)"
        " VALUES (?, ?, 1, ?, ?, ?, ?, 'A study', ?, ?)",
        (nct, asset_id, phase, status, completion, enrollment, json.dumps([term[1]]),
         json.dumps({"meshes": [{"id": term[0], "term": term[1]}], "ancestors": []})))


def _cat(conn, cid, kind, days, nct=None, asset_id=7, indication=None, title="An event",
         description=None):
    url = f"https://clinicaltrials.gov/study/{nct}" if nct else "https://sec.gov/x"
    conn.execute(
        "INSERT INTO catalysts (id, company_id, asset_id, asset_indication_id,"
        " catalyst_type, expected_date, title, description, is_curated, source_url,"
        " status) VALUES (?, 1, ?, ?, ?, ?, ?, ?, 0, ?, 'pending')",
        (cid, asset_id, indication, kind, _day(days), title, description or nct, url))


def _phase_3_book(tmp_path, **kw):
    path, conn = _pipeline(tmp_path, **kw)
    _trial(conn, "NCT00000001", "Phase 3", _day(200), MYELOMA)
    _trial(conn, "NCT00000002", "Phase 3", _day(100), FOLLICULAR)
    _trial(conn, "NCT00000003", "Phase 2", _day(60), MYELOMA, enrollment=200)
    _trial(conn, "NCT00000004", "Phase 3", _day(400), MYELOMA, enrollment=900)
    _cat(conn, 21, "data readout", 200, "NCT00000001")          # the gate
    _cat(conn, 22, "data readout", 100, "NCT00000002")          # another disease
    _cat(conn, 23, "data readout", 60, "NCT00000003")           # a Phase 2
    _cat(conn, 24, "data readout", 400, "NCT00000004")          # the same gate, later
    # A filing for the second indication: filed_for leaves the asset at its Phase 3
    # gate (a filing for the lead would put it at the FDA decision), and the date is not
    # the gate the model prices.
    _cat(conn, 25, "PDUFA", 300, indication=31)
    _cat(conn, 26, "AdCom", 250)                                # informs, never the gate
    _cat(conn, 27, "data readout", 150, description="no study named")
    _cat(conn, 28, "conference", 90, "NCT00000001")
    conn.commit()
    conn.close()
    return path


def _by_id(out):
    return {r["id"]: r for r in out["priced"] + out["unpriced"]}


def test_a_derived_gate_prices_its_one_catalyst_from_npv_and_the_success_leg(tmp_path, big):
    path = _phase_3_book(tmp_path)
    out = V.catalyst_stakes(path, "ABBV")
    built = V.asset_forecast(path, "ABBV", 7)["result"]
    legs = PG.legs_for_asset(db.get_connection(path), 7, big=True)
    assert [r["id"] for r in out["priced"]] == [21], "exactly one priced per asset and gate"
    row = out["priced"][0]
    assert row["legs_basis"] == "derived" and row["gate"] == "p3_to_nda"
    assert row["gate_label"] == "Phase 3 readout" and row["trial"] == "NCT00000001"
    assert row["gate_trial"] == "NCT00000001"
    assert row["pos_failure"] == 0.0 and row["pos_success"] == legs["pos_success"]
    assert row["pos_now"] == built["pos"]
    assert row["p_gate"] * row["pos_success"] == pytest.approx(row["pos_now"], abs=1e-12)
    assert row["swing"] == pytest.approx(built["npv"] * legs["pos_success"], rel=1e-12)
    assert row["rnpv_failure"] == 0.0 and row["share"] == 1.0
    assert row["share_swing"] == pytest.approx(row["swing"])
    assert row["per_share"] == pytest.approx(row["swing"] * 1e6 / 1.77e9)
    assert row["resolvable"] is True and row["resolve_note"] is None
    assert row["evidence"] == {"p_gate": "published", "success": "published",
                               "failure": "convention"}
    # the other Phase 3 still open holds the asset after a miss
    assert row["held"]["ncts"] == ["NCT00000004"]
    _house_style(row["basis"])


def test_every_other_catalyst_on_the_asset_says_why_it_is_not_priced(tmp_path, big):
    path = _phase_3_book(tmp_path)
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert {i: got[i]["reason"] for i in (22, 23, 24, 25, 26, 27, 28)} == {
        22: "other_indication", 23: "not_gate_phase", 24: "same_gate_later",
        25: "regulatory_not_gate", 26: "regulatory_not_gate", 27: "no_trial_link",
        28: "not_a_gate"}
    for i in (22, 23, 24, 25, 26, 27, 28):
        assert got[i]["priced"] is False
        assert got[i]["missing"] == ["pos_success", "pos_failure"]
        assert set(V.STAKE_REASONS) >= {got[i]["reason"]}
        _house_style(got[i]["why"])
    assert "Lymphoma, Follicular" in got[22]["why"]
    assert "phase 3 readout" in got[25]["why"]


def test_a_study_with_no_mesh_terms_is_not_said_to_be_in_another_disease(tmp_path, big):
    path = _phase_3_book(tmp_path)
    conn = db.get_connection(path)
    conn.execute("UPDATE trials SET mesh_terms = NULL WHERE nct_id = 'NCT00000002'")
    conn.commit(); conn.close()
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert got[22]["reason"] == "other_indication"
    assert got[22]["why"] == ("The study has no MeSH terms on file, so it cannot be "
                              "matched to an indication the forecast values and its "
                              "result does not decide the modelled value.")
    _house_style(got[22]["why"])


def test_a_gate_study_only_a_curated_addition_places_is_priced(tmp_path, big, monkeypatch):
    """MK-8527's Phase 3s are indexed only under Acquired Immunodeficiency Syndrome, which
    shares no word with the sponsor's conditions. data/asset_indication_additions.csv made
    the Pre-Exposure Prophylaxis pair the forecast values, and the readout has to be read
    in that indication too, or a seeded asset's gate is never priced."""
    import indication_mapping as IM
    path = _phase_3_book(tmp_path)
    conn = db.get_connection(path)
    aids = json.dumps({"meshes": [{"id": "D000163",
                                   "term": "Acquired Immunodeficiency Syndrome"}],
                       "ancestors": []})
    conn.execute("UPDATE trials SET conditions = ?, mesh_terms = ? WHERE nct_id ="
                 " 'NCT00000001'", (json.dumps(["Plasma cell dyscrasia"]), aids))
    conn.commit(); conn.close()
    assert _by_id(V.catalyst_stakes(path, "ABBV"))[21]["reason"] == "other_indication"
    additions = tmp_path / "additions.csv"
    additions.write_text("ticker,asset,mesh_id,term,nct_ids,basis\n"
                         f"ABBV,etentamig,{MYELOMA[0]},{MYELOMA[1]},NCT00000001,t\n")
    monkeypatch.setattr(IM, "ADDITIONS_CSV", additions)
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert got[21]["priced"] is True and got[21]["gate_trial"] == "NCT00000001"
    # A row naming a study of another asset asserts nothing.
    additions.write_text("ticker,asset,mesh_id,term,nct_ids,basis\n"
                         f"GMAB,etentamig,{MYELOMA[0]},{MYELOMA[1]},NCT00000001,t\n")
    assert _by_id(V.catalyst_stakes(path, "ABBV"))[21]["reason"] == "other_indication"


def test_a_phase_2_gate_prices_its_readout_and_does_not_resolve_by_hand(tmp_path, big):
    path, conn = _pipeline(tmp_path, phase="Phase 2")
    _trial(conn, "NCT00000005", "Phase 2", _day(120), MYELOMA, enrollment=200)
    _trial(conn, "NCT00000006", "Phase 3", _day(300), MYELOMA)
    _cat(conn, 31, "data readout", 120, "NCT00000005")
    _cat(conn, 32, "data readout", 300, "NCT00000006")
    conn.commit(); conn.close()
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert got[31]["priced"] and got[31]["gate"] == "p2_to_p3"
    assert got[31]["resolvable"] is False
    assert got[31]["resolve_note"] == ("A Phase 2 result moves the model when its Phase 3 "
                                       "starts or the programme is retired.")
    assert got[31]["held"] is None
    assert got[32]["reason"] == "phase_ahead_of_book"
    with pytest.raises(ValueError, match="Phase 2 result"):
        V.resolve_catalyst(path, "ABBV", 31, "met")


def test_at_the_fda_gate_the_filing_is_priced_and_a_readout_is_past_it(tmp_path, big):
    path, conn = _pipeline(tmp_path)
    _trial(conn, "NCT00000001", "Phase 3", _day(-200), MYELOMA, status="Completed")
    _trial(conn, "NCT00000007", "Phase 3", _day(90), MYELOMA)
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date) VALUES ('000-1', 1, 'etentamig', 3, 'positive', ?)",
                 (_day(-30),))
    _cat(conn, 41, "data readout", 90, "NCT00000007")
    _cat(conn, 42, "PDUFA", 200, indication=30, title="etentamig PDUFA, Multiple myeloma")
    _cat(conn, 43, "PDUFA", 250, indication=31, title="etentamig PDUFA, lymphoma")
    _cat(conn, 44, "PDUFA", 260, title="etentamig PDUFA")
    conn.commit(); conn.close()
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert got[42]["priced"] and got[42]["gate"] == "nda_to_approval"
    assert got[42]["pos_success"] == 1.0 and got[42]["resolvable"] is False
    assert got[42]["resolve_note"] == "An FDA decision resolves when openFDA lists the approval."
    assert got[41]["reason"] == "past_gate"
    assert got[43]["reason"] == "other_indication" and "Lymphoma" in got[43]["why"]
    assert got[44]["reason"] == "other_indication"
    with pytest.raises(ValueError, match="openFDA"):
        V.resolve_catalyst(path, "ABBV", 42, "met")


def test_a_stated_pos_at_its_success_leg_is_read_at_the_fda_decision(tmp_path, big):
    path, conn = _pipeline(tmp_path, extra=(("pos", 0.95),))
    _trial(conn, "NCT00000001", "Phase 3", _day(200), MYELOMA)
    _cat(conn, 51, "data readout", 200, "NCT00000001")
    conn.commit(); conn.close()
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert got[51]["reason"] == "past_gate" and "implies a filing" in got[51]["why"]


def test_nil_and_outside_the_gate_are_named(tmp_path, big):
    path, conn = _pipeline(tmp_path, extra=(("pos", 0.0),))
    _trial(conn, "NCT00000001", "Phase 3", _day(200), MYELOMA)
    _cat(conn, 61, "data readout", 200, "NCT00000001")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                 " VALUES (8, 1, 'oldmab', 1)")
    _cat(conn, 62, "data readout", 210, asset_id=8)
    conn.commit(); conn.close()
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert got[61]["reason"] == "nil"
    assert got[62]["reason"] == "no_gate"


def test_a_lone_stated_leg_is_named_and_the_derived_legs_price(tmp_path, big):
    path = _phase_3_book(tmp_path, extra=(("pos_success", 0.99),))
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert got[21]["legs_basis"] == "derived" and got[21]["pos_success"] != 0.99
    assert got[21]["ignored"].startswith("pos_success is on file without pos_failure")
    _house_style(got[21]["ignored"])


def test_the_partner_prices_the_derived_gate_at_its_share(tmp_path, big):
    path = _phase_3_book(tmp_path, share=0.7, partner="GMAB")
    mine = V.catalyst_stakes(path, "ABBV")["priced"][0]
    theirs = V.catalyst_stakes(path, "GMAB")["priced"][0]
    assert mine["id"] == theirs["id"] == 21
    assert mine["share"] == 0.7 and theirs["share"] == pytest.approx(0.3)
    assert theirs["per_share"] == pytest.approx(mine["swing"] * 0.3 * 1e6 / 64e6)


def test_the_stated_route_is_linear_and_matches_the_two_whatif_runs(tmp_path):
    path = _seed(tmp_path)
    row = V.catalyst_stakes(path, "VRTX")["priced"][0]
    up = V.whatif(path, "VRTX", 1, pos=0.95)["varied"]["rnpv"]
    down = V.whatif(path, "VRTX", 1, pos=0.40)["varied"]["rnpv"]
    assert row["legs_basis"] == "stated" and row["resolvable"] is True
    assert row["swing"] == pytest.approx(up - down, rel=1e-6)
    assert row["rnpv_success"] == pytest.approx(up, rel=1e-6)


# --- resolving a derived gate ------------------------------------------------

def _rows(path, sql, *args):
    conn = db.get_connection(path)
    try:
        return [dict(r) for r in conn.execute(sql, args)]
    finally:
        conn.close()


def test_a_met_derived_gate_lands_on_its_success_leg_and_writes_no_assumption(tmp_path, big):
    path = _phase_3_book(tmp_path)
    priced = V.catalyst_stakes(path, "ABBV")["priced"][0]
    rows_before = _rows(path, "SELECT * FROM assumptions ORDER BY id")
    out = V.resolve_catalyst(path, "ABBV", 21, "met")
    after = V.asset_forecast(path, "ABBV", 7)["result"]
    assert out["route"] == "gate evidence" and out["stated_pos_governs"] is False
    assert out["pos_applied"] == pytest.approx(priced["pos_success"], abs=1e-4)
    assert after["pos"] == priced["pos_success"] and out["stage"] == "positive"
    assert out["leg"] == priced["pos_success"] and out["held"] is None
    assert _rows(path, "SELECT * FROM assumptions ORDER BY id") == rows_before
    cat = _rows(path, "SELECT status, description FROM catalysts WHERE id = 21")[0]
    assert cat["status"] == "met"
    assert cat["description"].endswith(" | resolved met, recorded as gate evidence")
    snaps = [json.loads(r["payload"]) for r in _rows(
        path, "SELECT payload FROM snapshots WHERE source = 'forecast'"
        " AND entity_key = '7' ORDER BY id")]
    assert [s["pos"] for s in snaps[-2:]] == [priced["pos_now"], priced["pos_success"]]
    assert 21 not in {r["id"] for r in C.list_catalysts(path, 730, "ABBV")}
    # the gate has moved: a readout is now past it
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert got[24]["reason"] == "past_gate"


def test_a_missed_derived_gate_is_held_while_another_phase_3_is_open(tmp_path, big):
    path = _phase_3_book(tmp_path)
    priced = V.catalyst_stakes(path, "ABBV")["priced"][0]
    out = V.resolve_catalyst(path, "ABBV", 21, "missed")
    assert out["stage"] == "mixed"
    assert out["pos_applied"] == priced["held"]["pos"] == out["held"]["pos"]
    assert out["leg"] == 0.0


def test_a_missed_derived_gate_with_nothing_else_open_is_nil(tmp_path, big):
    path, conn = _pipeline(tmp_path)
    _trial(conn, "NCT00000001", "Phase 3", _day(200), MYELOMA)
    _cat(conn, 21, "data readout", 200, "NCT00000001")
    conn.commit(); conn.close()
    out = V.resolve_catalyst(path, "ABBV", 21, "missed")
    assert out["pos_applied"] == 0.0 and out["stage"] == "negative"


def test_resolve_refuses_what_the_stakes_do_not_price(tmp_path, big):
    path = _phase_3_book(tmp_path)
    for cid in (22, 24, 25, 26):
        with pytest.raises(ValueError):
            V.resolve_catalyst(path, "ABBV", cid, "met")
    assert _rows(path, "SELECT COUNT(*) AS n FROM catalysts WHERE status != 'pending'"
                 )[0]["n"] == 0


def test_a_stated_pos_still_governs_after_a_derived_resolve(tmp_path, big):
    path, conn = _pipeline(tmp_path, extra=(("pos", 0.3),))
    _trial(conn, "NCT00000001", "Phase 3", _day(200), MYELOMA)
    _cat(conn, 21, "data readout", 200, "NCT00000001")
    conn.commit(); conn.close()
    out = V.resolve_catalyst(path, "ABBV", 21, "met")
    assert out["stated_pos_governs"] is True
    assert out["pos_applied"] == 0.3 == out["pos_before"]
    assert out["stage"] == "positive"


def test_a_readout_belongs_to_the_asset_its_study_is_mapped_to(tmp_path, big):
    """A derived readout written before its study was mapped carries no asset id, and one
    written before a remap carries the old one. The study's mapping is the authority, for
    the price and for the evidence a resolve records."""
    path, conn = _pipeline(tmp_path)
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                 " VALUES (8, 1, 'oldmab', 1)")
    _trial(conn, "NCT00000001", "Phase 3", _day(200), MYELOMA)
    _trial(conn, "NCT00000004", "Phase 3", _day(400), MYELOMA)
    _cat(conn, 21, "data readout", 200, "NCT00000001", asset_id=None)
    _cat(conn, 24, "data readout", 400, "NCT00000004", asset_id=8)
    conn.commit(); conn.close()
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert got[21]["priced"] and got[21]["asset_id"] == 7
    assert got[24]["asset_id"] == 7 and got[24]["reason"] == "same_gate_later"
    out = V.resolve_catalyst(path, "ABBV", 21, "met")
    assert out["stage"] == "positive"


def test_a_priced_readout_other_than_the_gate_study_says_why(tmp_path, big):
    """The gate study passed its completion date with no readout on file, so its catalyst
    is gone from the calendar; the next readout at the gate is priced and says so."""
    path, conn = _pipeline(tmp_path)
    _trial(conn, "NCT00000001", "Phase 3", _day(-20), MYELOMA, enrollment=900,
           status="Active not recruiting")
    _trial(conn, "NCT00000004", "Phase 3", _day(400), MYELOMA)
    _cat(conn, 24, "data readout", 400, "NCT00000004")
    conn.commit(); conn.close()
    row = V.catalyst_stakes(path, "ABBV")["priced"][0]
    assert row["trial"] == "NCT00000004" and row["gate_trial"] == "NCT00000001"
    assert row["gate_note"].startswith("The gate study NCT00000001 passed its completion")
    assert row["held"] is None, "a miss on the last open study leaves nothing to hold"
    _house_style(row["gate_note"])


def test_derived_outcomes_are_not_recorded_while_the_switch_is_off(tmp_path, big, monkeypatch):
    monkeypatch.setattr(V, "DERIVED_RESOLVE", False)
    path = _phase_3_book(tmp_path)
    row = V.catalyst_stakes(path, "ABBV")["priced"][0]
    assert row["legs_basis"] == "derived" and row["gate"] == "p3_to_nda"
    assert row["resolvable"] is False and row["resolve_note"] == V.DERIVED_RESOLVE_NOTE
    with pytest.raises(ValueError, match="switched off"):
        V.resolve_catalyst(path, "ABBV", row["id"], "met")


# --- a readout in an indication the label already covers --------------------
def _approved_db(tmp_path, label_text, indication="Crohn Disease", phase="Phase 3", study=None):
    """A marketed product with one indication, a label, and a readout on it."""
    path = str(tmp_path / "approved.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'LLY', 'Lilly')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Omvoh', 1)")
    conn.execute("INSERT INTO indications (id, name) VALUES (1, ?)", (indication,))
    conn.execute("INSERT INTO asset_indications (id, asset_id, indication_id, phase,"
                 " region) VALUES (5, 1, 1, ?, 'US')", (phase,))
    if label_text is not None:
        conn.execute("INSERT INTO labels (asset_id, setid, effective_time,"
                     " indications_text) VALUES (1, 'x', 'Aug 11, 2026', ?)", (label_text,))
    if study is not None:
        conn.execute("INSERT INTO trials (nct_id, sponsor_company_id, asset_id, title,"
                     " phase, overall_status, primary_completion_date)"
                     " VALUES ('NCT00000001', 1, 1, ?, 'Phase 3', 'Recruiting',"
                     "         date('now', '+90 days'))", (study,))
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, asset_indication_id,"
                 " catalyst_type, expected_date, title, description, status) VALUES"
                 " (10, 1, 1, 5, 'data readout', date('now', '+90 days'),"
                 " 'Phase 3, Omvoh', ?, 'pending')",
                 ("NCT00000001" if study is not None else None,))
    conn.commit(); conn.close()
    return path


_OMVOH_LABEL = ("OMVOH is indicated for the treatment of: moderately to severely active "
                "ulcerative colitis in adults. moderately to severely active Crohn's "
                "disease in adults.")


def test_a_readout_in_an_approved_indication_is_not_a_gate(tmp_path):
    """Omvoh's Crohn's readout stood as a pending expansion while the label had carried
    "moderately to severely active Crohn's disease in adults" since January 2025.
    Pricing it would have bought an approval that is already in the revenue."""
    out = V.catalyst_stakes(_approved_db(tmp_path, _OMVOH_LABEL), "LLY")
    assert out["priced"] == []
    assert [r["reason"] for r in out["unpriced"]] == ["already_approved"]


def test_the_phase_cannot_answer_this(tmp_path):
    """The pair is Phase 3 and approved at the same time, which is why the phase missed
    it: trials carry on after an approval, so the phase never comes down."""
    path = _approved_db(tmp_path, _OMVOH_LABEL)
    conn = db.get_connection(path)
    assert conn.execute("SELECT phase FROM asset_indications").fetchone()[0] == "Phase 3"
    assert AI.for_asset(conn, 1) == {5}
    conn.close()


def test_a_paediatric_indication_is_not_covered_by_an_adults_only_label(tmp_path):
    """The distinction the paediatric readouts turn on, and it needs no extra rule:
    "Pediatric Crohn's disease" carries a token the adults-only label does not."""
    path = _approved_db(tmp_path, _OMVOH_LABEL, indication="Pediatric Crohn's disease")
    conn = db.get_connection(path)
    assert AI.for_asset(conn, 1) == set()
    conn.close()
    assert [r["reason"] for r in V.catalyst_stakes(path, "LLY")["unpriced"]] \
        != ["already_approved"]


def test_phase_4_alone_says_approved(tmp_path):
    """A Phase 4 study is a post-marketing study, which is what the phase means."""
    path = _approved_db(tmp_path, None, indication="Eczema", phase="Phase 4")
    conn = db.get_connection(path)
    assert AI.for_asset(conn, 1) == {5}
    conn.close()


def test_no_label_leaves_the_gate_where_it_was(tmp_path):
    """500 of the 1,525 marketed assets carry no indications text. Absent a label the
    check says nothing rather than guessing, so the reading is the one it was before."""
    path = _approved_db(tmp_path, None)
    conn = db.get_connection(path)
    assert AI.for_asset(conn, 1) == set()
    conn.close()


def test_the_newest_label_is_chosen_by_date_not_by_string(tmp_path):
    """effective_time is text in the file's own format, so ORDER BY sorts August above
    October. The label that matters is the newest one, because an indication approved
    since would otherwise read as unapproved."""
    path = _approved_db(tmp_path, "OMVOH is indicated for ulcerative colitis in adults.")
    conn = db.get_connection(path)
    conn.execute("INSERT INTO labels (asset_id, setid, effective_time, indications_text)"
                 " VALUES (1, 'y', 'Oct 22, 2026', ?)", (_OMVOH_LABEL,))
    conn.commit()
    # Alphabetically "Aug" wins; by date "Oct 22, 2026" does, and only it covers Crohn's.
    assert AI.for_asset(conn, 1) == {5}
    conn.close()


_SAPHNELO_LABEL = (
    "SAPHNELO is indicated for the treatment of adult patients with moderate to severe "
    "systemic lupus erythematosus, who are receiving standard therapy. Limitations of "
    "Use The efficacy of SAPHNELO has not been evaluated in patients with severe active "
    "lupus nephritis. Use of SAPHNELO is not recommended in these situations.")

_METASTATIC_LABEL = ("ETCAMAH is indicated for the treatment of adult patients with "
                     "HR-positive, HER2-negative locally advanced or metastatic Crohn's "
                     "disease after endocrine therapy.")


def test_a_sentence_that_denies_coverage_does_not_approve_an_indication(tmp_path):
    """Saphnelo's label says the drug "has not been evaluated in patients with severe
    active lupus nephritis", and reading the whole text found "lupus" and "nephritis"
    in that denial and dismissed a live Phase 3 expansion as deciding nothing."""
    path = _approved_db(tmp_path, _SAPHNELO_LABEL, indication="Lupus Nephritis")
    conn = db.get_connection(path)
    assert AI.for_asset(conn, 1) == set()
    conn.close()
    assert [r["reason"] for r in V.catalyst_stakes(path, "LLY")["unpriced"]] \
        != ["already_approved"]


def test_the_rest_of_the_label_still_approves_what_it_covers(tmp_path):
    """Dropping the denial must not drop the indications beside it: the same label
    approves systemic lupus erythematosus in the sentence before."""
    path = _approved_db(tmp_path, _SAPHNELO_LABEL,
                        indication="Lupus Erythematosus, Systemic")
    conn = db.get_connection(path)
    assert AI.for_asset(conn, 1) == {5}
    conn.close()


def test_an_indication_sentence_that_merely_says_not_is_kept():
    """A real indication reads "who have not received prior therapy". Only the specific
    denials are dropped, or the rule would un-approve half the book."""
    kept = ("DRUG is indicated for adult patients who have not received prior systemic "
            "therapy for metastatic disease.")
    assert AI.covered_text(kept) == kept


def test_a_study_in_a_setting_the_label_does_not_state_is_an_expansion(tmp_path):
    """Etcamah is approved in locally advanced or metastatic disease and reads out in
    early disease after adjuvant therapy. The disease name is the same in both, so the
    name alone dismissed the expansion; the setting is what separates them."""
    path = _approved_db(
        tmp_path, _METASTATIC_LABEL,
        study="A Study of Camizestrant in Early Crohn's Disease After at Least 2 Years "
              "of Standard Adjuvant Therapy")
    conn = db.get_connection(path)
    assert AI.for_asset(conn, 1) == {5}                     # the disease is covered
    assert AI.setting_gap(conn, 1, "NCT00000001") == "adjuvant"
    conn.close()
    out = V.catalyst_stakes(path, "LLY")
    row = out["unpriced"][0]
    assert row["reason"] == "needs_layer"
    assert "not the adjuvant setting" in row["why"]
    assert row["missing"]                                   # it names what it lacks


def test_a_post_marketing_study_in_an_approved_use_stays_dismissed(tmp_path):
    """Breztri in COPD and Airsupra against its own component name no setting at all,
    and they are what the rule must keep refusing."""
    path = _approved_db(tmp_path, _METASTATIC_LABEL,
                        study="A Study Evaluating the Efficacy of Budesonide and "
                              "Formoterol in Crohn's Disease")
    conn = db.get_connection(path)
    assert AI.setting_gap(conn, 1, "NCT00000001") is None
    conn.close()
    assert [r["reason"] for r in V.catalyst_stakes(path, "LLY")["unpriced"]] \
        == ["already_approved"]


def test_the_setting_vocabulary_reads_a_stage_but_not_a_later_one():
    """"Stage IA2-IA3" is early disease and "Stage IV" is not, and a prefix match on the
    numeral would call both of them early."""
    assert AI.settings_in("EGFRm Stage IA2-IA3 NSCLC Following Complete Resection") == \
        {"early stage"}
    assert AI.settings_in("Participants With Stage IV Metastatic Disease") == set()
    assert AI.settings_in("First-line Osimertinib") == {"first line"}
    assert AI.settings_in("A Neoadjuvant Study") == {"neoadjuvant"}
    assert "adjuvant" not in AI.settings_in("A Neoadjuvant Study")


def test_early_and_adjuvant_mean_different_things_in_different_diseases():
    """Three false gaps the first vocabulary opened. "Early breast cancer" is a stage;
    "early symptomatic Alzheimer's disease" is where Kisunla's label already starts, and
    "early in hospital initiation" is a timing. And the Matrix-M adjuvant in a flu
    vaccine is not adjuvant therapy. Preclinical disease, which no label reaches, was
    missing from the other side."""
    assert AI.settings_in("Early Breast Cancer after adjuvant endocrine therapy") == \
        {"early stage", "adjuvant"}
    assert AI.settings_in("Participants With Early Symptomatic Alzheimer's Disease") == set()
    assert AI.settings_in("Early in Hospital Initiation of Inclisiran") == set()
    assert AI.settings_in("Influenza Vaccine With Matrix-M Adjuvant in Adults") == set()
    assert AI.settings_in("Donanemab in Preclinical Alzheimer Disease") == {"preclinical"}


def test_a_study_in_the_business_already_sold_to_says_so(tmp_path):
    """Lipfendra's India study and Fayuvi's follow-up of its own treated children are in
    the pool the product already sells to. The layer refuses them on the research rather
    than for want of a seed, and the row used to read "outside the gate model", which is
    plainly untrue of a marketed product."""
    path = _approved_db(tmp_path, _METASTATIC_LABEL, indication="Pediatric Crohn's disease",
                        study="A Study of Mirikizumab in Children")
    conn = db.get_connection(path)
    pair = conn.execute("SELECT asset_id, indication_id FROM asset_indications").fetchone()
    for key, value in (("base_pool_overlap_pct", 1.0), ("therapy_mode", None)):
        conn.execute("INSERT INTO assumptions (asset_id, indication_id, region, scenario,"
                     " key, value, text_value, source) VALUES (?, ?, 'US', 'base', ?, ?, ?, 'test')",
                     (pair["asset_id"], None if key == "therapy_mode" else pair["indication_id"],
                      key, value, "chronic" if key == "therapy_mode" else None))
    conn.commit()
    conn.close()
    rows = V.catalyst_stakes(path, "LLY")["unpriced"]
    assert [r["reason"] for r in rows] == ["in_the_base"]
    assert "already being sold to" in rows[0]["why"]
    # And it names the route, because a result inside the business still moves share.
    # The route is a named scenario restating what a win changes (catalyst_scenarios),
    # and the row says so and says none is on file rather than reading as worth nothing.
    assert "named scenario" in rows[0]["why"]
    assert "none is on file" in rows[0]["why"]
    assert rows[0]["missing"] == []


def test_one_studys_expansion_does_not_drag_its_on_label_siblings(tmp_path):
    """Trodelvy reads out three times in triple-negative breast cancer: two in first-line
    metastatic disease, which the label states in as many words, and one in residual
    disease after surgery, which it does not. Opening the pair on the adjuvant study put
    all three in the seed queue. The gap belongs to the study, not to the indication."""
    path = str(tmp_path / "c.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'LLY', 'Lilly')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Trodelvy', 1)")
    conn.execute("INSERT INTO indications (id, name) VALUES (1, 'Breast Neoplasms')")
    conn.execute("INSERT INTO asset_indications (id, asset_id, indication_id, phase, region)"
                 " VALUES (5, 1, 1, 'Phase 3', 'US')")
    conn.execute("INSERT INTO labels (asset_id, setid, effective_time, indications_text)"
                 " VALUES (1, 'x', 'Aug 11, 2026', ?)",
                 ("TRODELVY is indicated for the first line treatment of adult patients "
                  "with unresectable locally advanced or metastatic breast cancer.",))
    for nct, title in (("NCT00000001", "Previously untreated locally advanced or metastatic "
                                       "breast cancer"),
                       ("NCT00000002", "Residual invasive disease after surgery and "
                                       "neoadjuvant therapy")):
        conn.execute("INSERT INTO trials (nct_id, sponsor_company_id, asset_id, title, phase,"
                     " overall_status, primary_completion_date) VALUES (?, 1, 1, ?, 'Phase 3',"
                     " 'Recruiting', date('now', '+90 days'))", (nct, title))
    for cid, nct in ((10, "NCT00000001"), (11, "NCT00000002")):
        conn.execute("INSERT INTO catalysts (id, company_id, asset_id, asset_indication_id,"
                     " catalyst_type, expected_date, title, description, status) VALUES"
                     " (?, 1, 1, 5, 'data readout', date('now', '+90 days'),"
                     " 'Phase 3, Trodelvy', ?, 'pending')", (cid, nct))
    conn.commit()
    conn.close()
    by = {r["description"]: r["reason"] for r in V.catalyst_stakes(path, "LLY")["unpriced"]}
    assert by["NCT00000001"] == "already_approved"      # first line, as the label says
    assert by["NCT00000002"] == "needs_layer"           # adjuvant, which it does not


def test_a_catalyst_tied_to_no_indication_says_which_way_it_failed(tmp_path):
    """Two ways a readout with a study of its own ends up with no indication, both
    reading as "marketed or outside the gate model" before: a basket study across
    several of the asset's diseases, and a study whose conditions name none the book
    holds. Neither is an asset outside the model. A catalyst with no study at all keeps
    the older reason, which already names the asset."""
    path = str(tmp_path / "c.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'LLY', 'Lilly')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Lynparza', 1)")
    for iid, name, mesh in ((1, "Ovarian Neoplasms", "D010051"),
                            (2, "Breast Neoplasms", "D001943")):
        conn.execute("INSERT INTO indications (id, name, mesh_id) VALUES (?, ?, ?)",
                     (iid, name, mesh))
        conn.execute("INSERT INTO asset_indications (asset_id, indication_id, phase, region)"
                     " VALUES (1, ?, 'Phase 3', 'US')", (iid,))
    conn.execute("INSERT INTO trials (nct_id, sponsor_company_id, asset_id, title, phase,"
                 " overall_status, primary_completion_date, conditions, mesh_terms) VALUES"
                 " ('NCT00000001', 1, 1, 'A basket study', 'Phase 3', 'Recruiting',"
                 "  date('now', '+90 days'), ?, ?)",
                 ('["Ovarian Cancer", "Breast Cancer"]',
                  '{"meshes": [{"id": "D010051", "term": "Ovarian Neoplasms"},'
                  ' {"id": "D001943", "term": "Breast Neoplasms"}], "ancestors": []}'))
    conn.execute("INSERT INTO trials (nct_id, sponsor_company_id, asset_id, title, phase,"
                 " overall_status, primary_completion_date, conditions) VALUES"
                 " ('NCT00000002', 1, 1, 'A study in something else', 'Phase 3',"
                 "  'Recruiting', date('now', '+90 days'), ?)", ('["Cancer"]',))
    for cid, nct in ((10, "NCT00000001"), (11, "NCT00000002")):
        conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                     " expected_date, title, description, source_url, status) VALUES"
                     " (?, 1, 1, 'data readout', date('now', '+90 days'),"
                     "  'Phase 3, Lynparza', ?, ?, 'pending')",
                     (cid, nct, f"https://clinicaltrials.gov/study/{nct}" if nct else None))
    conn.commit()
    conn.close()
    by = {r["id"]: r for r in V.catalyst_stakes(path, "LLY")["unpriced"]}
    assert {r["reason"] for r in by.values()} == {"no_indication_link"}
    assert "spans 2 of the asset's indications" in by[10]["why"]
    assert "name no disease the book holds" in by[11]["why"]


# --- a programme the research has already closed ----------------------------

def _stopped_book(tmp_path, pos_value, *, label_covers=False,
                  trial_title="First-line combinations in advanced NSCLC"):
    """A marketed product with one unapproved indication and a readout left in it."""
    path = str(tmp_path / "s.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'GILD', 'Gilead')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Trodelvy', 1)")
    conn.execute("INSERT INTO indications (id, name)"
                 " VALUES (1, 'Carcinoma, Non-Small-Cell Lung')")
    conn.execute("INSERT INTO asset_indications (id, asset_id, indication_id, phase, region)"
                 " VALUES (7, 1, 1, 'Phase 2', 'US')")
    text = ("TRODELVY is indicated for adult patients with metastatic non-small cell lung "
            "carcinoma." if label_covers else
            "TRODELVY is indicated for adult patients with metastatic breast cancer.")
    conn.execute("INSERT INTO labels (asset_id, setid, effective_time, indications_text)"
                 " VALUES (1, 'x', 'Jun 29, 2026', ?)", (text,))
    conn.execute("INSERT INTO trials (nct_id, sponsor_company_id, asset_id, title, phase,"
                 " overall_status, enrollment) VALUES ('NCT05186974', 1, 1, ?,"
                 " 'Phase 2', 'Active not recruiting', 193)", (trial_title,))
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, asset_indication_id,"
                 " catalyst_type, expected_date, title, description, source_url, status)"
                 " VALUES (20, 1, 1, 7, 'data readout', date('now', '+120 days'),"
                 "  'Phase 2, Trodelvy', 'NCT05186974',"
                 "  'https://clinicaltrials.gov/study/NCT05186974', 'pending')")
    if pos_value is not None:
        conn.execute("INSERT INTO assumptions (asset_id, indication_id, region, scenario,"
                     " key, value, source) VALUES (1, 1, 'US', 'base', 'pos', ?, ?)",
                     (pos_value, "the programme has failed. EVOKE-01 did not meet its "
                                 "overall survival endpoint and Gilead impaired the "
                                 "NSCLC in-process R&D asset in full"))
    conn.commit()
    conn.close()
    return path


def test_a_readout_in_a_written_off_indication_is_not_a_missing_pool(tmp_path):
    """The research answered this one already, and the answer was nil. Reading it as
    needs_layer asks for a pool to be built on a programme its owner has written off."""
    path = _stopped_book(tmp_path, 0.0)
    rows = V.catalyst_stakes(path, "GILD")["unpriced"]
    assert [r["reason"] for r in rows] == ["programme_stopped"]
    assert "written this indication to nil" in rows[0]["why"]
    # The analyst's own source travels with it, so the reader sees why rather than that.
    assert "EVOKE-01" in rows[0]["why"]
    # Closed as a sentence: the filed sources are notes and none of them ends in one,
    # which the book's own contract on every unpriced reason requires.
    assert rows[0]["why"].endswith(".")
    assert rows[0]["missing"] == []


def test_an_indication_with_a_live_probability_still_asks_for_its_pool(tmp_path):
    """The reason is the analyst's nil, not the absence of a forecast."""
    path = _stopped_book(tmp_path, 0.439)
    rows = V.catalyst_stakes(path, "GILD")["unpriced"]
    assert [r["reason"] for r in rows] == ["needs_layer"]


def test_an_indication_with_no_pos_row_is_untouched(tmp_path):
    path = _stopped_book(tmp_path, None)
    rows = V.catalyst_stakes(path, "GILD")["unpriced"]
    assert [r["reason"] for r in rows] == ["needs_layer"]


def test_a_label_that_covers_the_study_still_outranks_the_nil(tmp_path):
    """Precedence, stated rather than assumed. Where the label covers the disease in the
    setting the study is in, the revenue already carries the readout and that is the
    older rule, decided before this one. The nil speaks to an approval that is no longer
    the question, so it does not displace it. The fixture's study has to be neutral about
    its setting for the label test to reach that conclusion, which is why its title names
    no line of therapy."""
    path = _stopped_book(tmp_path, 0.0, label_covers=True,
                         trial_title="Sacituzumab govitecan in metastatic non-small cell "
                                     "lung carcinoma")
    rows = V.catalyst_stakes(path, "GILD")["unpriced"]
    assert [r["reason"] for r in rows] == ["already_approved"]


# --- one randomised population covering several of the asset's diseases -------------

def _spanning_book(tmp_path, conditions, *, seed_both=True, phases=("Phase 3", "Phase 3")):
    """Saphnelo's shape: a marketed product, two unapproved diseases each with a pool,
    and one readout the registry files under both."""
    path = str(tmp_path / "sp.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AZN', 'AstraZeneca')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Saphnelo', 1)")
    for ind_id, name, mesh in ((1, "Dermatomyositis", "D003882"),
                               (2, "Polymyositis", "D017285")):
        conn.execute("INSERT INTO indications (id, name, mesh_id) VALUES (?, ?, ?)",
                     (ind_id, name, mesh))
    for pair_id, ind_id, phase in ((10, 1, phases[0]), (11, 2, phases[1])):
        conn.execute("INSERT INTO asset_indications (id, asset_id, indication_id, phase,"
                     " region) VALUES (?, 1, ?, ?, 'US')", (pair_id, ind_id, phase))
    conn.execute("INSERT INTO labels (asset_id, setid, effective_time, indications_text)"
                 " VALUES (1, 'x', 'Oct 5, 2026', ?)",
                 ("SAPHNELO is indicated for adult patients with moderate to severe "
                  "systemic lupus erythematosus.",))
    browse = json.dumps({"meshes": [{"id": "D003882", "term": "Dermatomyositis"},
                                    {"id": "D017285", "term": "Polymyositis"}]})
    conn.execute("INSERT INTO trials (nct_id, asset_id, sponsor_company_id, title, phase,"
                 " overall_status, enrollment, conditions, mesh_terms, first_posted)"
                 " VALUES ('NCT06455449', 1, 1, 'Anifrolumab in idiopathic inflammatory"
                 "  myopathies', 'Phase 3', 'Recruiting', 240, ?, ?, '2024-06-01')",
                 (json.dumps(conditions), browse))
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                 " expected_date, title, description, source_url, status)"
                 " VALUES (30, 1, 1, 'data readout', date('now', '+200 days'),"
                 "  'Phase 3, Saphnelo', 'NCT06455449',"
                 "  'https://clinicaltrials.gov/study/NCT06455449', 'pending')")
    base = {"therapy_mode": "marketed", "base_revenue": 686.0, "forecast_start_year": 2026,
            "forecast_years": 12, "revenue_growth_pct": 0.1, "terminal_growth_pct": 0.0,
            "growth_fade_years": 5, "cogs_pct": 0.18, "sga_pct": 0.35, "rd_pct": 0.24,
            "tax_rate": 0.14, "risk_free": 0.05, "erp": 0.0414, "beta": 0.56,
            "cost_of_debt": 0.056, "debt_weight": 0.055, "pos": 1.0,
            "list_price_per_patient": 0.072, "gross_to_net_pct": 0.057,
            "discontinuation_pct": 0.15}
    for key, value in base.items():
        conn.execute("INSERT INTO assumptions (asset_id, indication_id, region, scenario,"
                     " key, value, text_value, source)"
                     " VALUES (1, NULL, 'US', 'base', ?, ?, ?, 'test')",
                     (key, None if key == "therapy_mode" else value,
                      "marketed" if key == "therapy_mode" else None))
    pool = {"base_pool_overlap_pct": 0.0, "prevalence": 24010, "incidence": 3975,
            "eligible_pct": 1.0, "penetration_peak_pct": 0.05,
            "ramp_midpoint_year": 2.15, "ramp_steepness": 1.005, "pos": 0.6}
    for ind_id in (1, 2) if seed_both else (1,):
        for key, value in pool.items():
            conn.execute("INSERT INTO assumptions (asset_id, indication_id, region,"
                         " scenario, key, value, source)"
                         " VALUES (1, ?, 'US', 'base', ?, ?, 'test')",
                         (ind_id, key, value))
    conn.commit(); conn.close()
    return path


def test_one_population_covering_two_diseases_is_priced_as_their_sum(tmp_path):
    """The registry files this study's diseases as one condition string, which is how a
    trial says it enrols one population. Both layers build, so the readout is worth both
    and the row says so."""
    path = _spanning_book(tmp_path, ["Polymyositis, Dermatomyositis"])
    priced = V.catalyst_stakes(path, "AZN")["priced"]
    assert [r["id"] for r in priced] == [30]
    assert priced[0]["legs_basis"] == "indication layer"
    assert "2 unapproved indications" in priced[0]["basis"]
    assert "one randomised population" in priced[0]["basis"]
    # The sum is the sum: both legs carry the same pool in this fixture, so the row's
    # peak is exactly twice what one layer builds on its own.
    import indication_layer
    conn = db.get_connection(path)
    one = indication_layer.build(conn, 1, 1)
    conn.close()
    assert priced[0]["layer_peak_revenue"] == pytest.approx(one["peak_revenue"] * 2,
                                                            rel=1e-9)
    assert priced[0]["swing"] > one["npv"]


def test_a_basket_listing_its_diseases_separately_is_not_summed(tmp_path):
    """The guard. A basket or master protocol names its conditions one by one, and its
    cohorts succeed or fail apart, so there is no single result to value."""
    path = _spanning_book(tmp_path, ["Dermatomyositis", "Polymyositis"])
    got = V.catalyst_stakes(path, "AZN")
    assert got["priced"] == []
    assert [r["reason"] for r in got["unpriced"]] == ["no_indication_link"]
    assert "spans 2 of the asset's indications" in got["unpriced"][0]["why"]


def test_every_leg_has_to_build_before_any_of_them_is_priced(tmp_path):
    """Half a sum is not an answer: with one pool missing the row stays in the queue."""
    path = _spanning_book(tmp_path, ["Polymyositis, Dermatomyositis"], seed_both=False)
    got = V.catalyst_stakes(path, "AZN")
    assert got["priced"] == []
    assert [r["reason"] for r in got["unpriced"]] == ["no_indication_link"]


def test_legs_at_different_gates_are_not_one_event(tmp_path):
    """Two diseases of one asset at different phases are not decided by one readout."""
    path = _spanning_book(tmp_path, ["Polymyositis, Dermatomyositis"],
                          phases=("Phase 3", "Phase 2"))
    got = V.catalyst_stakes(path, "AZN")
    assert got["priced"] == []
    assert [r["reason"] for r in got["unpriced"]] == ["no_indication_link"]


def test_a_carcinoma_label_covers_the_neoplasm_it_is(tmp_path):
    """RASONQUE is indicated in "metastatic pancreatic adenocarcinoma" and its business is
    filed under Pancreatic Neoplasms. The vocabulary read "cancer" as a neoplasm but not
    "adenocarcinoma", so its own approved business read as a layer, every indication
    became a layer, and its lung and first-line layers went into the value unrisked."""
    label = ("RASONQUE is indicated for the treatment of adult patients with metastatic "
             "pancreatic adenocarcinoma who have received at least one prior systemic "
             "therapy.")
    path = _approved_db(tmp_path, label, indication="Pancreatic Neoplasms")
    conn = db.get_connection(path)
    assert AI.for_asset(conn, 1) == {5}
    conn.close()
    # The word alone does not approve another organ.
    (tmp_path / "lung").mkdir()
    path = _approved_db(tmp_path / "lung", label, indication="Lung Neoplasms")
    conn = db.get_connection(path)
    assert AI.for_asset(conn, 1) == set()
    conn.close()


# --- a layer on an asset not yet approved ------------------------------------------

def _lead_layer_book(tmp_path):
    """An asset filed in its lead (stated legs on the decision) with a second, larger
    indication marked as a layer on it: relutrigine's EMERALD on its SCN2A filing."""
    extra = (("pos", 0.8), ("pos_success", 1.0), ("pos_failure", 0.0))
    path, conn = _pipeline(tmp_path, extra=extra)
    conn.execute("UPDATE asset_indications SET phase = 'Phase 3' WHERE id = 31")
    layer = [{"key": k, "indication_id": 4, "value": v, "source": "t"} for k, v in (
        ("prevalence", 20000.0), ("incidence", 0.0), ("eligible_pct", 0.2),
        ("penetration_peak_pct", 0.3), ("ramp_midpoint_year", 1.0),
        ("ramp_steepness", 2.0), ("base_pool_overlap_pct", 0.1),
        ("pos_given_lead", 0.5))]
    A.save(conn, 7, layer)
    _cat(conn, 40, "PDUFA", 20, title="The lead's decision")
    _cat(conn, 41, "data readout", 25, "NCT00000041", indication=31)
    _cat(conn, 42, "data readout", 300, "NCT00000042", indication=31)
    conn.commit()
    conn.close()
    return path


def test_a_layer_on_an_asset_not_yet_approved_is_its_own_gate(tmp_path):
    path = _lead_layer_book(tmp_path)
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert got[40]["priced"] and got[40]["legs_basis"] == "stated"
    layer = got[41]
    assert layer["priced"] and layer["legs_basis"] == "indication layer"
    assert layer["gate"] == "p3_to_nda"
    conn = db.get_connection(path)
    area = PG.AREA_TO_REPORT.get(A.load(conn, 7).get("therapeutic_area") or "")
    conn.close()
    p_gate, after = V._published_odds(PG.transitions(), "p3_to_nda", area)
    # The gate's own odds are the ones the value's odds and the success leg imply
    # (audit OG-3): the layer is carried at 0.5 given the lead, so the gate pays 0.5 over
    # what a positive readout leaves, and the published rate is named beside it.
    assert layer["p_gate"] == pytest.approx(0.5 / after)
    assert layer["p_gate_published"] == pytest.approx(p_gate)
    assert layer["pos_now"] == pytest.approx(0.5 * 0.8)
    assert layer["pos_success"] == pytest.approx(after * 0.8)
    assert layer["pos_failure"] == 0.0
    assert layer["p_gate"] * layer["pos_success"] == pytest.approx(layer["pos_now"])
    assert layer["swing"] > 0
    _house_style(layer["basis"])
    assert got[42]["reason"] == "same_gate_later" and got[42]["priced_on"] == 41


def test_the_lead_decision_carries_the_layer_at_its_odds(tmp_path):
    """The forecast holds the layer at (1 - overlap) x pos_given_lead inside the asset,
    so the decision's stake moves with it and the layer is not certain on approval."""
    path = _lead_layer_book(tmp_path)
    with_layer = _by_id(V.catalyst_stakes(path, "ABBV"))[40]["swing"]
    conn = db.get_connection(path)
    conn.execute("DELETE FROM assumptions WHERE indication_id = 4")
    conn.commit(); conn.close()
    without = _by_id(V.catalyst_stakes(path, "ABBV"))[40]["swing"]
    assert with_layer > without


def test_a_layer_already_certain_given_the_lead_has_no_gate(tmp_path):
    """Relutrigine's broad DEE layer is stated at 1.0 given the lead: one study carries
    both. The readout was staked with a success leg (the published steps after it, times
    the lead's odds) below the odds in force, so the record held odds above one for it.
    The value holds nothing the readout could add, and the row says so (audit OG-3)."""
    path = _lead_layer_book(tmp_path)
    conn = db.get_connection(path)
    conn.execute("UPDATE assumptions SET value = 1.0 WHERE key = 'pos_given_lead'")
    conn.commit(); conn.close()
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert got[40]["priced"]
    assert not got[41]["priced"] and got[41]["reason"] == "past_gate"
    _house_style(got[41]["why"])


# --- a layer gate stakes what the value holds, at the odds the value holds it (OG-3) --

def _layer_book(tmp_path, pos, *, kind="data readout", phase="Phase 3", overlap=0.0,
                label=None):
    """Saphnelo with one unapproved disease carried as a layer at ``pos`` and one
    catalyst on it."""
    path = _spanning_book(tmp_path, ["Dermatomyositis"], seed_both=False,
                          phases=(phase, "Phase 3"))
    conn = db.get_connection(path)
    conn.execute("DELETE FROM catalysts")
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, asset_indication_id,"
                 " catalyst_type, expected_date, title, description, status)"
                 " VALUES (30, 1, 1, 10, ?, date('now', '+200 days'), 'Saphnelo',"
                 "  'An event', 'pending')", (kind,))
    if pos is None:
        conn.execute("DELETE FROM assumptions WHERE indication_id = 1 AND key = 'pos'")
    else:
        conn.execute("UPDATE assumptions SET value = ? WHERE indication_id = 1"
                     " AND key = 'pos'", (pos,))
    if overlap is None:
        conn.execute("DELETE FROM assumptions WHERE indication_id = 1"
                     " AND key = 'base_pool_overlap_pct'")
    if label:
        conn.execute("UPDATE labels SET indications_text = ?", (label,))
    conn.commit(); conn.close()
    return path


def _value_odds(path, asset_id=1, indication_id=1):
    """The odds the forecast itself carries the layer at."""
    import forecast
    conn = db.get_connection(path)
    loaded = A.load(conn, asset_id)
    conn.close()
    entry = next(e for e in loaded["indications"] if e["indication_id"] == indication_id)
    return forecast.layer_pos(entry["scalars"], True)


def test_a_layer_gate_is_staked_at_the_odds_the_value_carries(tmp_path):
    """Every layer gate read the All indications rows (0.578 x 0.906) whatever the value
    held: 71 of 95 disagreed with it on 2026-12-26. The gate's odds are the layer's own,
    the success leg is what the published chain leaves after the readout, and the gate's
    rate is the one the two imply."""
    path = _layer_book(tmp_path, 0.614473)            # the Autoimmune chain, 0.653 x 0.941
    row = V.catalyst_stakes(path, "AZN")["priced"][0]
    assert row["legs_basis"] == "indication layer" and row["gate"] == "p3_to_nda"
    assert row["pos_now"] == pytest.approx(_value_odds(path)) == pytest.approx(0.614473)
    assert row["layer_value_odds"] == row["pos_now"]
    table = PG.transitions()
    nda = table[("area", "Autoimmune", "nda_to_approval")]["pos"]
    assert row["pos_success"] == pytest.approx(nda) and row["pos_failure"] == 0.0
    assert row["p_gate"] == pytest.approx(0.614473 / nda)
    assert row["p_gate_published"] == table[("area", "Autoimmune", "p3_to_nda")]["pos"]
    assert row["p_gate"] * row["pos_success"] == pytest.approx(row["pos_now"])
    assert row["rnpv_now"] == pytest.approx(row["rnpv_success"] * row["p_gate"])
    # Printed as the published rate it is a rounding from, with that row's interval.
    assert row["p_gate_odds"]["kind"] == "published" and row["p_gate_odds"]["interval"]
    _house_style(row["basis"])


def test_a_judgement_below_the_chain_keeps_the_products_own_steps(tmp_path):
    """Odds no published chain makes are the research's own: the gate still carries
    them, over what the product's own area leaves after the readout."""
    path = _layer_book(tmp_path, 0.35)
    row = V.catalyst_stakes(path, "AZN")["priced"][0]
    assert row["pos_now"] == pytest.approx(0.35)
    assert 0.0 < row["p_gate"] < 1.0
    assert row["p_gate"] * row["pos_success"] == pytest.approx(0.35)
    assert row["p_gate_odds"]["kind"] == "judgement"


@pytest.mark.parametrize("pos", [0.941, 0.875, 1.0])
def test_a_layer_at_or_past_its_readout_has_no_gate(tmp_path, pos):
    """Eight layers the value carried at a filing rate or as approved were priced as
    Phase 3 readouts still to come (Icotyde in psoriatic arthritis at 0.941, Foundayo in
    type 2 diabetes at 1.0). 0.875 is the Metabolic filing rate on an Autoimmune
    product: any area's filing rate reads as past the readout."""
    path = _layer_book(tmp_path, pos)
    out = V.catalyst_stakes(path, "AZN")
    assert out["priced"] == []
    row = out["unpriced"][0]
    assert row["reason"] == "past_gate" and row["missing"] == []
    _house_style(row["why"])


def test_a_decision_on_a_layer_is_priced_through_the_approval_tree(tmp_path):
    """Redemplo's hypertriglyceridaemia decision was priced as a Phase 3 readout, legs
    [0, 0.906] at 0.524, 19% of Arrowhead's price. The value carries the layer at the
    filing rate, and a decision's legs are the approval tree's (R7): approval against
    the odds after a complete response letter."""
    import approval_tree
    path = _layer_book(tmp_path, 0.875, kind="PDUFA")
    row = V.catalyst_stakes(path, "AZN")["priced"][0]
    share = approval_tree.FIRST_CYCLE_SHARE
    assert row["gate"] == "nda_to_approval"
    assert row["pos_now"] == pytest.approx(0.875)
    assert row["pos_success"] == 1.0
    assert row["pos_failure"] == pytest.approx(approval_tree.after_crl(0.875, share))
    assert row["p_gate"] == pytest.approx(0.875 * share)
    assert (row["p_gate"] * row["pos_success"] + (1 - row["p_gate"]) * row["pos_failure"]
            ) == pytest.approx(row["pos_now"])
    assert row["p_gate_odds"]["kind"] == "published" and row["p_gate_odds"]["interval"]
    _house_style(row["basis"])
    # Approved already: no decision is left.
    (tmp_path / "done").mkdir()
    out = V.catalyst_stakes(_layer_book(tmp_path / "done", 1.0, kind="PDUFA"), "AZN")
    assert out["priced"] == [] and out["unpriced"][0]["reason"] == "past_gate"


@pytest.mark.parametrize("pos, overlap, lacking", [(None, 0.0, ["pos"]),
                                                   (None, None, None)])
def test_a_layer_the_value_leaves_out_is_not_staked(tmp_path, pos, overlap, lacking):
    """The forecast adds a layer only once its odds and its overlap are stated. Eight
    layers with a pool and no odds were staked at 0.524 while the value held nothing for
    them (Veopoz in PNH at 1.8% of Regeneron's price)."""
    path = _layer_book(tmp_path, pos, overlap=overlap)
    out = V.catalyst_stakes(path, "AZN")
    assert out["priced"] == []
    row = out["unpriced"][0]
    assert row["reason"] == "needs_layer"
    if lacking is not None:
        assert row["missing"] == lacking
    _house_style(row["why"])


def test_one_population_is_staked_at_the_layers_own_odds_weighted(tmp_path):
    """Saphnelo's myositis readout decides two layers; the event carries their own odds,
    weighted by what each is worth, and nothing where the value holds only one."""
    path = _spanning_book(tmp_path, ["Polymyositis, Dermatomyositis"])
    conn = db.get_connection(path)
    conn.execute("UPDATE assumptions SET value = 0.4 WHERE indication_id = 2"
                 " AND key = 'pos'")
    conn.commit(); conn.close()
    row = V.catalyst_stakes(path, "AZN")["priced"][0]
    assert row["pos_now"] == pytest.approx(0.5)        # two equal pools at 0.6 and 0.4
    conn = db.get_connection(path)
    conn.execute("DELETE FROM assumptions WHERE indication_id = 2 AND key = 'pos'")
    conn.commit(); conn.close()
    out = V.catalyst_stakes(path, "AZN")
    assert out["priced"] == [] and out["unpriced"][0]["reason"] == "needs_layer"


def test_a_pipeline_asset_without_legs_is_not_a_layer(tmp_path):
    """Only a product on sale has a line for an expansion to be a layer on. A pipeline
    asset with a pool and no legs was staked as a layer at the table's odds whatever the
    book valued it at (VGA039 at 0.715 staked at 0.524, 8.4% of Incyte's price)."""
    path = _layer_book(tmp_path, 0.6)
    conn = db.get_connection(path)
    conn.execute("UPDATE assets SET is_marketed = 0")
    conn.execute("DELETE FROM labels")
    conn.commit(); conn.close()
    out = V.catalyst_stakes(path, "AZN")
    assert out["priced"] == []
    assert out["unpriced"][0]["reason"] in ("no_gate", "no_forecast", "nil")


# --- a study that is not registrational is never the gate (2026-12-28) ---------------------

def _name_study(conn, nct, title, outcome):
    conn.execute("UPDATE trials SET title = ?, primary_outcome = ? WHERE nct_id = ?",
                 (title, outcome, nct))


def test_a_safety_study_dated_first_does_not_take_the_gate(tmp_path, big):
    """Efimosfermin's gate sat on NCT07221188, a study of adverse events dated five days
    ahead of the study of fibrosis that decides it: 9.25% of GSK's price on a study that
    cannot pass or fail the drug."""
    path, conn = _pipeline(tmp_path)
    _trial(conn, "NCT00000001", "Phase 3", _day(200), MYELOMA)
    _trial(conn, "NCT00000005", "Phase 3", _day(195), MYELOMA, enrollment=1250)
    _name_study(conn, "NCT00000005", "A Clinical Study to Investigate the Safety and "
                "Tolerability of the Drug", "Number of participants with treatment-emergent "
                "adverse events (TEAEs)")
    _cat(conn, 21, "data readout", 200, "NCT00000001")
    _cat(conn, 29, "data readout", 195, "NCT00000005")
    conn.commit()
    got = _by_id(V.catalyst_stakes(path, "ABBV"))
    assert got[21]["priced"] and got[21]["trial"] == got[21]["gate_trial"] == "NCT00000001"
    assert not got[29]["priced"] and got[29]["reason"] == "not_a_gate"
    assert "safety study" in got[29]["why"]
    _house_style(got[29]["why"])
    # The gate the odds module names is the same study.
    nxt = PG.legs_for_asset(conn, 7, big=True)
    assert (nxt.get("trial") or {}).get("nct_id") == "NCT00000001"
    conn.close()


def test_an_extension_study_is_not_a_layers_gate_and_the_next_readout_is(tmp_path):
    """Sunosi's layer was priced on an open-label long-term safety study and Journavx's
    on a long-term one, each ahead of the controlled study in the same indication."""
    path = _layer_book(tmp_path, 0.614473)
    conn = db.get_connection(path)
    for cid, nct, days, title, outcome in (
            (30, "NCT00000030", 100, "An Open-Label Study to Assess the Long-Term Safety "
             "of Anifrolumab", "Treatment-Emergent Adverse Events (TEAEs)"),
            (31, "NCT00000031", 300, "A Study of the Efficacy and Safety of Anifrolumab",
             "Total Improvement Score")):
        conn.execute("INSERT INTO trials (nct_id, asset_id, sponsor_company_id, title, phase,"
                     " overall_status, primary_outcome) VALUES (?, 1, 1, ?, 'Phase 3',"
                     " 'Recruiting', ?)", (nct, title, outcome))
        conn.execute("INSERT OR REPLACE INTO catalysts (id, company_id, asset_id,"
                     " asset_indication_id, catalyst_type, expected_date, title, description,"
                     " source_url, status) VALUES (?, 1, 1, 10, 'data readout',"
                     " date('now', ?), 'Phase 3, Saphnelo', ?, ?, 'pending')",
                     (cid, f"+{days} days", nct, f"https://clinicaltrials.gov/study/{nct}"))
    conn.commit(); conn.close()
    got = _by_id(V.catalyst_stakes(path, "AZN"))
    assert not got[30]["priced"] and got[30]["reason"] == "not_a_gate"
    assert got[31]["priced"] and got[31]["legs_basis"] == "indication layer"
    assert got[31]["pos_now"] == pytest.approx(0.614473)
