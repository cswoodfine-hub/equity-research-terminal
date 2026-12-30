"""The daily reading of trial sites: which trials it asks for, what it keeps, and that the page
shows the later of the register and the book. The registry's answers are the saved ones in
``fixtures/ctgov_trial_sites.json``; nothing here touches the network."""

import copy
import json
import pathlib

import pytest

import db
import footprint
import footprint_registry as registry
import footprint_trials
import freshness
import refresh
from fetchers import trial_sites_ctgov as reader

SAVED = json.loads((pathlib.Path(__file__).parent / "fixtures" / "ctgov_trial_sites.json")
                   .read_text(encoding="utf-8"))["studies"]
FIRST, EMPTY = "NCT07221253", "NCT07802626"
DAY = "2027-01-05"


class Registry:
    """The registry as it stands: what it holds, and what it has been asked."""

    def __init__(self):
        self.studies = {reader._number(s): copy.deepcopy(s) for s in SAVED}
        self.asked: list = []

    def __call__(self, trials):
        self.asked.append(list(trials))
        return [self.studies[t] for t in trials if t in self.studies]

    def sites(self, nct_id):
        return self.studies[nct_id]["protocolSection"]["contactsLocationsModule"]["locations"]

    def post(self, conn, nct_id, day):
        """A new version of the record, as the run's own trials fetch stores its date."""
        self.studies[nct_id]["protocolSection"]["statusModule"]["lastUpdatePostDateStruct"] = {
            "date": day}
        conn.execute("UPDATE trials SET last_update_posted = ? WHERE nct_id = ?", (day, nct_id))
        conn.commit()


@pytest.fixture
def book(tmp_path):
    """A book with the two saved trials and one that was stopped, and empty registers."""
    path = tmp_path / "book.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, reporting_currency)"
                 " VALUES (1, 'AZN', 'AstraZeneca PLC', 'USD')")
    for nct_id, state in ((FIRST, "Recruiting"), (EMPTY, "Not yet recruiting"),
                          ("NCT00000009", "Terminated")):
        conn.execute("INSERT INTO trials (nct_id, sponsor_company_id, title, phase,"
                     " overall_status, last_update_posted) VALUES (?, 1, 'A trial', 'Phase 3',"
                     " ?, '2026-11-23')", (nct_id, state))
    conn.commit()
    root = tmp_path / "footprint"
    root.mkdir()
    for name in (registry.WRONG, registry.NAMES):
        (root / name).write_bytes((footprint.REGISTERS / name).read_bytes())
    registry._write(root / registry.PLACES, registry.PLACE_FIELDS, [])
    registry._write(root / registry.SITES, registry.SITE_FIELDS, [])
    yield path, conn, root
    conn.close()


def _run(book, ask, day=DAY, **kw):
    fetcher = reader.TrialSitesFetcher(book[0], book[2], ask=ask, today=day)
    for key, value in kw.items():
        setattr(fetcher, key, value)
    return fetcher.run()


def _rows(conn, nct_id=FIRST):
    return [dict(r) for r in conn.execute("SELECT * FROM trial_site_reads WHERE nct_id = ?"
                                          " ORDER BY read", (nct_id,))]


def _kinds(conn):
    return [json.loads(r[0])["fetch_kind"] for r in conn.execute(
        "SELECT payload FROM snapshots WHERE source = 'trial_sites' ORDER BY id")]


# --- what is asked for ----------------------------------------------------------------------------

def test_a_trial_never_read_is_asked_for_and_a_stopped_one_is_not(book):
    ask = Registry()
    result = _run(book, ask)
    assert ask.asked == [[FIRST, EMPTY]] and result.rows_fetched == 2 and not result.errors
    row, none = _rows(book[1])[0], _rows(book[1], EMPTY)[0]
    assert (row["read"], row["updated"]) == (DAY, "2026-11-23")
    assert (row["sites"], row["open"], row["waiting"]) == (11, 8, 3)
    assert (none["sites"], none["open"], none["at"]) == (0, None, "")   # no list, so none unknown
    assert all(r[0] >= registry.FIRST_OWN for r in book[1].execute(
        "SELECT place_id FROM trial_site_places"))


def test_nothing_is_asked_when_no_record_has_changed_even_when_forced(book):
    ask = Registry()
    _run(book, ask)
    again = _run(book, ask, "2027-01-06", force=True)
    assert len(ask.asked) == 1 and again.skipped_ttl and not again.errors
    assert _kinds(book[1]) == ["live", "cache"]


