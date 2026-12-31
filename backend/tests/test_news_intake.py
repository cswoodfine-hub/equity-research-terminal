"""Step 9, the rest of intake: EMA's feeds, conditional requests, the news-only pass and
the pulse as a tripwire. No network: the EMA payloads are the live feeds of 2026-12-09,
trimmed, and every request is answered by a stand-in."""
import datetime as dt
import email.message
import io
import json
import pathlib
import urllib.error

import pytest

import conditional
import db
import ema_events
import pulse_tripwire
import regulatory_events
import sizer
import watch
from fetchers import news_ema
from test_catalyst_outcomes import _book

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
EPAR = (FIXTURES / "ema_epar_feed.xml").read_text(encoding="utf-8")
NEW = (FIXTURES / "ema_new_medicines_feed.xml").read_text(encoding="utf-8")


# --------------------------------------------------------------------------- EMA
def test_the_epar_feed_keeps_decisions_and_leaves_revisions_out():
    items = {i["url"]: i for i in news_ema.parse_feed(EPAR)}
    base = "https://www.ema.europa.eu/en/medicines/human/EPAR/"
    # Wayrilz and Paxlovid are revised reports, which say nothing about which change.
    assert base + "wayrilz?ema=authorised" not in items
    assert not any("paxlovid" in u for u in items)
    klygefa = items[base + "klygefa?ema=authorised"]
    assert klygefa["authorised"] == "2026-11-12" and klygefa["published"] == "2026-12-07"
    assert klygefa["name"] == "Klygefa" and klygefa["substance"] == "gefurulimab"
    assert items[base + "aumseqa?ema=opinion"]["step"] == "opinion"
    assert items[base + "kemsu?ema=refused"]["substance"] == "sufentanil,ketamine"
    assert items[base + "viokat?ema=withdrawn"]["status"] == "Application withdrawn"


def test_the_new_medicines_feed_reads_every_opinion_of_the_month():
    items = news_ema.parse_feed(NEW)
    assert sum(i["step"] == "opinion" for i in items) == 7
    assert {i["published"] for i in items} == {"2026-11-13"}


def test_a_title_that_is_not_a_decision_is_none():
    assert news_ema.parse_title("EMA welcomes publication of new EU pharmaceutical legislation") is None
    assert news_ema.parse_title(
        "Human medicines European public assessment report (EPAR): Tecentriq, atezolizumab,"
        " Date of authorisation: 20/09/2017, Revision: 40, Status: Authorised") is None


def _ema_book(tmp_path):
    path, conn = _book(tmp_path)          # AAA, asset 10 Rhapsido (remibrutinib)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (2, 'AZN', 'AstraZeneca PLC')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                 " VALUES (20, 2, 'gefurulimab', 0)")
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (3, 'INCY', 'Incyte Corp')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name, is_marketed)"
                 " VALUES (30, 3, 'Jakafi', 'ruxolitinib', 1)")
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (4, 'RHHBY', 'Roche Holding AG')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, generic_name, is_marketed)"
                 " VALUES (40, 4, 'Perjeta', 'pertuzumab', 1)")
    conn.execute("INSERT INTO eu_medicines (ema_product_number, name, active_substance, inn,"
                 " status, authorised_on) VALUES ('EMEA/H/C/002547', 'Perjeta', 'pertuzumab',"
                 " 'pertuzumab', 'Authorised', '2013-03-04')")
    conn.commit()
    return path, conn


def test_an_item_is_matched_by_its_substance_and_a_generic_or_biosimilar_to_no_one(tmp_path):
    path, conn = _ema_book(tmp_path)
    fetcher = news_ema.NewsEmaFetcher(path)
    rows = {r["name"]: r for r in fetcher.normalise(news_ema.parse_feed(EPAR))}
    assert rows["Klygefa"]["company_id"] == 2
    # Named after its substance: Zentiva's generic, not Incyte's news.
    assert rows["Ruxolitinib Zentiva"]["company_id"] is None
    # The substance is authorised in the EU under another name already: not Roche's.
    assert rows["Pebrilzo"]["company_id"] is None


