"""The company's timing for a readout: read by the model, dated by rule, checked twice,
kept in a register, and shown as what it is (phase 2 of the nothing-unaccounted plan)."""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import sys

import pytest

import db
import one_writer
import readout_dates as D
import readout_timing as T

DOC_DAY = dt.date(2026, 11, 5)


@pytest.mark.parametrize("words,want", [
    ("second half of 2027", ("2027-12-31", "half")),
    ("the first half of next year", ("2027-06-30", "half")),
    ("2H 2027", ("2027-12-31", "half")),
    ("H2'27", ("2027-12-31", "half")),
    ("Q1 2027", ("2027-03-31", "quarter")),
    ("1Q27", ("2027-03-31", "quarter")),
    ("the fourth quarter of this year", ("2026-12-31", "quarter")),
    ("mid-2027", ("2027-08-31", "mid")),
    ("early 2027", ("2027-06-30", "half")),
    ("by year-end", ("2026-12-31", "quarter")),
    ("December 2027", ("2027-12-31", "month")),
    ("in 2027", ("2027-12-31", "year")),
    ("on December 13, 2026", ("2026-12-13", "confirmed")),
    ("topline data in the second half of 2027, with a presentation", ("2027-12-31", "half")),
])
def test_a_period_is_dated_by_rule_at_its_last_day(words, want):
    assert D.parse_period(words, DOC_DAY) == want


@pytest.mark.parametrize("words", ["late 2026 or early 2027", "Q4 2026 to Q1 2027",
                                   "2027 and 2028", "in the second half", "at ASH", ""])
def test_words_that_name_no_one_period_are_refused(words):
    assert D.parse_period(words, DOC_DAY) is None


def test_a_registry_estimate_is_a_window_never_a_day():
    got = D.basis({"catalyst_type": "data readout", "expected_date": "2027-03-15",
                   "date_confidence": "estimated", "is_curated": 0})
    assert got["basis"] == "registry" and got["day"] is None
    assert got["window"] == ["2027-03-15", "2027-07-13"]
    assert "registry estimate" in got["label"] and "2027-03-15" not in got["label"]


def test_a_month_only_registry_date_opens_on_its_first_day():
    assert D.registry_window("2027-03") == ("2027-03-01", "2027-07-29")


def test_the_company_period_and_the_agency_day_say_who_set_them():
    company = D.basis({"catalyst_type": "data readout", "expected_date": "2027-03-15",
                       "guided_date": "2027-12-31", "guided_confidence": "half",
                       "guided_basis": "company"})
    assert company["basis"] == "company" and company["window"] == ["2027-07-01", "2027-12-31"]
    assert company["label"] == "H2 2027 (company)"
    pdufa = D.basis({"catalyst_type": "PDUFA", "expected_date": "2027-01-15",
                     "date_confidence": "confirmed", "is_curated": 1})
    assert pdufa["basis"] == "agency" and pdufa["day"] == "2027-01-15"
    congress = D.basis({"catalyst_type": "data readout", "expected_date": "2026-11-01",
                        "guided_date": "2026-12-13", "guided_confidence": "confirmed",
                        "guided_basis": "congress"})
    assert congress["basis"] == "agency" and congress["set_by"] == "congress"


def test_a_completed_study_owes_its_result_within_120_days():
    assert D.result_due_by("2026-10-26") == "2027-02-23"
    got = D.basis({"catalyst_type": "data readout", "expected_date": "2026-10-26",
                   "result_due_by": "2027-02-23", "timing_checked_on": "2026-12-11"})
    assert got["label"].startswith("result due by 2027-02-23")


def test_no_timing_given_says_when_it_was_checked():
    got = D.basis({"catalyst_type": "data readout", "expected_date": "2027-05-01",
                   "timing_checked_on": "2026-12-11"})
    assert got["label"].endswith("no timing given, checked on 2026-12-11")


# --- the checks a statement passes --------------------------------------------------

STUDY = {"id": 1087, "nct_id": "NCT06544499", "acronym": "advance NEXT", "phase": "Phase 3",
         "names": [], "drugs": ["Vyvgart", "efgartigimod alfa-fcab"],
         "trial_title": "Efgartigimod IV in primary ITP", "title": "Phase 3, Vyvgart"}
