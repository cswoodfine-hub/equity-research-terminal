"""Revenue no asset carries, and coverage measured against what was actually reported.

The company call measured its coverage against the product rows on file, which are only
what the data sets tag: 94% of Vertex, 64% of Johnson & Johnson. A fully modelled J&J
would have read 100% with a third of the company invisible. Streams are the lines a filer
reports and does not split, run through the marketed engine, so the model can reconcile
to the reported total; the denominator is that total; and what has neither a row nor a
line is named.
"""

import pytest

import company_lines
import db
import forecast_view
import sales_paths

MM = 1e6


def _seed(tmp_path, *, reported=None, stream=True, placeholder_asset=False):
    tmp_path.mkdir(parents=True, exist_ok=True)   # a second seed lives in a subdir
    path = str(tmp_path / "s.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'VRTX', 'Vertex')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Trikafta', 1)")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (2, 1, 'Kalydeco', 1)")
    # Two tagged products, one modelled. Values in dollars, as asset_revenue holds them.
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit,"
                 " source) VALUES (1, 2025, 'FY', ?, 'USD', 'test')", (10_000 * MM,))
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit,"
                 " source) VALUES (2, 2025, 'FY', ?, 'USD', 'test')", (1_000 * MM,))
    if reported is not None:
        conn.execute(
            "INSERT INTO financials (company_id, period_end, period_type, metric, value,"
            " unit, fiscal_year, fiscal_period) VALUES (1, '2025-12-31', 'FY',"
            " 'Revenues', ?, 'USD', 2025, 'FY')", (reported * MM,))
    conn.execute(
        "INSERT INTO financials (company_id, period_end, period_type, metric, value,"
        " unit, fiscal_year, fiscal_period) VALUES (1, '2025-12-31', 'FY',"
        " 'WeightedAverageDilutedShares', 100000000, 'shares', 2025, 'FY')")
    marketed = [("therapy_mode", None, "marketed"), ("base_revenue", 10_000, None),
                ("revenue_growth_pct", 0.02, None), ("wacc", 0.08, None),
                ("forecast_start_year", 2026, None), ("forecast_years", 5, None),
                ("cogs_pct", 0.1, None), ("sga_pct", 0.1, None), ("rd_pct", 0.1, None),
                ("tax_rate", 0.2, None), ("pos", 1.0, None)]
    for key, value, text in marketed:
        conn.execute("INSERT INTO assumptions (asset_id, key, value, text_value, source)"
                     " VALUES (1, ?, ?, ?, 'test')", (key, value, text))
    if placeholder_asset:
        conn.execute("INSERT INTO assets (id, owner_company_id, generic_name,"
                     " is_marketed) VALUES (3, 1, 'Pipeline', 0)")
        conn.execute("INSERT INTO indications (id, name) VALUES (1, 'Obesity')")
        for key, value, text, ind in [
                ("therapy_mode", None, "chronic", None),
                ("net_price_per_patient", 0.01, None, None),
                ("discontinuation_pct", 0.3, None, None), ("wacc", 0.09, None, None),
                ("forecast_start_year", 2026, None, None),
                ("forecast_years", 5, None, None), ("cogs_pct", 0.1, None, None),
                ("sga_pct", 0.1, None, None), ("rd_pct", 0.1, None, None),
                ("tax_rate", 0.2, None, None), ("pos", 0.5, None, None),
                ("prevalence", 1_000_000, None, 1), ("eligible_pct", 0.5, None, 1),
                ("incidence", 50_000, None, 1), ("ramp_steepness", 1.2, None, 1)]:
            conn.execute("INSERT INTO assumptions (asset_id, indication_id, key, value,"
                         " text_value, source) VALUES (3, ?, ?, ?, ?, 'test')",
                         (ind, key, value, text))
    if stream:
        company_lines.save(conn, 1, "Royalties", [
            {"key": "base_revenue", "value": 500, "source": "test"},
            {"key": "revenue_growth_pct", "value": 0.0, "source": "test"},
            {"key": "wacc", "value": 0.08, "source": "test"},
            {"key": "forecast_start_year", "value": 2026, "source": "test"},
            {"key": "forecast_years", "value": 5, "source": "test"},
            {"key": "cogs_pct", "value": 0.0, "source": "test"},
            {"key": "sga_pct", "value": 0.0, "source": "test"},
            {"key": "rd_pct", "value": 0.0, "source": "test"},
            {"key": "tax_rate", "value": 0.2, "source": "test"}])
    conn.commit()
    conn.close()
    return path


