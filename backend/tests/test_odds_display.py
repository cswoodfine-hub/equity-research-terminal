"""Probabilities as a page prints them (odds_display.py): two significant figures, and the
sampling interval only where the published table's counts make one.

What can go wrong: spurious precision ("46.04%"), an interval printed for a figure no n
stands behind (an interpolated row, an analyst's number), or an interval that does not
reproduce the audit's own reading of the counts.
"""

import pytest

import db
import odds_display as O


@pytest.mark.parametrize("p, shown", [
    (0.46, "46%"), (0.4604, "46%"), (0.87, "87%"), (0.053, "5.3%"), (0.0071, "0.71%"),
    (1.0, "100%"), (0.0, "0%"), (0.575, "58%"), (0.0996, "10%"), (0.12345, "12%"),
    (0.9381, "94%"), (0.25, "25%"), (0.999, "100%"), (0.005, "0.50%"),
])
def test_two_significant_figures(p, shown):
    assert O.sig2(p) == shown


def test_a_missing_figure_is_never_a_nought():
    assert O.sig2(None) == "no free data"
    assert O.sig2(float("nan")) == "no free data"
    assert O.sig2(None, missing="·") == "·"


def test_the_published_rows_are_read_from_the_curated_files():
    """Resolved through the repository's own data folder, as every curated read is."""
    assert O.BY_AREA == db.BACKEND_DIR.parent / "data" / "pos_by_area.csv"
    assert O.TRANSITIONS == db.BACKEND_DIR.parent / "data" / "pos_transitions.csv"
    assert O.transitions()[("area", "Neurology", "p3_to_nda")] == (0.531, 226)
    assert O.by_area()[("Neuroscience", "Phase 2/3")]["interpolated"] is True


def test_neurology_phase_3_reproduces_the_audits_interval():
    """Audit W2-10: Neurology from Phase 3, 0.460, 95% 0.398 to 0.523 (normal
    approximation). Jeffreys draws of 0.531 on 226 times 0.867 on 165 land within a
    point of it at each end."""
    low, high = O.loa_interval("Neuroscience", "Phase 3")
    assert low == pytest.approx(0.398, abs=0.006) and high == pytest.approx(0.523, abs=0.006)
    got = O.describe(0.460, "published likelihood of approval from Phase 3 for Neuroscience "
                            "(BIO/Informa/QLS 2011-2020, n(LOA)=391)",
                     "Neuroscience", "Phase 3")
    assert got["display"] == "46% (40-52%)" and got["kind"] == "published"
    assert got["interval"] == [pytest.approx(low, abs=1e-4), pytest.approx(high, abs=1e-4)]


def test_the_interval_is_the_same_every_run():
    """Seeded: a page reloaded prints the same figures."""
    O.chain_interval.cache_clear()
    first = O.loa_interval("Oncology", "Phase 2")
    O.chain_interval.cache_clear()
    assert O.loa_interval("Oncology", "Phase 2") == first


def test_a_thin_area_carries_a_wide_interval():
    """Urology's Phase 3 rests on 13 transitions: the interval says so."""
    low, high = O.loa_interval("Urology", "Phase 3")
    assert high - low > 0.35


def test_an_interpolated_row_carries_no_interval_and_says_so():
    got = O.describe(0.269, "published likelihood of approval from Phase 2/3 for "
                            "Neuroscience (BIO/Informa/QLS 2011-2020)",
                     "Neuroscience", "Phase 2/3")
    assert got["interval"] is None and got["kind"] == "interpolated"
    assert got["display"] == "27% (interpolated, no sampling interval)"
    assert got["short"] == "27%"


@pytest.mark.parametrize("basis, kind", [
    ("stated", "stated"), ("composite factors", "judgement"),
    ("phase default (Phase 3), analyst convention (call of 2026-08-06)", "judgement"),
])
def test_a_judgement_or_stated_figure_carries_no_interval(basis, kind):
    got = O.describe(0.65, basis, "Oncology", "Phase 3")
    assert got["interval"] is None and got["kind"] == kind
    assert got["display"] == f"65% ({kind}, no sampling interval)"


def test_all_indications_reads_the_whole_studys_chain():
    got = O.describe(0.524, "published likelihood of approval from Phase 3 for all "
                            "indications (BIO/Informa/QLS 2011-2020, n(LOA)=3,381)",
                     "Endocrine", "Phase 3")
    assert got["kind"] == "published" and got["display"].startswith("52% (")


