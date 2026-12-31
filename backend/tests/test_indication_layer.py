"""An unapproved indication on a product that already sells something else.

The marketed mode values a reported revenue grown to a ceiling and carries no patient
funnel, so a label expansion read as "outside the gate model" on every marketed product
in the book. The layer values the expansion the way the book values anything not yet
approved, bottom-up over its own pool, and leaves the marketed line alone.
"""

import pytest

import db
import indication_layer as IL
import assumptions as A


def _seed(tmp_path, *, pool=True, price=True, marketed=True):
    path = str(tmp_path / "layer.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'LLY', 'Lilly')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Omvoh', 1)")
    conn.execute("INSERT INTO indications (id, name) VALUES (7, 'Pediatric Crohn''s disease')")
    conn.execute("INSERT INTO asset_indications (id, asset_id, indication_id, phase,"
                 " region) VALUES (5, 1, 7, 'Phase 3', 'US')")
    rows = [{"key": k, "value": v, "source": "t"} for k, v in (
        ("sga_pct", 0.17), ("rd_pct", 0.20), ("tax_rate", 0.16), ("cogs_pct", 0.17),
        ("wacc", 0.09), ("forecast_start_year", 2027), ("forecast_years", 15),
        ("discontinuation_pct", 0.275))]
    rows.append({"key": "therapy_mode", "text_value": "marketed" if marketed else "chronic",
                 "source": "t"})
    if marketed:
        rows += [{"key": "base_revenue", "value": 386.0, "source": "t"},
                 {"key": "revenue_growth_pct", "value": 0.40, "source": "t"},
                 {"key": "revenue_ceiling_musd", "value": 1120.0, "source": "t"}]
    if price:
        rows += [{"key": "list_price_per_patient", "value": 0.033083, "source": "t"},
                 {"key": "gross_to_net_pct", "value": 0.50, "source": "t"}]
    if pool:
        rows += [{"key": k, "indication_id": 7, "value": v, "source": "t"} for k, v in (
            ("prevalence", 36500.0), ("incidence", 3650.0), ("eligible_pct", 0.303),
            ("penetration_peak_pct", 0.0330387), ("ramp_midpoint_year", 4.15),
            ("ramp_steepness", 1.005))]
    A.save(conn, 1, rows)
    conn.commit()
    return path, conn


def test_the_layer_is_built_bottom_up_over_its_own_pool(tmp_path):
    """36,500 paediatric Crohn's patients, 30.3% of them on a biologic, a peak of 3.3%
    of those at $16,541 a year. The marketed line's 386mm contributes nothing to it."""
    _, conn = _seed(tmp_path)
    got = IL.build(conn, 1, 7)
    assert got["ok"]
    assert got["npv"] > 0
    # Small, and that is the finding: paediatric Crohn's is a fraction of the franchise.
    assert 5 < got["peak_revenue"] < 60
    conn.close()


def test_the_layer_does_not_carry_the_marketed_line(tmp_path):
    """base_revenue is the business the product already has. A layer that started from
    it would value the whole franchise again and call the difference an expansion."""
    _, conn = _seed(tmp_path)
    got = IL.build(conn, 1, 7)
    assert got["peak_revenue"] < 386.0
    conn.close()


def test_the_layer_is_unrisked(tmp_path):
    """The probability belongs to the gate, which applies it to both legs. A value
    risked here would be risked twice."""
    _, conn = _seed(tmp_path)
    plain = IL.build(conn, 1, 7)["npv"]
    A.save(conn, 1, [{"key": "pos", "value": 0.3, "source": "t"}])
    conn.commit()
    assert IL.build(conn, 1, 7)["npv"] == plain
    conn.close()


def test_the_layer_leaves_out_the_share_already_in_the_business(tmp_path):
    """The marketed line adds (1 - overlap) of a layer, so the gate's stake must too: a
    layer half inside the approved business is worth half of one wholly outside it."""
    _, conn = _seed(tmp_path)
    full = IL.build(conn, 1, 7)
    A.save(conn, 1, [{"key": "base_pool_overlap_pct", "indication_id": 7, "value": 0.5,
                      "source": "t"}])
    conn.commit()
    half = IL.build(conn, 1, 7)
    assert half["ok"] and half["base_pool_overlap_pct"] == 0.5
    assert half["peak_revenue"] == pytest.approx(full["peak_revenue"] / 2, rel=0.02)
    assert half["npv"] < full["npv"]
    conn.close()


