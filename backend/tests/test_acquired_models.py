"""An asset a covered company is buying, modelled automatically and reviewed after
(acquired_models.py, decided by the analyst on 2026-12-10)."""
import json
import pathlib
import shutil

import pytest

import acquired_models as AM
import acquisitions
import assumptions
import pending_acquisitions
from test_catalyst_outcomes import _book

REPO = pathlib.Path(__file__).resolve().parents[2] / "data"
COMPANY = [("beta", 0.9), ("cogs_pct", 0.2), ("cost_of_debt", 0.05), ("debt_weight", 0.2),
           ("erp", 0.05), ("other_costs_pct", 0.1), ("rd_pct", 0.2), ("risk_free", 0.04),
           ("sga_pct", 0.25), ("tax_rate", 0.16)]
SRC = "https://example.test/release"


def _row(key, value=None, text=None, indication=None, source=SRC, unit=""):
    return {"indication": indication, "key": key, "value": value, "text_value": text,
            "unit": unit, "source": source, "note": "drafted"}


def _draft(**kw):
    rows = [_row("therapy_mode", text="chronic"), _row("forecast_start_year", 2031, unit="year"),
            _row("list_price_per_patient", 0.1, unit="mm USD per patient-year"),
            _row("gross_to_net_pct", 0.3), _row("discontinuation_pct", 0.3),
            _row("pos", 0.108, indication="Myelodysplastic Syndromes",
                 source="data/pos_by_area.csv, the row 'Oncology,Phase 2,0.108'"),
            _row("prevalence", 60000, indication="Myelodysplastic Syndromes"),
            _row("incidence", 15000, indication="Myelodysplastic Syndromes"),
            _row("eligible_pct", 0.5, indication="Myelodysplastic Syndromes"),
            _row("penetration_peak_pct", 0.1, indication="Myelodysplastic Syndromes"),
            _row("ramp_midpoint_year", 2.15, indication="Myelodysplastic Syndromes",
                 source="data/assumptions/x.csv"),
            _row("ramp_steepness", 1.005, indication="Myelodysplastic Syndromes",
                 source="data/assumptions/x.csv")]
    return {"ticker": "AAA", "target": "Halo Bio", "asset": "ofirnoflast (HT-6184)",
            "rows": rows, "second_read": {"agree": True, "why": "every figure as cited"}, **kw}


@pytest.fixture
def world(tmp_path, monkeypatch):
    path, conn = _book(tmp_path)
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, internal_code, is_marketed)"
                 " VALUES (20, 1, 'HT-6184', 'HT-6184', 0)")
    conn.execute("INSERT INTO indications (id, name) VALUES (90, 'Myelodysplastic Syndromes')")
    conn.execute("INSERT INTO asset_indications (asset_id, indication_id, phase) VALUES (20, 90, 'Phase 2')")
    conn.commit()
    data = tmp_path / "data"
    (data / "assumptions").mkdir(parents=True)
    shutil.copy(REPO / "pos_by_area.csv", data)
    with (data / "assumptions" / "aaa_other.csv").open("w") as h:
        h.write(",".join(AM.HEADER) + "\n")
        for key, value in COMPANY:
            h.write(f"AAA,Rhapsido,,US,base,{key},,{value},,,the 10-K,company\n")
    monkeypatch.setattr(AM, "_repo_data", lambda: data)
    monkeypatch.setattr(pending_acquisitions, "rows", lambda *a, **k: [
        {"acquirer": "AAA", "asset": "ofirnoflast (HT-6184)", "target": "Halo Bio",
         "announced": "2026-12-10", "terms": "$1.8 billion"}])
    monkeypatch.setattr(acquisitions, "rows", lambda path=None: [
        {"ticker": "AAA", "target": "Halo Bio", "status": "agreed", "total_musd": "",
         "upfront_musd": "1800"}])
    models = tmp_path / "models"
    monkeypatch.setenv("ER_TOOL_MODELS_DIR", str(models))
    return path, conn, models


def test_the_register_names_the_asset_as_the_release_does_and_either_name_finds_it(world):
    path, conn, _ = world
    assert AM.names_in("ofirnoflast (HT-6184)") == ["ofirnoflast", "HT-6184"]
    assert AM.find_asset(conn, "AAA", "ofirnoflast (HT-6184)")["id"] == 20
    [deal] = AM.todo(path)
    assert deal["state"] == "to model" and deal["price_musd"] == 1800.0 and deal["asset_id"] == 20


def test_a_complete_cited_draft_passes_and_each_gap_is_named(world):
    _, conn, _ = world
    assert AM.check(conn, _draft()) == []
    bad = _draft()
    bad["rows"] = [r for r in bad["rows"] if r["key"] != "eligible_pct"]
    bad["rows"][1] = _row("forecast_start_year", 2031, source="a judgement")
    bad["rows"].append(_row("beta", 1.2))
    bad["second_read"] = {"agree": False, "why": "the price is another drug's"}
    got = " | ".join(AM.check(conn, bad))
    assert "Myelodysplastic Syndromes: no eligible_pct" in got
    assert "forecast_start_year: no source" in got
    assert "a company row is copied from the acquirer's seed" in got
    assert "the second read did not agree" in got


