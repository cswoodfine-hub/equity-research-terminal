"""FDA's own record of an approval, read the next morning (drugsfda_confirm.py), from a
stand-in of openFDA's Drugs@FDA payload in the shape checked live on 2026-12-09."""
import datetime as dt

import assumptions
import drugsfda_confirm as DC
import regulatory_events as RE
from test_catalyst_outcomes import _book, _catalyst

TODAY = dt.date(2026, 12, 9)


def _app(number="NDA220001", sponsor="ACME PHARMS INC", brand="RHAPSIDO",
         generic="REMIBRUTINIB", subs=None):
    return {"application_number": number, "sponsor_name": sponsor,
            "openfda": {},              # a new approval often has no openfda block yet
            "products": [{"brand_name": brand, "active_ingredients": [{"name": generic}]}],
            "submissions": subs if subs is not None else [
                {"submission_type": "ORIG", "submission_number": "1", "submission_status": "AP",
                 "submission_status_date": "20261205", "submission_class_code": "TYPE 1",
                 "submission_class_code_description": "Type 1 - New Molecular Entity",
                 "application_docs": [{"type": "Letter", "url": "https://fda.example/ltr.pdf"}]}]}


def _acme(tmp_path):
    path, conn = _book(tmp_path)
    conn.execute("UPDATE companies SET name = 'Acme Pharmaceuticals, Inc.' WHERE id = 1")
    conn.commit()
    return path, conn


def _get(*apps):
    asked = []

    def get(url):
        asked.append(url)
        return {"meta": {"results": {"total": len(apps)}}, "results": list(apps)}
    get.asked = asked
    return get


def test_the_query_asks_for_two_weeks_of_approved_ndas_and_blas():
    url = DC.query(TODAY)
    assert 'submissions.submission_status:"AP"' in url
    assert "submissions.submission_status_date:[20261125+TO+20261209]" in url
    assert "NOT+application_number:ANDA" in url


def test_an_approval_the_company_never_announced_closes_its_gate(tmp_path):
    path, conn = _acme(tmp_path)
    _catalyst(conn, 1, "PDUFA", "2026-12-20", "Rhapsido PDUFA")
    conn.execute("INSERT INTO approvals (asset_id, region, agency, approval_date,"
                 " application_number, source) VALUES (10, 'US', 'FDA', '2026-01-01',"
                 " 'NDA220001', 'openfda')")
    conn.commit()
    got = DC.confirm_approvals(path, get=_get(_app()), today=TODAY)
    assert (got["new"], got["closed"], got["confirmed"]) == (1, 1, 0)
    row = conn.execute("SELECT * FROM regulatory_events").fetchone()
    assert (row["source"], row["kind"], row["asset_id"], row["event_date"], row["catalyst_id"]) == (
        "drugsfda", "approval", 10, "2026-12-05", 1)
    assert row["event_key"] == "drugsfda:NDA220001:ORIG1" and row["url"] == "https://fda.example/ltr.pdf"
    assert conn.execute("SELECT status FROM catalysts WHERE id = 1").fetchone()[0] == "met"
    basis = conn.execute("SELECT basis FROM catalyst_resolutions").fetchone()[0]
    assert "FDA's own record" in basis
    # Read once.
    assert DC.confirm_approvals(path, get=_get(_app()), today=TODAY)["approvals"] == 0


def test_an_unannounced_approval_with_no_gate_goes_to_the_sizer(tmp_path):
    path, conn = _acme(tmp_path)
    assumptions.save(conn, 10, [{"key": "pos", "value": 0.6}], reason="initial_seed")
    conn.commit()
    # No application on file: matched by the sponsor's name and the product's.
    got = DC.confirm_approvals(path, get=_get(_app()), today=TODAY)
    assert got["new"] == 1 and got["closed"] == 0
    assert "matched on the asset's own name" in conn.execute(
        "SELECT asset_match FROM regulatory_events").fetchone()[0]
    pending = RE.pending(conn, "2026-12-08")
    assert [(e["kind"], e["asset_id"]) for e in pending] == [("approval", 10)]


