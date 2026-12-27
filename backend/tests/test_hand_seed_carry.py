"""A seed load made on this Mac survives the swap, and never undoes a newer one.

A pull request's seeds reach the published book only at the next refresh, so a live
update loads them onto the Mac's book by hand. The swap carried hand edits and left seed
loads out, so a book published from a checkout taken before the merge, or by a pulse
pass that reseeds nothing, put the new code on the old seeds until the next morning.
"""

import importlib.util
import pathlib

import assumptions
import db
import local_edits as L

_spec = importlib.util.spec_from_file_location(
    "sync_book_under_test", pathlib.Path(__file__).resolve().parents[2] / "deploy" / "sync_book.py")
sync_book = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sync_book)


def _book(path, cogs=0.2, at="2026-12-27 06:30:00"):
    """A book with one seeded row, written by a seed load at ``at``."""
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'GILD', 'Gilead')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (5, 1, 'Symtuza', 1)")
    assumptions.save(conn, 5, [{"key": "cogs_pct", "value": cogs, "source": "seed"},
                               {"key": "sga_pct", "value": 0.3, "source": "seed"}],
                     reason="initial_seed")
    conn.execute("UPDATE assumption_edits SET changed_at = ?", (at,))
    conn.commit()
    return conn


def _write(conn, key, value, reason, at):
    assumptions.save(conn, 5, [{"key": key, "value": value, "source": "seed"}], reason=reason)
    conn.execute("UPDATE assumption_edits SET changed_at = ? WHERE id = (SELECT MAX(id) FROM"
                 " assumption_edits)", (at,))
    conn.commit()


def _row(path, key="cogs_pct"):
    conn = db.get_connection(path)
    try:
        value = conn.execute("SELECT value FROM assumptions WHERE asset_id = 5 AND key = ?",
                             (key,)).fetchone()["value"]
        reason = conn.execute("SELECT reason FROM assumption_edits WHERE asset_id = 5 AND key = ?"
                              " ORDER BY changed_at DESC, id DESC LIMIT 1", (key,)).fetchone()[0]
        return value, reason
    finally:
        conn.close()


def _carry_seeds(local, new):
    conn = db.get_connection(new)
    try:
        return L.seed_loads(conn, local)
    finally:
        conn.close()


def test_a_seed_loaded_here_after_the_run_wrote_the_row_is_carried(tmp_path):
    local, new = str(tmp_path / "here.db"), str(tmp_path / "new.db")
    _book(local, at="2026-12-26 06:30:00").close()
    _book(new, at="2026-12-27 06:30:00").close()
    # The live update loads the merged PR's seed by hand at 10:05.
    conn = db.get_connection(local)
    _write(conn, "cogs_pct", 0.25, "seed_correction", "2026-12-27 10:05:00")
    conn.close()
    (row,) = _carry_seeds(local, new)
    assert (row["ticker"], row["asset"], row["key"], row["value"]) == ("GILD", "Symtuza", "cogs_pct", 0.25)
    assert row["reason"] == "seed_correction"
    got = L.carry(local, new, [], tmp_path / "work")
    assert got["seeds"] == {"written": 1, "same": 0, "missing": 0}
    # Written back as the seed's own correction, so the reconcile still owns the row.
    assert _row(new) == (0.25, "seed_correction")
    # A row the two books agree on is left alone.
    assert _row(new, "sga_pct") == (0.3, "initial_seed")


def test_a_row_the_new_book_wrote_later_is_the_new_books(tmp_path):
    local, new = str(tmp_path / "here.db"), str(tmp_path / "new.db")
    _book(local, at="2026-12-26 06:30:00").close()
    conn = db.get_connection(local)
    _write(conn, "cogs_pct", 0.25, "seed_correction", "2026-12-27 10:05:00")
    conn.close()
    # The run loaded a newer seed file at 11:30, after the Mac's load.
    conn = _book(new, at="2026-12-27 06:30:00")
    _write(conn, "cogs_pct", 0.31, "seed_correction", "2026-12-27 11:30:00")
    conn.close()
    assert _carry_seeds(local, new) == []
    L.carry(local, new, [], tmp_path / "work")
    assert _row(new)[0] == 0.31


def test_a_hand_edit_is_left_to_the_guard_and_a_same_value_to_itself(tmp_path):
    local, new = str(tmp_path / "here.db"), str(tmp_path / "new.db")
    _book(local, at="2026-12-26 06:30:00").close()
    _book(new, cogs=0.25, at="2026-12-27 06:30:00").close()
    conn = db.get_connection(local)
    _write(conn, "cogs_pct", 0.25, "seed_correction", "2026-12-27 10:05:00")   # same value
    _write(conn, "sga_pct", 0.28, "correction", "2026-12-27 10:06:00")         # an analyst's
    conn.close()
    assert _carry_seeds(local, new) == []


def test_the_sync_says_how_many_seed_loads_it_kept(tmp_path):
    said = []
    got = sync_book._carry(tmp_path / "a.db", tmp_path / "b.db", [], said.append,
                           ask=lambda body, log: {"edits": {}, "resolutions": {},
                                                  "seeds": {"written": 2}})
    assert got["seeds"]["written"] == 2
    assert said and said[0].endswith("; 2 seed load(s) made here kept")
