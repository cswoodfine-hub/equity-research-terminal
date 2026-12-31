"""Regulatory decisions read the hour they are announced (regulatory_events.py)."""
import datetime as dt
import json

import db
import regulatory_events as RE
from test_catalyst_outcomes import _book, _catalyst

DOC = ("Acme today announced that the U.S. Food and Drug Administration (FDA) has approved "
       "Rhapsido (remibrutinib) for adults with chronic spontaneous urticaria. "
       "The approval is based on the REMIX-1 and REMIX-2 studies.")


def _news(conn, url="https://ir.example.com/r/1", title="FDA approves Rhapsido"):
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at) VALUES"
                 " (1, 'press_ir', ?, ?, '2026-12-08')", (title, url))
    conn.commit()


def _complete(kind="approval", quote="the U.S. Food and Drug Administration (FDA) has approved"
              " Rhapsido (remibrutinib) for adults with chronic spontaneous urticaria"):
    return lambda system, user, max_tokens, schema=None: json.dumps(
        {"kind": kind, "drug": "Rhapsido", "indication": "chronic spontaneous urticaria",
         "decision_date": None, "quote": quote})


def test_an_approval_the_company_announces_closes_its_gate_the_same_hour(tmp_path):
    path, conn = _book(tmp_path)
    _catalyst(conn, 1, "PDUFA", "2026-12-20", "Rhapsido PDUFA")
    _news(conn)
    got = RE.extract(path, today=dt.date(2026, 12, 8), complete=_complete(),
                     text_of=lambda row: DOC)
    assert got == {"read": 1, "decisions": 1, "closed": 1, "moved": 0, "errors": [],
                   "dropped": [], "unread": [], "unmatched": [], "rematched": 0}
    assert conn.execute("SELECT status FROM catalysts WHERE id = 1").fetchone()[0] == "met"
    res = conn.execute("SELECT source, event_id FROM catalyst_resolutions").fetchone()
    assert res[0] == "regulatory_events" and res[1].startswith("url:")
    # Read once.
    assert RE.extract(path, today=dt.date(2026, 12, 8), complete=_complete(),
                      text_of=lambda row: DOC)["read"] == 0


def test_a_quote_not_in_the_document_is_no_decision(tmp_path):
    path, conn = _book(tmp_path)
    _catalyst(conn, 1, "PDUFA", "2026-12-20", "Rhapsido PDUFA")
    _news(conn)
    got = RE.extract(path, today=dt.date(2026, 12, 8), text_of=lambda row: DOC,
                     complete=_complete(quote="The FDA approved Rhapsido for all patients worldwide today."))
    assert got["decisions"] == 0
    assert conn.execute("SELECT status FROM catalysts WHERE id = 1").fetchone()[0] == "pending"


def test_a_decision_that_closes_no_gate_goes_to_the_sizer(tmp_path):
    import assumptions
    path, conn = _book(tmp_path)
    assumptions.save(conn, 10, [{"key": "pos", "value": 0.6}], reason="initial_seed")
    _news(conn, title="FDA adds a boxed warning to the remibrutinib label")
    RE.extract(path, today=dt.date(2026, 12, 8), text_of=lambda row: DOC,
               complete=_complete(kind="boxed_warning"))
    got = RE.pending(conn, "2026-12-01")
    assert [e["kind"] for e in got] == ["safety"]


def test_fda_s_own_letter_is_matched_to_the_company(tmp_path):
    path, conn = _book(tmp_path)
    conn.execute("UPDATE companies SET name = 'Acme Biosciences'")
    conn.commit()
    letters = {"results": [{"letter_type": "COMPLETE RESPONSE", "file_name": "CRL_BLA1_20261120.pdf",
                            "company_name": "Acme Biosciences, Inc.", "letter_date": "11/20/2026",
                            "application_number": "['BL 125842']"}]}
    got = RE.confirm_letters(path, get=lambda url: letters)
    assert got["new"] == 1
    row = conn.execute("SELECT ticker, kind, event_date FROM regulatory_events").fetchone()
    assert tuple(row) == ("AAA", "crl", "2026-11-20")
    assert RE.confirm_letters(path, get=lambda url: letters)["new"] == 0


# ------------------------------------------- readings that were thrown away (2026-12-31)
def _reply(**kw):
    said = {"kind": "none", "drug": None, "indication": None, "decision_date": None,
            "scope": "not stated", "quote": None, **kw}
    return lambda system, user, max_tokens, schema=None: json.dumps(said)


def _second(**kw):
    said = json.loads(_reply(**kw)("", "", 0))
    return lambda system, user, schema: json.dumps(said)


