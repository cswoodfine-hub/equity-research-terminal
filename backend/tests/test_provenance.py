"""Revenue provenance and the ceiling rule (provenance.py, forecast.ceiling_rule; roadmap R5
of the 2026-12-18 audit, findings W3-01, W3-02, W5-02, W6-06).

What can go wrong: a broker's figure read as the book's own build, a figure quoted only to
compare read as the one a build was solved to, parts of a line that do not add up to the
line, a split that does not reconcile to the value, a rating or a street comparison shown
on a value resting on the street's own figures, a growing line extrapolated past any
ceiling, or a mis-tagged quarter firing the rule."""

import copy
import csv
import math
import pathlib

import pytest

import call_log
import consensus
import db
import forecast as F
import provenance as P
import reliability
import street

BROKER_CEILING = {"key": "revenue_ceiling_musd", "indication": None,
                  "source": "Evaluate, 2026 Orphan Drug Report: forecast to reach sales of "
                            "$7.5 billion by 2032", "note": "the peak the growth rate is "
                            "solved to reach"}


# --- the rules ---------------------------------------------------------------------
def test_a_published_peak_is_read_by_whose_figure_it_is():
    assert P.peak_class("Guggenheim models approximately $6 billion in peak U.S. sales")[0] == "C"
    assert P.peak_class("GlobalData's Expiry Model puts revenue at $150mm by 2036")[0] == "C"
    assert P.peak_class("Novartis's own peak sales guidance, raised to USD 10 billion+")[0] == "B"
    assert P.peak_class("Verona management's unaudited prospective financial information")[0] == "B"
    assert P.peak_class("an analogue, not a published forecast: Skyclarys's peak")[0] == "E"
    assert P.peak_class("judgement: the level the label population allows")[0] == "E"
    assert P.peak_class("1,200,448 US adults x 40% treated x $20,000 net")[0] == "A"


def test_the_company_named_before_a_broker_makes_the_figure_its_own():
    """'Insmed's own published peak ... analysts' later in the sentence is still the
    company's figure."""
    text = ("Insmed's own published peak: more than $7 billion. Analysts put it lower")
    assert P.peak_class(text)[0] == "B"


def test_an_uptake_is_c_only_where_the_solve_names_the_broker():
    assert P.uptake_class("solved so the build's revenue equals GlobalData's forecast "
                          "for 2038")[0] == "C"
    assert P.uptake_class("solved to Verquvo's CMS Part D beneficiaries; GlobalData "
                          "publishes nothing newer")[0] == "A"
    assert P.uptake_class("solved: the share that brings the build to the company's own "
                          "peak sales guidance")[0] == "B"
    assert P.uptake_class("a judgement at one in ten")[0] == "A"


def test_a_forecast_quoted_only_to_compare_sets_nothing():
    text = ("a judgement: a fifth of the untreated pool a year || cross-check: the build "
            "solved to Guggenheim's figure would be higher")
    assert P.uptake_class(text)[0] == "A"


def test_a_placeholder_curve_is_a_proxy():
    assert P.uptake_class("placeholder for review: 5% of the eligible pool")[0] == "E"


def _built_marketed(notes=(), rule=None):
    return {"mode": "marketed", "notes": list(notes), "ceiling_rule": rule or {}}


def test_a_binding_broker_ceiling_sets_the_approved_business():
    rows = P._rows_by([BROKER_CEILING, {"key": "revenue_growth_pct", "indication": None,
                                        "source": "nine months as filed", "note": ""}])
    built = _built_marketed(["the approved business is held at 7,500mm, what the ceiling "
                             "leaves it, from 2031 onward"])
    assert P._marketed_base(built, rows)[0] == "C"


def test_a_ceiling_that_does_not_bind_leaves_the_line_an_extrapolation():
    rows = P._rows_by([BROKER_CEILING, {"key": "revenue_growth_pct", "indication": None,
                                        "source": "nine months as filed", "note": ""}])
    assert P._marketed_base(_built_marketed(), rows)[0] == "D"


def test_growth_solved_to_the_ceiling_is_set_by_it_even_where_a_run_rate_stood_in():
    """Leqvio's rate is solved to GlobalData's 3,400mm; a nine-month quarter on file read
    as a run rate above it, which once made the line read as an extrapolation."""
    rows = P._rows_by([
        {"key": "revenue_ceiling_musd", "indication": None,
         "source": "GlobalData's estimate of about USD 3.4 billion in 2030", "note": ""},
        {"key": "revenue_growth_pct", "indication": None,
         "source": "solved, not observed: the rate that carries 1,198mm to the peak below",
         "note": ""}])
    built = _built_marketed(["the stated ceiling of 3,400mm sits below the latest run rate,"
                             " Q3 2026 of 1,438mm, annualised to 5,752mm, so the run rate "
                             "is the ceiling"])
    assert P._marketed_base(built, rows)[0] == "C"


