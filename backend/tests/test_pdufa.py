"""PDUFA extraction from 8-K text. No network and no API calls.

The model is a reader here, not a source. Every test below asks the same question in a
different way: did this come out of the document, or out of the model? That is the only
thing standing between an extracted calendar and an invented one.
"""

import datetime as dt

import pytest

import catalysts
import db
import pdufa
import seed

TODAY = dt.date(2026, 7, 19)

FILING = """
<html><head><style>p{color:red}</style></head><body>
<p>On July 2, 2026, Eli Lilly and Company announced that the U.S. Food and Drug
Administration has accepted its New Drug Application for Retatrutide for the treatment
of obesity. The FDA has set a Prescription Drug User Fee Act (PDUFA) target action date
of March 14, 2027.</p>
</body></html>
"""


def _document():
    return pdufa.strip_html(FILING)


def _reply(**overrides):
    base = {"found": True, "date": "2027-03-14", "product": "Retatrutide",
            "indication": "obesity",
            "quote": "The FDA has set a Prescription Drug User Fee Act (PDUFA) target "
                     "action date of March 14, 2027."}
    base.update(overrides)
    return base


# --- reading the filing ---------------------------------------------------
def test_html_is_reduced_to_prose():
    text = _document()
    assert "PDUFA" in text and "March 14, 2027" in text
    assert "<p>" not in text and "color:red" not in text


def test_a_filing_that_mentions_no_review_is_never_sent():
    """The cheap check runs before the model does, so most 8-Ks cost nothing."""
    assert pdufa.REGULATORY_HINT.search(_document())
    assert not pdufa.REGULATORY_HINT.search(
        "Results of operations for the quarter ended June 30, 2026.")


def test_only_filings_worth_reading_are_candidates():
    assert pdufa.WORTH_READING.search("Material agreement signed, Other events")
    assert not pdufa.WORTH_READING.search("Results of operations")


# --- reading the model ----------------------------------------------------
def test_json_survives_surrounding_prose():
    assert pdufa.parse_reply('Here you go: {"found": false} hope that helps')["found"] is False
    assert pdufa.parse_reply("no json here") is None
    assert pdufa.parse_reply("") is None
    assert pdufa.parse_reply("{oops") is None


def test_a_good_extraction_passes():
    row = pdufa.validate(_reply(), _document(), today=TODAY)
    assert row["date"] == "2027-03-14"
    assert row["product"] == "Retatrutide"
    assert row["indication"] == "obesity"


def test_nothing_found_is_nothing_written():
    assert pdufa.validate({"found": False}, _document(), today=TODAY) is None
    assert pdufa.validate(None, _document(), today=TODAY) is None


# --- the guards that matter ----------------------------------------------
def test_a_product_the_filing_never_names_is_refused():
    """The failure this exists for: a name the model supplied from its own knowledge
    rather than from the document."""
    assert pdufa.validate(_reply(product="Tirzepatide"), _document(),
                          today=TODAY) is None


def test_a_quote_that_is_not_in_the_filing_is_refused():
    """If the model cannot point at where it read the date, it did not read it."""
    invented = "The FDA has set a target action date of March 14, 2027 for this drug."
    assert pdufa.validate(_reply(quote=invented), _document(), today=TODAY) is None


def test_a_date_already_past_is_refused():
    assert pdufa.validate(_reply(date="2026-01-01"), _document(), today=TODAY) is None


def test_a_date_beyond_a_review_window_is_refused():
    """A goal date four years out is a typo or a different kind of date."""
    assert pdufa.validate(_reply(date="2030-03-14"), _document(), today=TODAY) is None


def test_an_unparseable_date_is_refused():
    for bad in ("March 2027", "", None, "2027-13-45"):
        assert pdufa.validate(_reply(date=bad), _document(), today=TODAY) is None


def test_a_missing_product_is_refused():
    assert pdufa.validate(_reply(product=""), _document(), today=TODAY) is None
    assert pdufa.validate(_reply(product=None), _document(), today=TODAY) is None