OTHER = {"id": 1092, "nct_id": "NCT04280718", "acronym": "ADHERE+", "phase": "Phase 2",
         "names": ["ADHERE+"], "drugs": ["Vyvgart", "efgartigimod alfa-fcab"],
         "trial_title": "ADHERE+", "title": "Phase 2, Vyvgart"}
ITEMS = [STUDY, OTHER]
BY_ID = {s["id"]: s for s in ITEMS}
QUOTE = ("Topline results from Phase 3 ADVANCE-NEXT study in primary ITP expected in "
         "first half of 2027")
DOC = {"key": "k", "url": "https://sec.gov/x", "date": "2026-10-30",
       "kind": "6-K exhibit", "text": f"Highlights. {QUOTE}. Other news."}
TODAY = dt.date(2026, 12, 11)


def _item(**kw):
    return {"catalyst_id": 1087, "event": "topline", "period": "first half of 2027",
            "quote": QUOTE, **kw}


def test_a_statement_naming_its_study_passes():
    got = T.check(_item(), DOC, BY_ID, ITEMS, TODAY)
    assert got["status"] == "written" and got["study"] is STUDY
    assert (got["guided_date"], got["width"], got["basis"]) == ("2027-06-30", "half", "company")


def test_a_sentence_not_in_the_document_is_held():
    got = T.check(_item(quote=QUOTE + " and beyond"), DOC, BY_ID, ITEMS, TODAY)
    assert got["status"] == "held" and "word for word" in got["reason"]


def test_a_period_that_ended_before_the_document_is_a_result_already_out():
    doc = {**DOC, "text": "Topline results from ADVANCE-NEXT in Q3 2026 were positive."}
    got = T.check(_item(period="Q3 2026", quote="Topline results from ADVANCE-NEXT in "
                        "Q3 2026 were positive."), doc, BY_ID, ITEMS, TODAY)
    assert got["status"] == "nil"


def test_a_drug_with_several_studies_and_no_name_is_held():
    quote = "Vyvgart data expected in 2027"
    doc = {**DOC, "text": quote}
    got = T.check(_item(catalyst_id=0, period="2027", quote=quote), doc, BY_ID,
                  [STUDY, {**OTHER, "phase": "Phase 3"}], TODAY)
    assert got["status"] == "held" and "does not say which" in got["reason"]


def test_an_interim_is_held_for_a_person():
    got = T.check(_item(event="interim"), DOC, BY_ID, ITEMS, TODAY)
    assert got["status"] == "held" and "interim" in got["reason"]


def test_a_pipeline_table_row_takes_the_year_printed_above_it():
    text = "Upcoming newsflow 2026 • Other drug (FOO) 2027 • Vyvgart ITP (ADVANCE-NEXT) • Bar (BAZ)"
    doc = {**DOC, "text": text}
    got = T.check(_item(period="2027", quote="Vyvgart ITP (ADVANCE-NEXT)"), doc, BY_ID,
                  ITEMS, TODAY)
    assert got["status"] == "written" and got["heading"] and got["guided_date"] == "2027-12-31"
    wrong = T.check(_item(period="2026", quote="Vyvgart ITP (ADVANCE-NEXT)"), doc, BY_ID,
                    ITEMS, TODAY)
    assert wrong["status"] == "held"


def test_a_congress_day_counts_only_inside_that_congress(tmp_path):
    (tmp_path / T.CONGRESSES).write_text(
        "congress,year,start,end,city,source_url,read_on,note\n"
        "ASH,2026,2026-12-12,2026-12-15,New Orleans,https://x,2026-12-11,\n")
    quote = "ADVANCE-NEXT results will be presented at ASH on December 13, 2026."
    doc = {**DOC, "text": quote}
    got = T.check(_item(event="congress", period="on December 13, 2026", quote=quote), doc,
                  BY_ID, ITEMS, TODAY, root=tmp_path)
    assert got["status"] == "written" and got["basis"] == "congress"
    late = quote.replace("13", "20")
    held = T.check(_item(event="congress", period="on December 20, 2026", quote=late),
                   {**DOC, "text": late}, BY_ID, ITEMS, TODAY, root=tmp_path)
    assert held["status"] == "held"


