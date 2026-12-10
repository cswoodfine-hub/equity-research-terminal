"""Curated catalysts CRUD + calendar window, no network."""

import datetime as dt

import pytest

import catalysts
import db
import seed


def test_add_list_delete(tmp_path):
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)

    near = (dt.date.today() + dt.timedelta(days=30)).isoformat()
    far = (dt.date.today() + dt.timedelta(days=200)).isoformat()
    near_id = catalysts.add_catalyst(db_file, "LLY", "PDUFA", near, "Near PDUFA")
    catalysts.add_catalyst(db_file, "MRK", "data readout", far, "Far readout")

    # The 90-day calendar shows only the near catalyst.
    calendar = catalysts.list_catalysts(db_file, within_days=90)
    assert [c["ticker"] for c in calendar] == ["LLY"]
    assert calendar[0]["is_curated"] == 1 and calendar[0]["status"] == "pending"

    with pytest.raises(ValueError):
        catalysts.add_catalyst(db_file, "ZZZZ", "PDUFA", near, "bad ticker")

    assert catalysts.delete_catalyst(db_file, near_id) is True
    assert catalysts.list_catalysts(db_file, within_days=90) == []  # far one is beyond 90d


def _trial(conn, nct, ticker, phase, status, due, title="A study", asset_id=None,
           enrollment=None):
    cid = conn.execute("SELECT id FROM companies WHERE ticker=?", (ticker,)).fetchone()[0]
    conn.execute(
        "INSERT INTO trials (nct_id, sponsor_company_id, asset_id, title, phase,"
        " overall_status, primary_completion_date, enrollment) VALUES (?,?,?,?,?,?,?,?)",
        (nct, cid, asset_id, title, phase, status, due, enrollment))


def _seed_trials(db_file):
    db.init(db_file)
    seed.load_companies(db_file)
    soon = (dt.date.today() + dt.timedelta(days=120)).isoformat()
    late = (dt.date.today() + dt.timedelta(days=900)).isoformat()
    past = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    conn = db.get_connection(db_file)
    try:
        _trial(conn, "NCT_P3", "LLY", "Phase 3", "Recruiting", soon, "Tirzepatide study")
        _trial(conn, "NCT_P3B", "MRK", "Phase 3", "Active not recruiting", soon)
        _trial(conn, "NCT_P2", "LLY", "Phase 2", "Recruiting", soon)       # small phase 2
        _trial(conn, "NCT_STOP", "LLY", "Phase 3", "Terminated", soon)     # stopped
        _trial(conn, "NCT_FAR", "LLY", "Phase 3", "Recruiting", late)      # outside window
        _trial(conn, "NCT_PAST", "LLY", "Phase 3", "Recruiting", past)     # already due
        conn.commit()
    finally:
        conn.close()
    return soon


def test_derive_readouts_selects_only_live_phase_three_inside_the_window(tmp_path):
    """Two Phase 3s ahead and one already due are readouts; the small Phase 2, the
    terminated study and the one three years out are not. The calendar of what is
    coming shows the two ahead; the past one is held for the resolver."""
    db_file = tmp_path / "test.db"
    soon = _seed_trials(db_file)

    result = catalysts.derive_readouts(db_file)
    assert result["added"] == 3 and result["total"] == 3

    rows = catalysts.list_catalysts(db_file, within_days=365)
    assert {r["ticker"] for r in rows} == {"LLY", "MRK"}
    assert not any(r["source_url"].endswith("NCT_PAST") for r in rows)
    row = next(r for r in rows if r["ticker"] == "LLY")
    assert row["catalyst_type"] == "data readout"
    assert row["expected_date"] == soon
    assert row["is_curated"] == 0                      # derived, not the analyst's
    assert row["source_url"].endswith("NCT_P3")        # traceable to its trial


