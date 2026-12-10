"""Disease groups beyond obesity, every shared population a pool, and the order of entry.

Step 8 of docs/plans/2026-12-08-news-to-valuation.md. pool_crowding counted one
population once only for the figure most claimants in a group shared; these pin that
every figure two or more claimants share is now a pool, that one asset's two claims in a
group keep a ratio each, that the groups seeded by migration 130 join the names the
book's own rows say are one population, and that the order of entry is reported always
and splits a short year only when switched on.
"""
import pytest

import db
import order_of_entry
import pool_crowding as PC
from test_pool_crowding import _claim


def _c(name, peak, size, start=2027, asset_id=None, **kw):
    got = _claim(name, peak, start=start, prevalence=size, incidence=size / 100, **kw)
    if asset_id is not None:
        got["asset_id"] = asset_id
    return got


# --------------------------------------------------------------------------- every pool
def test_every_population_two_claimants_share_is_crowded_not_only_the_largest_group():
    """Three claimants on one figure and two on another. Until 2026-12-09 only the three
    were crowded; the two kept a private copy of their patients each."""
    claims = [_c("a", 0.3, 1e6), _c("b", 0.3, 1e6), _c("c", 0.3, 1e6),
              _c("x", 0.3, 5e5), _c("y", 0.3, 5e5), _c("lone", 0.3, 2e5)]
    got = PC.solve(claims, years=20)
    by = {a["name"]: a for a in got["assets"]}
    for name in ("a", "b", "c", "x", "y"):
        assert by[name]["shares_pool"] and by[name]["ratio"] < 1.0, name
    assert by["lone"]["ratio"] == pytest.approx(1.0) and not by["lone"]["shares_pool"]
    # The views still report the population most claimants share.
    assert [a["name"] for a in got["assets"] if a["pooled"]] == ["a", "b", "c"]
    assert got["pooled"] == 3 and {p["pool"] for p in got["pools"]} == {1e6, 5e5}


def test_the_largest_pool_is_solved_exactly_as_before():
    """Adding the second population changes nothing for the first."""
    three = [_c("a", 0.3, 1e6), _c("b", 0.3, 1e6), _c("c", 0.3, 1e6)]
    alone = PC.solve(three, years=20)
    beside = PC.solve(three + [_c("x", 0.3, 5e5), _c("y", 0.3, 5e5)], years=20)
    for i in range(3):
        assert beside["assets"][i]["crowded"] == pytest.approx(alone["assets"][i]["crowded"])
    assert beside["shared"] == alone["shared"]


def test_one_asset_holding_two_claims_keeps_a_ratio_for_each(tmp_path):
    """Ivonescimab sits on lung cancer and on lung adenocarcinoma in one group, each a
    population of its own. Keyed by the asset alone the second ratio overwrote the first."""
    path = str(tmp_path / "g.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'A'), (2, 'BBB', 'B')")
    conn.execute("INSERT INTO indications (id, name) VALUES (1, 'Carcinoma, Non-Small-Cell Lung'),"
                 " (2, 'Lung Neoplasms')")
    rows = ((1, 1, 1, 1e6, 0.30), (2, 2, 1, 1e6, 0.30),      # both on 1e6: crowded hard
            (1, 1, 2, 4e6, 0.02), (3, 2, 2, 4e6, 0.02))       # both on 4e6: barely
    for asset_id, company, ind, prevalence, peak in rows:
        conn.execute("INSERT OR IGNORE INTO assets (id, owner_company_id, generic_name, is_marketed)"
                     " VALUES (?, ?, ?, 0)", (asset_id, company, f"drug{asset_id}"))
        for key, value in (("prevalence", prevalence), ("eligible_pct", 1.0),
                           ("incidence", prevalence / 100), ("penetration_peak_pct", peak),
                           ("ramp_midpoint_year", 3.0), ("ramp_steepness", 1.0)):
            conn.execute("INSERT INTO assumptions (asset_id, indication_id, region, scenario,"
                         " key, value) VALUES (?, ?, 'US', 'base', ?, ?)",
                         (asset_id, ind, key, value))
    for asset_id in (1, 2, 3):
        conn.execute("INSERT INTO assumptions (asset_id, region, scenario, key, value)"
                     " VALUES (?, 'US', 'base', 'forecast_start_year', 2027)", (asset_id,))
    conn.commit()
    PC.clear_cache()
    assert PC.group_of(conn, 1) == PC.group_of(conn, 2) == "nsclc"
    one, two = PC.ratios(conn, 1), PC.ratios(conn, 2)
    assert set(one) == {1, 2} and set(two) == {1, 3}
    assert one[1] < two[1], "each claim keeps its own population's ratio"
    conn.close()


