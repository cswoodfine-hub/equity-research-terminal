"""Offerings, acquisitions and licences written to the registers (company_events.py)."""
import datetime as dt
import json
import shutil

import company_events as CE
from test_catalyst_outcomes import _book

DOC = ("Acme Biosciences today announced the closing of its underwritten public offering of "
       "10,000,000 shares of common stock at $15.00 per share, for gross proceeds of "
       "$150.0 million, on December 5, 2026.")


def _reply(**kw):
    base = {"kind": "offering", "counterparty": None, "security": "common stock",
            "gross_proceeds_usd": 150000000, "gross_proceeds_text": "$150.0 million",
            "common_shares": 10000000, "common_shares_text": "10,000,000 shares",
            "closing_date": "2026-12-05", "closed": True, "cash_per_share": None,
            "cash_per_share_text": None, "cvr_max_per_share": None, "total_value_text": None,
            "expected_close": None, "milestones_musd": None, "milestones_text": None,
            "product": None, "quote": DOC}
    return json.dumps({**base, **kw})


def _run(tmp_path, reply, agree=True):
    path, conn = _book(tmp_path)
    conn.execute("UPDATE companies SET name = 'Acme Biosciences'")
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at) VALUES"
                 " (1, 'press_ir', 'Acme announces closing of public offering',"
                 " 'https://ir.acme.test/1', '2026-12-05')")
    conn.commit()
    root = tmp_path / "data"
    root.mkdir()
    shutil.copy(CE.ROOT / "issued_after_balance_sheet.csv", root)
    got = CE.extract(path, today=dt.date(2026, 12, 8), root=root, text_of=lambda r: DOC,
                     complete=lambda s, u, m, schema=None: reply,
                     ask=lambda s, u, schema, model=None: json.dumps({"agree": agree, "why": "x"}))
    return got, conn, (root / "issued_after_balance_sheet.csv").read_text()


def test_a_closed_offering_is_written_to_the_register_with_its_quote(tmp_path):
    got, conn, text = _run(tmp_path, _reply())
    assert got["written"] == 1
    assert "AAA,common stock,2026-12-05,150000000,10000000" in text and "automatically" in text
    assert conn.execute("SELECT status FROM input_changes").fetchone()[0] == "applied"


def test_a_figure_not_in_the_filing_is_held_not_written(tmp_path):
    got, conn, text = _run(tmp_path, _reply(gross_proceeds_text="$175.0 million"))
    assert got["written"] == 0 and got["held"] == 1 and "AAA,common stock" not in text


def test_the_second_read_must_agree(tmp_path):
    got, conn, text = _run(tmp_path, _reply(), agree=False)
    assert got["written"] == 0 and got["held"] == 1


def test_licence_money_received_writes_nothing(tmp_path):
    got, conn, text = _run(tmp_path, _reply(kind="none"))
    assert got["written"] == 0 and got["held"] == 0
    assert conn.execute("SELECT status FROM company_events").fetchone()[0] == "nil"
