"""The month's random audit (random_audit.py, R5; audit LEAD-02 and W5-17).

What can go wrong: a draw that cannot be repeated, one that depends on how the universe file
is laid out, one that reads a value or a price (the gap would be choosing again), a register
edited by hand to hold other companies, and a tile that says an audit is done when it is not.
"""

import ast
import builtins
import csv
import datetime as dt
import hashlib
import random
import sqlite3
from pathlib import Path

import pytest

import book_data as B
import db
import random_audit as RA

HEADER = ("ticker,name,primary_exchange,country,reporting_currency,us_adr_ticker,"
          "is_foreign_private_issuer,is_sec_filer,cik,ir_rss_url,ir_news_url,ctgov_sponsor,"
          "openfda_manufacturer,openfda_sponsor,orange_book_applicant,purple_book_applicant,lei")
TOY = ["AAA", "BBB", "CCC", "DDD", "EEE", "FFF", "GGG"]


def _universe(tmp_path, tickers, name="companies_seed.csv", noise=""):
    path = tmp_path / name
    rows = [HEADER] + [f"{t},{t} Inc{noise},NYSE,US,USD,,0,1,,,,{t},,,,," for t in tickers]
    path.write_text("\n".join(rows) + "\n")
    return path


def _by_hand(month, tickers, size=3):
    """The published rule worked with hashlib alone."""
    month_seed = hashlib.sha256(month.encode()).hexdigest()[:16]
    keys = {t: hashlib.sha256(f"{month_seed}:{t}".encode()).hexdigest() for t in tickers}
    return month_seed, sorted(tickers, key=keys.get)[:size]


def test_the_seed_and_the_draw_are_the_published_rule():
    month_seed, drawn = _by_hand("2027-03", TOY)
    assert RA.seed("2027-03") == month_seed
    assert RA.draw("2027-03", TOY) == drawn
    # The register's first seed, as `printf 2026-12 | shasum -a 256` prints it.
    assert RA.seed("2026-12") == "d2c83ca06a7f4355"
    assert RA.SIZE == 3 and len(RA.draw("2026-12")) == 3
    for bad in ("2026-13", "2026-1", "December", "", None):
        with pytest.raises(ValueError):
            RA.seed(bad)


def test_the_same_month_draws_the_same_whatever_the_file_order_and_other_columns(tmp_path):
    first = RA.draw("2027-05", RA.universe(_universe(tmp_path, TOY)))
    shuffled = TOY[:]
    random.Random(7).shuffle(shuffled)
    again = RA.universe(_universe(tmp_path, [f" {t.lower()} " for t in shuffled], "other.csv",
                                  noise=" and partners"))
    assert again == sorted(TOY)
    assert RA.draw("2027-05", again) == first
    assert RA.draw("2027-05", TOY) == RA.draw("2027-05", list(reversed(TOY)))
    # Months are drawn independently.
    assert any(RA.draw(f"2027-{m:02d}", TOY) != first for m in range(1, 13))


def test_a_company_joining_or_leaving_moves_the_draw_only_where_it_is_drawn():
    drawn = RA.draw("2027-02", TOY)
    month_seed = RA.seed("2027-02")
    worst = max(RA.key(month_seed, t) for t in drawn)
    left_out = [t for t in TOY if t not in drawn]
    assert RA.draw("2027-02", [t for t in TOY if t != left_out[0]]) == drawn
    joiner = next(f"Z{i}" for i in range(1000) if RA.key(month_seed, f"Z{i}") > worst)
    assert RA.draw("2027-02", TOY + [joiner]) == drawn
    assert RA.draw("2027-02", [t for t in TOY if t != drawn[0]]) != drawn


