"""Rows a parser derived are derived again when the parser is newer, from the payload the
book keeps, and come out as a fresh fetch of the same bytes would write them (finding FR-6
of the accuracy plan, 2026-12-27).

PR #62 took acquired in-process R&D out of the R&D run-rate on 2026-12-26 and Merck's
value did not move, because the rows it reads are written when EDGAR is fetched and
EDGAR was not asked again until the next morning."""

import dataclasses
import json
import zlib
from pathlib import Path

import pytest

import companyfacts
import db
import rederive
from fetchers import financials_edgar as fe

FIXTURES = Path(__file__).parent / "fixtures"
MRK = (FIXTURES / "companyfacts_mrk_iprd_2026.json").read_bytes()
LLY = (FIXTURES / "companyfacts_lly.json").read_bytes()
READER = rederive.READERS[rederive.COMPANYFACTS]


def _book(tmp_path, name="book.db"):
    path = str(tmp_path / name)
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, cik) VALUES"
                 " (1, 'MRK', 'Merck', '0000310158'), (2, 'LLY', 'Lilly', '0000059478')")
    conn.commit()
    conn.close()
    return path


def _financials(path) -> dict:
    conn = db.get_connection(path)
    try:
        return {(r["company_id"], r["metric"], r["period_end"], r["period_type"]):
                (r["value"], r["unit"], r["fiscal_year"], r["fiscal_period"], r["source"])
                for r in conn.execute("SELECT * FROM financials")}
    finally:
        conn.close()


def _fetch(path, ticker: str, body: bytes, monkeypatch) -> None:
    """One company's fetch as the refresh makes it, EDGAR answering ``body``."""
    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return body
    monkeypatch.setenv("SEC_USER_AGENT", "Test test@example.com")
    monkeypatch.setattr(fe.urllib.request, "urlopen", lambda *a, **k: Answer())
    fetcher = fe.FinancialsEdgarFetcher(ticker, path)
    fetcher.upsert(fetcher.normalise(fetcher.fetch()))


def _older_parser(monkeypatch, drop="ResearchLessExpensedIprd"):
    """The parser as it was before a fix: it writes no year-to-date row of ``drop``."""
    real = companyfacts.financial_rows

    def before(statements):
        return [r for r in real(statements)
                if not (r["metric"] == drop and r["period_type"] == "YTD")]
    monkeypatch.setattr(fe, "financial_rows", before)


def _as_derived_by(monkeypatch, version: str):
    """The registry as an earlier checkout had it."""
    monkeypatch.setitem(rederive.READERS, rederive.COMPANYFACTS,
                        dataclasses.replace(READER, version=version))


# --- the payload is kept with the rows it gave --------------------------------------------

def test_a_fetch_keeps_what_it_parsed_stamped_with_the_reader(tmp_path, monkeypatch):
    path = _book(tmp_path)
    _fetch(path, "MRK", MRK, monkeypatch)
    conn = db.get_connection(path)
    row = conn.execute("SELECT * FROM source_payloads").fetchone()
    assert (row["source"], row["key"]) == ("companyfacts", "MRK")
    assert row["bytes"] == len(MRK) and zlib.decompress(row["body"]) == MRK
    assert row["derived_version"] == READER.version
    assert row["derived_sha"] == rederive.code_sha(READER)
    assert rederive.payload(conn, "companyfacts", "MRK") == MRK
    assert rederive.payload(conn, "companyfacts", "LLY") is None
    assert rederive.standing(conn, READER)["state"] == rederive.CURRENT
    conn.close()
    assert _financials(path)


def test_rows_from_a_stored_payload_do_not_store_it_again(tmp_path, monkeypatch):
    """Deriving again writes the rows and leaves the payload as it arrived."""
    path = _book(tmp_path)
    _fetch(path, "MRK", MRK, monkeypatch)
    conn = db.get_connection(path)
    fetched = conn.execute("SELECT fetched_at, sha256 FROM source_payloads").fetchone()
    conn.close()
    assert READER.derive(path, "MRK", MRK) > 0
    conn = db.get_connection(path)
    assert tuple(conn.execute("SELECT fetched_at, sha256 FROM source_payloads").fetchone()) \
        == tuple(fetched)
    conn.close()


# --- how a reader stands -------------------------------------------------------------------

def test_a_book_from_before_the_payloads_has_nothing_to_derive_from(tmp_path):
    path = _book(tmp_path)
    conn = db.get_connection(path)
    assert rederive.standing(conn, READER)["state"] == rederive.NO_PAYLOADS
    conn.close()
    report = rederive.run(path, apply=True)
    assert report["readers"]["companyfacts"]["derived"] is False