def test_a_ceiling_the_run_rate_replaced_is_no_longer_what_binds():
    rows = P._rows_by([BROKER_CEILING, {"key": "revenue_growth_pct", "indication": None,
                                        "source": "nine months as filed", "note": ""}])
    built = _built_marketed(["the stated ceiling of 7,500mm sits below the latest run rate,"
                             " so the run rate is the ceiling",
                             "the approved business is held at 9,000mm, what the ceiling "
                             "leaves it, from 2027 onward"])
    assert P._marketed_base(built, rows)[0] == "D"


def test_one_year_of_guidance_stays_an_extrapolation():
    rows = P._rows_by([{"key": "revenue_growth_pct", "indication": None,
                        "source": "Novo guides 2026 adjusted sales growth of 8-11%",
                        "note": ""}])
    assert P._marketed_base(_built_marketed(), rows)[0] == "D"


def test_a_line_the_ceiling_rule_holds_is_a_proxy():
    assert P._marketed_base(_built_marketed(rule={"status": "held", "multiple": 2.5}),
                            {})[0] == "E"


# --- the engine's parts -----------------------------------------------------------
def _chronic(**overrides):
    scalars = {"therapy_mode": "chronic", "net_price_per_patient": 0.01,
               "wacc": 0.10, "forecast_start_year": 2027, "forecast_years": 6,
               "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1, "tax_rate": 0.2,
               "pos": 1.0, "discontinuation_pct": 0.25}
    scalars.update(overrides)
    years = range(2027, 2033)
    return {"scalars": scalars, "indications": [
        {"name": "X", "scalars": {}, "series": {"new_patients": {y: 100 for y in years}}},
        {"name": "Y", "scalars": {}, "series": {"new_patients": {y: 40 for y in years}}},
        {"name": "Z", "scalars": {"net_price_per_patient": 0.03, "discontinuation_pct": 0.5},
         "series": {"new_patients": {y: 10 for y in years}}}]}


def _summed(built):
    parts = built["components"]
    return [sum(p["revenue"][i] for p in parts) for i in range(len(built["revenue"]))]


def test_the_parts_of_a_chronic_product_add_up_to_it():
    """Pooled indications, one at its own terms and an opening stock: the stock is linear
    in its starts and its opening, so the parts are exact."""
    built = F.build(_chronic(opening_treated_patients=500))
    names = [p["part"] for p in built["components"]]
    assert names == ["X", "Y", "opening", "Z"]
    assert _summed(built) == pytest.approx(built["revenue"], rel=1e-12)


def test_the_parts_of_a_one_time_product_add_up_to_it():
    built = F.build({
        "scalars": {"therapy_mode": "one_time", "net_price_per_patient": 1.8,
                    "wacc": 0.10, "forecast_start_year": 2027, "forecast_years": 3,
                    "cogs_per_patient": 0.1, "sga_pct": 0.2, "rd_pct": 0.1,
                    "tax_rate": 0.2, "pos": 1.0},
        "indications": [{"name": "X", "scalars": {},
                         "series": {"new_patients": {2027: 10, 2028: 20, 2029: 30}}},
                        {"name": "Y", "scalars": {"net_price_per_patient": 2.5},
                         "series": {"new_patients": {2027: 1, 2028: 2, 2029: 3}}}]})
    assert [p["part"] for p in built["components"]] == ["X", "Y"]
    assert _summed(built) == pytest.approx(built["revenue"], rel=1e-12)


def _marketed(actuals=None, **over):
    scalars = {"therapy_mode": "marketed", "base_revenue": 1000.0,
               "revenue_growth_pct": 0.60, "growth_fade_years": 5, "wacc": 0.085,
               "forecast_start_year": 2026, "forecast_years": 10,
               "terminal_growth_pct": 0.0, "cogs_pct": 0.14, "sga_pct": 0.15,
               "rd_pct": 0.2, "tax_rate": 0.15, "pos": 1.0}
    scalars.update(over)
    return {"scalars": scalars, "indications": [],
            "actuals": actuals if actuals is not None else [
                {"fiscal_year": 2026, "period": "Q2", "value": 300.0},
                {"fiscal_year": 2026, "period": "Q3", "value": 320.0}]}


