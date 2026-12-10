"""News to value (news_value.py): each event with what it moved a share, and the two
answers to an automatic write."""
import json
import shutil

import pytest

import assumptions
import company_events as CE
import db
import news_value as NV
from test_catalyst_outcomes import _book

EVENT = "url:abc"
RULE = "sizer:approval"


def _setup(tmp_path, monkeypatch):
    path, conn = _book(tmp_path)
    conn.execute("UPDATE companies SET reporting_currency = 'USD'")
    conn.execute("INSERT INTO financials (company_id, period_end, period_type, metric, value)"
                 " VALUES (1, '2026-09-30', 'Q', 'WeightedAverageDilutedShares', 40000000)")
    assumptions.save(conn, 10, [{"key": "pos", "value": 0.55, "source": "seed"}],
                     reason="initial_seed")
    # The automatic write, as the sizer makes it.
    assumptions.save(conn, 10, [{"key": "pos", "value": 0.85, "source": "sized"}],
                     reason="label_change", changed_by="sizer", event_id=EVENT, rule_id=RULE)
    conn.execute("UPDATE assumption_edits SET rnpv_before = 100, rnpv_after = 140"
                 " WHERE event_id = ?", (EVENT,))
    conn.execute("INSERT INTO news_events (event_id, kind, source, ticker, url, title,"
                 " published_at, first_seen_at) VALUES (?, 'press', 'press_ir', 'AAA',"
                 " 'https://ir.aaa.test/1', 'FDA approves Rhapsido', '2026-12-08',"
                 " '2026-12-08T10:00:00Z')", (EVENT,))
    conn.execute("INSERT INTO input_changes (change_key, event_id, rule_id, ticker, asset_name,"
                 " key, old_value, new_value, status, reason, created_at, decided_at)"
                 " VALUES (?, ?, ?, 'AAA', 'Rhapsido', 'pos', 0.55, 0.85, 'applied',"
                 " 'approved', ?, ?)",
                 (f"{EVENT}|{RULE}|AAA|asset:10|pos|ind:None", EVENT, RULE,
                  NV.events.now(), NV.events.now()))
    conn.commit()
    import forecast_view

    def save(db_path, ticker, asset_id, rows, **kw):
        c = db.get_connection(db_path)
        assumptions.save(c, asset_id, rows, reason=kw["reason"], rationale=kw["rationale"],
                         changed_by=kw["changed_by"], event_id=kw.get("event_id"))
        c.commit()
        c.close()
    monkeypatch.setattr(forecast_view, "save_assumptions", save)
    return path, conn


def _key(conn):
    return "change:" + conn.execute("SELECT change_key FROM input_changes").fetchone()[0]


