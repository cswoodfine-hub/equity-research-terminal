"""What the Footprint records have not caught up with, and what happened at the plants.

An invented company, plant, medicine and filing each: the reading of new filings, what is due to
be read again, the lines the page and Book and data draw from it, and the plants' own lines in the
terminal's change feed.
"""

import csv
import datetime as dt

import pytest
from fastapi.testclient import TestClient

import book_data
import db
import footprint
import footprint_upkeep as upkeep
import whatchanged

TODAY = dt.date(2026, 12, 29)
READ = "2026-10-15"
AAA, BBB, CCC = (1, "AAA", "Aaa Pharma"), (2, "BBB", "Bbb Bio"), (3, "CCC", "Ccc Labs")
OLD = "We make Alphamab at our manufacturing facility in Dublin, Ireland, which we own and run."
NEW = ("The FDA inspected our manufacturing facility in Dublin, Ireland in September 2026 and "
       "classified the inspection as official action indicated.")
CAUTION = "Changes to a manufacturing site or a process may need approval before a batch can ship."
LOAN = "The amendment of the facility in September 2026 lowered the interest rate on our term loan."
PLAIN = "Revenue rose on higher demand for Alphamab in every region, and we expect that to go on."


@pytest.fixture
def conn(tmp_path):
    path = tmp_path / "book.db"
    db.init(path)
    out = db.get_connection(path)
    out.executemany("INSERT INTO companies (id, ticker, name) VALUES (?, ?, ?)", [AAA, BBB, CCC])
    out.executemany("INSERT INTO assets (id, owner_company_id, brand_name) VALUES (?, ?, ?)",
                    [(1, 1, "Alphamab"), (2, 2, "Betamab"), (3, 2, "Deltamab"), (4, 2, "Gammamab")])
    out.commit()
    yield out
    out.close()


def _filed(conn, company, form, filed, *sentences, section="mdna"):
    accession = f"{company}-{form}-{filed}"
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession, title, url)"
                 " VALUES (?, ?, ?, ?, ?, ?)",
                 (company, form, filed, accession, form, f"https://www.sec.gov/{accession}"))
    conn.execute("INSERT INTO filing_sections (company_id, accession, form_type, filed_date,"
                 " section, char_count, text) VALUES (?, ?, ?, ?, ?, 0, ?)",
                 (company, accession, form, filed, section, " ".join(sentences)))
    conn.commit()


def _registers(root, **tables):
    """A folder of registers holding these rows, each backed by one source where it needs one."""
    root.mkdir()
    backed = {"sites": "site", "roles": "role", "links": "link", "events": "event",
              "projects": "project"}
    tables.setdefault("sources", [{"source_id": "filing", "kind": "filing", "dated": "2026-11-05",
                                   "retrieved": "2026-11-06", "url": "https://www.sec.gov/one"}])
    tables["evidence"] = [{"subject": f"{kind}:{row[footprint.KEYS[table]]}", "basis": "reported",
                           "source_id": "filing"}
                          for table, kind in backed.items() for row in tables.get(table, [])]
    for table, rows in tables.items():
        with open(footprint.REGISTERS / f"{table}.csv", newline="", encoding="utf-8") as handle:
            head = next(csv.reader(handle))
        with open(root / f"{table}.csv", "w", newline="", encoding="utf-8") as handle:
            out = csv.DictWriter(handle, head, restval="")
            out.writeheader()
            out.writerows(rows)
    return root


def _read(*tickers, on=READ):
    return [{"ticker": t, "researched_on": on, "note": "Annual report"} for t in tickers]


# --- which sentences are about a plant -------------------------------------------------------