def test_derive_readouts_admits_a_large_phase_two_but_not_a_small_one(tmp_path):
    """Phase 2 is a catalyst only when the study is big enough to read as efficacy, not
    dose-finding. The threshold is enrolment, since the trial table has no size flag."""
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    soon = (dt.date.today() + dt.timedelta(days=120)).isoformat()
    big = catalysts.NOTABLE_MIN_ENROLLMENT
    conn = db.get_connection(db_file)
    try:
        _trial(conn, "NCT_BIG", "LLY", "Phase 2", "Recruiting", soon, enrollment=big)
        _trial(conn, "NCT_SMALL", "LLY", "Phase 2", "Recruiting", soon, enrollment=big - 1)
        _trial(conn, "NCT_23", "LLY", "Phase 2/3", "Recruiting", soon, enrollment=big)
        _trial(conn, "NCT_NULL", "LLY", "Phase 2", "Recruiting", soon)  # no size given
        conn.commit()
    finally:
        conn.close()

    catalysts.derive_readouts(db_file)
    urls = {r["source_url"] for r in catalysts.list_catalysts(db_file, within_days=365)}
    assert any(u.endswith("NCT_BIG") for u in urls)
    assert any(u.endswith("NCT_23") for u in urls)          # combined phase counts too
    assert not any(u.endswith("NCT_SMALL") for u in urls)   # below the enrolment floor
    assert not any(u.endswith("NCT_NULL") for u in urls)    # unknown size is not notable


def test_derive_readouts_is_idempotent_and_tracks_a_slip(tmp_path):
    db_file = tmp_path / "test.db"
    _seed_trials(db_file)
    catalysts.derive_readouts(db_file)

    # Re-running adds nothing: the registry URL is the row's identity.
    again = catalysts.derive_readouts(db_file)
    assert again["added"] == 0 and again["updated"] == 0

    slipped = (dt.date.today() + dt.timedelta(days=200)).isoformat()
    conn = db.get_connection(db_file)
    conn.execute("UPDATE trials SET primary_completion_date=? WHERE nct_id='NCT_P3'",
                 (slipped,))
    conn.commit()
    conn.close()

    assert catalysts.derive_readouts(db_file)["updated"] == 1
    rows = catalysts.list_catalysts(db_file, within_days=365)
    assert next(r for r in rows if r["ticker"] == "LLY")["expected_date"] == slipped


def test_a_readout_follows_its_study_to_the_company_that_holds_it(tmp_path):
    """Pombiliti's Phase 3 readout sat under Structure Therapeutics after the study had
    been filed there by mistake and gone back to BioMarin: the derivation updated the
    date and never the company."""
    db_file = tmp_path / "test.db"
    _seed_trials(db_file)
    catalysts.derive_readouts(db_file)
    conn = db.get_connection(db_file)
    mrk = conn.execute("SELECT id FROM companies WHERE ticker = 'MRK'").fetchone()[0]
    conn.execute("UPDATE trials SET sponsor_company_id = ? WHERE nct_id = 'NCT_P3'", (mrk,))
    conn.commit()
    conn.close()

    assert catalysts.derive_readouts(db_file)["updated"] == 1
    held = [r["ticker"] for r in catalysts.list_catalysts(db_file, within_days=365)
            if r["source_url"].endswith("NCT_P3")]
    assert held == ["MRK"]
    assert catalysts.derive_readouts(db_file)["updated"] == 0      # settled


def test_accepting_a_readout_protects_it_from_the_next_refresh(tmp_path):
    """The analyst's judgement outranks the derivation."""
    db_file = tmp_path / "test.db"
    _seed_trials(db_file)
    catalysts.derive_readouts(db_file)
    row = next(r for r in catalysts.list_catalysts(db_file, within_days=365)
               if r["ticker"] == "LLY")

    assert catalysts.accept_catalyst(db_file, row["id"]) is True
    assert catalysts.accept_catalyst(db_file, row["id"]) is False   # already curated

    # The trial stops, so the derivation would withdraw it. The accepted row stays.
    conn = db.get_connection(db_file)
    conn.execute("UPDATE trials SET overall_status='Terminated' WHERE nct_id='NCT_P3'")
    conn.commit()
    conn.close()

    catalysts.derive_readouts(db_file)
    kept = catalysts.list_catalysts(db_file, within_days=365)
    assert any(r["id"] == row["id"] for r in kept)


