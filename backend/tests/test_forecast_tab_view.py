"""The Forecast page's payload and an asset's card (frontend/forecast_tab_view.py): every
figure is one the terminal's reads hold, a year is where its figure is, and a read that is
late is told from one that failed. ``node --test`` then draws what the builders made."""

from __future__ import annotations

import copy
import datetime as dt
import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "frontend"))

import forecast_board_view as FB  # noqa: E402
import forecast_tab_view as V  # noqa: E402
from test_forecast_board_view import _board  # noqa: E402

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "forecast_tab" / "CRSP_casgevy.json"
NODE = shutil.which("node")
JS = "frontend/tests/forecasttab/*.test.mjs"
TODAY = dt.date(2026, 12, 29)
READS = {
    "fair": {"rating": {"rating": "Buy", "forward_12m": 13.0, "forward_low": 9.0,
                        "forward_high": 16.0, "upside_12m": 0.3, "tier": {"tier": 2}},
             "provenance": {"c_share": 0.1, "c_parts": [{"name": "Onsale", "per_share": 1.2}]},
             "lenses": [{"key": "wacc", "lens": "Discount rate", "low": 9, "mid": 12, "high": 15,
                         "basis": "a point either way"},
                        {"key": "none", "lens": "Not on file", "low": None, "mid": 1, "high": 2}]},
    "street": {"reporting_currency": "USD", "rows": [
        {"metric": "revenue", "period": "FY2026", "mine": 170.0,
         "guidance": {"value": 160.0, "low": 150.0, "high": 170.0, "currency": "USD"},
         "street": None, "reported": None}]},
    "breaks": {"direction": "up", "price": 10.0, "levers": [], "groups": [
        {"group": "oncology", "if_all_fail": 7.0, "members": [{"name": "Onsale"}]}]},
    "dev": {"rows": [{"asset_id": 3, "name": "Pipe", "gate": {"label": "Phase 3", "cost": 40.0}}],
            "failing": [{"asset_id": 3, "name": "Pipe", "gate": {"label": "Phase 3", "cost": 40.0}}]},
    "verdict": {"note": {"body": ["A remark on the value."]}, "sotp": {"year_one": {"year": 2026, "opens_later_base": 12.0, "opens_later": [
        {"name": "Third", "base_revenue": 12.0}]},
        "revenue_path": [{"year": 2026, "growth": 0.1}]}},
    "ira": {"selected": []},
    "catalysts": [{"status": "pending", "asset_id": 3, "expected_date": "2027-03-01",
                   "title": "Readout", "catalyst_type": "data readout"},
                  {"status": "pending", "asset_id": 1, "expected_date": "2026-05-01",
                   "title": "Phase 3, Onsale", "catalyst_type": "data readout"},
                  {"status": "pending", "asset_id": 1, "expected_date": "2027-08",
                   "title": "Phase 3, Onsale", "catalyst_type": "data readout"}]}


def span(lever):
    return "1 to 2"


def made(got=None, **more):
    return V.board(_board(), READS if got is None else got, today=TODAY, span=span, **more)


@pytest.fixture(scope="module")
def reads():
    return json.loads(FIXTURE.read_text())


def card(reads, **changed):
    got = {**{k: reads[k] for k in ("verdict", "cash", "price", "loe", "changes")},
           "dev": None, "demand": None, **changed}
    return V.asset(reads["detail"], got)


# ------------------------------------------------------------------------------ the page
def test_every_figure_on_the_page_is_the_boards_own():
    read, page = _board(), made()
    assert page["strip"]["value"] == read["strip"]["value"]
    assert [a["ps"] for a in page["assets"]] == [a["per_share"] for a in read["assets"]]
    assert [r["v"] for r in page["value"]["source"]] == \
        [r["value"] for r in FB.value_rows(read, "source")]
    for basis in ("weighted", "success"):
        bands = page["figs"][f"revenue|group|{basis}"]["bands"]
        for i, year in enumerate((2026, 2027, 2028), 2):
            assert sum(b["v"][i] or 0 for b in bands) == \
                pytest.approx(read[basis]["company"]["revenue"][year], abs=0.2)


def test_a_late_read_is_told_from_one_that_failed():
    got = {k: v for k, v in READS.items() if k != "breaks"}
    page = made({**got, "fair": None})
    assert (page["late"], page["lost"]) == (["breaks"], ["fair"])
    assert page["need"] is None and page["lens"] == []
    assert made({})["late"] == list(V.READS)


def test_an_event_behind_us_is_never_the_next_one():
    page = made()
    by = {a["n"]: a for a in page["assets"]}
    assert (by["Onsale"]["nd"], by["Onsale"]["nl"]) == ("2027-08", "Phase 3 data readout")
    assert by["Second"]["nd"] is None
    assert page["strip"]["next_catalyst"]["who"] == "Pipe"     # the calendar ties the title to it


def test_sales_whose_forecast_opens_next_year_are_named():
    page = made()
    assert page["later"] == {"base": 12.0, "year": 2026, "rows": [{"n": "Third", "v": 12.0}]}


def test_reported_sales_on_another_basis_say_so_first():
    assert made()["apart"] is None and made()["remarks"] == ["A remark on the value."]
    read = _board()
    read["basis"]["revenue"] = "reported as filed; the forecast is at today's exchange rates"
    page = V.board(read, READS, today=TODAY, span=span)
    assert page["remarks"][0] == ("Sales in the chart are reported as filed; the forecast is at "
                                  "today's exchange rates.") and page["apart"]