def test_the_second_read_must_state_the_same_period():
    first = {"guided_date": "2027-06-30", "width": "half"}
    assert T.agrees(first, {"stated": True, "period": "1H 2027"}, DOC_DAY)
    assert not T.agrees(first, {"stated": True, "period": "mid-2027"}, DOC_DAY)
    assert not T.agrees(first, {"stated": False, "period": ""}, DOC_DAY)


# --- the register and the book --------------------------------------------------------

def _book(tmp_path):
    path = str(tmp_path / "book.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'ARGX', 'argenx')")
    conn.execute("INSERT INTO trials (nct_id, phase, primary_completion_date,"
                 " primary_completion_type, acronym) VALUES"
                 " ('NCT06544499', 'Phase 3', '2027-03-01', 'estimated', 'advance NEXT'),"
                 " ('NCT07000001', 'Phase 3', '2026-10-26', 'actual', 'DONE')")
    for cid, nct, day in ((1, "NCT06544499", "2027-03-01"), (2, "NCT07000001", "2026-10-26")):
        conn.execute("INSERT INTO catalysts (id, company_id, catalyst_type, expected_date,"
                     " date_confidence, title, description, is_curated, status) VALUES"
                     " (?, 1, 'data readout', ?, 'estimated', 'Phase 3', ?, 0, 'pending')",
                     (cid, day, nct))
    conn.commit()
    return conn


def _register(tmp_path, *rows):
    (tmp_path / T.REGISTER).write_text(",".join(T.FIELDS) + "\n")
    for r in rows:
        T.append(r, tmp_path)


ROW = {"ticker": "ARGX", "nct_id": "NCT06544499", "guided_date": "2027-06-30",
       "width": "half", "basis": "company", "event": "topline", "period": "first half of 2027",
       "quote": QUOTE, "source_url": "https://sec.gov/x", "source_date": "2026-10-30",
       "read_on": "2026-12-11", "second_read": "1H 2027", "note": ""}


def test_the_register_dates_the_readout_and_opens_the_window(tmp_path):
    conn = _book(tmp_path)
    _register(tmp_path, ROW, {**ROW, "nct_id": "NCT07000001", "guided_date": "",
                              "width": "", "basis": "none", "note": "no timing stated"})
    got = T.apply_register(conn, tmp_path, TODAY)
    assert got["guided"] == 1 and got["checked"] == 1 and got["ncts"] == {"NCT06544499"}
    dated = dict(conn.execute("SELECT * FROM catalysts WHERE id = 1").fetchone())
    assert (dated["guided_date"], dated["guided_confidence"], dated["guided_basis"]) == \
        ("2027-06-30", "half", "company")
    assert dated["expected_date"] == "2027-03-01"          # the registry's stays beside it
    assert QUOTE in dated["guided_note"]
    done = dict(conn.execute("SELECT * FROM catalysts WHERE id = 2").fetchone())
    assert done["timing_checked_on"] == "2026-12-11" and done["guided_date"] is None
    assert done["result_due_by"] == "2027-02-23"
    assert T.window_companies(conn, TODAY) == ["ARGX"]
    again = T.apply_register(conn, tmp_path, TODAY)
    assert again["guided"] == 0 and again["checked"] == 0 and again["windows"] == 0


def test_the_newest_statement_wins_and_a_row_is_appended_once(tmp_path):
    _register(tmp_path, ROW, ROW, {**ROW, "guided_date": "2027-12-31",
                                   "source_date": "2026-11-20", "source_url": "https://y"})
    assert len(T.register_rows(tmp_path)) == 2
    assert T.effective(T.register_rows(tmp_path))["NCT06544499"]["dated"]["guided_date"] == \
        "2027-12-31"


def test_rows_the_mac_wrote_travel_to_the_published_register(tmp_path):
    conn = _book(tmp_path)
    conn.execute("INSERT INTO readout_timing (read_key, ticker, nct_id, status, row_json,"
                 " read_at) VALUES ('k1', 'ARGX', 'NCT06544499', 'written', ?, 'now')",
                 (json.dumps(ROW),))
    rows = [r for r in one_writer.registers(conn) if r["register"] == "readout_timing.csv"]
    assert len(rows) == 1
    folder = tmp_path / "mac"
    folder.mkdir()
    (folder / "local_registers.ndjson").write_text("\n".join(json.dumps(r) for r in rows))
    published = tmp_path / "published"
    published.mkdir()
    (published / T.REGISTER).write_text(",".join(T.FIELDS) + "\n")
    got = one_writer.apply(conn, folder, root=published)
    assert got["registers"] == 1
    assert T.register_rows(published)[0]["guided_date"] == "2027-06-30"
    assert one_writer.apply(conn, folder, root=published)["registers"] == 0


