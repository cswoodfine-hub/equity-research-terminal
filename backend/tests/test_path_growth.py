"""The growth shown under the revenue path sets the same lines a year apart
(forecast_view._path_growth), and the page says what it is read over."""

import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import forecast_board as B  # noqa: E402
import forecast_view as V  # noqa: E402

LAST = {"fiscal_year": 2025, "value": 100.0}


def _path(*totals, first=2026):
    return [{"year": first + i, "total_risked": t} for i, t in enumerate(totals)]


def _product(name, years, revenue, filed=None, today=None, base=None):
    return {"name": name, "years": years, "revenue_share": revenue, "base_revenue": base,
            "reported_years": ([] if filed is None else
                               [{"fiscal_year": 2025, "value": filed,
                                 "at_today": today if today is not None else filed}])}


def test_the_reported_year_is_read_at_todays_rates_and_with_what_net_sales_leave_out():
    """Sanofi's 2026 read +25% over its 2025: the reported year was as filed, and the
    forecast at today's exchange rates with VaxServe and the royalties in it."""
    path = _path(130.0, 143.0)
    drug = _product("Drug", [2026, 2027], [118.0, 131.0], filed=100.0, today=104.0)
    beside = {"line": "Royalties", "years": [2026, 2027], "revenue": [12.0, 12.0],
              "base_revenue": 11.0, "base_revenue_reported": 10.0,
              "in_reported_revenue": False}
    basis = V._path_growth(path, [drug], [beside], LAST)
    assert path[0]["growth"] == pytest.approx(130.0 / 115.0 - 1.0)
    assert path[1]["growth"] == pytest.approx(0.10)
    assert basis["fiscal_year"] == 2025 and basis["revenue"] == pytest.approx(115.0)
    assert basis["exchange"] == pytest.approx(115.0 / 110.0 - 1.0)
    assert basis["beside_net_sales"] == ["Royalties"] and basis["opens_later"] == []


def test_what_is_on_sale_and_opens_later_is_in_neither_year_until_the_year_after():
    path = _path(110.0, 171.0, 180.0)
    drug = _product("Drug", [2026, 2027, 2028], [110.0, 121.0, 125.0], filed=100.0)
    bought = _product("Bought", [2027, 2028], [50.0, 55.0], filed=30.0, base=45.0)
    basis = V._path_growth(path, [drug, bought], [], LAST)
    assert path[0]["growth"] == pytest.approx(0.10)       # its 30 is not in the 100
    assert path[1]["growth"] == pytest.approx(0.10)       # its 50 is not in the 171
    assert path[2]["growth"] == pytest.approx(180.0 / 171.0 - 1.0)
    assert basis["opens_later"] == [{"name": "Bought", "first_year": 2027}]
    larger = _product("Larger", [2027], [60.0], base=50.0)
    basis = V._path_growth(_path(110.0, 171.0), [drug, bought, larger], [], LAST)
    assert [x["name"] for x in basis["opens_later"]] == ["Larger", "Bought"]


def test_a_launch_is_growth_and_a_year_not_on_file_is_the_base_it_starts_from():
    path = _path(110.0, 131.0)
    dated = _product("Dated", [2026, 2027], [110.0, 121.0], base=100.0)
    # Approved, with nothing sold: a launch, so its first year counts.
    new = _product("New", [2027], [10.0], base=0.0)
    basis = V._path_growth(path, [dated, new], [], LAST)
    assert path[0]["growth"] == pytest.approx(0.10)
    assert path[1]["growth"] == pytest.approx(131.0 / 110.0 - 1.0)
    assert basis["opens_later"] == []


def test_no_growth_is_shown_across_a_missing_year_or_from_nothing():
    late = _path(110.0, first=2027)
    V._path_growth(late, [_product("Drug", [2027], [110.0], filed=100.0)], [], LAST)
    assert late[0]["growth"] is None                      # two years on, not one
    clinical = _path(5.0, 9.0)
    V._path_growth(clinical, [], [], LAST)
    assert clinical[0]["growth"] is None
    assert clinical[1]["growth"] == pytest.approx(0.8)
    unreported = _path(5.0)
    V._path_growth(unreported, [_product("Drug", [2026], [5.0], base=4.0)], [], None)
    assert unreported[0]["growth"] is None
    assert V._path_growth([], [], [], LAST) == {}


def test_the_revenue_chart_says_what_sets_the_forecast_apart_from_the_reported_years():
    assert B.revenue_basis(None) is None
    assert B.revenue_basis({"growth_basis": {"fiscal_year": 2025, "exchange": 0.0,
                                             "beside_net_sales": []}}) is None
    said = B.revenue_basis({"growth_basis": {"fiscal_year": 2025, "exchange": 0.029,
                                             "beside_net_sales": ["Royalties", "VaxServe"]}})
    assert said == ("reported as filed; the forecast is at today's exchange rates and holds "
                    "Royalties and VaxServe, which net sales leave out")
    assert "revenue" not in B.BASIS
