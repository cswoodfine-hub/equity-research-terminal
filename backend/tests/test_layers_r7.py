"""Pipeline layers, earlier-phase indications, shared molecules and areas (roadmap R7 of
the 2026-12-18 audit: W2-08, W5-10, W2-12, W7-19, W2-16), decided with the analyst on
2026-12-24: the FDA step counted once, a shared-evidence parameter, a layer able to
succeed on its own evidence, a layer timed from its own readout, and a component's
failure taking the combinations built on it."""
import copy

import pytest

import approval_tree as T
import assumptions
import db
import dev_costs
import forecast
import therapeutic_areas

RAMP = [(0.0, 0.056), (0.25, 0.347), (0.5, 0.611), (0.75, 0.848), (1.0, 1.0)]
P3_NDA, NDA = 0.531, 0.867             # BIO 2011-2020, Neurology (data/pos_transitions.csv)


# --- the odds a layer is carried at ------------------------------------------------

def test_a_published_layer_counts_the_fda_step_once():
    """Relutrigine before its letter: filed lead at the NDA rate, broad-DEE layer at the
    Phase 3 chain. Its odds given the lead are the Phase 3 step alone, 0.531, not the
    published 0.460 with a second FDA step (0.399 in all)."""
    loa = P3_NDA * NDA
    odds, alone, _how = forecast.layer_odds({"layer_pos": loa}, NDA, NDA, marketed=False)
    assert odds == pytest.approx(P3_NDA)
    assert alone == pytest.approx(0.0)
    # W2-08's regression: never risked below the LOA times the lead's odds before the NDA.
    assert NDA * odds + alone >= loa * (NDA / NDA) - 1e-12


def test_a_layer_with_its_own_study_can_be_approved_when_the_lead_fails():
    lead, mine, fda = 0.7354, 0.43884, 0.92      # sac-TMT's lead and a tumour layer
    odds, alone, _ = forecast.layer_odds({"layer_pos": mine}, lead, fda, marketed=False)
    c_y, c_l = mine / fda, lead / fda
    assert odds == pytest.approx(c_y)                   # independent evidence
    assert alone == pytest.approx(fda * c_y * (1 - c_l))
    # The two add back to the layer's own published probability.
    assert lead * odds + alone == pytest.approx(mine)


def test_shared_evidence_moves_the_layer_with_the_lead():
    lead, mine, fda = 0.46, 0.46, 0.867
    odds, alone, _ = forecast.layer_odds({"layer_pos": mine, "shared_evidence": 1.0},
                                         lead, fda, marketed=False)
    assert odds == pytest.approx(1.0) and alone == pytest.approx(0.0)
    half, _a, _ = forecast.layer_odds({"layer_pos": mine, "shared_evidence": 0.5},
                                      lead, fda, marketed=False)
    assert mine / fda < half < 1.0


def test_a_stated_conditional_stands_and_a_product_on_sale_uses_its_own_odds():
    assert forecast.layer_odds({"pos_given_lead": 1.0, "layer_pos": 0.4}, 0.46, 0.867,
                               marketed=False)[:2] == (1.0, 0.0)
    assert forecast.layer_odds({"pos": 0.6}, None, None, marketed=True)[0] == 0.6


def test_a_letter_on_the_lead_never_raises_a_layers_own_probability():
    """W5-10: relutrigine's broad-DEE probability rose on its letter (0.399 to 0.460). On
    the model's own path a letter lowers the lead and leaves the layer's total at its
    published rate at most."""
    mine, fda = P3_NDA * NDA, NDA
    for rho in (0.0, 0.5, 1.0):
        before = after = None
        for lead in (NDA, T.after_crl(NDA)):
            odds, alone, _ = forecast.layer_odds({"layer_pos": mine, "shared_evidence": rho},
                                                 lead, fda, marketed=False)
            total = lead * odds + alone
            if before is None:
                before = total
            else:
                after = total
        assert after <= before + 1e-12


# --- in the build ------------------------------------------------------------------