# --------------------------------------------------------------------------- the groups
def test_migration_130_joins_only_names_the_books_rows_say_are_one_population(tmp_path):
    path = str(tmp_path / "m.db")
    db.init(path)
    conn = db.get_connection(path)
    groups = dict(conn.execute("SELECT indication_name, group_key FROM indication_groups"))
    assert groups["Lung Neoplasms"] == groups["Carcinoma, Non-Small-Cell Lung"] == "nsclc"
    assert groups["Hyperlipoproteinemias"] == groups["Cardiovascular Diseases"]
    assert groups["Chronic Pain"] == groups["Diabetic Neuropathies"]
    assert groups["Preclinical Alzheimer's disease"] == groups["Alzheimer Disease"]
    assert groups["Amyloid Neuropathies, Familial"] == groups["Amyloidosis"]
    assert groups["Obesity"] == "obesity", "065's groups stand"
    # Considered and left out: their pools differ in the book.
    for name in ("Eczema", "Dermatitis, Atopic", "Multiple Sclerosis, Chronic Progressive",
                 "Chronic Inducible Urticaria", "Polymyositis"):
        assert name not in groups, name
    # Every row says why.
    assert all(n for (n,) in conn.execute("SELECT note FROM indication_groups"))
    conn.close()


# --------------------------------------------------------------------------- order of entry
def test_entry_positions_share_a_place_in_the_same_year():
    claims = [_c("a", 0.1, 1e6, start=2027), _c("b", 0.1, 1e6, start=2027),
              _c("c", 0.1, 1e6, start=2029), _c("d", 0.1, 5e5, start=2031),
              _c("e", 0.1, 5e5, start=None)]
    got = PC.entry_positions(claims)
    assert [got[i] for i in range(5)] == [1, 1, 3, 1, None]
    solved = PC.solve(claims[:3], years=10)
    assert [a["entry_position"] for a in solved["assets"]] == [1, 1, 3]


def test_switched_off_a_short_year_is_cut_evenly(monkeypatch):
    monkeypatch.setenv(order_of_entry.ENV, "0")
    assert order_of_entry.exponent() is None
    claims = [_c("first", 0.8, 1e6, start=2027), _c("late", 0.8, 1e6, start=2029)]
    assert PC.solve(claims, years=20) == PC.solve(claims, years=20, entry_exponent=None)


def test_switched_on_the_register_supplies_the_books_cited_figure(monkeypatch):
    monkeypatch.setenv(order_of_entry.ENV, "1")
    row = order_of_entry.basis()
    assert row["exponent"] == pytest.approx(0.49)
    assert "Management Science 1986" in row["source"]
    assert "biib_felzartamab.csv" in row["cited_in"]
    assert order_of_entry.exponent() == pytest.approx(0.49)


def test_no_register_no_split(monkeypatch, tmp_path):
    monkeypatch.setenv(order_of_entry.ENV, "1")
    monkeypatch.setattr(order_of_entry, "REGISTER", tmp_path / "missing.csv")
    assert order_of_entry.exponent() is None


def test_an_earlier_entrant_keeps_more_of_a_short_year_and_nobody_more_than_it_wants():
    claims = [_c("pioneer", 0.8, 1e6, start=2027), _c("second", 0.8, 1e6, start=2027),
              _c("third", 0.8, 1e6, start=2029)]
    even = PC.solve(claims, years=20)
    split = PC.solve(claims, years=20, entry_exponent=0.49)
    year = next(i for i, r in enumerate(split["shared"]) if r["rationed"])
    p, t = split["assets"][0]["crowded"][year], split["assets"][2]["crowded"][year]
    pe, te = even["assets"][0]["crowded"][year], even["assets"][2]["crowded"][year]
    assert p / t > pe / te, "the pioneer keeps more of the short year than the even cut gives"
    for row in split["shared"]:
        assert row["started"] <= row["pool"] + 1e-6
    # Two claimants entering together are split as evenly as before.
    assert split["assets"][0]["crowded"][year] == pytest.approx(split["assets"][1]["crowded"][year])


def test_a_pool_where_a_claimant_has_no_entry_year_keeps_the_neutral_rule():
    claims = [_c("a", 0.8, 1e6, start=2027), _c("b", 0.8, 1e6, start=None)]
    assert PC.solve(claims, years=20, first_year=2027, entry_exponent=0.49)["assets"] == \
        PC.solve(claims, years=20, first_year=2027)["assets"]
    assert not PC.solve(claims, years=20, first_year=2027, entry_exponent=0.49)["pools"][0]["by_entry"]


