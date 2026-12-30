"""Book guards for the derived stakes, on the built database.

Each big pharma gate is priced on one catalyst at most, its stake is NPV times the
success leg at the holder's share, and every catalyst left unpriced names a reason from
the published set. Pricing never writes: the database is byte-for-byte as it was.
Skipped, with the reason, where no built database is on file.
"""

import sqlite3

import pytest

import db
import forecast_view as V


@pytest.fixture(scope="module")
def stakes():
    if not db.DB_PATH.exists():
        pytest.skip(f"no built database at {db.DB_PATH}")
    conn = db.get_connection()
    try:
        tickers = [r[0] for r in conn.execute("SELECT ticker FROM companies ORDER BY ticker")]
    except sqlite3.OperationalError:
        tickers = []
    finally:
        conn.close()
    if not tickers:
        pytest.skip(f"the database at {db.DB_PATH} has not been built")
    before = db.DB_PATH.stat().st_mtime_ns
    out = {t: V.catalyst_stakes(None, t) for t in tickers}
    assert db.DB_PATH.stat().st_mtime_ns == before, "pricing must never write"
    return out


def test_each_gate_is_priced_on_one_catalyst_at_most(stakes):
    """A derived gate once per asset and gate, stated legs once per asset, and an
    indication layer once per indication.

    The third case is the layer gate, which did not exist when this was written and
    which everything other than "derived" fell into as if it were a stated leg. A
    product can carry two layers that resolve independently: Imfinzi's bladder layer
    reads out in June 2027 and its oesophageal layer in August 2028, on different
    diseases, worth 141 and 1,876 a share. Both should be priced, and
    forecast_view._layer_gate says so in as many words -- "One readout per indication".
    The invariant is unchanged; only the unit it is keyed on is right for the basis."""
    for ticker, got in stakes.items():
        seen = {}
        for row in got["priced"]:
            if row["legs_basis"] == "derived":
                key = (row["asset_id"], row["gate"])
            elif row["legs_basis"] == "indication layer":
                key = (row["asset_id"], "layer", row["asset_indication_id"])
            else:
                key = (row["asset_id"], "stated")
            assert key not in seen, (ticker, key, seen.get(key), row["id"])
            seen[key] = row["id"]


def test_a_derived_stake_is_npv_times_the_success_leg(stakes):
    """Since 2026-12-23 a pipeline asset carries its own development (forecast.leg_value):
    the stage before the gate is spent whichever way it reads, so the failure leg is that
    spend and no longer nil, and the two legs still average back to today's value."""
    import approval_tree
    for ticker, got in stakes.items():
        for row in (r for r in got["priced"] if r["legs_basis"] == "derived"):
            if row["catalyst_type"] in approval_tree.DECISION_TYPES:
                # A regulator's decision fails to a complete response letter, not to nil
                # (R7): the chance of approval after one. Its own odds are the first
                # cycle's, so they are labelled as such, not as the published rate.
                assert 0.0 < row["pos_failure"] < row["pos_now"]
                assert row["evidence"]["p_gate"] == "first cycle", (ticker, row["id"])
                assert row["evidence"]["failure"] == "letter"
                odds, published = row["p_gate_odds"], row["p_gate_published"]
                assert row["p_gate"] < (row["pos_now"] if published is None else published) + 1e-12
                # Printed with the product's interval where the odds are the published
                # rate at CDER's share, else as the figure they rest on (odds_display).
                # A drug whose filing the seed states has no published rate beside it:
                # savolitinib, filed in lung cancer where the book's lead is kidney cancer.
                if published is None:
                    assert odds["kind"] == "stated", (ticker, row["id"])
                elif row["p_gate"] == pytest.approx(
                        published * approval_tree.FIRST_CYCLE_SHARE, abs=5e-5):
                    assert odds["kind"] == "published" and odds["interval"], (ticker,
                                                                              row["id"])
                    assert odds["interval"][0] < row["p_gate"] < odds["interval"][1]
                else:
                    assert odds["kind"] in ("stated", "judgement"), (ticker, row["id"])
            else:
                assert row["pos_failure"] == 0.0 and row["rnpv_failure"] <= 0.0
            assert row["swing"] == pytest.approx(row["rnpv_success"] - row["rnpv_failure"],
                                                 rel=1e-9)
            back = (row["p_gate"] * row["rnpv_success"]
                    + (1 - row["p_gate"]) * row["rnpv_failure"])
            # A combination built on the molecule rides on both legs (R7, W7-19).
            assert back == pytest.approx(row["rnpv_now"] + (row.get("linked_rnpv") or 0.0),
                                         rel=1e-9, abs=1e-6)
            assert (row["p_gate"] * row["pos_success"]
                    + (1 - row["p_gate"]) * row["pos_failure"]) == pytest.approx(
                row["pos_now"], rel=1e-12)
            assert row["resolvable"] == (V.DERIVED_RESOLVE and row["gate"] == "p3_to_nda"), \
                (ticker, row["id"])


