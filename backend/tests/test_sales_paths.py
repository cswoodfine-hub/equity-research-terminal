"""Sales entered year by year (sales_paths.py) and a company's own research figures
(research_view.py), added 31 December 2026 for Bristol Myers Squibb.

What has to hold: the engine sells exactly what the row says and applies no second cliff,
Medicare price or rival; the book's own odds take over once a result has moved them; and a
company with no row reads as it did.
"""

import csv
import pathlib
import sys

import pytest

import company_lines
import cost_structure
import forecast
import future_pipeline
import other_claims
import research_view
import sales_paths

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

DATA = pathlib.Path(__file__).resolve().parents[2] / "data"
YEARS = [str(y) for y in range(2026, 2046)]


def _part(sales, chance=1.0, follows=None, then=None, start=2026, name="approved uses"):
    return {"part": name, "chance": chance, "follows": follows, "follows_odds": then,
            "years": list(range(start, start + len(sales))), "sales": list(map(float, sales)),
            "as_of": "2026-12-31", "source": "test", "note": ""}


def _inputs(path, *, marketed=True, **scalars):
    held = {"therapy_mode": "marketed", "base_revenue": 1000.0, "revenue_growth_pct": 0.05,
            "terminal_growth_pct": 0.02, "growth_fade_years": 5, "wacc": 0.07,
            "cogs_pct": 0.1, "sga_pct": 0.1, "rd_pct": 0.0, "tax_rate": 0.2, "pos": 1.0,
            "forecast_start_year": 2026, "forecast_years": 5, "revenue_ceiling_musd": 1100.0,
            "erosion_year1_pct": 0.5, "loe_year": 2028, **scalars}
    sales_paths.attach(held, path, pipeline=not marketed)
    return {"scalars": held, "indications": [], "is_marketed": marketed, "sales_path": path,
            "valuation_year": 2025, "price_step": {"year": 2027, "cut": 0.5},
            "loe": {"year": 2028, "basis": "a patent"}}


def test_the_engine_sells_what_the_row_says_and_no_cliff_comes_on_top():
    path = sales_paths.resolve([_part([1000, 900, 400, 100, 50])])
    built = forecast.build(_inputs(path))
    assert built["years"] == [2026, 2027, 2028, 2029, 2030]
    assert built["revenue_after_loe"] == pytest.approx([1000, 900, 400, 100, 50])
    assert built["sales_path"]["as_of"] == "2026-12-31"
    assert built["loe_year"] == 2028 and "carried by the yearly sales" in built["loe_basis"]
    assert not any("2090" in note for note in built["notes"])
    assert "a judgement" in built["notes"][0]


def test_sales_halve_each_year_after_the_last_one_entered():
    path = sales_paths.resolve([_part([80, 40])])
    (_, sales), = sales_paths.levels(path, 5)
    assert sales == [80, 40, 20, 10, 5]


def test_a_marketed_product_is_the_expectation_over_its_uses():
    path = sales_paths.resolve([_part([100, 100]), _part([0, 200], 0.25, name="new use")])
    built = forecast.build(_inputs(path))
    assert built["revenue_after_loe"][:2] == pytest.approx([100, 150])
    assert built["pos"] == 1.0
    assert [c["part"] for c in built["components"]] == ["approved uses", "new use"]


def test_a_pipeline_product_keeps_its_sales_and_hands_back_its_odds():
    path = sales_paths.resolve([_part([0, 0, 50, 100], 0.6, "asset", 0.44)],
                               {"asset": 0.44}, pipeline=True)
    assert path["start"] == 2028 and path["odds"] == 0.6
    built = forecast.build(_inputs(path, marketed=False))
    assert built["revenue"][:2] == pytest.approx([50, 100])
    assert built["pos"] == 0.6 and built["rnpv"] == pytest.approx(0.6 * built["npv"])
    with pytest.raises(ValueError):
        sales_paths.resolve([_part([1]), _part([1])], pipeline=True)


@pytest.mark.parametrize("now,odds", [(0.44, 0.6), (0.0, 0.0), (1.0, 1.0), (None, 0.6)])
def test_no_news_a_stop_and_an_approval_carry_whole(now, odds):
    path = sales_paths.resolve([_part([10], 0.6, "asset", 0.44)],
                               {} if now is None else {"asset": now}, pipeline=True)
    assert path["odds"] == odds


@pytest.mark.parametrize("chance,then", [(0.682, 0.956), (0.305, 0.501), (0.772, 0.487)])
def test_better_news_never_lowers_a_chance_and_worse_never_raises_it(chance, then):
    # The rows stand apart from the book's odds, so taking the book's over made worse news
    # raise admilparant's value (the check of 31 December 2026).
    moved = [sales_paths.carried(chance, then, then + step)
             for step in (-0.3, -0.03, -0.001, 0.0, 0.001, 0.03)]
    assert moved == sorted(moved) and moved[3] == pytest.approx(chance)
    assert abs(moved[2] - chance) < 0.02          # and no jump at the first small move


