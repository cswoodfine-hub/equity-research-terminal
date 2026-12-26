"""The revisit log (revisits.py, R5; audit LEAD-02 and W5-17).

What can go wrong: a gap the writer typed rather than the book's, a revisit closed twice or
its opening rewritten, a direction read the wrong way round, a check that calls a pattern on
three revisits, and a log that writes under data/ or into the book.
"""

import ast
import inspect
import json
import os
from pathlib import Path

import pytest

import db
import random_audit as RA
import revisits as RV

UNIVERSE_HEADER = "ticker,name\n"
OPENING = ("id", "ticker", "opened_at", "by", "trigger", "trigger_ref", "scope", "note", "book")


@pytest.fixture
def book(tmp_path):
    """Three companies: AAA below its price, BBB above it, CCC never valued."""
    path = str(tmp_path / "book.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.executemany(
        "INSERT INTO model_calls (as_of, ticker, price, price_date, fair_value) VALUES (?, ?, ?, ?, ?)",
        [("2026-12-20", "AAA", 10.0, "2026-12-19", 12.0),
         ("2026-12-24", "AAA", 10.0, "2026-12-23", 8.0),
         ("2026-12-24", "BBB", 10.0, "2026-12-23", 15.0),
         ("2026-12-24", "DDD", 4.0, "2026-12-23", 2.0),
         ("2026-12-24", "EEE", 4.0, "2026-12-23", 1.0)])
    conn.commit()
    conn.close()
    universe = tmp_path / "companies_seed.csv"
    universe.write_text(UNIVERSE_HEADER + "".join(f"{t},{t} Inc\n"
                                                  for t in ("AAA", "BBB", "CCC")))
    return {"db": path, "ledger": tmp_path / "ledger" / "revisits", "universe": universe}


def _open(book, ticker, trigger="event", **kw):
    return RV.open_revisit(ticker, trigger, db_path=book["db"], ledger=book["ledger"],
                           universe_path=book["universe"], **kw)


def test_a_revisit_carries_the_books_gap_and_not_the_writers(book):
    before = os.stat(book["db"]).st_mtime_ns
    got = _open(book, "AAA", ref="8-K 2026-12-23", scope="the lead asset", by="session r5")
    assert got["book"]["as_of"] == "2026-12-24"            # the newest call
    assert got["book"]["fair_value"] == 8.0 and got["book"]["price"] == 10.0
    assert got["book"]["gap"] == pytest.approx(-0.2)
    on_file = json.loads(Path(got["path"]).read_text())
    assert on_file["book"] == got["book"] and on_file["closed_at"] is None
    assert Path(got["path"]).name.endswith(f"-AAA-{got['id']}.json")
    assert os.stat(book["db"]).st_mtime_ns == before       # reading the book wrote nothing
    # Nobody can hand it a value, a price or a gap.
    params = set(inspect.signature(RV.open_revisit).parameters)
    assert not params & {"value", "price", "gap", "fair_value", "close"}
    never = _open(book, "CCC")
    assert never["book"]["gap"] is None and never["book"]["as_of"] is None


def test_an_unknown_trigger_or_ticker_is_refused(book):
    with pytest.raises(ValueError):
        _open(book, "AAA", trigger="looked cheap")
    with pytest.raises(ValueError):
        _open(book, "ZZZ")
    assert "price_gap" in RV.TRIGGERS and "random_audit" in RV.TRIGGERS
    assert not book["ledger"].exists() or not list(book["ledger"].glob("*.json"))


def test_a_revisit_closes_once_with_the_way_the_value_moved(book):
    up = _open(book, "AAA")
    closed = RV.close_revisit(up["id"], before=8.0, after=9.0, ref="PR #70",
                              ledger=book["ledger"])
    assert closed["direction"] == "up" and closed["change_pct"] == pytest.approx(0.125)
    with pytest.raises(ValueError):
        RV.close_revisit(up["id"], unchanged=True, ledger=book["ledger"])
    on_file = json.loads(Path(up["path"]).read_text())
    assert {k: on_file[k] for k in OPENING} == {k: up[k] for k in OPENING}   # untouched
    down = _open(book, "BBB")
    assert RV.close_revisit(down["id"], before=15.0, after=12.5,
                            ledger=book["ledger"])["direction"] == "down"
    same = _open(book, "BBB", trigger="scheduled")
    assert RV.close_revisit(same["id"], unchanged=True,
                            ledger=book["ledger"])["direction"] == "none"
    flat = _open(book, "AAA", trigger="random_audit", ref="2026-12")
    with pytest.raises(ValueError):
        RV.close_revisit(flat["id"], before=8.0, ledger=book["ledger"])
    assert RV.close_revisit(flat["id"], before=8.0, after=8.0,
                            ledger=book["ledger"])["direction"] == "none"
    on_file = RV.entries(book["ledger"])
    assert {e["id"] for e in on_file} == {up["id"], down["id"], same["id"], flat["id"]}
    assert [e["opened_at"] for e in on_file] == sorted(e["opened_at"] for e in on_file)