def test_coverage_is_measured_against_the_reported_total(tmp_path):
    """11,000 of tagged rows, 500 of stream, 12,000 reported. The old denominator was
    11,000 and would have called 10,000 of modelled assets 91%. It is 87.5% of the
    company, and 500 of it is in no row and no line."""
    v = forecast_view.company_verdict(_seed(tmp_path, reported=12_000), "VRTX")
    c = v["coverage"]
    assert c["basis"] == "reported total"
    assert c["reported_revenue"] == pytest.approx(12_000 * MM)
    assert c["tagged_revenue"] == pytest.approx(11_000 * MM)
    assert c["modelled_revenue"] == pytest.approx(10_000 * MM)
    assert c["stream_revenue"] == pytest.approx(500 * MM)
    assert c["untagged_revenue"] == pytest.approx(500 * MM)
    assert c["share"] == pytest.approx(10_500 / 12_000)


def test_without_a_reported_total_the_rows_are_the_denominator_and_say_so(tmp_path):
    v = forecast_view.company_verdict(_seed(tmp_path, reported=None), "VRTX")
    c = v["coverage"]
    assert c["basis"] == "tagged rows"
    assert c["untagged_revenue"] is None
    assert c["share"] == pytest.approx(10_500 / 11_000)


def test_a_stream_is_valued_and_counted(tmp_path):
    v = forecast_view.company_verdict(_seed(tmp_path, reported=12_000), "VRTX")
    assert [s["line"] for s in v["streams"]] == ["Royalties"]
    stream = v["streams"][0]
    assert stream["rnpv"] > 0
    assert stream["per_share"] == pytest.approx(stream["rnpv"] * MM / 100_000_000)
    only_asset = forecast_view.company_verdict(
        _seed(tmp_path / "b", reported=12_000, stream=False), "VRTX")
    assert v["per_share"] > only_asset["per_share"]


def test_a_stream_is_in_the_revenue_build(tmp_path):
    rollup = forecast_view.company_rollup(_seed(tmp_path, reported=12_000), "VRTX")
    combined = dict(rollup["combined"])
    assert combined[2026] == pytest.approx(10_000 * 1.02 + 500)


def test_a_line_named_for_a_valued_product_is_not_counted_twice(tmp_path):
    """Elahere and Livdelzi on 2026-11-28: each had a company line, written when no
    asset carried it, and then a seed file of its own, and both were valued. The product
    model wins; the line is named with the reason. A line whose product is on file but
    not valued (Yeztugo, refused for want of a growth rate) still counts."""
    path = _seed(tmp_path, reported=12_000)
    conn = db.get_connection(path)
    rows = [{"key": "base_revenue", "value": 700, "source": "test"},
            {"key": "revenue_growth_pct", "value": 0.0, "source": "test"},
            {"key": "wacc", "value": 0.08, "source": "test"},
            {"key": "forecast_start_year", "value": 2026, "source": "test"},
            {"key": "forecast_years", "value": 5, "source": "test"},
            {"key": "cogs_pct", "value": 0.0, "source": "test"},
            {"key": "sga_pct", "value": 0.0, "source": "test"},
            {"key": "rd_pct", "value": 0.0, "source": "test"},
            {"key": "tax_rate", "value": 0.2, "source": "test"}]
    company_lines.save(conn, 1, "trikafta", rows)      # the valued product, any case
    company_lines.save(conn, 1, "Kalydeco", rows)      # on file, no model of its own
    conn.commit()
    conn.close()
    rollup = forecast_view.company_rollup(path, "VRTX")
    assert sorted(s["line"] for s in rollup["streams"]) == ["Kalydeco", "Royalties"]
    assert [r["line"] for r in rollup["stream_refused"]] == ["trikafta"]
    assert "not counted a second time" in rollup["stream_refused"][0]["missing"][0]
    assert dict(rollup["combined"])[2026] == pytest.approx(10_000 * 1.02 + 500 + 700)


