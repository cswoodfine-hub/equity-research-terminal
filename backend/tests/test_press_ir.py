"""What a company announces about itself, read off its own IR feed.

The fixtures are two real feeds. AstraZeneca's is its own shape, carrying link, guid,
title and pubDate and no body at all, which is the constraint the catalyst rule has to
live with. Lilly's is the Q4/Investis shape most of the seeded feeds share.
"""

import datetime as dt
import json
import pathlib

import pytest

import db
import press_releases as pr
from fetchers.press_ir import PressIrFetcher

FIXTURES = pathlib.Path(__file__).parent / "fixtures"
AZN = (FIXTURES / "ir_feed_azn.xml").read_text()
LLY = (FIXTURES / "ir_feed_lly.xml").read_text()


def _titles(xml):
    return [i["title"] for i in pr.parse_feed(xml)]


def _kind(title):
    return pr.classify(title)[0]


def test_an_approval_the_company_only_hopes_for_is_not_an_approval():
    # Stoke's 23 Sep 2026 release, which the feed rated a high approval.
    assert _kind("Stoke Therapeutics Appoints Bo Cumbo to its Board of Directors to "
                 "Support Path Toward Potential FDA Approval and Commercialization") is None
    assert _kind("Company seeks potential FDA approval of X in 2027") is None
    assert _kind("FDA approves Drugx for adults with asthma") == "approval"
    assert _kind("Drugx approved in the EU for the maintenance treatment of asthma") == "approval"


# --- parsing ---------------------------------------------------------------

def test_both_feed_shapes_parse_with_a_link_and_a_date_on_every_item():
    for xml in (AZN, LLY):
        items = pr.parse_feed(xml)
        assert items
        assert all(i["url"] for i in items)
        assert all(i["published"] for i in items)
        # RFC 822 in the feed, ISO in the row, because that is what the tables hold.
        assert all(len(i["published"]) == 10 for i in items)


def test_the_headline_survives_parsing_intact():
    assert any(t.startswith("US FDA decision date extended for SERENA-6")
               for t in _titles(AZN))


# --- classifying -----------------------------------------------------------

def test_an_approval_is_read_as_an_approval():
    assert _kind("US FDA approves Lumoxiti (moxetumomab pasudotox-tdfk) for certain"
                 " patients with hairy cell leukaemia") == "approval"
    assert _kind("Datroway approved in the EU as only TROP2-directed medicine with"
                 " overall survival data") == "approval"


def test_the_agency_by_its_full_name_is_still_the_fda():
    assert _kind("U.S. Food and Drug Administration Approves Expanded Indication for"
                 " Bristol Myers Squibb's CAMZYOS (mavacamten)") == "approval"
    assert _kind("US Food and Drug Administration Approves CRESTOR for Use in Pediatric"
                 " Patients") == "approval"
    assert _kind("U.S. Food and Drug Administration Accepts for Priority Review Bristol"
                 " Myers Squibb's Supplemental Application") == "regulatory"


def test_a_result_stated_as_what_the_drug_did_is_a_readout():
    assert _kind("Pfizer's Tilrekimig Shows Significant Skin Clearance in Phase 2 Atopic"
                 " Dermatitis Study") == "data readout"
    assert _kind("Pfizer’s LITFULO Significantly Improved Facial and Total Body"
                 " Repigmentation in Patients with Nonsegmental Vitiligo") == "data readout"
    assert _kind("Tozorakimab demonstrated statistically significant and highly clinically"
                 " meaningful reduction in COPD exacerbations") == "data readout"
    # A company's own progress is not a trial result.
    assert _kind("Company Achieves Significant Milestone in US Manufacturing") is None
    assert _kind("Pfizer Initiates Phase 3 Study of Drugx in Asthma") is None


def test_a_european_opinion_is_regulatory_and_not_an_approval():
    """CHMP recommends and the Commission approves. Reading the opinion as the approval
    would date the approval two months early."""
    assert _kind("Enhertu plus pertuzumab recommended for approval in the EU by CHMP"
                 " as 1st-line treatment") == "regulatory"


def test_a_trial_result_is_read_either_way_it_went():
    assert _kind("CARES Phase III clinical programme did not meet primary endpoint in"
                 " overall linagliptin population") == "data readout"
    assert _kind("Baxdrostat met the primary endpoint in Bax24 Phase III trial in"
                 " patients with hypertension") == "data readout"


def test_a_refusal_is_kept_rather_than_dropped():
    """A complete response letter is the news of the year for the asset it lands on."""
    assert _kind("AstraZeneca receives Complete Response Letter from US FDA for ZS-9"
                 " (sodium zirconium cyclosilicate)") == "regulatory"


def test_an_acquisition_is_a_deal_and_a_quarterly_is_results():
    assert _kind("Acquisition of EsoBiotec completed") == "deal"
    assert _kind("H1 and Q2 2026 results") == "results"