def _only(conn):
    return dict(conn.execute("SELECT * FROM regulatory_events").fetchone())


HELD = ('On December 22, 2026, the FDA verbally informed Acme that the FDA has placed a clinical '
        'hold on the applications for remibrutinib ("Rhapsido"), including all ongoing trials.')


def test_a_hold_is_kept_whatever_order_the_names_are_in(tmp_path):
    """Cabaletta, 2026-12-23: the reader wrote "rese-cel (resecabtagene autoleucel)" and the
    8-K the other way round, so the hold was filed as no news."""
    path, conn = _book(tmp_path)
    _news(conn, title="8-K: Other events")
    said = dict(kind="clinical_hold", drug="Rhapsido (remibrutinib)", scope="drug",
                quote="the FDA has placed a clinical hold on the applications for remibrutinib")
    got = RE.extract(path, today=dt.date(2026, 12, 8), text_of=lambda row: HELD,
                     complete=_reply(**said), ask=_second(**said))
    row = _only(conn)
    assert (got["decisions"], got["dropped"]) == (1, [])
    assert (row["kind"], row["scope"], row["agreed"], row["asset_id"]) == (
        "clinical_hold", "drug", 1, 10)
    # The hold's size is a rule's, so the model is not asked for one.
    assert RE.pending(conn, "2026-01-01") == []


def test_two_reads_that_differ_on_how_much_stopped_do_not_agree(tmp_path):
    path, conn = _book(tmp_path)
    _news(conn, title="8-K: Other events")
    said = dict(kind="clinical_hold", drug="remibrutinib", scope="drug",
                quote="the FDA has placed a clinical hold on the applications for remibrutinib")
    RE.extract(path, today=dt.date(2026, 12, 8), text_of=lambda row: HELD,
               complete=_reply(**said), ask=_second(**{**said, "scope": "part"}))
    assert _only(conn)["agreed"] == 0


def test_a_page_that_would_not_open_is_not_filed_as_no_news(tmp_path):
    """The proxy hands back an error notice as if it were the release."""
    notice = "Title: Warning: Target URL returned error 403: Forbidden"
    path, conn = _book(tmp_path)
    _news(conn, title="8-K: Other events")
    got = RE.extract(path, today=dt.date(2026, 12, 8), text_of=lambda row: notice,
                     complete=_reply())
    assert got["read"] == 0 and got["unread"] == ["AAA: 8-K: Other events"]
    assert conn.execute("SELECT COUNT(*) FROM regulatory_events").fetchone()[0] == 0


def test_a_decision_the_headline_states_is_kept_where_the_page_would_not_open(tmp_path):
    notice = "Title: Warning: Target URL returned error 403: Forbidden"
    path, conn = _book(tmp_path)
    title = "FDA approves Rhapsido, the first oral treatment for chronic urticaria"
    _news(conn, title=title)
    got = RE.extract(path, today=dt.date(2026, 12, 8), text_of=lambda row: notice,
                     complete=_reply(kind="approval", drug="Rhapsido", quote=title))
    assert got["decisions"] == 1 and _only(conn)["quote"] == title
    assert conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 0


def test_a_reading_that_is_thrown_away_says_why(tmp_path):
    path, conn = _book(tmp_path)
    _news(conn)
    got = RE.extract(path, today=dt.date(2026, 12, 8), text_of=lambda row: DOC,
                     complete=_reply(kind="approval", drug="Fabhalta",
                                     quote="The approval is based on the REMIX-1 and REMIX-2 studies"))
    assert _only(conn)["kind"] == "none"
    assert _only(conn)["dropped"] == "approval on Fabhalta: the document does not name 'Fabhalta'"
    assert len(got["dropped"]) == 1


def test_a_none_from_an_older_reader_is_read_once_more(tmp_path):
    path, conn = _book(tmp_path)
    _news(conn)
    RE.extract(path, today=dt.date(2026, 12, 8), text_of=lambda row: DOC, complete=_reply())
    again = lambda: RE.extract(path, today=dt.date(2026, 12, 8), complete=_complete(),  # noqa: E731
                               text_of=lambda row: DOC)["read"]
    assert again() == 0
    conn.execute("UPDATE regulatory_events SET reader = NULL")
    conn.commit()
    assert again() == 1 and _only(conn)["kind"] == "approval"
    assert again() == 0


