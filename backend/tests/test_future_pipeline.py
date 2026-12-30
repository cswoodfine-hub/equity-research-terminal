"""The launches the modelled book's R&D buys, valued from what R&D has bought."""

import pytest

import future_pipeline as FP



def test_defaults_cite_every_row():
    rows = FP.defaults()
    assert {"lag_years", "horizon_years", "min_rd_years", "min_revenue_musd"} <= set(rows)
    assert all(r["source"] for r in rows.values())
    assert rows["lag_years"]["value"] == 8


def test_credibility_trusts_many_launches_more_than_one():
    """Two filers differ by far more than their noise: each earns weight on its own
    rate, and the one resting on more launches earns more."""
    filers = [
        {"rate": 1.0, "rd": 100.0, "launch_revenues": [20.0, 25.0, 30.0, 25.0]},
        {"rate": 0.2, "rd": 100.0, "launch_revenues": [4.0, 5.0, 6.0, 5.0]},
        {"rate": 0.5, "rd": 100.0, "launch_revenues": [5.0] * 10},
    ]
    got = FP.credibility(filers)
    assert got["k"] is not None and got["tau2"] > 0
    few, _ = FP.blend(1.0, 2, 0.4, got["k"])
    many, _ = FP.blend(1.0, 20, 0.4, got["k"])
    assert 0.4 < few < many < 1.0
    assert FP.blend(1.0, 20, 0.4, got["k"])[1] == pytest.approx(20 / (20 + got["k"]))


def test_filers_no_more_different_than_their_noise_all_take_the_pool():
    """One launch each at wildly different sizes: the spread is all noise."""
    filers = [{"rate": r, "rd": 100.0, "launch_revenues": [r * 100.0, r * 100.0 * 9]}
              for r in (0.3, 0.31, 0.29)]
    got = FP.credibility(filers)
    assert got["k"] is None
    assert FP.blend(0.31, 5, 0.3, got["k"]) == (0.3, 0.0)


def test_no_launch_record_takes_the_pool():
    assert FP.blend(None, 0, 0.3, 5.0) == (0.3, 0.0)
    assert FP.blend(0.9, 0, 0.3, 5.0) == (0.3, 0.0)


def test_rd_is_read_net_of_in_process_rd_expensed_inside_it(tmp_path):
    """A year with a net R&D figure on file reads it; a year without reads R&D as filed."""
    import db
    path = str(tmp_path / "fp.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'MRK', 'Merck')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed) VALUES (1, 1, 'Winrevair', 1)")
    conn.execute("INSERT INTO approvals (asset_id, region, agency, approval_date, application_number)"
                 " VALUES (1, 'US', 'FDA', '2024-03-26', 'BLA761363')")
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit, source)"
                 " VALUES (1, 2025, 'FY', 1443e6, 'USD', 't')")
    for fy, rd in ((2023, 30531e6), (2024, 17938e6)):
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, period_end, value, unit)"
                     " VALUES (1, 'ResearchAndDevelopmentExpense', 'FY', ?, ?, ?, 'USD')", (fy, f"{fy}-12-31", rd))
    conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, period_end, value, unit)"
                 " VALUES (1, 'ResearchLessExpensedIprd', 'FY', 2023, '2023-12-31', 19122e6, 'USD')")
    conn.commit()
    got = FP.filer_productivity(conn, 1, {}, {}, switches={}, funded={}, bought={})
    # rd_filed is what was read off the filings; rd is that carried to the full
    # window, which a two-year fixture exercises but min_rd_years excludes from the pool.
    assert got["rd_filed"] == pytest.approx(19122e6 + 17938e6) and got["rd_years"] == 2
    assert got["rate"] == pytest.approx(
        1443e6 / ((19122e6 + 17938e6) / 2 * FP.COHORT_YEARS))