def test_the_feeds_own_furniture_is_not_news():
    assert _kind("Press releases") is None
    assert _kind("") is None


# --- forward dating --------------------------------------------------------

def test_an_adcomm_outcome_is_not_a_future_event():
    """Nearly every advisory committee headline reports a vote already taken. Reading
    "Truqap recommended by FDA Advisory Committee" as upcoming would put an event that
    happened in 2026 on the forward calendar."""
    kind, ahead = pr.classify("Truqap recommended by FDA Advisory Committee for"
                              " PTEN-deficient metastatic hormone receptor breast cancer")
    assert kind == "panel"
    assert ahead is False


def test_a_decision_date_still_reads_as_forward():
    kind, ahead = pr.classify("US FDA decision date extended for SERENA-6 filing of"
                              " camizestrant to enable review of additional data")
    assert (kind, ahead) == ("PDUFA", True)


def test_a_quarter_is_not_turned_into_a_date():
    """The one rule that cannot bend. A release saying a decision is expected in the
    first quarter of 2027 does not state a date, and inventing the middle of the quarter
    would put a fabricated number on the calendar."""
    assert pr.stated_date("PDUFA decision expected in the first quarter of 2027") is None


def test_a_date_the_headline_states_in_full_is_read_either_way_round():
    assert pr.stated_date("PDUFA date of 12 March 2027",
                          today=dt.date(2026, 8, 1)) == "2027-03-12"
    assert pr.stated_date("FDA action date of March 12, 2027",
                          today=dt.date(2026, 8, 1)) == "2027-03-12"


def test_a_date_already_past_is_not_a_catalyst():
    assert pr.stated_date("PDUFA date of 12 March 2020", today=dt.date(2026, 8, 1)) is None


# --- the fetcher -----------------------------------------------------------

# The fixtures are two real feeds, captured with the dates they were published on: the
# newest AstraZeneca item is 2026-07-31 and the newest Lilly one 2026-08-05. The change
# window is 21 days wide and measured from the wall clock, so these tests quietly stopped
# testing anything the moment the fixtures aged past it, and then failed outright on
# 2026-08-27. Freezing the clock keeps the fixture and the window in the same relation
# forever, which is what the assertions were written to describe.
FROZEN_TODAY = dt.date(2026, 8, 6)


class _FixedDate(dt.date):
    @classmethod
    def today(cls):
        return FROZEN_TODAY


def _freeze(monkeypatch):
    monkeypatch.setattr(pr.dt, "date", _FixedDate)


def _fetcher(tmp_path, monkeypatch, xml=AZN, feed="https://example.test/rss.xml"):
    _freeze(monkeypatch)
    path = str(tmp_path / "t.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (ticker, name, ir_rss_url)"
                 " VALUES ('AZN', 'AstraZeneca', ?)", (feed,))
    conn.commit()
    conn.close()
    fetcher = PressIrFetcher("AZN", db_path=path)
    if xml is not None:
        monkeypatch.setattr(
            "fetchers.press_ir.urllib.request.urlopen",
            lambda *a, **k: _Response(xml))
    return fetcher, path


class _Response:
    def __init__(self, text):
        self.text = text

    def read(self):
        return self.text.encode()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _rows(path, sql, args=()):
    conn = db.get_connection(path)
    try:
        return [dict(r) for r in conn.execute(sql, args)]
    finally:
        conn.close()


def test_the_releases_land_as_news(tmp_path, monkeypatch):
    fetcher, path = _fetcher(tmp_path, monkeypatch)
    result = fetcher.run()
    assert result.errors == []
    news = _rows(path, "SELECT title, url, published_at, source FROM news")
    assert len(news) == len(pr.parse_feed(AZN))
    assert {n["source"] for n in news} == {"press_ir"}
    assert all(n["url"] and n["published_at"] for n in news)


def test_a_second_run_repeats_nothing(tmp_path, monkeypatch):
    """The url is the identity and the insert that takes is what decides. Without that a
    daily run would re-report the same archive every day."""
    fetcher, path = _fetcher(tmp_path, monkeypatch)
    fetcher.run()
    before = _rows(path, "SELECT COUNT(*) c FROM changes")[0]["c"]
    again = PressIrFetcher("AZN", db_path=path)
    again.force = True
    monkeypatch.setattr("fetchers.press_ir.urllib.request.urlopen",
                        lambda *a, **k: _Response(AZN))
    held = _rows(path, "SELECT COUNT(*) c FROM news")[0]["c"]
    result = again.run()
    assert _rows(path, "SELECT COUNT(*) c FROM news")[0]["c"] == held
    assert _rows(path, "SELECT COUNT(*) c FROM changes")[0]["c"] == before
    assert not any("releases," in n for n in result.notes)


