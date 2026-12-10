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
    assert got == {"read": 1, "decisions": 1, "closed": 1, "moved": 0, "errors": []}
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
    _news(conn, title="FDA places clinical hold on remibrutinib study")
    RE.extract(path, today=dt.date(2026, 12, 8), text_of=lambda row: DOC,
               complete=_complete(kind="clinical_hold"))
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
