"""A company just bought stands at the price paid until there is evidence of its own
(deal_carry.py, decided 2026-12-28, the first open question of the cost fix)."""

import sqlite3

import pytest

import acquisitions
import breakpoints
import db
import deal_carry
import forecast_view as V

ASSETS = [{"asset_id": 1, "is_marketed": True}, {"asset_id": 2, "is_marketed": False}]


def _catalysts(*rows):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE catalysts (asset_id, title, catalyst_type, status,"
                 " expected_date, resolved_event_date)")
    conn.executemany("INSERT INTO catalysts VALUES (?, 't', 'data readout', ?, ?, ?)", rows)
    return conn


def test_a_result_after_the_closing_is_evidence_and_one_before_it_is_not():
    before = _catalysts((2, "met", "2027-01-10", None), (2, "pending", "2027-06-01", None))
    assert deal_carry.evidence(before, ASSETS, "2027-02-10", "2027-07-01") is None
    after = _catalysts((2, "missed", "2027-06-01", "2027-05-20"))
    assert "2027-05-20" in deal_carry.evidence(after, ASSETS, "2027-02-10", "2027-07-01")
    assert deal_carry.evidence(after, ASSETS, "2027-02-10", "2027-04-01") is None
    other = _catalysts((9, "met", "2027-05-20", None))
    assert deal_carry.evidence(other, ASSETS, "2027-02-10", "2027-07-01") is None


def test_a_year_of_sales_is_evidence_only_where_something_is_sold():
    none = _catalysts()
    assert deal_carry.evidence(none, ASSETS, "2027-02-10", "2028-02-09") is None
    assert "year" in deal_carry.evidence(none, ASSETS, "2027-02-10", "2028-02-10")
    assert deal_carry.evidence(none, ASSETS[1:], "2027-02-10", "2029-01-01") is None


@pytest.fixture
def closing(monkeypatch):
    """Sanofi's Insmed deal closed on 2026-12-20, on the book on this machine."""
    before = (V.company_verdict(str(db.DB_PATH), "SNY") or {}).get("sotp") or {}
    if before.get("with_pending_per_share") is None:
        pytest.skip("no Sanofi deal agreed and priced on the book on this machine")
    ledger = [dict(r) for r in acquisitions.rows()]
    for r in ledger:
        if r["ticker"] == "SNY" and acquisitions.same_target(r["target"], "Insmed"):
            r.update(status="completed", event_date="2026-12-20")
    monkeypatch.setattr(acquisitions, "rows", lambda path=None: [dict(r) for r in ledger])
    return before


def test_nothing_moves_on_the_day_a_deal_closes(closing):
    book = breakpoints.Book(str(db.DB_PATH), "SNY")
    s = book.sotp
    assert [d["target"] for d in s["bought_at_price"]["deals"]] == ["Insmed Incorporated"]
    assert s["bought_at_price_per_share"] > 0 and s["paid_after_per_share"] < 0
    assert s["equity_per_share"] == pytest.approx(closing["equity_per_share"])
    assert s["with_pending_per_share"] == pytest.approx(closing["with_pending_per_share"])
    unchanged = book.equity_with(lambda part, inputs: None, lambda part, scalars: None)
    assert unchanged == pytest.approx(book.equity, abs=1e-6)


def test_the_first_evidence_puts_the_assets_at_the_books_own_value(closing, monkeypatch):
    monkeypatch.setattr(deal_carry, "evidence", lambda *a: "a readout")
    s = V.company_verdict(str(db.DB_PATH), "SNY")["sotp"]
    assert s["bought_at_price_per_share"] is None
    assert s["equity_per_share"] == pytest.approx(closing["with_pending_per_share"])