def test_a_growing_line_with_no_ceiling_is_held_at_two_and_a_half_run_rates():
    built = F.build(_marketed())
    rule = built["ceiling_rule"]
    assert rule["status"] == "held"
    assert rule["run_rate"] == 1280.0 and rule["held_at"] == pytest.approx(3200.0)
    assert rule["ratio"] > F.CEILING_RULE_MULTIPLE
    assert max(built["revenue"]) == pytest.approx(3200.0)
    assert any("roadmap R5" in n for n in built["notes"])
    assert [p["part"] for p in built["components"]] == ["base"]
    assert _summed(built) == pytest.approx(built["revenue"], rel=1e-12)


def test_the_hold_only_ever_lowers_a_line():
    held = F.build(_marketed())
    waived = F.build(_marketed(revenue_ceiling_waived=1))
    assert waived["ceiling_rule"]["status"] == "waived"
    assert all(h <= w + 1e-9 for h, w in zip(held["revenue"], waived["revenue"]))
    assert held["rnpv"] < waived["rnpv"]


@pytest.mark.parametrize("over,actuals,status", [
    ({"revenue_growth_pct": 0.10}, None, "within"),
    ({"revenue_ceiling_musd": 5000.0}, None, "ceiling stated"),
    ({"revenue_growth_pct": -0.05}, None, "not growing"),
    ({}, [], "no run rate"),
])
def test_the_rule_says_why_it_did_not_hold(over, actuals, status):
    built = F.build(_marketed(actuals=actuals, **over))
    assert built["ceiling_rule"]["status"] == status
    unheld = F.build(_marketed(actuals=actuals, revenue_ceiling_waived=1, **over))
    assert built["revenue"] == unheld["revenue"]


def test_a_quarter_under_half_the_one_before_is_not_read_as_the_pace():
    """Kesimpta's third quarter of 2026 was on file at $1mm after $1,424mm: read as the
    pace, it would have held the line at $10mm."""
    actuals = [{"fiscal_year": 2026, "period": "Q2", "value": 1424.0},
               {"fiscal_year": 2026, "period": "Q3", "value": 1.0}]
    rate, label, note = F.rule_run_rate(actuals)
    assert rate == 1424.0 * 4 and "Q2 2026" in label and "partial or mis-tagged" in note
    built = F.build(_marketed(actuals=actuals, base_revenue=4426.0,
                              revenue_growth_pct=0.37))
    assert built["ceiling_rule"]["status"] == "within"


def test_a_half_year_filer_reads_its_half():
    rate, label, note = F.rule_run_rate([{"fiscal_year": 2026, "period": "H1",
                                          "value": 603.0}])
    assert rate == 1206.0 and note is None


def test_the_implied_peak_stops_at_the_loss_of_exclusivity():
    """A cliff inside the window ends the climb the rule reads."""
    unbounded = F.build(_marketed())["ceiling_rule"]["implied_peak"]
    bounded = F.build(_marketed(loe_year=2027))["ceiling_rule"]["implied_peak"]
    assert bounded < unbounded


# --- the company split and the gate -------------------------------------------------
def _line(name, parts, mode="marketed"):
    return {"name": name, "asset_id": hash(name) % 1000, "mode": mode,
            "provenance": [{"part": p, "class": c, "weight": w, "why": "x"}
                           for p, c, w in parts]}


def test_the_split_reconciles_to_the_enterprise_and_gates_above_a_quarter():
    lines = [(_line("A", [("base", "D", 1.0)]), 600.0, 0.0),
             (_line("B", [("base", "C", 0.75), ("L", "A", 0.25)]), 400.0, -50.0)]
    out = P.split(lines, streams_today=100.0, research_today=-20.0, costs_today=-130.0,
                  enterprise_today=900.0, equity=1000.0, per_share=0.5)
    assert out["by_class"] == {"A": 100.0, "B": 0.0, "C": 300.0, "D": 700.0, "E": -20.0}
    assert out["unreconciled"] == pytest.approx(0.0)
    assert out["c_share"] == pytest.approx(0.30) and out["gated"]
    assert out["c_per_share"] == pytest.approx(150.0)
    assert out["c_parts"][0]["name"] == "B"


