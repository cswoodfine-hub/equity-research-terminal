"""Which studies are extensions or long-term safety studies, on titles and outcomes
written in the registry's own phrasings. None of these rows is a real study: each is
modelled on a wording the book carries, with the drug's name taken out."""

import extension_studies as E
import pipeline

AE = "Number of Participants With Treatment-Emergent Adverse Events (TEAEs)"
SRI4 = "Percentage of Participants Who Achieved an SRI-4 Response at Week 52"
WEIGHT = "Relative change in body weight"


def test_a_standard_extension_title_is_one_whatever_it_measures():
    """The title alone decides these. An extension that measures efficacy from the
    parent trial's baseline is still made of the parent trial's participants."""
    titles = [
        "A Long-Term Extension Study to Learn More About the Safety of XYZ-1234",
        "Open-label Extension Study of XYZ-1234 in Adults With IgA Nephropathy",
        "Extension Trial to Evaluate the Long-term Efficacy, Safety, and Tolerability"
        " of XYZ-1234",
        "A Rollover Study for Participants Previously Enrolled in an XYZ-1234 Study",
        "XYZ-1234 Long Term Follow Up (LTFU) Study",
    ]
    for title in titles:
        assert E.cannot_carry(title, AE), title
        assert E.cannot_carry(title, WEIGHT), title
        assert E.cannot_carry(title, None), title


def test_a_long_term_title_needs_a_safety_outcome_beside_it():
    """ "Long-term" is in the title of a safety study and of a study of lasting efficacy
    alike, so the primary outcome on file is what tells them apart."""
    safety = "A Study to Learn More About the Long-Term Safety of XYZ-1234 Injections"
    lasting = "A Research Study to Look Into the Long-term Effect on Weight Loss of XYZ-1234"
    assert E.cannot_carry(safety, AE)
    assert E.cannot_carry("Long-term Safety and Efficacy Study of XYZ-1234 in CIDP",
                          "Number of participants having any AEs, SAEs and AESIs")
    assert E.cannot_carry("Long-Term Study to Assess the Safety and Tolerability of"
                          " XYZ-1234", "Long-term safety and tolerability")
    assert not E.cannot_carry(lasting, WEIGHT)
    assert not E.cannot_carry(safety, SRI4), "the outcome on file is efficacy"
    assert not E.cannot_carry(safety, None), "no outcome on file, so nothing confirms it"


def test_a_continuation_study_is_named_for_itself():
    """The disease can be long-term without the study being so."""
    assert E.cannot_carry("A Continuation Study of XYZ-1234 in Adults With COPD", AE)
    assert not E.cannot_carry(
        "A Study of XYZ-1234 in Adults With Long-Term Breathing Difficulty", SRI4)


def test_a_safety_outcome_alone_is_not_enough():
    """Only the first primary outcome is stored, and a seamless study or one with a
    safety run-in lists its safety part first. Those are the studies that carry a
    programme, so the outcome never sets one aside without the title."""
    for outcome in ("Safety Run-In: Number of Participants With Adverse Events (AE)s",
                    "Part A: Safety and Tolerability as Assessed by Number of"
                    " Participants With Adverse Events (AEs)", AE):
        assert not E.cannot_carry(
            "A Study of XYZ-1234 Plus Pomalidomide Versus Standard Therapies", outcome)
        assert not E.cannot_carry("A Study to Evaluate Safety and Efficacy of XYZ-1234",
                                  outcome)


def test_a_study_with_a_controlled_part_of_its_own_is_not_an_extension():
    """A title that names the extension period after the controlled one matches the
    standard phrasing and is a study of efficacy. The extension study of a parent trial
    that happens to say "followed by" stays an extension."""
    own = ["A 52-Week Study Evaluating the Efficacy and Safety of XYZ-1234 in"
           " Participants With VEXAS Followed by Open-Label Extension (OLE) Period",
           "24 Weeks Double-blind Randomized Placebo-controlled Trial of XYZ-1234"
           " Followed by Optional 3 Years Open-label Extension",
           "Phase 2 and 3 Placebo Controlled & Long-term Extension Study of XYZ-1234"]
    for title in own:
        assert E.is_follow_up(title) and E.has_own_part(title), title
        assert not E.cannot_carry(title, SRI4), title
    parent = ("A Randomized, Double-blind 2-arm, Followed by an Open-label 1-arm,"
              " PARENT Extension Study to Assess the Long-term Safety of XYZ-1234")
    assert not E.has_own_part(parent) and E.cannot_carry(parent, AE)