def test_a_feed_with_nothing_new_still_counts_what_it_read(tmp_path, monkeypatch):
    """The watch records a release the hour it lands, so the morning refresh usually
    finds every item held. A feed that answered is not a source gone quiet: the count is
    what the feed returned, and what was new is in the notes."""
    fetcher, path = _fetcher(tmp_path, monkeypatch)
    first = fetcher.run()
    again = PressIrFetcher("AZN", db_path=path)
    again.force = True
    monkeypatch.setattr("fetchers.press_ir.urllib.request.urlopen",
                        lambda *a, **k: _Response(AZN))
    result = again.run()
    assert result.rows_fetched == first.rows_fetched > 0
    assert result.errors == []


def test_only_a_recent_release_becomes_a_change(tmp_path, monkeypatch):
    """The first run reads the whole archive, 1,626 items for AstraZeneca. A change per
    item would bury today's news under a decade of it, so the old ones are stored as news
    and do not claim to be new."""
    fetcher, path = _fetcher(tmp_path, monkeypatch)
    fetcher.run()
    cutoff = (FROZEN_TODAY - dt.timedelta(days=21)).isoformat()
    dated = {n["url"]: n["published_at"]
             for n in _rows(path, "SELECT url, published_at FROM news")}
    for change in _rows(path, "SELECT entity_key FROM changes"):
        assert dated[change["entity_key"].split("|", 1)[1]] >= cutoff


def test_a_change_carries_its_kind_and_its_headline(tmp_path, monkeypatch):
    fetcher, path = _fetcher(tmp_path, monkeypatch, xml=LLY)
    fetcher.run()
    changes = _rows(path, "SELECT entity_type, field, new_value, change_type,"
                          " significance FROM changes")
    assert changes, "Lilly's feed is the last ten releases, so some are recent"
    for change in changes:
        assert change["entity_type"] == "company"
        assert change["field"] == "press release"
        assert change["change_type"].startswith("press_")
        assert change["significance"] in ("high", "medium", "low")
        # The headline verbatim, because a press release is worth the words it used.
        assert change["new_value"] in _titles(LLY)


def test_an_unclassified_release_is_stored_but_not_reported(tmp_path, monkeypatch):
    """Half of what a company publishes is a conference appearance or a share buyback
    notice. It belongs in the record and not in the change feed."""
    fetcher, path = _fetcher(tmp_path, monkeypatch, xml=LLY)
    fetcher.run()
    unclassified = [t for t in _titles(LLY) if _kind(t) is None]
    assert unclassified
    reported = {c["new_value"] for c in _rows(path, "SELECT new_value FROM changes")}
    assert not (set(unclassified) & reported)


def test_a_catalyst_is_written_only_where_a_date_is_stated(tmp_path, monkeypatch):
    """AstraZeneca's feed has no body, so a headline that does not state its date gives
    no catalyst rather than a guessed one."""
    fetcher, path = _fetcher(tmp_path, monkeypatch)
    fetcher.run()
    for row in _rows(path, "SELECT expected_date, is_curated, source_url, title"
                           " FROM catalysts"):
        assert row["is_curated"] == 0        # auto extracted, review before trusting
        assert pr.stated_date(row["title"], today=dt.date(1900, 1, 1)) == \
            row["expected_date"]


def test_a_company_with_no_feed_reports_nothing_and_fails_nothing(tmp_path, monkeypatch):
    fetcher, path = _fetcher(tmp_path, monkeypatch, xml=None, feed="")
    result = fetcher.run()
    assert result.errors == []
    assert result.rows_fetched == 0
    assert "no IR feed" in " ".join(result.notes)
    assert _rows(path, "SELECT COUNT(*) c FROM news")[0]["c"] == 0


def test_a_feed_that_refuses_is_one_companys_error(tmp_path, monkeypatch):
    """A 403 from one IR site must not fail the run for the other sixty-nine."""
    fetcher, path = _fetcher(tmp_path, monkeypatch)

    def refuse(*a, **k):
        raise OSError("HTTP Error 403: Forbidden")

    monkeypatch.setattr("fetchers.press_ir.urllib.request.urlopen", refuse)
    result = fetcher.run()
    assert result.rows_fetched == 0
    assert any("403" in e for e in result.errors)


def test_a_diary_entry_is_not_results():
    """"Exelixis to Release Second Quarter 2026 Financial Results on Wednesday, August 5"
    matches the results vocabulary and announces nothing. The results themselves say
    reports or announces, never "to report"."""
    assert _kind("Exelixis to Release Second Quarter 2026 Financial Results on"
                 " Wednesday, August 5, 2026") is None
    assert _kind("Lilly confirms date and conference call for second-quarter 2026"
                 " financial results") is None
    assert _kind("AMGEN ANNOUNCES WEBCAST OF 2026 SECOND QUARTER FINANCIAL RESULTS") \
        is None
    assert _kind("Vertex Reports Second Quarter 2026 Financial Results") == "results"