def test_the_odds_must_be_a_row_of_the_published_table(world):
    _, conn, _ = world
    draft = _draft()
    draft["rows"][5] = _row("pos", 0.4, indication="Myelodysplastic Syndromes",
                            source="data/pos_by_area.csv, the row 'Oncology,Phase 2,0.108'")
    assert any("is not the table's 0.108" in p for p in AM.check(conn, draft))


def test_the_company_rows_are_copied_from_the_acquirers_own_seed(world):
    block = AM.company_block("AAA")
    assert [r["key"] for r in block] == list(AM.COMPANY_KEYS)
    assert all("copied verbatim from data/assumptions/aaa_other.csv" in r["note"] for r in block)


def _valued(before, after, rnpv_before, rnpv_after, counted=True):
    calls = iter([{"equity_per_share": before, "assets_rnpv": rnpv_before, "pending": {}},
                  {"equity_per_share": after, "assets_rnpv": rnpv_after,
                   "pending": {"deals": [{"assets": [{"asset_id": 20}]}] if counted else []}}])
    return lambda db_path, ticker: next(calls)


def test_a_model_near_the_price_is_written_loaded_and_on_the_review_list(world, monkeypatch):
    path, conn, models = world
    monkeypatch.setattr(AM, "_value", _valued(10.0, 10.2, 5000.0, 6000.0))
    got = AM.write(_draft(), path)
    assert got["status"] == "written" and got["ratio"] == pytest.approx(1000 / 1800)
    assert (models / "aaa_ht_6184.csv").exists()
    rows = conn.execute("SELECT key FROM assumptions WHERE asset_id = 20 AND note LIKE ?",
                        (f"%{AM.MARK}%",)).fetchall()
    assert {r[0] for r in rows} >= {"therapy_mode", "pos", "beta", "tax_rate"}
    change = conn.execute("SELECT status, rule_id, key FROM input_changes").fetchone()
    assert tuple(change) == ("applied", "acquired:model", "model")
    import review
    assert any(x["rule"] == "acquired:model" for x in review.unreviewed(conn, "2000-01-01"))


def test_a_model_far_from_the_price_is_held_not_written(world, monkeypatch):
    path, conn, models = world
    monkeypatch.setattr(AM, "_value", _valued(10.0, 14.0, 5000.0, 15000.0))   # 10,000mm on 1,800
    got = AM.write(_draft(), path)
    assert got["status"] == "held" and "outside 0.25x to 4.0x" in got["problems"][0]
    assert not (models / "aaa_ht_6184.csv").exists() and (models / "held" / "aaa_ht_6184.csv").exists()
    assert not conn.execute("SELECT 1 FROM assumptions WHERE asset_id = 20").fetchone()
    assert conn.execute("SELECT status FROM input_changes").fetchone()[0] == "held"


def test_reverse_takes_the_model_out_here_and_lists_it_for_the_published_book(world, monkeypatch, tmp_path):
    path, conn, models = world
    monkeypatch.setattr(AM, "_value", _valued(10.0, 10.2, 5000.0, 6000.0))
    key = AM.write(_draft(), path)["change_key"]
    # The published book, before the Mac's folder reaches it.
    (tmp_path / "run").mkdir()
    run_path, run = _book(tmp_path / "run")
    run.execute("INSERT INTO assets (id, owner_company_id, generic_name, internal_code, is_marketed) VALUES (20, 1, 'HT-6184', 'HT-6184', 0)")
    run.commit()
    folder = tmp_path / "travel"
    assert AM.export_into(folder) == 1
    assert AM.apply_folder(run, folder)["model_rows"] > 0
    import news_value
    done = news_value.act("change:" + key, "reverse", "analyst", "the price is not right", db_path=path)
    assert "withdrawn" in done["done"]
    assert not conn.execute("SELECT 1 FROM assumptions WHERE asset_id = 20").fetchone()
    assert (models / "withdrawn" / "aaa_ht_6184.csv").exists()
    folder2 = tmp_path / "travel2"
    assert AM.export_into(folder2) == 0
    assert json.loads((folder2 / "withdrawn_models.json").read_text())[0]["brand"] == "HT-6184"
    got = AM.apply_folder(run, folder2)
    assert got["withdrawn_rows"] > 0
    assert not run.execute("SELECT 1 FROM assumptions WHERE asset_id = 20").fetchone()


def test_a_person_s_model_is_never_overwritten(world):
    path, conn, _ = world
    assumptions.save(conn, 20, [{"key": "pos", "value": 0.3, "region": "US", "scenario": "base",
                                 "source": "analyst"}], changed_by="analyst", reason="correction")
    conn.commit()
    assert AM.todo(path)[0]["state"] == "modelled"
    assert "a person's model stands" in " ".join(AM.check(conn, _draft()))
