"""parse_studies runs against a saved CTGov fixture, no network."""

import json
from pathlib import Path

from fetchers.trials_ctgov import normalize_phase, parse_studies

FIXTURE = Path(__file__).parent / "fixtures" / "ctgov_studies.json"


def test_normalize_phase():
    assert normalize_phase(["PHASE1"]) == "Phase 1"
    assert normalize_phase(["EARLY_PHASE1"]) == "Phase 1"
    assert normalize_phase(["PHASE1", "PHASE2"]) == "Phase 1/2"
    assert normalize_phase(["PHASE2", "PHASE3"]) == "Phase 2/3"
    assert normalize_phase(["PHASE4"]) == "Phase 4"
    assert normalize_phase(["NA"]) is None
    assert normalize_phase([]) is None


def test_parse_studies_filters_and_normalises():
    payload = json.loads(FIXTURE.read_text())
    rows = parse_studies(payload)

    # 7 studies in, NA-phase and non-drug studies dropped -> 5 kept.
    assert len(rows) == 5
    by_phase = {r["phase"] for r in rows}
    assert by_phase == {"Phase 1", "Phase 1/2", "Phase 2", "Phase 3", "Phase 4"}

    # Every kept row has an nct_id, a humanised status, and at least one drug.
    for r in rows:
        assert r["nct_id"].startswith("NCT")
        assert r["overall_status"][0].isupper() and r["overall_status"].islower() is False
        assert r["interventions"]
        assert isinstance(r["conditions"], list)

    # Status is humanised, not the raw enum.
    statuses = {r["overall_status"] for r in rows}
    assert "Active not recruiting" in statuses or "Recruiting" in statuses
    assert not any("_" in s for s in statuses)


# --- the trial somebody else runs with your molecule ------------------------

from fetchers.trials_ctgov import _is_our_collaboration  # noqa: E402
import trial_mapping  # noqa: E402

_NOVARTIS = trial_mapping.normalise("Novartis Pharmaceuticals")
# (normalised asset name, asset id), as trial_mapping._asset_names returns them.
_NVS_ASSETS = [("inclisiran", 20), ("leqvio", 20), ("ribociclib", 21)]


def _study(nct="NCT03705234", lead="University of Oxford",
           collaborators=("The TIMI Study Group", "Novartis Pharmaceuticals"),
           interventions=("Inclisiran", "Placebo"),
           phases=("PHASE3",), enrollment=16124):
    """ORION-4 as the registry actually files it, by default."""
    return {"protocolSection": {
        "identificationModule": {"nctId": nct},
        "sponsorCollaboratorsModule": {
            "leadSponsor": {"name": lead},
            "collaborators": [{"name": n} for n in collaborators]},
        "designModule": {"phases": list(phases),
                         "enrollmentInfo": {"count": enrollment}},
        "armsInterventionsModule": {
            "interventions": [{"name": n} for n in interventions]}}}


def test_an_academic_trial_of_your_own_molecule_is_yours():
    """ORION-4: 16,124 participants of inclisiran with major adverse cardiovascular
    events as its primary endpoint, led by the University of Oxford with Novartis a
    collaborator. The lead-sponsor query cannot see it, so the book held no row for it
    at all while pricing a smaller Novartis-led study in the same setting as Leqvio's
    gate."""
    assert _is_our_collaboration(_study(), _NOVARTIS, _NVS_ASSETS, set()) is True


def test_somebody_elses_molecule_is_not_yours():
    """The test that keeps query.spons usable. A company is named on studies of other
    people's medicines it supplied or part-funded, and those are not its programmes."""
    other = _study(interventions=("Evolocumab", "Placebo"))
    assert _is_our_collaboration(other, _NOVARTIS, _NVS_ASSETS, set()) is False


def test_a_loose_sponsor_match_is_not_a_collaboration():
    """query.spons matches the sponsor fields loosely, so the company has to be named
    rather than merely returned."""
    not_named = _study(collaborators=("The TIMI Study Group",))
    assert _is_our_collaboration(not_named, _NOVARTIS, _NVS_ASSETS, set()) is False


def test_the_company_leading_its_own_study_is_left_to_the_first_pass():
    """A company is sometimes listed as its own collaborator. The lead-sponsor query
    runs first and owns those, or the study would arrive twice."""
    own = _study(lead="Novartis Pharmaceuticals",
                 collaborators=("Novartis Pharmaceuticals",))
    assert _is_our_collaboration(own, _NOVARTIS, _NVS_ASSETS, set()) is False


def test_a_study_already_in_hand_is_not_taken_twice():
    assert _is_our_collaboration(_study(), _NOVARTIS, _NVS_ASSETS,
                                 {"NCT03705234"}) is False


def test_a_company_with_no_assets_yet_claims_nothing():
    """A brand-new ticker on its first refresh has no assets to match against, and must
    not therefore claim every study it is named on."""
    assert _is_our_collaboration(_study(), _NOVARTIS, [], set()) is False


def test_a_study_with_no_id_is_refused():
    broken = _study()
    broken["protocolSection"]["identificationModule"] = {}
    assert _is_our_collaboration(broken, _NOVARTIS, _NVS_ASSETS, set()) is False