def test_a_dividend_is_not_results():
    """"AMGEN ANNOUNCES 2026 THIRD QUARTER DIVIDEND" is a quarter and a payout, not the
    quarter's numbers."""
    assert _kind("AMGEN ANNOUNCES 2026 THIRD QUARTER DIVIDEND") == "dividend"


# --- a feed that answers, and says nothing new -----------------------------
# Moderna's seeded feed returns HTTP 200 and 142 items on every run, newest dated
# 2025-05-01: the URL serves an abandoned commentary feed rather than the press wire.
# Counting what parsed and calling it success left the company unwatched for fifteen
# months with nothing anywhere saying so.

def _feed_items(published):
    return [{"published": d, "kind": None, "title": "x", "url": f"u{i}"}
            for i, d in enumerate(published)]


def test_a_feed_frozen_a_year_ago_is_reported_as_stale():
    import datetime as dt
    from fetchers.press_ir import PressIrFetcher

    fetcher = PressIrFetcher("MRNA")
    old = (dt.date.today() - dt.timedelta(days=476)).isoformat()
    behind = fetcher.stale_by_days(_feed_items([old, "2024-01-01"]))
    assert behind is not None and 470 <= behind <= 480
    assert fetcher.newest_published(_feed_items([old, "2024-01-01"])) == old


def test_a_current_feed_is_not_reported():
    import datetime as dt
    from fetchers.press_ir import PressIrFetcher

    recent = (dt.date.today() - dt.timedelta(days=3)).isoformat()
    assert PressIrFetcher("VRTX").stale_by_days(_feed_items([recent])) is None


def test_an_undated_feed_makes_no_claim_either_way():
    from fetchers.press_ir import PressIrFetcher
    assert PressIrFetcher("ABEO").stale_by_days(_feed_items([None, None])) is None
    assert PressIrFetcher("ABEO").stale_by_days([]) is None


def test_the_snapshot_records_the_newest_item_it_saw(tmp_path):
    import db
    from fetchers.press_ir import PressIrFetcher

    path = str(tmp_path / "n.db")
    db.init(path)
    fetcher = PressIrFetcher("MRNA", path)
    fetcher.snapshot(_feed_items(["2025-05-01", "2024-02-02"]))

    conn = db.get_connection(path)
    payload = json.loads(conn.execute(
        "SELECT payload FROM snapshots ORDER BY id DESC LIMIT 1").fetchone()["payload"])
    conn.close()
    # The date is on the snapshot, so the history itself shows when a feed went quiet.
    assert payload["newest_published"] == "2025-05-01"
    assert payload["fetch_kind"] == "live"


def _http_error(code, body):
    import io
    import urllib.error
    return urllib.error.HTTPError("https://investors.example.com/rss/pressrelease.aspx",
                                  code, "Forbidden", None,
                                  io.BytesIO(body.encode()))


def test_a_bot_challenge_is_named_rather_than_reported_as_a_bare_status():
    """Three IR feeds stopped answering around 2026-09-08 and the run detail said
    "HTTP Error 403: Forbidden" for each, which does not tell a reader whether the path
    is dead or the client is blocked."""
    from fetchers.press_ir import FeedChallenged, _refusal

    body = ('<!DOCTYPE html><html><head><title>Just a moment...</title>'
            '<script src="https://challenges.cloudflare.com/turnstile"></script>')
    feed = "https://investors.example.com/rss/pressrelease.aspx"
    got = _refusal(_http_error(403, body), feed)
    assert isinstance(got, FeedChallenged)
    assert feed in str(got)
    assert "bot challenge" in str(got)
    # It says what to do, because nothing in this fetcher can fix it.
    assert "Seed a different ir_rss_url" in str(got)


def test_a_plain_refusal_is_left_as_it_is():
    """A 403 that is genuinely this client being refused is a different fact from a
    challenge served to every client, and is not relabelled as one."""
    from fetchers.press_ir import FeedChallenged, _refusal

    got = _refusal(_http_error(403, "<html><body>Forbidden</body></html>"), "u")
    assert not isinstance(got, FeedChallenged)
    got = _refusal(_http_error(404, "not found"), "u")
    assert not isinstance(got, FeedChallenged)


def test_a_challenge_served_as_a_503_is_caught_too():
    from fetchers.press_ir import FeedChallenged, _refusal

    body = "<html><head><title>Just a moment...</title></head></html>"
    assert isinstance(_refusal(_http_error(503, body), "u"), FeedChallenged)


