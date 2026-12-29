"""The Comps tab's Streamlit side: what each part of the board is cut from, what a slow or a
failed read costs, what the frame may ask for, and what the tab falls back to. Offline, with
the API's answers stood in, but for the last tests, which open the app on a running API."""

from __future__ import annotations

import copy
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
sys.path.insert(0, str(FRONTEND))

import comps_tab_page as page             # noqa: E402
import comps_tab_view as view             # noqa: E402
from components import compsboard, compsval        # noqa: E402

PAYLOAD = json.loads((FRONTEND / "tests" / "compsval" / "fixture_payload.json").read_text())
CARD = json.loads((ROOT / "backend/tests/fixtures/company_score/sample_scorecard.json").read_text())


def whole() -> dict:
    return copy.deepcopy({**PAYLOAD, "scorecard": CARD})


def scored_drug(n, rank, **over):
    return {"asset_id": n, "name": f"Drug {n}", "ticker": "AAA", "stage": "Phase 3", "boxed": False,
            "overall": 70.5, "rank": rank, "rank_range": [1, 2], "placed": rank is not None,
            "efficacy": {"score": 80, "lines": ["Won 1 of 1."]}, "evidence": {"score": 60},
            "safety": {"score": 50, "lines": ["No difference."], "read_with_care": None},
            "regimen": {"participants": 100, "dose": "5 mg", "purpose": "long text"},
            "trials_with_results": 2, "why_not": None if rank else "supportive care", "long": "not drawn", **over}


ANSWERS = {
    "/indications": [{"id": 7, "name": "Asthma", "companies": 3, "tickers": ["AAA"], "areas": ["x"]},
                     {"id": 8, "name": "Rare Thing", "companies": 1, "tickers": ["BBB"], "areas": []}],
    "/indications/7/overview": {
        "indication": {"id": 7, "name": "Asthma", "class_view": False},
        "endpoints": [{"key": "fev", "measure": "FEV1", "drugs": 2, "x": 1}],
        "endpoint": {"key": "fev", "title": "FEV1", "measure": "FEV1", "units": "litres"},
        "ranked": [{"asset_id": 1, "name": "Drug 1", "benefit": 0.2, "proven": True, "title": "not drawn"}],
        "scorecard": {"assets": [scored_drug(1, 1), scored_drug(2, None)], "method": {"efficacy": "e", "x": "y"}}},
    "/indications/7/overview?endpoint=a%20b%2Fc": {"endpoint": None},
    "/indications/7/landscape": {
        "candidates": [{"asset_id": 1, "name": "Drug 1", "ticker": "AAA", "stage": "Phase 3", "brands": [],
                        "mechanisms": [], "trials": [{}, {}], "with_results": 1, "model": None}],
        "safety": [{"asset_id": 1, "name": "Drug 1", "serious_rate": 0.1, "events": ["not drawn"]}]},
    "/areas": [{"slug": "oncology"}],
    "/areas/oncology": {"area": "Oncology", "method_long": "not drawn", "companies": [
        {"ticker": "AAA", "clinical": {"score": 1, "drugs": list(range(9))}}, {"ticker": "BBB", "clinical": None}]},
    "/pipeline": [{"ticker": "AAA", "compounds": {"Phase 3": 2}, "rows": ["not drawn"]}],
    "/productivity/scorecard": {"placed": [{"ticker": "AAA"}], "unplaced": ["not drawn"]},
}


def get(path):
    return copy.deepcopy(ANSWERS[path])


# --- the cut --------------------------------------------------------------------------------