def test_the_committed_register_parses_and_every_dated_row_is_quoted():
    for r in T.register_rows():
        assert r["nct_id"].startswith("NCT") and r["read_on"]
        if r["basis"] != "none":
            assert D.parse_period(r["period"], dt.date.fromisoformat(r["source_date"][:10])) \
                == (r["guided_date"], r["width"]) or "table heading" in (r["note"] or "")
            assert r["quote"] and r["source_url"].startswith(("http", "edgar:"))
            assert r["second_read"]


def test_the_congress_register_is_dated():
    for c in T.congresses():
        assert c["start"] <= c["end"] and c["source_url"].startswith("http")


def test_the_catalysts_tab_prints_a_registry_estimate_as_a_window():
    import sys
    sys.path.insert(0, str(db.BACKEND_DIR.parent / "frontend"))
    import catalysts_view as V
    w = D.basis({"catalyst_type": "data readout", "expected_date": "2027-03-15",
                 "date_confidence": "estimated", "is_curated": 0})
    text, _flag = V.date_text({"d": dt.date(2027, 3, 15), "when": w})
    assert text == "est. Mar to Jul 2027"
    due = D.basis({"catalyst_type": "data readout", "expected_date": "2026-10-26",
                   "result_due_by": "2027-02-23"})
    assert V.date_text({"d": dt.date(2026, 10, 26), "when": due})[0] == "due by 23 Feb"
    pdufa = D.basis({"catalyst_type": "PDUFA", "expected_date": "2027-01-15",
                     "date_confidence": "confirmed", "is_curated": 1})
    assert V.date_text({"d": dt.date(2027, 1, 15), "when": pdufa})[0] == "15 Jan 2027 agency"
    assert V.date_text({"d": dt.date(2027, 3, 15)})[0] == "est. Mar 2027"   # an older payload


def test_a_cohort_an_update_or_another_clause_does_not_date_the_study():
    pep = {"nct_id": "NCT06667453", "acronym": "FREEDOM2-DM1", "names": ["FREEDOM2-DM1"],
           "drugs": ["PGN-EDODM1"], "phase": "Phase 2"}
    assert "cohort" in T.quote_hold("Results from 12.5 mg/kg FREEDOM2-DM1 cohort expected "
                                    "in 1H 2027", "1H 2027", pep)
    rocket = {**pep, "names": [], "acronym": "", "drugs": ["RP-A501"]}
    assert T.quote_hold("MID-2028 TOPLINE TARGET Primary efficacy readout from pivotal "
                        "Cohort 4", "MID-2028", rocket) is None
    alpha = {**pep, "acronym": "ALPHA3", "names": ["ALPHA3"]}
    assert "update" in T.quote_hold("Next ALPHA3 Clinical Update Anticipated in Mid-2027",
                                    "Mid-2027", alpha)
    kysa = {**pep, "acronym": "KYSA-6", "names": ["KYSA-6"], "phase": "Phase 2/3"}
    assert T.quote_hold("Enrollment in KYSA-6 Phase 3 trial expected to be completed in "
                        "mid-2027; longer-term follow-up Phase 2 topline data expected in "
                        "Q3 2026", "Q3 2026", kysa)
    assert D.parse_period("in November, 2026") == ("2026-11-30", "month")


def test_a_date_held_to_the_month_or_the_year_is_read_as_its_period():
    got = D.basis({"catalyst_type": "data readout", "expected_date": "2026-10-15",
                   "guided_date": "2027-03", "guided_confidence": "company guidance"})
    assert got["basis"] == "company" and got["window"] == ["2027-03-01", "2027-03-31"]
    assert D.basis({"catalyst_type": "data readout", "expected_date": "2027"})["window"][0] \
        == "2027-01-01"


# --- the book stays free while the reader reads -----------------------------------------

TIMED = f"Pipeline. {QUOTE} (NCT06544499). Other programmes continue."


