"""The Universe tab's board (frontend/universe_board_view.py) and its frame's JavaScript.

The builder is run on the saved read of ``GET /universe/command`` the older page is tested
on. The frame's own tests (frontend/tests/universeboard) then draw every panel and card from
the payloads built here, so the two sides cannot drift apart."""

from __future__ import annotations

import copy
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "universe" / "command_AZN.json"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import universe_board_view as BV  # noqa: E402

NODE = shutil.which("node")
JS = "frontend/tests/universeboard/*.test.mjs"


def _stake(**over):
    return {"id": 1, "asset_name": "baxdrostat", "per_share": 10.0, "p_gate": .6,
            "expected_date": "2027-03-31", "gate_label": "Phase 3 readout",
            "catalyst_type": "readout", "title": "Phase 3, baxdrostat", **over}


# The calendar and the fortnight's headlines, with a source's own markup in one of each.
_EVENT = {"signal": "Data", "kind": "PDUFA", "what": "Enspryng PDUFA", "asset": "Enspryng", "date": "2026-10-10",
          "order": "2026-10-10", "firm": "firm day", "status": "ahead", "tickers": ["ROG"], "source_url": "https://x.test/1"}
WATCH = {"from": "2026-09-28", "events": [_EVENT, {**_EVENT, "kind": "policy", "signal": "Deals and policy",
                                                    "what": "<b>A list</b>", "date": "2026-12-20", "order": "2026-12-20",
                                                    "tickers": [], "scope": "all"}],
         "due": [], "reported": [], "landed": [], "undated": []}
NEWS = {"from": "2026-09-15", "to": "2026-09-28", "names": {"GILD": "Gilead Sciences, Inc."},
        "moves": {"GILD": [["2026-09-22", -.0189]]},
        "news": [{"ticker": "GILD", "source": "press_ir", "title": "FDA approves <i>Zenddmya</i> for myeloma",
                  "url": "https://x.test/2", "published_at": "2026-09-22"}]}


@pytest.fixture(scope="module")
def read():
    return json.loads(FIXTURE.read_text())


@pytest.fixture(scope="module")
def board(read):
    first = read["tickers"][0]
    return BV.board(read, {first: {"priced": [_stake()]}},
                    [{"ticker": first, "runway_months": 14.24, "available": 5e8,
                      "cash_out": "2028-02"}], engine="pharma", waiting=["AZN"], watch=WATCH, news=NEWS)


def test_the_board_holds_the_group_and_its_own_figures(read, board):
    assert board["order"] == [t for t in read["tickers"] if t in read["companies"]]
    for t, c in board["cos"].items():
        raw = read["companies"][t]
        assert c["px"] == round(raw["price"], 2)
        assert c["up"] == (None if (raw.get("model") or {}).get("upside") is None
                           else round(raw["model"]["upside"], 4))
        assert len(c["cl"]) <= len(board["dates"])
    assert board["waiting"] == ["AZN"]
    assert board["cos"][board["order"][0]]["rw"] == {"m": 14.2, "cash": 5e8, "out": "2028-02"}


def test_a_read_that_has_not_answered_is_named_and_never_said_to_be_empty(read, board):
    bare = BV.board(read, {}, [], engine="pharma")
    assert bare["late"] == ["watch", "news"] and bare["watch"] == [] and bare["days"] == []
    assert board["late"] == [] and [r["x"] for r in board["watch"]] == ["FDA: Enspryng", "<b>A list</b>"]
    assert [d["d"] for d in board["days"] if d["rows"]] == ["2026-09-22"]


def test_building_the_board_changes_nothing_it_was_given(read):
    before = copy.deepcopy(read)
    BV.board(read, {}, [], engine="pharma")
    assert read == before


def test_a_stake_is_split_by_the_odds_and_sums_to_the_whole_swing():
    [s] = BV.stakes("AZN", 200.0, {"priced": [_stake()]})
    assert (s["w"], s["f"]) == (.02, -.03)
    assert s["wu"] - s["fu"] == 10.0
    assert not s["implied"]


def test_odds_are_read_from_the_three_values_only_where_they_are_in_order():
    three = {"rnpv_success": 100, "rnpv_failure": 0, "rnpv_now": 40}
    assert BV.odds_at_gate(three) == .4
    assert BV.odds_at_gate({**three, "rnpv_now": 140}) is None
    assert BV.odds_at_gate({**three, "rnpv_failure": None}) is None
    [s] = BV.stakes("AZN", 200.0, {"priced": [_stake(p_gate=None, **three)]})
    assert s["implied"] and s["p"] == .4