def _pipeline(indications, **scalars_over):
    scalars = {"therapy_mode": "chronic", "net_price_per_patient": 0.05,
               "discontinuation_pct": 0.3, "forecast_start_year": 2028, "forecast_years": 14,
               "cogs_pct": 0.2, "sga_pct": 0.2, "tax_rate": 0.2, "wacc": 0.08,
               "terminal_growth_pct": 0.0, "pos": 0.5, "loe_year": 2040,
               "first_cycle_pct": 1.0}
    scalars.update(scalars_over)
    return {"scalars": scalars, "indications": indications, "loe": None, "actuals": [],
            "is_marketed": False, "phase": "Phase 3", "therapeutic_area": "Neuroscience",
            "pos_by_area": assumptions.pos_by_area(), "loe_defaults": assumptions.loe_defaults(),
            "erosion_defaults": assumptions.erosion_defaults(), "valuation_year": 2025,
            "development": dev_costs.inputs_for("Neuroscience", "Phase 3"),
            "usd_per_unit": 1.0}


def _ind(name, phase=None, **own):
    base = {"prevalence": 50000, "incidence": 0, "eligible_pct": 0.5,
            "penetration_peak_pct": 0.2, "ramp_midpoint_year": 3, "ramp_steepness": 1.0}
    base.update(own)
    return {"name": name, "approved": False, "phase": phase, "scalars": base}


def test_a_layer_approved_without_its_lead_is_valued_beside_the_odds_and_rides_both_legs():
    lead = _ind("lead", "Phase 3")
    layer = _ind("layer", "Phase 3", base_pool_overlap_pct=0.0, layer_pos=0.30)
    got = forecast.build(_pipeline([lead, layer]))
    assert got["alone_value"] > 0 and got["layers_alone"][0]["name"] == "layer"
    by = got["patients"]["by_indication"]["layer"]["layer"]
    assert by["alone"] > 0 and by["odds"] < 1.0
    p, q_s, q_f = 0.5, 0.8, 0.1
    w = (p - q_f) / (q_s - q_f)
    assert (w * forecast.leg_value(got, q_s) + (1 - w) * forecast.leg_value(got, q_f)
            == pytest.approx(got["rnpv"], rel=1e-9))


def test_the_rollup_gate_names_the_alone_value_its_legs_carry():
    """The rollup gate's success leg is the cost view's commercial leg (NPV at the leg's
    odds at the company's share, development._for_asset) less the development, plus the
    layers approved without the lead. The gate names that last part, so the cost view's
    book test can take it off: sac-TMT's four layers broke the comparison on the
    2026-12-26 book, the first to hold them as layer_pos. A Phase 3 readout, and a
    decision on a drug whose development is the review alone, as sac-TMT's is."""
    import forecast_view as V
    cut = 0.6
    layers = [_ind("lead", "Phase 3"),
              _ind("layer", "Phase 3", base_pool_overlap_pct=0.0, layer_pos=0.30)]
    readout = forecast.build(_pipeline(layers))
    filed_inputs = _pipeline(layers, first_cycle_pct=T.FIRST_CYCLE_SHARE)
    review = [s for s in filed_inputs["development"]["stages"] if s["stage"] == "review"]
    filed_inputs["development"] = {**filed_inputs["development"], "stages": review}
    filed = forecast.build(filed_inputs)
    assert filed["approval_tree"]["slip_chance"] == 0.0
    cases = ((readout, {"gate": "p3_to_nda", "pos_success": 0.8, "pos_failure": 0.0,
                        "p_gate": 0.625}, False),
             (filed, {"gate": "nda_to_approval", "pos_success": 1.0, "pos_failure": None,
                      "p_gate": None}, True))
    for built, legs, decision in cases:
        assert built["alone_value"] > 0
        gate = V._gate({**legs, "label": legs["gate"], "p_gate_published": legs["p_gate"],
                        "basis": "test"}, built, 1000.0, cut)
        assert gate["alone_rnpv"] == pytest.approx(built["alone_value"] * cut, rel=1e-12)
        dev = built["development"]
        q, now = gate["pos_success"], gate["pos_now"]
        post = dev["pv_post"] - ((dev.get("pv_extra_cycle") or 0.0) if decision else 0.0)
        back = (dev["pv_pre"] + post * q / now) * cut
        npv = built["approval_tree"]["npv_first_cycle"] if decision else built["npv"]
        assert gate["rnpv_success"] - gate["alone_rnpv"] + back == pytest.approx(
            npv * q * cut, rel=1e-9), legs["gate"]
        # Both legs carry it, so they still average back to the rNPV, which holds it too.
        assert (gate["p_gate"] * gate["rnpv_success"]
                + (1 - gate["p_gate"]) * gate["rnpv_failure"]) == pytest.approx(
            gate["rnpv_now"], rel=1e-9), legs["gate"]