def _placement(cuts=(), stage="reading_out"):
    return {"pos": 0.4388, "stage": stage, "area": "Oncology",
            "chain": [{"gate": "p3_to_nda", "pos": 0.477, "n": 495, "source": "Figure 2 p7"},
                      {"gate": "nda_to_approval", "pos": 0.920, "n": 324,
                       "source": "Figure 2 p7"}],
            "cuts": list(cuts)}


def test_a_placement_on_the_area_chain_takes_its_interval():
    got = O.describe(0.4388, "readout due: ...", "Oncology", "Phase 3", _placement())
    assert got["kind"] == "published"
    assert got["interval"] == [pytest.approx(v, abs=1e-4)
                               for v in O.chain_interval(((0.477, 495), (0.920, 324)))]


def test_a_central_tendency_of_cuts_takes_the_geometric_mean_of_their_intervals():
    cut = {"cut": "oncology", "group": "Solid", "pos": 0.3985}
    placement = {**_placement([cut]), "pos": 0.4182}
    got = O.describe(0.4182, "readout due: ...", "Oncology", "Phase 3", placement)
    area = O.chain_interval(((0.477, 495), (0.920, 324)))
    solid = O.chain_interval(((0.429, 364), (0.929, 212)))
    assert got["kind"] == "published"
    assert got["interval"][0] == pytest.approx((area[0] * solid[0]) ** 0.5, abs=1e-4)
    assert got["interval"][1] == pytest.approx((area[1] * solid[1]) ** 0.5, abs=1e-4)


def test_after_a_negative_readout_the_point_is_the_models_rule():
    placement = {**_placement(stage="mixed"), "pos": 0.30}
    got = O.describe(0.30, "one Phase 3 negative ...", "Oncology", "Phase 3", placement)
    assert got["kind"] == "judgement" and got["interval"] is None


def test_gate_odds_published_stated_and_implied():
    published = O.describe_gate(0.531, "p3_to_nda", "Neuroscience", "published")
    assert published["kind"] == "published" and published["display"].startswith("53% (")
    assert O.describe_gate(0.9791, "p3_to_nda", "Oncology", "implied")["kind"] == "stated"
    assert O.describe_gate(0.30, "p3_to_nda", "Oncology", "implied",
                           _placement(stage="mixed"))["kind"] == "judgement"
    legs = O.describe_gate(0.867, None, None, None, stated_legs=True)
    assert legs["display"] == "87% (stated, no sampling interval)"
    # No evidence named: published only where the odds are the area's own transition.
    assert O.describe_gate(0.578, "p3_to_nda")["kind"] == "published"
    assert O.describe_gate(0.61, "p3_to_nda")["kind"] == "judgement"


def test_the_fields_beside_a_gate_keep_its_floats_and_say_what_its_odds_are():
    layer = {"legs_basis": "indication layer", "gate": "p3_to_nda", "p_gate": 0.531,
             "p_gate_published": 0.531, "pos_now": 0.4604, "pos_success": 0.867,
             "pos_failure": 0.0}
    got = O.gate_fields(layer)
    assert got["p_gate_odds"]["kind"] == "published"
    assert got["p_gate_display"].startswith("53% (")
    assert (got["pos_now_display"], got["pos_success_display"],
            got["pos_failure_display"]) == ("46%", "87%", "0%")
    assert layer["p_gate"] == 0.531                         # nothing is rewritten
    stated = {"legs_basis": "stated", "p_gate": None, "pos_now": 0.6, "pos_success": 0.9,
              "pos_failure": 0.15}
    assert O.gate_fields(stated)["p_gate_display"] == "60% (stated, no sampling interval)"
    derived = {"legs_basis": "derived", "gate": "p3_to_nda", "p_gate": 0.531,
               "evidence": {"p_gate": "published"}, "pos_now": 0.4604}
    assert O.gate_fields(derived, "Neuroscience")["p_gate_odds"]["kind"] == "published"
    assert O.legs_odds({"p_gate": None, "pos_now": 0.95, "pos_success": 0.5,
                        "pos_failure": 0.0}) is None   # legs that imply no probability