def test_the_collaborators_are_asked_for():
    """The predicate reads the collaborator list, so the fetch has to request it."""
    from fetchers.trials_ctgov import FIELDS
    assert "protocolSection.sponsorCollaboratorsModule.collaborators" in FIELDS


def test_an_investigator_study_with_a_marketed_drug_is_not_a_programme():
    """The test that makes the rule usable. Matching on the molecule alone returns 1,659
    studies the book does not hold, and they are overwhelmingly academics running their
    own trial with an approved medicine: 225 name pembrolizumab, 113 nivolumab, 81
    durvalumab. Scale is what separates a registrational or pragmatic outcomes trial from
    investigator-initiated work."""
    small = _study(interventions=("Inclisiran", "Placebo"), phases=("PHASE2",),
                   enrollment=60)
    assert _is_our_collaboration(small, _NOVARTIS, _NVS_ASSETS, set()) is False


def test_a_late_phase_study_below_the_size_is_not_taken():
    assert _is_our_collaboration(_study(enrollment=999), _NOVARTIS, _NVS_ASSETS,
                                 set()) is False
    assert _is_our_collaboration(_study(enrollment=1000), _NOVARTIS, _NVS_ASSETS,
                                 set()) is True


def test_a_large_early_phase_study_is_not_taken():
    """Size without a late phase is a platform or a registry, not a gate."""
    assert _is_our_collaboration(_study(phases=("PHASE1",), enrollment=5000),
                                 _NOVARTIS, _NVS_ASSETS, set()) is False


def test_a_study_with_no_design_block_is_refused_rather_than_assumed():
    bare = _study()
    del bare["protocolSection"]["designModule"]
    assert _is_our_collaboration(bare, _NOVARTIS, _NVS_ASSETS, set()) is False


def test_a_phase_two_three_study_qualifies_on_its_phase_three_half():
    """The registry files an adaptive late-stage study as both, and the book reads that
    as a Phase 3 gate elsewhere (forecast_view._LAYER_GATE_PHASES). Recorded because
    the rule says "Phase 3 or 4" and this is the case where that is not a string
    comparison."""
    both = _study(phases=("PHASE2", "PHASE3"), enrollment=2250)
    assert _is_our_collaboration(both, _NOVARTIS, _NVS_ASSETS, set()) is True
    only_two = _study(phases=("PHASE2",), enrollment=2250)
    assert _is_our_collaboration(only_two, _NOVARTIS, _NVS_ASSETS, set()) is False


# --- a study that is not the company's programme ------------------------------

def test_a_study_named_not_ours_is_skipped_and_cannot_return(tmp_path):
    """ASCEND matched Bayer only because Bayer owns a product of aspirin. Oxford leads it,
    Bayer is one of nine collaborators, and its primary completed in 2018. Who sponsors
    cannot be the test, because Oxford sponsors ORION-4 too; whose programme it is, is."""
    from fetchers import trials_ctgov as T
    f = tmp_path / "not_ours.csv"
    f.write_text("ticker,nct_id,basis\nBAYN,NCT00135226,an academic trial of a generic\n")
    assert T.not_our_trials("BAYN", f) == {"NCT00135226"}
    assert T.not_our_trials("bayn", f) == {"NCT00135226"}
    assert T.not_our_trials("NVS", f) == set()


def test_the_shipped_exclusions_name_a_basis_and_a_registry_record():
    from fetchers import trials_ctgov as T
    import csv as _csv
    with open(T.NOT_OUR_TRIALS_CSV, newline="", encoding="utf-8") as handle:
        rows = list(_csv.DictReader(l for l in handle if not l.lstrip().startswith("#")))
    assert rows, "the file is empty"
    for r in rows:
        assert r["nct_id"].startswith("NCT"), r
        assert "clinicaltrials.gov/study/" + r["nct_id"] in r["basis"], r["nct_id"]
        assert len(r["basis"]) > 80, r["nct_id"]


def test_a_studys_own_name_is_kept_and_a_study_without_one_holds_none():
    """A release names a study by the registry's acronym (TroFuse-015, VOLGA), and a
    posted result is tied to its study by that name. The saved payload predates the
    field, so the acronym is set on one study here as the registry returns it."""
    from fetchers.trials_ctgov import FIELDS
    assert "protocolSection.identificationModule.acronym" in FIELDS
    payload = json.loads(FIXTURE.read_text())
    payload["studies"][3]["protocolSection"]["identificationModule"]["acronym"] = " ATTAIN-2 "
    rows = {r["nct_id"]: r for r in parse_studies(payload)}
    assert rows["NCT06972472"]["acronym"] == "ATTAIN-2"
    assert rows["NCT07545590"]["acronym"] is None