def test_a_company_line_set_by_an_aggregator_counts_as_borrowed():
    """Sanofi's royalty from Alnylam goes where Evaluate's forecast of Amvuttra goes."""
    lines = [(_line("A", [("base", "D", 1.0)]), 600.0, 0.0)]
    given = dict(streams_today=300.0, research_today=0.0, costs_today=-100.0,
                 enterprise_today=800.0, equity=800.0, per_share=1.0)
    plain = P.split(lines, **given)
    out = P.split(lines, **given, streams_c=[("Amvuttra royalty", 80.0)])
    assert plain["by_class"]["C"] == 0.0 and plain["by_class"]["D"] == 900.0
    assert out["by_class"]["C"] == 80.0 and out["by_class"]["D"] == 820.0
    assert out["unreconciled"] == pytest.approx(0.0) and out["c_share"] == pytest.approx(0.10)
    assert out["c_parts"][0]["name"] == "Amvuttra royalty"


def test_equity_below_nil_is_measured_by_its_size():
    lines = [(_line("A", [("base", "C", 1.0)]), 10.0, 0.0)]
    small = P.split(lines, streams_today=0, research_today=0, costs_today=-110.0,
                    enterprise_today=-100.0, equity=-100.0, per_share=1.0)
    assert small["c_share"] == pytest.approx(0.10) and not small["gated"]
    unvalued = P.split(lines, streams_today=0, research_today=0, costs_today=0,
                       enterprise_today=10.0, equity=None, per_share=None)
    assert unvalued["c_share"] is None and not unvalued["gated"]


def test_the_gate_sits_above_a_quarter_exactly():
    assert not P.gated_share(0.25) and P.gated_share(0.2501)
    assert not P.gated_share(None) and not P.gated_share(math.nan)
    assert P.words(c_share=0.30) and P.words(c_share=0.10) is None
    assert "more than the whole" in P.words(c_share=1.4)


# --- the rating and the record ------------------------------------------------------
def _rated(value=100.0, close=60.0):
    return {"ok": True, "rating": "Strong buy", "value_today": value, "close": close,
            "basis": "the model's range"}


def test_a_gated_tier_two_company_is_not_rated_and_keeps_the_models_call():
    tier2 = next(t for t, r in reliability.load().items() if r["tier"] == 2)
    out = reliability.shown(_rated(), tier2, provenance={"gated": True, "c_share": 0.4})
    assert out["rating"] is None and out["model_rating"] == "Strong buy"
    assert out["gated"] and not out["rated"]
    assert out["not_rated"].startswith("Not rated: revenue set by brokers'")
    clear = reliability.shown(_rated(), tier2, provenance={"gated": False, "c_share": 0.1})
    assert clear["rating"] == "Strong buy" and clear["rated"] and not clear["gated"]


def test_a_gated_tier_three_company_gives_both_reasons():
    tier3 = next(t for t, r in reliability.load().items() if r["tier"] == 3)
    out = reliability.shown(_rated(), tier3, provenance={"gated": True, "c_share": 0.9})
    assert out["rating"] is None
    assert "Tier 3" in out["not_rated"] and "brokers'" in out["not_rated"]


def test_a_recorded_row_carrying_a_share_above_the_gate_shows_no_call():
    tier2 = next(t for t, r in reliability.load().items() if r["tier"] == 2)
    assert reliability.shown_call("Strong buy", 100.0, 60.0, tier2) == "Strong buy"
    assert reliability.shown_call("Strong buy", 100.0, 60.0, tier2, c_share=0.4) is None
    assert reliability.shown_call("Strong buy", 100.0, 60.0, tier2, c_share=None) == \
        "Strong buy"


def test_the_call_log_records_the_share(tmp_path):
    fair = {"ok": True, "equity_per_share": 10.0, "close": 8.0, "lenses": [],
            "rating": {"ok": True, "rating": None, "model_rating": "Buy", "close": 8.0},
            "provenance": {"c_share": 0.31}}
    row = call_log._call_row("2026-12-26", "AAA", fair, "biotech", "v", None)
    assert row["c_share"] == 0.31 and row["rating"] == "Buy"
    path = str(tmp_path / "c.db")
    db.init(path)
    conn = db.get_connection(path)
    try:
        assert "c_share" in {r[1] for r in conn.execute("PRAGMA table_info(model_calls)")}
    finally:
        conn.close()