def _two_companies(tmp_path):
    """ARGX with two documents that date its study, and a second company read after it."""
    conn = _book(tmp_path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (2, 'BBBB', 'Bbbb Bio')")
    conn.execute("INSERT INTO trials (nct_id, phase, primary_completion_date,"
                 " primary_completion_type, acronym) VALUES"
                 " ('NCT07000002', 'Phase 3', '2027-05-01', 'estimated', 'BRAVO-ONE')")
    conn.execute("INSERT INTO catalysts (id, company_id, catalyst_type, expected_date,"
                 " date_confidence, title, description, is_curated, status) VALUES"
                 " (3, 2, 'data readout', '2027-05-01', 'estimated', 'Phase 3',"
                 " 'NCT07000002', 0, 'pending')")
    for cid, acc, form, day, section, text in (
            (1, "A-1", "10-Q", "2026-11-01", "mdna", TIMED),
            (1, "A-2", "8-K", "2026-11-20", "exhibit", TIMED),
            (2, "B-1", "10-Q", "2026-11-05", "mdna",
             "Topline results from BRAVO-ONE (NCT07000002) are expected in 2028.")):
        conn.execute("INSERT INTO filing_sections (company_id, accession, form_type, filed_date,"
                     " section, char_count, text) VALUES (?, ?, ?, ?, ?, ?, ?)",
                     (cid, acc, form, day, section, len(text), text))
    conn.commit()
    return conn


def test_no_page_or_model_is_asked_while_the_reader_holds_the_book(tmp_path):
    """2026-12-25: the reader wrote each document's ledger row as it went and committed
    once a company, so the company's first document took the book's write lock and held it
    through every later read: ABBV's 27 documents for four and a half minutes, and the
    editor's save at 10:29:19 waited its 30 seconds and answered 500. Each read is now made
    with the book free, and the company's rows go in together at its end."""
    from lockcheck import free
    conn = _two_companies(tmp_path)
    path = str(tmp_path / "book.db")
    _register(tmp_path)
    seen = []

    def complete(system, user, max_tokens=1024, schema=None, **_):
        seen.append(("model", free(path)))
        items = ([{"catalyst_id": 1, "event": "topline", "period": "first half of 2027",
                   "quote": QUOTE}] if "ARGX" in user else [])
        return json.dumps({"items": items})

    def ask(system, user, schema):
        seen.append(("second read", free(path)))
        return json.dumps({"stated": True, "period": "first half of 2027", "quote": QUOTE})

    got = T.extract(path, today=TODAY, complete=complete, ask=ask, fetch=lambda url: "",
                    root=tmp_path)
    assert got["docs"] == 3 and not got["errors"]
    assert [kind for kind, _ in seen].count("model") == 3
    assert all(ok for _, ok in seen), seen
    # Everything read is on file, as before.
    assert conn.execute("SELECT COUNT(*) FROM readout_timing_docs").fetchone()[0] == 3
    dated = conn.execute("SELECT status, read_at FROM readout_timing WHERE ticker = 'ARGX'"
                         " AND nct_id = 'NCT06544499'").fetchall()
    assert len(dated) == 2 and all(r["status"] == "written" and r["read_at"] for r in dated)
    checked = conn.execute("SELECT COUNT(*) FROM readout_timing WHERE event = 'none'"
                           " AND nct_id IN ('NCT07000001', 'NCT07000002')").fetchone()[0]
    assert checked == 2
    assert {r["nct_id"] for r in T.register_rows(tmp_path) if r["basis"] == "company"} == \
        {"NCT06544499"}
    assert free(path)


# --- the same words to the model in every process ---------------------------------------

# One process's reading of one document, with stand-ins for the two models that keep what
# each was asked and the cache's keys for it (read_log.keys).
_READ = """
import datetime as dt, json, sys
import db, read_log, readout_timing as T
path, quote, text = sys.argv[1:4]
conn = db.get_connection(path)
asked = []

def complete(system, user, max_tokens=1024, schema=None, **_):
    asked.append([user, *read_log.keys(system, user, schema)])
    return json.dumps({"items": [{"catalyst_id": 1, "event": "topline",
                                  "period": "first half of 2027", "quote": quote}]})

def ask(system, user, schema):
    asked.append([user, *read_log.keys(system, user, schema)])
    return json.dumps({"stated": True, "period": "first half of 2027", "quote": quote})

doc = {"key": "k", "url": "https://sec.gov/x", "date": "2026-10-30", "kind": "6-K exhibit",
       "text": text}
got = T.read_company(conn, {"id": 1, "ticker": "ARGX", "name": "argenx"},
                     dt.date(2026, 12, 11), complete, ask, force=True, docs=[doc])
names = [r[0] for r in conn.execute("SELECT internal_code FROM asset_aliases")]
print(json.dumps({"asked": asked, "rows": len(got["rows"]),
                  "a_set": list({"Vyvgart", "efgartigimod alfa-fcab", "ARGX-113", *names})}))
"""


def test_the_reader_asks_the_same_words_in_every_process(tmp_path):
    """The model cache (read_log) answers only a prompt it has seen word for word. A
    study's drug names were listed from a set, whose order follows the process's string
    hashing, so on 2026-12-26 a rerun of the evaluation on a book holding the first run's
    replies asked the model again for 21 first reads and 30 second reads. The reader runs
    here in four processes hashed differently, over a study with five names."""
    conn = _book(tmp_path)
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name,"
                 " internal_code) VALUES (10, 1, 'Vyvgart', 'efgartigimod alfa-fcab',"
                 " 'ARGX-113')")
    conn.executemany("INSERT INTO asset_aliases (internal_code, asset_id) VALUES (?, 10)",
                     [("efgartigimod PH20 SC",), ("Vyvgart Hytrulo",)])
    conn.execute("UPDATE trials SET asset_id = 10 WHERE nct_id = 'NCT06544499'")
    conn.commit()
    conn.close()
    runs = []
    for seed in ("1", "2", "3", "4"):
        book = tmp_path / f"book-{seed}.db"
        shutil.copy(tmp_path / "book.db", book)
        out = subprocess.run([sys.executable, "-c", _READ, str(book), QUOTE, TIMED],
                             cwd=db.BACKEND_DIR, capture_output=True, text=True, timeout=300,
                             env={**os.environ, "PYTHONHASHSEED": seed})
        assert out.returncode == 0, out.stderr[-2000:]
        runs.append(json.loads(out.stdout.strip().splitlines()[-1]))
    # The four hashed strings differently: a set of the five names came out in more than
    # one order, as the drug list used to.
    assert len({tuple(r["a_set"]) for r in runs}) > 1
    assert runs[0]["rows"] == 1 and len(runs[0]["asked"]) == 2   # both reads were asked
    (first, *_), (second, *_) = runs[0]["asked"]
    drugs = "Vyvgart, efgartigimod alfa-fcab, ARGX-113, Vyvgart Hytrulo, efgartigimod PH20 SC"
    assert f"| drug: {drugs} |" in first
    assert f"\nDrug: {drugs}\n" in second
    for r in runs[1:]:
        assert r["asked"] == runs[0]["asked"]