def _filer(tmp_path, years):
    import db
    path = str(tmp_path / "fp.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'JNJ', 'Johnson & Johnson')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed) VALUES (1, 1, 'Tremfya', 1)")
    conn.execute("INSERT INTO approvals (asset_id, region, agency, approval_date, application_number)"
                 " VALUES (1, 'US', 'FDA', '2017-07-13', 'BLA761061')")
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit, source)"
                 " VALUES (1, 2025, 'FY', 5155e6, 'USD', 't')")
    for fy in years:
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, period_end, value, unit)"
                     " VALUES (1, 'ResearchAndDevelopmentExpense', 'FY', ?, ?, 15000e6, 'USD')", (fy, f"{fy}-12-31"))
    conn.commit()
    return conn


def test_the_medicines_segments_rd_is_the_denominator_only_for_a_whole_window(tmp_path):
    conn = _filer(tmp_path, (2023, 2024))
    whole = FP.filer_productivity(conn, 1, {}, {}, segment={"JNJ": {2023: (12000e6, "USD"), 2024: (12000e6, "USD")}})
    assert whole["rd_filed"] == pytest.approx(24000e6)
    # Two years of segment R&D carried to the window the rate is measured over.
    assert whole["rate"] == pytest.approx(5155e6 / (24000e6 / 2 * FP.COHORT_YEARS))
    assert "all 2 years" in whole["rd_basis"]
    part = FP.filer_productivity(conn, 1, {}, {}, segment={"JNJ": {2024: (12000e6, "USD")}})
    assert part["rd_filed"] == pytest.approx(30000e6) and "not reported for 2023" in part["rd_basis"]
    assert FP.filer_productivity(conn, 1, {}, {}, segment={})["rd_basis"] is None


def test_the_medicines_segment_file_covers_the_window_its_newest_year_opens():
    """A year missing from the window sends Johnson & Johnson's rate back to company R&D,
    MedTech's included, silently. When the window grew from ten years to twelve, 2013 and
    2014 were missing and the rate read 0.191 on company R&D where its medicines R&D gives
    0.244."""
    for ticker, years in FP.medicines_rd().items():
        newest = max(years)
        wanted = set(range(newest - FP.COHORT_YEARS, newest))
        assert wanted <= set(years), (ticker, sorted(wanted - set(years)))


def test_a_52_week_year_is_matched_to_the_year_it_falls_in():
    # The rule is the parser's now, shared by everything that reads a year off a date.
    import statements
    assert statements.fiscal_year_of("2016-01-03") == 2015
    assert statements.fiscal_year_of("2017-12-31") == 2017
    assert statements.fiscal_year_of("2025-06-30") == 2025


def test_a_switch_form_is_dated_from_the_form_it_replaces(tmp_path):
    import db
    path = str(tmp_path / "sw.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'REGN', 'Regeneron')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed) VALUES (1, 1, 'Eylea', 1), (2, 1, 'Eylea Hd', 1)")
    conn.execute("INSERT INTO approvals (asset_id, region, agency, approval_date, application_number) VALUES"
                 " (1, 'US', 'FDA', '2011-11-18', 'BLA125387'), (2, 'US', 'FDA', '2023-08-18', 'BLA125387s')")
    for aid, value in ((1, 2747.8e6), (2, 1636.9e6)):
        conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit, source) VALUES (?, 2025, 'FY', ?, 'USD', 't')", (aid, value))
    conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, period_end, value, unit)"
                 " VALUES (1, 'ResearchAndDevelopmentExpense', 'FY', 2024, '2024-12-31', 5000e6, 'USD')")
    conn.commit()
    counted = FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={})
    assert counted["fresh_revenue"] == pytest.approx(1636.9e6)
    switched = FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={("REGN", "eylea hd"): "Eylea"})
    assert switched["fresh_revenue"] == 0.0
    assert switched["switch_forms"] == [{"name": "Eylea Hd", "approved": "2023-08-18", "dated_from": "Eylea", "parent_approved": "2011-11-18"}]


