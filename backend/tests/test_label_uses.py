"""A US label's uses, read by the headings the label itself gives them."""
import label_uses

OPDIVO = ("1 INDICATIONS AND USAGE 1.1 Unresectable or Metastatic Melanoma OPDIVO, as a single agent or in combination with "
          "ipilimumab, is indicated for the treatment of adult patients with unresectable or metastatic melanoma. "
          "1.2 Adjuvant Treatment of Melanoma OPDIVO is indicated for the adjuvant treatment of adults with melanoma [see "
          "Clinical Studies (14.2)]. Limitations of Use: not with X. "
          "1.3 Metastatic Non-Small Cell Lung Cancer (NSCLC) \u2022 OPDIVO, in combination with ipilimumab, is indicated for one. "
          "\u2022 OPDIVO is indicated for another.")


def test_a_numbered_label_gives_its_own_headings_in_order():
    got = label_uses.uses(OPDIVO, ("Opdivo", "nivolumab"))
    assert [u["title"] for u in got] == ["Unresectable or Metastatic Melanoma", "Adjuvant Treatment of Melanoma",
                                         "Metastatic Non-Small Cell Lung Cancer (NSCLC)"]
    assert got[1]["words"] == "OPDIVO is indicated for the adjuvant treatment of adults with melanoma."
    assert got[2]["words"].count("\u2022") == 2


def test_a_label_with_no_numbered_uses_is_one_use_with_no_name():
    got = label_uses.uses("1 INDICATIONS AND USAGE CAMZYOS is a cardiac myosin inhibitor indicated for the treatment of adults with "
                          "symptomatic obstructive hypertrophic cardiomyopathy.", ("Camzyos", "mavacamten"))
    assert got == ({"title": None, "words": "Adults with symptomatic obstructive hypertrophic cardiomyopathy."},)


def test_no_label_gives_no_uses():
    assert label_uses.uses("", ("X",)) == () and label_uses.uses(None, ("X",)) == ()


def test_long_wording_is_cut_at_a_sentence():
    said = label_uses.uses("1.1 Asthma DRUGA is indicated for asthma. " + "It helps many people with asthma breathe. " * 60, ("Druga",))[0]["words"]
    assert len(said) <= label_uses.WORDS and said.endswith(".")


def test_a_label_filed_twice_is_read_once():
    once = "ACME is a vaccine indicated for prevention of herpes zoster in adults aged 50 years and older."
    got = label_uses.uses(f"{once} {once} 1 INDICATIONS", ("Acme",))
    assert len(got) == 1 and got[0]["words"] == "Prevention of herpes zoster in adults aged 50 years and older."


def test_a_label_told_twice_keeps_every_use():
    told = ("to reduce the risk of cardiovascular death and hospitalization for heart failure in adults with heart failure. "
            "to reduce the risk of decline in chronic kidney disease. as an adjunct to diet and exercise in type 2 diabetes. ")
    got = label_uses.uses(f"1 INDICATIONS AND USAGE ACME is indicated: {told}ACME is an SGLT2 inhibitor indicated: {told}", ("Acme",))
    assert got[0]["words"].lower() == told.strip()


def test_two_lists_of_the_same_uses_are_one_list():
    got = label_uses.uses("ACME is indicated for: \u2022 Management of one pain \u2022 Management of another pain ACME is indicated for: "
                          "\u2022One pain (1) \u2022Another pain (1)", ("Acme",))
    assert got[0]["words"].count("\u2022") == 2 and "ACME" not in got[0]["words"]


def test_two_uses_that_open_alike_are_both_kept():
    open_ = "in adult and pediatric patients, including neonates, as "
    got = label_uses.uses(f"ACME is indicated {open_}a replacement therapy in hypothyroidism. ACME is indicated {open_}an adjunct "
                          "to surgery in thyroid cancer.", ("Acme",))
    assert "hypothyroidism" in got[0]["words"] and "thyroid cancer" in got[0]["words"]