def test_a_trivially_short_quote_is_refused():
    """A few words match any document by accident."""
    assert pdufa.validate(_reply(quote="the FDA"), _document(), today=TODAY) is None


def test_matching_ignores_whitespace_and_case():
    """The document and the model's echo differ in entities and spacing, and that alone
    must not throw away a good extraction."""
    row = pdufa.validate(
        _reply(quote="the fda has  set a prescription drug user fee act (pdufa) "
                     "TARGET ACTION DATE of March 14, 2027."),
        _document(), today=TODAY)
    assert row is not None


# --- without a key --------------------------------------------------------
def test_no_provider_is_reported_not_crashed(tmp_path, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    db_file = tmp_path / "test.db"
    db.init(db_file)
    result = pdufa.extract(db_file, today=TODAY)

    assert result["status"] == "no key"
    assert result["found"] == 0
    assert "GROQ_API_KEY" in result["detail"]


def test_candidates_are_recent_filings_of_the_right_kind(tmp_path):
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    conn = db.get_connection(db_file)
    company = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    rows = [
        ("0001", "8-K", "2026-07-01", "Other events", "https://example.com/a.htm"),
        ("0002", "8-K", "2026-07-02", "Results of operations", "https://example.com/b.htm"),
        ("0003", "8-K", "2019-01-01", "Other events", "https://example.com/c.htm"),
        ("0004", "10-K", "2026-07-03", "Other events", "https://example.com/d.htm"),
    ]
    for accession, form, filed, title, url in rows:
        conn.execute(
            "INSERT INTO filings (company_id, form_type, filed_date, accession, title,"
            " url) VALUES (?, ?, ?, ?, ?, ?)",
            (company, form, filed, accession, title, url))
    conn.commit()
    conn.close()

    # The default window is the whole history, which the read ledger makes safe: a
    # filing is fetched once in its life, so age is no longer a reason to skip it.
    found = {c["accession"] for c in pdufa.candidates(db_file, today=TODAY)}
    assert found == {"0001", "0003"}     # right kind and worth reading, any age
    # A window is still available where a caller wants one.
    recent = {c["accession"] for c in pdufa.candidates(db_file, lookback_days=400,
                                                       today=TODAY)}
    assert recent == {"0001"}


def test_an_extracted_row_is_marked_machine_written(tmp_path):
    """It lands with is_curated 0, so a later refresh can revise it and the UI can
    show the filing it came from."""
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    catalysts.add_catalyst(db_file, "LLY", "PDUFA", "2027-03-14", "Retatrutide PDUFA",
                           is_curated=0, source_url="https://example.com/a.htm",
                           date_confidence="confirmed")
    rows = catalysts.list_catalysts(db_file, within_days=3650, ticker="LLY")
    assert len(rows) == 1
    assert rows[0]["is_curated"] == 0
    assert rows[0]["source_url"] == "https://example.com/a.htm"


# --- an error that will repeat stops the loop ----------------------------
def test_a_billing_or_auth_failure_is_fatal():
    """It fails identically on the next filing, and each retry costs an EDGAR fetch."""
    class BadRequestError(Exception):
        pass

    assert pdufa.is_fatal(BadRequestError(
        "Error code: 400 - Your credit balance is too low to access the Anthropic API"))
    assert pdufa.is_fatal(Exception("invalid x-api-key"))

    class AuthenticationError(Exception):
        pass

    assert pdufa.is_fatal(AuthenticationError("nope"))


def test_a_one_off_failure_is_not_fatal():
    """A timeout or a bad document is this filing's problem, not the run's."""
    assert not pdufa.is_fatal(TimeoutError("read timed out"))
    assert not pdufa.is_fatal(ValueError("could not parse"))


def test_a_bad_gemini_key_is_fatal():
    """Gemini returns 400 for a bad key, not 401, and the surfaced body names it. The
    loop must stop, or it spends an EDGAR fetch per filing to collect the same refusal."""
    assert pdufa.is_fatal(RuntimeError(
        "gemini HTTP 400: API key not valid. Please pass a valid API key."))
    assert pdufa.is_fatal(RuntimeError("gemini HTTP 429: RESOURCE_EXHAUSTED"))
    assert pdufa.is_fatal(RuntimeError("groq HTTP 401: Invalid API Key"))
    # A one-off content error is not fatal.
    assert not pdufa.is_fatal(RuntimeError("groq HTTP 500: internal"))


def test_a_filing_already_read_is_not_offered_again(tmp_path):
    """The ledger is what lets the window be the whole history. Without it a sweep
    would refetch every filing on every refresh to re-derive the same nothing."""
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    conn = db.get_connection(db_file)
    company = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    for accession in ("0001", "0002"):
        conn.execute(
            "INSERT INTO filings (company_id, form_type, filed_date, accession, title,"
            " url) VALUES (?, '8-K', '2026-07-01', ?, 'Other events', ?)",
            (company, accession, f"https://example.com/{accession}.htm"))
    conn.commit()
    assert len(pdufa.candidates(db_file, today=TODAY)) == 2
    pdufa.record_read(conn, {"accession": "0001", "url": "u", "form_type": "8-K",
                             "filed_date": "2026-07-01"}, "none", None)
    conn.close()
    left = {c["accession"] for c in pdufa.candidates(db_file, today=TODAY)}
    assert left == {"0002"}


def test_check_says_which_test_refused_a_date():
    """A passed date is not a mistake. It is a real acceptance whose review has
    concluded, and counting those is how the sweep answers whether a filed stage can
    ever matter."""
    document = "Zanzalintinib. The FDA set a target action date of March 3, 2027 for it."
    good = {"found": True, "date": "2027-03-03", "product": "Zanzalintinib",
            "quote": "The FDA set a target action date of March 3, 2027 for it."}
    row, why = pdufa.check(good, document, today=TODAY)
    assert row and why == "found"
    assert pdufa.check({"found": False}, document, today=TODAY)[1] == \
        "no decision date stated"
    assert pdufa.check({**good, "date": "2020-01-01"}, document,
                       today=TODAY)[1] == "date has passed"
    assert pdufa.check({**good, "date": "2099-01-01"}, document,
                       today=TODAY)[1] == "date too far out to be a review date"
    assert pdufa.check({**good, "product": "Sotorasib"}, document,
                       today=TODAY)[1] == "the product is not named in the document"
    assert pdufa.check({**good, "quote": "A sentence the filing never contains at all."},
                       document, today=TODAY)[1] == "the quote is not in the document"
    assert pdufa.check({**good, "date": "not a date"}, document,
                       today=TODAY)[1] == "the date did not parse"


def test_a_filing_that_already_produced_a_catalyst_is_never_read_again(tmp_path,
                                                                     monkeypatch):
    """The ledger stops a filing being read twice. This stops a filing that produced a
    catalyst BEFORE the ledger existed producing a second one. Dropping this guard when
    the ledger arrived wrote six duplicate rows on the first full-history sweep, because
    every filing behind them predated the ledger."""
    # extract() returns before reading anything when no model key is configured, so
    # without one this test exercised the no-key path and never reached the guard. It
    # passed only where a real key sat in .env. The guard runs before any fetch or model
    # call, so a placeholder is enough and nothing is sent anywhere. The key is the
    # readers' own: they run on Anthropic and on nothing else (llm.provider).
    monkeypatch.setenv("ANTHROPIC_API_KEY", "placeholder-never-sent")
    monkeypatch.delenv("READER_LLM_PROVIDER", raising=False)
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    conn = db.get_connection(db_file)
    company = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    url = "https://example.com/a.htm"
    conn.execute(
        "INSERT INTO filings (company_id, form_type, filed_date, accession, title, url)"
        " VALUES (?, '8-K', '2026-07-01', '0001', 'Other events', ?)", (company, url))
    conn.commit()
    conn.close()
    catalysts.add_catalyst(db_file, "LLY", "PDUFA", "2027-03-14", "Retatrutide PDUFA",
                           is_curated=0, source_url=url, date_confidence="confirmed")

    before = pdufa.catalysts_count(db_file) if hasattr(pdufa, "catalysts_count") else None
    got = pdufa.extract(db_file, today=TODAY)

    conn = db.get_connection(db_file)
    rows = conn.execute("SELECT COUNT(*) FROM catalysts").fetchone()[0]
    ledger = conn.execute("SELECT outcome, detail FROM pdufa_reads").fetchall()
    conn.close()
    assert rows == 1, "the filing must not produce a second catalyst"
    assert got["fetched"] == 0, "and must not be fetched at all"
    assert got["errors"] == []
    assert [r["outcome"] for r in ledger] == ["found"]
    assert "before the ledger" in ledger[0]["detail"]


def test_a_decision_restated_in_a_later_filing_is_not_written_twice(tmp_path):
    """Summit's ivonescimab goal date of 2026-11-14 is stated in the January acceptance
    8-K and again in the September AstraZeneca 8-K. Each has its own URL, so only the
    company, product and date can say it is one decision."""
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    catalysts.add_catalyst(db_file, "LLY", "PDUFA", "2027-03-14",
                           "Retatrutide PDUFA, obesity", is_curated=0,
                           source_url="https://example.com/a.htm",
                           date_confidence="confirmed")
    conn = db.get_connection(db_file)
    first = conn.execute("SELECT id FROM catalysts").fetchone()[0]
    assert pdufa.already_dated(conn, "LLY", "retatrutide", "2027-03-14") == first
    assert pdufa.already_dated(conn, "lly", "Retatrutide ", "2027-03-14") == first
    # Another date, another product, another company or a resolved row is not it.
    assert pdufa.already_dated(conn, "LLY", "retatrutide", "2027-06-30") is None
    assert pdufa.already_dated(conn, "LLY", "orforglipron", "2027-03-14") is None
    assert pdufa.already_dated(conn, "MRK", "retatrutide", "2027-03-14") is None
    conn.execute("UPDATE catalysts SET status = 'met'")
    assert pdufa.already_dated(conn, "LLY", "retatrutide", "2027-03-14") is None
    conn.close()


# --- the companies' own releases ---------------------------------------------------------
MEZI = ("U.S. Food and Drug Administration Accepts Bristol Myers Squibb's New Drug Application "
        "for Mezigdomide in Patients with Relapsed or Refractory Multiple Myeloma")
MEZI_TEXT = ("Bristol Myers Squibb today announced that the FDA has accepted a New Drug "
             "Application for mezigdomide in combination with carfilzomib and dexamethasone. "
             "The FDA has granted a Prescription Drug User Fee Act (PDUFA) date of May 13, 2027 "
             "for this indication. " + "About multiple myeloma. " * 40)


def _press_book(tmp_path, monkeypatch, *titles, day="2026-07-13"):
    import press_readouts
    db_file = tmp_path / "press.db"
    db.init(db_file)
    seed.load_companies(db_file)
    conn = db.get_connection(db_file)
    company = conn.execute("SELECT id FROM companies WHERE ticker='BMY'").fetchone()[0]
    for i, title in enumerate(titles):
        conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                     " VALUES (?, 'press_ir', ?, ?, ?)",
                     (company, title, f"https://x.test/{i}", day))
    conn.commit()
    monkeypatch.setattr(pdufa.llm, "provider", lambda *a, **k: "anthropic")
    monkeypatch.setattr(pdufa, "_FETCH_PAUSE_S", 0)
    pages = {}
    monkeypatch.setattr(press_readouts, "_get", lambda url: pages.get(url, MEZI_TEXT))
    asked = []
    monkeypatch.setattr(pdufa, "_ask", lambda document, item: asked.append(item) or {
        "found": True, "date": "2027-05-13", "product": "mezigdomide",
        "indication": "relapsed or refractory multiple myeloma",
        "quote": "The FDA has granted a Prescription Drug User Fee Act (PDUFA) date of May 13, "
                 "2027 for this indication."})
    return db_file, conn, pages, asked