def test_the_agent_still_carries_the_project_name():
    """It is browser-shaped because the plain urllib agent is refused, and it keeps
    the project's name on it rather than pretending to be somebody else. Nothing here
    tries to defeat a challenge."""
    from fetchers import press_ir

    assert "NovatalisResearch" in press_ir.USER_AGENT
    # From carries the contact address where .env gives one and is left off where it
    # does not (a fresh clone, a hosted runner): never an empty or made-up address.
    assert press_ir.HEADERS.get("From") == press_ir.CONTACT
    assert press_ir.CONTACT is None or "@" in press_ir.CONTACT


# --- routes round a challenged investor site --------------------------------
#
# Pfizer's, BMS's, Gilead's and BioMarin's investor sites all answered a Cloudflare
# challenge from 2026-09-08. The fixtures are the routes seeded instead, captured
# 2026-10-09: StockTitan's feed for PFE (a wire aggregator, for a company whose every own
# site is challenged), BioMarin's WordPress release feed and gilead.com's news listing.

STOCKTITAN_PFE = (FIXTURES / "ir_feed_stocktitan_pfe.xml").read_text()
BIOMARIN = (FIXTURES / "ir_feed_biomarin.xml").read_text()
GILEAD_SXA = (FIXTURES / "ir_sxa_gilead.json").read_text()
STOCKTITAN = "https://www.stocktitan.net/rss/news/PFE"
GILEAD_LISTING = ("https://www.gilead.com/sxa/search/results/?s=%7B276E1983%7D"
                  "&sig=news&p=12&e=0&o=News%20Date%2CDescending")


def test_an_aggregators_label_is_not_part_of_the_headline():
    titles = _titles(STOCKTITAN_PFE)
    assert "Pfizer Declares Fourth-Quarter 2026 Dividend" in titles
    assert not any("Stock News" in t for t in titles)


def test_a_wordpress_release_feed_parses_with_a_link_and_a_date():
    items = pr.parse_feed(BIOMARIN)
    assert len(items) == 10
    assert all(i["url"].startswith("https://www.biomarin.com/news/press-releases/")
               and i["published"] for i in items)
    assert items[0]["published"] == "2026-10-09"


def test_a_sitecore_listing_parses_with_its_own_dates_and_absolute_links():
    items = pr.parse_sxa(GILEAD_SXA, GILEAD_LISTING)
    assert len(items) == 12
    first = items[0]
    assert first["title"].startswith("Gilead Accelerates Global Access Planning for"
                                     " Investigational Once-Yearly Lenacapavir")
    assert first["published"] == "2026-09-16"
    assert all(i["url"].startswith("https://www.gilead.com/news/news-details/")
               for i in items)
    # Newest first, as the page itself sorts it.
    dates = [i["published"] for i in items]
    assert dates == sorted(dates, reverse=True)


def test_a_listing_whose_shape_has_changed_yields_nothing_rather_than_guesses():
    assert pr.parse_sxa('{"Results": [{"Url": "/x", "Html": "<p>no heading</p>"}]}',
                        GILEAD_LISTING) == []


def _company(tmp_path, ticker, name, feed, assets=()):
    path = str(tmp_path / "t.db")
    db.init(path)
    conn = db.get_connection(path)
    cid = conn.execute("INSERT INTO companies (ticker, name, ir_rss_url) VALUES (?, ?, ?)",
                       (ticker, name, feed)).lastrowid
    for generic, brand in assets:
        conn.execute("INSERT INTO assets (owner_company_id, generic_name, brand_name)"
                     " VALUES (?, ?, ?)", (cid, generic, brand))
    conn.commit()
    conn.close()
    return path


def _serve(monkeypatch, text):
    _freeze(monkeypatch)
    monkeypatch.setattr("fetchers.press_ir.urllib.request.urlopen",
                        lambda *a, **k: _Response(text))


def test_an_aggregators_feed_keeps_only_the_companys_own_releases(tmp_path, monkeypatch):
    """StockTitan tags a release by every ticker it names: Astellas's own portfolio
    releases, ViiV's HIV data and an NYSE bell notice all sit on Pfizer's feed. A
    partner release about a Pfizer product (Padcev, Talzenna) stays."""
    path = _company(tmp_path, "PFE", "Pfizer Inc", STOCKTITAN,
                    assets=[("enfortumab vedotin", "PADCEV"), ("talazoparib", "TALZENNA")])
    _serve(monkeypatch, STOCKTITAN_PFE)
    result = PressIrFetcher("PFE", db_path=path).run()
    assert result.errors == []
    titles = [r["title"] for r in _rows(path, "SELECT title FROM news")]
    assert "Pfizer Declares Fourth-Quarter 2026 Dividend" in titles
    assert any(t.startswith("U.S. FDA Approves PADCEV") for t in titles)
    assert any(t.startswith("TALZENNA Plus XTANDI") for t in titles)
    assert not any(t.startswith(("Astellas", "ViiV", "NYSE")) for t in titles)
    assert any("named neither the company nor one of its products" in n
               for n in result.notes)


