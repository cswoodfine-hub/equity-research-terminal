"""A company's acquisitions joined into one record a deal (deal_dossier.py), the tranche
register (deal_payments.py) and the page built from them (frontend/acquisitions_view.py).

What can go wrong: a figure the ledger does not hold drawn as a nought, a contingent
maximum read as money paid, a deal that has not closed shown as owned, a row that is not
a deal listed as one, or a tranche nobody can check against a filing being read.
"""

import html
import pathlib
import re
import sys

import db
import deal_dossier as D
import deal_payments as P

FRONTEND = pathlib.Path(__file__).resolve().parents[2] / "frontend"
if str(FRONTEND) not in sys.path:
    sys.path.insert(0, str(FRONTEND))

import acquisitions_view as AQ  # noqa: E402

BANNED = ("additionally", "highlight", "underscore", "pivotal", "showcase", "testament")
HEAD = ("ticker,target,asset,event_date,status,accounting,upfront_musd,contingent_musd,"
        "total_musd,announced_value,phase,sponsor_names,source,quote,note\n")


def _visible(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def _book(tmp_path):
    path = str(tmp_path / "d.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AAA', 'Acquirer')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                 " VALUES (10, 1, 'wonderdrug', 0)")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                 " VALUES (11, 1, 'TGT-200', 0)")
    conn.execute("INSERT INTO trials (nct_id, asset_id, sponsor_company_id, title, phase,"
                 " overall_status, lead_sponsor, source) VALUES ('NCT00000001', 11, 1, 't',"
                 " 'Phase 1', 'Recruiting', 'Target Bio, Inc.', 'ctgov')")
    conn.execute("INSERT INTO assumptions (asset_id, region, scenario, key, value, source)"
                 " VALUES (10, 'US', 'base', 'pos', 0.4, 'test')")
    conn.commit()
    conn.close()
    ledger = tmp_path / "acquisitions.csv"
    ledger.write_text(
        HEAD
        + 'AAA,"Target Bio, Inc.",wonderdrug (WDR-1),2026-06-24,completed,asset acquisition,'
          '900,1100,,cash of $0.9bn and up to $1.1bn in milestones,Phase 2,,acc-1,"the words",n\n'
        + "AAA,Pending Pharma,,2026-11-01,agreed,,,,,,,,acc-2,q,\n"
        + "AAA,Rumoured Bio,,2026-10-01,not an acquisition,,,,,,,,s,q,\n"
        + "BBB,Someone Else,,2026-09-01,completed,,500,,,,,,s,q,\n")
    return path, ledger


def test_a_deal_is_joined_with_its_assets_and_says_how_far_it_has_got(tmp_path):
    path, ledger = _book(tmp_path)
    got = D.for_company(path, "aaa", ledger_path=ledger)
    assert [d["target"] for d in got["deals"]] == ["Pending Pharma", "Target Bio, Inc."]
    closed = got["deals"][1]
    assert (closed["upfront_musd"], closed["contingent_musd"], closed["total_musd"]) \
        == (900.0, 1100.0, 2000.0)
    # One asset by the ledger's name, one through the target's own study.
    assert {a["name"]: a["modelled"] for a in closed["assets"]} \
        == {"wonderdrug": True, "TGT-200": False}
    assert closed["stage"] == "modelled" and "tranches" in closed["waiting_on"]
    pending = got["deals"][0]
    assert pending["total_musd"] is None and pending["stage"] == "logged"
    assert "no figure" in pending["waiting_on"]
    assert D.for_company(path, "ZZZ", ledger_path=ledger) is None


def test_a_tranche_needs_a_trigger_and_the_filing_s_words(tmp_path):
    reg = tmp_path / "pay.csv"
    reg.write_text(
        "ticker,target,kind,amount_musd,amount_text,trigger,deadline,source,quote,note\n"
        'AAA,"Target Bio, Inc.",regulatory,600,up to $600m,first US approval,2030-01-01,a,"q",\n'
        'AAA,"Target Bio, Inc.",cvr,,$4.60 a share,Phase 3 start,,a,"q",\n'
        'AAA,"Target Bio, Inc.",regulatory,100,,approval,,a,,\n'          # no quote
        'AAA,"Target Bio, Inc.",bonus,100,,approval,,a,"q",\n'            # not a kind
        'AAA,"Target Bio, Inc.",commercial,100,,,,a,"q",\n')              # no trigger
    rows = P.rows(reg)
    assert [(r["kind"], r["amount_musd"]) for r in rows] == [("regulatory", 600.0), ("cvr", None)]
    assert len(P.for_deal("aaa", "Target Bio Inc", reg)) == 2
    assert P.for_deal("AAA", "Another Company", reg) == []


def test_every_tranche_on_file_quotes_a_filing():
    for r in P.rows():
        assert r["source"] and r["quote"] and r["trigger"], r
        assert r["amount_musd"] is not None or r["amount_text"], r


def test_the_deal_page_never_reads_a_missing_figure_as_nought_or_a_maximum_as_paid(tmp_path):
    path, ledger = _book(tmp_path)
    got = D.for_company(path, "AAA", ledger_path=ledger)
    closed = _visible(AQ.dossier_html(got["deals"][1]))
    assert "Closed on 24 Jun 2026. $900mm is paid, and up to $1.1bn may follow." in closed
    assert "Paid $900mm" in closed and "Still to pay, at most $1.1bn" in closed
    assert "Total $2.0bn" in closed
    assert "The ledger holds that total and not its parts" in closed
    assert "not netted" in closed and "not in any forecast" in closed
    # The four stages in order, the one reached marked, and what it waits on.
    markup = AQ.dossier_html(got["deals"][1])
    assert '<span class="on">modelled</span>' in markup and 'class="todo"' not in markup
    assert "waiting on the tranches of its contingent payments" in closed
    pending = _visible(AQ.dossier_html(got["deals"][0]))
    assert "at a price the ledger does not hold" in pending
    assert "the acquirer does not own it yet" in pending
    assert "No figure for this deal has been read from a filing" in pending
    assert '<span class="on">logged</span>' in AQ.dossier_html(got["deals"][0])
    assert AQ.dossier_html(None) == ""
    assert not any(w in (closed + pending).lower() for w in BANNED)
    assert "\u2014" not in closed + pending 
    assert "$0mm" not in closed + pending and "$0.0bn" not in closed + pending


def test_a_tranche_keeps_a_per_share_amount_in_the_filing_s_words():
    deal = {"target": "T", "status": "completed", "event_date": "2026-06-24",
            "upfront_musd": 7800.0, "contingent_musd": 2300.0, "total_musd": 10100.0,
            "stage": "terms read", "waiting_on": None, "assets": [], "payments": [
                {"kind": "cvr", "amount_musd": None, "amount_text": "$4.60 a share",
                 "trigger": "Phase 3 start", "deadline": "", "note": "as filed"},
                {"kind": "regulatory", "amount_musd": 600.0, "amount_text": "",
                 "trigger": "approval", "deadline": "2030-01-01", "note": "as filed"}]}
    text = _visible(AQ.dossier_html(deal))
    assert "contingent value right $4.60 a share on Phase 3 start · no deadline stated" in text
    assert "regulatory milestone $600mm on approval · by 1 Jan 2030" in text
    assert text.count("as filed") == 1                      # a shared note is said once
    assert AQ.money(725) == "$725mm" and AQ.money(7500) == "$7.5bn" and AQ.money(None) == "no free data"


def test_the_price_is_set_against_the_book_only_where_both_are_on_file():
    deal = {"status": "completed", "event_date": "2026-06-24", "total_musd": 7500.0,
            "upfront_musd": 6000.0, "contingent_musd": 1500.0, "stage": "modelled",
            "book_value_musd": 260.0, "payments": [],
            "assets": [{"name": "cleminorexton", "modelled": True, "phases": ["Phase 2"],
                        "value": {"rnpv_share": 260.0},
                        "next": {"expected_date": "2026-12", "title": "Phase 2 readout"}},
                       {"name": "ORX142", "modelled": False, "phases": []}]}
    markup = AQ.dossier_html(deal)
    text = _visible(markup)
    assert 'class="p" style="width:100.0%"' in markup and 'class="k" style="width:3.5%"' in markup
    assert "at 3% of the price" in text
    assert "cleminorexton Phase 2 2026-12 · Phase 2 readout $260mm" in text
    assert "ORX142 no phase on file no dated event not modelled" in text
    bare = _visible(AQ.dossier_html(dict(deal, book_value_musd=None)))
    assert "the company's forecast has not been read since the app started" in bare


def test_a_bar_is_solid_for_what_is_paid_and_open_for_what_is_still_to_pay():
    closed = {"status": "completed", "total_musd": 2000.0, "upfront_musd": 900.0,
              "contingent_musd": 1100.0}
    assert AQ.split(closed) == (900.0, 1100.0, 0.0)
    # Nothing is paid on a deal that has not closed: the upfront is owed with the rest.
    assert AQ.split(dict(closed, status="agreed")) == (0.0, 2000.0, 0.0)
    # One figure and no parts: how much was paid is not on file, so it is neither.
    assert AQ.split({"status": "completed", "total_musd": 2900.0}) == (0.0, 0.0, 2900.0)
    assert AQ.split({"status": "completed"}) == (None, None, None)
    # An upfront alone is paid in full, and a total above it is still to pay.
    assert AQ.split({"status": "completed", "total_musd": 500.0, "upfront_musd": 500.0}) \
        == (500.0, 0.0, 0.0)


def test_the_list_is_the_expiries_form_with_a_bar_scaled_to_the_largest_deal():
    deals = [
        {"target": "Small Bio", "status": "agreed", "event_date": "2026-11-16",
         "total_musd": 1000.0, "assets": []},
        {"target": "Big Pharma Co", "status": "completed", "event_date": "2026-06-24",
         "total_musd": 4000.0, "upfront_musd": 3000.0, "contingent_musd": 1000.0,
         "assets": [{"modelled": True}, {"modelled": False}]},
        {"target": "No Figure Inc", "status": "announced", "event_date": "2026-05-01",
         "total_musd": None, "assets": []},
    ]
    rows = AQ.rows({"deals": deals})
    assert [r["id"] for r in rows] == [0, 1, 2]              # a click returns the deal's place
    first, second, third = (r["html"] for r in rows)
    assert 'class="o" style="width:25.0%"' in first and 'class="p"' not in first
    assert 'class="p" style="width:75.0%"' in second and 'class="o" style="width:25.0%"' in second
    assert '<span class="b"></span>' in third and 'class="v none"' in third
    assert _visible(first) == "16 Nov 2026 Small Bio agreed, not closed · no asset in the pipeline 1.0bn"
    assert _visible(second) == "24 Jun 2026 Big Pharma Co closed · 1 of 2 modelled 4.0bn"
    assert _visible(third).endswith("no figure")
    assert "$3.0bn paid, $1.0bn still to pay at most. Open the deal." in html.unescape(second)
    assert "the deal has not closed" in html.unescape(first)
    # The newest five as rows, the rest under one fold a triangle opens, each with its own
    # place so a click on it still says which deal, and every bar on the one scale.
    many = {"deals": [deals[1]] * 6 + [dict(deals[1], total_musd=8000.0, upfront_musd=8000.0,
                                            contingent_musd=None)]}
    got = AQ.rows(many)
    assert [r["id"] for r in got] == [0, 1, 2, 3, 4, None]
    fold = got[-1]["html"]
    assert fold.startswith('<details class="ki-aq-more"><summary') and "2 more" in fold
    assert 'data-id="5" tabindex="0" role="button"' in fold and 'data-id="6"' in fold
    assert 'class="p" style="width:37.5%"' in got[0]["html"]      # 3,000 of the 8,000 in the fold
    assert "<details" not in "".join(r["html"] for r in AQ.rows({"deals": deals}))
    assert AQ.rows({"deals": []}) == []
    key = _visible(AQ.key_html())
    assert "paid" in key and "still to pay" in key and "not split on the ledger" in key
    # The rows are drawn in a frame of their own, so their rules travel with them.
    assert ".ki-aq" in AQ.ROW_CSS and "focus-visible" in AQ.ROW_CSS


# The price paid on a deal that closed after the acquirer's balance sheet comes off net
# cash until a later balance sheet arrives (acquisitions.paid_after,
# forecast_view._paid_after). Novartis valued off its 2025 year end still held the
# $11.7bn it paid for Avidity in February 2026.

def test_only_closed_deals_after_the_balance_sheet_are_listed_with_their_upfront(tmp_path):
    import acquisitions
    _path, ledger = _book(tmp_path)
    got = acquisitions.paid_after("AAA", "2025-12-31", path=ledger)
    assert [(r["target"], r["closed"], r["upfront_musd"]) for r in got] == [
        ("Target Bio, Inc.", "2026-06-24", 900.0)]      # agreed and removed rows are not
    assert acquisitions.paid_after("AAA", "2026-06-30", path=ledger) == []   # filed since
    assert acquisitions.paid_after("AAA", "2026-06-24", path=ledger) == []   # closed that day
    assert acquisitions.paid_after("AAA", "2025", path=ledger) == []         # no full date
    assert acquisitions.paid_after("AAA", None, path=ledger) == []


def test_a_deal_with_no_upfront_is_listed_and_nets_nothing(tmp_path, monkeypatch):
    import acquisitions
    import forecast_view as fv
    monkeypatch.setattr(acquisitions, "paid_after", lambda t, a, path=None: [
        {"target": "Known", "asset": "", "closed": "2026-03-01", "upfront_musd": 1200.0,
         "source": "s"},
        {"target": "Unread", "asset": "", "closed": "2026-04-01", "upfront_musd": None,
         "source": "s"}])
    got = fv._paid_after(None, str(tmp_path / "none.db"), "AAA", "2025-12-31", "USD")
    assert got["total"] == 1200.0
    assert [r["amount"] for r in got["rows"]] == [1200.0, None]
    assert got["rows"][0]["rate"] is None                 # a dollar filer uses no rate


def test_a_euro_filer_takes_the_dollar_price_off_at_the_rate_its_value_is_read_at(
        tmp_path, monkeypatch):
    import acquisitions
    import forecast_view as fv
    import fx
    monkeypatch.setattr(acquisitions, "paid_after", lambda t, a, path=None: [
        {"target": "Perfuse", "asset": "", "closed": "2026-06-17", "upfront_musd": 300.0,
         "source": "s"}])
    monkeypatch.setattr(fx, "latest_usd_rates",
                        lambda db_path=None: {"EUR": 1.2, "as_of": "2026-11-30"})
    got = fv._paid_after(None, "x.db", "BAYN", "2025-12-31", "EUR")
    assert round(got["total"], 6) == 250.0               # 300 dollars at 1.2 a euro
    assert got["rows"][0]["rate_as_of"] == "2026-11-30"
    monkeypatch.setattr(fx, "latest_usd_rates", lambda db_path=None: {})
    got = fv._paid_after(None, "x.db", "BAYN", "2025-12-31", "EUR")
    assert got["total"] is None and got["rows"][0]["amount"] is None   # no rate, no guess


def test_the_deal_page_says_how_the_price_stands_in_the_value(tmp_path, monkeypatch):
    path, ledger = _book(tmp_path)
    held = {"sotp": {"balance_sheet_as_of": "2025-12-31", "paid_after_rows": [
        {"target": "Target Bio, Inc.", "amount": 750.0, "currency": "GBP",
         "rate_as_of": "2026-11-30"}]}, "modelled": []}
    monkeypatch.setattr(D, "_held", lambda ticker: held)
    deal = next(d for d in D.for_company(path, "AAA", ledger)["deals"]
                if d["target"] == "Target Bio, Inc.")
    assert deal["in_value"]["how"] == "netted"
    text = _visible(AQ.dossier_html(deal))
    assert "£750mm off net cash" in text and "31 Dec 2025" in text
    assert "rate of 30 Nov 2026" in text
    held["sotp"] = {"balance_sheet_as_of": "2026-09-30", "paid_after_rows": []}
    deal = next(d for d in D.for_company(path, "AAA", ledger)["deals"]
                if d["target"] == "Target Bio, Inc.")
    assert deal["in_value"]["how"] == "in the filing"
    assert "already carries it" in _visible(AQ.dossier_html(deal))
    pending = next(d for d in D.for_company(path, "AAA", ledger)["deals"]
                   if d["status"] == "agreed")
    assert pending["in_value"] is None                   # not paid, nothing to say
    monkeypatch.setattr(D, "_held", lambda ticker: None)
    deal = D.for_company(path, "AAA", ledger)["deals"][0]
    assert deal["in_value"] is None                      # cold forecast, says nothing
    for word in BANNED:
        assert word not in text.lower()
    assert "—" not in text


# Each tranche says what it waits on in a form a forecast can place: the book's asset it
# rides on, the event (a phase start, an approval, a sales threshold), where, and by
# when. The filing's own words stay in ``trigger``.

def test_a_tranche_row_reads_its_asset_event_and_threshold(tmp_path):
    path = tmp_path / "p.csv"
    path.write_text(
        ",".join(P.FIELDS) + "\n"
        + "AAA,Target,commercial,750,up to $750m,annual US net sales milestones,,3549,sales,,US,1000,s,q,\n"
        + "AAA,Target,cvr,,$1.00 a share,a Phase 3 start,2030-01-01,,phase_start,Phase 3,,,s,q,\n"
        + "AAA,Target,cvr,,$1.00 a share,something,,x,sometime,,,,s,q,\n")
    got = P.rows(path)
    assert (got[0]["asset_id"], got[0]["event"], got[0]["region"], got[0]["sales_musd"]) == (
        3549, "sales", "US", 1000.0)
    assert (got[1]["asset_id"], got[1]["event"], got[1]["phase"], got[1]["deadline"]) == (
        None, "phase_start", "Phase 3", "2030-01-01")
    assert got[2]["asset_id"] is None and got[2]["event"] is None   # unreadable, not guessed


def test_the_register_on_file_is_whole():
    rows = P.rows()
    assert rows, "the register is empty"
    for r in rows:
        assert r["event"] in P.EVENTS, r
        assert r["amount_musd"] is not None or r["amount_text"], r
        if r["event"] == "phase_start":
            assert r["phase"] or r["asset_id"] is None, r
    on_assets = {(r["ticker"], r["asset_id"]) for r in rows if r["asset_id"]}
    assert ("LLY", 3550) in on_assets and ("INCY", 3549) in on_assets


def test_the_deal_page_names_the_asset_a_tranche_rides_on(tmp_path):
    deal = {"target": "T", "status": "completed", "contingent_musd": 1000.0,
            "assets": [{"asset_id": 7, "name": "wonderdrug"}],
            "payments": [
                {"kind": "cvr", "amount_musd": None, "amount_text": "$1.00 a share",
                 "trigger": "a Phase 3 start", "deadline": "2030-01-01", "asset_id": 7},
                {"kind": "cvr", "amount_musd": None, "amount_text": "$1.00 a share",
                 "trigger": "approval of another", "deadline": None, "asset_id": None}]}
    text = _visible(AQ._tranches(deal))
    assert "rides on wonderdrug" in text and "1 Jan 2030" in text
    assert "on a programme the book does not hold" in text
