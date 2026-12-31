"""What a disease's ranking is allowed to rest on: endpoints that measure the disease,
products that are a choice for it, studies that are of it, and a "Most effective" that won.

The titles are sponsors' own, some shortened; the trial beside one is the case that found the
rule (docs/design/clinical-scorecard-statistics.md, section 2.2a)."""

import sqlite3

import pytest

import endpoint_aims as EA
import landscape as L
import landscape_overview as O
import landscape_score as S
from test_landscape_score import _cand, _group, _land, _row, _z


@pytest.mark.parametrize("title, disease, why", [
    # NCT00330759, NCT01345019: denosumab led breast cancer and myeloma on these.
    ("Time to the First On-Study Skeletal-Related Event (Non-inferiority)",
     "Breast Neoplasms", EA.SUPPORTIVE),
    ("Time to First On-study Skeletal Related Event (SRE)", "Multiple Myeloma", EA.SUPPORTIVE),
    ("Time to First Clinical Fracture", "Breast Neoplasms", EA.SUPPORTIVE),
    ("Bone Metastasis-free Survival", "Prostatic Neoplasms", EA.SUPPORTIVE),
    # NCT00103662: plerixafor was third in myeloma on stem cells collected.
    ("Percentage of Participants Who Achieved >= 6*10^6 CD34+ Cells/kg", "Multiple Myeloma",
     EA.SUPPORTIVE),
    # NCT05936151: retatrutide was last in obesity on this.
    ("Change From Baseline in Measured Glomerular Filtration Rate (mGFR)", "Obesity",
     EA.KIDNEY),
    # NCT05108922: donanemab was scored on plaque cleared, not on how patients did.
    ("Percentage of Participants Who Reach Complete Amyloid Plaque Clearance on Florbetapir",
     "Alzheimer Disease", EA.MARKER),
    ("Percentage of Participants With a Positive Response to Tetanus Toxoid",
     "Dermatitis, Atopic", EA.VACCINE),
    ("Change From Baseline in Number of Airway Submucosal Eosinophils Per mm^2", "Asthma",
     EA.MARKER),
    # The same measures where they are the disease, or are not that measure at all.
    ("Time to First Skeletal-Related Event", "Bone Metastases", None),
    ("Percentage of Participants With New Vertebral Fracture", "Osteoporosis", None),
    ("Change in eGFR From Baseline", "Renal Insufficiency, Chronic", None),
    ("Progression-Free Survival in EGFR Mutation Positive Participants",
     "Carcinoma, Non-Small-Cell Lung", None),
    ("Peak Eosinophil Count in Esophageal Biopsies", "Eosinophilic Esophagitis", None),
    ("Anti-Tetanus Antibody Titer", "Tetanus", None),
    ("Percentage of Participants With an ACR20 Response", "Arthritis, Rheumatoid", None),
    ("Progression Free Survival (PFS)", "Breast Neoplasms", None),
])
def test_an_endpoint_that_does_not_measure_the_disease_is_named(title, disease, why):
    assert EA.set_aside(title, disease) == why


def test_a_vaccine_keeps_its_own_antibody_response():
    title = "Antibody Titer Against Pneumococcal Serotypes"
    assert EA.set_aside(title, "Heart Failure") == EA.VACCINE
    assert EA.set_aside(title, "Heart Failure", vaccine=True) is None


def _breast():
    land = _land([_group("sre", "Time to First Skeletal-Related Event", "days",
                         [_z(1, "N1", 4.0)]),
                  _group("pct", *("Percent Change in Tumor Size", "percent change"),
                         [_z(2, "N2", 3.0)])],
                 [_cand(1, "Denosumab"), _cand(2, "Abemaciclib")])
    land["indication"] = {"name": "Breast Neoplasms", "members": ["Breast Neoplasms"]}
    return land


def test_supportive_care_is_listed_with_its_reason_and_never_ranked():
    sc = {a["name"]: a for a in S.scorecard(_breast())["assets"]}
    assert sc["Abemaciclib"]["rank"] == 1
    assert sc["Denosumab"]["placed"] is False
    assert sc["Denosumab"]["why_not"].startswith("supportive care")
    assert sc["Denosumab"]["efficacy"]["unscored_why"] == {EA.SUPPORTIVE: 1}