def test_a_companys_own_feed_is_not_filtered(tmp_path, monkeypatch):
    """The filter is for an aggregator's feed. On the company's own, every item is its
    own, whatever the headline names."""
    path = _company(tmp_path, "GILD", "Gilead Sciences Inc", GILEAD_LISTING)
    _serve(monkeypatch, GILEAD_SXA)
    result = PressIrFetcher("GILD", db_path=path).run()
    assert result.errors == []
    news = _rows(path, "SELECT url FROM news")
    assert len(news) == 12
    assert all(n["url"].startswith("https://www.gilead.com/news/news-details/") for n in news)


def test_the_names_a_headline_uses_are_the_short_name_and_the_products():
    from fetchers.press_ir import names_pattern

    names = ["Bristol-Myers Squibb", "Bristol", "Cobenfy", "BMS-986278"]
    own = names_pattern(names)
    assert own.search("Bristol Myers Squibb Announces Dividend")
    assert own.search("U.S. FDA Grants Accelerated Approval to Bristol Myers Squibb’s"
                      " First CELMoD Therapy")
    assert own.search("Open Label Switch Study of Cobenfy Demonstrates Stability")
    assert own.search("Phase 2 data for BMS 986278 in lung fibrosis")
    assert not own.search("Three New Studies Show Viz.ai’s Cardio Suite Speeds Detection")
    # Whole words only: a product name inside another word is not the product.
    assert not names_pattern(["Opdivo"]).search("Opdivolumab is not a real drug")


def test_the_legal_ending_is_not_the_name_a_headline_uses(tmp_path):
    from fetchers.press_ir import own_names

    path = _company(tmp_path, "BMY", "Bristol-Myers Squibb Co", "",
                    assets=[("xanomeline and trospium", "Cobenfy")])
    conn = db.get_connection(path)
    company = conn.execute("SELECT id, name FROM companies").fetchone()
    names = own_names(conn, company)
    conn.close()
    assert "Bristol-Myers Squibb" in names and "Bristol" in names
    assert "Co" not in names and "Bristol-Myers Squibb Co" not in names
    assert {"Cobenfy", "xanomeline", "trospium"} <= set(names)


def _record(path, title, url, published):
    conn = db.get_connection(path)
    cid = conn.execute("SELECT id FROM companies").fetchone()[0]
    rows = [{"company_id": cid, "ticker": "BMY", "title": title, "url": url,
             "published": published, "kind": None, "ahead": False, "stated_date": None}]
    written = pr.record(conn, rows, "press_ir")[0]
    conn.commit()
    conn.close()
    return written


def test_a_release_held_under_its_old_link_is_not_written_again(tmp_path):
    """BMS's releases were stored under Q4's links, cut with "...", and arrive now
    under StockTitan's, whole. One release, one row."""
    path = _company(tmp_path, "BMY", "Bristol-Myers Squibb Co", "")
    old = ("Bristol Myers Squibb Announces Positive Topline Results from Registrational"
           " Phase 2 QUINTESSENTIAL Trial of the Potential First-in-Class GPRC5D-Directed"
           " CAR T Cell Therapy, Arlocabtagene Autoleucel ...")
    new = ("Bristol Myers Squibb Announces Positive Topline Results from Registrational"
           " Phase 2 QUINTESSENTIAL Trial of the Potential First-in-Class GPRC5D-Directed"
           " CAR T Cell Therapy, Arlocabtagene Autoleucel (Arlo-cel), in Patients with"
           " Relapsed or Refractory Multiple Myeloma")
    assert _record(path, old, "https://q4.example/old", "2026-09-08") == 1
    assert _record(path, new, "https://www.stocktitan.net/news/BMY/new", "2026-09-09") == 0
    # The same words with a curly apostrophe and a trademark sign are the same release.
    assert _record(path, "U.S. FDA Approves Bristol Myers Squibb's ZENBEXUS",
                   "https://q4.example/z", "2026-08-13") == 1
    assert _record(path, "U.S. FDA Approves Bristol Myers Squibb’s ZENBEXUS™",
                   "https://www.stocktitan.net/news/BMY/z", "2026-08-13") == 0
    assert len(_rows(path, "SELECT id FROM news")) == 2


def test_a_headline_repeated_months_apart_is_two_releases(tmp_path):
    """"Bristol Myers Squibb Announces Dividend" is a new release every quarter."""
    path = _company(tmp_path, "BMY", "Bristol-Myers Squibb Co", "")
    title = "Bristol Myers Squibb Announces Dividend"
    assert _record(path, title, "https://q4.example/d1", "2026-06-17") == 1
    assert _record(path, title, "https://www.stocktitan.net/news/BMY/d2", "2026-09-16") == 1
    # Short headlines are matched whole, never on their opening alone.
    assert _record(path, "Bristol Myers Squibb Announces", "https://x.example/d3",
                   "2026-09-16") == 1