def test_a_trial_already_in_the_register_is_asked_for_only_once_it_is_posted_again(book):
    ask = Registry()
    sites = [row for s in SAVED for row in registry.sites_of(s, "2026-12-28")]
    registry.load(sites, book[2])
    assert _run(book, ask).skipped_ttl
    ask.post(book[1], FIRST, "2027-01-04")
    _run(book, ask)
    assert ask.asked == [[FIRST]]


def test_many_trials_are_asked_for_fifty_at_a_time(book):
    book[1].executemany(
        "INSERT INTO trials (nct_id, sponsor_company_id, title, overall_status)"
        " VALUES (?, 1, 'A trial', 'Recruiting')", [(f"NCT1{n:07d}",) for n in range(120)])
    book[1].commit()
    ask = Registry()
    result = _run(book, ask)
    assert [len(a) for a in ask.asked] == [50, 50, 22]
    assert result.rows_fetched == 2 and not result.errors
    assert any("returned nothing for NCT10000000" in n for n in result.notes)


# --- what is kept ---------------------------------------------------------------------------------

def test_the_same_sites_under_a_later_date_keep_their_row(book):
    ask = Registry()
    _run(book, ask)
    ask.post(book[1], FIRST, "2027-02-01")
    _run(book, ask, "2027-02-02")
    assert [(r["read"], r["updated"]) for r in _rows(book[1])] == [(DAY, "2027-02-01")]
    assert _run(book, ask, "2027-02-03").skipped_ttl               # and it is not asked for again


def test_a_change_in_the_sites_is_a_second_row(book):
    ask = Registry()
    _run(book, ask)
    ask.sites(FIRST).pop(1)                                        # Detroit, waiting to open
    ask.post(book[1], FIRST, "2027-02-01")
    _run(book, ask, "2027-02-02")
    assert [(r["read"], r["sites"], r["waiting"]) for r in _rows(book[1])] == [
        (DAY, 11, 3), ("2027-02-02", 10, 2)]


def test_a_town_the_registry_has_moved_is_no_change_and_a_new_one_is_named(book):
    ask = Registry()
    registry.load([r for s in SAVED for r in registry.sites_of(s, "2026-12-28")], book[2])
    pisa = next(s for s in ask.sites(FIRST) if s["city"] == "Pisa")
    pisa["geoPoint"] = {"lat": 41.90, "lon": 15.10}                # 400 km away, as Gurgaon went
    ask.post(book[1], FIRST, "2027-01-04")
    assert "0 new or with other sites, 0 new towns" in _run(book, ask).notes[0]
    assert [r["read"] for r in _rows(book[1])] == ["2026-12-28"]
    ask.sites(FIRST).append({**pisa, "city": "Lucca", "geoPoint": {"lat": 43.84, "lon": 10.50}})
    ask.post(book[1], FIRST, "2027-01-06")
    assert _run(book, ask, "2027-01-07").notes == [
        "trial_sites: 1 trials read, 1 new or with other sites, 1 new towns (Lucca (IT))"]


def test_a_register_row_that_stands_is_copied_with_the_later_date(book):
    ask = Registry()
    registry.load([r for s in SAVED for r in registry.sites_of(s, "2026-12-28")], book[2])
    ask.post(book[1], FIRST, "2027-01-04")
    _run(book, ask)
    assert [(r["read"], r["updated"]) for r in _rows(book[1])] == [("2026-12-28", "2027-01-04")]
    assert not book[1].execute("SELECT 1 FROM trial_site_places").fetchone()


def test_a_country_with_no_code_leaves_its_trial_as_it_was_and_says_so(book):
    ask = Registry()
    ask.sites(FIRST)[0].update(status="RECRUITING", country="Atlantis")
    result = _run(book, ask)
    assert _rows(book[1]) == [] and len(_rows(book[1], EMPTY)) == 1
    assert any(f"no code for Atlantis, so {FIRST} kept" in n for n in result.notes)


# --- when the registry does not answer ------------------------------------------------------------

def test_a_registry_that_does_not_answer_is_an_error_and_writes_nothing(book):
    def refuse(trials):
        raise RuntimeError("HTTP Error 503")
    result = _run(book, refuse)
    assert result.errors and "503" in result.errors[0] and _kinds(book[1]) == ["error"]
    assert _rows(book[1]) == []


def test_what_was_read_before_a_failure_is_kept(book, monkeypatch):
    monkeypatch.setattr(reader, "AT_ONCE", 1)
    ask = Registry()

    def fails_second(trials):
        if ask.asked:
            raise RuntimeError("HTTP Error 503")
        return ask(trials)
    result = _run(book, fails_second)
    assert result.rows_fetched == 1 and "1 trials not read" in result.errors[0]
    assert len(_rows(book[1])) == 1