@pytest.mark.parametrize("sentence, says", [
    (NEW, True), (OLD, True), (CAUTION, True), (PLAIN, False), (LOAN, False),
    ("In October 2026 the Board approved a plan that includes a workforce reduction of 20%.", True),
    ("Our contract manufacturer received a warning letter from the FDA on 3 March 2026.", True),
    ("The injection site reactions were mild at every manufacturing facility we studied.", False),
    ("For plant tours write to the press office at our Dublin facility: press@aaa.example.", False),
    ("Depreciation of property, plant and equipment at our Dublin campus rose in the quarter.",
     False),
    # A table's row, run into the words beside it.
    ("Sale of manufacturing facility $ 120 ( 4 ) 116 % 2026 2025 $ 98 ( 2 ) 96 % in Cork.", False),
])
def test_which_sentences_speak_of_a_plant(sentence, says):
    assert upkeep.speaks(sentence) is says


# --- what has come in since a company was read ------------------------------------------------

def test_only_what_no_filing_of_the_year_before_said_is_new(conn, tmp_path):
    root = _registers(tmp_path / "r", coverage=_read("AAA"))
    _filed(conn, 1, "10-Q", "2026-08-05", OLD, PLAIN)
    _filed(conn, 1, "10-Q", "2026-11-05", CAUTION, OLD.replace("own and run", "own"), PLAIN, NEW)
    got = upkeep.for_company(conn, "AAA", root=root, today=TODAY)
    assert got["read"] == READ
    # The old sentence, a word shorter, is not news. The one that names a place comes first.
    assert [i["text"] for i in got["items"]] == [NEW, CAUTION]
    assert got["items"][0] == {"kind": "filing", "date": "2026-11-05", "title": "10-Q", "text": NEW,
                               "url": "https://www.sec.gov/1-10-Q-2026-11-05"}
    # Read on the day of the filing, it is still to be read; read the day after, it is not.
    for day, n in (("2026-11-05", 2), ("2026-11-06", 0)):
        assert len(upkeep.for_company(conn, "AAA", after=day, root=root, today=TODAY)["items"]) == n


def test_the_patents_section_and_another_companys_filing_are_left_alone(conn, tmp_path):
    root = _registers(tmp_path / "r", coverage=_read("AAA", "BBB"))
    _filed(conn, 1, "8-K", "2026-11-05", NEW, section="patents")
    _filed(conn, 2, "8-K", "2026-11-06", NEW, section="exhibit")
    assert upkeep.for_company(conn, "AAA", root=root, today=TODAY)["items"] == []
    assert len(upkeep.for_company(conn, "BBB", root=root, today=TODAY)["items"]) == 1


def test_headlines_that_speak_of_a_site_are_read_too(conn, tmp_path):
    root = _registers(tmp_path / "r", coverage=_read("AAA"))
    for n, (source, title, at) in enumerate([
            ("press_ir", "Aaa Pharma breaks ground on a new plant in Ohio", "2026-11-02T08:00:00"),
            ("press_ir", "Aaa Pharma to present data on Alphamab at a new site", "2026-11-03"),
            ("press_ir", "Aaa Pharma opens a plant in Cork", "2026-10-01"),
            ("fda_press", "FDA inspects more plants abroad", "2026-11-04")]):
        conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                     " VALUES (1, ?, ?, ?, ?)", (source, title, f"https://aaa.example/{n}", at))
    got = upkeep.for_company(conn, "AAA", root=root, today=TODAY)["items"]
    assert [(i["kind"], i["date"], i["text"]) for i in got] == [
        ("news", "2026-11-02", "Aaa Pharma breaks ground on a new plant in Ohio")]


def _project(key, due, status="construction", ticker="AAA", **more):
    return {"project_id": key, "ticker": ticker, "site_id": "mill", "name": key, "status": status,
            "due": due, "due_text": f"Due {due}", **more}


SITE = {"site_id": "mill", "name": "The Mill, Dublin", "operator": "Aaa Pharma", "city": "Dublin",
        "country": "IE", "lat": "53.3", "lon": "-6.2", "kind": "manufacturing", "fei": "123",
        "status": "operating"}


