"""The Catalysts tab's Streamlit side: what it hands the frame, what a failed read costs, what
it will record and what it falls back to. Offline, on the saved AstraZeneca view."""

from __future__ import annotations

import copy
import json
import pathlib
import sys

import pytest

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
sys.path.insert(0, str(FRONTEND))

import catalysts_readouts as CR           # noqa: E402
import catalysts_tab_page as page         # noqa: E402
import catalysts_tab_view as TV           # noqa: E402

VIEW = json.loads((pathlib.Path(__file__).resolve().parent / "fixtures" / "catalysts" / "view_AZN.json")
                  .read_text(encoding="utf-8"))


class Kit:
    gate_summary = staticmethod(lambda *a: None)
    gate_rows = staticmethod(lambda told: [])
    stake_resolvable = staticmethod(lambda stake: True)
    stake_resolved_note = staticmethod(lambda got: "Recorded, said the kit.")


@pytest.fixture
def view():
    return copy.deepcopy(VIEW)


def test_every_readout_is_one_row_with_the_books_own_figures(view):
    data = TV.payload(view, {})
    rows = CR.readouts(view)
    assert len(data["rows"]) == len(rows)
    totals = CR.totals(rows, view)
    assert (data["tot"]["gain"], data["tot"]["risk"]) == (totals["gain"], totals["risk"])
    gates = {g["asset_id"]: g for g in view["gates"]}
    priced = [r for r in data["rows"] if r.get("g")]
    assert priced
    for r in priced:
        g = gates[r["aid"]]
        assert (r["g"]["pass"], r["g"]["fail"], r["g"]["now"]) == (g["success"], g["failure"], g["now"])
        assert r["g"]["gain"] == pytest.approx(g["success"] - g["now"])
        assert r["g"]["odds"] and 0 <= r["g"]["p"] <= 1 and not r.get("ev")
    assert all(r["why"] for r in data["rows"] if not r.get("g"))
    json.dumps(data)                                       # what Streamlit sends must be plain


def test_only_a_drug_with_no_forecast_is_said_to_be_unvalued(view):
    """Odronextamab's decision read "Drug not in our valuation" above its own valued readout."""
    event = next(e for e in view["events"] if not e["priced"] and not e["gate_asset"])
    said = {}
    for reason in ("no_forecast", "stated_elsewhere", "regulatory_not_gate", "not_a_gate", "nil"):
        event["reason"] = reason
        row = next(r for r in TV.payload(view, {})["rows"] if r["id"] == str(event["id"]))
        said[reason] = row["why"]
    assert said == {"no_forecast": "not valued", "stated_elsewhere": "priced once, on another study",
                    "regulatory_not_gate": "not the event our odds turn on",
                    "not_a_gate": "not the event our odds turn on", "nil": "no value of its own"}


def test_a_gate_with_a_side_missing_is_listed_and_not_drawn(view):
    first = next(r for r in TV.payload(view, {})["rows"] if r.get("g"))
    next(g for g in view["gates"] if g["asset_id"] == first["aid"])["success"] = None
    row = next(r for r in TV.payload(view, {})["rows"] if r["id"] == first["id"])
    assert not row.get("g") and row["why"] == "no figure for one side or the odds"


def test_a_reading_shows_on_the_readout_it_was_read_for_alone(view):
    r = next(r for r in TV.payload(view, {})["rows"] if r.get("g"))
    said = {"asset_ids": [r["aid"]], "drug": "x", "stage": r["ph"], "nct": None, "say": "At {odds} it is close."}
    extra = {"evidence": {"sources": {"a": ["A", "https://a.example"], "b": ["B", "javascript:x"]}, "rows": [said]}}
    data = TV.payload(view, extra)
    row = next(x for x in data["rows"] if x["id"] == r["id"])
    assert row["ev"]["say"] == f"At {r['g']['odds']} it is close."
    assert list(data["src"]) == ["a"]
    for other in ({"stage": "Ph 1"}, {"asset_ids": [-1]}, {"nct": "NCT99999999"}):
        extra["evidence"]["rows"] = [{**said, **other}]
        assert not any(x.get("ev") for x in TV.payload(view, extra)["rows"])


def test_a_results_sentence_loses_the_key_it_was_filed_under():
    assert TV._sentence("readout news:7555: UBRELVY met (https://a.example/x)") == "UBRELVY met"
    assert TV._sentence("the study met") == "The study met" and TV._sentence(None) == ""


def test_a_results_filing_steps_are_not_the_readers_business():
    assert TV._effect("already on file with this outcome") == "" == TV._effect(None) == TV._effect("recorded against the study")
    assert TV._effect("recorded against the study; no priced gate moved: An earlier one did.") == "An earlier one did."
    assert TV._effect("PoS 61% to 89%") == "PoS 61% to 89%"
    assert TV._disease("COPD (COPD)").count("COPD") == 1