def test_a_layer_wholly_inside_the_business_is_not_priced(tmp_path):
    _, conn = _seed(tmp_path)
    A.save(conn, 1, [{"key": "base_pool_overlap_pct", "indication_id": 7, "value": 1.0,
                      "source": "t"}])
    conn.commit()
    got = IL.build(conn, 1, 7)
    assert not got["ok"] and "wholly inside" in got["why"]
    conn.close()


def test_a_layer_wholly_inside_the_business_needs_no_pool(tmp_path):
    """An already-approved answer carries overlap 1.0 and no pool. It says so, rather
    than reading as a layer still missing its prevalence."""
    _, conn = _seed(tmp_path, pool=False)
    A.save(conn, 1, [{"key": "base_pool_overlap_pct", "indication_id": 7, "value": 1.0,
                      "source": "t"}])
    conn.commit()
    got = IL.build(conn, 1, 7)
    assert not got["ok"] and not got["missing"] and "wholly inside" in got["why"]
    conn.close()


def test_the_franchise_ceiling_is_reported_not_applied(tmp_path):
    """The ceiling is somebody's forecast of the whole product at peak, so it already
    contains the expansions. Silently capping would hide that; the flag shows it."""
    _, conn = _seed(tmp_path)
    got = IL.build(conn, 1, 7)
    assert got["ceiling"] == 1120.0
    assert got["peak_together"] == got["base_peak_revenue"] + got["peak_revenue"]
    assert got["ceiling_binds"] is True          # the base alone already reaches 1,120
    # Reported, not applied: the layer keeps its own value.
    assert got["peak_revenue"] > 0
    conn.close()


def test_a_layer_with_no_pool_names_what_it_needs(tmp_path):
    """Nothing is invented. The keys are named the way a forecast names what it lacks."""
    _, conn = _seed(tmp_path, pool=False)
    got = IL.build(conn, 1, 7)
    assert got["ok"] is False
    assert set(got["missing"]) >= {"prevalence", "eligible_pct", "penetration_peak_pct"}
    conn.close()


def test_a_layer_with_no_price_names_it(tmp_path):
    _, conn = _seed(tmp_path, price=False)
    got = IL.build(conn, 1, 7)
    assert got["ok"] is False
    assert "net_price_per_patient" in got["missing"]
    conn.close()


def test_an_indication_with_no_assumptions_is_refused(tmp_path):
    _, conn = _seed(tmp_path)
    conn.execute("INSERT INTO indications (id, name) VALUES (8, 'Something else')")
    conn.commit()
    got = IL.build(conn, 1, 8)
    assert got["ok"] is False
    conn.close()


# --- the layer inside the valuation ----------------------------------------
import forecast


def _marketed_inputs(**over):
    """A marketed line with one unapproved indication carrying a full pool."""
    ind = {"name": "Pediatric Crohn's disease", "indication_id": 7, "approved": False,
           "series": {}, "scalars": {
               "prevalence": 36500.0, "incidence": 3650.0, "eligible_pct": 0.303,
               "penetration_peak_pct": 0.0330387, "ramp_midpoint_year": 4.15,
               "ramp_steepness": 1.005, "base_pool_overlap_pct": 0.0, "pos": 0.523668}}
    ind["scalars"].update(over.pop("indication", {}))
    scalars = {"therapy_mode": "marketed", "base_revenue": 386.0,
               "revenue_growth_pct": 0.404568, "revenue_ceiling_musd": 1120.0,
               "growth_fade_years": 5, "terminal_growth_pct": 0.0,
               "forecast_start_year": 2027, "forecast_years": 15,
               "list_price_per_patient": 0.033083, "gross_to_net_pct": 0.50,
               "discontinuation_pct": 0.275, "cogs_pct": 0.17, "sga_pct": 0.17,
               "rd_pct": 0.20, "tax_rate": 0.16, "wacc": 0.09, "pos": 1.0}
    scalars.update(over.pop("scalars", {}))
    return {"scalars": scalars, "indications": [ind], "is_marketed": True}


def test_the_layer_is_added_to_the_marketed_line():
    """Before this a label expansion was worth nothing anywhere in the book, because
    marketed mode grows a reported revenue and carries no patient funnel at all.

    Measured with no ceiling, because a franchise ceiling is the separate case below:
    there the expansion is already inside the published peak and the layer can only
    redistribute it."""
    free = _marketed_inputs()
    free["scalars"].pop("revenue_ceiling_musd")
    without = _marketed_inputs()
    without["scalars"].pop("revenue_ceiling_musd")
    without["indications"] = []
    assert forecast.build(free)["npv"] > forecast.build(without)["npv"]