def test_a_placeholder_asset_is_drawn_and_not_counted(tmp_path):
    path = _seed(tmp_path, reported=12_000, placeholder_asset=True)
    v = forecast_view.company_verdict(path, "VRTX")
    names = {m["name"]: m for m in v["modelled"]}
    assert "Pipeline" in names and names["Pipeline"]["counted"] is False
    assert [p["name"] for p in v["placeholders"]] == ["Pipeline"]
    assert "Pipeline" not in [r["name"] for r in v["refused"]]
    counted_only = forecast_view.company_verdict(
        _seed(tmp_path / "b", reported=12_000), "VRTX")
    assert v["per_share"] == pytest.approx(counted_only["per_share"])
    rollup = forecast_view.company_rollup(path, "VRTX")
    line = next(l for l in rollup["lines"] if l["name"] == "Pipeline")
    assert max(line["revenue_share"]) > 0            # it is in the build


def test_save_refuses_a_key_a_line_cannot_carry(tmp_path):
    path = _seed(tmp_path, reported=12_000)
    conn = db.get_connection(path)
    with pytest.raises(ValueError):
        company_lines.save(conn, 1, "Royalties", [{"key": "prevalence", "value": 1}])
    conn.close()


def test_seeds_bootstrap_and_the_file_corrects_a_row_it_disagrees_with(tmp_path):
    """Nothing but the file writes a company line, so a row the book holds at one figure
    while the file says another is the file's to correct. Lilly's five lines sat on
    first-half anchors from 2026-10-29 because the loader only inserted."""
    path = _seed(tmp_path, reported=12_000)
    seeds = tmp_path / "seeds"
    seeds.mkdir()
    (seeds / "vrtx.csv").write_text(
        "ticker,line,scenario,key,value,text_value,unit,source,note\n"
        "VRTX,Royalties,base,base_revenue,999,,mm USD,seed,\n"
        "VRTX,Milestones,base,base_revenue,40,,mm USD,seed,\n")
    conn = db.get_connection(path)
    got = company_lines.load_seeds(conn, seeds)
    assert got["written"] == 1 and got["corrected"] >= 1
    by_line = {e["line"]: e["scalars"]["base_revenue"] for e in company_lines.load(conn, 1)}
    assert by_line["Royalties"] == 999                # the file wins
    assert by_line["Milestones"] == 40
    # and a second load, with nothing changed, moves nothing
    again = company_lines.load_seeds(conn, seeds)
    assert again["written"] == 0 and again["corrected"] == 0
    conn.close()


def test_a_line_taken_out_of_its_file_leaves_the_book(tmp_path):
    """Sanofi's launches line held two products that have models of their own. The loader
    only ever wrote, so a book that held the line went on valuing it after it left the
    file. A company the files do not name keeps what it holds."""
    path = _seed(tmp_path, reported=12_000)
    seeds = tmp_path / "seeds"
    seeds.mkdir()
    header = "ticker,line,scenario,key,value,text_value,unit,source,note\n"
    kept = "VRTX,Royalties,base,base_revenue,999,,mm USD,seed,\n"
    (seeds / "vrtx.csv").write_text(
        header + kept + "VRTX,Launches,base,base_revenue,16,,mm USD,seed,\n")
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (99, 'OTHR', 'Other')")
    company_lines.save(conn, 99, "Royalties", [{"key": "base_revenue", "value": 5}])
    company_lines.load_seeds(conn, seeds)
    assert "Launches" in {e["line"] for e in company_lines.load(conn, 1)}
    (seeds / "vrtx.csv").write_text(header + kept)
    got = company_lines.load_seeds(conn, seeds)
    assert got["retracted"] == 1 and got["written"] == 0
    assert {e["line"] for e in company_lines.load(conn, 1)} == {"Royalties"}
    assert [e["line"] for e in company_lines.load(conn, 99)] == ["Royalties"]
    conn.close()


# --- what a line reports, for the portfolio rather than the forecast -------

