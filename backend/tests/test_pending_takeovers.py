"""A company agreed to be bought for cash: the bid leads its note and is a lens of its own."""

import db
import fair_value
import forecast_note
import pending_takeovers

REGISTER = ("# a bid\n"
            "target,acquirer,announced,cash_per_share,cvr_max_per_share,currency,terms,accession,expected_close\n"
            "lnth,Curium,2026-11-10,102.50,12.00,USD,\"$102.50 in cash and a CVR\",0001,in the first half of 2027\n"
            "XYZ,Nobody,2026-01-01,,,USD,no price,0002,\n")


def test_the_register_reads_a_bid_and_skips_one_without_a_price(tmp_path):
    path = tmp_path / "bids.csv"
    path.write_text(REGISTER)
    got = pending_takeovers.rows(path)
    assert [r["target"] for r in got] == ["LNTH"]
    assert got[0]["cash_per_share"] == 102.5 and got[0]["cvr_max_per_share"] == 12.0
    assert pending_takeovers.for_target("XYZ", path) is None


def test_the_bid_states_the_spread_and_leads_the_company_note(tmp_path):
    path = tmp_path / "bids.csv"
    path.write_text(REGISTER)
    bid = pending_takeovers.bid("LNTH", 100.0, "Lantheus", path)
    assert abs(bid["spread_pct"] - 0.025) < 1e-12
    assert bid["sentence"].startswith("Lantheus has agreed to be bought by Curium for $102.50")
    assert "up to $12.00" in bid["sentence"]
    body = forecast_note._deals({"takeover_bid": bid, "pending_acquisitions": ["a deal"]})
    assert body == [bid["sentence"], "a deal"]
    assert pending_takeovers.bid("LLY", 100.0, path=path) is None


class _Book:
    def __init__(self, bid, currency="USD"):
        self.verdict = {"takeover_bid": bid}
        self.sotp = {"fx": {"currency": currency}}


def test_the_bid_is_a_fair_value_lens_with_the_cvr_only_at_the_high(tmp_path):
    path = tmp_path / "bids.csv"
    path.write_text(REGISTER)
    bid = pending_takeovers.bid("LNTH", 100.0, path=path)
    lens = fair_value.agreed_bid(_Book(bid))
    assert (lens["low"], lens["mid"], lens["high"]) == (102.5, 102.5, 114.5)
    assert lens["key"] == "agreed_bid"
    assert fair_value.agreed_bid(_Book(bid, "EUR")) is None
    assert fair_value.agreed_bid(_Book(None)) is None


def test_a_company_agreed_to_be_bought_is_carried_at_the_cash(monkeypatch):
    """Accuracy plan D5: the headline is the cash agreed, the contingent right left out, the
    company's own sum beside it, and every trial is of that sum."""
    import breakpoints
    import pytest
    if not pending_takeovers.for_target("LNTH"):
        pytest.skip("Lantheus's deal has closed or broken")
    book = breakpoints.Book(str(db.DB_PATH), "LNTH")
    if not book.ok:
        pytest.skip("the book on this machine holds no Lantheus sum")
    s = book.sotp
    assert s["equity_per_share"] == book.headline == 102.5 == s["forward_12m"]
    assert s["stand_alone_per_share"] == book.equity != 102.5
    assert s["agreed_bid_per_share"] == pytest.approx(102.5 - book.equity)
    unchanged = book.equity_with(lambda part, inputs: None, lambda part, scalars: None)
    assert unchanged == pytest.approx(book.equity, abs=1e-6)
    assert fair_value.headline(book) == {"value": 102.5, "reason": None, "basis": "agreed bid"}
    got = fair_value.company(str(db.DB_PATH), "LNTH", rating_only=True)
    assert got["equity_per_share"] == 102.5 and got["stand_alone_per_share"] == book.equity
    assert not got["rating"]["ok"] and "agreed to be bought" in got["rating"]["reason"]
