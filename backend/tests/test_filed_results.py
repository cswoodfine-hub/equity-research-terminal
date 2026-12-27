"""A result the company's own 10-Q or 10-K states is a lead while its readout stands
pending (filed_results.py, 2026-12-26).

What can go wrong: a result told only in a filing's MD&A sitting pending for months
(AbbVie's AFFIRM and CERVINO, both in its 10-Qs, neither read); a statement of timing or
a plan read as a result; a study a sentence points back to ("The study did not meet ...")
going unnamed; a result told in the first quarter's 10-Q alone (Bristol's) going unread
because only the newest 10-Q was; a lead that a resolution, a hand entry or a person's
reading has answered coming back; and the same sentence in three 10-Qs listed three
times.
"""

import datetime as dt

import pytest

import book_data as B
import catalyst_outcomes as C
import db
import filed_results as F
import results_check as R

CTGOV = "https://clinicaltrials.gov/study/"
TEN_K = "https://www.sec.gov/Archives/edgar/data/1/k2025.htm"
Q1 = "https://www.sec.gov/Archives/edgar/data/1/q1.htm"
Q2 = "https://www.sec.gov/Archives/edgar/data/1/q2.htm"
Q3 = "https://www.sec.gov/Archives/edgar/data/1/q3.htm"

# Registry numbers no real study has, so the repository's registers never answer them.
AFFIRM, CERVINO, VERONA, ALPHA3, SPARE = ("NCT09000001", "NCT09000002", "NCT09000003",
                                          "NCT09000004", "NCT09000005")


def _book(tmp_path):
    path = str(tmp_path / "f.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'ACME', 'Acme Inc.')")
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (2, 'OTHR', 'Other Inc.')")
    for aid, owner, brand, generic in ((10, 1, "Skyrizi", "risankizumab"),
                                       (11, 1, None, "etentamig"),
                                       (12, 1, "Venclexta", "venetoclax"),
                                       (13, 1, None, "cemacabtagene"),
                                       (14, 2, None, "otherumab")):
        conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name)"
                     " VALUES (?, ?, ?, ?)", (aid, owner, brand, generic))
    for nct, acr, asset, sponsor, phase in ((AFFIRM, "AFFIRM", 10, 1, "Phase 3"),
                                            (CERVINO, "CERVINO", 11, 1, "Phase 3"),
                                            (VERONA, "Verona", 12, 1, "Phase 3"),
                                            (ALPHA3, "ALPHA3", 13, 1, "Phase 2"),
                                            (SPARE, "SPARE", 14, 2, "Phase 3")):
        conn.execute("INSERT INTO trials (nct_id, acronym, asset_id, sponsor_company_id,"
                     " phase, title) VALUES (?, ?, ?, ?, ?, 'T')",
                     (nct, acr, asset, sponsor, phase))
    for cid, company, nct, asset, title in ((289, 1, AFFIRM, 10, "Phase 3, Skyrizi"),
                                            (595, 1, CERVINO, 11, "Phase 3, etentamig"),
                                            (285, 1, VERONA, 12, "Phase 3, Venclexta"),
                                            (589, 1, ALPHA3, 13, "Phase 2, cema-cel"),
                                            (700, 2, SPARE, 14, "Phase 3, otherumab")):
        conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                     " expected_date, title, description, source_url, status) VALUES"
                     " (?, ?, ?, 'data readout', '2027-12', ?, ?, ?, 'pending')",
                     (cid, company, asset, title, nct, CTGOV + nct))
    conn.commit()
    return path, conn


def _filing(conn, accession, form, day, url, text, company=1):
    conn.execute("INSERT INTO filings (company_id, form_type, filed_date, accession, url)"
                 " VALUES (?, ?, ?, ?, ?)", (company, form, day, accession, url))
    conn.execute("INSERT INTO filing_sections (company_id, accession, form_type, filed_date,"
                 " section, text) VALUES (?, ?, ?, ?, 'mdna', ?)",
                 (company, accession, form, day, text))
    conn.commit()


CERVINO_10Q = """Significant Programs and Developments
Oncology
Etentamig
\u2022 In September 2026, Acme announced positive topline results from the Phase 3 CERVINO \
trial evaluating etentamig versus standard available therapies in R/R multiple myeloma (MM). \
The trial demonstrated significant improvements in PFS.
\u2022 In October 2026, Acme announced the submission of a Biologics License Application."""


def _leads(conn, **kw):
    kw.setdefault("hand", {})
    kw.setdefault("settled", [])
    return F.leads(conn, **kw)


