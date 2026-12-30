"""A study the FDA has stopped says so on the calendar, whatever the registry goes on saying."""

from __future__ import annotations

import datetime as dt

import clinical_holds as H
import db
import readout_dates

HEAD = "ticker,asset,nct_id,placed_on,lifted_on,quote,source_url\n"


def _file(tmp_path, *lines):
    path = tmp_path / "holds.csv"
    path.write_text("# a comment\n" + HEAD + "\n".join(lines) + "\n")
    return path


def test_a_hold_runs_from_the_day_it_is_placed_to_the_day_it_is_lifted(tmp_path):
    path = _file(tmp_path, "AAA,X-1,NCT00000001,2026-08-01,2026-10-01,q,https://sec.gov/1",
                 "BBB,Y-1,NCT00000002,2026-12-22,,q,https://sec.gov/2")
    def on(day):
        return set(H.in_force(dt.date.fromisoformat(day), path))
    assert on("2026-07-31") == set()
    assert on("2026-09-30") == {"NCT00000001"}
    assert on("2026-10-01") == set()
    assert on("2026-12-30") == {"NCT00000002"}
    assert H.words(H.rows(path)[1]) == "On FDA clinical hold since 22 Dec 2026"


def test_every_row_of_the_register_is_dated_quoted_and_sourced():
    held = H.rows()
    assert held
    for r in held:
        placed = dt.date.fromisoformat(r["placed_on"])
        assert not r["lifted_on"] or dt.date.fromisoformat(r["lifted_on"]) > placed
        assert len(r["quote"]) > 40 and r["source_url"].startswith("https://")
        assert r["nct_id"].startswith("NCT") and len(r["nct_id"]) == 11
    assert len({(r["nct_id"], r["placed_on"]) for r in held}) == len(held)


def test_a_held_readouts_date_says_it_was_set_before_the_hold(tmp_path, monkeypatch):
    monkeypatch.setattr(H, "CSV_PATH", _file(
        tmp_path, "AAA,X-1,NCT00000001,2026-08-01,,q,https://sec.gov/1"))
    path = str(tmp_path / "book.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'A')")
    for nct in ("NCT00000001", "NCT00000002"):
        conn.execute("INSERT INTO catalysts (company_id, catalyst_type, title, description,"
                     " expected_date, status) VALUES (1, 'data readout', 't', ?, '2028-04-30',"
                     " 'pending')", (nct,))
    when = readout_dates.for_company(conn, 1)["by_nct"]
    assert when["NCT00000001"]["label"].startswith("On FDA clinical hold since 1 Aug 2026. Dated before")
    assert when["NCT00000001"]["hold"]["source_url"] == "https://sec.gov/1"
    assert "hold" not in when["NCT00000002"]
