"""Seed rows that never reach the book are named, and a new one is a fault.

Read back on 2026-12-26 (SM-2): ten seed files (236 rows) loaded nothing and seven
corrections were withheld, and the refresh kept only the count it wrote.
"""

import json

import pytest

import assumptions as A
import book_data
import db
import run_health
import seed_check as S

HEADER = "ticker,brand,indication,region,scenario,key,year,value,text_value,unit,source,note\n"


def _book(tmp_path):
    path = str(tmp_path / "seeds.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'ROG', 'Roche')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (1, 1, 'Wilserdly', 1)")
    conn.commit()
    seeds = tmp_path / "assumptions"
    seeds.mkdir()
    (seeds / "rog_wilserdly.csv").write_text(HEADER + "ROG,Wilserdly,,US,base,cogs_pct,,0.19,,,s,n\n")
    (seeds / "rog_gone.csv").write_text(HEADER + "ROG,No Such Brand,,US,base,cogs_pct,,0.2,,,s,n\n")
    return path, conn, seeds


def _registers(tmp_path, orphans=(), withheld=()):
    o = tmp_path / "unloaded.txt"
    o.write_text("# a note\n" + "".join(f"{f}\n" for f in orphans))
    w = tmp_path / "withheld.csv"
    w.write_text("# a note\n" + ",".join(S.WITHHELD_KEY) + ",book,file,why,noted_on\n"
                 + "".join(",".join(row) + ",0.27,0.19,no ledger entry,2026-12-27\n"
                           for row in withheld))
    return o, w


def _withhold(conn):
    """A row the book keeps that the file states differently: written with no ledger
    entry, as rows were before seeds were ledgered."""
    conn.execute("DELETE FROM assumption_edits")
    conn.execute("UPDATE assumptions SET value = 0.27 WHERE key = 'cogs_pct'")
    conn.commit()


WILSERDLY = ("ROG", "Wilserdly", "", "US", "base", "cogs_pct", "")


def test_a_file_that_loads_nothing_and_a_withheld_row_are_named(tmp_path):
    path, conn, seeds = _book(tmp_path)
    A.load_seeds(conn, seeds)
    _withhold(conn)
    loaded = A.load_seeds(conn, seeds)
    o, w = _registers(tmp_path)
    found = S.compare(conn, loaded, o, w, seeds)
    conn.close()
    assert found["orphans"] == ["rog_gone.csv"] and found["new_orphans"] == ["rog_gone.csv"]
    assert found["orphan_rows"] == 1 and found["unjudged"] == 0
    (row,) = found["withheld"]
    assert (row["ticker"], row["asset"], row["key"], row["book"], row["file"]) == (
        "ROG", "Wilserdly", "cogs_pct", 0.27, 0.19)
    assert found["new_withheld"] == [row]
    assert S.summary(found)["new_withheld"] == ["ROG Wilserdly cogs_pct"]


def test_what_the_registers_list_is_known_and_what_they_no_longer_need_is_said(tmp_path):
    path, conn, seeds = _book(tmp_path)
    A.load_seeds(conn, seeds)
    _withhold(conn)
    loaded = A.load_seeds(conn, seeds)
    o, w = _registers(tmp_path, orphans=["rog_gone.csv", "fixed_since.csv"],
                      withheld=[WILSERDLY])
    found = S.compare(conn, loaded, o, w, seeds)
    conn.close()
    assert found["new_orphans"] == [] and found["new_withheld"] == []
    assert found["fixed_orphans"] == ["fixed_since.csv"]
    assert any("now loads: fixed_since.csv" in line for line in S.lines(found))


def test_the_check_loads_a_branch_seeds_on_a_clone_and_fails_on_a_new_one(tmp_path,
                                                                         monkeypatch, capsys):
    path, conn, seeds = _book(tmp_path)
    conn.close()
    monkeypatch.setattr(A, "SEED_DIR", seeds)
    o, w = _registers(tmp_path)
    monkeypatch.setattr(S, "ORPHANS_FILE", o)
    monkeypatch.setattr(S, "WITHHELD_FILE", w)
    monkeypatch.setattr(S, "LIVE_BOOK", tmp_path / "live")
    assert S.main([path]) == 1
    out = capsys.readouterr().out
    assert "new orphan: rog_gone.csv" in out
    o.write_text("rog_gone.csv\n")
    assert S.main([path]) == 0