def test_an_approval_the_company_announced_is_confirmed_and_sized_once(tmp_path):
    path, conn = _acme(tmp_path)
    assumptions.save(conn, 10, [{"key": "pos", "value": 0.6}], reason="initial_seed")
    conn.execute("INSERT INTO regulatory_events (event_key, source, company_id, ticker, asset_id,"
                 " kind, drug, event_date, quote, read_at) VALUES ('url:ir', 'company', 1, 'AAA',"
                 " 10, 'approval', 'Rhapsido', '2026-12-05', 'The FDA approved Rhapsido.',"
                 " '2026-12-05T14:00:00Z')")
    conn.commit()
    got = DC.confirm_approvals(path, get=_get(_app()), today=TODAY)
    assert got["confirmed"] == 1 and got["new"] == 0
    fda = conn.execute("SELECT asset_id, asset_match FROM regulatory_events"
                       " WHERE source = 'drugsfda'").fetchone()
    assert fda[0] is None and "confirms the company's announcement url:ir" in fda[1]
    assert conn.execute("SELECT application FROM regulatory_events WHERE event_key = 'url:ir'"
                        ).fetchone()[0] == "NDA220001"
    # One decision for the sizer, the company's.
    assert [e["event_id"] for e in RE.pending(conn, "2026-12-01")] == ["url:ir"]


def test_only_new_products_and_new_indications_inside_the_window_count(tmp_path):
    path, conn = _acme(tmp_path)
    subs = [
        {"submission_type": "SUPPL", "submission_number": "9", "submission_status": "AP",
         "submission_status_date": "20261206", "submission_class_code": "LABELING"},
        {"submission_type": "ORIG", "submission_number": "2", "submission_status": "AP",
         "submission_status_date": "20261206", "submission_class_code": "TYPE 3"},
        {"submission_type": "SUPPL", "submission_number": "4", "submission_status": "AP",
         "submission_status_date": "20250101", "submission_class_code": "EFFICACY"},
        {"submission_type": "SUPPL", "submission_number": "5", "submission_status": "AP",
         "submission_status_date": "20261207", "submission_class_code": "EFFICACY",
         "submission_class_code_description": "Efficacy"}]
    got = DC.confirm_approvals(path, get=_get(_app(subs=subs)), today=TODAY)
    assert got["approvals"] == 1
    keys = [r[0] for r in conn.execute("SELECT event_key FROM regulatory_events")]
    assert keys == ["drugsfda:NDA220001:SUPPL5"]


def test_a_company_the_book_does_not_cover_is_not_stored(tmp_path):
    path, conn = _acme(tmp_path)
    got = DC.confirm_approvals(path, get=_get(_app(sponsor="OTSUKA ICU MEDCL", brand="DEXTROSE",
                                                   generic="DEXTROSE")), today=TODAY)
    assert got["approvals"] == 0
    assert conn.execute("SELECT COUNT(*) FROM regulatory_events").fetchone()[0] == 0


def test_a_covered_company_with_no_matching_asset_is_kept_with_why(tmp_path):
    path, conn = _acme(tmp_path)
    got = DC.confirm_approvals(path, get=_get(_app(brand="OTHERDRUG", generic="OTHERMAB")),
                               today=TODAY)
    assert got["unmatched"] == 1
    row = conn.execute("SELECT asset_id, asset_match, ticker FROM regulatory_events").fetchone()
    assert row[0] is None and row[2] == "AAA" and "no asset" in row[1]


def test_a_network_failure_is_an_error_the_refresh_reports_not_a_crash(tmp_path):
    def broken(url):
        raise OSError("connection reset")
    path, conn = _acme(tmp_path)
    try:
        DC.confirm_approvals(path, get=broken, today=TODAY)
    except OSError:
        pass                    # refresh.py wraps the call and records the error
    else:
        raise AssertionError("a failed fetch should surface to the caller")
    assert conn.execute("SELECT COUNT(*) FROM regulatory_events").fetchone()[0] == 0
