"""Offerings, acquisitions and licences written to the registers (company_events.py)."""
import datetime as dt
import json
import pathlib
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
    assert "AAA,common stock,2026-12-05,150000000,10000000,2026-12-05," in text
    assert "automatically" in text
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


ACQ = ("Big Pharma and Halo Bio today announced a definitive agreement under which Big Pharma "
       "will acquire Halo Bio for $1.8 billion in cash at closing, plus a contingent payment of "
       "up to $400 million upon a commercial milestone. Halo Bio's lead asset is HB-1.")


def _acquire(tmp_path, reply):
    path, conn = _book(tmp_path)
    conn.execute("UPDATE companies SET name = 'Big Pharma'")
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at) VALUES"
                 " (1, 'press_ir', 'Big Pharma to acquire Halo Bio', 'https://ir.big.test/9',"
                 " '2026-12-10')")
    conn.commit()
    root = tmp_path / "data"
    root.mkdir()
    repo = pathlib.Path(__file__).resolve().parents[2] / "data"
    for name in ("pending_acquisitions.csv", "acquisitions.csv"):
        shutil.copy(repo / name, root)
    got = CE.extract(path, today=dt.date(2026, 12, 10), root=root, text_of=lambda r: ACQ,
                     complete=lambda s, u, m, schema=None: reply,
                     ask=lambda s, u, schema, model=None: json.dumps({"agree": True, "why": "x"}))
    return got, conn, root


def test_an_agreed_acquisition_writes_its_price_and_its_deal_the_same_hour(tmp_path):
    """Halia, 2026-12-10: the register row came from the watch, the price and the deals
    row only from the next refresh's headlines."""
    reply = _reply(kind="acquisition", counterparty="Halo Bio", product="HB-1",
                   total_value_text="$1.8 billion in cash at closing", quote=ACQ.split(". ")[0] + ".",
                   upfront_usd=1.8e9, upfront_text="$1.8 billion in cash at closing",
                   contingent_usd=4e8, contingent_text="up to $400 million")
    got, conn, root = _acquire(tmp_path, reply)
    assert got["written"] == 1
    ledger = (root / "acquisitions.csv").read_text()
    assert "AAA,Halo Bio,HB-1,2026-12-10,agreed,,1800.0,400.0,2200.0" in ledger
    deal = conn.execute("SELECT deal_type, counterparty, upfront_usd, total_usd FROM deals"
                        " WHERE counterparty = 'Halo Bio'").fetchone()
    assert tuple(deal) == ("acquisition", "Halo Bio", 1.8e9, 2.2e9)
    assert conn.execute("SELECT status FROM company_events WHERE register = 'acquisitions.csv'"
                        ).fetchone()[0] == "written"
    # The same deal read again writes neither row a second time.
    assert CE.already("acquisitions.csv", {"ticker": "AAA", "target": "Halo Bio"}, root)


def test_a_whole_company_bought_with_no_drug_named_is_held_not_written_blank(tmp_path):
    """AstraZeneca's Rhythm, 2026-12-15: the release named no product, the row went in with
    the asset empty, and every reader of the register skipped it without a word."""
    reply = _reply(kind="acquisition", counterparty="Halo Bio", product="",
                   total_value_text="$1.8 billion in cash at closing", quote=ACQ.split(". ")[0] + ".",
                   upfront_usd=1.8e9, upfront_text="$1.8 billion in cash at closing",
                   contingent_usd=None, contingent_text=None)
    got, conn, root = _acquire(tmp_path, reply)
    assert got["written"] == 0 and got["held"] == 1
    assert "Halo Bio" not in (root / "pending_acquisitions.csv").read_text()
    held = conn.execute("SELECT status, reason FROM company_events"
                        " WHERE register = 'pending_acquisitions.csv'").fetchone()
    assert held[0] == "held" and "no drug is named" in held[1]


def test_an_amount_not_in_the_release_writes_no_price(tmp_path):
    reply = _reply(kind="acquisition", counterparty="Halo Bio", product="HB-1",
                   total_value_text="$1.8 billion in cash at closing", quote=ACQ.split(". ")[0] + ".",
                   upfront_usd=2.1e9, upfront_text="$2.1 billion", contingent_usd=None,
                   contingent_text=None)
    got, conn, root = _acquire(tmp_path, reply)
    assert got["written"] == 1                              # the register row stands
    assert "Halo Bio" not in (root / "acquisitions.csv").read_text()


def test_only_common_stock_is_dated_into_the_count_at_its_closing():
    """Common stock is in the filer's count from the day it is issued. Written with no
    in_count_from, as every offering was, its shares would be added for ever (audit BS-8).
    A warrant or a convertible is left for a person: its own filing says when it counts."""
    assert CE._is_common_stock("common stock")
    assert CE._is_common_stock("American depositary shares")
    assert CE._is_common_stock("ordinary shares")
    for security in ("pre-funded warrants to purchase common stock",
                     "Class A convertible preferred stock", "convertible senior notes",
                     "units of common stock and warrants", ""):
        assert not CE._is_common_stock(security)
