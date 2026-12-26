"""One outcome per study, not per release (study_outcomes.py, migration 134), with stand-in
models: the reader and the second read are handed canned replies, and the code decides."""
import datetime as dt
import json

import catalyst_outcomes as CO
import study_outcomes as SO
from test_catalyst_outcomes import TODAY, _book, _catalyst

# Two studies, two results: one met, one missed, each in a sentence that names it.
TWO = ("AAA today announced topline results from the Phase 3 SHASTA-3 and SHASTA-4 studies "
       "of remibrutinib. SHASTA-3 met its primary endpoint, showing a statistically "
       "significant reduction in triglycerides versus placebo. SHASTA-4 did not meet its "
       "primary endpoint, with no statistically significant difference from placebo.")
# Three studies, one result: MUIR-3 and SHASTA-5 are named as background and plans.
THREE = ("AAA today announced that the Phase 3 SHASTA-3 study of remibrutinib met its "
         "primary endpoint with a statistically significant reduction versus placebo. "
         "The company intends to use data from SHASTA-3, MUIR-3 and SHASTA-5 in a filing. "
         "MUIR-3 completed enrolment in 2025 and SHASTA-5 is ongoing.")


def _studies(conn, *rows):
    for nct, acr in rows:
        conn.execute("INSERT INTO completed_trials (nct_id, sponsor_company_id, asset_id, phase,"
                     " acronym, title) VALUES (?, 1, 10, 'Phase 3', ?, ?)",
                     (nct, acr, f"A study of remibrutinib ({acr})"))


def _release(conn, accession, text, outcome="positive", quote=None):
    conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                 " event_date, quote, source_url) VALUES (?, 1, 'remibrutinib', 3, ?,"
                 " '2026-11-01', ?, 'https://example.com/r')",
                 (accession, outcome, quote or text.split(". ")[1] + "."))
    conn.execute("INSERT INTO filing_sections (company_id, accession, form_type, filed_date,"
                 " section, char_count, text) VALUES (1, ?, '8-K', '2026-11-01', 'readout', ?, ?)",
                 (accession, len(text), text))
    conn.commit()


def _first(items):
    """The reader: one canned reply, every listed study by its name."""
    calls = []

    def complete(system, user, max_tokens=1024, prefer=None, thinking_budget=None, schema=None):
        calls.append(user)
        listing = user.split("STUDIES:\n", 1)[1].split("\n\nTEXT:", 1)[0]
        out = []
        for line in listing.splitlines():
            i = int(line.split(":", 1)[0].replace("id ", ""))
            name = line.split(": ", 1)[1].split(" ")[0]
            outcome, quote = items.get(name, ("not_stated", ""))
            out.append({"study_id": i, "outcome": outcome, "quote": quote, "analysis": "final",
                        "endpoint_role": "primary", "design": "superiority"})
        return json.dumps({"items": out})
    complete.calls = calls
    return complete


def _second(items):
    """The second read, one study a call, by the study's name."""
    calls = []

    def ask(system, user, schema):
        name = user.split("Study: ", 1)[1].split()[0]
        calls.append(name)
        outcome, quote = items.get(name, ("not_stated", ""))
        return json.dumps({"outcome": outcome, "quote": quote})
    ask.calls = calls
    return ask


S3_MET = "SHASTA-3 met its primary endpoint, showing a statistically significant reduction in triglycerides versus placebo."
S4_MISSED = "SHASTA-4 did not meet its primary endpoint, with no statistically significant difference from placebo."