def test_the_standing_is_an_order_and_not_a_difference(tmp_path, monkeypatch):
    """Newer, the same, edited at the same version, and behind: only the first derives
    again by itself. A checkout behind the code that derived the book must not."""
    path = _book(tmp_path)
    _fetch(path, "MRK", MRK, monkeypatch)
    conn = db.get_connection(path)
    state = lambda: rederive.standing(conn, rederive.READERS["companyfacts"])["state"]
    assert state() == rederive.CURRENT
    _as_derived_by(monkeypatch, "2027-01-01")                # this checkout is newer
    assert state() == rederive.NEWER
    _as_derived_by(monkeypatch, "2026-01-01")                # this checkout is behind
    assert state() == rederive.OLDER
    monkeypatch.setitem(rederive.READERS, "companyfacts", READER)
    monkeypatch.setattr(rederive, "code_sha", lambda reader: "edited")
    assert state() == rederive.CHANGED                       # same version, other code
    conn.close()
    assert rederive._due(rederive.NEWER, "newer", False)
    assert not rederive._due(rederive.CHANGED, "newer", False)
    assert rederive._due(rederive.CHANGED, "changed", False)   # inside a refresh
    assert not rederive._due(rederive.OLDER, "changed", False)
    assert not rederive._due(rederive.CURRENT, "changed", False)
    assert rederive._due(rederive.OLDER, "newer", True)        # only when a person says
    assert not rederive._due(rederive.NO_PAYLOADS, "newer", True)


# --- the proof: the same rows a fresh fetch would write -------------------------------------

def test_a_newer_parser_moves_the_rows_a_fresh_fetch_would(tmp_path, monkeypatch):
    """A book fetched by the parser before a fix, then the fix: deriving again from the
    kept payloads leaves the financials table equal to one fetched afresh by the fixed
    parser, row for row."""
    old, fresh = _book(tmp_path, "old.db"), _book(tmp_path, "fresh.db")
    with monkeypatch.context() as before:
        _as_derived_by(before, "2026-12-25")
        _older_parser(before)
        for ticker, body in (("MRK", MRK), ("LLY", LLY)):
            _fetch(old, ticker, body, before)
    for ticker, body in (("MRK", MRK), ("LLY", LLY)):
        _fetch(fresh, ticker, body, monkeypatch)
    stale, wanted = _financials(old), _financials(fresh)
    missing = set(wanted) - set(stale)
    assert missing and all(k[1] == "ResearchLessExpensedIprd" and k[3] == "YTD"
                           for k in missing)

    conn = db.get_connection(old)
    stands = rederive.standing(conn, READER)
    conn.close()
    assert stands["state"] == rederive.NEWER and stands["stale"] == ["LLY", "MRK"]
    assert stands["derived_by"] == ["2026-12-25"]

    # on a copy first: the diff, and the book untouched
    dry = rederive.run(old)
    assert dry["applied"] is False
    got = dry["readers"]["companyfacts"]
    assert got["derived"] and got["new"] == len(missing) and got["changed"] == 0
    assert {(r["company_id"], r["metric"], r["period_end"], r["period_type"])
            for r in got["rows"]} == missing
    assert _financials(old) == stale

    done = rederive.run(old, apply=True)
    assert done["applied"] and done["readers"]["companyfacts"]["new"] == len(missing)
    assert _financials(old) == wanted

    conn = db.get_connection(old)
    assert rederive.standing(conn, READER)["state"] == rederive.CURRENT
    ledger = conn.execute("SELECT reader, from_version, to_version, table_name, change,"
                          " old_value, new_value FROM rederivations").fetchall()
    conn.close()
    assert len(ledger) == len(missing)
    assert {(r["reader"], r["from_version"], r["to_version"], r["table_name"], r["change"])
            for r in ledger} == {("companyfacts", "2026-12-25", READER.version,
                                  "financials", "new")}
    assert all(r["old_value"] is None and json.loads(r["new_value"])["value"] for r in ledger)
    # and once current nothing is derived twice
    again = rederive.run(old, apply=True)["readers"]["companyfacts"]
    assert again["derived"] is False and again["state"] == rederive.CURRENT


def test_a_changed_figure_is_recorded_with_what_it_was(tmp_path, monkeypatch):
    path = _book(tmp_path)
    with monkeypatch.context() as before:
        _as_derived_by(before, "2026-12-25")
        _fetch(path, "MRK", MRK, before)
    conn = db.get_connection(path)
    # the Merck fixture carries the R&D lines only: any figure the parser wrote will do
    row = conn.execute("SELECT id, value FROM financials WHERE value IS NOT NULL"
                       " ORDER BY metric, period_end DESC LIMIT 1").fetchone()
    conn.execute("UPDATE financials SET value = value + 1e9 WHERE id = ?", (row["id"],))
    conn.commit()
    conn.close()
    got = rederive.run(path, apply=True)["readers"]["companyfacts"]
    assert (got["new"], got["changed"]) == (0, 1)
    assert got["rows"][0]["before"]["value"] == row["value"] + 1e9
    assert got["rows"][0]["after"]["value"] == row["value"]