def test_the_items_land_as_news_once_and_become_regulatory_events(tmp_path):
    path, conn = _ema_book(tmp_path)
    fetcher = news_ema.NewsEmaFetcher(path)
    rows = fetcher.normalise(news_ema.parse_feed(EPAR))
    assert fetcher.upsert(rows).rows_fetched == len(rows)
    fetcher.upsert(rows)
    assert conn.execute("SELECT COUNT(*) FROM news WHERE source = 'ema'").fetchone()[0] == len(rows)
    got = ema_events.read(path, today=dt.date(2026, 12, 9))
    assert got["read"] == 1 and got["matched"] == 1
    ev = conn.execute("SELECT * FROM regulatory_events WHERE source = 'ema'").fetchone()
    assert ev["kind"] == "eu_approval" and ev["asset_id"] == 20 and ev["catalyst_id"] is None
    assert ev["event_date"] == "2026-11-12" and ev["quote"].startswith("Human medicines")
    # Read once.
    assert ema_events.read(path, today=dt.date(2026, 12, 9))["read"] == 0
    # A Commission decision is recorded, and sized by no one.
    conn.execute("INSERT INTO assumptions (asset_id, key, value, scenario, source)"
                 " VALUES (20, 'pos', 0.9, 'base', 'seed')")
    conn.commit()
    assert regulatory_events.pending(conn, "2026-01-01") == []


def _opinion(conn, title="Human medicines European public assessment report (EPAR):"
                         " Rhapsido, remibrutinib, Status: Opinion"):
    conn.execute("INSERT INTO news (company_id, source, title, url, published_at) VALUES"
                 " (1, 'ema', ?, 'https://www.ema.europa.eu/en/medicines/human/EPAR/rhapsido?ema=opinion',"
                 " '2026-12-09')", (title,))
    conn.commit()


def test_a_positive_opinion_is_sized_within_its_own_bound(tmp_path):
    import assumptions
    path, conn = _book(tmp_path)
    assumptions.save(conn, 10, [{"key": "pos", "value": 0.55, "source": "seed"}],
                     reason="initial_seed")
    conn.commit()
    _opinion(conn)
    assert ema_events.read(path, today=dt.date(2026, 12, 9))["opinions"] == 1
    pending = regulatory_events.pending(conn, "2026-01-01")
    assert [p["kind"] for p in pending] == ["positive_opinion"]
    assert "KIND NOTE" in sizer.prompt(conn, pending[0])
    event = pending[0]
    rests = ["Rhapsido, remibrutinib, Status: Opinion"]

    def proposal(value):
        return {"key": "pos", "indication": None, "new_value": value, "rests_on": rests,
                "reasoning": "A CHMP positive opinion."}
    user = sizer.prompt(conn, event)
    assert sizer.check(conn, event, proposal(0.75), user)[0] == "apply"
    verdict, why, _rows = sizer.check(conn, event, proposal(0.85), user)
    assert verdict == "hold" and "0.25" in why
    assert sizer.check(conn, event, proposal(0.45), user)[0] == "refuse"


def test_the_reader_may_call_a_release_a_positive_opinion():
    assert "positive_opinion" in regulatory_events.KINDS
    assert regulatory_events.SIZER_KIND["positive_opinion"] in sizer.BOUNDS
    assert "positive_opinion" not in regulatory_events.CLOSES     # no EU gate to close


# --------------------------------------------------------------------------- conditional
class _Resp(io.BytesIO):
    def __init__(self, body, headers):
        super().__init__(body)
        self.headers = email.message.Message()
        for k, v in headers.items():
            self.headers[k] = v

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _server(answers):
    """An opener that answers each request in turn and records what it was sent."""
    sent = []

    def opener(request, timeout=None):
        sent.append(dict(request.header_items()))
        status, body, headers = answers.pop(0)
        if status == 304:
            raise urllib.error.HTTPError(request.full_url, 304, "Not Modified", {}, None)
        return _Resp(body, headers)
    opener.sent = sent
    return opener


def test_an_unchanged_feed_answers_304_once_its_validators_are_kept(tmp_path):
    store = conditional.Validators(tmp_path / "validators.json")
    url = "https://example.test/rss"
    opener = _server([(200, b"<rss/>", {"ETag": '"v1"', "Last-Modified": "Tue, 08 Dec 2026 22:33:46 GMT"}),
                      (200, b"<rss/>", {"ETag": '"v1"'}), (304, b"", {})])
    assert conditional.get(url, {}, 5, store, opener) == b"<rss/>"
    # Held, not kept: the answer has not reached the book yet.
    assert conditional.get(url, {}, 5, store, opener) == b"<rss/>"
    assert "If-none-match" not in opener.sent[1]
    store.keep()
    assert conditional.get(url, {}, 5, store, opener) is None and store.unchanged == 1
    assert opener.sent[2]["If-none-match"] == '"v1"'
    store.save()
    again = conditional.Validators(tmp_path / "validators.json")
    assert again.headers(url)["If-None-Match"] == '"v1"'
    # Another book (the morning's swap) may lack what this one stored: asked in full.
    assert conditional.Validators(tmp_path / "validators.json", book="other.db").headers(url) == {}


