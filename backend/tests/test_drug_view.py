"""The drug card's words and figures (frontend/drug_view.py).

What can go wrong: a peak under the one the chart draws, a year shown where the day is known,
an unknown printed as a figure, a link that is not a web address, a label printed twice, or a
name on the page opening another drug.
"""

import datetime as dt
import pathlib
import sys

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import drug_view as DV  # noqa: E402

TODAY = dt.date(2026, 12, 29)


def _drug(**kw):
    return {"id": 1, "name": "Acme", "generic": "acmetide", "names": ["Acme", "acmetide"], "shared": [],
            "marketed": True, "modality": "peptide", "route": ["SUBCUTANEOUS"], "mechanism": [], "diseases": [],
            "diseasesAll": 0, "rivals": [], "studies": {}, "inputs": [], "news": [], "protection": {},
            "access": {}, "warning": "", "label": None, "sales": None, **kw}


def _model(**kw):
    return {"asset_id": 1, "per_share": 9.6, "years": [2026, 2027], "revenue_share": [3900.0, 3400.0], **kw}


def _tiles(drug, model, figs=None, guard=None):
    sold = DV._sales(drug.get("sales"), model, "USD")
    return {t[1]: t[0] for t in DV._tiles(drug, model, {}, figs or {}, 100.0, guard or {"until": "", "gone": False}, 2025, sold)}


def test_a_drug_past_its_peak_shows_the_peak_it_reported():
    drug = _drug(sales={"unit": "USD", "years": [[2022, 7400.0], [2024, 5300.0], [2025, 4300.0]]})
    tiles = _tiles(drug, _model(), {"sales": ["$2.0bn", "As reported"], "peak": ["$3.9bn", "2026, our forecast"]})
    assert tiles["peak sales, 2022"] == "$7.4bn" and "peak sales, 2026" not in tiles
    assert tiles["2025 on 2024"].endswith("19%") and tiles["2025 on 2024"][0] == DV.IV.MINUS


def test_a_drug_still_growing_shows_the_forecasts_peak():
    drug = _drug(sales={"unit": "USD", "years": [[2024, 1000.0], [2025, 2000.0]]})
    tiles = _tiles(drug, _model(), {"sales": ["$2.0bn", "As reported"], "peak": ["$3.9bn", "2026, our forecast"]})
    assert tiles["peak sales, 2026"] == "$3.9bn"
    assert tiles["2025 on 2024"] == "+100%"


def test_a_drug_with_nothing_on_file_shows_no_figure():
    assert _tiles(_drug(), {}) == {}
    assert DV._sales(None, None, "USD") is None


def test_a_forecast_in_another_currency_is_not_drawn_on_the_reported_line():
    sold = DV._sales({"unit": "DKK", "years": [[2025, 10.0]]}, _model(), "USD")
    assert sold["ahead"] == [] and sold["past"] == [[2025, 10.0]]


def test_a_copy_not_licensed_is_not_called_approved():
    said = lambda status: DV._guard({"copy": {"status": status, "kind": "biosimilar"}}, {}, {}, None, 2026)["lines"][0]
    assert said("none licensed")[:2] == ["ok", "No copy on file as selling"]
    assert said("licensed, not launched")[1] == "Biosimilar approved, not selling"
    assert said("on the market")[0] == "bad"


def test_only_a_web_address_is_a_link():
    assert DV._safe("https://example.com/a") == "https://example.com/a"
    assert not DV._safe("javascript:alert(1)")


def test_a_label_filed_twice_is_printed_once():
    once = "ACME is a vaccine indicated for prevention of herpes zoster in adults aged 50 years and older."
    assert DV._once(f"{once} {once} 1 INDICATIONS") == once
    assert DV._once(once) == once and DV._once(None) == ""


def test_a_name_opens_its_own_drug():
    drugs = {"1": _drug(), "2": _drug(id=2, name="Bcme", generic="bcmetide", names=["Bcme", "bcmetide"])}
    find = DV.find(drugs, {1})
    assert find("Bcme", None) == "2" and find("anything", 1) == "1"
    assert not find("Nothing we hold", None)


def test_the_page_carries_a_card_only_for_the_drugs_it_names():
    page = {"assets": {"marketed": [{"name": "Acme"}], "pipeline": []}, "next": [], "loe": []}
    read = {"drugs": {"1": _drug(), "2": _drug(id=2, name="Bcme", names=["Bcme"])}}
    held = {"marketed": {"rows": [{"name": "Acme", "asset_id": 1, "value": 9.6}]}, "pipeline": {"rows": []}}
    cards = DV.cards(read, {}, page, held, {}, 2025, [], "USD", 100.0, TODAY)
    assert set(cards) == {"1"} and page["assets"]["marketed"][0]["drug"] == "1"
    assert cards["1"]["line"] == "Acmetide, a peptide, injected under the skin"
    assert cards["1"]["label"] is None and cards["1"]["sales"] is None


def test_a_page_with_no_read_opens_no_cards():
    page = {"assets": {"marketed": [{"name": "Acme"}], "pipeline": []}, "next": [], "loe": []}
    assert DV.cards(None, {}, page, {}, {}, 2025, [], "USD", 100.0, TODAY) == {}
    assert not page["assets"]["marketed"][0].get("drug")
