"""Whether a document states what a reader quoted (quote_match.py). Each case is one the
book met in December 2026, or the misreading the check must still refuse."""
import quote_match as Q


def test_the_names_of_a_drug_in_any_order():
    filing = 'applications for resecabtagene autoleucel ("rese-cel"), including all trials'
    assert Q.names(filing, "rese-cel (resecabtagene autoleucel)")
    assert Q.names("islatravir 2 mg/lenacapavir 300 mg, once weekly", "islatravir/lenacapavir")
    assert Q.names("ZENDDMYA\u2122 (anitocabtagene autoleucel)", "Zenddmya (anitocabtagene autoleucel)")
    # A drug the document does not name, alone or beside one it does.
    assert not Q.names(filing, "obecabtagene autoleucel")
    assert not Q.names(filing, "rese-cel (obecabtagene autoleucel)")
    assert not Q.names(filing, "") and not Q.names("", "rese-cel")


def test_spacing_marks_and_character_codes_do_not_make_a_quote_false():
    doc = "Saphnelo&#xA0;met its primary&#160;endpoint in the Phase&nbsp;III LAVENDER trial\u2019s population."
    assert Q.states(doc, "Saphnelo met its primary endpoint in the Phase III LAVENDER trial's population")


def test_a_figure_or_a_word_that_differs_is_another_sentence():
    doc = "The hazard ratio was 0.867 and the trial did not meet its primary endpoint in 1,304 patients."
    assert Q.states(doc, "The hazard ratio was 0.867 and the trial did not meet its primary endpoint")
    assert not Q.states(doc, "The hazard ratio was 0.67 and the trial did not meet its primary endpoint")
    assert not Q.states(doc, "the trial did meet its primary endpoint in 1304 patients")
    assert Q.states(doc, "did not meet its primary endpoint in 1304 patients")


def test_an_ellipsis_needs_every_part_in_order():
    doc = "Acme is ending the programme for acmelimab, an antibody, after a futility analysis of one trial."
    assert Q.states(doc, "Acme is ending the programme for acmelimab ... after a futility analysis")
    assert not Q.states(doc, "after a futility analysis ... Acme is ending the programme for acmelimab")


def test_a_short_quote_is_no_evidence_unless_asked_for():
    assert not Q.states("approved today", "approved")
    assert Q.states("approved today", "approved", least=1)


def test_an_error_notice_is_not_the_release():
    assert Q.unreadable("Title: Target URL returned error 403: Forbidden")
    assert Q.unreadable("") and Q.unreadable(None)
    release = "Acme today announced that enrolment has started. " * 60
    assert not Q.unreadable(release)
    assert not Q.unreadable(release + "Investors were denied access. Page not found.")
