"""A readout window that closes with nothing seen asks a person (audit FR-8).

The calendar closes a readout "unknown" on silence and the drug keeps its pre-readout
odds. Nobody was asked: the review list named an "unknown" only where the registry had
stopped the study. Re-derived on the 2026-12-27 book: 24 unanswered windows on 22 drugs,
8 of them at the drug's own gate (the audit's 26 drugs and $64.7bn counted every drug
with any silent study, and $30bn of it was a Phase 2 study on a Phase 3 drug)."""
import pytest

import assumptions
import book_data
import db
import review
import silent_windows as SW
from test_catalyst_outcomes import _book

BASIS = "no announced result and no registry move 45 days after the window closed"


@pytest.fixture
def book(tmp_path):
    """Drug 10 (remibrutinib here, not on sale, Phase 3, odds 0.6) with a forecast that
    builds, and a product on sale (11)."""
    path, conn = _book(tmp_path)
    conn.execute("UPDATE assets SET brand_name = NULL WHERE id = 10")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed)"
                 " VALUES (11, 1, 'Fabhalta', 1)")
    conn.execute("INSERT INTO indications (id, name) VALUES (1, 'Urticaria')")
    conn.execute("INSERT INTO asset_indications (id, asset_id, indication_id, phase, region,"
                 " is_lead) VALUES (5, 10, 1, 'Phase 3', 'US', 1)")
    base = {"forecast_start_year": 2028, "forecast_years": 12, "pos": 0.6,
            "cogs_pct": 0.1, "sga_pct": 0.2, "rd_pct": 0.1, "tax_rate": 0.2,
            "risk_free": 0.04, "erp": 0.05, "beta": 1.0, "cost_of_debt": 0.05,
            "debt_weight": 0.0, "terminal_growth_pct": 0.0, "discontinuation_pct": 0.1,
            "net_price_per_patient": 0.05}
    rows = [{"key": "therapy_mode", "text_value": "chronic", "source": "t"}]
    rows += [{"key": k, "value": v, "source": "t"} for k, v in base.items()]
    rows += [{"key": k, "indication_id": 1, "value": v, "source": "t"} for k, v in (
        ("prevalence", 100000.0), ("incidence", 5000.0), ("eligible_pct", 0.5),
        ("penetration_peak_pct", 0.2), ("ramp_midpoint_year", 3.0),
        ("ramp_steepness", 1.0))]
    assumptions.save(conn, 10, rows, reason="initial_seed")
    conn.commit()
    return path, conn


def _window(conn, cid, *, nct, phase="Phase 3", source="calendar", asset_id=10,
            title="A Study of the Efficacy and Safety of Remibrutinib", status="unknown",
            closed="2026-11-09", due="2026-08-12", acronym=None):
    conn.execute("INSERT INTO trials (nct_id, asset_id, sponsor_company_id, title, phase,"
                 " overall_status, primary_completion_date, acronym)"
                 " VALUES (?, ?, 1, ?, ?, 'Completed', ?, ?)",
                 (nct, asset_id, title, phase, due, acronym))
    conn.execute("INSERT INTO catalysts (id, company_id, asset_id, catalyst_type,"
                 " expected_date, title, description, source_url, status) VALUES"
                 " (?, 1, ?, 'data readout', ?, ?, ?, ?, ?)",
                 (cid, asset_id, due, f"{phase}, a study", nct,
                  f"https://clinicaltrials.gov/study/{nct}", status))
    conn.execute("INSERT INTO catalyst_resolutions (id, catalyst_id, outcome, resolved_at,"
                 " source, basis, dedupe) VALUES (?, ?, 'unknown', ?, ?, ?, ?)",
                 (700 + cid, cid, closed + " 06:00:00", source, BASIS, f"u{cid}"))
    conn.commit()


def test_a_silent_window_is_listed_with_the_value_on_the_drugs_odds(book):
    _path, conn = book
    _window(conn, 1, nct="NCT00000001")
    got = SW.rows(conn)
    assert [r["catalyst_id"] for r in got] == [1]
    row = got[0]
    assert row["key"] == "resolution:701" and row["name"] == "remibrutinib"
    assert row["pos"] == pytest.approx(0.6) and row["rnpv"] and row["npv"] > row["rnpv"]
    assert row["at_gate"] is True and row["pivotal"] is True
    why = SW.describe(row)
    assert "closed on 2026-11-09 with nothing seen" in why and "carried at 60.0%" in why


