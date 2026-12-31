"""A result that moves nothing is named the day it happens (2026-12-04).

What can go wrong: a result announced outside its study's registry window never read
(Novartis's RECHARGE-2 six months early, argenx's EMPASSION two months late); a release
carrying a win and a miss closing a study on one outcome (Biogen, Novartis); the words
of a release's background picking a study (a kidney result closing a myasthenia gravis
study, tried and refused); the Phase 2 part of a Phase 2/3 study closing the whole
study (J&J's ICONIC-CD); and a pulse result no company source carried, or a dead feed,
going unnoticed.
"""

import datetime as dt

import catalyst_outcomes as CO
import db
import results_check as R

TODAY = dt.date(2026, 12, 4)


def _book(tmp_path):
    path = str(tmp_path / "r.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name, ir_rss_url) VALUES"
                 " (1, 'NVS', 'Novartis AG', 'https://x.test/rss')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name)"
                 " VALUES (10, 1, 'Rhapsido', 'remibrutinib')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name)"
                 " VALUES (11, 1, 'Icotyde', 'icotrokinra')")
    for nct, acr, asset, phase, start in (
            ("NCT06840392", "RECHARGE-2", 10, "Phase 3", "2025-03-20"),
            ("NCT06742190", "Empassion", 10, "Phase 3", "2024-12-18"),
            ("NCT05405361", "ARDA+", 10, "Phase 2", "2022-01-01"),
            ("NCT07196722", "ICONIC-CD", 11, "Phase 2/3", "2025-10-03")):
        conn.execute("INSERT INTO trials (nct_id, acronym, asset_id, sponsor_company_id, phase,"
                     " title, start_date) VALUES (?, ?, ?, 1, ?, 'T', ?)",
                     (nct, acr, asset, phase, start))
    for cid, nct, asset, due, title in (
            (1, "NCT06840392", 10, "2027-06-03", "Phase 3, RECHARGE-2"),
            (2, "NCT06742190", 10, "2026-09", "Phase 3, EMPASSION"),
            (3, "NCT07196722", 11, "2028-09-19", "Phase 2/3, ICONIC-CD")):
        conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                     " expected_date, title, description, status) VALUES"
                     " (?, 1, ?, 'data readout', ?, ?, ?, 'pending')",
                     (cid, asset, due, title, nct))
    conn.commit()
    return path, conn


def _result(conn, accession, drug, phase, outcome, day, text):
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote, source) VALUES (?, 1, ?, ?, ?, ?, ?, 'press')",
                 (accession, drug, phase, outcome, day, text[:80]))
    conn.execute("INSERT INTO filing_sections (company_id, accession, section, text)"
                 " VALUES (1, ?, 'readout', ?)", (accession, text))
    conn.commit()


def _status(conn, cid):
    return conn.execute("SELECT status FROM catalysts WHERE id = ?", (cid,)).fetchone()[0]


def test_a_result_that_names_its_study_closes_it_whatever_the_registry_date(tmp_path):
    path, conn = _book(tmp_path)
    # Six months before the registry's date, so the window rule never looks.
    _result(conn, "a1", "remibrutinib", 3, "positive", "2026-11-30",
            "Remibrutinib met the primary endpoint in RECHARGE-2.")
    # Two months after it, with a Phase 2 extension named in the background.
    _result(conn, "a2", "remibrutinib", 3, "positive", "2026-12-02",
            "Topline results from the Phase 3 EMPASSION study. About ARDA+: an extension.")
    got = CO.resolve(path, today=TODAY, fetch=False)
    assert got["named"] == 2 and got["met"] == 2
    assert _status(conn, 1) == "met" and _status(conn, 2) == "met"
    ev = conn.execute("SELECT evidence FROM catalyst_resolutions WHERE catalyst_id = 1"
                      ).fetchone()[0]
    assert ev.startswith("readout a1:") and "names RECHARGE-2" in ev
    # Spent: a second run closes nothing more.
    assert CO.resolve(path, today=TODAY, fetch=False)["named"] == 0
    assert R.unapplied(conn, TODAY) == []