def test_a_product_no_longer_a_choice_here_is_not_ranked():
    land = _breast()
    land["candidates"][1]["in_use_here"] = False
    abema = next(a for a in S.scorecard(land)["assets"] if a["name"] == "Abemaciclib")
    assert abema["placed"] is False and abema["why_not"].startswith("sold for another disease")


def test_a_marketed_product_stays_while_its_label_or_a_recent_study_names_the_disease():
    old = {"status": "COMPLETED", "completion": "2008-05"}
    drug = {"is_marketed": True, "label_names_disease": False, "trials": [old]}
    day = "2026-12-29"
    assert L.in_use_here(drug, day) is False
    assert L.in_use_here({**drug, "label_names_disease": True}, day)
    assert L.in_use_here({**drug, "label_names_disease": None}, day)    # no label on file
    assert L.in_use_here({**drug, "is_marketed": False}, day)           # still in development
    assert L.in_use_here({**drug, "trials": [old, {"status": "RECRUITING"}]}, day)
    assert L.in_use_here({**drug, "trials": [{"status": "COMPLETED",
                                              "completion": "2025-02"}]}, day)


def test_the_label_is_read_across_the_two_companies_that_sell_a_product():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE assets (id INTEGER, brand_name TEXT, generic_name TEXT);
        CREATE TABLE labels (asset_id INTEGER, indications_text TEXT);
        INSERT INTO assets VALUES (1,'Tezspire','Tezepelumab-Ekko'), (2,'Tezspire',
          'Tezepelumab'), (3,'Zolinza','Vorinostat'), (4,'Nolabel','Nothingmab');
        INSERT INTO labels VALUES (1,'add-on maintenance treatment of severe asthma'),
          (3,'cutaneous T-cell lymphoma');""")
    assert L.label_reads(conn, [2, 3, 4], ["Asthma"]) == {2: True, 3: False}


def test_a_label_that_says_something_near_does_not_rule_a_drug_out():
    """MeSH names a disease its own way: a triptan's label says "migraine" and an insulin's
    "diabetes mellitus", and neither is sold for another disease."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
        CREATE TABLE assets (id INTEGER, brand_name TEXT, generic_name TEXT);
        CREATE TABLE labels (asset_id INTEGER, indications_text TEXT);
        INSERT INTO assets VALUES (1,'Imitrex','Sumatriptan'), (2,'Lantus','Insulin Glargine'),
          (3,'Cosentyx','Secukinumab');
        INSERT INTO labels VALUES (1,'acute treatment of migraine with or without aura'),
          (2,'to improve glycemic control in patients with diabetes mellitus'),
          (3,'active psoriatic arthritis and polymyalgia rheumatica');""")
    assert L.label_reads(conn, [1], ["Migraine Disorders"]) == {1: None}
    assert L.label_reads(conn, [2], ["Diabetes Mellitus, Type 2"]) == {2: None}
    assert L.label_reads(conn, [2], ["Diabetic Nephropathies"]) == {2: None}
    assert L.on_label(conn, [1, 2], ["Migraine Disorders"]) == set()
    # "Arthritis" alone is many diseases, so psoriatic arthritis is not near the rheumatoid.
    assert L.label_reads(conn, [3], ["Arthritis, Rheumatoid"]) == {3: False}


def test_a_sister_disease_under_the_same_heading_is_another_disease():
    lung, joints = ["Carcinoma, Non-Small-Cell Lung", "Lung Neoplasms"], ["Arthritis, Rheumatoid"]
    # NCT02481830: nivolumab in small cell lung cancer, filed under "Lung Cancer".
    assert L.another_disease("Lung Cancer", "Nivolumab in Relapsed Small-cell Lung Cancer", lung)
    assert not L.another_disease("Non Small Cell Lung Cancer", "A Study in NSCLC", lung)
    assert not L.another_disease("Lung Cancer", "Small Cell and Non-small Cell Lung Cancer", lung)
    assert not L.another_disease("Small Cell Lung Cancer", "", ["Small Cell Lung Carcinoma"])
    # NCT03780959: etanercept in 25 children was read as adult rheumatoid arthritis.
    assert L.another_disease("Juvenile Rheumatoid Arthritis", "Etanercept", joints)
    assert not L.another_disease("Rheumatoid Arthritis", "Etanercept", joints)


def test_a_backbone_the_control_spells_short_is_still_shared():
    """NCT04246047 (DREAMM-7): the drug's arm says Bortezomib and the control says Bor, so
    Blenrep's win was read as bortezomib's and left out."""
    cands = {1: {"name": "Belantamab mafodotin", "_names": ["Belantamab mafodotin"]},
             2: {"name": "Bortezomib", "_names": ["Bortezomib"]},
             3: {"name": "Ipilimumab", "_names": ["Ipilimumab"]}}
    idents = L.identities(cands)
    arm = "Belantamab Mafodotin + Bortezomib (Bor) + Dexamethasone (Dex)"
    assert not L.claimed_by_other(arm, "Daratumumab + Bor + Dex", 1, idents)
    assert L.claimed_by_other(arm, "Daratumumab + Dex", 1, idents)
    assert L.claimed_by_other("Belantamab + Ipilimumab", "Placebo", 1, idents)


# --- the "Most effective" card ------------------------------------------------------------
def _overview(groups, cands=None, disease="Obesity"):
    ids = {r["asset_id"] for g in groups for r in g["rows"]}
    land = _land(groups, cands or [_cand(i) for i in sorted(ids)])
    land["indication"] = {"name": disease, "members": [disease]}
    return O.overview(land)


def _card(o):
    return next((c for c in o["cards"] if c["kind"] == "efficacy"), None)


def test_the_leader_is_read_from_each_drugs_largest_trial():
    """Pembrolizumab led lung cancer on the China extension of KEYNOTE-407 (NCT03875092, 65
    people on the drug), over its own trials of several hundred."""
    o = _overview([_group("w", "Percent Change in Body Weight", "percent change", [
        _z(1, "SMALL", 20.0, n=65, n0=60), _z(1, "LARGE", 5.0, n=400, n0=400),
        _z(2, "OTHER", 9.0, n=350, n0=350)])])
    assert [(r["name"], r["nct_id"]) for r in o["ranked"]] == [("D2", "OTHER"), ("D1", "LARGE")]
    assert _card(o)["headline"].startswith("D2")


def test_a_miss_or_a_small_arm_never_leads():
    o = _overview([_group("w", "Percent Change in Body Weight", "percent change", [
        _z(1, "MISS", 1.0, n=400), _z(2, "TINY", 30.0, n=20), _z(3, "WIN", 3.0, n=200),
        _z(4, "MID", 9.0, n=70)])])
    assert [r["name"] for r in o["ranked"][:2]] == ["D3", "D4"]
    flags = {r["name"]: r["flags"] for r in o["ranked"]}
    assert "did not beat its comparator" in flags["D1"]
    assert "small arm (n=20)" in flags["D2"]
    assert "fewer than 100 people on the dose (n=70)" in flags["D4"]
    assert [r["name"] for r in o["ranked"] if r["proven"]] == ["D3", "D4"]


def test_no_drug_is_called_most_effective_where_none_beat_its_comparator():
    o = _overview([_group("w", "Percent Change in Body Weight", "percent change",
                          [_z(1, "MISS", 0.5, n=400)])])
    assert _card(o) is None and o["ranked"][0]["name"] == "D1"


def test_side_effects_and_kidney_function_are_never_the_measure_of_what_works():
    """Lupus read its winner off a count of people with side effects (NCT02185040)."""
    harm = [_row(i, f"H{i}", 5.0, n=9, n0=9, param="COUNT_OF_PARTICIPANTS") for i in (1, 2, 3)]
    kidney = [_z(i, f"K{i}", 4.0) for i in (1, 2, 3)]
    o = _overview([_group("te", "Number of Participants With TEAEs", "Participants", harm),
                   _group("gfr", "Change in Measured Glomerular Filtration Rate", "mL/min",
                          kidney),
                   _group("w", "Percent Change in Body Weight", "percent change",
                          [_z(1, "W1", 6.0, n=300)])])
    assert o["endpoint"]["key"] == "w" and _card(o)["headline"].startswith("D1")


def test_a_count_of_people_is_read_as_a_share_of_each_arm():
    rows = [_row(1, "N1", 15.0, value=44, ref=29, n=81, n0=83, param="COUNT_OF_PARTICIPANTS",
                 p="0.011", etype="Stratified difference", est=19.4, ci=(4.12, 33.42))]
    o = _overview([_group("sri", "Number of Participants Who Achieve SLE Responder Index (SRI) "
                          "(4) Response", "Participants", rows)], disease="Lupus")
    top = o["ranked"][0]
    assert top["value"] == pytest.approx(100 * 44 / 81) and top["value_text"] == "54.3"
    assert top["delta"] == pytest.approx(100 * 44 / 81 - 100 * 29 / 83)
    assert o["endpoint"]["units"] == "percentage points"
    assert top["proven"] and "posted" not in top and "tier" not in top


def test_a_measure_the_reader_asks_for_is_drawn_and_gives_no_verdict():
    groups = [_group("te", "Number of Participants With TEAEs", "Participants",
                     [_row(1, "H1", 5.0, n=200, n0=200)]),
              _group("w", "Percent Change in Body Weight", "percent change",
                     [_z(1, "W1", 6.0, n=300)])]
    land = _land(groups, [_cand(1)])
    land["indication"] = {"name": "Obesity"}
    asked = O.overview(land, "te")
    assert asked["endpoint"]["key"] == "te" and asked["ranked"] and _card(asked) is None
    assert _card(O.overview(land, "w"))


def test_the_wordings_of_one_measure_are_read_together():
    """Tirzepatide's SURMOUNT-1 says "(Primary Treatment Period)" where its diabetes trial
    says "at Week 26"; a subgroup's wording stays out, and each keeps its own key."""
    o = _overview([
        _group("w26", "Percent Change From Baseline in Body Weight at Week 26", "percent change",
               [_z(1, "DIABETES", 6.0, n=300), _z(2, "OTHER", 5.0, n=300)]),
        _group("ptp", "Percent Change From Baseline in Body Weight (Primary Treatment Period)",
               "percent change", [_z(1, "SURMOUNT", 9.0, n=600)]),
        _group("sub", "Percent Change From Baseline in Body Weight, Female Subgroup",
               "percent change", [_z(2, "SLICE", 30.0, n=900)])])
    assert o["endpoint"]["key"] == "w26"
    assert o["endpoint"]["title"] == "Percent change in body weight"
    assert [(r["name"], r["nct_id"]) for r in o["ranked"]] == [("D1", "SURMOUNT"), ("D2", "OTHER")]
    assert "own" not in o["ranked"][0]