def test_the_book_is_carried_past_its_forecast_the_way_its_terminal_value_is():
    years = list(range(2026, 2036))
    parts = [
        {"revenue": {2026: 100.0, 2027: 100.0}, "loe_year": None, "growth": 0.0},
        {"revenue": {2026: 50.0, 2027: 40.0}, "loe_year": 2026, "loe_in_base": False},
        {"revenue": {2026: 20.0, 2027: 20.0}, "loe_year": 2029, "loe_in_base": False},
        {"revenue": {2026: 10.0, 2027: 10.0}, "loe_year": 2024, "loe_in_base": True},
    ]
    got = FP.book_revenue(parts, years, erosion_year1=0.5, erosion_decay=0.2)
    assert got[2027] == pytest.approx(170.0)
    assert got[2028] == pytest.approx(100.0 + 40.0 * 0.8 + 20.0 + 10.0)
    assert got[2029] == pytest.approx(100.0 + 40.0 * 0.64 + 20.0 + 10.0)
    assert got[2030] == pytest.approx(100.0 + 40.0 * 0.8 ** 3 + 10.0 + 10.0)
    assert got[2031] == pytest.approx(100.0 + 40.0 * 0.8 ** 4 + 8.0 + 10.0)


def test_the_room_is_the_books_best_year_less_what_it_sells():
    space, peak, year = FP.room({2026: 80.0, 2027: 100.0, 2028: 90.0, 2029: 60.0})
    assert (peak, year) == (100.0, 2027)
    assert space == {2026: 20.0, 2027: 0.0, 2028: 10.0, 2029: 40.0}
    grown, _, _ = FP.room({2026: 100.0, 2027: 50.0}, long_run_growth=0.1)
    assert grown[2027] == pytest.approx(60.0)


def test_a_launch_a_partner_funded_is_not_in_the_filers_record(tmp_path):
    import db
    path = str(tmp_path / "pf.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'REGN', 'Regeneron')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed) VALUES (1, 1, 'Dupixent', 1), (2, 1, 'Libtayo', 1)")
    conn.execute("INSERT INTO approvals (asset_id, region, agency, approval_date, application_number) VALUES"
                 " (1, 'US', 'FDA', '2017-03-28', 'BLA761055'), (2, 'US', 'FDA', '2018-09-28', 'BLA761097')")
    for aid, value in ((1, 5884.0e6), (2, 1452.2e6)):
        conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit, source) VALUES (?, 2025, 'FY', ?, 'USD', 't')", (aid, value))
    conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, period_end, value, unit)"
                 " VALUES (1, 'ResearchAndDevelopmentExpense', 'FY', 2024, '2024-12-31', 5000e6, 'USD')")
    conn.commit()
    both = FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={}, funded={})
    assert both["fresh_revenue"] == pytest.approx(7336.2e6) and both["launch_count"] == 2
    own = FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={}, funded={("REGN", "dupixent"): "Sanofi"})
    assert own["fresh_revenue"] == pytest.approx(1452.2e6) and own["launch_count"] == 1
    assert own["partner_funded"] == [{"name": "Dupixent", "approved": "2017-03-28", "revenue": 5884.0e6, "partner": "Sanofi"}]


def test_a_launch_a_partner_paid_half_of_counts_at_half(tmp_path, monkeypatch):
    """Libtayo: Sanofi paid half its development, Regeneron books all of its sales."""
    import db
    path = str(tmp_path / "half.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'REGN', 'Regeneron')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed) VALUES (2, 1, 'Libtayo', 1)")
    conn.execute("INSERT INTO approvals (asset_id, region, agency, approval_date, application_number) VALUES"
                 " (2, 'US', 'FDA', '2018-09-28', 'BLA761097')")
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit, source) VALUES (2, 2025, 'FY', 1452.2e6, 'USD', 't')")
    conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, period_end, value, unit)"
                 " VALUES (1, 'ResearchAndDevelopmentExpense', 'FY', 2024, '2024-12-31', 5000e6, 'USD')")
    conn.commit()
    register = tmp_path / "partners.csv"
    register.write_text("# terms\nticker,product,partner,partner_share,note\nREGN,Libtayo,Sanofi,0.5,filed\n")
    monkeypatch.setattr(FP, "PARTNER_FUNDED", register)
    got = FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={})
    assert got["fresh_revenue"] == pytest.approx(726.1e6) and got["launch_count"] == 1
    assert got["partner_funded"][0]["revenue"] == pytest.approx(726.1e6)