def test_without_a_store_a_request_is_plain_and_a_304_is_an_error():
    opener = _server([(304, b"", {})])
    with pytest.raises(urllib.error.HTTPError):
        conditional.get("https://example.test/rss", {}, 5, None, opener)


class _Source:
    """A fetcher that asks through conditional.get, and may fail after the answer."""

    def __init__(self, opener, fail=False):
        self.opener, self.fail = opener, fail

    def fetch(self):
        return conditional.get("https://example.test/rss", {}, 5, conditional.of(self), self.opener)

    def normalise(self, raw):
        if self.fail:
            raise RuntimeError("the write failed")
        return []


def test_the_watch_keeps_a_validator_only_when_its_source_reached_the_book(tmp_path, monkeypatch):
    path, _conn = _book(tmp_path)
    monkeypatch.setenv("ER_TOOL_WATCH_LOG", str(tmp_path / "watch.ndjson"))
    monkeypatch.setattr(watch, "sources", lambda conn: [("AAA", "press", None)])
    headers = {"ETag": '"v1"'}
    watch.look(path, make=lambda *a: _Source(_server([(200, b"x", headers)]), fail=True), pause=0)
    assert json.loads((tmp_path / "validators.json").read_text())["urls"] == {}
    watch.look(path, make=lambda *a: _Source(_server([(200, b"x", headers)])), pause=0)
    kept = json.loads((tmp_path / "validators.json").read_text())["urls"]
    assert kept["https://example.test/rss"]["etag"] == '"v1"'
    got = watch.look(path, make=lambda *a: _Source(_server([(304, b"", {})])), pause=0)
    assert got["unchanged"] == 1 and got["asked"] == 1 and not got["errors"]


# --------------------------------------------------------------------------- the pulse
NOW = dt.datetime(2026, 12, 9, 15, 0, tzinfo=dt.timezone.utc)
LEAD = {"ticker": "AAA", "kind": "approval", "url": "https://press.test/aaa-approved",
        "day": "2026-12-09", "headline": "AAA wins approval"}


def test_a_pulse_lead_trips_one_full_look_for_its_company(tmp_path, monkeypatch):
    path, _conn = _book(tmp_path)
    looked = []
    monkeypatch.setattr(watch, "run_once", lambda db_path=None, **kw: looked.append(kw) or {
        "look": {"asked": 1, "new": {}}, "seconds": 0})
    state = {"full_at": NOW}                       # a full look ran a minute ago
    said = watch.tick(path, state, NOW, feed=lambda: [], delta=lambda p: {},
                      leads=lambda conn, today: [LEAD])
    assert looked == [{"only": {"AAA", "FDA", "EMA"}, "deals_too": False}]
    assert any(s.startswith("pulse lead AAA approval") for s in said)
    # Once: the next check finds the same lead and looks again for nothing.
    later = NOW + dt.timedelta(minutes=pulse_tripwire.EVERY_MINUTES)
    watch.tick(path, state, later, feed=lambda: [], delta=lambda p: {},
               leads=lambda conn, today: [LEAD])
    assert len(looked) == 1


def test_a_full_look_in_the_same_minute_answers_the_lead(tmp_path, monkeypatch):
    path, _conn = _book(tmp_path)
    looked = []
    monkeypatch.setattr(watch, "run_once", lambda db_path=None, **kw: looked.append(kw) or {
        "look": {"asked": 1, "new": {}}, "seconds": 0})
    state = {}
    watch.tick(path, state, NOW, feed=lambda: [], delta=lambda p: {},
               leads=lambda conn, today: [LEAD])
    assert looked == [{}]                         # the full look, and no second one
    assert LEAD["url"] in state["pulse_tripped"]


