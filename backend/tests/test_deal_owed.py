"""What a company owes on its deals (backend/deal_owed.py): each tranche on the bought
asset's own line, or listed with the reason it is not valued.

What can go wrong: a milestone valued at face when the asset may never be approved, a
payment counted whose deadline the model's launch misses, a Phase 3 start weighted by
the approval odds, or a figure guessed for a tranche the filing states by the share.
"""

import deal_owed as O

LINE = {"asset_id": 7, "share": 1.0, "counted": True, "is_marketed": False,
        "pos": 0.5, "wacc": 0.10, "regions": [{"share": 0.4}],
        "years": [2026, 2027, 2028, 2029, 2030],
        "revenue_share": [0.0, 0.0, 100.0, 600.0, 1200.0]}


def _t(**k):
    base = {"target": "Target", "kind": "cvr", "trigger": "approval", "amount_musd": 1000.0,
            "amount_text": "", "asset_id": 7, "event": "approval", "deadline": None,
            "region": "US", "sales_musd": None, "phase": None}
    return {**base, **k}


def test_an_approval_milestone_is_weighted_by_the_assets_odds_in_its_launch_year():
    got = O.value_tranche(_t(), {7: LINE}, 2025)
    assert got["status"] == "owed" and got["year"] == 2028 and got["probability"] == 0.5
    # 1000 x 0.5, discounted 2.5 years from the 2025 year end at 10%.
    assert abs(got["pv_musd"] - 500.0 / 1.1 ** 2.5) < 1e-9


def test_a_deadline_before_the_modelled_launch_owes_nothing():
    got = O.value_tranche(_t(deadline="2028-01-01"), {7: LINE}, 2025)
    assert got["status"] == "lapsed" and got["pv_musd"] == 0.0
    assert "after the 2028-01-01 deadline" in got["reason"]
    assert O.value_tranche(_t(deadline="2028-12-31"), {7: LINE}, 2025)["status"] == "owed"


def test_a_sales_milestone_falls_when_the_products_us_sales_pass_it():
    # 300 of US sales: the US part is 60% of the product, so the whole must pass 500.
    got = O.value_tranche(_t(event="sales", sales_musd=300.0), {7: LINE}, 2025)
    assert got["status"] == "owed" and got["year"] == 2029
    never = O.value_tranche(_t(event="sales", sales_musd=5000.0), {7: LINE}, 2025)
    assert never["status"] == "not reached" and never["pv_musd"] == 0.0
    assert O.value_tranche(_t(event="sales"), {7: LINE}, 2025)["reason"] == \
        "no sales threshold is stated"


def test_what_the_book_cannot_place_is_listed_and_never_deducted():
    lines = {7: LINE}
    cases = {
        "a trial phase starting": _t(event="phase_start", phase="Phase 3"),
        "the filing gives the money and not the event": _t(event="unstated"),
        "rides on a programme the book does not hold": _t(asset_id=None),
        "stated by the share, not in dollars": _t(amount_musd=None),
        "the asset is not valued in the book": _t(asset_id=99),
        "an approval in greater China": _t(region="greater China"),
    }
    for reason, tranche in cases.items():
        got = O.value_tranche(tranche, lines, 2025)
        assert got["status"] == "listed" and got["pv_musd"] is None
        assert got["reason"].startswith(reason), (reason, got["reason"])
    placeholder = O.value_tranche(_t(), {7: {**LINE, "counted": False}}, 2025)
    assert placeholder["status"] == "listed"


def test_an_asset_already_selling_has_had_its_event():
    got = O.value_tranche(_t(), {7: {**LINE, "is_marketed": True}}, 2025)
    assert got["status"] == "paid or due" and got["pv_musd"] is None


def test_a_deferred_payment_is_owed_at_face_and_a_pending_deal_owes_nothing(tmp_path):
    got = O.value_tranche(_t(kind="deferred", asset_id=None, deadline="2027-06-30"), {}, 2025)
    assert got["status"] == "owed" and got["pv_musd"] == 1000.0
    ledger = tmp_path / "acq.csv"
    ledger.write_text(
        "ticker,target,status,event_date,upfront_musd,contingent_musd,total_musd,"
        "announced_value,asset,phase,accounting,source,quote,note\n"
        "AAA,Closed Co,completed,2026-01-02,1,1,2,,,,,s,q,\n"
        "AAA,Open Co,pending,2026-03-02,1,1,2,,,,,s,q,\n")
    pay = tmp_path / "pay.csv"
    pay.write_text(
        "ticker,target,kind,amount_musd,amount_text,trigger,deadline,asset_id,event,phase,"
        "region,sales_musd,source,quote,note\n"
        "AAA,Closed Co,cvr,1000,,approval,,7,approval,,US,,s,q,\n"
        "AAA,Open Co,cvr,1000,,approval,,7,approval,,US,,s,q,\n")
    whole = O.for_company("AAA", [LINE], "2025-12-31", payments_path=pay, ledger_path=ledger)
    assert [r["target"] for r in whole["rows"]] == ["Closed Co"]
    assert abs(whole["total_musd"] - 500.0 / 1.1 ** 2.5) < 1e-9


def test_a_licences_milestones_are_listed_with_no_closed_deal_behind_them(tmp_path):
    """company_events writes a licence's milestones with kind "licence". The register did
    not know the kind and dropped the row, and the owed list kept only deals with a
    completed row in the ledger, so Amgen's up to $6.35bn to Souffle Therapeutics reached no
    page (audit BS-8). A licence has no closing to wait for: it is listed, and not valued
    while it names no asset the book holds."""
    payments = tmp_path / "deal_payments.csv"
    payments.write_text(
        "ticker,target,kind,amount_musd,amount_text,trigger,deadline,asset_id,event,phase,"
        "region,sales_musd,source,quote,note\n"
        'AAA,Licensor Inc,licence,6350,up to $6.35 billion,milestones,,,unstated,,,,src,"q",\n'
        'AAA,Stranger Inc,milestone,100,$100 million,milestones,,,unstated,,,,src,"q",\n',
        encoding="utf-8")
    ledger = tmp_path / "acquisitions.csv"
    ledger.write_text("ticker,target,status,event_date\n", encoding="utf-8")
    import deal_payments
    assert [r["kind"] for r in deal_payments.rows(payments)] == ["licence", "milestone"]
    got = O.for_company("AAA", [LINE], "2025-12-31", payments, ledger)
    (row,) = got["rows"]                       # the milestone of a deal not closed is not owed
    assert (row["target"], row["kind"], row["status"]) == ("Licensor Inc", "licence", "listed")
    assert row["reason"] == "rides on a programme the book does not hold"
    assert got["total_musd"] is None