def test_a_programme_its_owner_stopped_takes_this_companys_half(tmp_path):
    import db
    path = tmp_path / "t.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'JNJ', 'J&J')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name) VALUES (7, 1, 'Milvexian')")
    conn.execute("INSERT INTO retired_programmes (asset_id, stopped_on, basis)"
                 " VALUES (7, '2027-01-05', 'a release')")
    assert company_lines._odds_followed(conn, [_part([1], 0.3, "Milvexian", 0.5)]) == {
        "Milvexian": 0.0}


def test_a_launch_keeps_its_fixed_selling_to_the_end_of_its_best_years():
    path = sales_paths.resolve([_part([0, 100, 400, 1000, 900, 300], 0.6, "asset", 0.44)],
                               {"asset": 0.44}, pipeline=True)
    held = _inputs(path, marketed=False, selling_fixed_pct=0.05)
    held["scalars"]["forecast_years"] = 5
    # One launch path: the forecast itself is the expectation over when approval comes.
    alone = forecast._build_one({**sales_paths.on_path(held), "_on_path": True})
    rows = dict(zip(range(2027, 2032), alone["pnl"]))
    assert rows[2027]["selling_fixed"] == pytest.approx(50) == rows[2030]["selling_fixed"]
    assert rows[2031]["selling_fixed"] == pytest.approx(25)
    # On a product on sale it falls with the sales entered.
    sold = _inputs(sales_paths.resolve([_part([1000, 100])]), selling_fixed_pct=0.05)
    assert forecast.build(sold)["pnl"][1]["sga"] == pytest.approx(15)


def test_a_partner_share_on_the_row_replaces_the_products_own():
    path = sales_paths.resolve([{**_part([100, 100]), "partner": 0.159}])
    assert forecast.build(_inputs(path, royalty_pct=0.04))["pnl"][0]["royalty"] == \
        pytest.approx(15.9)


def test_a_late_launch_climbs_later_and_loses_exclusivity_on_the_same_day():
    # Launched a year late, the first year sold is the second year entered: it sells what a
    # first year sells, and once past its best never more than the path had in that year.
    path = sales_paths.resolve([_part([10, 50, 100, 90, 20])])
    (_, late), = sales_paths.levels(path, 5, delay=1)
    assert late == [10, 50, 90, 20, 10]


def test_a_what_if_moves_the_whole_path():
    path = sales_paths.resolve([_part([1000, 500])])
    inputs = _inputs(path)
    base = forecast.build(inputs)
    for key, value in (("sales_scale", 1.1), ("base_revenue", 1100.0)):
        moved = forecast.build({**inputs, "scalars": {**inputs["scalars"], key: value}})
        assert moved["revenue"] == pytest.approx([1.1 * v for v in base["revenue"]])


# ------------------------------------------------------------------------- the registers
def test_every_row_says_it_is_a_judgement_with_its_source():
    held = sales_paths.register()
    assert {ticker for ticker, _ in held} == {"BMY"}
    for (_, name), parts in held.items():
        for part in parts:
            assert part["source"].startswith("Independent audit"), name
            assert 0 < part["chance"] <= 1 and min(part["sales"]) >= 0, name
            assert len(part["years"]) == 20 and max(part["sales"]) > 0, name
            assert (part["follows"] is None) == (part["follows_odds"] is None), name