# --- across the morning swap ------------------------------------------------------------

LATER = "Topline results from BRAVO-ONE (NCT07000002) are expected in the second half of 2027."


def _read_once(path):
    """The Mac's book after a reading pass: ARGX's two documents and BBBB's one read, the
    ARGX study dated from them, the other two checked, all in the register in ``path``."""
    conn = _two_companies(path)
    _register(path)

    def complete(system, user, max_tokens=1024, schema=None, **_):
        items = ([{"catalyst_id": 1, "event": "topline", "period": "first half of 2027",
                   "quote": QUOTE}] if "ARGX" in user else [])
        return json.dumps({"items": items})

    def ask(system, user, schema):
        return json.dumps({"stated": True, "period": "first half of 2027", "quote": QUOTE})

    assert T.extract(str(path / "book.db"), today=TODAY, complete=complete, ask=ask,
                     fetch=lambda url: "", root=path)["docs"] == 3
    return conn


def _published(path):
    """The book the scheduled run publishes: the same companies and documents, none of
    them read, and one document filed since."""
    conn = _two_companies(path)
    conn.execute("INSERT INTO filing_sections (company_id, accession, form_type, filed_date,"
                 " section, char_count, text) VALUES (2, 'B-2', '8-K', '2026-12-01',"
                 " 'exhibit', ?, ?)", (len(LATER), LATER))
    conn.commit()
    return conn


def _timing_rows(conn):
    return [r for r in one_writer.registers(conn) if r["register"] == "readout_timing.csv"]


