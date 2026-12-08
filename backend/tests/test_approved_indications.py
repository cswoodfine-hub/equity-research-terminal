

def test_the_population_a_study_enrolled_is_not_an_indication():
    """Tyvaso's PH-ILD indication is followed by the pivotal study's population, which
    names idiopathic pulmonary fibrosis: that sentence must not approve IPF."""
    import approved_indications as A
    label = ("Pulmonary hypertension associated with interstitial lung disease (PH-ILD; WHO "
             "Group 3) to improve exercise ability. The study establishing effectiveness "
             "predominately included patients with etiologies of idiopathic interstitial "
             "pneumonia (IIP) (45%) inclusive of idiopathic pulmonary fibrosis (IPF), "
             "combined pulmonary fibrosis and emphysema (CPFE) (25%).")
    text = A.covered_text(label)
    assert "interstitial lung disease" in text
    assert "idiopathic pulmonary fibrosis" not in text
