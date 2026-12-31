"""A pending acquisition, from agreed to closed (deal steps 6 and 7).

What can go wrong: a closing read from the wrong filing (an Item 1.01 agreement, a 10-Q,
an old 8-K from before the deal was announced); a quiet pass that writes to the book
anyway; a closed deal still left out of the value, or a pending one counted in it; and a
"with the deal" figure that adds the assets back without taking the price off.
"""

import pathlib
import sys

import pytest

import acquisitions
import db
import deal_closings
import forecast_view
import pending_acquisitions
import watch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "frontend"))
import acquisitions_view  # noqa: E402


def _subs(*filings):
    """An EDGAR submissions answer, newest first, from (form, filed, items) tuples."""
    return {"filings": {"recent": {
        "form": [f[0] for f in filings],
        "filingDate": [f[1] for f in filings],
        "items": [f[2] for f in filings],
        "accessionNumber": [f"0001-26-{i:06d}" for i, _ in enumerate(filings)]}}}


INSMED = _subs(("8-K", "2027-02-10", "2.01,3.01,5.01,9.01"),
               ("10-Q", "2027-02-01", ""),
               ("8-K", "2026-11-24", "1.01,7.01,9.01"),
               ("8-K", "2025-06-01", "2.01"))


def test_the_closing_is_the_first_item_2_01_after_the_announcement():
    filed, accession, items = deal_closings.completion(INSMED, "2026-11-23")
    assert filed == "2027-02-10" and "2.01" in items.split(",")
    # The agreement's 8-K (1.01) is a deal agreed, and a 2.01 from before the
    # announcement is some other deal.
    assert deal_closings.completion(_subs(("8-K", "2026-11-24", "1.01,7.01,9.01")),
                                    "2026-11-23") is None
    assert deal_closings.completion(_subs(("8-K", "2025-06-01", "2.01")), "2026-11-23") is None
    assert deal_closings.completion({}, "2026-11-23") is None
    # Item 2.01 means 2.01, not 2.010 or 12.01.
    assert deal_closings.completion(_subs(("8-K", "2027-01-01", "12.01")), "2026-01-01") is None


REGISTER = ("acquirer,asset,target,announced,terms,basis,target_cik\n"
            "SNY,Brinsupri,Insmed Incorporated,2026-11-23,$175 a share,8-K,1104506\n"
            "SNY,Arikayce Kit,Insmed Incorporated,2026-11-23,$175 a share,8-K,1104506\n"
            "AAA,Drug,No Cik Inc,2026-10-01,cash,8-K,\n")


@pytest.fixture
def book(tmp_path):
    path = str(tmp_path / "t.db")
    db.init(path)
    register = tmp_path / "pending.csv"
    register.write_text(REGISTER)
    return path, register


def test_a_quiet_pass_writes_nothing_and_a_closing_is_written_once(book):
    path, register = book
    asked = []

    def quiet(url):
        asked.append(url)
        return _subs(("8-K", "2026-11-24", "1.01,7.01,9.01"))
    before = pathlib.Path(path).stat().st_mtime_ns
    got = deal_closings.check(path, get=quiet, register_path=register)
    # One request for the one target with a CIK, however many of its assets are listed.
    assert got == {"asked": 1, "found": [], "errors": []}
    assert asked == ["https://data.sec.gov/submissions/CIK0001104506.json"]
    assert pathlib.Path(path).stat().st_mtime_ns == before

    got = deal_closings.check(path, get=lambda url: INSMED, register_path=register)
    assert [(f["ticker"], f["target"], f["closed_on"]) for f in got["found"]] == [
        ("SNY", "Insmed Incorporated", "2027-02-10")]
    conn = db.get_connection(path)
    closed = deal_closings.closed(conn)
    conn.close()
    assert closed[("SNY", "Insmed Incorporated")]["closed_on"] == "2027-02-10"
    # Found once, never asked again.
    again = deal_closings.check(path, get=lambda url: pytest.fail("asked again"),
                                register_path=register)
    assert again["asked"] == 0


def test_a_target_that_does_not_answer_costs_only_itself(book):
    path, register = book

    def refused(url):
        raise OSError("refused")
    got = deal_closings.check(path, get=refused, register_path=register)
    assert got["found"] == [] and got["errors"] == ["Insmed Incorporated: refused"]


def test_the_suite_never_asks_edgar_by_default(book):
    path, register = book
    assert deal_closings.check(path, register_path=register)["skipped"] == "off"


def test_a_closed_deal_leaves_the_register_and_reads_completed_on_the_ledger(tmp_path,
                                                                              monkeypatch):
    register = tmp_path / "pending.csv"
    register.write_text(REGISTER)
    found = {("SNY", "Insmed Incorporated"): {"closed_on": "2027-02-10",
                                              "accession": "0001-27-000001"}}
    assert len(pending_acquisitions.rows(register)) == 3
    assert [r["asset"] for r in pending_acquisitions.rows(register, closings=found)] == ["Drug"]
    assert len(pending_acquisitions.rows(register, include_closed=True,
                                         closings=found)) == 3
    monkeypatch.setattr(deal_closings, "closed_default", lambda: found)
    row = next(r for r in acquisitions.rows() if r["ticker"] == "SNY"
               and acquisitions.same_target(r["target"], "Insmed"))
    assert row["status"] == "completed" and row["event_date"] == "2027-02-10"
    assert "Item 2.01" in row["note"]