def test_the_feed_shows_what_the_event_moved_a_share(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    got = NV.feed(conn)
    event = got["events"][0]
    assert event["state"] == "moved" and event["title"] == "FDA approves Rhapsido"
    item = event["items"][0]
    # 40m of value on 40m shares: one dollar a share.
    assert item["effect"]["per_share"] == pytest.approx(1.0)
    assert item["effect"]["currency"] == "USD"
    assert got["counts"]["unread"] == 1


def test_stands_marks_it_read_and_leaves_the_book(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    NV.act(_key(conn), "stands", db_path=path)
    got = NV.feed(conn)
    assert got["counts"]["unread"] == 0
    assert got["events"][0]["items"][0]["review"] == "stands"
    assert conn.execute("SELECT value FROM assumptions WHERE key = 'pos'").fetchone()[0] == 0.85


def test_reverse_puts_the_input_back_and_counts_against_the_rule(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    done = NV.act(_key(conn), "reverse", note="the label is narrower", db_path=path)
    assert "back to 0.55" in done["done"]
    assert conn.execute("SELECT value FROM assumptions WHERE key = 'pos'").fetchone()[0] == 0.55
    assert conn.execute("SELECT status FROM input_changes").fetchone()[0] == "reversed"
    last = conn.execute("SELECT changed_by, reason, event_id, rule_id FROM assumption_edits"
                        " ORDER BY id DESC LIMIT 1").fetchone()
    assert tuple(last) == ("analyst", "correction", EVENT, None)
    import review
    assert review.record(conn)[RULE]["reversed"] == 1
    with pytest.raises(NV.Refused, match="already reversed"):
        NV.act(_key(conn), "reverse", db_path=path)


def test_a_later_hand_edit_is_never_overwritten(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    assumptions.save(conn, 10, [{"key": "pos", "value": 0.7, "source": "mine"}],
                     reason="correction", changed_by="analyst")
    conn.commit()
    with pytest.raises(NV.Refused, match="a later edit stands"):
        NV.act(_key(conn), "reverse", db_path=path)
    assert conn.execute("SELECT value FROM assumptions WHERE key = 'pos'").fetchone()[0] == 0.7


def test_a_held_change_has_nothing_to_reverse(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    conn.execute("UPDATE input_changes SET status = 'held'")
    conn.commit()
    with pytest.raises(NV.Refused, match="nothing to reverse"):
        NV.act(_key(conn), "reverse", db_path=path)
    with pytest.raises(NV.Refused):
        NV.act("change:nope", "maybe", db_path=path)


def test_reverse_takes_a_register_row_out_and_nothing_else(tmp_path):
    path, conn = _book(tmp_path)
    root = tmp_path / "data"
    root.mkdir()
    shutil.copy(CE.ROOT / "pending_acquisitions.csv", root)
    before = (root / "pending_acquisitions.csv").read_text()
    row = {"acquirer": "AAA", "asset": "", "target": "Beta Bio", "announced": "2026-12-01",
           "terms": "$1.0 billion, in cash", "basis": "https://x.test: words", "target_cik": ""}
    CE.append("pending_acquisitions.csv", row, root)
    conn.execute("INSERT INTO company_events (event_key, ticker, kind, register, row_json,"
                 " status, url, read_at) VALUES ('url:d', 'AAA', 'acquisition',"
                 " 'pending_acquisitions.csv', ?, 'written', 'https://x.test', '2026-12-08')",
                 (json.dumps(row),))
    conn.execute("INSERT INTO input_changes (change_key, event_id, rule_id, ticker, key, status,"
                 " created_at) VALUES ('url:d|company:acquisition|AAA|pending_acquisitions.csv',"
                 " 'url:d', 'company:acquisition', 'AAA', 'pending_acquisitions.csv',"
                 " 'applied', '2026-12-08')")
    conn.commit()
    item = NV.feed(conn, days=90)["events"][0]["items"][0]
    assert item["type"] == "register" and item["row"]["target"] == "Beta Bio"
    NV.act("change:url:d|company:acquisition|AAA|pending_acquisitions.csv", "reverse",
           db_path=path, root=root)
    assert (root / "pending_acquisitions.csv").read_text() == before
    assert conn.execute("SELECT status FROM company_events").fetchone()[0] == "reversed"


def test_the_company_reader_skips_a_deal_the_register_holds(tmp_path):
    root = tmp_path / "data"
    root.mkdir()
    shutil.copy(CE.ROOT / "pending_acquisitions.csv", root)
    CE.append("pending_acquisitions.csv", {"acquirer": "SNY", "asset": "Brensocatib",
                                           "target": "Insmed Incorporated",
                                           "announced": "2026-11-23", "terms": "$41.0bn"}, root)
    why = CE.already("pending_acquisitions.csv",
                     {"acquirer": "SNY", "target": "Insmed", "terms": "about $41bn"}, root)
    assert why and "already holds this deal" in why
    assert CE.already("pending_acquisitions.csv",
                      {"acquirer": "SNY", "target": "Other Bio"}, root) is None


def test_the_worth_today_is_the_asset_with_and_without_the_write(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    import forecast
    monkeypatch.setattr(assumptions, "load", lambda c, a, s="base": {"scalars": {"pos": 0.85}})
    monkeypatch.setattr(forecast, "build", lambda inp: {"rnpv": 100 * inp["scalars"]["pos"]})
    item = NV.feed(conn)["events"][0]["items"][0]
    # 85 with the write, 55 without: 30m on 40m shares.
    assert item["effect_now"]["per_share"] == pytest.approx(0.75)


def test_a_correction_by_hand_on_the_event_is_listed(tmp_path, monkeypatch):
    path, conn = _setup(tmp_path, monkeypatch)
    assumptions.save(conn, 10, [{"key": "pos", "value": 0.9, "source": "mine"}],
                     reason="correction", changed_by="analyst", event_id=EVENT)
    conn.commit()
    items = NV.feed(conn)["events"][0]["items"]
    hand = [i for i in items if i["type"] == "edit"]
    assert len(hand) == 1 and hand[0]["rule"] == "by hand" and hand[0]["new"] == 0.9