def test_reported_names_the_line_and_the_year_it_earned_in(tmp_path):
    """The portfolio shows one fiscal year of reported revenue. A line's base_revenue is
    the last completed year, which is the year before the forecast starts, and without
    that year the mix cannot know whether the line belongs on the chart it is drawing."""
    path = _seed(tmp_path)
    conn = db.get_connection(path)
    out = company_lines.reported(conn, 1)
    conn.close()
    assert [(r["line"], r["base_revenue"], r["base_year"]) for r in out] == [
        ("Royalties", 500, 2025)]


def test_reported_carries_the_source_so_the_wedge_can_be_checked(tmp_path):
    path = _seed(tmp_path)
    conn = db.get_connection(path)
    out = company_lines.reported(conn, 1)
    conn.close()
    assert out[0]["source"] == "test"


def test_a_line_with_no_base_revenue_is_left_out(tmp_path):
    """A line seeded with margins and no base is not revenue, and drawing it as a wedge
    would invent one."""
    path = _seed(tmp_path)
    conn = db.get_connection(path)
    company_lines.save(conn, 1, "Empty", [{"key": "wacc", "value": 0.08,
                                           "source": "test"}])
    conn.commit()
    out = company_lines.reported(conn, 1)
    conn.close()
    assert [r["line"] for r in out] == ["Royalties"]


def test_a_line_with_no_start_year_reports_no_year(tmp_path):
    """Returned, but with base_year None, so the caller leaves it off a dated chart
    rather than guessing which year it belongs to."""
    path = _seed(tmp_path)
    conn = db.get_connection(path)
    conn.execute("DELETE FROM company_lines WHERE key = 'forecast_start_year'")
    conn.commit()
    out = company_lines.reported(conn, 1)
    conn.close()
    assert out[0]["base_year"] is None


def test_reported_lines_come_back_largest_first(tmp_path):
    """The mix draws them in order, and a legend that jumps around between refreshes
    reads as instability in the data rather than in the sort."""
    path = _seed(tmp_path)
    conn = db.get_connection(path)
    company_lines.save(conn, 1, "Bigger", [
        {"key": "base_revenue", "value": 900, "source": "test"},
        {"key": "forecast_start_year", "value": 2026, "source": "test"}])
    conn.commit()
    out = company_lines.reported(conn, 1)
    conn.close()
    assert [r["line"] for r in out] == ["Bigger", "Royalties"]


def _second_reading(path, tmp_path, monkeypatch, value):
    """An asset holding the application the link file joins to Trikafta, with its own
    full-year row: Pfizer's Inflectra beside Inflectra / Remsima."""
    import loe_link
    links = tmp_path / "loe_link.csv"
    links.write_text("ticker,asset,application_number,note,reference_product\n"
                     "VRTX,Trikafta,NDA212273,the line's application,\n")
    monkeypatch.setattr(loe_link, "LINK_FILE", links)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, internal_code,"
                 " is_marketed) VALUES (5, 1, 'Trikafta tablets', 'NDA212273', 1)")
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit,"
                 " source) VALUES (5, 2025, 'FY', ?, 'USD', 'exhibit')", (value * MM,))
    conn.commit()
    conn.close()
    return forecast_view.company_verdict(path, "VRTX")["coverage"]


def test_one_figure_read_from_two_filings_is_counted_once(tmp_path, monkeypatch):
    c = _second_reading(_seed(tmp_path, reported=12_000), tmp_path, monkeypatch, 10_000)
    assert c["tagged_revenue"] == pytest.approx(11_000 * MM)
    assert c["untagged_revenue"] == pytest.approx(500 * MM)
    assert "Trikafta tablets" not in [u["name"] for u in c["unmodelled"]]


def test_a_different_figure_on_the_same_application_still_counts(tmp_path, monkeypatch):
    c = _second_reading(_seed(tmp_path, reported=12_000), tmp_path, monkeypatch, 300)
    assert c["tagged_revenue"] == pytest.approx(11_300 * MM)
    assert "Trikafta tablets" in [u["name"] for u in c["unmodelled"]]