def test_an_earlier_phase_or_an_extension_study_is_listed_but_does_not_carry_the_odds(book):
    """MariTide's Phase 2 diabetes study closed silently on a Phase 3 drug: $30bn of the
    audit's $64.7bn, and nothing that study says moves the Phase 3 odds."""
    _path, conn = book
    _window(conn, 1, nct="NCT00000001", phase="Phase 2")
    _window(conn, 2, nct="NCT00000002", title="A Long-term Extension Study of Remibrutinib")
    _window(conn, 3, nct="NCT00000003")
    got = {r["catalyst_id"]: r for r in SW.rows(conn)}
    assert (got[1]["at_gate"], got[1]["pivotal"]) == (False, True)
    assert (got[2]["at_gate"], got[2]["pivotal"]) == (True, False)
    assert "does not carry the odds" in SW.describe(got[1])
    built = SW.build(conn, with_leads=False)
    assert (len(built["items"]), built["at_gate"], built["drugs"]) == (3, 1, 1)


def test_what_is_not_silence_or_not_an_unapproved_drug_is_left_out(book):
    _path, conn = book
    _window(conn, 1, nct="NCT00000001", source="registry:stopped")     # listed already
    _window(conn, 2, nct="NCT00000002", asset_id=11)                    # a product on sale
    _window(conn, 3, nct="NCT00000003", status="pending")               # reopened
    _window(conn, 4, nct="NCT00000004")
    conn.execute("INSERT INTO catalyst_resolutions (id, catalyst_id, outcome, event_date,"
                 " resolved_at, source, dedupe) VALUES (900, 4, 'met', '2026-12-15',"
                 " '2026-12-16', 'hand', 'm')")                        # answered since
    conn.commit()
    assert SW.rows(conn) == []
    # A drug carried as approved has no odds left to be stale.
    _window(conn, 5, nct="NCT00000005")
    assert len(SW.rows(conn)) == 1
    conn.execute("UPDATE assumptions SET value = 1.0 WHERE asset_id = 10 AND key = 'pos'")
    conn.commit()
    assert SW.rows(conn) == [] and len(SW.rows(conn, valued=False)) == 1


def test_the_sweep_finds_the_sentence_a_filing_states_for_the_drug(book):
    """The way PR #76 found AFFIRM and CERVINO in AbbVie's 10-Q, by the drug's name as
    well as the study's: a Phase 2 study rarely has an acronym. A statement of timing is
    not a result, and a filing from before the window's year is not read."""
    _path, conn = book
    _window(conn, 1, nct="NCT00000001")
    text = ("Significant developments.\n"
            "We expect to announce topline results for remibrutinib in 2027.\n"
            "In October 2026, we announced positive topline results from the Phase 3 study "
            "of remibrutinib in chronic spontaneous urticaria. The study met its primary "
            "endpoint.\nWe reported net revenues of $10 million.")
    for acc, form, section, filed in (("a-1", "10-Q", "mdna", "2026-11-04"),
                                      ("a-0", "10-K", "mdna", "2025-02-20")):
        conn.execute("INSERT INTO filing_sections (company_id, accession, form_type, section,"
                     " filed_date, text) VALUES (1, ?, ?, ?, ?, ?)",
                     (acc, form, section, filed, text))
    conn.commit()
    row = SW.rows(conn)[0]
    found = SW.leads(conn, row)
    assert [(f["form"], f["filed"], f["reading"]) for f in found] == [
        ("10-Q", "2026-11-04", "positive")]
    assert found[0]["quote"].startswith("In October 2026, we announced positive topline")
    assert "the 10-Q of 2026-11-04 states positive for the drug" in SW.describe(row, found)


def test_the_review_list_and_the_tile_ask_and_a_mark_answers(book):
    _path, conn = book
    tile = book_data._silent_tile(conn)
    assert tile["key"] == "silent_windows" and tile["state"] == "ok"
    _window(conn, 1, nct="NCT00000001", phase="Phase 2")
    _window(conn, 2, nct="NCT00000002")
    items = [i for i in review.unreviewed(conn) if i["kind"] == "silent"]
    # Whatever their date (both closed before review.SINCE), the gate's own first.
    assert [i["key"] for i in items] == ["resolution:702", "resolution:701"]
    assert items[0]["what"].startswith("remibrutinib: Phase 3 readout of NCT00000002")
    tile = book_data._silent_tile(conn)
    assert (tile["count"], tile["state"], len(tile["items"])) == (1, "warn", 2)
    assert "2 window(s) on 1 unapproved drug(s)" in tile["note"]
    review.mark(conn, "resolution:702", "stands", by="analyst")
    conn.commit()
    assert [i["key"] for i in review.unreviewed(conn) if i["kind"] == "silent"] == [
        "resolution:701"]
    tile = book_data._silent_tile(conn)
    assert (tile["count"], tile["state"]) == (0, "ok")