def _lines():
    return [{"asset_id": 1, "name": "Brinsupri", "rnpv_share": 9000.0},
            {"asset_id": 2, "name": "Arikayce Kit", "rnpv_share": 800.0},
            {"asset_id": 3, "name": "Dupixent", "rnpv_share": 50000.0}]


def test_a_pending_deal_is_its_assets_and_the_ledger_price(monkeypatch, tmp_path):
    register = tmp_path / "pending.csv"
    register.write_text(REGISTER)
    monkeypatch.setattr(pending_acquisitions, "for_company",
                        lambda t, path=None: [r for r in pending_acquisitions.rows(
                            register, closings={}) if r["acquirer"] == t])
    monkeypatch.setattr(acquisitions, "rows", lambda path=None: [
        {"ticker": "SNY", "target": "Insmed Inc", "status": "agreed",
         "upfront_musd": "41000", "total_musd": "41000"}])
    got = forecast_view._pending_deals("SNY", _lines())
    assert got["asset_ids"] == {1, 2}
    [deal] = got["deals"]
    assert deal["rnpv"] == 9800.0 and deal["price_musd"] == 41000.0
    # The price in the reporting currency, at the rate the netting uses.
    monkeypatch.setattr(forecast_view, "_db_of", lambda conn: "x")
    import fx
    monkeypatch.setattr(fx, "latest_usd_rates", lambda path: {"EUR": 1.0894,
                                                              "as_of": "2026-11-30"})
    view = forecast_view._pending_view(None, "x", got, "EUR")
    assert view["price_local"] == pytest.approx(41000 / 1.0894)
    assert view["currency"] == "EUR" and view["rate_as_of"] == "2026-11-30"
    # No company with nothing pending is touched.
    assert forecast_view._pending_deals("AZN", _lines()) == {"asset_ids": set(), "deals": []}


def test_the_headline_holds_a_priced_deal_at_its_price_and_states_the_value_with(monkeypatch):
    """Accuracy plan D5: what is bought and what is paid cancel until the deal closes, so
    the headline is the company without the deal. The book's own value of the assets less
    the price is stated beside it."""
    import forecast_view as fv
    pending = {"asset_ids": {1, 2}, "deals": [
        {"target": "Insmed Inc", "assets": [{"asset_id": 1, "rnpv_share": 9000.0},
                                            {"asset_id": 2, "rnpv_share": 800.0}],
         "rnpv": 9800.0, "price_musd": 41000.0}]}
    monkeypatch.setattr(fv, "_pending_deals", lambda t, l: pending)
    import db as db_
    v = fv.company_verdict(str(db_.DB_PATH), "SNY")
    s = (v or {}).get("sotp") or {}
    if s.get("equity_per_share") is None:
        pytest.skip("the book on this machine holds no Sanofi sum")
    assert s["pending_price_per_share"] is None and not s["pending"]["counted"]
    assert s["without_pending_per_share"] == s["equity_per_share"]
    assert s["with_pending_per_share"] < s["equity_per_share"]
    assert s["pending"]["value_per_share"] == pytest.approx(
        s["with_pending_per_share"] + s["pending"]["price_per_share"] - s["equity_per_share"])
    assert [d["target"] for d in s["pending"]["deals"]] == ["Insmed Inc"]
    assert not [r for r in s["acquired"]["rows"] if r.get("pending")]
    held = [m for m in v["modelled"] if m["asset_id"] in (1, 2)]
    assert all(m["held_at_price"] == "Insmed Inc" and not m["counted"] for m in held)


def test_every_trial_on_the_book_leaves_the_deal_out_too(monkeypatch):
    """The break-points, the fair value lenses and every what-if rebuild the equity from
    the parts through ``breakpoints.Book``, so with nothing changed it has to read what
    the headline does. It once counted Insmed's assets and not the price: Sanofi at $72.61
    against the $55.80 stated."""
    import breakpoints
    import forecast_view as fv
    pending = {"asset_ids": {1, 2}, "deals": [
        {"target": "Insmed Inc", "assets": [{"asset_id": 1, "rnpv_share": 9000.0},
                                            {"asset_id": 2, "rnpv_share": 800.0}],
         "rnpv": 9800.0, "price_musd": 41000.0}]}
    monkeypatch.setattr(fv, "_pending_deals", lambda t, l: pending)
    book = breakpoints.Book(str(db.DB_PATH), "SNY")
    if not book.ok or book.sotp.get("with_pending_per_share") is None:
        pytest.skip("the book on this machine holds no Sanofi sum with a deal priced")
    unchanged = book.equity_with(lambda part, inputs: None, lambda part, scalars: None)
    assert unchanged == pytest.approx(book.equity, abs=1e-6)
    assert book.equity_without([]) == pytest.approx(book.equity, abs=1e-6)