def _made_up(gaps_and_moves, trigger="event", as_of="2026-12-24"):
    return [{"id": f"{i:08d}", "ticker": "AAA", "trigger": trigger, "opened_at": f"2026-12-24T00:00:{i:02d}Z",
             "book": {"as_of": as_of, "gap": gap}, "closed_at": "x" if move else None,
             "direction": move} for i, (gap, move) in enumerate(gaps_and_moves)]


def test_the_check_reads_where_revisits_open_and_which_way_they_move():
    # Every revisit opened below the price and every one moved the value up: the W5-17 shape.
    chased = _made_up([(-0.3, "up")] * 12)
    got = RV.blindness(chased, {"2026-12-24": 0.4})
    assert got["where_opened"]["k"] == 12
    assert got["where_opened"]["against"] == pytest.approx(0.4)
    assert got["where_opened"]["reading"] == "revisits cluster where the book is below the price"
    assert got["which_way"]["reading"] == "changes move the value towards the price"
    # Down from above the price is towards it too; up from above it is away.
    assert RV.blindness(_made_up([(0.5, "down")] * 12), {})["which_way"]["k"] == 12
    away = RV.blindness(_made_up([(0.5, "up")] * 12), {"2026-12-24": 0.5})
    assert away["which_way"]["reading"] == "changes move the value away from the price"
    # A direction-blind record: half below, half above, moves either way.
    blind = _made_up([(-0.2, "up"), (-0.2, "down"), (0.3, "up"), (0.3, "down")] * 5)
    got = RV.blindness(blind, {"2026-12-24": 0.5})
    assert got["where_opened"]["reading"] == "no difference shown"
    assert got["which_way"]["reading"] == "no difference shown"
    # Too few to read is said, with the counts.
    few = RV.blindness(_made_up([(-0.3, "up")] * 3), {"2026-12-24": 0.4})
    assert few["where_opened"]["reading"].startswith("too few to read")
    assert few["which_way"]["k"] == 3 and few["which_way"]["n"] == 3
    # Unchanged and open revisits count as revisits and say nothing about direction.
    mixed = RV.blindness(_made_up([(-0.3, "none"), (-0.3, None), (None, "up")]), {})
    assert (mixed["revisits"], mixed["with_gap"], mixed["open"], mixed["unchanged"]) == (3, 2, 1, 1)
    assert mixed["which_way"]["n"] == 0


def test_the_check_takes_the_books_own_base_rate_and_splits_by_trigger(book):
    a = _open(book, "AAA", trigger="price_gap")
    RV.close_revisit(a["id"], before=8.0, after=9.5, ledger=book["ledger"])
    b = _open(book, "BBB", trigger="random_audit", ref="2026-12")
    RV.close_revisit(b["id"], before=15.0, after=15.5, ledger=book["ledger"])
    got = RV.check(book["db"], book["ledger"])
    # On 2026-12-24 AAA, DDD and EEE sat below the price and BBB above: three of four.
    assert got["all"]["where_opened"]["against"] == pytest.approx(0.75)
    assert got["all"]["where_opened"]["k"] == 1 and got["all"]["where_opened"]["n"] == 2
    assert got["all"]["which_way"]["k"] == 1 and got["all"]["which_way"]["n"] == 2
    assert set(got["by_trigger"]) == {"price_gap", "random_audit"}
    assert got["by_trigger"]["random_audit"]["which_way"]["k"] == 0


def test_the_log_is_kept_beside_data_and_never_in_it(book, monkeypatch):
    assert RV.LEDGER.parent.name == "ledger"
    assert RA.DATA_DIR not in RV.LEDGER.parents
    monkeypatch.setenv("ER_TOOL_REVISITS", str(book["ledger"]))
    assert RV.ledger_dir() == book["ledger"]
    _open(book, "AAA")
    assert len(list(book["ledger"].glob("*.json"))) == 1


def test_the_log_imports_nothing_from_the_valuation():
    tree = ast.parse(Path(RV.__file__).read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported <= {"__future__", "argparse", "datetime", "json", "math", "os", "sqlite3",
                        "sys", "uuid", "pathlib", "random_audit"}, imported


def test_the_command_line_opens_lists_and_closes(book, monkeypatch, capsys):
    monkeypatch.setenv("ER_TOOL_REVISITS", str(book["ledger"]))
    monkeypatch.setattr(RA, "UNIVERSE", book["universe"])
    assert RV._main(["open", "AAA", "--trigger", "event", "--db", book["db"],
                     "--by", "session test"]) == 0
    revisit = RV.entries()[0]
    assert revisit["by"] == "session test"
    assert RV._main(["list", "--open"]) == 0
    assert revisit["id"] in capsys.readouterr().out
    assert RV._main(["close", revisit["id"], "--unchanged"]) == 0
    assert RV._main(["check", "--db", book["db"]]) == 0
    assert "too few to read" in capsys.readouterr().out