# --- a release is a change once ----------------------------------------------

# Biogen's feed as two consecutive runs read it (see the note at the head of each
# fixture). The second holds one release the first did not, the litifilimab readout of
# 2026-10-02, and that is the only thing the second day has to report.
BIIB_DAY_1 = (FIXTURES / "ir_feed_biib_2026-10-02.xml").read_text()
BIIB_DAY_2 = (FIXTURES / "ir_feed_biib_2026-10-03.xml").read_text()
_BIIB = "BIIB|https://investors.biogen.com/news-releases/news-release-details/"
EMPAVELI = _BIIB + "phase-3-pediatric-empaveli-data-published-clinical-journal"
LITIFILIMAB = _BIIB + "biogens-litifilimab-demonstrates-rapid-and-durable-efficacy-new"

# Taken before any test patches the clock, so a day below is a plain date and the
# classes made from it do not stack on one another.
_REAL_DATE = dt.date


def _on(monkeypatch, year, month, day):
    """Set the wall clock press_releases reads to one day."""
    fixed = _REAL_DATE(year, month, day)

    class _Day(_REAL_DATE):
        @classmethod
        def today(cls):
            return fixed

    monkeypatch.setattr(pr.dt, "date", _Day)


def _biogen_run(path, monkeypatch, xml):
    """One day's read of Biogen's feed into the database at ``path``."""
    conn = db.get_connection(path)
    conn.execute("INSERT OR IGNORE INTO companies (id, ticker, name, ir_rss_url)"
                 " VALUES (1, 'BIIB', 'Biogen Inc', 'https://example.test/rss.xml')")
    conn.commit()
    conn.close()
    monkeypatch.setattr("fetchers.press_ir.urllib.request.urlopen",
                        lambda *a, **k: _Response(xml))
    fetcher = PressIrFetcher("BIIB", db_path=path)
    fetcher.force = True        # the feed is read every day, whatever the TTL says
    assert fetcher.run().errors == []


def _press_changes(path):
    return [c["entity_key"] for c in _rows(
        path, "SELECT entity_key FROM changes WHERE field = 'press release' ORDER BY id")]


def _next_day_database(tmp_path, first, how):
    """The database the second day's run starts from, by each route the workflow takes.

    Restored is yesterday's file carried over whole. Rebuilt is the history export loaded
    into a new file, which is how every scheduled run began until 2026-10-29 and how one
    still begins whenever the restore is refused: the changes table whole, and news,
    which the export leaves out, empty.
    """
    if how == "restored":
        return first
    import history
    history.export(first, tmp_path / "history")
    second = str(tmp_path / "day2.db")
    history.rebuild(second, tmp_path / "history")
    assert _press_changes(second) == _press_changes(first)
    assert _rows(second, "SELECT COUNT(*) c FROM news")[0]["c"] == 0
    return second


@pytest.mark.parametrize("how", ["restored", "rebuilt"])
def test_a_release_is_a_change_on_the_first_day_and_not_the_next(tmp_path, monkeypatch, how):
    """The EMPAVELI paper of 2026-09-17 was written to changes on seventeen days and the
    litifilimab readout on twenty, because the only test of "already seen" was the news
    table and a rebuilt database has none. A release is reported the day it is first
    read, and the day after reports only what is new since."""
    first = str(tmp_path / "day1.db")
    db.init(first)
    _on(monkeypatch, 2026, 10, 2)
    _biogen_run(first, monkeypatch, BIIB_DAY_1)
    assert _press_changes(first) == [EMPAVELI]

    second = _next_day_database(tmp_path, first, how)
    _on(monkeypatch, 2026, 10, 3)
    _biogen_run(second, monkeypatch, BIIB_DAY_2)
    assert _press_changes(second) == [EMPAVELI, LITIFILIMAB]
    # And every release is in news again, which is what a rebuild is expected to cost.
    assert (_rows(second, "SELECT COUNT(*) c FROM news")[0]["c"]
            == len(pr.parse_feed(BIIB_DAY_2)))


def _announce(path, ticker, title, url, published, today, detected=None):
    """Record one classified release as the fetchers would, and return record's counts.
    ``detected`` backdates the change it wrote, since the table stamps the wall clock."""
    kind, ahead = pr.classify(title)
    conn = db.get_connection(path)
    cid = conn.execute("SELECT id FROM companies WHERE ticker = ?", (ticker,)).fetchone()[0]
    rows = [{"company_id": cid, "ticker": ticker, "title": title, "url": url,
             "published": published, "kind": kind, "ahead": ahead,
             "stated_date": pr.stated_date(title, today=today) if ahead else None}]
    counts = pr.record(conn, rows, "press_ir", today=today)
    if detected:
        conn.execute("UPDATE changes SET detected_at = ? WHERE entity_key = ?",
                     (detected, f"{ticker}|{url}"))
    conn.commit()
    conn.close()
    return counts


