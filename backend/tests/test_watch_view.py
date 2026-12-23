"""The watch list as drawn (frontend/watch_view.py): pure, on dicts."""
import datetime as dt
import html
import pathlib
import re
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "frontend"))
import watch_view as WV  # noqa: E402

TODAY = dt.date(2026, 12, 23)


def _text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def _row(**over):
    return {"signal": "Data", "kind": "data readout", "what": "Phase 3, Milvexian",
            "asset": "Milvexian", "phase": "Phase 3", "study": "LIBREXIA-AF",
            "indication": "Atrial Fibrillation", "date": "2026-12-08", "firm": "company period",
            "window": ["2027-01-01", "2027-03-31"], "status": "ahead", "order": "2027-01-01",
            "source_url": "https://x.test/1", "tickers": ["JNJ", "BMY"], **over}


@pytest.mark.parametrize("window, firm, date, said", [
    (["2027-01-01", "2027-03-31"], "company period", "2026-12-08", "Q1 2027"),
    (["2026-10-01", "2026-12-31"], "company period", "2026-10-21", "by 31 Dec"),   # running
    (["2027-01-01", "2027-06-30"], "company period", "2027-01-10", "H1 2027"),
    (["2027-01-01", "2027-12-31"], "company period", "2027-01-10", "2027"),
    (["2027-03-01", "2027-03-31"], "company period", "2027-03", "Mar 2027"),
    (["2027-01-21", "2027-01-21"], "firm day", "2027-01-21", "21 Jan"),
    (["2028-04-01", "2028-04-01"], "firm day", "2028-04-01", "1 Apr 2028"),
    # A registry estimate is never printed as a day.
    (["2027-01-21", "2027-05-21"], "registry estimate", "2027-01-21", "Jan 2027"),
])
def test_a_date_claims_no_more_than_its_source(window, firm, date, said):
    assert WV.when(_row(window=window, firm=firm, date=date), TODAY) == said


def test_a_deal_with_no_closing_date_says_so():
    assert WV.when({"date": None}, TODAY) == "no date"


def test_a_partners_row_names_whose_study_it_is_and_links_its_source():
    markup = WV.row_html(_row(owner="JNJ"), TODAY)
    assert "LIBREXIA-AF, atrial fibrillation (JNJ's study)" in _text(markup)
    assert 'href="https://x.test/1"' in markup


def test_an_untied_study_is_named_by_its_compound_code():
    name, _ = WV.parts(_row(asset=None, what="Phase 2, Study to Evaluate Safety of BMS-986435/MYK"))
    assert name == "BMS-986435"


def test_what_has_happened_comes_before_what_is_ahead():
    cal = {"events": [_row(), _row(signal="Ownership", kind="13F", what="13F due", scope="all")],
           "landed": [_row(status="landed", outcome="missed", landed_on="2026-12-21")],
           "reported": [_row(status="reported", what="Johnson & Johnson (JNJ): it failed")],
           "due": [], "undated": [{"signal": "Deals and policy", "kind": "deal", "date": None,
                                   "what": "Purchase of Halia", "status": "ahead"}]}
    text = _text(WV.company_html(cal, TODAY))
    assert text.index("missed") < text.index("reported") < text.index("Q1 2027")
    assert "It failed" in text and "Johnson & Johnson (JNJ)" not in text
    assert "no date Purchase of Halia" in text
    assert "Management Nothing on file." in text


def test_a_row_nobody_has_checked_or_reviewed_says_so():
    text = _text(WV.row_html(_row(unchecked_since="2026-12-01", unreviewed=True), TODAY))
    assert "not checked since 1 Dec 2026" in text and "unreviewed" in text


def test_text_from_a_source_cannot_write_markup():
    assert "<script" not in WV.row_html(_row(asset="<script>x", what="<script>"), TODAY)


def test_the_universe_band_joins_one_days_expiries_and_ranks_the_largest():
    loe = [_row(kind="loss of exclusivity", what=n, asset=n, tickers=[t], date="2026-12-31",
                firm="patent or exclusivity", window=["2026-12-31"] * 2, source_url=None)
           for n, t in (("Perjeta", "ROG"), ("Opsumit", "JNJ"))]
    big = _row(asset="Big", tickers=["DYN"], stake={"pct_of_price": 0.216, "per_share": 4.0})
    mid = _row(asset="Mid", tickers=["AMGN"], stake={"pct_of_price": 0.01, "per_share": 1.0})
    cal = {"events": [mid, *loe, big], "busiest": [{"ticker": "DYN", "name": "Dyne", "events": 1}],
           "quiet": [1, 2], "quiet_due": 3, "days": 30}
    text = _text(WV.universe_html(cal, TODAY))
    assert "ROG +1 2 products lose US exclusivity: Perjeta (ROG), Opsumit (JNJ)" in text
    largest = text[text.index("Largest at stake"):]
    assert largest.index("Big") < largest.index("Mid") and "22%" in largest
    assert "5 more are registry estimates" in text


def test_key_insights_gains_what_its_own_list_cannot_hold_and_nothing_twice():
    own = [{"date": "2026-12-31", "asset": "Milvexian", "tip": "x · NCT05702034"},
           {"date": "2027-06-01", "asset": "Cobenfy", "tip": "y · NCT0001"}]
    cal = {"landed": [_row(status="landed", outcome="missed", landed_on="2026-12-14",
                           nct_id="NCT05702034", owner="JNJ")],
           "events": [_row(owner="JNJ", nct_id="NCT05757869"), _row(nct_id="NCT0001"),
                      _row(signal="Management", kind="officer", asset=None, order="2027-03-01",
                           what="Chief financial officer steps down"),
                      _row(signal="Management", kind="officer", asset=None,
                           what="Chief medical officer takes up the post"),
                      _row(signal="Ownership", kind="13F", scope="all")]}
    rows = WV.merge(own, cal, TODAY)
    assert [(r["asset"], r.get("short", "")[:6]) for r in rows] == [
        ("Milvexian", "missed"), ("Milvexian", "Phase "), ("CFO", "steps "), ("Cobenfy", "")]
    assert "x.test" in WV.card(rows[0], TODAY)
    assert WV.merge(own, {}, TODAY) == own


def test_a_policy_deadline_that_has_passed_stays_under_policy():
    row = {"signal": WV.DEALS, "kind": "policy", "what": "BIOSECURE list", "date": "2026-12-18",
           "firm": "rule", "status": "due", "window": ["2026-12-18"] * 2, "scope": "all"}
    html = WV.company_html({"events": [], "due": [row], "reported": [], "landed": [],
                            "undated": []}, dt.date(2026, 12, 23))
    assert html.index("Deals and policy") < html.index("BIOSECURE list")


def test_a_meeting_names_who_presents_and_gives_its_days():
    row = {"signal": WV.MANAGEMENT, "kind": "conference", "what": "J.P. Morgan", "firm": "stated",
           "date": "2027-01-11", "window": ["2027-01-11", "2027-01-14"], "status": "ahead",
           "tickers": ["BEAM", "BIIB", "GILD"]}
    html = WV.row_html(row, dt.date(2026, 12, 23), tickers=True)
    assert "11 to 14 Jan" in html and "BEAM +2" in html
    assert "presenting: BEAM, BIIB, GILD" in html