def test_a_trial_already_due_is_a_readout_awaiting_its_result(tmp_path):
    """The register used to begin at today, and a derived row was withdrawn the day
    after its date passed, so a trial that had completed before the book looked never
    became a catalyst and one that completed in its sight was deleted before a result
    could be matched to it. Now a past date inside the lookback is a pending row at
    that date, kept across runs, that only the resolver closes."""
    db_file = tmp_path / "test.db"
    _seed_trials(db_file)
    catalysts.derive_readouts(db_file)
    conn = db.get_connection(db_file)
    past = conn.execute("SELECT status, expected_date, is_curated FROM catalysts"
                        " WHERE source_url LIKE '%NCT_PAST'").fetchone()
    conn.close()
    expected = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    assert (past["status"], past["expected_date"], past["is_curated"]) == ("pending", expected, 0)

    again = catalysts.derive_readouts(db_file)
    assert again["withdrawn"] == 0 and again["added"] == 0      # kept, not withdrawn
    conn = db.get_connection(db_file)
    assert conn.execute("SELECT COUNT(*) FROM catalysts WHERE source_url LIKE '%NCT_PAST'"
                        ).fetchone()[0] == 1
    conn.close()


def test_the_lookback_is_as_long_as_the_announcement_register(tmp_path):
    """Two years back, where the labelled announcements begin. A Phase 3 that completed
    before that could only ever close unknown, so it is not a catalyst."""
    db_file = tmp_path / "test.db"
    _seed_trials(db_file)
    inside = (dt.date.today() - dt.timedelta(days=catalysts.READOUT_LOOKBACK_DAYS - 1)).isoformat()
    outside = (dt.date.today() - dt.timedelta(days=catalysts.READOUT_LOOKBACK_DAYS + 1)).isoformat()
    conn = db.get_connection(db_file)
    _trial(conn, "NCT_EDGE", "MRK", "Phase 3", "Active not recruiting", inside)
    _trial(conn, "NCT_OLD", "MRK", "Phase 3", "Active not recruiting", outside)
    conn.commit()
    conn.close()
    catalysts.derive_readouts(db_file)
    conn = db.get_connection(db_file)
    urls = {r[0] for r in conn.execute("SELECT source_url FROM catalysts")}
    conn.close()
    assert any(u.endswith("NCT_EDGE") for u in urls)
    assert not any(u.endswith("NCT_OLD") for u in urls)


def test_a_completed_trial_is_a_readout_not_a_withdrawal(tmp_path):
    """A study the registry has closed is the one about to read out. The pipeline fetch
    asks for live studies only, so the status never arrives from it today; admitting it
    means any fetch that records it makes a readout rather than a withdrawal."""
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    due = (dt.date.today() - dt.timedelta(days=10)).isoformat()
    conn = db.get_connection(db_file)
    _trial(conn, "NCT_DONE", "LLY", "Phase 3", "Completed", due)
    _trial(conn, "NCT_TERM", "LLY", "Phase 3", "Terminated", due)
    conn.commit()
    conn.close()
    assert catalysts.derive_readouts(db_file)["added"] == 1
    conn = db.get_connection(db_file)
    urls = {r[0] for r in conn.execute("SELECT source_url FROM catalysts")}
    conn.close()
    assert any(u.endswith("NCT_DONE") for u in urls)
    assert not any(u.endswith("NCT_TERM") for u in urls)


def test_an_unknown_readout_reopens_when_the_registry_moves_its_date_ahead(tmp_path):
    """Unknown is the one resolution that is not an observation. A sponsor that updates
    the registry late moves the date ahead after the grace has closed the row, and the
    trial is a readout to come again. Met and missed are what happened and stay."""
    db_file = tmp_path / "test.db"
    _seed_trials(db_file)
    catalysts.derive_readouts(db_file)
    conn = db.get_connection(db_file)
    past_id = conn.execute("SELECT id FROM catalysts WHERE source_url LIKE '%NCT_PAST'").fetchone()[0]
    p3_id = conn.execute("SELECT id FROM catalysts WHERE source_url LIKE '%NCT_P3'").fetchone()[0]
    conn.close()
    catalysts.set_status(db_file, past_id, "unknown")
    catalysts.set_status(db_file, p3_id, "met")

    ahead = (dt.date.today() + dt.timedelta(days=150)).isoformat()
    conn = db.get_connection(db_file)
    conn.execute("UPDATE trials SET primary_completion_date = ? WHERE nct_id IN ('NCT_PAST', 'NCT_P3')",
                 (ahead,))
    conn.commit()
    conn.close()
    result = catalysts.derive_readouts(db_file)
    assert result["reopened"] == 1 and result["added"] == 0

    conn = db.get_connection(db_file)
    rows = {r["id"]: dict(r) for r in conn.execute("SELECT id, status, expected_date FROM catalysts")}
    conn.close()
    assert rows[past_id]["status"] == "pending" and rows[past_id]["expected_date"] == ahead
    assert rows[p3_id]["status"] == "met"                       # history, untouched
    assert len(rows) == 3                                       # no second row for either