def test_under_a_franchise_ceiling_the_layer_redistributes_rather_than_adds():
    """The arithmetic consequence of calling the ceiling a franchise peak, and it is
    worth seeing rather than hiding. The published 1,120mm already contains the
    expansions, so carving room for one and adding it back cannot raise the total; it
    moves revenue from the faster-growing approved business to the slower-ramping
    layer, and the value falls slightly. A ceiling that meant approved indications only
    would behave the other way."""
    capped = forecast.build(_marketed_inputs())
    alone = _marketed_inputs()
    alone["indications"] = []
    assert max(capped["revenue"]) == pytest.approx(1120.0, abs=0.01)
    assert max(forecast.build(alone)["revenue"]) == pytest.approx(1120.0, abs=0.01)
    assert capped["npv"] < forecast.build(alone)["npv"]


def test_the_franchise_ceiling_holds_the_two_together():
    """The ceiling is somebody's forecast of the whole product at peak, so it already
    contains the expansions. The base is grown into what is left of it, and the sum
    reaches the published peak rather than passing it."""
    built = forecast.build(_marketed_inputs())
    assert max(built["revenue"]) <= 1120.0 + 1e-6
    assert max(built["revenue"]) > 1100.0          # the layer is really in there


def test_an_approved_indication_adds_nothing():
    """The approved business is inside the revenue the line is grown from. Adding it
    again bottom-up would buy it twice."""
    inputs = _marketed_inputs()
    inputs["indications"][0]["approved"] = True
    assert max(forecast.build(inputs)["revenue"]) == max(
        forecast.build({**inputs, "indications": []})["revenue"])


def test_a_layer_without_a_stated_overlap_is_left_out():
    """Assuming independence is how a comorbidity expansion turns into a second
    franchise. Orforglipron's hypertension studies enrol the obese adults it already
    sells to, so the share outside the base has to be stated before anything is added."""
    inputs = _marketed_inputs(indication={"base_pool_overlap_pct": None})
    built = forecast.build(inputs)
    assert max(built["revenue"]) <= 1120.0 + 1e-6
    assert any("base_pool_overlap_pct" in n for n in built["notes"])


def test_a_fully_overlapping_layer_adds_nothing():
    """A pool wholly inside the approved business is already being sold to."""
    inputs = _marketed_inputs(indication={"base_pool_overlap_pct": 1.0})
    plain = _marketed_inputs()
    plain["indications"] = []
    assert max(forecast.build(inputs)["revenue"]) == max(
        forecast.build(plain)["revenue"])


def test_the_layer_is_risked_at_its_own_odds():
    """The marketed line is a product that sells, carried at a probability of one. An
    indication that has not read out is not, and one probability cannot stand for both."""
    def uncapped(pos):
        inputs = _marketed_inputs(indication={"pos": pos})
        inputs["scalars"].pop("revenue_ceiling_musd")
        return max(forecast.build(inputs)["revenue"])

    assert uncapped(1.0) > uncapped(0.5) > uncapped(0.1)


def test_the_other_modes_are_untouched():
    """chronic and one_time already build every indication bottom-up. Marketed mode's own
    layer there would count the same patients twice, so the only trace of the marking is
    its odds (_risk_patient_layers)."""
    inputs = _marketed_inputs(scalars={"therapy_mode": "chronic"})
    for key in ("base_revenue", "revenue_growth_pct", "revenue_ceiling_musd"):
        inputs["scalars"].pop(key)
    built = forecast.build(inputs)
    assert not any("its own pool, at" in n for n in built["notes"])
    assert [c["part"] for c in built["components"]] == ["Pediatric Crohn's disease"]


def test_a_wholly_overlapping_indication_says_so_without_a_pool():
    """An indication inside the approved business is nil whatever its prevalence, so it
    is answered before the pool is asked for. Orforglipron's hypertension, knee
    osteoarthritis and stress incontinence studies all enrol "obesity or overweight"
    patients its label already covers, and recording that is worth more than a silent
    skip that reads like missing data."""
    inputs = _marketed_inputs(indication={"base_pool_overlap_pct": 1.0,
                                          "prevalence": None, "eligible_pct": None,
                                          "penetration_peak_pct": None})
    built = forecast.build(inputs)
    assert any("adds nothing" in n for n in built["notes"])