# --- the page -----------------------------------------------------------------------------
@pytest.fixture
def drawn(monkeypatch, view):
    seen = {"payloads": [], "posts": [], "answer": None, "reruns": 0, "session": {}, "toasts": []}
    monkeypatch.setattr(page.catalysts, "show",
                        lambda data, *, key, done=None: (seen["payloads"].append((data, done)), seen["answer"])[1])
    monkeypatch.setattr(page.catalysts_page, "fetch", lambda api, t: view)
    monkeypatch.setattr(page.catalysts_page, "_get_json", lambda api, path, **k: {})
    monkeypatch.setattr(page.catalysts_page, "_post_json",
                        lambda api, path, body: seen["posts"].append((path, body)) or {})
    monkeypatch.setattr(page.st, "session_state", seen["session"])
    monkeypatch.setattr(page.st, "toast", seen["toasts"].append)
    monkeypatch.setattr(page.st, "rerun", lambda: seen.update(reruns=seen["reruns"] + 1))
    return seen


def _rec(seen):
    page.render("http://api", "AZN", Kit)
    return next(r["g"]["rec"] for r in seen["payloads"][0][0]["rows"] if (r.get("g") or {}).get("rec") is not None)


def test_a_confirmed_outcome_is_recorded_once(drawn):
    rec, moved = _rec(drawn), []
    drawn["answer"] = {"do": "resolve", "id": rec, "outcome": "met", "nonce": "n1"}
    assert page.render("http://api", "AZN", Kit, lambda: moved.append(1))
    assert drawn["posts"] == [(f"/companies/AZN/catalysts/{rec}/resolve", {"outcome": "met"})]
    assert drawn["reruns"] == 1 and moved == [1] and drawn["toasts"] == ["Recorded, said the kit."]
    page.render("http://api", "AZN", Kit)                  # Streamlit hands the same value back
    assert len(drawn["posts"]) == 1 and drawn["reruns"] == 1
    assert drawn["payloads"][-1][1] == "n1"


@pytest.mark.parametrize("asked", [
    {"do": "resolve", "id": -5, "outcome": "met"}, {"do": "resolve", "id": None, "outcome": "met"},
    {"do": "resolve", "outcome": "maybe"}, {"do": "report", "id": 1, "outcome": "met"},
    {"do": "delete", "id": 1, "outcome": "met"}])
def test_nothing_the_page_did_not_offer_is_recorded(drawn, asked):
    rec = _rec(drawn)
    drawn["answer"] = {"id": rec, **asked, "nonce": "n2"}
    page.render("http://api", "AZN", Kit)
    assert drawn["posts"] == []


def test_a_book_that_refuses_the_outcome_says_so(drawn, monkeypatch):
    rec, moved = _rec(drawn), []

    def refuse(*a):
        raise OSError("not today")
    monkeypatch.setattr(page.catalysts_page, "_post_json", refuse)
    drawn["answer"] = {"do": "resolve", "id": rec, "outcome": "missed", "nonce": "n3"}
    page.render("http://api", "AZN", Kit, lambda: moved.append(1))
    assert moved == [] and "not recorded" in drawn["toasts"][0]


def test_the_second_read_failing_costs_its_own_panels_and_is_named(drawn, monkeypatch):
    def none(*a, **k):
        raise OSError("no answer")
    monkeypatch.setattr(page.catalysts_page, "_get_json", none)
    assert page.render("http://api", "AZN", Kit)
    data = drawn["payloads"][0][0]
    assert data["failed"] == "no answer" and data["rows"] and data["res"] == []


@pytest.mark.parametrize("held", [None, {"model_ok": False}])
def test_with_no_model_the_caller_draws_the_older_page(drawn, monkeypatch, held):
    monkeypatch.setattr(page.catalysts_page, "fetch", lambda api, t: held)
    assert not page.render("http://api", "AZN", Kit) and drawn["payloads"] == []

    def none(*a):
        raise OSError("down")
    monkeypatch.setattr(page.catalysts_page, "fetch", none)
    assert not page.render("http://api", "AZN", Kit)


def test_the_older_page_is_one_setting_away(monkeypatch):
    monkeypatch.delenv("ER_CATALYSTS_PAGE", raising=False)
    assert page.on()
    monkeypatch.setenv("ER_CATALYSTS_PAGE", "0")
    assert not page.on()


# --- in the app -----------------------------------------------------------------------------
from test_company_home import needs_api, opens        # noqa: E402,F401


@needs_api
@pytest.mark.parametrize("setting, new", [("1", True), ("0", False)])
def test_the_tab_draws_the_new_page_or_the_older_one(opens, monkeypatch, setting, new):  # noqa: F811
    monkeypatch.setenv("ER_CATALYSTS_PAGE", setting)
    test = opens("Catalysts", engine="pharma", ticker="AZN")
    assert not test.exception, test.exception
    assert ("catalysts_frame" in test.session_state) is new