def test_a_book_with_no_asset_for_the_company_cannot_judge_its_file(tmp_path):
    """An unbuilt book: every file loads nothing, and none of them says a name is wrong."""
    path, conn, seeds = _book(tmp_path)
    (seeds / "lly_new.csv").write_text(HEADER + "LLY,Somebrand,,US,base,cogs_pct,,0.2,,,s,n\n")
    loaded = A.load_seeds(conn, seeds)
    o, w = _registers(tmp_path, orphans=["lly_new.csv"])
    found = S.compare(conn, loaded, o, w, seeds)
    conn.close()
    assert found["orphans"] == ["rog_gone.csv"] and found["unjudged"] == 1
    assert "lly_new.csv" not in found["fixed_orphans"]


def test_the_check_refuses_the_live_book(tmp_path, monkeypatch, capsys):
    live = tmp_path / "live"
    live.mkdir()
    book = live / "er_tool-20261226T072715.db"
    book.write_text("")
    link = tmp_path / "current.db"
    link.symlink_to(book)
    monkeypatch.setattr(S, "LIVE_BOOK", live)
    assert S.main([str(link)]) == 2
    assert "is the live book; clone it first" in capsys.readouterr().out


def test_the_registers_list_what_the_book_left_out_on_27_december():
    # ten on 27 December; six from 28 December, when the seed triage (audit SM-2) settled
    # amgn_be_one, nvs_tour006_20_mg, pfe_pfizer_centre_one and uthr_tyvaso_ipf; five once
    # Sanofi's Aldurazyme became a company line; four once Bristol's pumitamig got its asset
    assert len(S.known_orphans()) == 4
    assert len(S.known_withheld()) == 7
    assert {k[0] for k in S.known_withheld()} == {"JNJ", "ROG"}


# --- run health and the tile ---------------------------------------------------------

SEEDS = {"orphans": ["amgn_be_one.csv"], "orphan_rows": 19,
         "withheld": [{"ticker": "ROG", "asset": "Wilserdly", "indication": "", "region": "US",
                       "scenario": "base", "key": "cogs_pct", "year": "", "book": 0.27,
                       "file": 0.19, "why": "no ledger entry"}],
         "new_orphans": [], "new_withheld": []}


def test_known_seed_gaps_are_in_the_line_and_do_not_make_the_run_abnormal():
    health = run_health.summarise("2026-12-27 06:01:13", [], [], {}, "anthropic", seeds=SEEDS)
    assert health["abnormal"] is False and health["seeds"] == SEEDS
    assert "; seeds left out: 1 file, 1 correction" in health["line"]


def test_a_new_orphan_or_withheld_row_makes_the_run_abnormal():
    seeds = {**SEEDS, "new_orphans": ["bmy_new.csv"], "new_withheld": ["JNJ Ramantamig eligible_pct"]}
    health = run_health.summarise("2026-12-27 06:01:13", [], [], {}, "anthropic", seeds=seeds)
    assert health["abnormal"] is True
    assert health["reasons"] == [
        "1 seed file loads nothing that data/unloaded_seed_files.txt does not list: bmy_new.csv",
        "1 seed correction is withheld that data/withheld_seed_rows.csv does not list:"
        " JNJ Ramantamig eligible_pct"]


def _run_with(tmp_path, seeds):
    path = str(tmp_path / "tile.db")
    db.init(path)
    conn = db.get_connection(path)
    detail = {"scope": "all", "sources": [{"source": "prices"}], "health": {"seeds": seeds}}
    conn.execute("INSERT INTO refresh_runs (started_at, status, detail) VALUES"
                 " ('2026-12-27 06:01:13', 'partial', ?)", (json.dumps(detail),))
    conn.commit()
    return conn


def test_the_tile_lists_what_is_left_out_and_is_amber_only_on_a_new_one(tmp_path):
    conn = _run_with(tmp_path, SEEDS)
    tile = book_data._seeds_tile(conn)
    assert tile["state"] == "ok" and tile["value"] == 2 and len(tile["items"]) == 2
    assert "1 file (19 rows) loads nothing, 1 correction withheld" in tile["note"]
    conn.close()
    (tmp_path / "b").mkdir()
    conn = _run_with(tmp_path / "b", {**SEEDS, "new_orphans": ["amgn_be_one.csv"]})
    tile = book_data._seeds_tile(conn)
    assert tile["state"] == "warn" and "new: amgn_be_one.csv" in tile["note"]
    conn.close()


def test_the_tile_says_so_before_any_refresh_has_checked(tmp_path):
    path = str(tmp_path / "empty.db")
    db.init(path)
    conn = db.get_connection(path)
    assert book_data._seeds_tile(conn)["note"] == "no refresh since seeds were checked"
    conn.close()