def test_a_line_that_is_one_molecule_loses_exclusivity_like_a_product():
    scalars = {"therapy_mode": "marketed", "base_revenue": 1000.0, "revenue_growth_pct": 0.0,
               "terminal_growth_pct": 0.0,
               "forecast_start_year": 2026, "forecast_years": 10, "pos": 1.0,
               "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1, "tax_rate": 0.2,
               "wacc": 0.08}
    held = company_lines.build({"line": "Royalty", "scalars": scalars})
    lost = company_lines.build({"line": "Royalty", "scalars": {
        **scalars, "loe_year": 2029, "erosion_year1_pct": 0.625, "erosion_decay_pct": 0.2}})
    assert held["ok"] and lost["ok"]
    revenue = dict(zip(lost["result"]["years"], lost["result"]["revenue_after_loe"]))
    # The LOE year takes half the year-one drop, the loss falling at its middle, and the
    # year after it the whole drop, as before (audit W3-14).
    assert revenue[2029] == pytest.approx(1000.0 * (0.5 + 0.5 * 0.375))
    assert revenue[2030] == pytest.approx(375.0)
    assert lost["result"]["rnpv"] < held["result"]["rnpv"]
    defaulted = company_lines.build({"line": "Royalty", "scalars": {**scalars, "loe_year": 2029}})
    assert dict(zip(defaulted["result"]["years"], defaulted["result"]["revenue_after_loe"]))[2030] == pytest.approx(750.0)


def test_revenue_earned_outside_the_reported_total_is_not_coverage_of_it(tmp_path):
    path = _seed(tmp_path, reported=12_000)
    conn = db.get_connection(path)
    company_lines.save(conn, 1, "Other revenues", [
        {"key": "base_revenue", "value": 2_000, "source": "filed beside net sales"},
        {"key": "in_reported_revenue", "value": 0, "source": "sits outside the reported total"}])
    conn.commit()
    streams = [{"line": "Kalydeco/Orkambi/Symdeko", "base_revenue": 1_000, "in_reported_revenue": True},
               {"line": "Other revenues", "base_revenue": 2_000, "in_reported_revenue": False}]
    got = forecast_view._revenue_coverage(conn, 1, [1], streams)
    assert got["share"] == pytest.approx((10_000 + 1_000) / 12_000)
    assert got["outside_reported_revenue"] == pytest.approx(2_000 * MM)
    assert [s["name"] for s in got["outside_lines"]] == ["Other revenues"]
    conn.close()


def _seed_rows(folder):
    import csv
    import pathlib
    rows = []
    for path in sorted((pathlib.Path(company_lines.DATA_DIR) / folder).glob("*.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            rows += [dict(r, file=path.name) for r in csv.DictReader(
                l for l in handle if not l.lstrip().startswith("#"))]
    return rows


def test_revenue_that_is_not_a_medicine_sold_buys_no_launches():
    """The rule in company_lines.KEYS, held on the seeds: a line named for royalties,
    profit shares, contract manufacturing, licensing or services carries
    buys_launches 0, and every flag, on a line or an asset, says why."""
    import re
    rows = _seed_rows("company_lines")
    flagged = {(r["ticker"], r["line"]) for r in rows
               if r["key"] == "buys_launches" and float(r["value"]) == 0}
    passive = re.compile(r"royalt|profit shar|contract manufactur|licensing|services"
                         r"|^other revenues$", re.I)
    named = {(r["ticker"], r["line"]) for r in rows if passive.search(r["line"])}
    assert named and named <= flagged, sorted(named - flagged)
    for r in rows + _seed_rows("assumptions"):
        if r["key"] == "buys_launches":
            assert (r.get("source") or "").strip(), r


def test_a_line_seeded_to_run_off_keeps_running_off_past_its_horizon():
    """A basket that shows a decline carries it as its terminal rate, so the future
    pipeline's book sees it fall after the forecast instead of holding flat for ever."""
    import future_pipeline as FP
    scalars = {"therapy_mode": "marketed", "base_revenue": 1000.0,
               "revenue_growth_pct": -0.10, "terminal_growth_pct": -0.05,
               "growth_fade_years": 5, "forecast_start_year": 2026, "forecast_years": 10,
               "pos": 1.0, "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1,
               "tax_rate": 0.2, "wacc": 0.08}
    runs = company_lines.build({"line": "Established brands", "scalars": scalars})
    flat = company_lines.build({"line": "Established brands",
                                "scalars": {**scalars, "terminal_growth_pct": 0.0}})
    assert runs["ok"] and flat["ok"]
    tail = runs["result"]["terminal_tail"]
    assert tail["growth"] == pytest.approx(-0.05)
    revenue = dict(zip(runs["result"]["dcf_years"],
                       [r["revenue"] for r in runs["result"]["pnl"]]))
    later = list(range(2036, 2046))
    book = FP.book_revenue([{"revenue": revenue, "tail": tail}], later, 0.25, 0.2)
    assert book[2036] == pytest.approx(revenue[2035] * 0.95)
    assert book[2045] == pytest.approx(revenue[2035] * 0.95 ** 10)
    assert runs["result"]["rnpv"] < flat["result"]["rnpv"]