def test_every_layer_gate_carries_the_odds_the_value_does(stakes):
    """A layer gate stakes what the forecast holds for the indication, at the odds the
    forecast holds it (audit OG-3). Until 2026-12-28 every one read the All indications
    rows instead: 71 of 95 disagreed with the value, eight priced a readout on a layer
    already read out, filed or approved, and eight staked a layer the value left out."""
    import approval_tree
    import assumptions as A
    import forecast
    conn = db.get_connection()
    try:
        for ticker, got in stakes.items():
            for row in (r for r in got["priced"] if r["legs_basis"] == "indication layer"):
                where = (ticker, row["id"])
                assert row["pos_failure"] <= row["pos_now"] <= row["pos_success"], where
                assert 0.0 < row["p_gate"] < 1.0, where
                assert (row["p_gate"] * row["pos_success"]
                        + (1 - row["p_gate"]) * row["pos_failure"]) == pytest.approx(
                    row["pos_now"], rel=1e-9), where
                assert row["pos_now"] == pytest.approx(row["layer_value_odds"]), where
                if row["catalyst_type"] in approval_tree.DECISION_TYPES:
                    assert row["gate"] == "nda_to_approval" and row["pos_success"] == 1.0
                    assert row["pos_failure"] > 0.0, where
                pair_id = row.get("asset_indication_id")
                loaded = A.load(conn, row["asset_id"])
                if pair_id is None or not loaded.get("is_marketed"):
                    continue          # one population over several, or a lead's layer
                indication = conn.execute(
                    "SELECT indication_id FROM asset_indications WHERE id = ?",
                    (pair_id,)).fetchone()[0]
                entry = next(e for e in loaded["indications"]
                             if e.get("indication_id") == indication)
                own = entry.get("scalars") or {}
                assert entry.get("approved") is False, where
                assert own.get("base_pool_overlap_pct") is not None, where
                assert row["pos_now"] == pytest.approx(forecast.layer_pos(own, True)), where
    finally:
        conn.close()


def test_every_unpriced_catalyst_names_a_published_reason(stakes):
    for ticker, got in stakes.items():
        for row in got["unpriced"]:
            assert row["reason"] in V.STAKE_REASONS, (ticker, row["id"], row["reason"])
            assert row["why"] and row["why"].endswith("."), (ticker, row["id"])


def test_a_second_readout_on_a_priced_layer_is_the_same_gate(stakes):
    """Cobenfy's five Alzheimer's readouts carry one layer, priced on the earliest. The
    other four read as having no gate at all, which counted them as work still to do."""
    for ticker, got in stakes.items():
        # A catalyst tied to no indication shares a gate with nothing: two such rows
        # (Saphnelo's priced layer and ALXN2220's study, 2026-12-10) are not one gate.
        layered = {row["asset_indication_id"] for row in got["priced"]
                   if row["legs_basis"] == "indication layer"
                   and row.get("asset_indication_id") is not None}
        stray = [row["id"] for row in got["unpriced"]
                 if row["reason"] == "no_gate" and row.get("asset_indication_id") in layered]
        assert stray == [], (ticker, stray)