def test_a_release_naming_two_studies_is_held_and_named(tmp_path):
    """One outcome for a release that carried a win and a miss would close a study the
    wrong way half the time. RECHARGE-1 is not registered here and still counts."""
    path, conn = _book(tmp_path)
    _result(conn, "b1", "remibrutinib", 3, "positive", "2026-11-30",
            "Met the primary endpoint in RECHARGE-2 but not in RECHARGE-1.")
    assert CO.resolve(path, today=TODAY, fetch=False)["named"] == 0
    assert _status(conn, 1) == "pending"
    [item] = R.unapplied(conn, TODAY)
    assert "names 2 studies of the drug (RECHARGE-2, RECHARGE-1)" in item["why"]


def test_the_phase_2_part_of_a_phase_2_3_study_does_not_close_it(tmp_path):
    path, conn = _book(tmp_path)
    _result(conn, "c1", "icotrokinra", 2, "positive", "2026-12-01",
            "Icotrokinra met the primary endpoint in the Phase 2b part of ICONIC-CD.")
    assert CO.resolve(path, today=TODAY, fetch=False)["named"] == 0
    assert _status(conn, 3) == "pending"
    [item] = R.unapplied(conn, TODAY)
    assert "the Phase 2 part of ICONIC-CD" in item["why"]


def test_a_study_is_never_picked_by_the_words_of_a_release(tmp_path):
    """Outside the window, words alone closed four studies wrongly on 2026-12-04."""
    path, conn = _book(tmp_path)
    _result(conn, "d1", "remibrutinib", 3, "positive", "2026-11-30",
            "Remibrutinib met its primary endpoint in chronic urticaria.")
    assert CO.resolve(path, today=TODAY, fetch=False)["named"] == 0
    # The window rule's grace still marks the overdue one unknown; neither is scored.
    assert _status(conn, 1) == "pending" and _status(conn, 2) == "unknown"


def test_an_acronym_is_found_in_capitals_or_as_registered_not_in_a_word():
    assert CO._acronym_found("Empassion", "the EMPASSION study")
    assert CO._acronym_found("RECHARGE-2", "in RECHARGE-2,")
    assert not CO._acronym_found("RECLAIM", "to reclaim the market")
    assert not CO._acronym_found("RECHARGE", "in RECHARGE-1")


def test_a_pulse_result_no_company_source_carried_is_named(tmp_path):
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO pulse_items (id, pulse_date, kind, headline, url, published_at)"
                 " VALUES (1, '2026-12-01', 'readout', 'Novartis: Icotyde misses', 'u1',"
                 " '2026-12-01')")
    conn.execute("INSERT INTO pulse_items (id, pulse_date, kind, headline, url, published_at)"
                 " VALUES (2, '2026-12-01', 'readout', 'Rival read-across to Novartis', 'u2',"
                 " '2026-12-01')")
    for i in (1, 2):
        conn.execute("INSERT INTO pulse_item_companies (item_id, company_id) VALUES (?, 1)", (i,))
    # A result of another drug the day before does not confirm it.
    _result(conn, "e1", "remibrutinib", 3, "positive", "2026-11-30", "RECHARGE-2 met.")
    conn.commit()
    got = R.unconfirmed(conn, TODAY)
    assert [g["why"] for g in got] == ["2026-12-01: Novartis: Icotyde misses"]
    _result(conn, "e2", "icotrokinra", 2, "negative", "2026-12-02", "Icotyde missed.")
    assert R.unconfirmed(conn, TODAY) == []


