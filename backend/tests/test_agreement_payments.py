"""Licence upfronts paid or received after the newest balance sheet."""

import agreement_payments
import forecast_view

HEADER = "ticker,counterparty,paid,amount_usd,tax_rate,source,quote,note\n"


def test_a_payment_counts_until_a_balance_sheet_reaches_it(tmp_path):
    path = tmp_path / "p.csv"
    path.write_text(HEADER + 'AAA,BBB,2026-10-01,1000,0.2,s,"BBB paid AAA",\n'
                             'BBB,AAA,2026-10-01,-1000,,s,"BBB paid AAA",\n')
    got = agreement_payments.after("AAA", "2026-09-30", path)
    assert [r["net_usd"] for r in got["received"]] == [800.0] and got["paid"] == []
    paid = agreement_payments.after("bbb", "2026-09-30", path)
    assert [r["net_usd"] for r in paid["paid"]] == [-1000.0] and paid["received"] == []
    assert agreement_payments.after("AAA", "2026-10-01", path)["received"] == []


def test_a_row_without_a_day_an_amount_or_a_quote_is_not_read(tmp_path):
    path = tmp_path / "p.csv"
    path.write_text(HEADER + 'A,B,2026-10,1,,s,q,\nA,B,2026-10-01,,,s,q,\nA,B,2026-10-01,1,,s,,\n')
    assert agreement_payments.rows(path) == []
    assert agreement_payments.after("A", None, path) == {"received": [], "paid": []}


def test_every_row_of_the_register_reads():
    rows = agreement_payments.rows()
    assert rows and all(r["source"] and r["counterparty"] for r in rows)


def test_a_row_moves_to_another_share_count_whole():
    row = {"name": "x", "per_share": 10.0, "rnpv": 100.0, "gate": {"per_share_swing": 4.0,
           "pos": 0.5}, "band": None}
    assert forecast_view._on_count([row], 0.5) == [
        {"name": "x", "per_share": 5.0, "rnpv": 100.0,
         "gate": {"per_share_swing": 2.0, "pos": 0.5}, "band": None}]