def test_the_layer_names_the_ramp_among_the_keys_it_needs():
    """A layer is built on the pool identity, which turns a pool into patients a year
    and then needs a curve to say how quickly they arrive. Without one the engine has no
    patient series and refuses with "supply new_patients rows or the pool identity
    inputs", naming neither key and reading like a fault in the engine rather than a gap
    in the seed. Six layers carried every other key and failed exactly that way."""
    assert "ramp_midpoint_year" in IL.INDICATION_KEYS
    assert "ramp_steepness" in IL.INDICATION_KEYS


# --- a layer on a selling product modelled from patients ------------------------------

def _patient_inputs(layer: dict, marketed=True):
    """A selling product built from patients: its own business, and one more indication."""
    core = {"name": "Psoriasis", "indication_id": 1, "approved": False, "series": {},
            "scalars": {"prevalence": 500000.0, "incidence": 50000.0, "eligible_pct": 0.3,
                        "penetration_peak_pct": 0.02, "ramp_midpoint_year": 3.0,
                        "ramp_steepness": 1.0}}
    extra = {"name": "Arthritis, Psoriatic", "indication_id": 2, "approved": False,
             "series": {}, "scalars": {
                 "prevalence": 300000.0, "incidence": 30000.0, "eligible_pct": 0.3,
                 "penetration_peak_pct": 0.02, "ramp_midpoint_year": 3.0,
                 "ramp_steepness": 1.0, **layer}}
    scalars = {"therapy_mode": "chronic", "forecast_start_year": 2027,
               "forecast_years": 10, "list_price_per_patient": 0.04,
               "gross_to_net_pct": 0.5, "discontinuation_pct": 0.3, "cogs_pct": 0.17,
               "sga_pct": 0.17, "rd_pct": 0.2, "tax_rate": 0.16, "wacc": 0.09,
               "pos": 1.0}
    return {"scalars": scalars, "indications": [core, extra], "is_marketed": marketed}


def _revenue(inputs):
    return forecast.build(inputs)["revenue"]


def test_a_layer_on_a_patient_built_product_is_risked_at_its_own_odds():
    """Icotyde's psoriatic arthritis layer went into the product at full certainty and
    the gate staked it again. It is now added at (1 - overlap) x pos, as marketed mode
    adds one."""
    core_only = _patient_inputs({})
    core_only["indications"] = core_only["indications"][:1]
    base = _revenue(core_only)
    full = _revenue(_patient_inputs({}))           # unmarked: the product's business
    risked = _revenue(_patient_inputs({"base_pool_overlap_pct": 0.25, "pos": 0.5}))
    layer_full = full[-1] - base[-1]
    assert risked[-1] == pytest.approx(base[-1] + 0.375 * layer_full, rel=0.01)


def test_a_layer_with_no_pos_is_left_out_and_one_wholly_inside_adds_nothing():
    core_only = _patient_inputs({})
    core_only["indications"] = core_only["indications"][:1]
    base = _revenue(core_only)
    assert _revenue(_patient_inputs({"base_pool_overlap_pct": 0.0}))[-1] == \
        pytest.approx(base[-1])
    assert _revenue(_patient_inputs({"base_pool_overlap_pct": 1.0, "pos": 0.6}))[-1] == \
        pytest.approx(base[-1])


def _only_use(**scalars):
    """A selling product whose one use on file the research marked with an overlap."""
    one = _patient_inputs({})
    one["indications"] = [dict(one["indications"][0])]
    one["indications"][0]["scalars"] = {**one["indications"][0]["scalars"], **scalars}
    return one


def test_a_lone_use_inside_the_business_is_the_business():
    """A selling product sells something. Where nothing else is on file for it to sell, a
    pool stated as wholly inside its business is that business (Augtyro, Lipfendra)."""
    plain = _patient_inputs({})
    plain["indications"] = plain["indications"][:1]
    assert _revenue(_only_use(base_pool_overlap_pct=1.0, pos=0.0))[-1] == \
        pytest.approx(_revenue(plain)[-1])


