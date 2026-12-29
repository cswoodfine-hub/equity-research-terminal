"""The Ask page's opening questions, each with a figure and picture (ask_board.py).

The reads are Dyne's, saved from the local API on 2026-12-29 (fixtures/ask/reads_DYN.json);
reads the board does without there are saved empty.
"""

import datetime as dt
import json
import pathlib
import sys

import pytest

import ask_answer
import ask_board as A
import desk_chat

FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "ask"
TODAY = dt.date(2026, 12, 29)
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "frontend"))


def saved(ticker="DYN", drop=()):
    reads = json.loads((FIXTURES / f"reads_{ticker}.json").read_text())
    asked = []

    def fetch(method, path, params=None, body=None):
        asked.append((method, path))
        assert method == "GET", "the opening screen writes nothing"
        key = path + ("?" + "&".join(f"{k}={v}" for k, v in sorted(params.items()))
                      if params else "")
        if key not in reads and "/whatif" in path:
            key = next((k for k in reads if "/whatif" in k), key)
        if key not in reads or any(d in path for d in drop):
            return 503, {"detail": "not answering"}
        return 200, reads[key]

    fetch.asked = asked
    return fetch


@pytest.fixture(scope="module")
def board():
    return A.board("DYN", saved(), TODAY)


def card(board, key):
    return next(c for c in board["cards"] if c["id"] == key)


def test_the_board_offers_nine_questions_each_with_a_figure_and_its_reads(board):
    assert len(board["cards"]) == 9
    assert len({c["id"] for c in board["cards"]}) == 9
    for c in board["cards"]:
        assert c["q"].endswith("?"), c["q"]
        assert c["reads"], c["id"]
        assert not set("—–") & set(json.dumps(c, ensure_ascii=False)), c["id"]
    assert json.loads(json.dumps(board)) == board


def test_the_same_reads_give_the_same_board():
    first, second = (A.board("DYN", saved(), TODAY) for _ in range(2))
    assert json.dumps(first) == json.dumps(second)


def test_the_board_only_reads():
    fetch = saved()
    A.board("DYN", fetch, TODAY)
    assert {m for m, _ in fetch.asked} == {"GET"}


def test_every_figure_on_the_runway_card_is_the_runway_read_s(board):
    ex = card(board, "funded")["ex"]
    read = saved()("GET", "/companies/DYN/runway")[1]
    assert ex["kind"] == "runway"
    assert ex["cash"] == round(read["available"] / 1e6, 1)
    assert ex["months"] == round(read["runway_months"], 1)
    assert ex["start"] == read["cash_as_of"]


def test_a_source_that_does_not_answer_leaves_the_rest_standing():
    got = A.board("DYN", saved(drop=("/runway",)), TODAY)
    assert got["complete"] is False
    assert got["cards"] and all((c.get("ex") or {}).get("kind") != "runway" for c in got["cards"])


def test_nothing_answering_is_a_board_with_no_figures_and_no_crash():
    got = A.board("DYN", lambda *a, **k: (503, None), TODAY)
    assert got["complete"] is False
    assert all(not c.get("ex") for c in got["cards"])


def test_a_loss_of_protection_chart_keeps_the_parts_and_the_running_share():
    r = A.Reads("AZN", lambda *a, **k: (200, {}), TODAY)
    r._got = getattr(r, "_got", {})
    r.get = lambda name: {"by_year": {
        "currency": "USD", "revenue_at_risk": 9e9, "company_reported": {"fiscal_year": 2025},
        "cumulative_share": {"2026": 0.1456, "2027": 0.2024},
        "buckets": [{"year": 2026, "covered": [{"brand_name": "Farxiga", "revenue": 8.4e9}]},
                    {"year": 2027, "covered": []},
                    {"year": "later", "covered": [{"brand_name": "Later", "revenue": 1e9}]}]}}
    got = A.ex_loe(r)
    assert got["title"] == "2025 sales by the year protection ends, $bn"
    assert got["rows"] == [{"y": 2026, "c": 15, "p": [["Farxiga", 8.4]]},
                           {"y": 2027, "c": 20, "p": []}]


def test_a_readout_whose_success_is_worth_less_than_its_failure_is_not_drawn():
    r = A.Reads("CRSP", lambda *a, **k: (200, {}), TODAY)
    row = {"asset_name": "CTX340", "rnpv_success": 1.0, "rnpv_failure": 2.0, "per_share": -0.4,
           "expected_date": "2027-03-31"}
    r.get = lambda name: {"priced": [row], "diluted_shares": 1e8}
    assert A.ex_gates(r) is None


@pytest.mark.parametrize("name", [
    "zeleciment rostudirsen (DYNE-251)", "Drug: AZD0780", "SACITUZUMAB", "Farxiga®",
    "Also known as DYNE-251)", "nexiguran ziclumeran (NTLA-2001)", "", None,
    "Dato-DXd (Datroway)", "lonvoguran ziclumeran (NTLA-2002)"])
def test_a_drug_is_named_as_the_universe_tab_names_it(name):
    import universe_board_view
    assert A.drug_name(name) == universe_board_view.drug_name(name)


def test_every_picture_the_back_end_makes_is_one_the_page_can_draw(board):
    pics = (pathlib.Path(__file__).resolve().parents[2]
            / "frontend/components/askboard/pics.js").read_text()
    for c in board["cards"]:
        if c.get("ex"):
            assert c["ex"]["kind"] in pics, c["id"]


def test_every_card_can_be_answered_from_the_reads_it_names(board):
    names = {t["name"] for t in desk_chat.mcp_tools.TOOLS}
    for c in board["cards"]:
        want = A.wanted(c["id"], A.Reads("DYN", saved(), TODAY))
        assert want, c["id"]
        for call in want:
            assert call[0] in names, call


def test_the_figure_checker_reads_what_the_cards_say(board):
    # The runway sentence as an answer would put it, checked against the saved read.
    read = saved()("GET", "/companies/DYN/runway")[1]
    got = ask_answer.layout(
        f"It holds ${read['available'] / 1e6:,.0f}m.", [read])
    assert got["matched"] == got["stated"] == 1


@pytest.mark.parametrize("lever, value, said", [
    ({"kind": "price"}, 0.26725, "267k"), ({"kind": "price"}, 0.0061, "6,100"),
    ({"kind": "rate"}, 0.11249, "11.25%"), ({"kind": "year"}, 2033.0, "2033"),
    ({"key": "pos"}, 0.3307, "33%"), ({"kind": "scale"}, 0.47, "0.47×"), ({}, None, "none")])
def test_an_input_is_printed_in_the_unit_a_reader_uses(lever, value, said):
    assert A._lever_words(lever, value) == said