# Lines the future pipeline's book carries flat or growing for ever, each because its
# own reported history shows no decline to fit (docs/company_lines.md). A line joins
# this list only once its filings have been read and show none.
_HELD_WITHOUT_A_DECLINE = {
    ("ABBV", "Elahere"), ("ABBV", "Epkinly"), ("ABBV", "Other Aesthetics"),
    ("ABBV", "Other Oncology"), ("BIIB", "Leqembi collaboration"),
    ("GILD", "Established products"), ("GSK", "Specialty other"),
    ("LLY", "Other immunology"), ("LLY", "Other oncology"),
    ("MRK", "Other Pharmaceutical"), ("NVO", "Rare blood disorders not broken out"),
    ("NVO", "Rare endocrine disorders"), ("PFE", "All other Specialty Care"),
    ("PFE", "Oncology biosimilars")}


def test_a_line_held_flat_for_ever_is_one_whose_filings_show_no_decline():
    lines: dict = {}
    for r in _seed_rows("company_lines"):
        if (r.get("scenario") or "base") == "base":
            lines.setdefault((r["ticker"], r["line"]), {})[r["key"]] = r["value"]
    held = {k for k, v in lines.items()
            if float(v.get("buys_launches") or 1) != 0 and not v.get("loe_year")
            and float(v.get("terminal_growth_pct") or 0) >= 0
            # A line on a sales path takes neither: its years are entered, and it halves after.
            and not sales_paths.for_name(*k)}
    assert held == _HELD_WITHOUT_A_DECLINE, (sorted(held - _HELD_WITHOUT_A_DECLINE),
                                             sorted(_HELD_WITHOUT_A_DECLINE - held))


def test_a_product_row_a_line_carries_is_counted_once_and_not_listed(tmp_path):
    """GSK's Seretide/Advair row is written to its Advair Diskus 500/50 asset for the
    launch record and valued as a company line. Coverage counted the 858 as the line and
    again as a product valued at nothing, and untagged revenue read 850 below nil. The
    line names the asset it carries, so the row is the line's."""
    path = _seed(tmp_path, reported=12_000)
    conn = db.get_connection(path)
    streams = [{"line": "Kalydeco/Orkambi/Symdeko", "base_revenue": 1_000,
                "in_reported_revenue": True, "carries_product": "Kalydeco"}]
    got = forecast_view._revenue_coverage(conn, 1, [1], streams)
    assert got["unmodelled"] == []
    assert got["tagged_revenue"] == pytest.approx(10_000 * MM)
    assert got["untagged_revenue"] == pytest.approx(1_000 * MM)
    # Without the name the same row is listed and the line counted on top of it.
    got = forecast_view._revenue_coverage(
        conn, 1, [1], [{**streams[0], "carries_product": None}])
    assert [u["name"] for u in got["unmodelled"]] == ["Kalydeco"]
    assert got["untagged_revenue"] == pytest.approx(0)
    conn.close()


