"""What to watch: the dates no catalyst row holds (watch_dates.py), and where each event
stands on the one list behind Key insights, Catalysts and Universe (event_calendar.py)."""
import datetime as dt

import pytest

import event_calendar as EC
import watch_dates as W

TODAY = dt.date(2026, 12, 23)


@pytest.fixture(autouse=True)
def _no_registers(monkeypatch, tmp_path):
    """The committed registers are data that changes; a test that wants a row writes one."""
    for name in ("PARTNERS", "NO_FEED"):
        monkeypatch.setattr(W, name, tmp_path / "none.csv")
    monkeypatch.setattr(W, "deals", lambda *a, **k: [])


@pytest.fixture
def book(tmp_path):
    import db
    path = str(tmp_path / "w.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'JNJ', 'Johnson & Johnson'),"
                 " (2, 'BMY', 'Bristol Myers Squibb')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                 " VALUES (1, 1, 'Milvexian', 0), (2, 2, 'Cobenfy', 1)")
    conn.commit()
    yield path, conn
    conn.close()


def _catalyst(conn, ident, company, asset, date, title, kind="data readout", status="pending",
              guided=None, width=None, basis=None, conf="day", due=None):
    conn.execute(
        "INSERT INTO catalysts (id, company_id, asset_id, catalyst_type, expected_date,"
        " date_confidence, title, status, is_curated, guided_date, guided_confidence,"
        " guided_basis, source_url, result_due_by)"
        " VALUES (?,?,?,?,?,?,?,?,0,?,?,?,?,?)",
        (ident, company, asset, kind, date, conf, title, status, guided, width, basis,
         f"https://clinicaltrials.gov/study/NCT0000000{ident}", due))
    conn.commit()


def _own(rows):
    return [r for r in rows if r.get("scope") != "all"]


# --- the dates themselves ----------------------------------------------------------------
@pytest.mark.parametrize("today, due, quarter", [
    # 14 February 2027 is a Sunday and the 15th is Presidents' Day.
    (dt.date(2026, 12, 23), "2027-02-16", "Q4 2026"),
    (dt.date(2027, 2, 16), "2027-02-16", "Q4 2026"),
    (dt.date(2027, 2, 17), "2027-05-17", "Q1 2027"),        # 15 May is a Saturday
    (dt.date(2026, 11, 1), "2026-11-16", "Q3 2026"),        # 14 November is a Saturday
    (dt.date(2025, 7, 1), "2025-08-14", "Q2 2025"),
])
def test_the_13f_deadline_is_45_days_on_or_the_next_business_day(today, due, quarter):
    row = W.holders_due(today)
    assert row["date"] == due and quarter in row["what"]
    assert row["firm"] == W.RULE and row["scope"] == "all"


def test_a_deal_carries_its_end_date_or_says_it_has_none(monkeypatch):
    monkeypatch.undo()
    pending = [
        {"acquirer": "AZN", "asset": "a", "target": "Rhythm", "announced": "2026-12-14",
         "terms": "$128 a share", "target_cik": "1649904",
         "basis": "Rhythm 8-K 0001104659-26-137100 (filed 2026-12-15). End date 2027-06-14, with"},
        {"acquirer": "AZN", "asset": "b", "target": "Rhythm", "announced": "2026-12-14",
         "terms": "$128 a share", "target_cik": "1649904", "basis": "End date 2027-06-14"},
        {"acquirer": "BMY", "asset": "c", "target": "Halia", "announced": "2026-12-10",
         "terms": "$1.8 billion", "target_cik": "",
         "basis": "release (https://example.test/halia; read there)"}]
    bids = [{"target": "LNTH", "acquirer": "Curium", "announced": "2026-08-03",
             "terms": "$102.50 a share", "expected_close": "in the first half of 2027"}]
    end, none, bid = W.deals(pending=pending, takeovers=bids)      # one row a deal
    assert end["date"] == "2027-06-14" and "walk away" in end["why"]
    assert end["source_url"].endswith("/1649904/000110465926137100")
    assert none["date"] is None and "No closing date is stated" in none["why"]
    assert none["source_url"] == "https://example.test/halia"
    assert bid["window"] == ["2027-01-01", "2027-06-30"] and bid["firm"] == W.COMPANY_PERIOD
    assert [r["ticker"] for r in W.deals("bmy", pending, bids)] == ["BMY"]


def test_an_officer_is_listed_only_where_the_filing_gives_the_day(book):
    _path, conn = book
    rows = [("Chief financial", "departure", "He will step down as Chief Financial Officer, "
             "effective on March&#160;1, 2027 (the \"Transition Date\")."),
            ("Chief financial", "departure", "The same, effective March 1, 2027."),
            ("Chief executive", "departure", "She resigned effective immediately."),
            ("Chief legal", "departure", "Effective December 1, 2026, he left.")]
    for i, (role, kind, text) in enumerate(rows):
        conn.execute("INSERT INTO leadership_changes (company_id, accession, filed_date, role,"
                     " kind, evidence, url) VALUES (2, ?, '2026-11-23', ?, ?, ?, 'https://x.test')",
                     (f"a{i}", role, kind, text))
    (row,) = W.officers(conn, TODAY)
    assert (row["date"], row["what"], row["ticker"]) == (
        "2027-03-01", "Chief financial officer steps down", "BMY")


def test_a_routine_form_renewal_is_not_a_policy_date(book):
    _path, conn = book
    for i, title in enumerate(("Agency Information Collection Activities; Submission",
                               "Medicare Program; Contract Year 2028")):
        conn.execute("INSERT INTO policy_items (lane, document_number, title, published_on,"
                     " comments_close_on, url) VALUES ('cms_ira', ?, ?, '2026-11-25',"
                     " '2027-01-19', 'https://x.test')", (str(i), title))
    (row,) = W.policy(conn, TODAY)
    assert row["what"] == "Comments close: Medicare Program; Contract Year 2028"


def test_a_row_with_no_feed_needs_a_source_and_says_when_it_was_last_checked(tmp_path):
    path = tmp_path / "w.csv"
    path.write_text(
        "# notes\nticker,signal,kind,date,width,firm,what,why,source_url,checked_on,review_by,"
        "outcome,happened_on,reviewed\n"
        "BMY,Management,conference,2027-01-11,day,firm day,Presents,why,https://x.test,"
        "2026-12-23,2027-01-15,,,\n"
        "BMY,Management,conference,2027-01-12,day,firm day,No source,,,2026-12-23,,,,\n"
        ",Deals and policy,policy,2026-12-18,day,firm day,List due,,https://x.test,2026-12-01,"
        "2026-12-20,,,no\n"
        ",Deals and policy,policy,2026-12-18,day,firm day,List out,,https://x.test,2026-12-22,"
        "2027-01-20,published,2026-12-22,\n")
    fine, stale, done = W.no_feed(TODAY, path)
    assert "unchecked_since" not in fine and fine["ticker"] == "BMY"
    assert stale["unchecked_since"] == "2026-12-01" and stale["unreviewed"] is True
    assert stale["scope"] == "all"
    assert (done["status"], done["outcome"], done["landed_on"]) == (
        "landed", "published", "2026-12-22")


# --- where an event stands ---------------------------------------------------------------
def test_a_partners_study_is_on_both_lists_and_marked_as_the_owners(book, monkeypatch, tmp_path):
    path, conn = book
    links = tmp_path / "p.csv"
    links.write_text("ticker,owner,asset,source\nBMY,JNJ,milvexian,https://x.test\n")
    monkeypatch.setattr(W, "PARTNERS", links)
    _catalyst(conn, 1, 1, 1, "2026-12-08", "Phase 3, Milvexian Versus Apixaban",
              guided="2027-03-31", width="quarter", basis="company")
    (mine,) = _own(EC.for_company(path, "BMY", today=TODAY)["events"])
    assert mine["owner"] == "JNJ" and mine["firm"] == W.COMPANY_PERIOD
    assert mine["window"] == ["2027-01-01", "2027-03-31"]
    (theirs,) = _own(EC.for_company(path, "JNJ", today=TODAY)["events"])
    assert "owner" not in theirs
    # And one row on the universe list, the owner first.
    (one,) = _own(EC.for_universe(path, 30, TODAY)["events"])
    assert one["tickers"] == ["JNJ", "BMY"] and "owner" not in one
    # The link moves no economics: nothing is written to the assumptions.
    assert conn.execute("SELECT COUNT(*) FROM assumptions").fetchone()[0] == 0


def test_a_passed_date_with_no_result_is_due_and_never_ahead(book):
    path, conn = book
    _catalyst(conn, 1, 2, 2, "2026-12-14", "Phase 3, Cobenfy")
    _catalyst(conn, 2, 2, 2, "2026-12", "Phase 2, Cobenfy", conf="month")     # not over yet
    _catalyst(conn, 3, 2, 2, "2026-06-01", "Phase 2, Cobenfy")                # long past
    out = EC.for_company(path, "BMY", today=TODAY)
    assert [r["catalyst_id"] for r in out["due"]] == [1]
    assert 1 not in [r.get("catalyst_id") for r in out["events"]]
    assert all(r["order"] >= TODAY.isoformat() for r in out["events"])


def _pulse(conn, headline, url="https://news.test/1", day="2026-12-14", kind="readout", company=1):
    cur = conn.execute("INSERT INTO pulse_items (pulse_date, kind, headline, url, published_at)"
                       " VALUES (?, ?, ?, ?, ?)", (day, kind, headline, url, day))
    conn.execute("INSERT INTO pulse_item_companies (item_id, company_id) VALUES (?, ?)",
                 (cur.lastrowid, company))
    conn.commit()


def test_a_result_only_the_pulse_carried_is_reported_and_sets_no_outcome(book):
    path, conn = book
    _catalyst(conn, 1, 1, 1, "2026-10-21", "Phase 3, Milvexian stroke study LIBREXIA-STROKE",
              guided="2026-12-31", width="quarter", basis="company")
    _catalyst(conn, 2, 1, 1, "2026-12-08", "Phase 3, Milvexian Versus Apixaban",
              guided="2027-03-31", width="quarter", basis="company")
    _pulse(conn, "Johnson & Johnson (JNJ): milvexian fails Phase 3 LIBREXIA-Stroke")
    out = EC.for_company(path, "JNJ", today=TODAY)
    (story,) = out["reported"]
    assert story["catalyst_id"] == 1 and "nothing has been changed" in story["why"]
    # The study it names is that row and not a second one; its sibling is still ahead.
    assert [r["catalyst_id"] for r in _own(out["events"])] == [2]
    assert conn.execute("SELECT status FROM catalysts WHERE id = 1").fetchone()[0] == "pending"


def _resolve(conn, ident, outcome, day, status=None):
    conn.execute("INSERT INTO catalyst_resolutions (catalyst_id, outcome, event_date,"
                 " resolved_at, source, evidence, basis, automated, dedupe)"
                 " VALUES (?, ?, ?, ?, 'hand', 'https://x.test/r: the sentence', 'b', 0, ?)",
                 (ident, outcome, day, day, f"{ident}{outcome}"))
    conn.execute("UPDATE catalysts SET status = ? WHERE id = ?", (status or outcome, ident))
    conn.commit()


def test_a_settled_event_stays_a_week_with_its_outcome_then_goes(book):
    path, conn = book
    _catalyst(conn, 1, 1, 1, "2026-10-21", "Phase 3, Milvexian")
    _pulse(conn, "Johnson & Johnson (JNJ): milvexian fails Phase 3 stroke study", day="2026-12-18")
    _resolve(conn, 1, "missed", "2026-12-18")
    out = EC.for_company(path, "JNJ", today=TODAY)
    (row,) = out["landed"]
    assert (row["outcome"], row["source_url"]) == ("missed", "https://x.test/r")
    assert out["reported"] == [] and _own(out["events"]) == [] and out["due"] == []
    later = EC.for_company(path, "JNJ", today=TODAY + dt.timedelta(days=5))
    assert later["landed"] == []


def test_a_decision_entered_twice_is_not_ahead_once_it_has_landed(book):
    path, conn = book
    for ident in (1, 2):
        _catalyst(conn, ident, 2, 2, "2026-12-31", "Cobenfy decision", kind="regulatory decision")
    conn.execute("UPDATE catalysts SET source_url = 'https://sec.test/6k'")
    _resolve(conn, 1, "met", "2026-12-17")
    out = EC.for_company(path, "BMY", today=TODAY)
    assert out["landed"][0]["outcome"] == "approved" and _own(out["events"]) == []


# --- order, stakes and the universe ------------------------------------------------------
def test_a_period_longer_than_a_quarter_sorts_at_its_end(book):
    path, conn = book
    _catalyst(conn, 1, 2, 2, "2027-01-10", "Phase 3, Cobenfy", guided="2027-12-31",
              width="year", basis="company")
    _catalyst(conn, 2, 2, 2, "2027-03-11", "Cobenfy PDUFA", kind="PDUFA", conf="confirmed")
    out = EC.for_company(path, "BMY", today=TODAY)
    assert [r["catalyst_id"] for r in _own(out["events"])] == [2, 1]
    near = EC.for_universe(path, 90, TODAY)
    assert [r["catalyst_id"] for r in _own(near["events"])] == [2]


def test_the_stake_is_the_cached_read_and_a_cold_one_leaves_the_answer_uncached(book):
    path, conn = book
    _catalyst(conn, 1, 2, 2, "2027-01-10", "Phase 3, Cobenfy")
    conn.execute("INSERT INTO prices (company_id, as_of, close) VALUES (2, '2026-12-22', 50.0)")
    conn.commit()
    warm = EC.for_company(path, "BMY", today=TODAY, stakes_for=lambda t: {
        "priced": [{"id": 1, "per_share": 2.5, "p_gate": 0.6}]})
    assert _own(warm["events"])[0]["stake"]["pct_of_price"] == pytest.approx(0.05)
    assert warm["complete"] is True
    cold = EC.for_company(path, "BMY", today=TODAY, stakes_for=lambda t: None)
    assert "stake" not in _own(cold["events"])[0] and cold["complete"] is False


def test_an_unpriced_registry_estimate_is_counted_and_not_listed(book):
    path, conn = book
    _catalyst(conn, 1, 2, 2, "2027-01-05", "Phase 2, Cobenfy")
    _catalyst(conn, 2, 1, 1, "2027-01-21", "Milvexian PDUFA", kind="PDUFA", conf="confirmed")
    out = EC.for_universe(path, 30, TODAY)
    assert [r["catalyst_id"] for r in _own(out["events"])] == [2]
    assert [r["catalyst_id"] for r in out["quiet"]] == [1]
    assert out["busiest"] == [{"ticker": "JNJ", "name": "Johnson & Johnson", "events": 1,
                               "next": "2027-01-21"}]
