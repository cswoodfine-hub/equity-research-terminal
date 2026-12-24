"""The Medicare negotiated price on one product's page: the cycle table read from CMS's
fact sheets, the engine's US price step, and the view of what the base case takes off the
product (until 2026-12-24 a bear case beside the value; roadmap R8). No network."""

from __future__ import annotations

import ast
import html
import pathlib
import re
import sys

import pytest

import db
import forecast as F
import ira_bear
import seed
from test_loe_in_base import _product

ROOT = pathlib.Path(__file__).resolve().parents[2]
APP = ROOT / "frontend" / "streamlit_app.py"


def test_the_cohorts_carry_cms_savings_as_a_share_of_gross():
    got = ira_bear.cohorts()
    assert got[2026]["savings_share"] == pytest.approx(6 / 56.2)
    assert got[2027]["savings_share"] == pytest.approx(12 / 42.5)
    assert got[2026]["base_year"] == 2023 and got[2027]["base_year"] == 2024
    # CMS published the 2028 cycle's prices and saving in November 2026.
    assert got[2028]["base_year"] == 2025
    assert got[2028]["savings_share"] == pytest.approx(9.2 / 25.6)


def test_the_price_step_cuts_the_us_line_from_its_year_and_leaves_the_regions():
    europe = [{"region": "EU", "label": "Europe", "share": 0.4, "share_basis": "filed",
               "year": 2040, "in_base": False, "basis": "stated"}]
    plain = F.build(_product(record=2040, regions=europe))
    stepped = F.build(dict(_product(record=2040, regions=europe),
                           price_step={"from_year": 2028, "factor": 0.25, "basis": "test"}))
    years = plain["years"]
    for i, year in enumerate(years):
        us_plain = plain["revenue_after_loe"][i] - plain["regions"][0]["revenue_after_loe"][i]
        us_step = stepped["revenue_after_loe"][i] - stepped["regions"][0]["revenue_after_loe"][i]
        assert us_step == pytest.approx(us_plain * (0.75 if year >= 2028 else 1.0))
        assert (stepped["regions"][0]["revenue_after_loe"][i]
                == pytest.approx(plain["regions"][0]["revenue_after_loe"][i]))
    assert stepped["npv"] < plain["npv"]
    assert any("cut by 25.0%" in n for n in stepped["notes"])


def test_the_view_values_the_product_with_and_without_the_price_the_base_carries(
        tmp_path, monkeypatch):
    db_file = tmp_path / "t.db"
    db.init(db_file)
    seed.load_companies(db_file)
    conn = db.get_connection(db_file)
    cid = conn.execute("SELECT id FROM companies WHERE ticker = 'LLY'").fetchone()[0]
    conn.execute("UPDATE companies SET reporting_currency = 'USD' WHERE id = ?", (cid,))
    conn.execute("INSERT INTO assets (owner_company_id, brand_name, is_marketed)"
                 " VALUES (?, 'Testdrug', 1)", (cid,))
    aid = conn.execute("SELECT id FROM assets WHERE brand_name = 'Testdrug'").fetchone()[0]
    conn.commit()
    europe = [{"region": "EU", "label": "Europe", "share": 0.4, "share_basis": "filed",
               "year": 2040, "in_base": False, "basis": "stated"}]
    step = {"drug": "TESTDRUG", "ipay": 2027, "from_year": 2027, "factor": 0.18,
            "net_cut": 0.36, "net_cut_basis": "the 2027 cycle's net saving (CMS)",
            "medicare_share": 0.5, "share_basis": "test", "share_default": False,
            "medicare_year": 2024, "basis": "test"}
    monkeypatch.setattr(ira_bear.assumptions_module, "load", lambda c, a, s: dict(
        _product(record=2040, regions=europe, revenue_growth_pct=0.0), price_step=step))
    got = ira_bear.for_asset(conn, aid)
    assert got["ipay"] == 2027 and got["factor"] == pytest.approx(0.18)
    assert got["applied"] and got["until_year"] == 2040 and got["carried"] == 0.0
    assert got["npv_with"] < got["npv_without"] and got["currency"] == "USD"
    # A selection that takes no cut, and a drug CMS never selected, show nothing.
    monkeypatch.setattr(ira_bear.assumptions_module, "load", lambda c, a, s: dict(
        _product(record=2040, regions=europe), price_step={**step, "factor": 0.0,
                                                            "reason": "test"}))
    assert ira_bear.for_asset(conn, aid) is None
    monkeypatch.setattr(ira_bear.assumptions_module, "load",
                        lambda c, a, s: _product(record=2040, regions=europe))
    assert ira_bear.for_asset(conn, aid) is None


def test_the_page_states_the_price_in_the_base_with_both_halves():
    sys.path.insert(0, str(ROOT / "frontend"))
    import theme
    tree = ast.parse(APP.read_text(), feature_version=(3, 9))
    names = {"_ira_bear_html", "_prof_rows", "_money_mm", "html_escape"}
    keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    space = {"html": html, "re": re, "T": theme}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(APP), "exec"), space)
    bear = {"ipay": 2027, "factor": 0.155, "applied": True, "until_year": 2032,
            "carried": 0.0, "cut": 0.155, "medicare_share": 0.43,
            "share_basis": "Medicare's 2024 gross (Part D, CMS) at the cycle's 56% "
                           "net-to-gross, against the 2024 US line",
            "net_cut": 0.36, "net_cut_basis": "the 2027 cycle's net saving with the "
                                              "coverage gap discount program counted (CMS)",
            "npv_without": 18636.0, "npv_with": 17134.0, "currency": "USD"}

    def text(payload):
        return re.sub(r"\s+", " ", html.unescape(re.sub(
            r"<[^>]+>", " ", "".join(space["_ira_bear_html"](payload)))))

    got = text(bear)
    assert "Medicare negotiated price · in the base" in got
    assert "from 2027 15.5% off the US line, until the 2032 loss of exclusivity" in got
    assert "Medicare share 43%: Medicare's 2024 gross" in got
    assert "net cut 36%, the 2027 cycle's net saving with the coverage gap" in got
    assert "18.6 bn without it, 17.1 bn with it" in got
    assert "not applied: a generic or biosimilar" in text({**bear, "applied": False})
    assert "loses its exclusivity in 2026, before the price starts" in text(
        {**bear, "applied": False, "until_year": 2026})
    assert "already in the base" in text({**bear, "applied": False, "cut": 0.0})
    assert space["_ira_bear_html"](None) == []