def test_the_headlines_that_say_a_drug_stopped_are_read_and_a_quarter_s_results_are_not():
    for title in ("6-K: UPDATE ON VOLRUSTOMIG DEVELOPMENT PROGRAMME",
                  "Update on volrustomig clinical development programme",
                  "Merck Announces Update on BELLWAVE Clinical Development Program Evaluating Nemtabrutinib",
                  "Cabaletta Bio Announces Voluntary Pause Across the RESET Clinical Trial Program",
                  "FDA approves Rhapsido"):
        assert RE.could_carry(title), title
    for title in ("Acme Reports Third Quarter 2026 Financial Results and Provides Corporate Update",
                  "8-K: Material agreement signed, Material agreement terminated",
                  "Acme to present at the JPM conference", None):
        assert not RE.could_carry(title), title


def test_a_drug_the_book_holds_by_its_code_is_reached_by_the_name_the_release_gives(tmp_path):
    path, conn = _book(tmp_path)
    conn.execute("UPDATE assets SET generic_name = 'ACM-201', brand_name = NULL,"
                 " internal_code = 'ACM-201' WHERE id = 10")
    conn.commit()
    company = conn.execute("SELECT owner_company_id FROM assets WHERE id = 10").fetchone()[0]
    text = "Acme's acmecabtagene autoleucel (acme-cel, formerly ACM-201) is a cell therapy."
    assert RE.match_in_words(conn, company, "acmecabtagene autoleucel", text)[0] == 10
    assert RE.match_in_words(conn, company, "othercabtagene", text)[0] is None


def test_a_decision_left_on_a_row_that_is_gone_goes_to_the_drug(tmp_path):
    """Ianalumab's approval of 2026-12-14 stayed on the registry's row when that row was
    folded into Khondaya."""
    path, conn = _book(tmp_path)
    RE._store(conn, {"event_key": "url:x", "source": "company", "company_id": 1,
                     "ticker": "AAA", "kind": "approval", "drug": "Rhapsido (remibrutinib)",
                     "asset_id": 999, "event_date": "2026-12-08"})
    conn.commit()
    assert RE.rematch(conn) == 1 and _only(conn)["asset_id"] == 10
    assert RE.rematch(conn) == 0


def _partner(conn):
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (2, 'BBB', 'Beta Sciences')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                 " VALUES (20, 2, 'ONE/TWO', 0), (21, 2, 'onetravir', 0)")
    conn.commit()


PARTNERED = ("Acme and Beta today announced that the FDA has accepted for review the application"
             " for oneatravir 2 mg/twoacapavir 300 mg (ONE/TWO) for adults with HIV.")


def _accepted(system, user, max_tokens, schema=None):
    return json.dumps({"kind": "filing_accepted", "drug": "oneatravir/twoacapavir (ONE/TWO)",
                       "indication": "HIV", "decision_date": None, "quote": PARTNERED})


def test_a_partner_s_drug_is_placed_with_the_company_that_holds_it(tmp_path):
    """Merck's release on islatravir/lenacapavir, which the book holds under Gilead."""
    path, conn = _book(tmp_path)
    _partner(conn)
    _news(conn, title="FDA accepts application for ONE/TWO")
    read = dict(today=dt.date(2026, 12, 8), complete=_accepted, text_of=lambda row: PARTNERED)
    got = RE.extract(path, **read)
    row = _only(conn)
    # Never put on another company's drug: only said where it is.
    assert row["asset_id"] is None and row["asset_match"] == "BBB holds it, as ONE/TWO"
    assert len(got["unmatched"]) == 1 and "no such news on file" in got["unmatched"][0]


def test_a_partner_that_has_the_news_itself_leaves_nothing_to_tell(tmp_path):
    path, conn = _book(tmp_path)
    _partner(conn)
    RE._store(conn, {"event_key": "url:b", "source": "company", "company_id": 2,
                     "ticker": "BBB", "kind": "filing_accepted", "drug": "ONE/TWO",
                     "asset_id": 20, "event_date": "2026-12-08"})
    _news(conn, title="FDA accepts application for ONE/TWO")
    got = RE.extract(path, today=dt.date(2026, 12, 8), complete=_accepted,
                     text_of=lambda row: PARTNERED)
    assert got["decisions"] == 1 and got["unmatched"] == []


def test_another_company_s_drug_needs_the_company_named_and_its_whole_name(tmp_path):
    _path, conn = _book(tmp_path)
    _partner(conn)
    drug = "oneatravir/twoacapavir (ONE/TWO)"
    assert RE.held_elsewhere(conn, 1, drug, PARTNERED)["asset_id"] == 20
    assert RE.held_elsewhere(conn, 1, drug, PARTNERED.replace("Beta", "its partner")) is None
    assert RE.held_elsewhere(conn, 1, "onetravir/threevir", PARTNERED) is None