def test_a_result_a_10q_states_is_named_while_its_readout_stands_pending(tmp_path):
    _path, conn = _book(tmp_path)
    _filing(conn, "k", "10-K", "2026-02-20", TEN_K, "Nothing about results.")
    _filing(conn, "q3", "10-Q", "2026-11-03", Q3, CERVINO_10Q)
    [lead] = _leads(conn)
    assert (lead["ticker"], lead["name"], lead["catalyst_id"]) == ("ACME", "CERVINO", 595)
    assert lead["url"] == Q3 and lead["form"] == "10-Q" and lead["filed"] == "2026-11-03"
    assert lead["reading"] == "positive" and lead["part"] is None
    assert lead["quote"].startswith("In September 2026, Acme announced positive topline")
    assert lead["why"].startswith("positive per the 10-Q of 2026-11-03; readout still pending: "
                                  "In September 2026")
    # It closes nothing.
    assert conn.execute("SELECT status FROM catalysts WHERE id = 595").fetchone()[0] == "pending"


def test_timing_plans_and_initiations_are_not_results(tmp_path):
    _path, conn = _book(tmp_path)
    _filing(conn, "q3", "10-Q", "2026-11-03", Q3, "\n".join((
        "We expect topline results from the Phase 3 AFFIRM trial in the second half of 2027.",
        "In June 2026, we initiated the Phase 3 CERVINO trial.",
        "In May 2026, we announced plans to present data from VERONA at ASCO.",
        "If ALPHA3 does not meet its primary endpoint, we may not obtain approval.",
        "Topline data from the AFFIRM study are anticipated in early 2029.",
        "In July 2026, we announced that we had completed enrollment in CERVINO.")))
    assert _leads(conn) == []
    assert F.states_result("The study met its primary endpoint.")
    assert F.states_result("The trial did not meet the primary endpoint of overall survival.")
    assert F.states_result("Presented results from the Phase 3 X trial at ASCO.")
    assert not F.states_result("We plan to report topline results in 2027.")
    assert not F.states_result("In May 2026, we announced plans to present data at ASCO.")


def test_a_sentence_that_points_back_names_the_study_before_it(tmp_path):
    _path, conn = _book(tmp_path)
    _filing(conn, "k", "10-K", "2026-02-20", TEN_K,
            "\u2022 In June 2025, Acme completed the global Phase 3 VERONA trial of Venclexta. "
            "The study did not meet its primary endpoint of overall survival.\n"
            "\u2022 In January 2026, Acme announced topline results from the Phase 3 AFFIRM "
            "trial. The study did not demonstrate a statistically significant improvement in "
            "overall survival.")
    got = {lead["name"]: lead for lead in _leads(conn)}
    assert got["Verona"]["reading"] == "negative"
    assert got["Verona"]["quote"].startswith("In June 2025, Acme completed")
    assert got["Verona"]["quote"].endswith("did not meet its primary endpoint of overall "
                                           "survival.")
    # The sentence that names AFFIRM says only that results came; the next one says what.
    assert got["AFFIRM"]["reading"] == "negative"


def test_the_newest_10k_and_every_10q_after_it_are_read(tmp_path):
    """Bristol's first-quarter 10-Q alone carried its February result: the newest 10-Q
    alone would have missed it. A 10-Q before the newest 10-K is the 10-K's year."""
    _path, conn = _book(tmp_path)
    _filing(conn, "k24", "10-K", "2025-02-14", "https://x.test/k2024.htm",
            "In 2024, Acme announced positive topline results from the Phase 3 VERONA trial.")
    _filing(conn, "q24", "10-Q", "2025-11-01", "https://x.test/q2025.htm",
            "In October 2025, Acme announced positive topline results from the Phase 3 ALPHA3 "
            "trial.")
    _filing(conn, "k", "10-K", "2026-02-20", TEN_K, "Nothing about results.")
    _filing(conn, "q1", "10-Q", "2026-05-08", Q1,
            "February 2026 Announced positive topline Phase II results from the registrational "
            f"study {AFFIRM}, evaluating Skyrizi versus placebo.")
    _filing(conn, "q3", "10-Q", "2026-11-03", Q3, CERVINO_10Q)
    assert [d["url"] for d in F.documents(conn, 1)] == [Q3, Q1, TEN_K]
    got = {lead["name"]: lead["url"] for lead in _leads(conn)}
    assert got == {"CERVINO": Q3, "AFFIRM": Q1}