def test_what_the_records_expected_by_now_is_asked_after_once(conn, tmp_path):
    root = _registers(
        tmp_path / "r", coverage=_read("AAA", "BBB"), sites=[SITE],
        projects=[_project("Came due", "2026-11"), _project("Late already when read", "2026-09"),
                  _project("Still to come", "2027-01"), _project("Open", "2026-11", "operating"),
                  _project("Another company's", "2026-11", ticker="BBB")],
        events=[{"event_id": "e1", "site_id": "mill", "ticker": "AAA", "kind": "decision",
                 "date": "2026-12-01", "title": "FDA decision due on Alphamab"}])
    got = upkeep.for_company(conn, "AAA", root=root, today=TODAY)["items"]
    assert [(i["title"], i["text"]) for i in got] == [
        ("Decision", "FDA decision due on Alphamab. The day has passed and no outcome is on file."),
        ("Site", "Came due. Due 2026-11. The records still say under construction.")]


def test_a_company_never_read_is_not_said_to_be_current(conn, tmp_path):
    root = _registers(tmp_path / "r", coverage=_read("AAA"))
    assert upkeep.for_company(conn, "BBB", root=root, today=TODAY) is None
    assert upkeep.for_company(conn, "NONE", root=root, today=TODAY) is None


# --- what is due to be read again --------------------------------------------------------------

def test_what_is_due_and_the_tile_that_says_so(conn, tmp_path):
    lists = [{"check_id": "labels", "name": "US labels", "every_days": "92", "done": "2026-12-01",
              "how": "DailyMed"},
             {"check_id": "news", "name": "Plant news", "every_days": "31", "done": "2026-11-27",
              "how": "Newsrooms"}]
    root = _registers(tmp_path / "r", coverage=_read("AAA", "BBB", on="2026-12-01"), upkeep=lists)
    _filed(conn, 1, "10-Q", "2026-11-05", PLAIN)
    _filed(conn, 2, "20-F", "2026-12-02", PLAIN)
    got = upkeep.standing(conn, root=root, today=TODAY)
    assert (got["companies"], got["registers"]) == (3, 2)
    assert {d["ticker"]: d["why"] for d in got["due"]} == {
        "BBB": "read 2026-12-01; 20-F of 2026-12-02 is newer than its records",
        "CCC": "its sites have never been read"}
    assert [(r["source"], r["why"]) for r in got["lists"]] == [
        ("Plant news", "read 2026-11-27, wanted every 31 days")]
    tile = book_data._sites_tile(conn, root=root, today=TODAY)
    assert (tile["count"], tile["whole"], tile["state"]) == (1, 3, "warn")
    assert tile["note"].startswith("1 of 2 outside registers are due to be read again")
    # Read long enough ago, a company is due though nothing has come in.
    late = upkeep.standing(conn, root=root, today=TODAY + dt.timedelta(days=200))
    assert {d["ticker"] for d in late["due"]} == {"AAA", "BBB", "CCC"}


def test_the_tile_says_when_the_records_cannot_be_read(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(upkeep, "standing", lambda *a, **k: 1 / 0)
    tile = book_data._sites_tile(conn)
    assert tile["count"] is None and "could not be read: ZeroDivisionError" in tile["note"]


def test_every_outside_register_says_how_it_is_read():
    rows = footprint.load()["upkeep"]
    assert len(rows) >= 10
    for row in rows:
        assert int(row["every_days"]) > 0 and footprint.day(row["done"]) <= dt.date.today()
        assert row["name"] and row["how"]


# --- on the company's page ---------------------------------------------------------------------

def test_the_page_lists_what_is_newer_by_document(conn, tmp_path, monkeypatch):
    root = _registers(tmp_path / "r", coverage=_read("AAA", "BBB"))
    _filed(conn, 1, "10-Q", "2026-11-05", CAUTION, NEW)
    _filed(conn, 1, "8-K", "2026-11-20", "We opened a new manufacturing plant in Cork.",
           "Aaa Pharma sold its Leiden campus to a Dutch property fund.",
           "The Board approved cutting 140 jobs across Belgium.",
           "Our supply agreement covers one facility near Osaka until 2031.")
    terms = ("Lonza will build a suite at its Visp facility for us, with construction of the plant "
             "due to end in 2028 and " + "a long list of terms " * 12)
    _filed(conn, 1, "8-K", "2026-11-21", terms)
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                 " VALUES (1, 'press_ir', 'Aaa Pharma breaks ground in Ohio',"
                 " 'https://aaa.example', '2026-11-30')")
    got = footprint._newer(conn, "AAA", root)
    assert (got["since"], got["count"], got["more"]) == (READ, 8, 0)
    assert [(r["date"], r["title"], len(r["said"])) for r in got["rows"]] == [
        ("2026-11-30", "Aaa Pharma breaks ground in Ohio", 0), ("2026-11-21", "8-K filing", 1),
        ("2026-11-20", "8-K filing", 4), ("2026-11-05", "10-Q filing", 2)]
    long = got["rows"][1]["said"][0]
    assert len(long) <= footprint.NEWER_LONG and long.endswith("\u2026")
    assert terms.startswith(long[:-1] + " ")                    # cut between two words
    assert got["rows"][3]["said"] == [NEW, CAUTION]
    monkeypatch.setattr(footprint, "NEWER_SHOWN", 3)
    got = footprint._newer(conn, "AAA", root)
    assert (got["count"], got["more"], [len(r["said"]) for r in got["rows"]]) == (8, 5, [0, 1, 1])
    assert footprint._newer(conn, "BBB", root) is None          # nothing has come in
    assert footprint._newer(conn, "CCC", root) is None          # never read