def test_the_carried_product_reaches_coverage_from_the_seeded_line(tmp_path):
    path = _seed(tmp_path, reported=12_000, stream=False)
    conn = db.get_connection(path)
    company_lines.save(conn, 1, "Kalydeco/Orkambi/Symdeko", [
        {"key": "base_revenue", "value": 1_000, "source": "test"},
        {"key": "revenue_growth_pct", "value": 0.0, "source": "test"},
        {"key": "wacc", "value": 0.08, "source": "test"},
        {"key": "forecast_start_year", "value": 2026, "source": "test"},
        {"key": "forecast_years", "value": 5, "source": "test"},
        {"key": "cogs_pct", "value": 0.0, "source": "test"},
        {"key": "sga_pct", "value": 0.0, "source": "test"},
        {"key": "rd_pct", "value": 0.0, "source": "test"},
        {"key": "tax_rate", "value": 0.2, "source": "test"},
        {"key": "carries_product", "text_value": "Kalydeco", "source": "test"}])
    conn.commit()
    conn.close()
    v = forecast_view.company_verdict(path, "VRTX")
    assert v["sotp"]["not_valued"] == []
    assert v["coverage"]["untagged_revenue"] == pytest.approx(1_000 * MM)


def test_a_line_names_the_products_it_carries(tmp_path):
    """The line's own seed names them as their seed files do, ";" between two, by brand or
    by generic name; a product it does not name is not its."""
    path = _seed(tmp_path, reported=12_000, stream=False)
    conn = db.get_connection(path)
    company_lines.save(conn, 1, "Vaccines other", [
        {"key": "carries_product", "text_value": "Fluzone, Fluzone High Dose; Flublok",
         "source": "test"}])
    assert company_lines.carrier(conn, 1, "fluzone, fluzone high dose", None) == "Vaccines other"
    assert company_lines.carrier(conn, 1, None, "Flublok ") == "Vaccines other"
    assert company_lines.carrier(conn, 1, "Fluzone") is None
    assert company_lines.carrier(conn, 2, "Flublok") is None
    assert company_lines.carrier(conn, 1, None, "") is None
    conn.close()


def test_a_nil_year_is_not_revenue_carried_at_nothing(tmp_path):
    """Merck files Remicade's 2025 as a dash: the rights went back to Johnson & Johnson
    in 2024. A nil row is no revenue, so it is not listed as revenue valued at nothing."""
    path = _seed(tmp_path, reported=12_000, stream=False)
    conn = db.get_connection(path)
    conn.execute("UPDATE asset_revenue SET value = 0 WHERE asset_id = 2")
    conn.commit()
    got = forecast_view._revenue_coverage(conn, 1, [1], [])
    assert got["unmodelled"] == []
    conn.close()


def test_a_business_that_sells_no_medicine_holds_its_real_size_and_a_royalty_does_not():
    """Accuracy plan D4 (2026-12-27): expected inflation on the lines that are businesses of
    their own; royalties, profit shares and collaboration income stay at nil, since each
    rests on another company's product."""
    import csv
    import re

    income = re.compile(r"royalt|profit shar|collaborat|licens|milestone|other revenues", re.I)
    rows: dict = {}
    for path in company_lines.SEED_DIR.glob("*.csv"):
        with path.open(newline="", encoding="utf-8") as handle:
            for r in csv.DictReader(l for l in handle if not l.lstrip().startswith("#")):
                rows.setdefault((r["ticker"], r["line"]), {})[r["key"]] = r["value"]
    seen = set()
    for (ticker, line), keys in rows.items():
        if keys.get("buys_launches") not in ("0", "0.0"):
            continue
        growth = float(keys.get("terminal_growth_pct") or 0.0)
        if income.search(line):
            assert growth <= 0.0, (ticker, line)
        elif growth > 0:
            assert 0.015 < growth < 0.03, (ticker, line)
            seen.add((ticker, line))
    assert {("BAYN", "Crop Science"), ("BAYN", "Consumer Health"), ("ROG", "Diagnostics")} <= seen
    # VaxServe resells other companies' vaccines and has shrunk every year on file, so it is
    # held flat (Sanofi's audit, 2026-12-28).
    assert float(rows[("SNY", "VaxServe and manufacturing services")]["terminal_growth_pct"]) == 0.0


def test_a_product_a_partner_makes_is_valued_at_what_the_partner_is_paid(tmp_path):
    """Sanofi sells Aldurazyme and BioMarin makes it. The book's asset is BioMarin's, so
    Sanofi's EUR 305mm sat in no line until 2026-12-28, and its file named an asset Sanofi
    does not hold. It is a line now, and its cost of goods is BioMarin's 39.5% to 50%."""
    path = str(tmp_path / "sny.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'SNY', 'Sanofi')")
    company_lines.load_seeds(conn)
    [line] = [e for e in company_lines.load(conn, 1) if e["line"] == "Aldurazyme"]
    conn.close()
    assert line["scalars"]["base_revenue"] == 305.0
    assert 0.395 <= line["scalars"]["cogs_pct"] <= 0.50
    assert line["scalars"]["rd_pct"] == 0.0            # a medicine: research is the company's
    assert not (company_lines.DATA_DIR / "assumptions" / "sny_aldurazyme.csv").exists()


