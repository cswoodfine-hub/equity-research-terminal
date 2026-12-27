"""The book's own calls, kept and then read against what the price did.

What is tested here is the wrapper's behaviour rather than a valuation: that the first
call made under a price date stands and a rerun is kept beside it, that a refusal is kept
with its reason, that the record holds the figure the page shows, that the forward return
is measured against the universe rather than raw, and above all that a thin history says
so instead of reporting a mean over four observations.
"""

import datetime as dt
import shutil

import pytest

import db
import fair_value
import fingerprint
import no_programme_left as NP
import valuation_history as vh
from test_forecast import _sotp_db
from test_no_programme_left import _register, _shell

MIGRATION = "202612271430_first_call_stands.sql"
SATURDAY = dt.datetime(2026, 9, 12, 6, 20, 13, tzinfo=dt.timezone.utc)
SUNDAY = dt.datetime(2026, 9, 13, 6, 18, 42, tzinfo=dt.timezone.utc)
MONDAY = dt.datetime(2026, 9, 14, 6, 21, 21, tzinfo=dt.timezone.utc)


def _book(tmp_path, closes):
    """A two-company book with a daily price series. ``closes`` is {ticker: [closes]}."""
    path = str(tmp_path / "v.db")
    db.init(path)
    conn = db.get_connection(path)
    start = dt.date(2026, 1, 1)
    for i, (ticker, series) in enumerate(closes.items(), start=1):
        conn.execute("INSERT INTO companies (id, ticker, name) VALUES (?, ?, ?)",
                     (i, ticker, ticker))
        for day, close in enumerate(series):
            conn.execute(
                "INSERT INTO prices (company_id, as_of, close, interval)"
                " VALUES (?, ?, ?, '1d')",
                (i, (start + dt.timedelta(days=day)).isoformat(), close))
    conn.commit()
    return path, conn


def _call(conn, company_id, as_of, upside, refused=None, first_call=1):
    """A call as the record holds it; ``first_call=None`` is a row from before the rule."""
    conn.execute(
        "INSERT INTO valuation_snapshots (company_id, as_of, captured_at, close,"
        " equity_per_share, upside, refused, first_call) VALUES (?, ?,"
        " '2026-01-01 00:00:00', 100.0, ?, ?, ?, ?)",
        (company_id, as_of, None if upside is None else 100 * (1 + upside), upside,
         refused, first_call))
    conn.commit()