def test_a_stake_missing_a_part_is_left_out_and_never_drawn_as_nothing():
    for gone in ({"per_share": None}, {"per_share": 0}, {"p_gate": None}, {"expected_date": None}):
        assert BV.stakes("AZN", 200.0, {"priced": [_stake(**gone)]}) == []
    assert BV.stakes("AZN", None, {"priced": [_stake()]}) == []
    assert BV.stakes("AZN", 200.0, None) == []


def test_the_sooner_of_two_dates_for_one_drug_and_gate_stands():
    rows = BV.stakes("AZN", 200.0, {"priced": [_stake(id=1, expected_date="2028-01-01"),
                                              _stake(id=2)]})
    assert [r["id"] for r in rows] == [2]


@pytest.mark.parametrize("said, shown", [
    ("31-valent pneumococcal conjugate vaccine (VAX-31)", "VAX-31"),
    ("Also known as DYNE-251)", "DYNE-251"), ("Drug: baxdrostat", "Baxdrostat"),
    ("JAYPIRCA®", "Jaypirca"), ("zeleciment rostudirsen (DYNE-251)", "DYNE-251"), (None, "")])
def test_drug_names(said, shown):
    assert BV.drug_name(said) == shown


def test_a_decision_is_named_by_its_drug_not_by_the_disease():
    event = {"regulatory": True, "short_basis": "asset", "short": "obesity",
             "title": "CagriSema (cagrilintide) decision, obesity"}
    assert BV.decision_name(event) == "CagriSema"
    assert BV.decision_name({**event, "regulatory": False}) is None


def test_a_deal_another_company_made_is_not_filed_under_this_one():
    companies = {"NVO": {"short": "Novo Nordisk"}, "AZN": {"short": "AstraZeneca"}}
    quote = "Novo Nordisk Receives Glemway Approval as AstraZeneca Acquires Rhythm"
    assert BV.another_buyer({"kind": "deal", "quote": quote, "tickers": ["NVO"]}, companies)
    assert not BV.another_buyer({"kind": "deal", "quote": quote, "tickers": ["AZN"]}, companies)


def test_a_total_under_its_own_upfront_gives_way_to_the_upfront():
    item = {"kind": "deal", "terms": {"upfront": "$500m"}}
    assert BV._figure(item, {"fig": "$200m"}, ["AMGN"]) == ("$500m", "upfront")
    assert BV._figure({"kind": "deal"}, {"fig": "$2.2bn"}, ["ABBV"]) == ("$2.2bn", "deal size")
    assert BV._figure({"kind": "deal"}, {"fig": "3"}, ["ABBV"]) == ("", "")


def test_a_storys_source_is_worded_and_never_a_route(board):
    assert board["stories"] and not [s for s in board["stories"] if "/" in s["src"]]
    assert BV.source_words("/headlines (deal)") == "Our deal record"
    assert BV.source_words("Daily pulse (AI summary)") == "Daily pulse (AI summary)"
    assert BV.source_words(None) == ""


def test_a_read_still_being_valued_says_how_many_are_ready(read):
    p = copy.deepcopy(read)
    p["complete"] = False
    for t in list(p["companies"])[:3]:
        p["companies"][t]["model"] = {"state": "not_computed"}
    n = len(p["companies"])
    assert BV.board(p, {}, [], engine="pharma")["partial"] == \
        f"Still valuing the group, {n - 3} of {n} ready."


def test_a_company_with_nothing_on_file_still_builds(read):
    p = copy.deepcopy(read)
    t = p["tickers"][0]
    p["companies"][t] = {"name": "Only a name"}
    p["closes"].pop(t, None)
    c = BV.board(p, {}, [], engine="pharma")["cos"][t]
    assert c["px"] is None and c["up"] is None and c["cl"] == [] and c["news"] == []


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_the_frame_draws_what_the_builders_make(board, tmp_path):
    import test_company_card_view as cards
    (tmp_path / "board.json").write_text(json.dumps(board))
    (tmp_path / "card.json").write_text(json.dumps(cards.made(board["order"][0])))
    assert list(ROOT.glob(JS)), f"no JavaScript tests match {JS}"
    result = subprocess.run([NODE, "--test", JS], cwd=ROOT, capture_output=True, text=True,
                            timeout=300, env={**os.environ, "ER_BOARD_DIR": str(tmp_path)})
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