def _forget_news(path):
    """What a rebuild from history leaves of news: nothing."""
    conn = db.get_connection(path)
    conn.execute("DELETE FROM news")
    conn.commit()
    conn.close()


def test_a_release_reported_under_its_old_link_is_not_reported_under_its_new_one(tmp_path):
    """BioMarin's POMBILITI data was reported from investors.biomarin.com for a week and
    then, from 2026-10-10, as new again from biomarin.com. News catches a moved link only
    while it still holds the old row, and a rebuilt database does not."""
    path = _company(tmp_path, "BMRN", "BioMarin Pharmaceutical Inc", "")
    title = ("BioMarin Announces Five-Year Phase 3 Data for POMBILITI® (cipaglucosidase"
             " alfa-atga) + OPFOLDA® (miglustat) at World Muscle Society Annual Congress")
    today = dt.date(2026, 10, 10)
    assert _announce(path, "BMRN", title, "https://investors.biomarin.com/news/pombiliti",
                     "2026-10-02", today, detected="2026-10-03 11:29:55")[1] == 1
    _forget_news(path)
    written, changed, _ = _announce(
        path, "BMRN", title.replace("®", ""), "https://www.biomarin.com/news/pombiliti",
        "2026-10-02", today)
    assert (written, changed) == (1, 0)


def test_a_headline_reported_last_quarter_is_reported_again_this_quarter(tmp_path):
    """The bound on a headline match. The June dividend was detected in June, before
    September's was published, so it cannot be the same release."""
    path = _company(tmp_path, "BMY", "Bristol-Myers Squibb Co", "")
    title = "Bristol Myers Squibb Announces Dividend"
    assert _announce(path, "BMY", title, "https://q4.example/d1", "2026-06-17",
                     dt.date(2026, 6, 18), detected="2026-06-18 06:10:00")[1] == 1
    _forget_news(path)
    assert _announce(path, "BMY", title, "https://q4.example/d2", "2026-09-16",
                     dt.date(2026, 9, 17))[1] == 1
    # The same url is the same release however long ago it was reported.
    _forget_news(path)
    assert _announce(path, "BMY", title, "https://q4.example/d1", "2026-06-17",
                     dt.date(2026, 6, 19))[1] == 0


def test_a_decision_date_reaches_the_calendar_once(tmp_path):
    """A PDUFA date stays ahead for months, so with no test but the news insert a
    rebuilt database would have written the same catalyst every day until it came."""
    path = _company(tmp_path, "AZN", "AstraZeneca PLC", "")
    title = "FDA sets PDUFA date of 12 March 2027 for camizestrant"
    url = "https://example.test/camizestrant-pdufa"
    assert _announce(path, "AZN", title, url, "2026-10-01", dt.date(2026, 10, 2)) == (1, 1, 1)
    _forget_news(path)
    assert _announce(path, "AZN", title, url, "2026-10-01", dt.date(2026, 10, 3)) == (1, 0, 0)
    assert _rows(path, "SELECT COUNT(*) c FROM catalysts")[0]["c"] == 1


def test_an_equisolve_feed_s_two_digit_years_are_read():
    """Equisolve's investor sites date items "Wed, 02 Dec 26 07:30:00 -0500", which RFC
    822 allows; until 2026-12-05 every such item came out undated."""
    import pathlib
    import press_releases
    xml = (pathlib.Path(__file__).parent / "fixtures" / "ir_feed_equisolve_abeo.xml").read_text()
    items = press_releases.parse_feed(xml)
    assert len(items) == 3
    assert all(i["published"] and i["published"].startswith("2026-") for i in items)
    assert items[0]["published"] == "2026-12-02"
    assert press_releases._as_date("Thu, 03 Dec 2026 13:33:11 GMT") == "2026-12-03"
    assert press_releases._as_date("not a date") is None


def test_a_release_stored_undated_takes_the_date_the_feed_now_gives(tmp_path):
    """Abeona's, Atara's and Cabaletta's items were stored undated before the two-digit
    year was read (2026-12-05); the url being the key, no later read dated them, and the
    results check read the three feeds as returning nothing until 2026-12-11."""
    path = _company(tmp_path, "BMY", "Bristol-Myers Squibb Co", "")
    assert _record(path, "Atara reports third quarter results", "https://q4.example/r", None) == 1
    assert _record(path, "Atara reports third quarter results", "https://q4.example/r",
                   "2026-11-10") == 0
    assert _rows(path, "SELECT published_at FROM news") == [{"published_at": "2026-11-10"}]
    # A dated row is never moved by a later read.
    assert _record(path, "Atara reports third quarter results", "https://q4.example/r",
                   "2026-11-12") == 0
    assert _rows(path, "SELECT published_at FROM news") == [{"published_at": "2026-11-10"}]