def test_a_royalty_on_a_product_its_seller_means_to_replace_carries_the_chance_of_it():
    """Alnylam pays Sanofi on Amvuttra and nothing on nucresiran, the drug it plans next. The
    line is the expectation: whole if the newer drug fails, falling as Onpattro fell if not."""
    import forecast as F
    scalars = {"therapy_mode": "marketed", "base_revenue": 1000.0, "revenue_growth_pct": 0.0,
               "terminal_growth_pct": 0.0, "forecast_start_year": 2027, "forecast_years": 12,
               "pos": 1.0, "cogs_pct": 0.0, "sga_pct": 0.0, "rd_pct": 0.0, "tax_rate": 0.2,
               "wacc": 0.08, "loe_year": 2036, "erosion_year1_pct": 1.0,
               "erosion_decay_pct": 0.0}
    switch = {"successor_year": 2030, "successor_year1_pct": 0.364,
              "successor_decay_pct": 0.413}

    def path(**over):
        built = company_lines.build({"line": "Royalty", "scalars": {**scalars, **over}})
        assert built["ok"], built
        return dict(zip(built["result"]["years"], built["result"]["revenue_after_loe"]))
    alone, planned = path(), path(**switch, successor_odds=0.4554)
    certain = path(**switch, successor_odds=1.0)
    assert path(**switch, successor_odds=0.0) == alone
    assert planned[2029] == alone[2029] == 1000.0
    for year in range(2030, 2036):
        kept = F.kept(year, 2030.5, 0.364, 0.413)
        assert certain[year] == pytest.approx(1000.0 * kept)
        assert planned[year] == pytest.approx(1000.0 * (1.0 - 0.4554 * (1.0 - kept)))
    assert certain[2031] == pytest.approx(636.0)          # the whole first-year drop
    assert certain[2032] == pytest.approx(636.0 * 0.587)
    assert planned[2038] == 0.0                           # the term ends either way


def test_sanofis_amvuttra_royalty_follows_the_terminals_own_forecast_of_the_product():
    """One product, two companies: what Alnylam is forecast to sell is what Sanofi is paid
    on, by the tiers Alnylam files (10-Q 0001178670-26-000076). A change to Alnylam's file
    asks for a change to Sanofi's."""
    tiers = ((150.0, 0.15), (300.0, 0.175), (500.0, 0.20), (1500.0, 0.25),
             (float("inf"), 0.30))

    def royalty(sales):
        paid = low = 0.0
        for top, rate in tiers:
            paid += rate * max(0.0, min(sales, top) - low)
            low = top
        return paid
    line = {r["key"]: r for r in _seed_rows("company_lines")
            if r["ticker"] == "SNY" and r["line"] == "Amvuttra royalty"}
    product = {r["key"]: r for r in _seed_rows("assumptions")
               if r["file"] == "alny_amvuttra.csv" and not r.get("indication")}
    assert royalty(7500.0) == pytest.approx(2138.75)
    assert float(line["revenue_ceiling_musd"]["value"]) == pytest.approx(
        royalty(float(product["revenue_ceiling_musd"]["value"])) / 1.0695, rel=1e-3)
    # Sanofi's own 2026 figures against the tiers on Alnylam's: within 1% at $1.150 a euro,
    # the average the third quarter was booked at (6-K 0001121404-26-000009).
    assert float(line["base_revenue"]["value"]) == pytest.approx(
        royalty(float(product["base_revenue"]["value"])) / 1.150, rel=0.01)
    for key in ("growth_fade_years", "forecast_start_year", "forecast_years"):
        assert float(line[key]["value"]) == float(product[key]["value"]), key
    assert float(line["loe_year"]["value"]) == 2036
    assert line["revenue_class"]["text_value"] == "C"