def test_a_decisions_first_cycle_odds_carry_the_interval_of_the_product():
    """R7: a regulator's decision is priced on its first cycle, the published NDA/BLA rate
    times CDER's first-cycle share (193 of 238 novel approvals, 2021-2025). Both are
    counts, so the odds print with the product's interval, the share drawn as one more
    step, and never as judgement. Neurology's 0.867 on 165 reads 70% (64-76%)."""
    step = O.first_cycle_step()
    assert step == (pytest.approx(193 / 238), 238)
    p = 0.867 * step[0]
    got = O.describe_gate(p, "nda_to_approval", "Neuroscience", O.FIRST_CYCLE,
                          published=0.867)
    want = O.chain_interval(((0.867, 165), step))
    assert got["kind"] == "published" and got["note"] == O.FIRST_CYCLE_NOTE
    assert got["display"] == "70% (64-76%)"
    assert got["interval"] == [pytest.approx(v, abs=1e-4) for v in want]
    # The share's own sampling error widens the rate's interval; it never narrows it.
    alone = O.chain_interval(((0.867, 165),))
    assert want[1] - want[0] > (alone[1] - alone[0]) * step[0]
    # With no area or placement the interval is still the rate's own, not the table's
    # all-indication row (0.906 on 1453).
    assert O.describe_gate(p, "nda_to_approval", None, O.FIRST_CYCLE,
                           published=0.867)["interval"] == got["interval"]


def test_first_cycle_odds_not_made_of_the_published_rate_have_no_interval():
    s = O.first_cycle_step()[0]
    # An analyst's PoS at the book's share, and the published rate at a drug's own share.
    assert O.describe_gate(0.70 * s, "nda_to_approval", "Neuroscience", O.FIRST_CYCLE,
                           published=0.867)["kind"] == "stated"
    assert O.describe_gate(0.867 * 0.9, "nda_to_approval", "Neuroscience", O.FIRST_CYCLE,
                           published=0.867)["kind"] == "stated"
    assert O.describe_gate(0.70 * s, "nda_to_approval", "Neuroscience",
                           O.FIRST_CYCLE)["kind"] == "stated"
    # After a negative readout the figure is the model's rule.
    assert O.describe_gate(0.60 * s, "nda_to_approval", "Oncology", O.FIRST_CYCLE,
                           _placement(stage="mixed"))["kind"] == "judgement"


def test_the_fields_beside_a_decision_print_its_first_cycle_odds_over_its_cuts():
    """A decision gate as forecast_view._gate and the stake rows carry it: p_gate the first
    cycle's, p_gate_published the placement's split, evidence "first cycle". The interval
    is the geometric mean of each chain's ends, the area's and the cut's, each drawn with
    the share beside it."""
    import approval_tree
    step = O.first_cycle_step()
    rate = (0.920 * 0.929) ** 0.5
    placement = {"pos": rate, "stage": "filed", "area": "Oncology",
                 "chain": [{"gate": "nda_to_approval", "pos": 0.920, "n": 324}],
                 "cuts": [{"cut": "oncology", "group": "Solid", "pos": 0.929}]}
    row = {"legs_basis": "derived", "gate": "nda_to_approval", "p_gate": rate * step[0],
           "p_gate_published": rate,
           "evidence": {"p_gate": "first cycle", "success": "convention",
                        "failure": "letter"},
           "pos_now": rate, "pos_success": 1.0,
           "pos_failure": approval_tree.after_crl(rate)}
    got = O.gate_fields(row, "Oncology", placement)
    area = O.chain_interval(((0.920, 324), step))
    solid = O.chain_interval(((0.929, 212), step))
    odds = got["p_gate_odds"]
    assert odds["kind"] == "published" and odds["note"] == O.FIRST_CYCLE_NOTE
    assert odds["interval"][0] == pytest.approx((area[0] * solid[0]) ** 0.5, abs=1e-4)
    assert odds["interval"][1] == pytest.approx((area[1] * solid[1]) ** 0.5, abs=1e-4)
    assert row["p_gate"] == pytest.approx(rate * step[0])   # nothing is rewritten


def test_the_pages_formatter_prints_exactly_what_the_api_does():
    """frontend/odds_text.py is the pages' copy of sig2 for a figure that comes without
    its string (a slider's value): the two must never disagree."""
    import sys
    front = str(db.BACKEND_DIR.parent / "frontend")
    if front not in sys.path:
        sys.path.insert(0, front)
    import odds_text
    values = [i / 10000 for i in range(0, 10001, 7)] + [
        0.575, 0.0996, 0.995, 0.00071, 0.4604, 1e-6, None, float("nan")]
    for p in values:
        assert odds_text.sig2(p) == O.sig2(p), p
    assert odds_text.interval_text([0.3962, 0.5205]) == O.interval_text([0.3962, 0.5205])