def test_the_draw_reads_no_value_or_price(tmp_path, monkeypatch):
    # Standard library only: nothing the book values can be imported by the draw.
    tree = ast.parse(Path(RA.__file__).read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
    assert imported <= {"__future__", "argparse", "csv", "datetime", "hashlib", "re", "sys",
                        "pathlib"}, imported
    # Run, it opens the universe file and nothing else, and no database at all.
    opened = []
    real_open = builtins.open

    def watched(file, *args, **kwargs):
        opened.append(Path(file).resolve())
        return real_open(file, *args, **kwargs)

    def no_book(*_args, **_kwargs):
        raise AssertionError("the draw opened a database")

    monkeypatch.setattr(builtins, "open", watched)
    monkeypatch.setattr(sqlite3, "connect", no_book)
    assert len(RA.draw("2027-01")) == 3
    assert opened == [RA.UNIVERSE.resolve()]
    # The tile's read opens the register and the universe file only.
    opened.clear()
    register = tmp_path / "random_audits.csv"
    universe = _universe(tmp_path, TOY)
    RA.record("2027-01", path=register, universe_path=universe)
    opened.clear()
    RA.status(dt.date(2027, 1, 9), path=register, universe_path=universe)
    assert set(opened) <= {register.resolve(), universe.resolve()}


def test_the_committed_register_holds_to_the_rule():
    rows = RA.register()
    assert rows, "the register opens with 2026-12"
    with open(RA.REGISTER, newline="") as handle:
        assert tuple(next(csv.reader(handle))) == RA.COLUMNS
    assert RA.check() == []
    months = {}
    for row in rows:
        months.setdefault(row["month"], []).append(row["ticker"])
        assert row["month"] >= RA.FIRST_MONTH
    assert all(len(t) == RA.SIZE for t in months.values())
    assert RA.FIRST_MONTH in months


def test_a_month_is_drawn_once_and_a_second_draw_is_refused(tmp_path):
    universe = _universe(tmp_path, TOY)
    register = tmp_path / "random_audits.csv"
    when = dt.datetime(2027, 1, 2, 9, 30, tzinfo=dt.timezone.utc)
    got = RA.record("2027-01", path=register, universe_path=universe, now=when)
    assert got["written"] == 3 and got["tickers"] == RA.draw("2027-01", TOY)
    rows = RA.register(register)
    assert [r["status"] for r in rows] == ["open"] * 3
    assert {r["drawn_at"] for r in rows} == {"2027-01-02T09:30:00Z"}
    assert {r["universe"] for r in rows} == {RA.universe_digest(TOY)}
    assert RA.record("2027-01", path=register, universe_path=universe)["written"] == 0
    assert len(RA.register(register)) == 3
    assert RA.check(register, universe) == []
    # A register edited to hold another company is refused and named.
    other = next(t for t in TOY if t not in got["tickers"])
    register.write_text(register.read_text().replace(got["tickers"][0], other, 1))
    with pytest.raises(ValueError):
        RA.record("2027-01", path=register, universe_path=universe)
    assert any("the rule draws" in p["why"] for p in RA.check(register, universe))


def test_the_check_names_a_bad_status_and_a_done_audit_with_no_findings(tmp_path):
    universe = _universe(tmp_path, TOY)
    register = tmp_path / "random_audits.csv"
    RA.record("2027-01", path=register, universe_path=universe)
    a, b, c = RA.draw("2027-01", TOY)
    lines = register.read_text().splitlines()
    lines[1] = lines[1].replace(",open,", ",closed,")
    lines[2] = lines[2].replace(",open,", ",done,")
    lines[3] = lines[3].replace(",open,", ",done,docs/audits/none-such.md")
    register.write_text("\n".join(lines) + "\n")
    why = {p.get("ticker"): p["why"] for p in RA.check(register, universe, repo=tmp_path)}
    assert "not one of" in why[a] and "no findings" in why[b] and "not in the repository" in why[c]
    (tmp_path / "docs" / "audits").mkdir(parents=True)
    (tmp_path / "docs" / "audits" / "none-such.md").write_text("findings\n")
    lines[1] = lines[1].replace(",closed,", ",done,https://github.com/o/r/pull/1")
    lines[2] = lines[2].replace(",done,", ",dropped,left the universe on 2027-01-20")
    register.write_text("\n".join(lines) + "\n")
    assert RA.check(register, universe, repo=tmp_path) == []


def test_a_month_drawn_from_another_universe_is_said_and_not_failed(tmp_path):
    register = tmp_path / "random_audits.csv"
    RA.record("2027-01", path=register, universe_path=_universe(tmp_path, TOY))
    later = _universe(tmp_path, TOY + ["NEW"], "later.csv")
    problems = RA.check(register, later)
    assert [p.get("kind") for p in problems] == ["universe"]
    assert "data/companies_seed.csv as it stood on" in problems[0]["why"]


# --- the tile -------------------------------------------------------------------------------

def _register(tmp_path, universe, months):
    """A register with each month's rule draw, then the statuses given by month."""
    register = tmp_path / "random_audits.csv"
    for month in months:
        RA.record(month, path=register, universe_path=universe)
    return register


def _mark(register, ticker, month, status, findings=""):
    rows = RA.register(register)
    for row in rows:
        if row["ticker"] == ticker and row["month"] == month:
            row["status"], row["findings"] = status, findings
    with open(register, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=RA.COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def test_the_tile_shows_the_months_draw_and_each_audit(tmp_path):
    universe = _universe(tmp_path, TOY)
    register = _register(tmp_path, universe, ["2027-01"])
    drawn = RA.draw("2027-01", TOY)
    tile = B._random_audit_tile(dt.date(2027, 1, 9), register, universe)
    assert (tile["count"], tile["whole"], tile["state"]) == (0, 3, "warn")
    assert [i["ticker"] for i in tile["items"]] == drawn
    assert RA.seed("2027-01") in tile["note"] and "without reference to value or price" in tile["note"]
    _mark(register, drawn[0], "2027-01", "done", "https://github.com/o/r/pull/9")
    tile = B._random_audit_tile(dt.date(2027, 1, 20), register, universe)
    assert (tile["count"], tile["state"]) == (1, "warn")
    assert tile["items"][0]["why"] == "done: https://github.com/o/r/pull/9"
    for t in drawn[1:]:
        _mark(register, t, "2027-01", "done", "https://github.com/o/r/pull/10")
    tile = B._random_audit_tile(dt.date(2027, 1, 31), register, universe)
    assert (tile["count"], tile["whole"], tile["state"]) == (3, 3, "ok")
    # It shows no value, no price and no gap.
    assert all(set(i) == {"ticker", "why"} for i in tile["items"])


def test_the_tile_says_a_month_not_drawn_and_an_earlier_audit_still_open(tmp_path):
    universe = _universe(tmp_path, TOY)
    register = _register(tmp_path, universe, ["2027-01"])
    tile = B._random_audit_tile(dt.date(2027, 2, 3), register, universe)
    assert tile["state"] == "warn" and "python backend/random_audit.py draw" in tile["note"]
    assert [i["ticker"] for i in tile["items"][:3]] == RA.draw("2027-02", TOY)
    assert all(i["why"] == "drawn, not in the register yet" for i in tile["items"][:3])
    assert [i["why"] for i in tile["items"][3:]] == ["2027-01 draw, still open"] * 3
    RA.record("2027-02", path=register, universe_path=universe)
    for t in RA.draw("2027-02", TOY):
        _mark(register, t, "2027-02", "done", "https://github.com/o/r/pull/11")
    tile = B._random_audit_tile(dt.date(2027, 2, 28), register, universe)
    assert tile["count"] == 3 and tile["state"] == "warn"
    assert "3 from earlier months still open" in tile["note"]


def test_the_tile_counts_a_dropped_company_out_and_waits_for_the_first_draw(tmp_path):
    universe = _universe(tmp_path, TOY)
    register = _register(tmp_path, universe, ["2027-01"])
    a, b, c = RA.draw("2027-01", TOY)
    _mark(register, a, "2027-01", "dropped", "acquired, left the universe on 2027-01-12")
    _mark(register, b, "2027-01", "done", "https://github.com/o/r/pull/12")
    _mark(register, c, "2027-01", "done", "https://github.com/o/r/pull/13")
    tile = B._random_audit_tile(dt.date(2027, 1, 30), register, universe)
    assert (tile["count"], tile["whole"], tile["state"]) == (2, 2, "ok")
    before = B._random_audit_tile(dt.date(2026, 11, 30), register, universe)
    assert before["state"] == "ok" and before["note"] == f"the first draw is {RA.FIRST_MONTH}"


def test_the_tile_is_on_the_page(tmp_path):
    path = str(tmp_path / "book.db")
    db.init(path)
    tiles = {t["key"]: t for t in B.build(path, cached=lambda _p: None,
                                          history_dir=tmp_path)["tiles"]}
    assert tiles["random_audit"]["label"] == "this month's random audits done"
    assert tiles["random_audit"]["whole"] == RA.SIZE


def test_a_broken_register_greys_the_tile_and_keeps_the_page(tmp_path):
    register = tmp_path / "random_audits.csv"
    register.write_text("month,seed,universe,ticker,drawn_at,status,findings\n")
    missing = tmp_path / "no_such_universe.csv"
    tile = B._random_audit_tile(dt.date(2027, 1, 9), register, missing)
    assert tile["state"] == "warn" and tile["note"].startswith("could not be read")