def test_a_lone_use_outside_the_label_is_priced_at_its_odds():
    """Balversa's bladder implant is the only use its file builds, stated as wholly
    outside the label at 79% odds. The rule stood aside for a product whose every use was
    marked, so it was in Johnson & Johnson's value at certainty."""
    plain = _patient_inputs({})
    plain["indications"] = plain["indications"][:1]
    got = _revenue(_only_use(base_pool_overlap_pct=0.0, pos=0.792))
    assert got[-1] == pytest.approx(0.792 * _revenue(plain)[-1])


def test_a_product_a_company_line_carries_adds_only_what_lies_beyond_it():
    """US flu vaccine was in Sanofi's vaccines line at what the company reports, and again
    as Fluzone built from patients. Carried by a line, the product's own business is the
    line's and only a new use adds to it."""
    inside = {**_only_use(base_pool_overlap_pct=1.0), "carried_by_line": "Vaccines other"}
    assert _revenue(inside) == [0.0] * 10
    assert forecast.build(inside)["rnpv"] == 0
    layer = {"base_pool_overlap_pct": 0.0, "pos": 0.5}
    core_only = _patient_inputs({})
    core_only["indications"] = core_only["indications"][:1]
    own = _revenue(core_only)[-1]
    alone = _revenue(_patient_inputs(layer))[-1]
    carried = _revenue({**_patient_inputs(layer), "carried_by_line": "Vaccines other"})[-1]
    assert carried == pytest.approx(alone - own)


def test_a_pipeline_asset_keeps_every_indication():
    unrisked = _revenue(_patient_inputs({}, marketed=False))
    marked = _revenue(_patient_inputs({"base_pool_overlap_pct": 0.25, "pos": 0.5},
                                      marketed=False))
    assert marked[-1] == pytest.approx(unrisked[-1])


def test_a_pipeline_layer_stated_given_the_lead_is_risked_at_those_odds():
    """Relutrigine's broad DEE pool was summed at the filing's odds, certain the day the
    NDA was, though EMERALD had not read out. A layer marked with pos_given_lead is
    carried at (1 - overlap) x those odds, and the asset's own pos on top."""
    core_only = _patient_inputs({}, marketed=False)
    core_only["indications"] = core_only["indications"][:1]
    base = _revenue(core_only)
    full = _revenue(_patient_inputs({}, marketed=False))
    risked = _revenue(_patient_inputs({"base_pool_overlap_pct": 0.25,
                                       "pos_given_lead": 0.5}, marketed=False))
    assert risked[-1] == pytest.approx(base[-1] + 0.375 * (full[-1] - base[-1]), rel=0.01)
    built = forecast.build(_patient_inputs({"base_pool_overlap_pct": 0.25,
                                            "pos_given_lead": 0.5}, marketed=False))
    assert any("once the lead indication is approved" in n for n in built["notes"])


def test_a_selling_product_reads_the_odds_given_the_lead_as_its_layer_odds():
    """Once the lead is approved the odds given it are the odds, so the seed written
    before approval carries over unchanged."""
    by_pos = _revenue(_patient_inputs({"base_pool_overlap_pct": 0.25, "pos": 0.5}))
    by_lead = _revenue(_patient_inputs({"base_pool_overlap_pct": 0.25,
                                        "pos_given_lead": 0.5}))
    assert by_lead[-1] == pytest.approx(by_pos[-1])


def test_layer_pos_prefers_pos_on_a_selling_product_only():
    assert forecast.layer_pos({"pos": 0.3, "pos_given_lead": 0.5}, True) == 0.3
    assert forecast.layer_pos({"pos": 0.3, "pos_given_lead": 0.5}, False) == 0.5
    assert forecast.layer_pos({"pos": 0.3}, False) is None


def test_an_unmarked_indication_on_a_patient_built_product_is_its_business(tmp_path):
    """Lipfendra carries no label in the book, so its own approved indication read as
    unapproved and the gate staked the whole product on a safety extension."""
    _, conn = _seed(tmp_path, marketed=False)
    conn.execute("UPDATE assets SET is_marketed = 1 WHERE id = 1")
    conn.commit()
    got = IL.build(conn, 1, 7)
    assert not got["ok"] and "product's own business" in got["why"]
    A.save(conn, 1, [{"key": "base_pool_overlap_pct", "indication_id": 7, "value": 0.0,
                      "source": "t"}])
    conn.commit()
    assert IL.build(conn, 1, 7)["ok"]
    conn.close()