def test_a_plain_or_missing_title_is_counted():
    for title in ("A Study of XYZ-1234 in Adults With Systemic Lupus Erythematosus",
                  "XYZ-1234 Versus Placebo in Refractory Chronic Cough - China Extension",
                  "", None):
        assert not E.cannot_carry(title, SRI4), title
        assert not E.cannot_carry(title, None), title


def test_the_pipeline_flag_is_the_same_title_rule():
    """One rule for a follow-up title, read by the Pipeline tab's flag and by the hold."""
    assert pipeline.is_follow_up is E.is_follow_up


# --- a plain safety study, and what cannot be a gate (2026-12-28) -------------------------
def test_a_study_that_sets_out_only_to_count_harm_is_a_safety_study():
    """GSK's NCT07221188 was priced as efimosfermin's Phase 3 gate, five days ahead of
    the study of fibrosis. Title and outcome together: either alone takes in studies
    that do ask whether the drug works."""
    safety = [("A Clinical Study to Investigate the Safety and Tolerability of XYZ-1234"
               " Injection in Participants With Steatohepatitis", AE),
              ("Open-Label Safety Study of XYZ-1234 in Subjects With Fibromyalgia",
               "Long-term Safety"),
              ("Study of the Safety of a 21-valent Vaccine in Healthy Infants",
               "Presence of any immediate adverse events (AEs)")]
    for title, outcome in safety:
        assert E.is_safety_study(title, outcome), title
        assert E.not_registrational(title, outcome) and not E.cannot_carry(title, outcome)
    asks_more = [
        # Efficacy, a comparison, an immune response or drug levels in the title.
        ("A Phase 3 Study to Assess Efficacy Safety and Tolerability of XYZ-1234", AE),
        ("A Study to Investigate the Safety and Efficacy of XYZ-1234 Compared With Placebo",
         "Number of participants with adverse events (AEs)"),
        ("Study of the Safety and Immunogenicity of Catch-up Vaccination With XYZ-1234", AE),
        ("A Study to Assess Adverse Events and Change in Disease Activity of XYZ-1234", AE),
        # A safety title over an outcome that is efficacy, or one part of a larger study.
        ("A Safety and Tolerability Study of XYZ-1234", SRI4),
        ("A Safety, Tolerability Study of XYZ-1234",
         "Part A: Safety and Tolerability as Assessed by Number of Participants With "
         "Adverse Events (AEs)"),
        ("A Safety Study of XYZ-1234", "Safety Run-In: Number of Participants With Adverse "
                                       "Events"),
        ("A Safety Study of XYZ-1234", "Incidence of Dose-Limiting Toxicities (DLTs)"),
        ("A Safety Study of XYZ-1234", None), (None, AE)]
    for title, outcome in asks_more:
        assert not E.is_safety_study(title, outcome), (title, outcome)


def test_what_cannot_be_a_gate_is_an_extension_or_a_safety_study_and_nothing_looser():
    assert E.not_registrational("A Long-Term Extension Study of XYZ-1234", SRI4)
    assert E.not_registrational("Evaluation of the Long-term Safety and Effectiveness of "
                                "XYZ-1234", AE)
    # A long-term study of efficacy, and a controlled study with an extension period.
    assert not E.not_registrational("A Study to Learn More About the Effects and Long-Term "
                                    "Safety of XYZ-1234", SRI4)
    assert not E.not_registrational(
        "24 Weeks Double-blind Randomized Placebo-controlled Trial of XYZ-1234 Followed by "
        "Optional 3 Years Open-label Extension", SRI4)
    assert not E.not_registrational("A Study of XYZ-1234 in Adults", None)
