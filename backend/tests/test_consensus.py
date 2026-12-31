"""The consensus layer: reported, guidance, street and mine read off one table.

Two rules carry the whole module. Revisions accumulate as rows and the reader takes the
newest per source, so the history stays queryable without ever being shown by accident.
And a curated seed is insert-only, so a live revision beats the file it started from.
"""

import types

import pytest

import consensus
import db


def _seed(tmp_path, ticker="VRTX", currency="USD"):
    path = str(tmp_path / "c.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, ?, 'Vertex', ?)", (ticker, currency))
    conn.commit()
    return path, conn


def _estimate(conn, **kw):
    row = {"company_id": 1, "metric": "Revenue", "period": "FY2026", "value": None,
           "low": None, "high": None, "currency": "USD", "source": "fmp",
           "as_of": "2026-01-01", "note": None}
    row.update(kw)
    conn.execute(
        """INSERT INTO consensus_estimates (company_id, metric, period, value, low,
               high, currency, source, as_of, note)
           VALUES (:company_id, :metric, :period, :value, :low, :high, :currency,
                   :source, :as_of, :note)""", row)
    conn.commit()


def test_the_reader_takes_the_newest_revision_and_keeps_the_older_one(tmp_path):
    path, conn = _seed(tmp_path)
    _estimate(conn, value=12.0e9, as_of="2026-01-01")
    _estimate(conn, value=12.6e9, as_of="2026-04-01")
    latest = consensus.latest(conn, 1)
    assert [row["value"] for row in latest] == [12.6e9]
    # The revision is still on file; only the reader is opinionated about which shows.
    stored = conn.execute("SELECT COUNT(*) FROM consensus_estimates").fetchone()[0]
    assert stored == 2
    conn.close()


def test_each_source_keeps_its_own_newest_row(tmp_path):
    path, conn = _seed(tmp_path)
    _estimate(conn, value=12.6e9, source="fmp", as_of="2026-04-01")
    _estimate(conn, value=13.1e9, source="guidance", as_of="2026-02-01")
    by_source = {row["source"]: row["value"] for row in consensus.latest(conn, 1)}
    assert by_source == {"fmp": 12.6e9, "guidance": 13.1e9}
    conn.close()


def test_street_view_puts_the_sources_side_by_side(tmp_path):
    path, conn = _seed(tmp_path)
    _estimate(conn, value=12.6e9, source="fmp", as_of="2026-04-01")
    _estimate(conn, value=13.1e9, low=13.0e9, high=13.2e9, source="guidance",
              as_of="2026-02-01", note="we expect revenue of 13.0 to 13.2 billion")
    conn.close()
    view = consensus.street_view(path, "VRTX")
    row = next(r for r in view["rows"] if r["period"] == "FY2026")
    assert row["street"]["value"] == 12.6e9
    assert row["guidance"]["value"] == 13.1e9
    assert row["guidance"]["note"].startswith("we expect revenue")
    # Guidance above street, stated as the delta an analyst would quote.
    assert abs(row["guidance_vs_street"] - (13.1 / 12.6 - 1.0)) < 1e-9


def test_a_filers_own_currency_travels_with_a_usd_conversion(tmp_path):
    path, conn = _seed(tmp_path, ticker="NVO", currency="DKK")
    conn.execute("INSERT INTO financials (company_id, metric, period_type,"
                 " fiscal_year, period_end, value, unit) VALUES"
                 " (1, 'Revenues', 'FY', 2025, '2025-12-31', 309064000000.0, 'DKK')")
    conn.execute("INSERT INTO fx_rates (base, quote, rate, as_of)"
                 " VALUES ('DKK', 'USD', 0.15, '2026-08-01')")
    _estimate(conn, company_id=1, period="FY2026", value=8.0, high=14.0, low=2.0,
              metric="RevenueGrowth", currency=None, source="guidance",
              as_of="2026-08-06", note="sales growth of 2 to 14 percent")
    conn.close()
    view = consensus.street_view(path, "NVO")
    reported = next(r for r in view["rows"]
                    if r["period"] == "FY2025" and r["reported"])["reported"]
    assert reported["unit"] == "DKK"
    assert abs(reported["usd_value"] - 309064000000.0 * 0.15) < 1.0
    # Growth is its own metric rather than an amount derived off a base the company
    # never used, so nothing tries to convert it.
    growth = next(r for r in view["rows"] if r["metric"] == "RevenueGrowth")
    assert growth["guidance"]["low"] == 2.0 and growth["guidance"]["high"] == 14.0