def test_derived_rows_are_withdrawn_when_the_trial_stops(tmp_path):
    db_file = tmp_path / "test.db"
    _seed_trials(db_file)
    catalysts.derive_readouts(db_file)

    conn = db.get_connection(db_file)
    conn.execute("UPDATE trials SET overall_status='Withdrawn' WHERE nct_id='NCT_P3'")
    conn.commit()
    conn.close()

    # A stopped study's readout is closed unknown for a person, not deleted: a stop is
    # often the news (2026-12-09, pelacarsen), and a deleted gate leaves no trace.
    got = catalysts.derive_readouts(db_file)
    assert got["withdrawn"] == 0 and got["stopped"] == 1
    assert {r["ticker"] for r in catalysts.list_catalysts(db_file, within_days=365)} == {"MRK"}
    conn = db.get_connection(db_file)
    closed = conn.execute(
        "SELECT c.status, r.outcome, r.source FROM catalysts c JOIN catalyst_resolutions r"
        " ON r.catalyst_id = c.id WHERE c.source_url LIKE '%NCT_P3'").fetchone()
    import review
    listed = review.unreviewed(conn, since="2000-01-01")
    conn.close()
    assert tuple(closed) == ("unknown", "unknown", "registry:stopped")
    assert any(i["rule"] == "registry:stopped" for i in listed)


def test_a_resolved_readout_is_history_the_derivation_never_touches(tmp_path):
    """A readout resolved met or missed is evidence pos_granular reads. Neither a slip,
    a retitle nor the trial leaving the window may edit or delete it, and its trial
    gets no second pending row. A stale pending row is still withdrawn."""
    db_file = tmp_path / "test.db"
    _seed_trials(db_file)
    catalysts.derive_readouts(db_file)
    conn = db.get_connection(db_file)
    resolved = conn.execute("SELECT id, expected_date, title FROM catalysts"
                            " WHERE source_url LIKE '%NCT_P3'").fetchone()
    conn.close()
    catalysts.set_status(db_file, resolved["id"], "missed")

    slipped = (dt.date.today() + dt.timedelta(days=200)).isoformat()
    conn = db.get_connection(db_file)
    conn.execute("UPDATE trials SET primary_completion_date = ?, title = 'Renamed'"
                 " WHERE nct_id = 'NCT_P3'", (slipped,))
    conn.commit()
    conn.close()
    again = catalysts.derive_readouts(db_file)
    assert again["added"] == 0 and again["updated"] == 0

    # Terminated, not Completed: a completed study is still a readout and stays.
    conn = db.get_connection(db_file)
    conn.execute("UPDATE trials SET overall_status = 'Terminated'"
                 " WHERE nct_id IN ('NCT_P3', 'NCT_P3B', 'NCT_PAST')")
    conn.commit()
    conn.close()
    gone = catalysts.derive_readouts(db_file)

    conn = db.get_connection(db_file)
    rows = [dict(r) for r in conn.execute(
        "SELECT id, status, expected_date, title, source_url FROM catalysts")]
    conn.close()
    # MRK's and the past pending rows are closed for a person; the resolved one is kept.
    assert gone["withdrawn"] == 0 and gone["stopped"] == 2
    assert sorted(r["status"] for r in rows) == ["missed", "unknown", "unknown"]
    kept = next(r for r in rows if r["id"] == resolved["id"])
    assert kept["id"] == resolved["id"] and kept["status"] == "missed"
    assert (kept["expected_date"], kept["title"]) == (resolved["expected_date"],
                                                      resolved["title"])


