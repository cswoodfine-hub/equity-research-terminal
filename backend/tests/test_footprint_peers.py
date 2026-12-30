"""The Footprint tab's comparison with a company's peers: which figures are wide enough to
compare, how a place among the others is said, and when the other companies are read again.
"""

import pytest

import footprint
import footprint_peers as peers
from test_footprint import conn, page, path  # noqa: F401  the small book and its pages

ALL = ["plants", "chain", "fda", "supply", "capacity", "china", "trials", "people"]


def _site(key, country="US", group="own", share=None, state=None, letter="", built=True):
    return {"id": key, "country": country, "group": group, "built": built,
            "revenue": {"share": share}, "fda": {"state": state} if state else None,
            "events": [{"kind": "warning_letter", "date": letter}] if letter else []}


def _page(**over):
    """As much of a company's page as the measures read."""
    return {"revenue": {"total": {"value": 1.0}, "placed_share": 1.0}, "sites": [],
            "products": [], "by_country": [], "trials": {"rows": []}, **over}


# --- what is wide enough to compare --------------------------------------------------------------

def test_sales_by_plant_wait_for_most_of_the_sales_to_be_placed():
    sites = [_site("one", share=0.4), _site("two", share=0.1, state="OAI")]
    products = [{"share": 0.1, "inside": True, "sites": [{"site": "two", "counted": True}]},
                {"share": 0.4, "inside": True, "sites": [{"site": "one", "counted": True}]},
                {"share": 0.3, "inside": True, "sites": [{"site": "two", "counted": False}]}]
    got = peers.measure(_page(sites=sites, products=products), "2025-07")
    assert (got["top"], got["trouble"]) == (0.4, 0.1)
    thin = _page(sites=sites, products=products,
                 revenue={"total": {"value": 1.0}, "placed_share": 0.59})
    assert not {"top", "trouble"} & set(peers.measure(thin, "2025-07"))
    assert peers.measure(_page(revenue={"total": None, "placed_share": None}), "2025-07") == {}


def test_a_warning_letter_counts_while_it_is_recent():
    products = [{"share": 0.5, "inside": True, "sites": [{"site": "one", "counted": True}]}]

    def trouble(day):
        return peers.measure(_page(sites=[_site("one", share=0.5, letter=day)],
                                   products=products), "2025-07")["trouble"]
    assert (trouble("2025-08-01"), trouble("2025-06-30")) == (0.5, 0)


def test_a_share_of_a_few_plants_or_trial_sites_is_left_out():
    few = [_site(str(i), country="US" if i else "IE") for i in range(peers.PLANTS)]
    got = peers.measure(_page(sites=few), "2025-07")
    assert (got["us_plants"], got["own"]) == (0.8, 1.0)
    # One of them is still being built, so four stand.
    few[0]["built"] = False
    assert "us_plants" not in peers.measure(_page(sites=few), "2025-07")
    rows = [{"late": True, "sites": 15, "mix": {"US": 9, "CN": 3}},
            {"late": True, "sites": 5, "mix": {"US": 1}},
            {"late": False, "sites": 900, "mix": {"CN": 900}}]
    got = peers.measure(_page(trials={"rows": rows}), "2025-07")
    assert (got["us_tests"], got["cn_tests"]) == (0.5, 0.15)
    assert "us_tests" not in peers.measure(_page(trials={"rows": rows[1:]}), "2025-07")


def test_sales_by_country_are_only_the_reported_ones():
    rows = [{"what": "sales", "area": "US", "share": 0.6}, {"what": "sales", "area": "CN",
             "share": None}, {"what": "staff", "area": "CN", "share": 0.2}]
    got = peers.measure(_page(by_country=rows), "2025-07")
    assert got["us_sales"] == 0.6 and "cn_sales" not in got


# --- where a figure stands ------------------------------------------------------------------------

@pytest.mark.parametrize("mine, everyone, better, said", [
    (0.1, [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8], "low", ("lowest of 8", "up")),
    (0.2, [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8], "low", ("2nd lowest of 8", "up")),
    (0.3, [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8], "low", ("3rd lowest of 8", "")),
    (0.8, [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8], "low", ("highest of 8", "down")),
    (0.8, [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8], "", ("highest of 8", "")),
    (0.0, [0.0] * 7 + [0.4], "low", ("same as 6 others", "up")),
    (0.5, [0.1, 0.3, 0.5, 0.7, 0.9], "low", ("3rd lowest of 5", "")),
])
def test_a_place_is_counted_from_its_nearer_end(mine, everyone, better, said):
    assert peers.rank(mine, everyone, better) == said