def test_rd_history_reads_the_net_figure_and_the_medicines_segment(tmp_path):
    import db
    path = str(tmp_path / "rh.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'JNJ', 'Johnson & Johnson')")
    rows = [("ResearchAndDevelopmentExpense", 2018, "2018-12-30", 10800e6),
            ("ResearchAndDevelopmentExpense", 2019, "2019-12-29", 11400e6),
            ("ResearchLessExpensedIprd", 2019, "2019-12-29", 11000e6),
            ("ResearchAndDevelopmentExpense", 2021, "2021-01-03", 12200e6),
            ("ResearchAndDevelopmentExpense", 2017, "2017-12-31", 9000e6)]
    for metric, year, end, value in rows:
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, period_end, value, unit)"
                     " VALUES (1, ?, 'FY', ?, ?, ?, 'USD')", (metric, year, end, value))
    conn.commit()
    got = FP.rd_history(conn, 1, 2018, 2020, segment={"JNJ": {2018: (8000e6, "USD")}})
    assert got == {2018: 8000.0, 2019: 11000.0, 2020: 12200.0}


def test_a_launch_that_came_with_a_company_is_not_the_filers_research(tmp_path):
    import db
    path = str(tmp_path / "acq.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AMGN', 'Amgen')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed) VALUES (1, 1, 'Tepezza', 1), (2, 1, 'Imdelltra', 1)")
    conn.execute("INSERT INTO approvals (asset_id, region, agency, approval_date, application_number) VALUES"
                 " (1, 'US', 'FDA', '2020-01-21', 'BLA761143'), (2, 'US', 'FDA', '2024-05-16', 'BLA761344')")
    for aid, value in ((1, 1900.0e6), (2, 630.0e6)):
        conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit, source) VALUES (?, 2025, 'FY', ?, 'USD', 't')", (aid, value))
    conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, period_end, value, unit)"
                 " VALUES (1, 'ResearchAndDevelopmentExpense', 'FY', 2024, '2024-12-31', 5000e6, 'USD')")
    conn.commit()
    both = FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={}, funded={}, bought={})
    assert both["fresh_revenue"] == pytest.approx(2530.0e6) and both["launch_count"] == 2
    own = FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={}, funded={},
                                bought={("AMGN", "tepezza"): "Horizon Therapeutics"})
    assert own["fresh_revenue"] == pytest.approx(630.0e6) and own["launch_count"] == 1
    assert own["acquired"] == [{"name": "Tepezza", "approved": "2020-01-21",
                                "revenue": 1900.0e6,
                                "acquired_from": "Horizon Therapeutics"}]


def test_the_book_carries_a_product_past_its_forecast_on_its_own_terminal_path():
    import forecast as F
    tail = {"end": 2030, "growth": 0.0, "year1_pct": 0.59, "decay_pct": 0.34,
            "late_decay_pct": None, "late_from_year": None,
            "parts": [[0.7, 2032, False], [0.3, None, True]]}
    part = {"revenue": {2029: 90.0, 2030: 100.0}, "loe_year": 2032, "loe_in_base": False,
            "growth": 0.0, "tail": tail}
    years = list(range(2029, 2040))
    got = FP.book_revenue([part], years, 0.2, 0.2)
    us = F.terminal_path(0.0, 2030, 2032, False, 0.59, 0.34, None, None, years)
    for y in range(2031, 2040):
        assert got[y] == pytest.approx(100.0 * (0.7 * us[y] + 0.3))
    # Its own erosion, not the curated default: the year after the cliff is 41% of 70.
    assert got[2033] == pytest.approx(70.0 * 0.41 + 30.0)
    # No terminal value taken: nothing past the forecast.
    assert FP.book_revenue([dict(part, tail=None)], years, 0.2, 0.2)[2031] == 0.0
    # A company line with no tail key keeps the older rule.
    legacy = {k: v for k, v in part.items() if k != "tail"}
    assert FP.book_revenue([legacy], years, 0.2, 0.2)[2033] == pytest.approx(100.0 * 0.8)