def test_a_release_naming_two_studies_with_two_results_closes_each_its_own_way(tmp_path):
    path, conn = _book(tmp_path)
    _studies(conn, ("NCT1", "SHASTA-3"), ("NCT2", "SHASTA-4"))
    _catalyst(conn, 1, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT1")
    _catalyst(conn, 2, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT2")
    _release(conn, "A-2", TWO)
    reads = {"SHASTA-3": ("positive", S3_MET), "SHASTA-4": ("negative", S4_MISSED)}
    got = SO.extract(path, today=TODAY, complete=_first(reads), ask=_second(reads), fetch=False)
    assert got["read"] == 1 and got["studies"] == 2 and got["stated"] == 2 and not got["errors"]
    rows = SO.rows_for(conn, "A-2")
    assert {k: (v["outcome"], v["status"]) for k, v in rows.items()} == {
        "NCT1": ("positive", "stated"), "NCT2": ("negative", "stated")}
    assert rows["NCT2"]["quote"] == S4_MISSED and rows["NCT2"]["second_outcome"] == "negative"
    counts = CO.resolve(path, today=TODAY, fetch=False)
    assert counts["met"] == 1 and counts["missed"] == 1 and counts["held"] == 0
    status = dict(conn.execute("SELECT id, status FROM catalysts").fetchall())
    assert status == {1: "met", 2: "missed"}
    led = {r["catalyst_id"]: r for r in CO.ledger(path)}
    assert led[2]["basis"] == CO.PER_STUDY_BASIS and S4_MISSED[:60] in led[2]["evidence"]
    # Read once: a second pass asks the model nothing.
    again = _first(reads)
    assert SO.extract(path, today=TODAY, complete=again, ask=_second(reads),
                      fetch=False)["read"] == 0 and again.calls == []


def test_a_release_naming_three_studies_with_one_result_closes_that_one_alone(tmp_path):
    path, conn = _book(tmp_path)
    _studies(conn, ("NCT1", "SHASTA-3"), ("NCT2", "MUIR-3"), ("NCT3", "SHASTA-5"))
    for cid, nct in ((1, "NCT1"), (2, "NCT2"), (3, "NCT3")):
        _catalyst(conn, cid, "data readout", "2027-06-01", "Phase 3, Rhapsido", nct)
    quote = ("AAA today announced that the Phase 3 SHASTA-3 study of remibrutinib met its "
             "primary endpoint with a statistically significant reduction versus placebo.")
    _release(conn, "A-3", THREE, quote=quote)
    reads = {"SHASTA-3": ("positive", quote)}
    SO.extract(path, today=TODAY, complete=_first(reads), ask=_second(reads), fetch=False)
    rows = SO.rows_for(conn, "A-3")
    assert [rows[n]["status"] for n in ("NCT1", "NCT2", "NCT3")] == [
        "stated", "not_stated", "not_stated"]
    assert rows["NCT2"]["quote"] is None
    counts = CO.resolve(path, today=TODAY, fetch=False)
    assert counts["met"] == 1 and counts["held"] == 0
    assert dict(conn.execute("SELECT id, status FROM catalysts").fetchall()) == {
        1: "met", 2: "pending", 3: "pending"}
    # A study named without its result closes nothing and is held for no one.
    assert conn.execute("SELECT COUNT(*) FROM catalyst_resolutions WHERE catalyst_id IN (2, 3)"
                        ).fetchone()[0] == 0


def test_a_release_naming_one_study_is_not_read_again_and_closes_as_before(tmp_path):
    path, conn = _book(tmp_path)
    _studies(conn, ("NCT1", "SHASTA-3"))
    _catalyst(conn, 1, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT1")
    text = "AAA announced results. SHASTA-3 met its primary endpoint with a statistically significant reduction."
    _release(conn, "A-1", text)
    first = _first({})
    assert SO.extract(path, today=TODAY, complete=first, ask=_second({}),
                      fetch=False)["read"] == 0
    assert first.calls == [] and SO.rows_for(conn, "A-1") == {}
    assert CO.resolve(path, today=TODAY, fetch=False)["met"] == 1


def test_a_release_not_yet_read_study_by_study_is_still_held_whole(tmp_path):
    path, conn = _book(tmp_path)
    _studies(conn, ("NCT1", "SHASTA-3"), ("NCT2", "SHASTA-4"))
    _catalyst(conn, 1, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT1")
    _catalyst(conn, 2, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT2")
    _release(conn, "A-2", TWO)
    counts = CO.resolve(path, today=TODAY, fetch=False)
    assert counts["held"] == 2 and counts["met"] == 0
    assert all("names 2 studies" in r["evidence"] for r in CO.ledger(path))


def test_a_release_held_whole_and_then_read_study_by_study_leaves_the_list(tmp_path):
    """The gates held whole on the live book (AstraZeneca's five studies, Summit's six)
    were asked one question: which does it settle. Once the release is read study by
    study the answer is there, so the whole-release hold leaves the review list; a study
    closed is listed as a close, and one held again is listed with its own reason."""
    import review
    path, conn = _book(tmp_path)
    _studies(conn, ("NCT1", "SHASTA-3"), ("NCT2", "MUIR-3"), ("NCT3", "SHASTA-5"))
    for cid, nct in ((1, "NCT1"), (2, "NCT2"), (3, "NCT3")):
        _catalyst(conn, cid, "data readout", "2027-06-01", "Phase 3, Rhapsido", nct)
    quote = ("AAA today announced that the Phase 3 SHASTA-3 study of remibrutinib met its "
             "primary endpoint with a statistically significant reduction versus placebo.")
    # A release's accession carries a colon of its own ("news:396").
    _release(conn, "news:3", THREE, quote=quote)
    assert CO.resolve(path, today=TODAY, fetch=False)["held"] == 3
    assert len(review.unreviewed(conn, since="2000-01-01")) == 3
    reads = {"SHASTA-3": ("positive", quote)}
    SO.extract(path, today=TODAY, complete=_first(reads), ask=_second(reads), fetch=False)
    assert CO.resolve(path, today=TODAY, fetch=False)["met"] == 1
    listed = review.unreviewed(conn, since="2000-01-01")
    assert [(i["catalyst_id"], "closed met" in i["what"]) for i in listed] == [(1, True)]


def test_each_study_is_held_for_its_own_reason(tmp_path):
    path, conn = _book(tmp_path)
    _studies(conn, ("NCT1", "SHASTA-3"), ("NCT2", "SHASTA-4"))
    _catalyst(conn, 1, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT1")
    _catalyst(conn, 2, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT2")
    _release(conn, "A-2", TWO)
    first = {"SHASTA-3": ("positive", S3_MET), "SHASTA-4": ("negative", S4_MISSED)}
    # The second read reads SHASTA-3 the other way: that study is held, SHASTA-4 closes.
    second = {"SHASTA-3": ("negative", S3_MET), "SHASTA-4": ("negative", S4_MISSED)}
    SO.extract(path, today=TODAY, complete=_first(first), ask=_second(second), fetch=False)
    rows = SO.rows_for(conn, "A-2")
    assert rows["NCT1"]["status"] == "held" and "second read disagreed" in rows["NCT1"]["reason"]
    counts = CO.resolve(path, today=TODAY, fetch=False)
    assert counts["missed"] == 1 and counts["held"] == 1
    held = [r for r in CO.ledger(path) if r["outcome"] == "held"]
    assert len(held) == 1 and held[0]["catalyst_id"] == 1
    assert "second read disagreed" in held[0]["evidence"]
    import review
    listed = review.unreviewed(conn, since="2000-01-01")
    assert sum("waits for a person" in i["what"] for i in listed) == 1


def test_the_landing_reports_only_the_studies_the_per_study_read_holds(tmp_path):
    """landed_readouts held a result that ties several studies whole. Read study by
    study, the resolver closes each; the landing reports a study held there with its
    own reason and leaves the rest to the resolver."""
    import landed_readouts as L
    path, conn = _book(tmp_path)
    for cid, nct, acr in ((1, "NCT1", "SHASTA-3"), (2, "NCT2", "SHASTA-4")):
        conn.execute("INSERT INTO trials (nct_id, asset_id, sponsor_company_id, phase,"
                     " overall_status, title, acronym) VALUES (?, 10, 1, 'Phase 3',"
                     " 'Completed', ?, ?)", (nct, f"A study of remibrutinib ({acr})", acr))
        conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                     " expected_date, title, description, is_curated, source_url, status)"
                     " VALUES (?, 1, 10, 'data readout', '2027-06-01', 'Phase 3, Rhapsido', ?,"
                     " 0, ?, 'pending')", (cid, nct, "https://clinicaltrials.gov/study/" + nct))
    both = "SHASTA-3 and SHASTA-4 met their primary endpoints versus placebo."
    _release(conn, "A-2", TWO + " " + both, quote=both)
    conn.close()
    today = dt.date(2026, 11, 7)

    def reports():
        c = __import__("db").get_connection(path)
        try:
            return {(r["nct_id"], r["state"], r["reason"]) for r in c.execute(
                "SELECT nct_id, state, reason FROM readout_reports")}
        finally:
            c.close()
    L.run(path, today=today, step=False, names_path="/none.csv", set_aside_path="/none.csv")
    whole = reports()
    assert {(n, s) for n, s, _ in whole} == {("NCT1", "held"), ("NCT2", "held")}
    assert all("one outcome a document" in why for _n, _s, why in whole)
    first = {"SHASTA-3": ("positive", S3_MET), "SHASTA-4": ("negative", S4_MISSED)}
    second = {"SHASTA-3": ("positive", S3_MET), "SHASTA-4": ("positive", S4_MISSED)}
    SO.extract(path, today=today, complete=_first(first), ask=_second(second), fetch=False)
    L.run(path, today=today, step=False, names_path="/none.csv", set_aside_path="/none.csv")
    now = {(n, s) for n, s, _why in reports()}
    assert now == {("NCT1", "on_file"), ("NCT2", "held")}
    assert ("NCT2", "held", "the second read disagreed: positive") in reports()


def test_the_code_refuses_what_the_release_does_not_say(tmp_path):
    study = {"nct_id": "NCT1", "study": "SHASTA-3", "names": ["SHASTA-3"], "title": "x"}
    item = lambda outcome, quote: {"outcome": outcome, "quote": quote,         # noqa: E731
                                   "analysis": "final", "endpoint_role": "primary",
                                   "design": "superiority"}
    # Not in the release word for word.
    got = SO.check(item("positive", "SHASTA-3 met its primary endpoint and every secondary one."),
                   study, TWO)
    assert got["status"] == "held" and "word for word" in got["reason"]
    # In the release, about another study.
    got = SO.check(item("negative", S4_MISSED), study, TWO)
    assert got["status"] == "held" and "does not name SHASTA-3" in got["reason"]
    # A result already announced is not the event.
    told = "As previously reported, SHASTA-3 met its primary endpoint versus placebo."
    assert SO.check(item("positive", told), study, TWO + " " + told)["status"] == "restated"
    # A mixed result agreed by both reads is a person's.
    mixed = SO.decide(SO.check(item("mixed", S3_MET), study, TWO), {"outcome": "mixed"})
    assert mixed["status"] == "held" and "mixed" in mixed["reason"]
    # A failed second read holds the study, and a not-stated study the second read
    # finds a result for is held too.
    assert SO.decide(SO.check(item("positive", S3_MET), study, TWO), None,
                     "APIError")["status"] == "held"
    quiet = SO.check(item("not_stated", ""), study, TWO)
    assert quiet["status"] == "not_stated"
    assert SO.decide(quiet, {"outcome": "positive", "quote": S3_MET})["status"] == "held"
    assert SO.decide(quiet, {"outcome": "not_stated", "quote": ""})["status"] == "not_stated"
    # The stored text keeps HTML entities that the model writes as characters.
    escaped = "SHASTA-3 met its primary endpoint in patients with HBsAg &#x2264;3,000 IU/mL."
    assert SO.in_text("SHASTA-3 met its primary endpoint in patients with HBsAg ≤3,000 IU/mL.",
                      escaped)


def test_an_acronym_that_spells_the_disease_does_not_name_the_study():
    # One of Summit's studies is registered as "NSCLC": every lung sentence says it.
    study = {"nct_id": "NCT06928389", "study": "NSCLC", "names": ["NSCLC"],
             "title": "Ivonescimab in Combination With Docetaxel in Advanced Non-Small Cell Lung Cancer"}
    assert SO.descriptive("NSCLC", study["title"])
    assert not SO.descriptive("HARMONi-7", study["title"])
    assert not SO.names_study("Ivonescimab met its primary endpoint in NSCLC patients.", study)
    assert SO.names_study("In NCT06928389 the primary endpoint was met.", study)


def test_a_stem_written_once_names_each_numbered_study():
    # Novartis: "REMODEL-1/-2 trials met their primary endpoint"; Arrowhead: "SHASTA -3 and -4".
    two = {"nct_id": "NCT05156281", "study": "REMODEL-2", "names": ["REMODEL-2"], "title": "x"}
    assert SO.names_study("REMODEL-1/-2 trials met their primary endpoint", two)
    assert SO.names_study("REMODEL-1/2 met", two)
    four = {"nct_id": "NCT2", "study": "SHASTA-4", "names": ["SHASTA-4"], "title": "x"}
    assert SO.names_study("SHASTA -3 and -4 met their primary endpoints", four)
    assert not SO.names_study("SHASTA-3 and 4 patients met the endpoint", four)
    assert not SO.names_study("SHASTA-3 met its primary endpoint", four)
    assert not SO.names_study("Remodel-1/-2 met", two)          # a word, not the name


def test_a_reply_that_will_not_parse_leaves_the_release_unread(tmp_path):
    path, conn = _book(tmp_path)
    _studies(conn, ("NCT1", "SHASTA-3"), ("NCT2", "SHASTA-4"))
    _release(conn, "A-2", TWO)

    def broken(system, user, max_tokens=1024, prefer=None, thinking_budget=None, schema=None):
        return "not json"
    got = SO.extract(path, today=TODAY, complete=broken, ask=_second({}), fetch=False)
    assert got["read"] == 0 and got["errors"] and SO.rows_for(conn, "A-2") == {}


def test_the_results_check_says_what_each_study_came_to(tmp_path):
    import results_check
    path, conn = _book(tmp_path)
    _studies(conn, ("NCT1", "SHASTA-3"), ("NCT2", "MUIR-3"), ("NCT3", "SHASTA-5"))
    quote = ("AAA today announced that the Phase 3 SHASTA-3 study of remibrutinib met its "
             "primary endpoint with a statistically significant reduction versus placebo.")
    _release(conn, "A-3", THREE, quote=quote)
    reads = {"SHASTA-3": ("positive", quote)}
    SO.extract(path, today=TODAY, complete=_first(reads), ask=_second(reads), fetch=False)
    r = dict(conn.execute("SELECT * FROM trial_readouts WHERE accession = 'A-3'").fetchone())
    why = results_check._why(conn, r)
    assert "read study by study" in why and "SHASTA-3 positive" in why and "MUIR-3 not stated" in why


def test_the_replay_puts_a_per_study_close_through_its_own_sentence(tmp_path):
    import replay
    path, conn = _book(tmp_path)
    _studies(conn, ("NCT1", "SHASTA-3"), ("NCT2", "SHASTA-4"))
    _catalyst(conn, 1, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT1")
    _catalyst(conn, 2, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT2")
    _release(conn, "A-2", TWO)
    reads = {"SHASTA-3": ("positive", S3_MET), "SHASTA-4": ("negative", S4_MISSED)}
    SO.extract(path, today=TODAY, complete=_first(reads), ask=_second(reads), fetch=False)
    CO.resolve(path, today=TODAY, fetch=False)
    got = replay.replay("2026-10-01", "2026-11-30", conn=conn)
    assert got["closes"] == 2 and got["now_held"] == 0


def test_the_evaluation_reads_a_several_study_release_study_by_study(tmp_path):
    import reader_eval as RE
    path, conn = _book(tmp_path)
    _studies(conn, ("NCT1", "SHASTA-3"), ("NCT2", "SHASTA-4"))
    conn.commit()
    release = json.dumps({"found": True, "drug": "remibrutinib", "phase": 3,
                          "outcome": "positive", "quote": S3_MET, "endpoint": None,
                          "comparator": None, "hazard_ratio": None, "effect_quote": None,
                          "study": "SHASTA-3", "analysis": "final", "endpoint_role": "primary",
                          "design": None, "other_results": 1})
    reads = {"SHASTA-3": ("positive", S3_MET), "SHASTA-4": ("negative", S4_MISSED)}
    per = _first(reads)

    def complete(system, user, max_tokens=1024, prefer=None, thinking_budget=None, schema=None):
        return per(system, user) if "STUDIES:" in user else release
    cases = [{"source": "announced", "ticker": "AAA", "url": None, "nct_id": "NCT1",
              "expect": "close", "outcome": "positive", "quote": TWO},
             {"source": "announced", "ticker": "AAA", "url": None, "nct_id": "NCT2",
              "expect": "close", "outcome": "negative", "quote": TWO}]
    whole = RE.run(complete, conn=conn, only=cases)["score"]
    assert whole["close_recall"] == 0.0                     # held whole, as before
    got = RE.run(complete, conn=conn, only=cases, ask=_second(reads))["score"]
    assert got["close_precision"] == 1.0 and got["close_recall"] == 1.0
    assert got["outcome_right"] == 1.0


def test_the_models_read_a_fetched_release_with_the_book_free(tmp_path):
    """A release whose body is not on file is fetched and cached in filing_sections. The
    cache was left uncommitted while the next release was fetched and the first one read
    by both models: the book's write lock held through all of it, and every model log
    write on its own connection waited 30 seconds behind it. The cache is committed as it
    is stored, so the fetches and the reads find the book free, and the bodies stay on
    file."""
    from lockcheck import free
    path, conn = _book(tmp_path)
    _studies(conn, ("NCT1", "SHASTA-3"), ("NCT2", "SHASTA-4"))
    _catalyst(conn, 1, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT1")
    _catalyst(conn, 2, "data readout", "2027-06-01", "Phase 3, Rhapsido", "NCT2")
    for accession in ("A-1", "A-2"):
        conn.execute("INSERT INTO trial_readouts (accession, company_id, drug, phase, outcome,"
                     " event_date, quote, source_url) VALUES (?, 1, 'remibrutinib', 3,"
                     " 'positive', '2026-11-01', ?, ?)",
                     (accession, S3_MET, f"https://example.com/{accession}"))
    conn.commit()
    seen = []

    def get(url):
        seen.append(("fetch", free(path)))
        return TWO

    reads = {"SHASTA-3": ("positive", S3_MET), "SHASTA-4": ("negative", S4_MISSED)}
    first, second = _first(reads), _second(reads)

    def complete(*a, **kw):
        seen.append(("model", free(path)))
        return first(*a, **kw)

    def ask(*a, **kw):
        seen.append(("second read", free(path)))
        return second(*a, **kw)

    got = SO.extract(path, today=TODAY, complete=complete, ask=ask, fetch=True, get=get)
    assert got["read"] == 2 and not got["errors"]
    assert {kind for kind, _ in seen} == {"fetch", "model", "second read"}
    assert all(ok for _, ok in seen), seen
    assert conn.execute("SELECT COUNT(*) FROM filing_sections WHERE section = 'readout'"
                        " AND accession IN ('A-1', 'A-2')").fetchone()[0] == 2
    assert free(path)
