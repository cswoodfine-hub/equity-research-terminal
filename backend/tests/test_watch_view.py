"""What to watch as rows for the pages' frames (frontend/watch_view.py): what a date may
claim, what a company's own page is left to say, and what the universe's panel leads with."""
import datetime as dt
import pathlib
import sys

import pytest

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import watch_view as WV  # noqa: E402

TODAY = dt.date(2026, 12, 31)


def _r(kind, what, date, **over):
    firm = over.pop("firm", "firm day")
    return {"signal": WV.DATA, "kind": kind, "what": what, "date": date, "firm": firm,
            "window": over.pop("window", [date, date] if date else None), "status": "ahead",
            "order": date, "source_url": "https://x.test/a", **over}


def _cal(**lists):
    return {"events": [], "due": [], "reported": [], "landed": [], "undated": [], **lists}


@pytest.mark.parametrize("window, firm, date, said", [
    (["2027-02-02"] * 2, "firm day", "2027-02-02", "2 Feb"),
    (["2027-01-01", "2027-03-31"], "company period", "2027-03-31", "Q1 2027"),
    (["2027-01-01", "2027-06-30"], "company period", "2027-06-30", "H1 2027"),
    (["2026-10-01", "2026-12-31"], "company period", "2026-12-31", "by 31 Dec"),
    (["2027-01-11", "2027-01-14"], "stated", "2027-01-11", "11 to 14 Jan"),
    # A registry date is when the last patient is measured: a month, never a day.
    (["2027-03-11", "2027-07-09"], WV.REGISTRY, "2027-03-11", "Mar 2027"),
])
def test_a_date_claims_no_more_than_its_source(window, firm, date, said):
    assert WV.when(_r("data readout", "x", date, window=window, firm=firm), TODAY) == said


def test_a_company_row_leaves_out_what_its_page_lists_already():
    cal = _cal(events=[
        _r("PDUFA", "Reblozyl PDUFA, anemia", "2027-03-11", asset="Reblozyl"),
        _r("data readout", "Phase 3, Opdivo", "2027-03-11", asset="Opdivo"),
        _r("loss of exclusivity", "Eliquis", "2027-04-01"),
        _r("data readout", "Phase 3, Milvexian", "2027-01-01", asset="Milvexian", owner="JNJ",
           indication="Atrial Fibrillation"),
        _r("results", "Fourth quarter 2026 results", "2027-02-02", signal=WV.MANAGEMENT)])
    rows = WV.for_company(cal, TODAY)
    assert [(r["x"], r["n"], r["sig"]) for r in rows] == [
        ("Milvexian, atrial fibrillation", "J&J's study", "Data"),
        ("Fourth quarter 2026 results", "", "Management")]
    # Where the page lists the partner's study itself, it is not said twice.
    assert [r["x"] for r in WV.for_company(cal, TODAY, ["Milvexian"])] == ["Fourth quarter 2026 results"]
    # Its result is, since the page files that under the company that ran the study.
    done = _cal(landed=[_r("data readout", "Phase 3, Milvexian", "2026-12-14", asset="Milvexian", owner="JNJ",
                           status="landed", outcome="missed", landed_on="2026-12-14")])
    [row] = WV.for_company(done, TODAY, ["Milvexian"])
    assert (row["word"], row["tone"], row["w"]) == ("Missed", "down", "14 Dec")


def test_what_happened_or_is_late_comes_first_and_no_date_last():
    cal = _cal(
        events=[_r("results", "Results", "2027-02-02", signal=WV.MANAGEMENT)],
        due=[_r("policy", "BIOSECURE list", "2026-12-18", signal=WV.DEALS, status="due", scope="all")],
        undated=[_r("deal", "Purchase of Halia", None, signal=WV.DEALS)])
    rows = WV.for_company(cal, TODAY)
    assert [(r["w"], r["word"], r["sig"], r["all"]) for r in rows] == [
        ("18 Dec", "Due", "Policy", True), ("2 Feb", "", "Management", False), ("no date", "", "Deals", False)]


def test_a_row_nobody_has_reviewed_or_checked_says_so():
    a = WV.row(_r("policy", "List", "2027-02-01", unreviewed=True), TODAY)
    b = WV.row(_r("policy", "List", "2027-02-01", unchecked_since="2026-11-01"), TODAY)
    assert a["flag"] == "unreviewed" and b["flag"] == "not checked since 1 Nov 2026"


def test_only_a_web_address_is_a_link():
    assert WV.row(_r("policy", "x", "2027-02-01", source_url="javascript:alert(1)"), TODAY)["u"] == ""


def test_the_universe_joins_one_days_expiries_and_says_who():
    rows = WV.for_universe(_cal(events=[
        _r("loss of exclusivity", n, "2026-12-31", tickers=[t]) for n, t in
        (("Adcetris", "PFE"), ("Opsumit", "JNJ"), ("Xolair", "ROG"))] + [
        _r("conference", "J.P. Morgan", "2027-01-11", signal=WV.MANAGEMENT, tickers=["BIIB", "GSK", "JNJ"]),
        _r("policy", "Medicare list", "2027-02-01", signal=WV.DEALS, scope="all"),
        _r("officer", "Chief medical officer takes up the post", "2027-01-01", signal=WV.MANAGEMENT, tickers=["BMY"]),
        _r("officer", "Chief financial officer steps down", "2027-03-01", signal=WV.MANAGEMENT, tickers=["BMY"])]), TODAY)
    assert [(r["t"], r["x"]) for r in rows] == [
        ("PFE +2", "3 lose US exclusivity"), ("3 cos", "J.P. Morgan"), ("All", "Medicare list"),
        ("BMY", "Chief financial officer steps down")]
    assert "Adcetris (PFE), Opsumit (JNJ), Xolair (ROG)" in rows[0]["tip"] and "BIIB, GSK, JNJ" in rows[1]["tip"]


def test_an_fda_day_and_a_large_stake_outrank_an_estimate():
    fda, big, est = WV.for_universe(_cal(events=[
        _r("PDUFA", "Enspryng PDUFA", "2027-01-10", asset="Enspryng", tickers=["ROG"]),
        _r("data readout", "Phase 3, Maridebart", "2027-01-21", asset="Maridebart", tickers=["AMGN"],
           firm=WV.REGISTRY, stake={"pct_of_price": .1}),
        _r("data readout", "Phase 2, Litfulo", "2027-01-25", asset="Litfulo", tickers=["PFE"], firm=WV.REGISTRY)]), TODAY)
    assert (fda["k"], big["k"], est["k"]) == (3, 3, 1) and fda["fda"] and fda["x"] == "FDA: Enspryng"


def test_nothing_read_is_nothing_drawn():
    assert WV.for_company(None, TODAY) == [] and WV.for_universe(None, TODAY) == []