def test_an_earlier_phase_indication_takes_its_own_odds_not_the_leads():
    """W2-12: povorcitinib's Phase 2 asthma was priced at its Phase 3 odds."""
    same = forecast.build(_pipeline([_ind("lead", "Phase 3"), _ind("second", "Phase 3")]))
    early = forecast.build(_pipeline([_ind("lead", "Phase 3"), _ind("second", "Phase 2")]))
    assert early["rnpv"] < same["rnpv"]
    assert early["patients"]["by_indication"]["second"]["layer"]["odds"] < 1.0
    assert "layer" not in same["patients"]["by_indication"]["second"]


# --- areas ------------------------------------------------------------------------

def test_congenital_adrenal_hyperplasia_is_endocrine_not_renal():
    """W2-16: atumelnant and Crenessity were read as kidney drugs on "renal"."""
    assert therapeutic_areas.classify(["Adrenal Hyperplasia, Congenital"]) == "Metabolic"
    assert therapeutic_areas.classify(["Chronic Kidney Disease"]) == "Renal and hepatic"
    assert therapeutic_areas.classify(["Renal Insufficiency"]) == "Renal and hepatic"


# --- shared molecules (on the built book) ------------------------------------------

def test_a_components_failure_takes_the_combination_built_on_it():
    """W7-19: Lilly's 'if eloralintide fails' left EloraTZP (eloralintide with
    tirzepatide) whole. The audit's own test, now passing."""
    import breakpoints
    import forecast_view as V
    if not db.DB_PATH.exists():
        pytest.skip(f"no built database at {db.DB_PATH}")
    verdict = V.company_verdict(str(db.DB_PATH), "LLY")
    if not verdict or not (verdict.get("sotp") or {}).get("equity_per_share"):
        pytest.skip("LLY not valued in this book")
    book = breakpoints.Book(str(db.DB_PATH), "LLY")
    by = {(p.get("name") or "").lower(): p for p in book.counted}
    pa, pc = by.get("eloralintide"), by.get("eloratzp")
    if not (pa and pc) or (pc.get("rnpv_share") or 0) <= 0:
        pytest.skip("pair not modelled")
    assert book.equity_without([pa]) == pytest.approx(book.equity_without([pa, pc]), abs=0.01)
    assert book.equity_without([pc]) > book.equity_without([pa])


def test_an_earlier_phase_cap_never_raises_an_indication():
    """A cap only: where the asset's own odds are already below the earlier phase's
    published rate (a stated figure after a miss), the indication keeps them."""
    low = forecast.build(_pipeline([_ind("lead", "Phase 3"), _ind("second", "Phase 2")],
                                   pos=0.05))
    assert "layer" not in low["patients"]["by_indication"]["second"]
    capped = forecast.build(_pipeline([_ind("lead", "Phase 3"), _ind("second", "Phase 2")]))
    layer = capped["patients"]["by_indication"]["second"]["layer"]
    phase2 = assumptions.pos_by_area()[("Neuroscience", "Phase 2")]["pos"]
    assert layer["odds"] == pytest.approx(phase2 / 0.5) and layer["alone"] == 0.0


def test_a_completed_rolling_submission_is_a_filing_the_floor_does_not_move():
    """KYV-101's seed cites its SPS BLA, completed in Q4 2026 and seeking priority
    review; the registry floor read its myasthenia gravis study and moved the launch."""
    import launch_timing
    got = launch_timing.seed_basis(
        "filed: Kyverna completed the rolling BLA for miv-cel in SPS in Q4 2026, seeking "
        "priority review")
    assert got["cites"] == "filing"
    assert launch_timing.seed_basis("no rolling submission has started")["cites"] is None