def test_the_room_never_falls_when_the_book_rises():
    book = {2026: 100.0, 2027: 120.0, 2028: 140.0, 2029: 150.0, 2030: 145.0, 2031: 130.0,
            2032: 110.0, 2033: 100.0}

    def old(b, g):
        py = max(b, key=lambda y: (b[y], -y))
        return {y: max(0.0, b[py] * (1 + g) ** max(0, y - py) - b[y]) for y in b}

    # One peak: exactly the rule it replaces.
    assert FP.room(book, 0.02)[0] == pytest.approx(old(book, 0.02))
    # A later year lifted just past the peak moved the old peak year and cut the cap for
    # every year after it; the cap now only rises with the book.
    for year in book:
        for lift in (0.5, 5.0, 20.0):
            higher = {**book, year: book[year] + lift}
            before = {y: FP.room(book, 0.02)[0][y] + book[y] for y in book}
            after = {y: FP.room(higher, 0.02)[0][y] + higher[y] for y in book}
            assert all(after[y] >= before[y] - 1e-9 for y in book), (year, lift)
    flip = {**book, 2031: 151.0}
    assert old(flip, 0.02)[2033] + 100.0 < old(book, 0.02)[2033] + 100.0
    assert FP.room(flip, 0.02)[0][2033] + 100.0 >= FP.room(book, 0.02)[0][2033] + 100.0


def _revenues(conn, *rows):
    for fy, value in rows:
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, period_end, value, unit)"
                     " VALUES (1, 'Revenues', 'FY', ?, ?, ?, 'USD')", (fy, f"{fy}-12-31", value))
    conn.commit()


def test_product_lines_are_set_against_the_revenue_the_filer_reports(tmp_path):
    conn = _filer(tmp_path, range(2013, 2025))
    _revenues(conn, (2025, 20000e6))
    got = FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={}, funded={}, bought={})
    assert got["reported_revenue"] == pytest.approx(20000e6)
    assert got["reported_coverage"] == pytest.approx(5155e6 / 20000e6)
    # A quarter of what the filer sells is not its launch record.
    assert not FP.covers_company(got)


def test_lines_that_cover_most_of_the_filers_revenue_stand_for_it(tmp_path):
    conn = _filer(tmp_path, range(2013, 2025))
    _revenues(conn, (2025, 6000e6))
    assert FP.covers_company(FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={},
                                                   funded={}, bought={}))


def test_no_reported_revenue_on_file_is_not_coverage(tmp_path):
    conn = _filer(tmp_path, range(2013, 2025))
    got = FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={}, funded={}, bought={})
    assert got["reported_revenue"] is None and not FP.covers_company(got)


def test_a_past_anchor_reads_that_years_lines_and_the_window_before_it(tmp_path):
    conn = _filer(tmp_path, range(2005, 2025))
    conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit, source)"
                 " VALUES (1, 2019, 'FY', 1000e6, 'USD', 't')")
    conn.commit()
    _revenues(conn, (2019, 1500e6), (2025, 6000e6))
    then = FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={}, funded={}, bought={},
                                 year=2019)
    assert then["year"] == 2019 and then["fresh_revenue"] == pytest.approx(1000e6)
    # R&D 2007 to 2018, twelve years at 15bn.
    assert then["rd_filed"] == pytest.approx(12 * 15000e6) and then["rd_years"] == 12
    assert then["reported_coverage"] == pytest.approx(1000 / 1500)
    assert FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={}, funded={},
                                 bought={})["year"] == 2025


def test_the_pool_leaves_out_a_filer_whose_lines_are_a_corner_of_its_revenue(tmp_path,
                                                                            monkeypatch):
    conn = _filer(tmp_path, range(2013, 2025))
    _revenues(conn, (2025, 30000e6))
    conn.close()
    monkeypatch.setattr(FP.fx, "latest_usd_rates", lambda *_: {})
    out = FP.pooled(str(tmp_path / "fp.db"), refresh=True)
    (jnj,) = out["filers"]
    assert jnj["counted"] is False and out["n"] == 0
    assert jnj["reported_coverage"] == pytest.approx(5155e6 / 30000e6)


def test_the_pool_takes_a_filer_whose_lines_cover_its_revenue(tmp_path, monkeypatch):
    conn = _filer(tmp_path, range(2013, 2025))
    _revenues(conn, (2025, 6000e6))
    conn.close()
    monkeypatch.setattr(FP.fx, "latest_usd_rates", lambda *_: {})
    out = FP.pooled(str(tmp_path / "fp.db"), refresh=True)
    assert out["n"] == 1 and out["filers"][0]["counted"] is True