def test_one_lead_a_readout_from_the_newest_filing_that_says_it(tmp_path):
    _path, conn = _book(tmp_path)
    sentence = ("\u2022 In February 2026, Acme announced positive topline results from the "
                "Phase 3 AFFIRM trial evaluating Skyrizi.")
    _filing(conn, "k", "10-K", "2026-02-20", TEN_K, "Nothing about results.")
    for acc, day, url in (("q1", "2026-05-08", Q1), ("q2", "2026-08-03", Q2),
                          ("q3", "2026-11-03", Q3)):
        _filing(conn, acc, "10-Q", day, url, sentence)
    [lead] = _leads(conn)
    assert lead["url"] == Q3 and lead["catalyst_id"] == 289


def test_a_study_on_the_record_is_not_named(tmp_path):
    _path, conn = _book(tmp_path)
    _filing(conn, "q3", "10-Q", "2026-11-03", Q3, CERVINO_10Q)
    assert [lead["name"] for lead in _leads(conn, hand={CERVINO: ("2026-09-03", "met")})] == []
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                 " resolved_at, source, evidence) VALUES (595, 'met', '2026-09-03',"
                 " '2026-12-26', 'hand', 'e1')")
    conn.commit()
    assert _leads(conn) == []
    # A person overturned it: the resolution no longer stands, and the lead is back.
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                 " resolved_at, source, evidence) VALUES (595, ?, '2026-09-03',"
                 " '2026-12-26', 'hand', 'e2')", (C.REOPENED,))
    conn.commit()
    assert [lead["name"] for lead in _leads(conn)] == ["CERVINO"]


def test_a_persons_reading_of_the_filing_answers_the_lead_and_no_other_does(tmp_path):
    _path, conn = _book(tmp_path)
    _filing(conn, "k", "10-K", "2026-02-20", TEN_K, "Nothing about results.")
    futility = ("On April 13, 2026, we announced results from the planned interim futility "
                "analysis of the first 24 randomized patients to the two ongoing arms in "
                "ALPHA3.")
    _filing(conn, "q2", "10-Q", "2026-08-12", Q2, futility)
    _filing(conn, "q3", "10-Q", "2026-11-06", Q3, futility)
    [lead] = _leads(conn)
    assert lead["part"] == "interim" and lead["url"] == Q3
    assert "for part of the study ('interim')" in lead["why"]

    def row(**kw):
        return {"ticker": "ACME", "release_url": "", "study": ALPHA3, "settles": "no_result",
                "event_date": "", "quote": "", "source_url": "", "note": "", **kw}
    # The newest 10-Q as the release: answered, and the older 10-Q repeats the sentence
    # but is not its release, so the sentence is the quote that answers both.
    assert [x["url"] for x in _leads(conn, settled=[row(release_url=Q3)])] == [Q2]
    assert _leads(conn, settled=[row(release_url=Q3, quote=futility)]) == []
    # A reading of another release says nothing of this filing, whatever it settled.
    other = [row(release_url="https://x.test/release", quote="ALPHA3 is enrolling."),
             row(release_url="https://x.test/r2", settles="told_before",
                 quote="Another sentence.")]
    assert [x["name"] for x in _leads(conn, settled=other)] == ["ALPHA3"]
    # A row for the filing as a whole, with no study, answers each lead it carries, and
    # no other filing's.
    assert [x["url"] for x in _leads(conn, settled=[row(study="", release_url=Q3)])] == [Q2]


def test_only_the_companys_own_studies_and_pending_readouts(tmp_path):
    _path, conn = _book(tmp_path)
    _filing(conn, "q3", "10-Q", "2026-11-03", Q3,
            "In March 2026, Other Inc. announced positive topline results from the Phase 3 "
            "SPARE trial of otherumab.")
    _filing(conn, "o3", "10-Q", "2026-11-04", "https://x.test/o3.htm",
            "In March 2026, we announced positive topline results from the Phase 3 SPARE "
            "trial.", company=2)
    assert [(x["ticker"], x["name"]) for x in _leads(conn)] == [("OTHR", "SPARE")]
    conn.execute("UPDATE catalysts SET status = 'unknown' WHERE id = 700")
    conn.commit()
    assert _leads(conn) == []


