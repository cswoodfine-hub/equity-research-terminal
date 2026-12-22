"""Every completed deal's contingent money is broken out in data/deal_payments.csv (roadmap
R10c; audit W7-15, the D20 count). Until 2026-12-22, 35 deals closed since 2022 carried
$22.2bn of contingent consideration in the acquisition ledger with no tranche on file, so
the deal page could not say what any of it waited on and none of it could be placed."""
import acquisitions
import deal_payments as P


def _amount(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def test_every_completed_deal_with_contingent_money_has_its_tranches():
    held = {(r["ticker"], r["target"].strip().lower()) for r in P.rows()}
    missing = []
    for deal in acquisitions.rows():
        if ((deal.get("status") or "").lower() != "completed"
                or (deal.get("event_date") or "")[:4] < "2022"):
            continue
        contingent = _amount(deal.get("contingent_musd"))
        upfront, total = _amount(deal.get("upfront_musd")), _amount(deal.get("total_musd"))
        if contingent is None and upfront is not None and total is not None and total > upfront:
            contingent = total - upfront
        if contingent and (deal["ticker"], deal["target"].strip().lower()) not in held:
            missing.append((deal["ticker"], deal["target"]))
    assert not missing, missing


def test_a_milestone_of_no_stated_kind_is_read_not_dropped(tmp_path):
    path = tmp_path / "payments.csv"
    path.write_text(",".join(P.FIELDS) + "\n"
                    'GILD,Tubulis GmbH,milestone,1850,up to $1.85 billion,contingent milestones,,,'
                    'unstated,,,,https://www.gilead.com/x,"up to $1.85 billion in contingent '
                    'milestone payments",\n')
    rows = P.rows(path)
    assert [(r["kind"], r["amount_musd"], r["event"]) for r in rows] == [
        ("milestone", 1850.0, "unstated")]