def test_only_a_headline_that_names_an_acceptance_is_read(tmp_path, monkeypatch):
    db_file, conn, _, _ = _press_book(
        tmp_path, monkeypatch, MEZI, "Acme Sells FDA Priority Review Voucher for $210 Million",
        "Bristol Myers Squibb Reports Second Quarter 2026 Results",
        "Acme and Beta Announce Acceptance of an Award", "FDA Grants Priority Review to Acmetinib")
    got = {c["title"] for c in pdufa.press_candidates(db_file, today=dt.date(2026, 12, 23))}
    assert got == {MEZI, "FDA Grants Priority Review to Acmetinib"}


def test_a_release_dates_the_decision_once(tmp_path, monkeypatch):
    """BMS's mezigdomide date was in its release of 13 July 2026 and in no 8-K title."""
    today = dt.date(2026, 12, 23)
    db_file, conn, _, asked = _press_book(tmp_path, monkeypatch, MEZI, MEZI + " Again")
    got = pdufa.extract(db_file, today=today)
    assert (got["found"], got["read"]) == (1, 2)          # the second is on file already
    (row,) = conn.execute("SELECT * FROM catalysts").fetchall()
    assert (row["catalyst_type"], row["expected_date"], row["is_curated"]) == (
        "PDUFA", "2027-05-13", 0)
    assert row["source_url"].startswith("https://x.test/")
    assert pdufa.extract(db_file, today=today)["read"] == 0 and len(asked) == 2