def test_a_layer_can_state_its_own_price():
    """Journavx is sold as a 7-day course; a neuropathy patient takes it all year. A layer
    that states its own price is priced at it, and one that states none at the product's."""
    free = _marketed_inputs()
    free["scalars"].pop("revenue_ceiling_musd")
    plain = forecast.build(free)
    dearer = _marketed_inputs(indication={"list_price_per_patient": 0.066166,
                                          "gross_to_net_pct": 0.50})
    dearer["scalars"].pop("revenue_ceiling_musd")
    without = _marketed_inputs(indication={"base_pool_overlap_pct": 1.0})
    without["scalars"].pop("revenue_ceiling_musd")
    base = forecast.build(without)["revenue"]
    layer_plain = [a - b for a, b in zip(plain["revenue"], base)]
    layer_dear = [a - b for a, b in zip(forecast.build(dearer)["revenue"], base)]
    assert layer_dear[-1] == pytest.approx(2 * layer_plain[-1], rel=0.01)


def test_the_gate_builds_a_layer_at_its_own_price(tmp_path):
    _, conn = _seed(tmp_path)
    plain = IL.build(conn, 1, 7)["peak_revenue"]
    A.save(conn, 1, [{"key": "list_price_per_patient", "indication_id": 7,
                      "value": 0.066166, "source": "t"}])
    conn.commit()
    assert IL.build(conn, 1, 7)["peak_revenue"] == pytest.approx(2 * plain, rel=0.01)
    conn.close()


def test_a_layer_on_a_patient_built_product_keeps_its_own_price_and_stopping():
    """A layer that states its own price or stopping rate is its own stock. Pooled, a
    first-line layer of a later-line cancer drug was billed one later-line course a
    patient (Nelkarmi's ALKAZAR layer at about a tenth of its own terms). The layer's
    revenue is now its own patients carried at its own persistence and price, and the
    product's own business is unchanged by it."""
    core_only = _patient_inputs({})
    core_only["indications"] = core_only["indications"][:1]
    base = _revenue(core_only)
    layer = {"base_pool_overlap_pct": 0.0, "pos": 1.0}
    pooled = forecast.build(_patient_inputs(layer))
    own = forecast.build(_patient_inputs({**layer, "net_price_per_patient": 0.1,
                                          "discontinuation_pct": 0.1}))
    # The layer's patients, recovered from the pooled build: the pool's extra stock is
    # theirs at the product's 30% stopping and 0.02 net price.
    started = pooled["patients"]["by_indication"]["Arthritis, Psoriatic"]["used"]
    stock = forecast.treated_stock(started, 0.1)
    expected = [b + s * 0.1 for b, s in zip(base, stock)]
    assert own["revenue"] == pytest.approx(expected, rel=1e-9)
    assert own["revenue"][-1] > 3 * (pooled["revenue"][-1] - base[-1])
    assert any("its own stock" in n and "90% persistence" in n for n in own["notes"])
    # The treated count is both stocks.
    assert own["patients"]["treated"][-1] == pytest.approx(
        forecast.treated_stock(_patients(core_only), 0.3)[-1] + stock[-1])


def _patients(inputs):
    return forecast.build(inputs)["patients"]["total"]


def test_a_layer_stating_only_a_price_keeps_the_products_stopping_rate():
    layer = {"base_pool_overlap_pct": 0.0, "pos": 1.0}
    core_only = _patient_inputs({})
    core_only["indications"] = core_only["indications"][:1]
    base = _revenue(core_only)
    own = forecast.build(_patient_inputs({**layer, "net_price_per_patient": 0.05}))
    started = own["patients"]["by_indication"]["Arthritis, Psoriatic"]["used"]
    expected = [b + s * 0.05 for b, s in zip(base, forecast.treated_stock(started, 0.3))]
    assert own["revenue"] == pytest.approx(expected, rel=1e-9)


def test_a_one_time_layer_is_billed_at_its_own_price():
    layer = {"base_pool_overlap_pct": 0.0, "pos": 1.0}
    inputs = _patient_inputs({**layer, "net_price_per_patient": 2.0})
    inputs["scalars"]["therapy_mode"] = "one_time"
    built = forecast.build(inputs)
    core = built["patients"]["by_indication"]["Psoriasis"]["used"]
    extra = built["patients"]["by_indication"]["Arthritis, Psoriatic"]["used"]
    assert built["revenue"] == pytest.approx(
        [c * 0.02 + e * 2.0 for c, e in zip(core, extra)], rel=1e-9)