def test_the_swap_carries_what_the_mac_read_so_the_next_pass_reads_only_what_is_new(tmp_path):
    """The published book is built by a run that reads no timing, so it arrived with none
    of it read. On 2026-12-25 the first pass after each swap read the Mac's 40 documents
    again (ABBV's 27 and ALLO's 13, at 08:25 and again at 10:26, about 20 model calls
    each time), every company after them waited, the statements stopped travelling up,
    and the dates the Mac had read were off the book until a pass put them back."""
    import shutil
    mac_dir, new_dir, bare_dir = tmp_path / "mac", tmp_path / "new", tmp_path / "bare"
    for d in (mac_dir, new_dir, bare_dir):
        d.mkdir()
    mac = _read_once(mac_dir)
    new, bare = _published(new_dir), _published(bare_dir)   # bare: swapped in, nothing carried
    shutil.copy(mac_dir / T.REGISTER, bare_dir / T.REGISTER)

    got = T.carry(mac, new, root=mac_dir, today=TODAY)
    new.commit()
    assert (got["docs"], got["statements"]) == (3, 4)
    # The statements travel up again, as they did from the Mac's own book.
    assert len(_timing_rows(new)) == len(_timing_rows(mac)) == 4 and not _timing_rows(bare)
    # The Mac's stated date is back on the readout at the swap, not at the next pass.
    assert got["guided"] == 1
    date = "SELECT guided_date, guided_basis FROM catalysts WHERE id = 1"
    assert tuple(new.execute(date).fetchone()) == ("2027-06-30", "company")
    assert bare.execute(date).fetchone()["guided_date"] is None

    asked = {"new": [], "bare": []}

    def counting(name):
        def complete(system, user, max_tokens=1024, schema=None, **_):
            asked[name].append(user)
            return json.dumps({"items": []})
        return complete

    def no_second_read(system, user, schema):
        raise AssertionError("nothing is stated, so nothing is read twice")

    after = T.extract(str(new_dir / "book.db"), today=TODAY, complete=counting("new"),
                      ask=no_second_read, fetch=lambda url: "", root=mac_dir)
    before = T.extract(str(bare_dir / "book.db"), today=TODAY, complete=counting("bare"),
                       ask=no_second_read, fetch=lambda url: "", root=bare_dir)
    assert before["docs"] == 4 and len(asked["bare"]) == 4          # all read again
    assert after["docs"] == 1 and len(asked["new"]) == 1            # only the new filing
    assert "edgar:B-2" in asked["new"][0]


def test_a_row_the_new_book_holds_stays_and_a_second_carry_adds_nothing(tmp_path):
    mac_dir, new_dir = tmp_path / "mac", tmp_path / "new"
    mac_dir.mkdir()
    new_dir.mkdir()
    mac = _read_once(mac_dir)
    new = _published(new_dir)
    key = mac.execute("SELECT doc_key FROM readout_timing_docs WHERE ticker = 'BBBB'"
                      ).fetchone()["doc_key"]
    new.execute("INSERT INTO readout_timing_docs (doc_key, ticker, source_url, source_date,"
                " kind, items, read_at) VALUES (?, 'BBBB', 'edgar:B-1', '2026-11-05',"
                " '10-Q mdna', 9, 'the new book')", (key,))
    first = T.carry(mac, new, root=mac_dir, today=TODAY)
    assert first["docs"] == 2                                        # the third it held
    assert new.execute("SELECT items, read_at FROM readout_timing_docs WHERE doc_key = ?",
                       (key,)).fetchone()["read_at"] == "the new book"
    again = T.carry(mac, new, root=mac_dir, today=TODAY)
    assert {k: again[k] for k in ("docs", "statements", "guided", "checked")} == \
        {"docs": 0, "statements": 0, "guided": 0, "checked": 0}


def test_a_book_without_the_reading_tables_carries_nothing_and_fails_nothing(tmp_path):
    import sqlite3
    old = sqlite3.connect(str(tmp_path / "old.db"))          # no migrations at all
    new = _published(tmp_path)
    got = T.carry(old, new, root=tmp_path, today=TODAY)
    assert (got["docs"], got["statements"]) == (0, 0)
    assert "no such table" in got["docs_error"] and "no such table" in got["statements_error"]
    assert new.execute("SELECT COUNT(*) FROM readout_timing_docs").fetchone()[0] == 0