def test_a_drug_the_press_says_has_stopped_is_a_lead_whatever_its_kind(tmp_path):
    """GSK's pause of mocertatug rezetecan (2026-12-21) reached the pulse as "regulatory"
    and Cabaletta's as "other", so neither was a lead."""
    path, conn = _book(tmp_path)
    for i, (kind, headline) in enumerate((
            ("regulatory", "Novartis (NVS) pauses enrolment across all icotrokinra studies"),
            ("other", "Rival halts its drug, a read-across to Novartis"),
            ("other", "Novartis opens a plant in Durham")), 1):
        conn.execute("INSERT INTO pulse_items (id, pulse_date, kind, headline, url, published_at)"
                     " VALUES (?, '2026-12-01', ?, ?, ?, '2026-12-01')",
                     (i, kind, headline, f"u{i}"))
        conn.execute("INSERT INTO pulse_item_companies (item_id, company_id) VALUES (?, 1)", (i,))
    # Another headline of the company's that says "FDA" is not its word on the stop.
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at) VALUES"
                 " (1, 'press_ir', 'FDA approves Rhapsido', 'https://x.test/9', '2026-12-01')")
    conn.commit()
    assert [(g["name"], g["url"]) for g in R.unconfirmed(conn, TODAY)] == [("stop", "u1")]
    # The company's own headline on the drug answers it.
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at) VALUES"
                 " (1, 'press_ir', 'Update on icotrokinra', 'https://x.test/10', '2026-12-02')")
    assert R.unconfirmed(conn, TODAY) == []


def test_a_feed_that_has_gone_quiet_is_named(tmp_path):
    path, conn = _book(tmp_path)
    quiet, n = R.quiet_feeds(conn, TODAY)
    assert n == 1 and quiet[0]["why"] == "its feed address returns nothing"
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                 " VALUES (1, 'press_ir', 'x', 'https://x.test/1', '2021-11-08')")
    quiet, _ = R.quiet_feeds(conn, TODAY)
    assert quiet[0]["why"] == "newest release 2021-11-08"
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                 " VALUES (1, 'press_ir', 'y', 'https://x.test/2', '2026-11-30')")
    assert R.quiet_feeds(conn, TODAY)[0] == []


def test_a_company_quiet_in_fact_is_set_aside_until_its_day_to_look_again(tmp_path):
    """Sangamo, in Chapter 11 with its programmes sold, issues nothing: a person records
    why, and the row holds while the feed says nothing newer and until review_by."""
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                 " VALUES (1, 'press_ir', 'x', 'https://x.test/1', '2026-10-13')")
    row = {"NVS": {"ticker": "NVS", "newest_release": "2026-10-13", "reason": "Chapter 11",
                   "review_by": "2027-03-11"}}
    settled = []
    assert R.quiet_feeds(conn, TODAY, row, settled) == ([], 1)
    assert settled[0]["name"] == "quiet in fact" and "Chapter 11" in settled[0]["why"]
    # Past its day, or once the feed has said something newer and gone quiet again.
    assert len(R.quiet_feeds(conn, dt.date(2027, 3, 12), row)[0]) == 1
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at)"
                 " VALUES (1, 'press_ir', 'y', 'https://x.test/2', '2026-10-15')")
    assert len(R.quiet_feeds(conn, TODAY, row)[0]) == 1
    assert R.quiet_in_fact(tmp_path / "absent.csv") == {}


def _registers(tmp_path, monkeypatch, settled="", hand=""):
    import announced_readouts
    s, h = tmp_path / "settled.csv", tmp_path / "hand.csv"
    s.write_text("ticker,release_url,study,settles,event_date,quote,source_url,note\n" + settled)
    h.write_text("ticker,asset,nct_id,outcome,event_date,quote,source_url\n" + hand)
    monkeypatch.setattr(R, "SETTLED", s)
    monkeypatch.setattr(announced_readouts, "CSV_PATH", h)


def test_a_later_telling_of_a_result_on_the_record_is_cited_by_its_resolution(tmp_path,
                                                                             monkeypatch):
    """Ionis's full FUSION data (2026-12-09) and AstraZeneca's Klygefa approval restated
    toplines the book had closed months before; each was listed as closing nothing."""
    _registers(tmp_path, monkeypatch)
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
                 " source, evidence, dedupe) VALUES (2, 'met', '2026-09-22', '2026-11-23', 'hand',"
                 " 'topline', 'topline')")
    conn.execute("UPDATE catalysts SET status = 'met' WHERE id = 2")
    _result(conn, "f1", "remibrutinib", 3, "positive", "2026-11-20",
            "Full results of the Phase 3 EMPASSION study were presented today.")
    assert R.unapplied(conn, TODAY) == []
    # A negative result naming a study on record as met is about something else.
    _result(conn, "f2", "remibrutinib", 3, "negative", "2026-11-21",
            "A secondary analysis of EMPASSION missed.")
    assert [i["accession"] for i in R.unapplied(conn, TODAY)] == ["f2"]