def test_a_resolved_readout_keeps_the_day_it_was_recorded(tmp_path):
    """pos_granular dates a resolved readout from updated_at. Accepting the row later,
    or recording the same outcome again, must not move that day; a new outcome does."""
    db_file = tmp_path / "test.db"
    _seed_trials(db_file)
    catalysts.derive_readouts(db_file)
    conn = db.get_connection(db_file)
    cid = conn.execute("SELECT id FROM catalysts WHERE source_url LIKE '%NCT_P3'"
                       ).fetchone()[0]
    conn.close()
    assert catalysts.set_status(db_file, cid, "missed") is True
    conn = db.get_connection(db_file)
    conn.execute("UPDATE catalysts SET updated_at = '2026-09-20 10:00:00' WHERE id = ?",
                 (cid,))
    conn.commit()
    conn.close()

    def row():
        conn = db.get_connection(db_file)
        try:
            return tuple(conn.execute("SELECT is_curated, status, updated_at FROM catalysts"
                                      " WHERE id = ?", (cid,)).fetchone())
        finally:
            conn.close()

    assert catalysts.accept_catalyst(db_file, cid) is False, "a resolved row is history"
    assert catalysts.set_status(db_file, cid, "missed") is True
    assert row() == (0, "missed", "2026-09-20 10:00:00")
    catalysts.set_status(db_file, cid, "met")
    assert row()[1] == "met" and row()[2] != "2026-09-20 10:00:00"


def test_month_only_dates_are_marked_and_do_not_say_readout_twice(tmp_path):
    """CT.gov reports some completion dates to the month only, 15% of the real set."""
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    month = (dt.date.today() + dt.timedelta(days=120)).strftime("%Y-%m")
    conn = db.get_connection(db_file)
    _trial(conn, "NCT_M", "LLY", "Phase 3", "Recruiting", month, "Retatrutide study")
    conn.commit()
    conn.close()

    catalysts.derive_readouts(db_file)
    row = catalysts.list_catalysts(db_file, within_days=365)[0]
    assert row["date_confidence"] == "month"
    # catalyst_type already says readout; the title must not repeat it.
    assert "readout" not in row["title"].lower()
    assert row["title"].startswith("Phase 3, ")


# --- a title is stored whole and cut per view ----------------------------
LONG_TRIAL = ("Effect of Retatrutide Compared With Semaglutide in Adult Participants "
              "With Type 2 Diabetes and Inadequate Glycemic Control With Metformin "
              "With or Without SGLT2 Inhibitor (TRANSCEND-T2D-2)")


def test_a_readout_title_keeps_the_whole_study_name():
    """Two Retatrutide readouts are identical until the comparator, so a truncation
    at storage put a loss in the database that no view could undo."""
    title = catalysts._readout_title("Phase 3", None, LONG_TRIAL)

    assert title.endswith("(TRANSCEND-T2D-2)")
    assert len(title) > 180


def test_a_mapped_asset_still_leads_with_its_brand():
    assert catalysts._readout_title("Phase 3", "Zepbound", LONG_TRIAL) == \
        "Phase 3, Zepbound"


def test_the_feed_cuts_the_title_it_displays():
    """The feed line is presentation, so the cut belongs there and not in the table."""
    import whatchanged

    assert whatchanged._clip("short") == "short"
    clipped = whatchanged._clip(LONG_TRIAL, limit=40)
    assert len(clipped) == 40 and clipped.endswith("…")


def test_a_retitled_trial_updates_its_derived_catalyst(tmp_path):
    """Regression: the row was only rewritten when the date moved, so a title that
    changed, or one shortened by an older build, stayed stale for good."""
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    due = (dt.date.today() + dt.timedelta(days=60)).isoformat()

    conn = db.get_connection(db_file)
    _trial(conn, "NCT_RETITLE", "LLY", "Phase 3", "Recruiting", due, "First name")
    conn.commit()
    conn.close()
    catalysts.derive_readouts(db_file)

    # Same trial, same date, longer title: the registry revised it.
    conn = db.get_connection(db_file)
    conn.execute("UPDATE trials SET title = ? WHERE nct_id = 'NCT_RETITLE'",
                 (LONG_TRIAL,))
    conn.commit()
    conn.close()
    result = catalysts.derive_readouts(db_file)

    stored = catalysts.list_catalysts(db_file, within_days=365, ticker="LLY")
    assert result["updated"] == 1
    assert stored[0]["title"].endswith("(TRANSCEND-T2D-2)")