# --- the street ---------------------------------------------------------------------
def _street_book(tmp_path, c_share):
    path = str(tmp_path / "s.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'AAA')")
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (2, 'BBB', 'BBB')")
    for tk, fv, share in (("AAA", 150.0, c_share), ("BBB", 60.0, None)):
        conn.execute("INSERT INTO model_calls (as_of, ticker, cohort, price, price_date,"
                     " fair_value, upside_12m, c_share) VALUES ('2026-12-26', ?, 'biotech',"
                     " 100.0, '2026-12-24', ?, ?, ?)", (tk, fv, fv / 100.0 - 1, share))
    for cid in (1, 2):
        conn.execute("INSERT INTO consensus_estimates (company_id, metric, period, value,"
                     " as_of, low, high, note) VALUES (?, 'PriceTarget', '12M', 140.0,"
                     " '2026-12-20', 120, 170, '6 buy, 0 hold, 0 sell')", (cid,))
    conn.commit()
    conn.close()
    return path


def test_a_book_resting_on_the_streets_figures_takes_no_stance(tmp_path):
    out = street.build(_street_book(tmp_path, 0.72))
    by = {r["ticker"]: r for r in out["rows"]}
    assert by["AAA"]["stance"] == "the book rests on the street's own figures"
    assert by["AAA"]["rests_on_street"]
    assert by["BBB"]["stance"] == "book below, street above"
    assert out["totals"]["readable"] == 1 and out["totals"]["rests_on_street"] == 1
    assert out["totals"]["alone"] == 1


def test_below_the_gate_the_stance_is_read_as_before(tmp_path):
    out = street.build(_street_book(tmp_path, 0.05))
    by = {r["ticker"]: r for r in out["rows"]}
    assert by["AAA"]["stance"] == "both above the price" and not by["AAA"]["rests_on_street"]


def test_mine_is_not_set_against_the_street_above_the_gate(tmp_path, monkeypatch):
    path = str(tmp_path / "c.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, 'NTLA', 'Intellia', 'USD')")
    conn.execute("INSERT INTO consensus_estimates (company_id, metric, period, value,"
                 " currency, source, as_of) VALUES (1, 'Revenue', 'FY2030', 1.0e9, 'USD',"
                 " 'fmp', '2026-12-01')")
    conn.execute("INSERT INTO model_calls (as_of, ticker, fair_value, price, c_share)"
                 " VALUES ('2026-12-26', 'NTLA', 5.39, 9.52, 3.79)")
    conn.commit()
    conn.close()
    import forecast_view
    monkeypatch.setattr(forecast_view, "company_rollup", lambda db_path, ticker: {
        "lines": [{"name": "nex-z"}], "combined": [(2030, 900.0)]})
    view = consensus.street_view(path, "NTLA")
    row = next(r for r in view["rows"] if r["period"] == "FY2030")
    assert row["mine"] == 900.0e6 and "mine_vs_street" not in row
    assert view["rests_on_street"].startswith("Mine is not set against the street")


# --- Book and data --------------------------------------------------------------------
def test_book_and_data_lists_the_values_resting_on_the_street_and_the_held_lines(tmp_path):
    import book_data as B
    path = str(tmp_path / "b.db")
    db.init(path)
    conn = db.get_connection(path)
    for t in ("AAA", "BBB"):
        conn.execute("INSERT INTO companies (ticker, name) VALUES (?, ?)", (t, t))
    conn.commit()
    conn.close()
    table = {
        "/companies/AAA/forecast-verdict": {
            "modelled": [{"name": "Grower", "ceiling_rule": {
                "status": "held", "ratio": 4.1, "run_rate_label": "Q3 2026 of 420mm",
                "held_at": 4200.0}}],
            "sotp": {"provenance": {"c_share": 0.6, "gated": True,
                                    "c_parts": [{"name": "Grower"}]}}},
        "/companies/BBB/forecast-verdict": {
            "modelled": [{"name": "Steady", "ceiling_rule": {"status": "within"}}],
            "sotp": {"provenance": {"c_share": 0.02, "gated": False}}}}
    got = {t["key"]: t for t in B.build(path, cached=lambda p: table.get(p),
                                        history_dir=tmp_path)["tiles"]}
    rests = got["rests_on_street"]
    assert (rests["count"], rests["whole"], rests["state"]) == (1, 2, "warn")
    assert rests["items"][0]["ticker"] == "AAA"
    held = got["ceiling_rule"]
    assert (held["count"], held["whole"]) == (1, 2)
    assert held["items"][0]["name"] == "Grower" and "4.1x" in held["items"][0]["why"]


