"""The Universe tab's day list: the fortnight's headlines in one read (backend/recent_news.py)
and each day's stories told once (frontend/universe_board_view.news_days). The headlines are
the book's own of December 2026."""
import datetime as dt
import pathlib
import sys

import pytest

import db
import recent_news as RN

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import universe_board_view as BV  # noqa: E402

TODAY = dt.date(2026, 12, 31)
NAMES = {"AZN": "AstraZeneca PLC", "MRK": "Merck & Co., Inc.", "MRNA": "Moderna, Inc.", "SNY": "Sanofi",
         "SANA": "Sana Biotechnology", "NVS": "Novartis AG", "GILD": "Gilead Sciences, Inc.", "PFE": "Pfizer Inc."}


def _read(*rows, moves=None):
    return {"from": "2026-12-18", "to": "2026-12-31", "names": NAMES, "moves": moves or {},
            "news": [{"ticker": r[0], "source": r[1], "title": r[2], "published_at": r[3],
                      "url": f"https://x.test/{r[4] if len(r) > 4 else i}"} for i, r in enumerate(rows)]}


def _day(read, day="2026-12-22"):
    return next(x["rows"] for x in BV.news_days(read) if x["d"] == day)


def test_every_day_of_the_fortnight_is_there():
    days = BV.news_days(_read())
    assert [days[0]["d"], days[-1]["d"], len(days)] == ["2026-12-18", "2026-12-31", 14]
    assert BV.news_days(None) == []


def test_a_release_its_filing_and_the_pulse_are_one_story():
    [row] = _day(_read(
        ("AZN", "edgar_8k", "6-K: SAPHNELO MET PRIMARY ENDPOINT IN PHIII CLE TRIAL", "2026-12-22"),
        ("AZN", "press_ir", "Saphnelo LAVENDER Phase III trial met primary endpoint and all key secondary endpoints", "2026-12-22"),
        ("AZN", "pulse", "AstraZeneca (AZN): Saphnelo hits the primary endpoint in Phase 3 LAVENDER in cutaneous lupus", "2026-12-22"),
        moves={"AZN": [["2026-12-22", .0101]]}))
    assert row["kw"] == "Trial" and row["from"] == "release, filing, pulse (AI)" and row["m"] == .0101
    # The pulse says it in fewer words; the link is the company's own release.
    assert row["h"].startswith("Saphnelo hits the primary endpoint") and row["u"].endswith("/1")


def test_two_stories_of_one_company_stay_two():
    rows = _day(_read(
        ("AZN", "press_ir", "Update on volrustomig clinical development programme", "2026-12-22"),
        ("AZN", "press_ir", "Saphnelo LAVENDER Phase III trial met primary endpoint", "2026-12-22"),
        ("AZN", "pulse", "AstraZeneca (AZN) licenses an inhaled antisense oligo from SpliSense for up to $440m", "2026-12-22")))
    assert len(rows) == 3


def test_one_story_told_by_two_companies_names_both():
    [row] = _day(_read(
        ("MRNA", "press_ir", "Merck and Moderna Receive U.S. FDA Priority Review for Intismeran Autogene Plus KEYTRUDA in Melanoma", "2026-12-22"),
        ("MRK", "pulse", "Merck (MRK) / Moderna (MRNA): FDA accepts the intismeran + Keytruda BLA with priority review in melanoma", "2026-12-22")))
    assert set(row["tk"]) == {"MRK", "MRNA"}


def test_a_filing_that_says_only_that_it_was_filed_is_left_out():
    assert _day(_read(
        ("SANA", "edgar_8k", "8-K: Material agreement signed", "2026-12-22"),
        ("SNY", "edgar_8k", "6-K: 6-k", "2026-12-22"),
        ("GILD", "edgar_8k", "8-K: Regulation FD disclosure, Financial statements and exhibits", "2026-12-22"))) == []


def test_an_old_fda_page_with_a_new_date_is_not_todays_news():
    """On 29 December 2026 FDA's drug feed dated its page on Imcivree's 2022 approval that day."""
    assert _day(_read(("NVS", "fda_drugs", "FDA approves add-on therapy to lower cholesterol among certain high-risk adults",
                       "2026-12-22"))) == []


def test_a_story_that_only_names_us_is_listed_once_with_no_move_of_ours():
    title = "Cogent Biosciences (COGT): FDA extends the bezuclastinib PDUFA from 30 Dec to 30 Mar 2027 so a REMS can be set up"
    [row] = _day(_read(("SNY", "pulse", title, "2026-12-22", "c"), ("PFE", "pulse", title, "2026-12-22", "c"),
                       moves={"SNY": [["2026-12-22", -.0101]]}))
    assert row["tk"] == ["SNY", "PFE"] and row["m"] is None


def test_what_can_move_a_share_leads_and_a_conference_comes_last():
    rows = _day(_read(
        ("GILD", "press_ir", "Gilead Sciences to Present at Upcoming J.P. Morgan 2027 Healthcare Conference", "2026-12-22"),
        ("GILD", "press_ir", "FDA Approves ZENDDMYA for Multiple Myeloma", "2026-12-22")))
    assert [r["kw"] for r in rows] == ["Approval", "Event"]


def test_a_shut_day_takes_the_next_sessions_move():
    [row] = _day(_read(("GILD", "press_ir", "FDA Approves ZENDDMYA for Multiple Myeloma", "2026-12-27"),
                       moves={"GILD": [["2026-12-24", .5], ["2026-12-28", .02]]}), "2026-12-27")
    assert row["m"] == .02


# --- the read -----------------------------------------------------------------------------
@pytest.fixture
def book(tmp_path):
    path = str(tmp_path / "n.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AZN', 'AstraZeneca'), (2, 'PFE', 'Pfizer')")
    for day, close, bar in (("2026-12-17", 100, "1d"), ("2026-12-18", 110, "1d"), ("2026-12-18 15:30", 55, "15m"),
                            ("2026-12-21", 99, "1d")):
        conn.execute("INSERT INTO prices (company_id, as_of, close, interval) VALUES (1, ?, ?, ?)", (day, close, bar))
    for i, (co, day) in enumerate(((1, "2026-12-18"), (1, "2026-12-17"), (2, "2026-12-31T09:00:00"))):
        conn.execute("INSERT INTO news (company_id, source, title, url, published_at) VALUES (?, 'press_ir', ?, ?, ?)",
                     (co, f"story {i}", f"https://x.test/{i}", day))
    conn.commit()
    conn.close()
    return path


def test_the_read_is_a_fortnight_with_each_sessions_move(book):
    got = RN.build(book, 14, TODAY)
    assert (got["from"], got["to"]) == ("2026-12-18", "2026-12-31")
    assert [(r["ticker"], r["published_at"]) for r in got["news"]] == [("PFE", "2026-12-31"), ("AZN", "2026-12-18")]
    # From the close before the window, and never from an intraday bar.
    assert got["moves"] == {"AZN": [["2026-12-18", .1], ["2026-12-21", -.1]]}