def test_a_trial_listed_twice_is_drawn_once_and_a_half_range_not_at_all():
    page = made()
    assert [r["id"] for r in page["dev"]["rows"]] == [3]
    assert [q["k"] for q in page["lens"]] == ["wacc"]


# ----------------------------------------------------------------------------- the card
def test_a_years_figures_stand_under_their_year(reads):
    """Casgevy's forecast shows two years already past, with no profit line for either."""
    c, result = card(reads), reads["detail"]["result"]
    ahead = len(result["years"]) - len(result["pnl"])
    assert ahead == 2
    for key in ("revenue", "fcff"):
        assert c["pnl"][key][:ahead] == [None, None] and len(c["pnl"][key]) == len(c["years"])
        assert c["pnl"][key][ahead] == pytest.approx(result["pnl"][0][key], abs=0.06)
    assert len(c["cash"]) == len(c["years"]) and c["cash"][:2] == [None, None]


def test_the_cards_value_is_the_verdicts(reads):
    c = card(reads)
    assert c["ps"] == pytest.approx(reads["verdict"]["per_share"], abs=1e-3)
    assert c["owner"] == pytest.approx(reads["detail"]["result"]["owner_rnpv"], abs=0.1)
    assert c["share"] == 0.6 and c["late"] == []


def test_what_is_still_running_is_named(reads):
    got = {k: reads[k] for k in ("changes",)}
    c = V.asset(reads["detail"], got)
    assert c["late"] == ["verdict", "cash", "price", "loe", "dev", "demand"]
    assert c["ps"] is None and c["cash"] is None and c["grids"] == []


def test_an_asset_with_no_forecast_says_what_is_missing():
    c = V.asset({"ok": False, "missing": ["pos"], "assumptions": []}, {})
    assert c["missing"] == ["pos"] and c["inputs"] == [] and "rev" not in c


def test_the_first_seed_is_not_a_change(reads):
    raw = reads["changes"]["changes"]
    assert any(r["reason"] == "initial_seed" for r in raw)
    assert len(card(reads)["changes"]) == sum(r["reason"] != "initial_seed" for r in raw)
    assert card(reads, changes=None)["changes"] is None


def test_a_slider_goes_back_in_the_engines_own_units(reads):
    c, price = card(reads), reads["detail"]["result"]["net_price"]
    by = {s["k"]: s for s in c["sliders"]}
    assert set(by) == {"volume", "price", "pos", "wacc"}
    words = V.sent({"volume": 1.2, "price": 110, "pos": 50, "wacc": by["wacc"]["at"]},
                   c["sliders"], price)
    assert words == {"volume": 1.2, "price": pytest.approx(price * 1.1), "pos": 0.5}


@pytest.mark.parametrize("moved", [{"volume": 9}, {"loe_year": 2040}, {"volume": "1.2"},
                                   {"volume": True}, {"beta": 1}, {}, None])
def test_a_slider_out_of_reach_or_not_the_assets_is_dropped(reads, moved):
    assert V.sent(moved, card(reads)["sliders"], 1.0) == {}


def test_a_moved_case_is_a_share_at_the_verdicts_count(reads):
    shares = reads["verdict"]["diluted_shares"]
    out, new = V.varied(reads["whatif"], shares), reads["whatif"]["varied"]
    owner = new.get("owner_rnpv") if new.get("owner_rnpv") is not None else new["rnpv"]
    assert out["ps"] == pytest.approx(owner * 1e6 / shares, abs=1e-3)
    assert len(out["fcff"]) == len(new["revenue"]) and out["rev"] == V.rnd(new["revenue"], 1)
    assert V.varied({"ok": False}, shares) is None and V.varied(None, shares) is None


def test_the_sliders_of_a_product_on_sale_are_its_growth_and_its_loss(reads):
    result = {"mode": "marketed", "loe_year": 2034, "erosion_year1_pct": 0.5, "wacc": 0.08}
    have = {s["k"]: s for s in V.levers(result, {"revenue_growth_pct": 0.1,
                                                 "terminal_growth_pct": -0.01})}
    assert set(have) == {"growth", "terminal_growth", "loe_year", "erosion", "wacc"}
    assert (have["loe_year"]["lo"], have["loe_year"]["hi"]) == (2028, 2042)
    past = V.levers({**result, "loe_in_base": True}, {"revenue_growth_pct": 0.1})
    assert {s["k"] for s in past} == {"growth", "wacc"}


# -------------------------------------------------------------------------- the drawing
@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_the_frame_draws_what_the_builders_make(reads, tmp_path):
    page = made(others=[{"id": 9, "n": "No forecast"}])
    late = made({})
    (tmp_path / "board.json").write_text(json.dumps(page))
    (tmp_path / "late.json").write_text(json.dumps(late))
    (tmp_path / "card.json").write_text(json.dumps({"id": 3, **card(copy.deepcopy(reads))}))
    assert list(ROOT.glob(JS)), f"no JavaScript tests match {JS}"
    result = subprocess.run([NODE, "--test", *map(str, ROOT.glob(JS))], cwd=ROOT,
                            capture_output=True, text=True, timeout=300,
                            env={**os.environ, "ER_FORECAST_DIR": str(tmp_path)})
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