def test_mine_is_absent_without_a_forecast_and_names_its_assets_with_one(tmp_path):
    path, conn = _seed(tmp_path)
    _estimate(conn, value=12.6e9, source="fmp", as_of="2026-04-01")
    conn.close()
    view = consensus.street_view(path, "VRTX")
    assert view["mine_lines"] == []
    assert all(row["mine"] is None for row in view["rows"])


def test_an_unknown_ticker_is_none_rather_than_an_empty_view(tmp_path):
    path, _conn = _seed(tmp_path)
    _conn.close()
    assert consensus.street_view(path, "ZZZZ") is None


def test_seeds_load_once_and_never_overwrite_a_live_revision(tmp_path):
    path, conn = _seed(tmp_path)
    directory = tmp_path / "seeds"
    directory.mkdir()
    (directory / "manual.csv").write_text(
        "# a comment line the loader skips\n"
        "ticker,metric,period,value,low,high,currency,source,as_of,note\n"
        "VRTX,Revenue,FY2026,12050000000,11900000000,12200000000,USD,manual,"
        "2026-08-11,desk note\n"
        "ZZZZ,Revenue,FY2026,1,,,USD,manual,2026-08-11,unknown ticker\n",
        encoding="utf-8")
    first = consensus.load_seeds(conn, directory)
    assert first == {"written": 1, "skipped": 1}
    # Re-running writes nothing: the row is already there, and the file is a starting
    # point rather than a source of truth.
    assert consensus.load_seeds(conn, directory)["written"] == 0
    _estimate(conn, value=12.4e9, source="manual", as_of="2026-08-20")
    consensus.load_seeds(conn, directory)
    row = next(r for r in consensus.latest(conn, 1) if r["source"] == "manual")
    assert row["value"] == 12.4e9
    conn.close()


def test_a_missing_seed_directory_is_not_an_error(tmp_path):
    path, conn = _seed(tmp_path)
    assert consensus.load_seeds(conn, tmp_path / "nothing") == {"written": 0,
                                                                "skipped": 0}
    conn.close()


# --- a target set for the home share ------------------------------------------------------
# The feed's rows as stored (day, mean, low, high) and the same in dollars per US-listed
# share, one for each set of targets data/target_units.csv lists.
MIXED = {
    "GSK": (2.0, (("2026-12-03", 46.87, 24.723332, 60.0, (55.12, 49.45, 60.0)),
                  ("2026-12-10", 47.46, 24.738456, 60.0, (53.64, 49.20, 60.0)),
                  ("2026-12-17", 43.16, 24.377475, 55.9, (51.28, 48.75, 55.9)))),
    "SNY": (0.5, (("2026-11-26", 96.99, 57.0, 136.98925, (62.75, 57.0, 68.49)),
                  ("2026-11-29", 93.69, 57.0, 136.880625, (62.21, 57.0, 68.44)),
                  ("2026-12-01", 105.46, 65.9, 136.137375, (63.72, 57.18, 68.07)),
                  ("2026-12-09", 94.46, 62.0, 135.839625, (63.22, 57.05, 67.92)),
                  ("2026-12-17", 86.45, 57.0, 134.43025, (61.72, 56.46, 67.22)))),
}
RATINGS = "0 buy, 1 hold, 2 sell; per US-listed share"


def _ratio(conn, ticker, ratio):
    conn.execute("DELETE FROM adr_ratios WHERE ticker = ?", (ticker,))
    if ratio is not None:
        conn.execute("INSERT INTO adr_ratios (ticker, ordinary_per_adr) VALUES (?, ?)",
                     (ticker, ratio))
    conn.commit()


def _target(as_of, value, low, high):
    return {"as_of": as_of, "value": value, "low": low, "high": high, "note": RATINGS}


@pytest.mark.parametrize("ticker", MIXED)
def test_a_target_set_for_the_home_share_is_counted_at_the_share_ratio(tmp_path, ticker):
    ratio, rows = MIXED[ticker]
    _path, conn = _seed(tmp_path, ticker)
    _ratio(conn, ticker, ratio)
    read = consensus.target_reader(conn)
    for day, value, low, high, right in rows:
        got = read(ticker, _target(day, value, low, high))
        assert (got["value"], got["low"], got["high"]) == right, day
        # The feed's own mean stays in view, and the ratings still read as they did.
        assert got["note"].startswith(RATINGS) and f"own mean is {value:.2f}" in got["note"]
    conn.close()