def _rows(path, table="valuation_snapshots"):
    conn = db.get_connection(path)
    try:
        return [dict(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY id")]
    finally:
        conn.close()


def _write(path, sql, args=()):
    conn = db.get_connection(path)
    try:
        conn.execute(sql, args)
        conn.commit()
    finally:
        conn.close()


def test_a_thin_history_says_so_rather_than_reporting_a_mean(tmp_path):
    """The first year of calls cannot answer the question, and a mean over four of them
    reads like evidence when it is a coincidence."""
    path, conn = _book(tmp_path, {"AAA": [100.0] * 300, "BBB": [100.0] * 300})
    _call(conn, 1, "2026-01-02", 0.5)
    _call(conn, 2, "2026-01-02", -0.5)
    out = vh.build(path)
    assert out["calls"] == 2
    assert out["reason"] and "under the" in out["reason"]
    for row in out["rows"]:
        for window in row["windows"].values():
            assert window["thin"] is True
    conn.close()


def test_with_no_calls_it_says_the_book_has_not_started_keeping_them(tmp_path):
    path, _ = _book(tmp_path, {"AAA": [100.0] * 30})
    out = vh.build(path)
    assert out["calls"] == 0
    assert "starts keeping them" in out["reason"]


def test_the_forward_return_is_measured_against_the_universe_not_raw(tmp_path):
    """A sector that rises together is not the book being right. AAA and BBB both double;
    the abnormal return of either against the other is nil."""
    rising = [100.0 * (1.02 ** d) for d in range(300)]
    path, conn = _book(tmp_path, {"AAA": rising, "BBB": list(rising)})
    series = vh._series(db.get_connection(path))
    own = vh.forward_return(series, 1, "2026-01-02", 21)
    market = vh.universe_forward(series, "2026-01-02", 21, exclude=1)
    assert own > 0.4                                  # the raw move is large
    assert abs(own - market) < 1e-9                   # and the abnormal move is nil
    conn.close()


# --- the first call stands (swarm finding SM-3, migration ``first_call_stands``) ---------------------------

def test_a_later_run_under_the_same_price_date_leaves_the_first_call_as_it_was(tmp_path):
    """Friday's close is valued on Saturday, Sunday and Monday morning. The first call is
    the record; each later run is kept beside it and replaces nothing. Until 2026-12-27
    each replaced the row, its code fingerprint with it."""
    path = _sotp_db(tmp_path)                       # one close on file: 2026-09-10
    assert vh.record(path, now=SATURDAY) == {
        "written": 1, "revised": 0, "refused": 0, "skipped": 0}
    (first,) = _rows(path)
    assert first["as_of"] == "2026-09-10" and first["first_call"] == 1
    assert first["captured_at"] == "2026-09-12 06:20:13"
    # The book moves before the next run: the same close, other inputs, another value.
    _write(path, "UPDATE assumptions SET value = 1100.0"
                 " WHERE asset_id = 1 AND key = 'base_revenue'")
    assert vh.record(path, now=SUNDAY) == {
        "written": 0, "revised": 1, "refused": 0, "skipped": 0}
    assert vh.record(path, now=MONDAY) == {
        "written": 0, "revised": 1, "refused": 0, "skipped": 0}
    assert _rows(path) == [first]                   # to the last column
    sunday, monday = _rows(path, vh.REVISIONS)
    assert (sunday["as_of"], monday["as_of"]) == ("2026-09-10", "2026-09-10")
    assert sunday["captured_at"] == "2026-09-13 06:18:42"
    assert monday["captured_at"] == "2026-09-14 06:21:21"
    assert sunday["equity_per_share"] == monday["equity_per_share"] != first["equity_per_share"]
    # Each row says what made it: the call its own inputs, a revision its own.
    assert sunday["inputs_fingerprint"] != first["inputs_fingerprint"]
    assert sunday["code_fingerprint"] == first["code_fingerprint"] == fingerprint.code()


def test_a_new_close_is_a_new_first_call(tmp_path):
    path = _sotp_db(tmp_path)
    vh.record(path, now=SATURDAY)
    _write(path, "INSERT INTO prices (company_id, interval, as_of, close)"
                 " VALUES (1, '1d', '2026-09-14', 21.0)")
    later = dt.datetime(2026, 9, 15, 6, 20, tzinfo=dt.timezone.utc)
    assert vh.record(path, now=later)["written"] == 1
    assert [(r["as_of"], r["first_call"], r["close"]) for r in _rows(path)] == [
        ("2026-09-10", 1, 20.0), ("2026-09-14", 1, 21.0)]
    assert _rows(path, vh.REVISIONS) == []


def test_a_row_from_before_the_rule_is_left_alone_and_unmarked(tmp_path):
    """Nothing is backfilled: which run wrote an older row cannot be read from it. A run
    under its price date is a revision like any other, and the row keeps no mark."""
    path = _sotp_db(tmp_path)
    _write(path, "INSERT INTO valuation_snapshots (company_id, as_of, captured_at, close,"
                 " equity_per_share, upside) VALUES (1, '2026-09-10',"
                 " '2026-09-11 07:18:46', 20.0, 31.0, 0.55)")
    assert vh.record(path, now=SATURDAY)["revised"] == 1
    (old,) = _rows(path)
    assert (old["equity_per_share"], old["captured_at"], old["first_call"]) == (
        31.0, "2026-09-11 07:18:46", None)


def test_a_revision_has_every_column_of_a_call(tmp_path):
    """A figure added to the call and not to the revision would be dropped from every
    rerun without a word (``_insert`` writes the columns a table has)."""
    path = tmp_path / "v.db"
    db.init(path)
    conn = db.get_connection(path)
    try:
        call, revision = vh._columns(conn, vh.TABLE), vh._columns(conn, vh.REVISIONS)
    finally:
        conn.close()
    assert call - revision == {"first_call"} and revision <= call


def test_a_book_from_before_the_migration_takes_it_once_and_keeps_every_row(
        tmp_path, monkeypatch):
    older = tmp_path / "migrations"
    older.mkdir()
    for sql in db.MIGRATIONS_DIR.glob("*.sql"):
        if sql.name < MIGRATION:          # applied in name order: every file before it
            shutil.copy(sql, older / sql.name)
    path = tmp_path / "old.db"
    with monkeypatch.context() as m:
        m.setattr(db, "MIGRATIONS_DIR", older)
        db.init(path)
    _write(path, "INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'A Inc')")
    _write(path, "INSERT INTO valuation_snapshots (company_id, as_of, captured_at, close,"
                 " equity_per_share, upside) VALUES (1, '2026-12-24',"
                 " '2026-12-26 07:18:46', 9.0, 10.0, 0.11)")
    db.init(path)
    db.init(path)                       # a second start applies nothing
    conn = db.get_connection(path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE filename = ?",
                            (MIGRATION,)).fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM valuation_snapshot_revisions"
                            ).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM call_refusals").fetchone()[0] == 0
    finally:
        conn.close()
    (row,) = _rows(path)
    assert (row["equity_per_share"], row["upside"], row["first_call"]) == (10.0, 0.11, None)


# --- the record holds what the page shows (findings SM-1 and OUT-7) -----------------------

def test_a_company_with_nothing_modelled_is_a_refusal_and_not_its_net_cash(
        tmp_path, monkeypatch):
    """The sum of the parts of a company with no modelled asset is its net cash, $2.00 a
    share here against a $1.00 close. The page refuses it, since net cash alone would call
    a pipeline nobody has modelled worthless, and until 2026-12-27 the record kept it as a
    call: "upside" of 100%, Adaptimmune's 309%."""
    path = _shell(tmp_path)
    monkeypatch.setattr(NP, "DATA", _register(tmp_path))          # not on the register
    assert vh.record(path, now=SATURDAY) == {
        "written": 1, "revised": 0, "refused": 1, "skipped": 0}
    (row,) = _rows(path)
    assert row["equity_per_share"] is None and row["upside"] is None
    assert row["close"] == 1.0 and row["first_call"] == 1
    assert row["refused"].startswith(
        "no value against a price: enterprise value is not on file")
    page = fair_value.company(path, "SHEL", rating_only=True)
    assert page["ok"] is False and page["reason"] in row["refused"]
    out = vh.build(path)
    assert (out["calls"], out["refusals"]) == (0, 1)


def test_a_company_on_the_no_programme_register_is_recorded_at_the_figure_it_shows(
        tmp_path, monkeypatch):
    """Caribou and Sangamo: the page shows the register's liquidation figure, the record
    kept the net cash (0.29 against 0.88, 0.10 against 0.28)."""
    path = _shell(tmp_path)
    monkeypatch.setattr(NP, "DATA", _register(
        tmp_path,
        'SHEL,chapter 11,2026-01-02,0009,"q",liquidation,2026-03-31,90,40,5,15,s,n'))
    assert vh.record(path, now=SATURDAY)["refused"] == 0
    (row,) = _rows(path)
    page = fair_value.company(path, "SHEL", rating_only=True)
    assert row["equity_per_share"] == page["equity_per_share"] == pytest.approx(0.8)
    assert row["upside"] == pytest.approx(0.8 / 1.0 - 1.0) and row["refused"] is None
    # Named with no value: the register's reason is the record's.
    monkeypatch.setattr(NP, "DATA", _register(
        tmp_path,
        'SHEL,shell,2026-01-02,0009,"q",none,2025-12-31,26,31,,,s,liabilities exceed cash'))
    assert vh.record(path, now=SUNDAY) == {
        "written": 0, "revised": 1, "refused": 1, "skipped": 0}
    (revision,) = _rows(path, vh.REVISIONS)
    assert revision["equity_per_share"] is None
    assert "no value is stated: liabilities exceed cash" in revision["refused"]


def test_the_record_and_the_page_read_one_figure(tmp_path):
    """A modelled company: the sum of the parts, to the last digit, and its own upside."""
    import forecast_view as V
    path = _sotp_db(tmp_path)
    vh.record(path, now=SATURDAY)
    (row,) = _rows(path)
    sotp = V.company_verdict(path, "TST")["sotp"]
    page = fair_value.company(path, "TST", rating_only=True)
    assert row["equity_per_share"] == page["equity_per_share"] == sotp["equity_per_share"]
    assert row["upside"] == sotp["upside_today"]


def test_on_the_book_the_headline_is_the_page_s_figure_for_the_companies_it_differed_on():
    """The nine with nothing modelled on 2026-12-26 (seven refused, two on the register's
    liquidation figure) and three the sum of the parts values: whichever of them the book
    on this machine holds, the record's figure is the page's, and a refusal is one."""
    import breakpoints
    if not db.DB_PATH.exists():
        pytest.skip(f"no built database at {db.DB_PATH}")
    conn = db.get_connection()
    try:
        held = {r[0] for r in conn.execute("SELECT ticker FROM companies")}
    except Exception:                                              # noqa: BLE001
        held = set()
    finally:
        conn.close()
    names = [t for t in ("ADAPY", "ATRA", "CAPR", "EDIT", "IPSC", "SANA", "VYGR", "CRBU",
                         "SGMOQ", "PRAX", "KYTX", "VKTX") if t in held]
    if not names:
        pytest.skip("the database on this machine holds none of these companies")
    for ticker in names:
        shown = fair_value.headline(breakpoints.Book(None, ticker))
        page = fair_value.company(None, ticker, rating_only=True)
        assert shown["value"] == page.get("equity_per_share"), ticker
        if shown["value"] is None:
            assert shown["reason"] and shown["reason"] == page["reason"], ticker


# --- what is scored --------------------------------------------------------------------

def test_only_first_calls_are_scored_and_the_earlier_rows_are_counted(tmp_path):
    """A row written before the rule may hold a later run's figure, so it is kept, counted
    and left out of the measurement."""
    path, conn = _book(tmp_path, {"AAA": [100.0] * 300, "BBB": [100.0] * 300})
    _call(conn, 1, "2026-01-02", 0.5, first_call=None)
    _call(conn, 2, "2026-01-02", -0.5, first_call=None)
    _call(conn, 1, "2026-01-05", None, refused="x", first_call=None)
    out = vh.build(path)
    assert (out["calls"], out["refusals"], out["days"], out["rows"]) == (0, 0, 0, [])
    assert out["before_the_rule"]["n_rows"] == 3
    assert (out["before_the_rule"]["first"], out["before_the_rule"]["last"]) == (
        "2026-01-02", "2026-01-05")
    assert "no first call is on file yet" in out["reason"]
    assert "kept and not scored" in out["reason"]
    _call(conn, 1, "2026-01-06", 0.5)
    out = vh.build(path)
    assert (out["calls"], out["first"], out["last"]) == (1, "2026-01-06", "2026-01-06")
    assert out["before_the_rule"]["n_rows"] == 3 and out["revisions"] == 0
    conn.close()


def test_a_refusal_is_kept_with_its_reason_and_left_out_of_the_measurement(tmp_path):
    """A refusal is a call as much as a number is, and a book that remembered only its
    answers would flatter itself. It is counted and not measured."""
    path, conn = _book(tmp_path, {"AAA": [100.0] * 300})
    _call(conn, 1, "2026-01-02", None, refused="marketed products: none of what the "
                                               "company reports selling is modelled")
    out = vh.build(path)
    assert out["calls"] == 0 and out["refusals"] == 1
    stored = conn.execute("SELECT refused FROM valuation_snapshots").fetchone()["refused"]
    assert "none of what the company reports selling is modelled" in stored
    conn.close()


def test_the_buckets_cut_on_the_call_and_not_on_deciles():
    assert vh._bucket(0.45) == "cheap by 30% or more"
    assert vh._bucket(0.05) == "cheap"
    assert vh._bucket(-0.05) == "dear"
    assert vh._bucket(-0.62) == "dear by 30% or more"