def test_the_companies_are_the_payload_without_what_is_never_drawn():
    given = whole()
    before = json.dumps(given, sort_keys=True)
    out = view.companies(given)
    assert json.dumps(given, sort_keys=True) == before, "the held answer is left as it was"
    assert [c["ticker"] for c in out["companies"]] == [c["ticker"] for c in given["companies"]]
    for old, new in zip(given["companies"], out["companies"]):
        assert not {"history", "screen_extras"} & set(new) and set(new["detail"]) == {"revisions"}
        assert "spark_90d" not in new["market"]
        for block in ("periods", "growth", "street", "risk", "model", "areas", "ev"):
            assert new[block] == old[block], (new["ticker"], block)
    for t, rec in given["scorecard"]["companies"].items():
        assert out["scorecard"]["companies"][t] == {k: v for k, v in rec.items() if k != "facts"}
    assert out["scorecard"]["cohorts"] == given["scorecard"]["cohorts"]


@pytest.mark.parametrize("broken", [None, {}, {"companies": []}, {**PAYLOAD, "scorecard": None},
                                    {**PAYLOAD, "scorecard": {"error": "no", "companies": {}, "cohorts": {}}}])
def test_companies_with_no_scorecard_are_not_a_board(broken):
    assert not view.usable(broken)


def test_the_companies_on_file_are_a_board():
    assert view.usable(whole())


def test_the_leading_diseases_are_the_ones_the_register_holds():
    got = view.part("index", get)
    assert got["leading"] == [7]
    assert got["index"][0] == {"id": 7, "name": "Asthma", "companies": 3, "tickers": ["AAA"]}


def test_a_disease_keeps_each_figure_under_its_short_name():
    got = view.part("ind:7", get)
    first = got["assets"][0]
    assert (first["id"], first["o"], first["e"], first["s"], first["v"], first["rk"], first["rr"], first["pl"]) \
        == (1, 70.5, 80, 50, 60, 1, [1, 2], True)
    assert first["li"] == ["Won 1 of 1.", "No difference."] and first["reg"]["dose"] == "5 mg"
    assert got["assets"][1]["pl"] is False and got["assets"][1]["why"] == "supportive care"
    assert got["ends"][0]["rows"][0]["proven"] is True
    assert got["cands"][0]["tr"] == 2 and got["cands"][0]["m"] is None and got["cands"][0]["br"] is None
    assert got["ends"][0]["rows"][0]["benefit"] == 0.2
    assert "not drawn" not in json.dumps(got) and "cls" not in got


def test_the_tiles_name_only_drugs_the_scorecard_placed():
    assert [d["id"] for d in view.part("score:7", get)] == [1]


def test_areas_and_pipelines():
    area = view.part("areas", get)[0]
    assert area["slug"] == "oncology" and area["companies"][0]["clinical"]["drugs"] == [0, 1, 2, 3, 4]
    assert view.part("pipe", get) == {"pipe": [{"ticker": "AAA", "c": {"Phase 3": 2}}],
                                      "rd": {"placed": [{"ticker": "AAA"}]}}
    assert "not drawn" not in json.dumps([area, view.part("pipe", get)])


def test_a_measure_is_asked_for_by_its_own_key_whatever_is_in_it():
    assert view.part("end:7:a b/c", get) is None


@pytest.mark.parametrize("name", ["", "companies", "ind:", "ind:7/../../book", "score:x", "end:7:", "areas:1", None])
def test_a_name_the_board_does_not_use_reads_nothing(name):
    def refuse(path):
        pytest.fail(f"read {path}")
    with pytest.raises(ValueError):
        view.part(name, refuse)


def test_a_figure_that_is_not_finite_never_reaches_the_browser():
    with pytest.raises(ValueError):
        view.stamp({"a": float("nan")})


# --- the reads ------------------------------------------------------------------------------

def test_one_part_failing_or_still_being_read_costs_only_itself(monkeypatch):
    def part(api_base, name, book):
        if name == "areas":
            raise urllib.error.URLError("no answer")
        if name == "ind:7":
            time.sleep(1)
        return {"data": name, "stamp": "s"}
    monkeypatch.setattr(page, "_part", part)
    got, waiting, failed = page.read_parts("http://api", ["index", "areas", "ind:7"], "b", seconds=0.3)
    assert (list(got), waiting, failed) == (["index"], ["ind:7"], ["areas"])