def test_a_checkout_behind_the_book_leaves_its_rows_alone(tmp_path, monkeypatch):
    """This Mac's checkout is sometimes behind the code that derived the book it was
    sent. Derived again there, the rows would go back to the older reading."""
    path = _book(tmp_path)
    _fetch(path, "MRK", MRK, monkeypatch)                    # derived by today's parser
    wanted = _financials(path)
    _as_derived_by(monkeypatch, "2026-12-01")                # an older checkout
    _older_parser(monkeypatch)
    for when in ("newer", "changed"):
        got = rederive.run(path, apply=True, when=when)["readers"]["companyfacts"]
        assert got["derived"] is False and got["state"] == rederive.OLDER
    assert _financials(path) == wanted


def test_an_edit_with_no_change_of_version_waits_for_a_refresh(tmp_path, monkeypatch):
    path = _book(tmp_path)
    _fetch(path, "MRK", MRK, monkeypatch)
    monkeypatch.setattr(rederive, "code_sha", lambda reader: "edited")
    assert rederive.run(path, apply=True)["readers"]["companyfacts"]["derived"] is False
    inside = rederive.run(path, apply=True, when="changed")["readers"]["companyfacts"]
    assert inside["derived"] and (inside["new"], inside["changed"]) == (0, 0)
    conn = db.get_connection(path)
    assert conn.execute("SELECT derived_sha FROM source_payloads").fetchone()[0] == "edited"
    conn.close()


def test_one_payload_that_cannot_be_read_does_not_stop_the_rest(tmp_path, monkeypatch):
    path = _book(tmp_path)
    with monkeypatch.context() as before:
        _as_derived_by(before, "2026-12-25")
        _fetch(path, "MRK", MRK, before)
        _fetch(path, "LLY", LLY, before)
    conn = db.get_connection(path)
    conn.execute("UPDATE source_payloads SET body = ? WHERE key = 'LLY'",
                 (zlib.compress(b"not json"),))
    conn.commit()
    conn.close()
    got = rederive.run(path, apply=True)["readers"]["companyfacts"]
    assert len(got["errors"]) == 1 and got["errors"][0].startswith("LLY")
    conn = db.get_connection(path)
    stands = rederive.standing(conn, READER)
    conn.close()
    assert stands["state"] == rederive.NEWER and stands["stale"] == ["LLY"]


# --- what a run and a person see ------------------------------------------------------------

def test_the_status_and_the_summary_carry_no_rows(tmp_path, monkeypatch):
    path = _book(tmp_path)
    with monkeypatch.context() as before:
        _as_derived_by(before, "2026-12-25")
        _older_parser(before)
        _fetch(path, "MRK", MRK, before)
    status = rederive.status(path)
    assert status == [{"reader": "companyfacts", "what": READER.what,
                       "version": READER.version, "code_sha": rederive.code_sha(READER),
                       "state": "newer", "payloads": 1, "stale": 1,
                       "derived_by": ["2026-12-25"]}]
    short = rederive.summary(rederive.run(path))
    assert "rows" not in short["readers"]["companyfacts"]
    assert short["readers"]["companyfacts"]["new"] > 0 and short["applied"] is False


def test_the_refresh_derives_again_before_it_fetches(tmp_path, monkeypatch):
    """Inside a refresh the step runs first and its summary is in the run's record."""
    import refresh
    source = Path(refresh.__file__).read_text()
    assert source.index("rederive.run(db_path, apply=True, when=\"changed\")") \
        < source.index("for fetcher in _universe_fetchers(db_path):")
    assert '"rederived": rederived' in source


def test_the_command_reports_without_writing(tmp_path, monkeypatch, capsys):
    path = _book(tmp_path)
    with monkeypatch.context() as before:
        _as_derived_by(before, "2026-12-25")
        _older_parser(before)
        _fetch(path, "MRK", MRK, before)
    stale = _financials(path)
    assert rederive.main(["--db", path]) == 0
    out = capsys.readouterr().out
    assert "would be derived again" in out and "new ResearchLessExpensedIprd" in out
    assert "nothing was written" in out
    assert _financials(path) == stale
    assert rederive.main(["--db", path, "--status"]) == 0
    assert "companyfacts: newer" in capsys.readouterr().out
    assert rederive.main(["--db", path, "--apply"]) == 0
    assert "derived again" in capsys.readouterr().out
    assert len(_financials(path)) > len(stale)