# --- seeds rebuilt from patients ----------------------------------------------------------
SEEDS = pathlib.Path(P.__file__).resolve().parent.parent / "data" / "assumptions"


def _seed(name):
    with (SEEDS / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(l for l in handle if not l.lstrip().startswith("#")))


def test_ulixacaltamide_is_built_from_patients_and_names_the_broker_only_to_compare():
    """Audit W5-02: Guggenheim's US peak set 89% of the size of Praxis's equity. The seed
    builds the asset from a sourced pool, a measured uptake, persistence and a price, and
    the broker's figure stands only after the cross-check, where the rule stops reading."""
    rows = _seed("prax_ulixacaltamide.csv")
    asset = {r["key"]: r for r in rows if not r["indication"]}
    pool = {r["key"]: r for r in rows if r["indication"] == "Essential Tremor"}
    assert asset["therapy_mode"]["text_value"] == "chronic"
    assert "peak_revenue_musd" not in asset and "years_to_peak" not in asset
    for key in ("list_price_per_patient", "gross_to_net_pct", "discontinuation_pct"):
        assert asset[key]["value"] and asset[key]["source"], key
    for key in ("prevalence", "incidence", "eligible_pct", "penetration_peak_pct",
                "ramp_midpoint_year", "ramp_steepness", "exus_multiple"):
        assert pool[key]["value"] and pool[key]["source"], key
    text = P._text(pool["penetration_peak_pct"])
    assert P.uptake_class(text)[0] == "A"
    assert text.index("Guggenheim") > P.CROSS.search(text).start()


# --- the register and the book --------------------------------------------------------
def test_the_register_reads_only_classes_it_knows(tmp_path):
    path = tmp_path / "r.csv"
    path.write_text("# a comment\nticker,asset,part,class,reason,read_on\n"
                    "AAA,Drug,base,C,a broker,2026-12-26\n"
                    "AAA,Drug,Layer,Q,a typo,2026-12-26\n")
    got = P.readings(path)
    assert got[("drug", "base")]["class"] == "C" and ("drug", "layer") not in got


def test_every_reading_names_a_part_the_book_carries(book):
    """A reading for an asset or an indication the book no longer carries overrides
    nothing and would hide a rename."""
    with P.DATA.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(l for l in handle if not l.lstrip().startswith("#")))
    assert rows
    for row in rows:
        asset = book.execute(
            "SELECT id FROM assets WHERE COALESCE(brand_name, generic_name) = ?",
            (row["asset"],)).fetchall()
        assert len(asset) == 1, f"{row['asset']}: not exactly one asset by that name"
        if row["part"] != "base":
            found = book.execute(
                "SELECT 1 FROM assumptions a JOIN indications i ON i.id = a.indication_id"
                " WHERE a.asset_id = ? AND i.name = ? LIMIT 1",
                (asset[0][0], row["part"])).fetchone()
            assert found, f"{row['asset']}: no part named {row['part']}"
        assert row["class"] in P.CLASSES and row["reason"] and row["read_on"]


SAMPLE = ("NBIX", "PRAX", "BMY", "MRK", "NVO", "ROG")


def test_the_split_reconciles_and_the_parts_add_up_on_the_book(book):
    import forecast_view as V
    path = str(db.DB_PATH)
    for ticker in SAMPLE:
        verdict = V.company_verdict(path, ticker)
        if not verdict or not (verdict.get("sotp") or {}).get("provenance"):
            continue
        prov = verdict["sotp"]["provenance"]
        size = abs(prov["enterprise_today"]) or 1.0
        assert abs(prov["unreconciled"]) <= 1e-6 * size, ticker
        for line in verdict["modelled"]:
            if not line.get("counted"):
                continue
            state = V.asset_forecast(path, ticker, line["asset_id"])
            result = state["result"]
            assert _summed(result) == pytest.approx(result["revenue"], rel=1e-9,
                                                    abs=1e-6), (ticker, line["name"])
            weights = sum(p["weight"] for p in state["provenance"])
            assert weights == pytest.approx(1.0) or weights == 0.0, (ticker, line["name"])
            rule = result.get("ceiling_rule") or {}
            if rule.get("status") == "held":
                base = next(p for p in result["components"] if p["part"] == "base")
                assert max(base["revenue"]) <= rule["held_at"] + 1e-6
            elif rule.get("status") == "within":
                assert rule["ratio"] <= F.CEILING_RULE_MULTIPLE + 1e-9