def test_split_by_entry_with_equal_pulls_is_the_even_cut():
    wanted, weights = {0: 60.0, 1: 40.0, 2: 100.0}, {0: 1.0, 1: 0.5, 2: 1.0}
    kept = PC._split_by_entry(wanted, weights, 100.0, {0: 1.0, 1: 1.0, 2: 1.0})
    scale = 100.0 / sum(wanted[i] * weights[i] for i in wanted)
    for i in wanted:
        assert kept[i] == pytest.approx(wanted[i] * scale)
    # A claimant whose pulled share is more than it wants is capped and the rest shared.
    kept = PC._split_by_entry({0: 10.0, 1: 200.0}, {0: 1.0, 1: 1.0}, 100.0, {0: 5.0, 1: 1.0})
    assert kept[0] == pytest.approx(10.0) and kept[1] == pytest.approx(90.0)


def test_annotate_takes_the_first_us_approval_only_for_a_drug_approved_for_the_disease(monkeypatch, tmp_path):
    import approved_indications
    path = str(tmp_path / "o.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'A')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed) VALUES"
                 " (1, 1, 'old', 1), (2, 1, 'new', 0)")
    conn.execute("INSERT INTO approvals (asset_id, region, agency, approval_date) VALUES"
                 " (1, 'US', 'FDA', '2019-05-01')")
    conn.commit()
    monkeypatch.setattr(approved_indications, "indication_ids",
                        lambda c, a: {7} if a == 1 else set())
    claims = [{"asset_id": 1, "indication_id": 7, "start": 2021},
              {"asset_id": 1, "indication_id": 8, "start": 2028},
              {"asset_id": 2, "indication_id": 7, "start": 2030}]
    order_of_entry.annotate(conn, claims)
    assert [c["entry_year"] for c in claims] == [2019, 2028, 2030]
    conn.close()


def test_ratios_follow_the_switch(monkeypatch, tmp_path):
    """The switch reaches the valuation through ratios, and its state is part of the
    cache key, so turning it on does not serve the even cut from before."""
    from test_pool_crowding import _pool_db
    conn = _pool_db(tmp_path)
    conn.execute("UPDATE assumptions SET value = 0.6 WHERE key = 'penetration_peak_pct'")
    conn.execute("UPDATE assumptions SET value = 2030 WHERE key = 'forecast_start_year'"
                 " AND asset_id = 3")
    conn.commit()
    PC.clear_cache()
    monkeypatch.setenv(order_of_entry.ENV, "0")
    even = {**PC.ratios(conn, 367), **PC.ratios(conn, 332)}
    monkeypatch.setenv(order_of_entry.ENV, "1")
    split = {**PC.ratios(conn, 367), **PC.ratios(conn, 332)}
    assert split.get(3, 1.0) < even.get(3, 1.0), "the late entrant keeps less"
    assert split.get(1, 1.0) >= even.get(1, 1.0) - 1e-12, "the pioneers lose nothing"
    monkeypatch.setenv(order_of_entry.ENV, "0")
    assert {**PC.ratios(conn, 367), **PC.ratios(conn, 332)} == even
    conn.close()


def test_the_split_is_on_unless_switched_off(monkeypatch):
    monkeypatch.delenv(order_of_entry.ENV, raising=False)
    assert order_of_entry.exponent() == pytest.approx(0.49)


def test_a_seed_that_already_cut_itself_is_not_cut_again():
    """Felzartamab, zigakibart and velzatinib state peaks already cut by entry order: in a
    short year each is pulled as the pioneer is, so the solve charges it nothing more."""
    claims = [_c("pioneer", 0.8, 1e6, start=2027), _c("self_cut", 0.8, 1e6, start=2029)]
    plain = PC.solve(claims, years=20, entry_exponent=0.49)
    claims[1]["entry_applied"] = True
    exempt = PC.solve(claims, years=20, entry_exponent=0.49)
    even = PC.solve(claims, years=20)
    year = next(i for i, r in enumerate(plain["shared"]) if r["rationed"])
    late = lambda got: got["assets"][1]["crowded"][year]
    assert late(plain) < late(even), "an ordinary late entrant keeps less"
    assert late(exempt) == pytest.approx(late(even)), "the self-cut seed keeps the even cut"


def test_the_seeds_named_in_the_register_are_the_ones_exempted(tmp_path):
    path = str(tmp_path / "e.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'BIIB', 'B'),"
                 " (2, 'NVS', 'N'), (3, 'AAA', 'A')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name) VALUES"
                 " (1, 1, 'Felzartamab'), (2, 2, 'Zigakibart'), (3, 3, 'Felzartamab')")
    conn.commit()
    try:
        assert order_of_entry.applied_assets(conn) >= {1, 2}
        assert 3 not in order_of_entry.applied_assets(conn)
    finally:
        conn.close()