def test_a_mixed_mean_the_register_does_not_give_back_is_no_target(tmp_path):
    _path, conn = _seed(tmp_path, "GSK")
    _ratio(conn, "GSK", 2.0)
    read = consensus.target_reader(conn)
    row = _target("2026-12-17", 43.16, 24.377475, 55.9)
    assert read("GSK", row) is not None
    # A target moved, one joined, or the London one cut to 1,850p: not the listed three.
    assert read("GSK", dict(row, value=43.18)) is None
    assert read("GSK", dict(row, high=56.5)) is None
    assert read("GSK", dict(row, low=18.5 * 1.283025, value=42.95)) is None
    # The London target in the middle of the range shows at neither end, and is still in it.
    assert read("GSK", dict(row, low=20.0, value=42.1)) is None
    assert consensus.target_reader(conn, units={})("GSK", row) is None
    # A converted figure for a company whose share ratio is not on file proves nothing.
    _ratio(conn, "GSK", None)
    assert consensus.target_reader(conn)("GSK", row) is None
    conn.close()


def test_a_target_already_in_one_unit_is_left_as_it_is(tmp_path):
    _path, conn = _seed(tmp_path, "AZN")
    _ratio(conn, "AZN", 1.0)
    _ratio(conn, "GSK", 2.0)
    read = consensus.target_reader(conn)
    # AstraZeneca's targets are converted too, and one US-listed share is one London share.
    azn = _target("2026-12-17", 213.3749471358, 153.19608, 261.70997)
    assert read("AZN", azn) == azn
    # Before Bank of America's joined, every GSK target was set for the US share.
    gsk = _target("2026-11-03", 57.95, 55.9, 60.0)
    assert read("GSK", gsk) == gsk
    lilly = _target("2026-12-17", 1381.0, 1000.0, 1500.0)
    assert read("LLY", lilly) == lilly
    # Another source's target is not one of the feed's, whatever the register lists.
    manual = dict(_target("2026-12-17", 52.0, 45.0, 60.0), source="manual")
    assert read("GSK", manual) == manual
    conn.close()


def test_every_reader_of_a_target_shows_the_same_one(tmp_path):
    """The street view showed Sanofi's mean of mixed units while the others left it out."""
    import fair_value
    import street
    path, conn = _seed(tmp_path, "GSK", "GBP")
    _ratio(conn, "GSK", 2.0)
    conn.execute("INSERT INTO model_calls (as_of, ticker, price, fair_value)"
                 " VALUES ('2026-12-17', 'GSK', 48.64, 58.64)")
    for day, value, low, high, _right in MIXED["GSK"][1]:
        _estimate(conn, metric="PriceTarget", period="12M", source="nasdaq", as_of=day,
                  value=value, low=low, high=high, note=RATINGS)

    def shown():
        view = consensus.street_view(path, "GSK")
        targets = [r["street"] for r in view["rows"] if r["metric"] == "PriceTarget"]
        lens = fair_value.price_targets(types.SimpleNamespace(db_path=path, company_id=1))
        table = street.build(path)["rows"][0]
        return view, targets, lens, table

    view, targets, lens, table = shown()
    assert [t["value"] for t in targets] == [51.28] and view["target_withheld"] is None
    assert (lens["low"], lens["mid"], lens["high"]) == (48.75, 51.28, 55.9)
    assert table["street"] == 51.28 and table["analysts"] == 3
    assert table["stance"] == "both above the price"      # 43.16 read as the street below it

    # A newer mean the register cannot give back is shown by none, and the view says why.
    _estimate(conn, metric="PriceTarget", period="12M", source="nasdaq", as_of="2026-12-18",
              value=44.0, low=25.0004, high=55.9, note=RATINGS)
    view, targets, lens, table = shown()
    assert targets == [] and view["target_withheld"] == consensus.TARGET_WITHHELD
    assert lens is None and table["street"] is None and table["stance"] is None
    conn.close()


def test_the_register_on_file_reads(tmp_path):
    for ticker, targets in consensus.target_units().items():
        assert len({t["currency"] for t in targets if t["home"]}) == 1, ticker
        assert all(t["currency"] == "USD" for t in targets if not t["home"]), ticker
        assert all(t["first"] <= t["last"] for t in targets), ticker
    assert consensus.target_units(tmp_path / "none.csv") == {}