def test_what_the_frame_asks_for_is_read_as_words_only():
    assert page.wanted({"action": "open", "need": ["index", "index", 4, None, "pipe"]}) == ["index", "pipe"]
    assert len(page.wanted({"action": "open", "need": [f"score:{n}" for n in range(200)]})) == 40
    for said in (None, "index", {}, {"action": "focus", "ticker": "AAA"}, {"action": "open", "need": None}):
        assert page.wanted(said) == []


def test_the_caller_draws_the_older_page_where_the_companies_cannot_be_read(monkeypatch):
    def no(api_base, book):
        raise urllib.error.URLError("no answer")
    monkeypatch.setattr(page, "_companies", no)
    monkeypatch.setattr(page.revision, "current", lambda api_base: "b")
    monkeypatch.setattr(page, "_board", lambda *a: pytest.fail("drew a board with no companies"))
    assert page.render("http://api", "AAA", live=True, drug_dialog=None) is False


def test_the_older_page_is_one_setting_away(monkeypatch):
    monkeypatch.delenv("ER_COMPS_PAGE", raising=False)
    assert page.on()
    monkeypatch.setenv("ER_COMPS_PAGE", "0")
    assert not page.on()


# --- the frame ------------------------------------------------------------------------------

def test_the_board_reads_the_multiples_from_the_comps_frames_own_file():
    """One home for the arithmetic: the board imports core.js by the address Streamlit serves
    the older frame at, so the name it is registered under is part of the contract."""
    main = (FRONTEND / "components" / "compsboard" / "main.js").read_text()
    found = re.findall(r'"\.\./([\w.]+)/core\.js"', main)
    assert found == [compsval._component.name] == ["components.compsval.compsval"]
    assert (pathlib.Path(compsval._component.path) / "core.js").exists()
    assert (pathlib.Path(compsboard._component.path) / "index.html").exists()


# --- in the app -----------------------------------------------------------------------------
from test_company_home import needs_api        # noqa: E402


def _frame(test, name):
    return [json.loads(n.proto.json_args) for n in test.get("component_instance")
            if n.proto.component_name == name]


def _untimed(read):
    """A read without when it was made. The API works a read out again while the page is being
    drawn, and the figures are the same."""
    if isinstance(read, dict):
        return {k: _untimed(v) for k, v in read.items() if k not in ("generated_at", "elapsed_ms")}
    return [_untimed(v) for v in read] if isinstance(read, list) else read


@needs_api
@pytest.mark.parametrize("setting", ["1", "0"])
def test_the_tab_draws_the_board_or_the_older_page(monkeypatch, setting):
    from streamlit.testing.v1 import AppTest
    import universe_page
    from test_comps_tab_ui import _patch_button_group_serialisation

    _patch_button_group_serialisation()
    monkeypatch.setenv("ER_COMPS_PAGE", setting)
    page._companies.clear()
    monkeypatch.setattr(universe_page, "render", lambda *args, **kwargs: True)
    test = AppTest.from_file(str(FRONTEND / "streamlit_app.py"), default_timeout=600)
    test.query_params["ticker"] = "LLY"
    test.session_state["company_panel"] = "Comps"
    test.run()
    assert not test.exception, test.exception
    boards = _frame(test, "components.compsboard.compsboard")
    older = [a for a in _frame(test, "components.compsval.compsval") if a.get("mode") != "bridge"]
    assert (len(boards), len(older)) == ((1, 0) if setting == "1" else (0, 1))
    if boards:
        sent, api = boards[0]["data"], json.loads(urllib.request.urlopen(
            os.getenv("ER_API_BASE", "http://localhost:8000") + "/comps/valuation", timeout=60).read())
        assert sent["t"] == "LLY" and sent["live"] is True
        assert _untimed(sent["companies"]) == _untimed(view.companies(api))