def test_a_line_broken_inside_a_sentence_and_a_non_breaking_hyphen_are_read(tmp_path):
    _path, conn = _book(tmp_path)
    conn.execute("UPDATE trials SET acronym = 'CERVINO-1' WHERE nct_id = ?", (CERVINO,))
    conn.commit()
    _filing(conn, "q3", "10-Q", "2026-11-03", Q3,
            "In September 2026, we announced positive topline\n"
            "results from the Phase 3 CERVINO\u20111 trial of etentamig.")
    [lead] = _leads(conn)
    assert lead["name"] == "CERVINO-1"
    assert lead["quote"] == ("In September 2026, we announced positive topline results from "
                             "the Phase 3 CERVINO-1 trial of etentamig.")


def test_a_readout_entered_by_hand_shows_its_own_title(tmp_path):
    """Dyne's curated readout is ACHIEVE's expansion cohort, and its 10-Q's one-year
    data were of the dose-escalation participants: the lead says which readout it is."""
    _path, conn = _book(tmp_path)
    conn.execute("UPDATE catalysts SET description = ?, source_url = 'https://x.test/pr',"
                 " title = 'Cema-cel ALPHA3 randomized portion EFS analysis' WHERE id = 589",
                 (f"Acme guides ALPHA3 ({ALPHA3}) EFS to mid-2028.",))
    conn.commit()
    _filing(conn, "q3", "10-Q", "2026-11-03", Q3,
            "In September 2026, we announced additional one-year clinical data from the "
            "ALPHA3 trial.")
    [lead] = _leads(conn)
    assert lead["name"] == "Cema-cel ALPHA3 randomized portion EFS analysis"
    assert lead["catalyst_id"] == 589


def test_it_is_a_tile_with_the_results_check_and_writes_nothing(tmp_path):
    path, conn = _book(tmp_path)
    _filing(conn, "q3", "10-Q", "2026-11-03", Q3, CERVINO_10Q)
    changes = conn.total_changes
    check = R.build(conn, dt.date(2026, 12, 26))
    assert conn.total_changes == changes
    assert [x["name"] for x in check["filed"]["items"]] == ["CERVINO"]
    assert check["filed"]["error"] is None
    conn.close()
    tiles = {t["key"]: t for t in B.build(path, cached=lambda p: None,
                                          history_dir=tmp_path)["tiles"]}
    tile = tiles["filed"]
    assert (tile["count"], tile["state"]) == (1, "warn")
    assert tile["items"][0]["ticker"] == "ACME"
    assert "closes nothing" in tile["note"]


def test_a_fault_in_it_leaves_the_other_lists_standing(tmp_path, monkeypatch):
    _path, conn = _book(tmp_path)

    def broken(conn, **kw):
        raise RuntimeError("no filings table")
    monkeypatch.setattr(F, "leads", broken)
    check = R.build(conn, dt.date(2026, 12, 26))
    assert check["filed"] == {"items": [], "error": "no filings table"}
    assert "unapplied" in check and "quiet" in check


# --- on the built book ----------------------------------------------------------------

@pytest.fixture(scope="module")
def book():
    import sqlite3
    if not db.DB_PATH.exists():
        pytest.skip(f"no built database at {db.DB_PATH}")
    conn = db.get_connection()
    try:
        built = conn.execute("SELECT COUNT(*) FROM companies").fetchone()[0]
    except sqlite3.OperationalError:
        built = 0
    if not built:
        conn.close()
        pytest.skip(f"the database at {db.DB_PATH} has not been built")
    yield conn
    conn.close()


def test_on_the_book_each_lead_is_a_pending_readout_its_filing_states(book):
    import re
    import time
    changes = book.total_changes
    started = time.perf_counter()
    leads = F.leads(book)
    took = time.perf_counter() - started
    assert book.total_changes == changes, "the check wrote to the book"
    assert took < 20, f"the check took {took:.1f}s"
    hand = R._hand_results()

    def norm(text):
        return re.sub(r"\s+", " ", re.sub(r"[\u2022\u25cf\u25e6\u25aa\u25a0]\s*", "",
                                          F.clean(text))).strip()
    for lead in leads:
        status = book.execute("SELECT COALESCE(status, 'pending') FROM catalysts"
                              " WHERE id = ?", (lead["catalyst_id"],)).fetchone()[0]
        assert status == "pending", lead
        assert not R._closed_by(book, lead["nct_id"]) and lead["nct_id"] not in hand, lead
        text = book.execute(
            "SELECT s.text FROM filing_sections s JOIN filings f ON f.accession = s.accession"
            " WHERE f.url = ? AND s.section = 'mdna'", (lead["url"],)).fetchone()[0]
        assert norm(lead["quote"]) in norm(text), lead