def test_a_deal_with_no_price_is_left_out_not_counted_free(monkeypatch):
    """Counting the assets without a price to take off would value a free purchase."""
    import forecast_view as fv
    pending = {"asset_ids": {1}, "deals": [{"target": "X", "assets": [{"asset_id": 1}],
                                            "rnpv": 10.0, "price_musd": None}]}
    monkeypatch.setattr(fv, "_pending_deals", lambda t, l: pending)
    import db as db_
    s = ((fv.company_verdict(str(db_.DB_PATH), "SNY") or {}).get("sotp")) or {}
    if s.get("equity_per_share") is None:
        pytest.skip("the book on this machine holds no Sanofi sum")
    assert s["with_pending_per_share"] is None and s["without_pending_per_share"] is None
    assert s["pending"]["left_out"] == ["X"]


def test_a_priced_deal_with_no_modelled_asset_is_left_out_not_taken_off(monkeypatch):
    """Halia, 2026-12-10: $1.8bn on the ledger and ofirnoflast not modelled. The price
    alone would come off the equity with nothing beside it."""
    import forecast_view as fv
    pending = {"asset_ids": set(), "deals": [{"target": "Halia", "assets": [],
                                              "rnpv": 0.0, "price_musd": 1800.0}]}
    monkeypatch.setattr(fv, "_pending_deals", lambda t, l: pending)
    import db as db_
    s = ((fv.company_verdict(str(db_.DB_PATH), "SNY") or {}).get("sotp")) or {}
    if s.get("equity_per_share") is None:
        pytest.skip("the book on this machine holds no Sanofi sum")
    assert s["with_pending_per_share"] is None
    assert s["pending"]["left_out"] == ["Halia"]


def test_a_deal_with_no_price_states_no_value_with_it(monkeypatch):
    monkeypatch.setattr(acquisitions, "rows", lambda path=None: [])
    pending = {"asset_ids": {1}, "deals": [{"target": "X", "rnpv": 10.0, "price_musd": None}]}
    assert forecast_view._pending_view(None, "x", pending, "USD")["price_local"] is None


def test_the_deal_page_states_the_value_with_and_without_the_deal():
    deal = {"with_deal": {"without": 65.56, "with": 55.72, "assets": 6.97,
                          "assets_rnpv": 5.21, "price": 16.81, "currency": "EUR",
                          "rate_as_of": "2026-11-30", "several": False}}
    html = acquisitions_view._with_deal(deal)
    assert "€65.56 a share, with the deal held at its price until it closes" in html
    assert "the company would be worth €55.72" in html
    assert "Its assets add €6.97 a share (€5.21 at their own" in html
    assert "the price takes €16.81" in html
    assert acquisitions_view._with_deal({"with_deal": None}) == ""


def test_the_watch_reports_a_completed_deal(monkeypatch, tmp_path):
    monkeypatch.setattr(watch, "look", lambda *a, **k: {
        "asked": 0, "new": {"press": 0, "filings": 0}, "by_company": {}, "errors": []})
    monkeypatch.setattr(watch, "deals", lambda db_path=None: {
        "asked": 1, "errors": [],
        "found": [{"ticker": "SNY", "target": "Insmed Incorporated",
                   "closed_on": "2027-02-10", "accession": "a"}]})
    out = watch.run(str(tmp_path / "t.db"), pause=0, refresh_in_flight=lambda: False)
    assert "deal completed SNY buys Insmed Incorporated (2027-02-10)" in watch.sentence(out)


def test_a_closing_found_is_committed_before_the_next_target_is_asked(tmp_path):
    """A completion was inserted and left uncommitted while every later target's EDGAR
    list was asked (30 seconds each at worst), the book's write lock held throughout. Each
    completion is committed as it is found."""
    from lockcheck import free
    path = str(tmp_path / "t.db")
    db.init(path)
    register = tmp_path / "pending.csv"
    register.write_text("acquirer,asset,target,announced,terms,basis,target_cik\n"
                        "AAA,Alpha Drug,Alpha Inc,2026-11-23,cash,8-K,1111\n"
                        "SNY,Brinsupri,Insmed Incorporated,2026-11-23,$175 a share,8-K,1104506\n")
    seen = []

    def get(url):
        seen.append((url.rsplit("/", 1)[-1], free(path)))
        return INSMED if "CIK0000001111" in url else _subs(("10-Q", "2027-02-01", ""))

    got = deal_closings.check(path, get=get, register_path=register)
    assert [f["target"] for f in got["found"]] == ["Alpha Inc"]
    assert [name for name, _ in seen] == ["CIK0000001111.json", "CIK0001104506.json"]
    assert all(ok for _, ok in seen), seen
    assert free(path)