def test_a_past_day_has_nothing_newer_than_itself(conn, monkeypatch):
    monkeypatch.setattr(footprint, "_newer", lambda *a: {"since": READ})
    assert footprint.for_company(conn, "AAA")["newer"] == {"since": READ}
    assert footprint.for_company(conn, "AAA", as_of="2026-11-30")["newer"] is None


# --- in the terminal's change feed -------------------------------------------------------------

def _plants(root):
    """The Mill: run by AAA, where BBB has a medicine filled and CCC has batches tested."""
    def role(ticker, kind):
        return {"role_id": f"{ticker}.mill", "ticker": ticker, "site_id": "mill", "role": kind}

    def link(asset, product, step, stage="commercial", ticker="BBB", sole=""):
        return {"link_id": f"mill.{product}.{step}", "ticker": ticker, "asset_id": asset,
                "product": product, "site_id": "mill", "step": step, "stage": stage, "sole": sole}

    def event(key, kind, date, title, ticker=""):
        return {"event_id": key, "site_id": "mill", "ticker": ticker, "kind": kind, "date": date,
                "title": title, "agency": "FDA"}
    return _registers(
        root, sites=[SITE],
        roles=[role("AAA", "owned"), role("BBB", "contract"), role("CCC", "contract")],
        links=[link("2", "Betamab", "fill"), link("3", "Deltamab", "fill"),
               link("4", "Gammamab", "fill"), link("", "Labmab", "test", ticker="CCC")],
        events=[event("w", "warning_letter", "2026-11-20", "FDA warning letter to The Mill"),
                event("r", "rejection", "2026-10-02", "FDA rejected Betamab", "BBB"),
                event("c", "change", "2026-12", "Third line opened", "AAA"),
                event("d", "decision", "2026-12-01", "FDA decision due", "BBB"),
                event("old", "change", "2025-01-02", "Second line opened", "AAA")],
        projects=[_project("Fourth line", "2028", announced="2026-11-01", amount="500000000",
                           currency="USD"),
                  _project("Shared line", "2028", "announced", announced="2026-11-02",
                           amount="900000000", currency="USD", shared_with="Fourth line")],
        inspections=[{"inspection_id": "1", "fei": "123", "ended": "2026-09-30", "result": "OAI",
                      "area": "Drug Quality Assurance", "source_id": "fda-inspections"}],
        sources=[{"source_id": "filing", "kind": "filing", "dated": "2026-11-05",
                  "retrieved": "2026-11-06", "url": "https://www.sec.gov/one"},
                 {"source_id": "fda-inspections", "kind": "regulator", "standing": "living",
                  "retrieved": "2026-12-28", "url": "https://datadashboard.fda.gov"}])