def test_every_company_line_on_a_path_is_in_the_companys_file():
    with (DATA / "company_lines" / "bmy.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(l for l in handle if not l.startswith("#")))
    lines = {r["line"].lower() for r in rows}
    assert lines and lines <= {name for _, name in sales_paths.register()}
    # What the filing reports as other growth products is on the two lines and once only.
    base = {r["line"]: float(r["value"]) for r in rows if r["key"] == "base_revenue"}
    assert base["Winrevair royalty"] + base["Other growth products"] == 1924
    assert "milvexian" in company_lines.carried(
        next(r["text_value"] for r in rows if r["key"] == "carries_product"
             and r["line"].startswith("Milvexian")))


def test_merck_is_paid_on_reblozyl_and_no_other_product_pays_for_it():
    merck, = [r for r in cost_structure.partner_profits()["BMY"] if r["partner"] == "Merck"]
    assert merck["products"] == ["reblozyl"]
    assert 0.20 < merck["royalty"] < 0.24          # tiered royalties of 20% to 24%
    # What leaves every product's cost of sales is what Reblozyl then pays.
    assert merck["cut"] * 48194 == pytest.approx(merck["royalty"] * 2327)


def test_the_payments_still_owed_are_taken_after_tax():
    owed, = [c for c in other_claims.curated()["BMY"] if c["item"] == "anniversary_payments"]
    assert owed["sign"] == -1 and owed["value"] == pytest.approx(1850 * 0.79)
    due, = [c for c in other_claims.curated()["BMY"] if c["item"] == "milestone_payable"]
    assert due["sign"] == -1 and due["value"] == pytest.approx(250 * 0.79)


# -------------------------------------------------------------------------- the research
def test_only_the_named_trials_no_asset_is_charged_for_are_added():
    view = {"named_trials": {2026: 100.0, 2027: 50.0, 2028: 10.0}}
    assert research_view.uncharged(view, {2026: 30.0, 2028: 25.0}) == {2026: 70.0, 2027: 50.0}
    assert research_view.uncharged(None, {2026: 30.0}) == {}
    assert research_view.for_company("LLY") is None


def test_the_return_scales_every_launch_and_the_flows_still_add_up():
    rules = dict(budget={"base": 100.0, "inflation": 0.02, "hold_until": 2030,
                         "blend_years": 5, "intensity": 0.2,
                         "going": {y: 1.0 for y in range(2026, 2120)}, "development": {}},
                 rate=0.3, lag=8, life=12, erosion_year1=0.5, erosion_decay=0.3,
                 ratios={"cogs": 0.1, "sga": 0.1, "other": 0.0, "royalty": 0.0, "tax": 0.2},
                 discount=0.07, base_year=2025, horizon=60, long_run_growth=0.02)
    plain = future_pipeline.programme(**rules)
    held = future_pipeline.programme(**rules, worth=0.756)
    assert plain["launch_scale"] is None
    assert held["launches_value"] == pytest.approx(0.756 * held["spend_value"])
    assert held["spend_value"] == plain["spend_value"]
    for before, after in zip(plain["flows"], held["flows"]):
        assert after["revenue"] == pytest.approx(before["revenue"] * held["launch_scale"])
        assert after["net"] == pytest.approx(after["fcff"] + after["research"])
    falling = future_pipeline.programme(**rules, worth=0.756, decay=0.037)
    assert falling["launches_value"] < held["launches_value"]


def test_the_page_says_the_research_figures_are_a_judgement():
    said = research_view.said({"as_of": "2026-12-31"}, spend=100.0, named=25.0, worth=0.756,
                              scale=0.63)
    assert said.startswith("A judgement") and "25%" in said and "76 cents" in said
    assert "120" in said
    assert research_view.said(None, spend=1.0, named=0.0, worth=None, scale=None) is None


# --- what a page says of a product on a path ------------------------------------------
def test_the_inputs_listed_are_the_ones_that_set_the_value():
    import forecast_tab_view as TV
    path = sales_paths.resolve([_part([100, 80]), _part([0, 50], 0.4, name="new use")])
    detail = {"result": {"sales_path": sales_paths.shown(path)}, "assumptions": [
        {"key": "revenue_growth_pct", "value": 0.05}, {"key": "cogs_pct", "value": 0.1},
        {"key": "penetration_peak_pct", "value": 0.2, "indication": "Asthma"}]}
    rows = TV._inputs(detail)
    assert [(r["k"], r["i"]) for r in rows] == [
        ("peak_yearly_sales_musd", "approved uses"), ("peak_yearly_sales_musd", "new use"),
        ("cogs_pct", None)]
    assert rows[0]["e"] == "judgement" and "if approved, $mm: 2026 100, 2027 80" in rows[0]["n"]
    # Every use lists its sales if approved, with its odds beside them.
    assert rows[1]["n"].startswith("At odds of 40%. Sales by year if approved, $mm: 2026 0, 2027 50")
    # With no path the rows are as they were.
    assert len(TV._inputs({"assumptions": detail["assumptions"], "result": {}})) == 3


def test_the_sliders_and_the_break_points_move_the_yearly_sales():
    import breakpoints
    import forecast_tab_view as TV
    built = forecast.build(_inputs(sales_paths.resolve([_part([1000, 900, 400, 100, 50])])))
    assert [s["k"] for s in TV.levers(built, {})] == ["volume", "wacc"]
    assert breakpoints._lever_evidence("sales_scale", [], built)[0] == "judgement"
    assert breakpoints._value_words({"key": "sales_scale", "kind": "scale"}, 1.5) == \
        "1.50 times the sales entered"


def test_each_year_entered_counts_as_a_judgement(tmp_path):
    import db
    import forecast_board
    path = tmp_path / "t.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'BMY', 'Bristol')")
    for i, name in ((1, "Orencia"), (2, "Unlisted")):
        conn.execute("INSERT INTO assets (id, owner_company_id, brand_name) VALUES (?, 1, ?)",
                     (i, name))
        for key in ("cogs_pct", "revenue_growth_pct"):
            conn.execute("INSERT INTO assumptions (asset_id, key, value, scenario, evidence,"
                         " source) VALUES (?, ?, 0.1, 'base', 'filed', 'a 10-K')", (i, key))
    got = forecast_board._evidence(conn, [1, 2], "BMY")
    assert got[1] == {"evidence": 1, "partial evidence": 0, "assumption": 20}
    assert got[2] == {"evidence": 2, "partial evidence": 0, "assumption": 0}