def test_a_date_a_person_entered_under_the_assets_other_name_is_not_written_again(
        tmp_path, monkeypatch):
    db_file, conn, _, _ = _press_book(tmp_path, monkeypatch, MEZI)
    catalysts.add_catalyst(db_file, "BMY", "PDUFA", "2027-05-13", "Mezigdomide (CC-92480) PDUFA")
    assert pdufa.extract(db_file, today=dt.date(2026, 12, 23))["found"] == 0
    assert conn.execute("SELECT COUNT(*) FROM catalysts").fetchone()[0] == 1


def test_a_page_that_gives_no_text_is_tried_again_while_the_release_is_new(tmp_path, monkeypatch):
    db_file, conn, pages, asked = _press_book(tmp_path, monkeypatch, MEZI)
    pages["https://x.test/0"] = "Please enable JavaScript"
    pdufa.extract(db_file, today=dt.date(2026, 7, 14))
    assert not asked and not conn.execute("SELECT COUNT(*) FROM pdufa_reads").fetchone()[0]
    pdufa.extract(db_file, today=dt.date(2026, 8, 14))
    assert conn.execute("SELECT outcome FROM pdufa_reads").fetchone()[0] == "skipped"


def test_a_row_under_the_name_the_release_gives_in_brackets_is_the_same_decision(tmp_path):
    db_file = tmp_path / "n.db"
    db.init(db_file)
    seed.load_companies(db_file)
    held = catalysts.add_catalyst(db_file, "ATRA", "PDUFA", "2027-03-31",
                                  "Tab-cel PDUFA, EBV-positive post-transplant lymphoproliferative disease")
    conn = db.get_connection(db_file)
    text = "The resubmitted Tabelecleucel (Tab-cel®) application has been accepted."
    assert pdufa.already_dated(conn, "ATRA", "tabelecleucel", "2027-03-31", text) == held
    assert pdufa.already_dated(conn, "ATRA", "tabelecleucel", "2027-03-31") is None
    assert pdufa.already_dated(conn, "ATRA", "tabelecleucel", "2027-04-01", text) is None