def test_ordinals():
    assert [peers._nth(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 111)] == [
        "1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "23rd", "111th"]


def _everyone(n=6, **over):
    out = {f"T{i}": {"kind": "biotech", "name": f"Company {i}", "is": {"us_plants": i / 10}}
           for i in range(n)}
    out["BIG"] = {"kind": "pharma", "name": "Big", "is": {"us_plants": 0.9}}
    return {**out, **over}


def test_a_company_is_set_beside_its_own_kind():
    got = peers.against(_everyone(), "T1", ALL)
    assert (got["kind"], got["n"], len(got["rows"])) == ("biotechs", 5, 1)
    row = got["rows"][0]
    assert (row["id"], row["value"], row["rank"]) == ("us_plants", 0.1, "2nd lowest of 6")
    assert row["all"] == [("T0", 0.0), ("T1", 0.1), ("T2", 0.2), ("T3", 0.3), ("T4", 0.4),
                          ("T5", 0.5)]
    assert "BIG" not in got["names"] and got["names"]["T1"] == "Company 1"


def test_too_few_companies_or_a_view_not_offered_is_no_comparison():
    assert peers.against(_everyone(peers.FEWEST - 1), "T1", ALL) is None
    assert peers.against(_everyone(), "T1", ["plants", "chain"]) is None    # opens the US view
    assert peers.against(_everyone(), "NOBODY", ALL) is None
    bare = _everyone(T9={"kind": "biotech", "name": "No plants", "is": {}})
    assert peers.against(bare, "T9", ALL) is None
    unread = _everyone(T9={"kind": None, "name": "No kind", "is": {"us_plants": 0.2}})
    assert peers.against(unread, "T9", ALL) is None


def test_each_measure_opens_a_view_there_is(page):
    assert page("LEGN")["views"] == ALL and {view for _, view, *_ in peers.MEASURES} <= set(ALL)
    assert all(better in ("low", "") for *_, better in peers.MEASURES)


# --- on a company's page ------------------------------------------------------------------------

def test_a_companys_figures_are_the_ones_its_page_prints(page):
    got = page("LEGN")
    row = next(r for r in got["peers"]["rows"] if r["id"] == "us_plants")
    plants = [s for s in got["sites"] if s["built"] and s["group"]]
    assert row["value"] == round(sum(s["country"] == "US" for s in plants) / len(plants), 4)
    assert dict(row["all"])["LEGN"] == row["value"] and row["view"] in got["views"]


def test_a_past_day_is_not_compared(page):
    assert page("LEGN", as_of="2026-06-30")["peers"] is None


def test_the_other_companies_are_read_once_until_something_changes(conn, monkeypatch):
    reads = []
    monkeypatch.setattr(peers, "table", lambda reading: reads.append(1) or {"T": len(reads)})
    monkeypatch.setattr(peers, "_held", {})
    reading = footprint.Reading(conn)
    first = peers._table(reading, ("a",))
    assert peers._table(reading, ("a",)) is first and len(reads) == 1
    assert peers._table(reading, ("b",)) == {"T": 2}            # a register was edited
    conn.execute("INSERT INTO refresh_runs (started_at, finished_at) VALUES ('2026-12-28', "
                 "'2026-12-28')")
    try:
        assert peers._table(reading, ("b",)) == {"T": 3}        # the book was refreshed
    finally:
        conn.rollback()


def test_a_book_in_memory_is_never_held(monkeypatch):
    import sqlite3

    class Reading:
        conn = sqlite3.connect(":memory:")
    Reading.conn.row_factory = sqlite3.Row
    Reading.conn.execute("CREATE TABLE refresh_runs (id INTEGER, finished_at TEXT)")
    monkeypatch.setattr(peers, "table", lambda reading: {"read": True})
    monkeypatch.setattr(peers, "_held", {})
    assert peers._table(Reading, ("a",)) == {"read": True} and peers._held == {}