def test_an_answer_with_none_of_many_trials_is_an_error(book):
    book[1].executemany(
        "INSERT INTO trials (nct_id, sponsor_company_id, title, overall_status)"
        " VALUES (?, 1, 'A trial', 'Recruiting')", [(f"NCT1{n:07d}",) for n in range(6)])
    book[1].commit()
    assert "none of the 8 trials" in _run(book, lambda trials: []).errors[0]


def test_one_record_taken_down_is_not_a_fault(book):
    ask = Registry()
    del ask.studies[EMPTY]
    _run(book, ask)
    result = _run(book, ask, "2027-01-06")
    assert ask.asked[-1] == [EMPTY] and result.skipped_ttl and not result.errors


# --- its place in the run -------------------------------------------------------------------------

def test_it_runs_late_in_a_whole_refresh_and_never_moves_a_verdict_on_the_run(book):
    assert [type(f) for f in refresh._footprint_fetchers(book[0])] == [reader.TrialSitesFetcher]
    assert not any(isinstance(f, reader.TrialSitesFetcher)
                   for f in refresh._universe_fetchers(book[0]))
    assert freshness.tiers()["trial_sites"]["tier"] == "B"


# --- what the page shows --------------------------------------------------------------------------

class Reading:
    """As much of ``footprint.Reading`` as the trials need."""
    past, assets, names = False, {}, {"AZN": "AstraZeneca"}

    def __init__(self, conn, day, past=False):
        self.conn, self.today, self.past = conn, footprint.day(day), past

    def proof(self, rows):
        return {}


def _page(book, day, past=False):
    out = footprint_trials.for_page(Reading(book[1], day, past), "AZN", [], book[2])
    return out, {r["id"]: r for r in out["rows"]}


def test_the_page_shows_the_later_reading_and_an_earlier_day_the_earlier(book):
    ask = Registry()
    registry.load([r for s in SAVED for r in registry.sites_of(s, "2026-12-28")], book[2])
    ask.sites(FIRST).append({"status": "RECRUITING", "city": "Ny-Ålesund", "country": "Norway",
                             "geoPoint": {"lat": 78.92, "lon": 11.93}})
    ask.post(book[1], FIRST, "2027-01-04")
    _run(book, ask)
    page, rows = _page(book, "2027-01-05")
    assert rows[FIRST]["sites"] == 12 and rows[FIRST]["mix"]["NO"] == 1
    assert ["Ny-Ålesund", "NO", 78.92, 11.93] in page["places"]
    assert page["read"] == DAY and page["unread"] == 0
    before, rows = _page(book, "2027-01-04", past=True)
    assert rows[FIRST]["sites"] == 11 and before["read"] == "2026-12-28"


def test_a_town_the_registers_take_in_later_is_one_town(book):
    ask = Registry()
    _run(book, ask)                                                # the book's own towns
    book[1].execute("INSERT INTO trials (nct_id, sponsor_company_id, title, phase, overall_status)"
                    " VALUES ('NCT00000005', 1, 'Another', 'Phase 3', 'Recruiting')")
    site = next(s for s in registry.sites_of(ask.studies[FIRST], DAY) if s["city"] == "Pisa")
    registry.load([{**site, "nct_id": "NCT00000005"}], book[2])    # Pisa, the registers' number
    page, rows = _page(book, DAY)
    assert [p[0] for p in page["places"]].count("Pisa") == 1 and set(rows) == {
        FIRST, EMPTY, "NCT00000005"}
    # A number the book has given is never given again.
    given = {r[0] for r in book[1].execute("SELECT place_id FROM trial_site_places")}
    assert registry.next_own(book[1]) == max(given) + 1


def test_a_trial_posted_again_and_not_yet_read_is_counted_as_such(book):
    ask = Registry()
    _run(book, ask)
    ask.post(book[1], FIRST, "2027-02-01")
    assert _page(book, "2027-02-02")[0]["unread"] == 1


def test_a_book_from_before_the_tables_reads_the_registers_alone(book):
    registry.load([r for s in SAVED for r in registry.sites_of(s, "2026-12-28")], book[2])
    book[1].execute("DROP TABLE trial_site_reads")
    book[1].execute("DROP TABLE trial_site_places")
    page, rows = _page(book, DAY)
    assert rows[FIRST]["sites"] == 11 and page["unread"] == 0