@pytest.fixture
def feed(conn, tmp_path, monkeypatch):
    class Day(dt.date):
        @classmethod
        def today(cls):
            return cls(TODAY.year, TODAY.month, TODAY.day)
    monkeypatch.setattr(footprint.dt, "date", Day)
    root = _plants(tmp_path / "plants")
    return lambda **kw: footprint.for_feed(conn, root=root, **kw)


def test_trouble_at_a_plant_reaches_everyone_who_uses_it(feed):
    got = {(r["ticker"], r["change_type"]): r for r in feed(days=120)}
    letter = {t: got[t, "site_warning_letter"] for t in ("AAA", "BBB", "CCC")}
    assert {t: (r["significance"], r["reason"]) for t, r in letter.items()} == {
        "AAA": ("high", "its own plant"),
        "BBB": ("high", "plant behind Betamab, Deltamab and 1 more"),
        "CCC": ("medium", "a plant it uses")}
    assert letter["BBB"]["headline"] == "BBB FDA warning letter to The Mill"
    assert letter["BBB"]["url"] == "https://www.sec.gov/one"
    look = got["AAA", "site_inspection"]
    assert look["headline"] == "AAA FDA inspection of The Mill, Dublin: official action indicated"
    assert (look["date"], look["url"]) == ("2026-09-30", "https://datadashboard.fda.gov")


def test_a_rejection_a_change_or_a_plan_is_the_named_companys_alone(feed):
    rows = feed(days=120)
    own = {k: [(r["ticker"], r["significance"], r["headline"], r["reason"]) for r in rows
               if r["change_type"] == f"site_{k}"] for k in ("rejection", "change", "project")}
    assert own["rejection"] == [
        ("BBB", "high", "BBB FDA rejected Betamab", "over The Mill, Dublin")]
    assert own["change"] == [("AAA", "medium", "AAA Third line opened", "Dublin, Ireland")]
    # An amount told for several sites together is not said of one of them.
    assert own["project"] == [
        ("AAA", "medium", "AAA Shared line announced", "Dublin, Ireland"),
        ("AAA", "medium", "AAA Fourth line announced, $500m",
         "Dublin, Ireland; under construction")]


def test_one_company_reads_its_own_lines(feed):
    assert {r["ticker"] for r in feed(ticker="bbb")} == {"BBB"}
    assert len(feed(ticker="BBB")) == 3 and feed(ticker="ZZZ") == []


def test_what_is_known_to_its_month_is_as_old_as_the_month(feed):
    rows = whatchanged.ranked(feed(ticker="AAA"))
    assert [r["date"] for r in rows if r["significance"] == "medium"] == [
        "2026-12", "2026-11-02", "2026-11-01"]


def test_the_feeds_route_carries_the_plants_and_outlives_a_fault_in_them(monkeypatch, capsys):
    import main
    line = {"kind": "site", "date": "2026-12-01", "significance": "high", "headline": "letter"}
    said = {"kind": "change", "date": "2026-12-20", "significance": "medium", "headline": "slip"}
    asked = []
    monkeypatch.setattr(main.whatchanged_module, "build_feed", lambda **kw: [dict(said)])
    monkeypatch.setattr(main.footprint_module, "for_feed", lambda *a: asked.append(a) or [line])
    client = TestClient(main.app)
    got = client.get("/changes?days=30&ticker=AAA").json()
    assert [r["headline"] for r in got] == ["letter", "slip"]
    assert asked == [(None, footprint.FEED_DAYS, "AAA")]
    monkeypatch.setattr(main.footprint_module, "for_feed", lambda *a: 1 / 0)
    assert client.get("/changes").json() == [said]
    assert "site changes left out of the feed: ZeroDivisionError" in capsys.readouterr().out


def test_nothing_a_value_is_made_from_reads_the_plants(conn, monkeypatch):
    monkeypatch.setattr(footprint, "for_feed", lambda *a, **k: pytest.fail("read the plants"))
    path = conn.execute("PRAGMA database_list").fetchone()[2]
    assert whatchanged.build_feed(path) == []