def test_an_unchanged_trial_is_not_rewritten(tmp_path):
    """Idempotent: a second run with nothing moved touches nothing."""
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    due = (dt.date.today() + dt.timedelta(days=60)).isoformat()

    conn = db.get_connection(db_file)
    _trial(conn, "NCT_SAME", "LLY", "Phase 3", "Recruiting", due, LONG_TRIAL)
    conn.commit()
    conn.close()
    catalysts.derive_readouts(db_file)
    again = catalysts.derive_readouts(db_file)

    assert again["added"] == 0 and again["updated"] == 0


# --- the lead-phase rule, for companies with nothing at Phase 3 -----------------------

def _clinical_trials(db_file):
    """A sponsor whose most advanced work is Phase 1/2, which is the whole cohort this
    rule exists for."""
    db.init(db_file)
    seed.load_companies(db_file)
    soon = (dt.date.today() + dt.timedelta(days=200)).isoformat()
    conn = db.get_connection(db_file)
    try:
        _trial(conn, "NCT_LEAD", "BEAM", "Phase 1/2", "Recruiting", soon,
               "A study of BEAM-101", enrollment=30)
        _trial(conn, "NCT_EARLY", "BEAM", "Phase 1", "Recruiting", soon,
               "A dose study", enrollment=12)
        conn.commit()
    finally:
        conn.close()
    return soon


def test_a_lead_phase_readout_counts_when_the_company_has_no_late_stage(tmp_path):
    """Phase 3, or a 150-patient Phase 2, describes Lilly's pipeline and not Beam's.
    The clinical-stage cohort's largest bucket of dated trials is Phase 1/2, which the
    absolute rule excludes entirely, so those companies had almost no catalysts."""
    db_file = tmp_path / "test.db"
    _clinical_trials(db_file)
    catalysts.derive_readouts(db_file)
    rows = catalysts.list_catalysts(db_file, within_days=365)
    assert {r["source_url"].rsplit("/", 1)[-1] for r in rows} == {"NCT_LEAD"}


def test_the_lead_phase_rule_ignores_enrolment(tmp_path):
    """A thirty-patient CAR-T readout is the company's defining event. Applying the
    150-patient floor to it would delete the entire cohort again."""
    db_file = tmp_path / "test.db"
    _clinical_trials(db_file)
    catalysts.derive_readouts(db_file)
    assert len(catalysts.list_catalysts(db_file, within_days=365)) == 1


def test_only_the_lead_phase_qualifies_not_everything_below_it(tmp_path):
    """Otherwise every early study a company runs becomes a catalyst and the calendar
    stops meaning anything."""
    db_file = tmp_path / "test.db"
    _clinical_trials(db_file)
    catalysts.derive_readouts(db_file)
    urls = {r["source_url"].rsplit("/", 1)[-1]
            for r in catalysts.list_catalysts(db_file, within_days=365)}
    assert "NCT_EARLY" not in urls


def test_a_company_with_late_stage_work_is_untouched_by_the_lead_phase_rule(tmp_path):
    """The absolute rule already serves it, and lifting the floor would hand large
    pharma a catalyst for every small Phase 2 it runs."""
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    soon = (dt.date.today() + dt.timedelta(days=200)).isoformat()
    far = (dt.date.today() + dt.timedelta(days=1200)).isoformat()
    conn = db.get_connection(db_file)
    # The Phase 3 sits outside the window, so only the small Phase 2 could qualify.
    # Stage is read from the whole pipeline, so this company still counts as late-stage.
    _trial(conn, "NCT_FARP3", "LLY", "Phase 3", "Recruiting", far, enrollment=900)
    _trial(conn, "NCT_SMALL", "LLY", "Phase 2", "Recruiting", soon, enrollment=40)
    conn.commit()
    conn.close()
    catalysts.derive_readouts(db_file)
    assert catalysts.list_catalysts(db_file, within_days=365) == []