def test_a_study_that_left_the_active_pull_is_read_again_by_its_id(tmp_path, monkeypatch):
    # 2026-12-09: four pelacarsen studies terminated in October still read "Active not
    # recruiting" here, because the pull asks for running studies only.
    import io
    import urllib.parse
    import db
    from fetchers import trials_ctgov as T
    path = str(tmp_path / "t.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'NVS', 'Novartis')")
    for nct, status in (("NCT1", "Active not recruiting"), ("NCT2", "Recruiting"),
                        ("NCT3", "Completed")):
        conn.execute("INSERT INTO trials (nct_id, sponsor_company_id, phase, overall_status)"
                     " VALUES (?, 1, 'Phase 3', ?)", (nct, status))
    conn.commit()
    conn.close()
    asked = []

    def fake(request, timeout=None):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(request.full_url).query)
        asked.append(q["filter.ids"][0])
        body = {"studies": [{"protocolSection": {"identificationModule": {"nctId": "NCT1"},
                                                 "statusModule": {"overallStatus": "TERMINATED"}}}]}
        return io.BytesIO(json.dumps(body).encode())
    monkeypatch.setattr(T.urllib.request, "urlopen", fake)
    monkeypatch.setattr(T.time, "sleep", lambda s: None)
    monkeypatch.setattr(T, "pinned_studies", lambda ticker, path=None: [])
    f = T.TrialsFetcher("NVS", path)
    got = f._left_the_pull({"NCT2"})        # NCT2 came back in the active pull
    assert asked == ["NCT1"]                # the running one that did not; never NCT3
    assert [s["protocolSection"]["identificationModule"]["nctId"] for s in got] == ["NCT1"]
    assert T._humanize_status(got[0]["protocolSection"]["statusModule"]["overallStatus"]) \
        == "Terminated"


def test_a_partner_led_study_of_the_companys_drug_is_kept_and_nothing_else():
    # 2026-12-09: Akeso, RemeGen, Hansoh, Daiichi Sankyo and Kelun lead the pivotal
    # studies of drugs licensed to Summit, Vor, GSK, AstraZeneca and Merck.
    from fetchers import trials_ctgov as T
    names = [("ivonescimab", 1), ("ak112 injection", 1)]

    def study(nct, lead, drug):
        return {"protocolSection": {
            "identificationModule": {"nctId": nct},
            "sponsorCollaboratorsModule": {"leadSponsor": {"name": lead}},
            "armsInterventionsModule": {"interventions": [{"name": drug}]}}}
    akeso = T.trial_mapping.normalise("Akeso")
    assert T._is_partner_study(study("N1", "Akeso", "AK112 Injection"), akeso, names, set())
    assert T._is_partner_study(study("N2", "Akeso", "Ivonescimab"), akeso, names, set())
    # The partner's own other drug, another sponsor, or a study already in hand: no.
    assert not T._is_partner_study(study("N3", "Akeso", "Cadonilimab"), akeso, names, set())
    assert not T._is_partner_study(study("N4", "Fudan University", "Ivonescimab"), akeso,
                                   names, set())
    assert not T._is_partner_study(study("N1", "Akeso", "AK112 Injection"), akeso, names,
                                   {"N1"})
    rows = T.partner_rows("SMMT")
    assert rows and rows[0]["partner"] == "Akeso"
    rollover = study("N5", "Akeso", "Ivonescimab")
    rollover["protocolSection"]["identificationModule"]["briefTitle"] = \
        "A Study to Provide Continued Access to the Study Drug"
    assert not T._is_partner_study(rollover, akeso, names, set())


def test_a_partner_study_completed_lately_is_kept_and_an_old_one_is_not():
    from fetchers import trials_ctgov as T

    def study(status, done):
        return {"protocolSection": {"statusModule": {
            "overallStatus": status, "primaryCompletionDateStruct": {"date": done}}}}
    assert T._recent_or_running(study("RECRUITING", None), "2026-06-12")
    assert T._recent_or_running(study("COMPLETED", "2026-08"), "2026-06-12")
    assert not T._recent_or_running(study("COMPLETED", "2025-11-03"), "2026-06-12")
    assert not T._recent_or_running(study("COMPLETED", None), "2026-06-12")



def test_a_pinned_study_is_read_by_id_whoever_leads_it(tmp_path, monkeypatch):
    """ATOMIC is NCI-led and DESTINY-Breast05 a partner's study completed long ago: neither
    query reaches them, and the pin in data/trial_asset_map.csv has them read by id."""
    import io
    import urllib.parse
    import db
    from fetchers import trials_ctgov as T
    assert "NCT02912559" in T.pinned_studies("ROG") and "NCT04622319" in T.pinned_studies("AZN")
    path = str(tmp_path / "t.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'ROG', 'Roche')")
    conn.commit()
    conn.close()
    asked = []

    def fake(request, timeout=None):
        asked.append(urllib.parse.parse_qs(urllib.parse.urlparse(request.full_url).query)["filter.ids"][0])
        return io.BytesIO(json.dumps({"studies": []}).encode())
    monkeypatch.setattr(T.urllib.request, "urlopen", fake)
    monkeypatch.setattr(T.time, "sleep", lambda s: None)
    monkeypatch.setattr(T, "pinned_studies", lambda ticker, path=None: ["NCT02912559"])
    T.TrialsFetcher("ROG", path)._left_the_pull(set())
    assert asked == ["NCT02912559"]
