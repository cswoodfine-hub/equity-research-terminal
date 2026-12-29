"""An acquisition agreed and not completed, stated wherever the asset is valued.

Vertex's valuation holds Palsonify, and Vertex had not completed its acquisition of
Crinetics: an 8-K Item 1.01 is a deal agreed, an Item 2.01 a deal done, and only the
first had been filed. Keeping the product in the acquirer's book was a deliberate
choice, so the notes say so rather than letting it pass as owned.
"""

import forecast_note
import pending_acquisitions as P

_HEADER = "acquirer,asset,target,announced,terms,basis\n"
_ROW = ("VRTX,Palsonify,Crinetics Pharmaceuticals,2026-07-06,"
        "\"$85.00 a share in cash\",an Item 1.01 and no Item 2.01\n")


def _file(tmp_path):
    f = tmp_path / "pending.csv"
    f.write_text(_HEADER + _ROW)
    return f


def test_the_deal_is_found_by_acquirer_and_by_asset(tmp_path):
    f = _file(tmp_path)
    assert [r["asset"] for r in P.for_company("vrtx", f)] == ["Palsonify"]
    assert P.for_asset("VRTX", "palsonify", f)["target"] == "Crinetics Pharmaceuticals"
    assert P.for_asset("VRTX", "Trikafta", f) is None
    assert P.for_company("NVS", f) == []


def test_the_sentence_says_the_deal_is_held_at_its_price(tmp_path):
    """Until 2026-12-04 the value counted an asset the company had not bought, without the
    price it agreed to pay. Since deal step 6 it counts both, the asset in and the price
    off, and states the value without the deal beside it, and the sentence says which."""
    said = P.sentence(P.for_asset("VRTX", "Palsonify", _file(tmp_path)), "Vertex")
    assert "has not completed its acquisition of Crinetics Pharmaceuticals" in said
    assert "holds the deal at its price on both sides" in said
    assert "is stated beside it" in said


def test_the_note_states_the_deal_first_on_both_pages():
    """It decides whether the asset is the company's at all, so it comes before anything
    the model says about value, and it is shown even before the asset has a model."""
    line = "Palsonify is held in Vertex's book, but ..."
    no_model = forecast_note.write({"ok": False, "name": "Palsonify",
                                    "missing": ["base_revenue"],
                                    "pending_acquisitions": [line]})
    assert no_model["body"][0] == line
    company = forecast_note.write_company({"ok": False, "pending_acquisitions": [line]})
    assert company["body"] == [line]


def test_a_company_reads_by_its_name_in_a_sentence():
    assert P.short_name("Vertex Pharmaceuticals Inc") == "Vertex"
    assert P.short_name("Eli Lilly and Company") == "Eli Lilly"
    assert P.short_name("Novartis AG") == "Novartis"
    assert P.short_name("Novo Nordisk A/S") == "Novo Nordisk"
    assert P.short_name("Merck & Co Inc") == "Merck"
    assert P.short_name("Johnson & Johnson") == "Johnson & Johnson"
    assert P.short_name("Roche Holding AG") == "Roche"
    assert P.short_name("uniQure N.V.") == "uniQure"


def test_a_name_that_is_an_ordinary_word_keeps_its_trade():
    """"United leads at 70" does not say which company does."""
    assert P.short_name("United Therapeutics Corporation") == "United Therapeutics"
    assert P.short_name("Structure Therapeutics Inc.") == "Structure Therapeutics"
    assert P.short_name("Fate Therapeutics, Inc.") == "Fate Therapeutics"
    assert P.short_name("Summit Therapeutics Inc") == "Summit"


def test_the_shipped_register_cites_the_filing_that_proves_the_deal_is_open():
    """Every row says the target has filed no Item 2.01, because the target's closing 8-K
    is the one that settles it. Empty is allowed: it is the normal state."""
    for e in P.rows():
        if e.get("target_cik"):
            assert "1.01" in e["basis"] and "Item 2.01" in e["basis"], e["asset"]
        else:
            # A private target files no 8-K at all (Halia, 2026-12-10): the row must say
            # so, since the closing watcher can only read a filer's list.
            assert "private" in e["basis"] and "acquirer" in e["basis"], e["asset"]
        assert e["target"] in e["basis"], e["asset"]
        assert e["terms"] and e["announced"], e["asset"]


def test_a_closed_deal_is_not_carried_as_open():
    """Crinetics filed its closing 8-K with Item 2.01 on 2026-09-01 (0001140361-26-035195).
    Vertex filed none, which is how Palsonify was once carried here as pending."""
    assert not P.for_asset("VRTX", "Palsonify")