def test_remission_a_year_in_is_not_remission_after_induction():
    """Upadacitinib's 52-week result is in people who had already responded (NCT02819635)."""
    pct = "percentage of participants"
    o = _overview([
        _group("i", "Percentage of Participants With Clinical Remission at Week 8", pct,
               [_row(1, "N1", 21.0, value=26, ref=5, n=319, n0=154, param="NUMBER", weeks=8.0),
                _row(2, "N2", 11.0, value=24, ref=13, n=868, n0=294, param="NUMBER", weeks=12.0)]),
        _group("m", "Substudy 3: Percentage of Participants Who Achieved Clinical Remission", pct,
               [_row(1, "N1", 39.6, value=51.7, ref=12.1, outcome=1, n=154, n0=149,
                     param="NUMBER", weeks=52.0)])], disease="Colitis, Ulcerative")
    assert o["endpoint"]["key"] == "i"
    assert [(r["name"], r["weeks"]) for r in o["ranked"]] == [("D1", 8.0), ("D2", 12.0)]


def test_the_measure_most_drugs_won_on_comes_before_the_one_most_posted():
    posted = [_z(i, f"P{i}", 0.5, n=200) for i in (1, 2, 3)]
    o = _overview([_group("a", "Change in Waist Circumference at Week 8", "cm", posted),
                   _group("b", "Percent Change in Body Weight at Week 72", "percent change",
                          [_z(1, "W1", 9.0, n=300)])])
    assert o["endpoint"]["key"] == "b"


def test_a_placebo_written_short_is_a_placebo():
    def arms(ref):
        return [{"group_title": t, "group_description": ""} for t in ("CC-220 0.45 mg", ref)]
    assert L.comparator(arms("PBO QD"), ["CC-220"])[1] == "placebo"
    assert L.comparator(arms("Docetaxel"), ["CC-220"])[1] == "comparator"
    assert L.comparator(arms("PBO/PBO/EW"), ["CC-220"])[1] == "comparator"