def test_only_a_recent_unconfirmed_lead_trips(tmp_path, monkeypatch):
    import results_check
    path, conn = _book(tmp_path)
    monkeypatch.setattr(results_check, "unconfirmed", lambda conn, today: [
        {"ticker": "AAA", "name": "readout", "url": "u1", "why": "2026-12-08: AAA met"},
        {"ticker": "AAA", "name": "readout", "url": "u2", "why": "2026-11-20: AAA met"}])
    got = pulse_tripwire.leads(conn, dt.date(2026, 12, 9))
    assert [g["url"] for g in got] == ["u1"]
    assert pulse_tripwire.sources_for(got) == {"AAA"}


def test_a_stop_only_the_press_carries_is_told_to_a_person_and_moves_nothing(tmp_path,
                                                                            monkeypatch):
    """GSK paused enrolment in every mocertatug rezetecan study on 2026-12-21 and said so
    on no page the book reads."""
    import notify
    path, _conn = _book(tmp_path)
    before = db.version(path)
    lead = {**LEAD, "kind": "stop", "headline": "AAA pauses all trials of its drug"}
    looked, sent = [], []
    monkeypatch.setattr(watch, "run_once", lambda db_path=None, **kw: looked.append(kw) or {
        "look": {"asked": 1, "new": {}}, "seconds": 0})
    monkeypatch.setattr(notify, "send", lambda title, text, phone=None: sent.append((text, phone)))
    state = {"full_at": NOW}
    tick = lambda at, leads: watch.tick(path, state, at, feed=lambda: [],       # noqa: E731
                                        delta=lambda p: {}, leads=leads)
    tick(NOW, lambda conn, today: [lead])
    assert looked == [{"only": {"AAA", "FDA", "EMA"}, "deals_too": False}]
    assert len(sent) == 1 and sent[0][0] == sent[0][1]
    assert sent[0][0].startswith("AAA pauses all trials") and "no company source" in sent[0][0]
    tick(NOW + dt.timedelta(minutes=5), lambda conn, today: [lead])
    assert len(sent) == 1 and db.version(path) == before
    # Where the look found the company's own word, nobody is told to go and find it.
    state["full_at"], found = NOW + dt.timedelta(minutes=10), [[{**lead, "url": "u2"}], []]
    tick(NOW + dt.timedelta(minutes=10), lambda conn, today: found.pop(0))
    assert len(looked) == 2 and len(sent) == 1


def test_the_tripwire_writes_nothing_to_the_book(tmp_path):
    path, conn = _book(tmp_path)
    before = db.version(path)
    pulse_tripwire.check(path, {}, NOW, leads_of=lambda conn, today: [LEAD])
    assert db.version(path) == before


# --------------------------------------------------------------------------- the pass
def test_the_news_pass_runs_one_watch_pass_and_frees_the_lock(tmp_path, monkeypatch):
    import news_pass
    import scheduled_refresh
    monkeypatch.setattr(scheduled_refresh, "LOG_DIR", tmp_path)
    monkeypatch.setattr(scheduled_refresh, "LOCK_FILE", tmp_path / "refresh.lock")
    monkeypatch.setattr(scheduled_refresh, "_log", lambda m: logged.append(m))
    logged = []
    ran = []
    assert news_pass.run(lambda p: ran.append(p) or {
        "look": {"asked": 150, "new": {"press": 1, "filings": 0}, "errors": []},
        "read": {"errors": []}, "seconds": 12.0}) == 0
    assert ran == [None] and "watch asked 150 sources" in logged[0]
    assert not (tmp_path / "refresh.lock").exists()


def test_the_workflow_runs_the_news_pass_at_its_hours_with_no_prices():
    yaml = pytest.importorskip("yaml")
    path = pathlib.Path(__file__).resolve().parents[2] / ".github" / "workflows" / "refresh.yml"
    flow = yaml.safe_load(path.read_text())
    crons = [c["cron"] for c in flow[True]["schedule"]]
    assert {"30 12 * * 1-5", "30 14 * * 1-5", "45 21 * * 1-5"} <= set(crons)
    steps = {s.get("name"): s for s in flow["jobs"]["refresh"]["steps"]}
    news = steps["Read the news"]
    assert news["if"] == "env.NEWS_ONLY == 'true'" and "news_pass.py" in news["run"]
    assert news["env"]["MARKETDATA_TOKEN"] == ""
    assert "NEWS_ONLY != 'true'" in steps["Refresh the universe"]["if"]
    assert "'News pass'" in flow["run-name"]