def test_a_readout_lets_go_of_an_asset_its_sponsor_does_not_own(tmp_path):
    """Biogen's salanersen study carries no asset, and its catalyst kept AstraZeneca's
    Baxdrostat from an earlier mapping, which put a spinal muscular atrophy readout on a
    hypertension product and into AstraZeneca's stakes. The trial is the source of truth
    for a derived row, so an asset whose owner is not the study's sponsor is let go."""
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    soon = (dt.date.today() + dt.timedelta(days=120)).isoformat()
    conn = db.get_connection(db_file)
    lly = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name) VALUES (1, ?, 'Omvoh')",
                 (lly,))
    _trial(conn, "NCT_FOREIGN", "MRK", "Phase 3", "Recruiting", soon)   # Merck's study
    _trial(conn, "NCT_OWN", "LLY", "Phase 3", "Recruiting", soon)       # Lilly's own
    conn.commit()
    conn.close()
    catalysts.derive_readouts(db_file)

    # Both rows are handed Lilly's asset by an earlier mapping; only one should keep it.
    conn = db.get_connection(db_file)
    conn.execute("UPDATE catalysts SET asset_id = 1")
    conn.commit()
    conn.close()
    result = catalysts.derive_readouts(db_file)
    assert result["updated"] == 1 and result["added"] == 0

    conn = db.get_connection(db_file)
    held = {r["source_url"].rsplit("/", 1)[-1]: r["asset_id"] for r in conn.execute(
        "SELECT source_url, asset_id FROM catalysts")}
    conn.close()
    assert held["NCT_FOREIGN"] is None        # Merck's study, so not Lilly's asset
    assert held["NCT_OWN"] == 1               # the sponsor owns it: kept


def test_a_mapped_trial_still_overrides_the_asset_on_the_row(tmp_path):
    """Letting go must not reach further than it should: where the trial names an asset,
    that asset wins whoever held the row before."""
    db_file = tmp_path / "test.db"
    db.init(db_file)
    seed.load_companies(db_file)
    soon = (dt.date.today() + dt.timedelta(days=120)).isoformat()
    conn = db.get_connection(db_file)
    lly = conn.execute("SELECT id FROM companies WHERE ticker='LLY'").fetchone()[0]
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name) VALUES (1, ?, 'Omvoh')",
                 (lly,))
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name) VALUES (2, ?, 'Other')",
                 (lly,))
    _trial(conn, "NCT_MAPPED", "LLY", "Phase 3", "Recruiting", soon, asset_id=2)
    conn.commit()
    conn.close()
    catalysts.derive_readouts(db_file)
    conn = db.get_connection(db_file)
    conn.execute("UPDATE catalysts SET asset_id = 1")
    conn.commit()
    conn.close()
    catalysts.derive_readouts(db_file)
    conn = db.get_connection(db_file)
    assert conn.execute("SELECT asset_id FROM catalysts").fetchone()[0] == 2
    conn.close()


def test_a_study_the_book_only_saw_completed_is_gated_on_its_primary_completion(tmp_path):
    # 2026-12-09: SHASTA-3, MUIR-3, ATTAIN-OSA and REIMAGINE were held only as completed
    # studies, so their announced results had no gate to close.
    db_file = tmp_path / "test.db"
    _seed_trials(db_file)
    recent = (dt.date.today() - dt.timedelta(days=60)).isoformat()
    old = (dt.date.today() - dt.timedelta(days=400)).isoformat()
    conn = db.get_connection(db_file)
    lly = conn.execute("SELECT id FROM companies WHERE ticker = 'LLY'").fetchone()[0]
    for nct, phase, pcd, n in (("NCT_DONE", "Phase 3", recent, 300),
                               ("NCT_OLD", "Phase 3", old, 300),
                               ("NCT_SMALL", "Phase 2", recent, 40),
                               ("NCT_P3", "Phase 3", recent, 300)):     # also running: skip
        conn.execute("INSERT INTO completed_trials (nct_id, sponsor_company_id, title, phase,"
                     " completion_date, primary_completion_date, enrollment, acronym)"
                     " VALUES (?, ?, 'x', ?, ?, ?, ?, ?)", (nct, lly, phase, pcd, pcd, n,
                                                            nct.replace("NCT_", "")))
    conn.commit()
    conn.close()
    got = catalysts.derive_readouts(db_file)
    assert got["completed"] == 1
    conn = db.get_connection(db_file)
    row = conn.execute("SELECT expected_date, status, description FROM catalysts"
                       " WHERE source_url LIKE '%NCT_DONE'").fetchone()
    # And a release naming the study finds it (catalyst_outcomes.studies_named).
    import catalyst_outcomes
    named = catalyst_outcomes.studies_named(conn, lly, "Topline results from DONE today")
    conn.close()
    assert tuple(row) == (recent, "pending", "NCT_DONE")
    assert [n["nct_id"] for n in named] == ["NCT_DONE"]