def _read_twice_filer(tmp_path, monkeypatch, second):
    """Pfizer's Inflectra / Remsima, the line data/loe_link.csv joins to BLA125544, and
    Inflectra, the asset holding that BLA, each with a full-year row: the same 646mm read
    from two filings, or a different figure."""
    import db
    import loe_link
    links = tmp_path / "loe_link.csv"
    links.write_text("ticker,asset,application_number,note,reference_product\n"
                     "PFE,Inflectra / Remsima,BLA125544,the line's application,0\n")
    monkeypatch.setattr(loe_link, "LINK_FILE", links)
    path = str(tmp_path / "twice.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'PFE', 'Pfizer')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, internal_code, is_marketed)"
                 " VALUES (1, 1, 'Inflectra / Remsima', NULL, 1), (2, 1, 'Inflectra', 'BLA125544', 1)")
    conn.execute("INSERT INTO approvals (asset_id, region, agency, approval_date, application_number) VALUES"
                 " (1, 'US', 'FDA', '2016-04-05', 'BLA125544'), (2, 'US', 'FDA', '2016-04-05', 'BLA125544')")
    for aid, value in ((1, 646.0e6), (2, second)):
        conn.execute("INSERT INTO asset_revenue (asset_id, fiscal_year, period, value, unit, source)"
                     " VALUES (?, 2025, 'FY', ?, 'USD', 't')", (aid, value))
    conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, period_end, value, unit)"
                 " VALUES (1, 'ResearchAndDevelopmentExpense', 'FY', 2024, '2024-12-31', 5000e6, 'USD')")
    conn.commit()
    return FP.filer_productivity(conn, 1, {}, {}, segment={}, switches={}, funded={}, bought={})


def test_one_launch_read_from_two_filings_is_counted_once(tmp_path, monkeypatch):
    got = _read_twice_filer(tmp_path, monkeypatch, 646.0e6)
    assert got["launch_count"] == 1
    assert got["fresh_revenue"] == pytest.approx(646.0e6)
    assert got["revenue"] == pytest.approx(646.0e6)


def test_a_different_figure_on_the_same_application_is_still_two_launches(tmp_path, monkeypatch):
    got = _read_twice_filer(tmp_path, monkeypatch, 120.0e6)
    assert got["launch_count"] == 2
    assert got["fresh_revenue"] == pytest.approx(766.0e6)


def test_an_own_record_is_read_only_where_the_lines_cover_the_filer():
    """Ionis: two own products against royalties and collaboration income."""
    got = {"reported_coverage": 0.12, "fresh_revenue": 100.0, "partner_funded": []}
    readable, why = FP.own_record(got)
    assert readable is False and "under half" in why
    assert FP.own_record({**got, "reported_coverage": 0.9}) == (True, None)


def test_an_own_record_a_partner_mostly_funded_is_not_read():
    """Regeneron: Dupixent is Sanofi's to fund and is left out of its launches, so two
    small launches of its own must not be read as all its research bought."""
    got = {"reported_coverage": 0.9, "fresh_revenue": 200.0,
           "partner_funded": [{"name": "Dupixent", "revenue": 5884.0}]}
    readable, why = FP.own_record(got)
    assert readable is False and "partner" in why
    assert FP.own_record({**got, "fresh_revenue": 6000.0}) == (True, None)


def test_a_filer_whose_record_cannot_be_read_takes_the_pool(tmp_path, monkeypatch):
    conn = _filer(tmp_path, range(2013, 2025))
    _revenues(conn, (2025, 30000e6))            # the lines are a corner of its revenue
    conn.close()
    monkeypatch.setattr(FP.fx, "latest_usd_rates", lambda *_: {})
    out = FP.pooled(str(tmp_path / "fp.db"), refresh=True)
    (filer,) = out["filers"]
    assert filer["launches_on_file"] >= 1 and filer["launch_count"] == 0
    assert filer["launch_revenues"] == [] and filer["own_record_unread"]
    assert filer["credibility"] == 0.0