def test_a_release_naming_several_studies_is_settled_study_by_study(tmp_path, monkeypatch):
    """AstraZeneca's CHMP opinion for Baxfendy restated two results of 2025 and named
    three studies still running. Each study is accounted for: a result entered by hand,
    dated by its first announcement, or a person's reading that the release names it
    without a result. One study left unread keeps the release on the list."""
    hand = "NVS,Rhapsido,NCT06840392,met,2026-06-01,RECHARGE-2 met.,https://x.test/first\n"
    _registers(tmp_path, monkeypatch, hand=hand)
    path, conn = _book(tmp_path)
    _result(conn, "g1", "remibrutinib", 3, "positive", "2026-11-25",
            "Approved on RECHARGE-2. RECHARGE-1 is running.")
    conn.execute("UPDATE trial_readouts SET source_url = 'https://x.test/eu' WHERE accession = 'g1'")
    assert [i["accession"] for i in R.unapplied(conn, TODAY)] == ["g1"]
    _registers(tmp_path, monkeypatch, hand=hand,
               settled="NVS,https://x.test/eu,RECHARGE-1,no_result,,RECHARGE-1 is running.,"
                       "https://x.test/eu,named as running\n")
    assert R.unapplied(conn, TODAY) == []
    # A release settled as a whole: studies no registry holds (Lantheus's reader studies).
    _result(conn, "g2", "icotrokinra", 3, "positive", "2026-11-26", "Two pivotal studies met.")
    conn.execute("UPDATE trial_readouts SET source_url = 'https://x.test/l' WHERE accession = 'g2'")
    assert [i["accession"] for i in R.unapplied(conn, TODAY)] == ["g2"]
    _registers(tmp_path, monkeypatch, hand=hand,
               settled="NVS,https://x.test/eu,RECHARGE-1,no_result,,q,https://x.test/eu,n\n"
                       "NVS,https://x.test/l,,told_before,2025-04-30,q,https://x.test/first,n\n")
    assert R.unapplied(conn, TODAY) == []


def test_a_lead_the_company_carried_or_answered_before_is_not_a_miss(tmp_path, monkeypatch):
    """Voyager's VY7523 stop was in its own release, read as no result; ASH's abstract
    of MagnetisMM-32 restated a topline the book had closed in October; a share move is
    not a result and a person dismisses it."""
    _registers(tmp_path, monkeypatch)
    path, conn = _book(tmp_path)
    leads = ((1, "Novartis (NVS): Icotyde stopped after Phase 1", "u1"),
             (2, "Novartis (NVS): Rhapsido beats placebo in RECHARGE-2 at a congress", "u2"),
             (3, "Novartis (NVS): shares up 5%", "u3"))
    for i, head, url in leads:
        conn.execute("INSERT INTO pulse_items (id, pulse_date, kind, headline, url, published_at)"
                     " VALUES (?, '2026-12-01', 'readout', ?, ?, '2026-12-01')", (i, head, url))
        conn.execute("INSERT INTO pulse_item_companies (item_id, company_id) VALUES (?, 1)", (i,))
    conn.commit()
    assert len(R.unconfirmed(conn, TODAY)) == 3
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at) VALUES"
                 " (1, 'press_ir', 'Novartis reports Phase 1 data for Icotyde', 'https://x.test/n',"
                 " '2026-11-30')")
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date, resolved_at,"
                 " source, evidence, dedupe) VALUES (1, 'met', '2026-10-27', '2026-11-23', 'hand',"
                 " 'topline', 'topline')")
    conn.execute("UPDATE catalysts SET status = 'met' WHERE id = 1")
    assert [g["url"] for g in R.unconfirmed(conn, TODAY)] == ["u3"]
    s = tmp_path / "leads.csv"
    s.write_text("url,ticker,verdict,reason,checked_on\nu3,NVS,not_a_result,a share move,2026-12-11\n")
    monkeypatch.setattr(R, "LEADS_SETTLED", s)
    assert R.unconfirmed(conn, TODAY) == []
