"""What a drug is, from ChEMBL and the openFDA label: mechanism, target, class, warning."""

import json
from pathlib import Path

import db
from fetchers import pharmacology as P

FIX = Path(__file__).parent / "fixtures"


def _load(name):
    return json.loads((FIX / name).read_text())


def test_the_parsers_read_the_live_payloads():
    mol = P.parse_molecules(_load("chembl_molecule_tirzepatide.json"))
    assert mol == [{"chembl_id": "CHEMBL4297839", "name": "TIRZEPATIDE",
                    "molecule_type": "Protein"}]
    mechs = P.parse_mechanisms(_load("chembl_mechanism_tirzepatide.json"))
    assert {m["mechanism"] for m in mechs} == {
        "Glucagon-like peptide 1 receptor agonist",
        "Gastric inhibitory polypeptide receptor agonist"}
    assert all(m["action_type"] == "AGONIST" for m in mechs)
    target = P.parse_target(_load("chembl_target_glp1r.json"))
    assert target["name"] == "Glucagon-like peptide 1 receptor"
    assert target["organism"] == "Homo sapiens"
    label = P.parse_label(_load("openfda_label_tirzepatide.json"))
    assert "GLP-1 Receptor Agonist [EPC]" in label["epc"]
    assert label["route"] == ["SUBCUTANEOUS"]
    assert label["boxed"].startswith("WARNING: RISK OF THYROID C-CELL TUMORS")


def test_no_label_and_no_molecule_are_empty_not_errors():
    assert P.parse_label({}) is None
    assert P.parse_molecules({}) == []
    assert P.parse_target({}) is None


def test_names_try_the_ingredient_then_without_its_salt_and_skip_application_numbers():
    names = P.names_for({"generic_name": "Raloxifene Hydrochloride", "brand_name": "Evista",
                         "internal_code": "NDA20815",
                         "active_ingredients": '["Raloxifene Hydrochloride"]'})
    assert names == ["Raloxifene Hydrochloride", "Raloxifene", "Evista"]


def test_a_combination_resolves_each_ingredient():
    assert P.ingredient_names({"active_ingredients": '["A", "B"]'}) == ["A", "B"]
    assert P.ingredient_names({"active_ingredients": '["A"]'}) == []


def _book(tmp_path):
    path = str(tmp_path / "pharm.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'LLY', 'Eli Lilly')")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, brand_name,"
                 " is_marketed) VALUES (1, 1, 'Tirzepatide', 'Mounjaro', 1)")
    conn.execute("INSERT INTO assets (id, owner_company_id, generic_name, is_marketed)"
                 " VALUES (2, 1, 'LY9999999', 0)")
    conn.execute("INSERT INTO indications (id, name) VALUES (1, 'Obesity')")
    conn.execute("INSERT INTO asset_indications (asset_id, indication_id, phase)"
                 " VALUES (2, 1, 'Phase 2')")
    conn.commit()
    conn.close()
    return path


def _fake_get(url, params=None):
    params = params or {}
    if url.endswith("/molecule.json"):
        name = (params.get("molecule_synonyms__molecule_synonym__iexact")
                or params.get("pref_name__iexact") or "").lower()
        return _load("chembl_molecule_tirzepatide.json") if name == "tirzepatide" \
            else {"molecules": []}
    if url.endswith("/mechanism.json"):
        return _load("chembl_mechanism_tirzepatide.json")
    if "/target/" in url:
        return _load("chembl_target_glp1r.json")
    if url == P.OPENFDA_LABEL:
        return _load("openfda_label_tirzepatide.json")
    raise AssertionError(url)


def test_a_run_writes_mechanisms_targets_classes_and_the_warning(tmp_path, monkeypatch):
    path = _book(tmp_path)
    monkeypatch.setattr(P, "get_json", _fake_get)
    monkeypatch.setattr(P, "_POLITE_SLEEP_S", 0)
    result = P.PharmacologyFetcher("LLY", path).run()
    assert not result.errors
    conn = db.get_connection(path)
    rows = {(r["kind"], r["value"]) for r in conn.execute(
        "SELECT kind, value FROM asset_pharmacology WHERE asset_id = 1")}
    assert ("mechanism", "Glucagon-like peptide 1 receptor agonist") in rows
    assert ("target", "Glucagon-like peptide 1 receptor") in rows
    assert ("epc_class", "GLP-1 Receptor Agonist [EPC]") in rows
    assert any(k == "boxed_warning" for k, _ in rows)
    # A code ChEMBL does not know is left without a row, and the gap is said aloud.
    assert conn.execute("SELECT COUNT(*) FROM asset_pharmacology WHERE asset_id = 2"
                        ).fetchone()[0] == 0
    assert any("match no ChEMBL molecule" in n for n in result.notes)
    conn.close()


def test_two_molecules_for_one_name_is_not_a_match(tmp_path, monkeypatch):
    path = _book(tmp_path)
    two = {"molecules": [{"molecule_chembl_id": "CHEMBL1", "pref_name": "A"},
                         {"molecule_chembl_id": "CHEMBL2", "pref_name": "B"}]}
    monkeypatch.setattr(P, "get_json", lambda url, params=None: two
                        if url.endswith("/molecule.json") else {})
    monkeypatch.setattr(P, "_POLITE_SLEEP_S", 0)
    fetcher = P.PharmacologyFetcher("LLY", path)
    assert fetcher._molecule("ambiguous") is None


def test_a_generic_name_joined_by_semicolons_is_a_combination():
    asset = {"generic_name": "Ethinyl Estradiol; Norethindrone Acetate",
             "active_ingredients": None}
    assert P.ingredient_names(asset) == ["Ethinyl Estradiol", "Norethindrone Acetate"]
    assert all(";" not in n for n in P.names_for(asset))


def test_a_code_with_its_dose_is_looked_up_by_the_code_too():
    names = P.names_for({"generic_name": "AZD9291 80 mg/40 mg"})
    assert names[:2] == ["AZD9291", "AZD9291 80 mg/40 mg"]
    assert "LY4515100" in P.names_for({"generic_name": "LY4515100 via SAD"})


def test_each_molecule_of_a_combination_is_its_own_row():
    raw = {"asked": 1, "assets": [{"asset_id": 1, "label": None, "mechanisms": [],
                                   "molecules": [
                                       {"chembl_id": "C1", "name": "CANAGLIFLOZIN",
                                        "molecule_type": "Small molecule"},
                                       {"chembl_id": "C2", "name": "METFORMIN",
                                        "molecule_type": "Small molecule"}]}]}
    rows = P.PharmacologyFetcher("X").normalise(raw)
    assert {r["value"] for r in rows if r["kind"] == "molecule"} == {"CANAGLIFLOZIN",
                                                                      "METFORMIN"}


def test_a_drug_whose_lookup_failed_keeps_what_it_had(tmp_path, monkeypatch):
    path = _book(tmp_path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO asset_pharmacology (asset_id, kind, value, source)"
                 " VALUES (2, 'mechanism', 'kept from the last run', 'chembl')")
    conn.commit()
    conn.close()

    def flaky(url, params=None):
        name = ((params or {}).get("molecule_synonyms__molecule_synonym__iexact") or "")
        if name.lower().startswith("ly9999999"):
            raise RuntimeError("HTTP Error 500")
        return _fake_get(url, params)
    monkeypatch.setattr(P, "get_json", flaky)
    monkeypatch.setattr(P, "_POLITE_SLEEP_S", 0)
    P.PharmacologyFetcher("LLY", path).run()
    conn = db.get_connection(path)
    kept = [r[0] for r in conn.execute("SELECT value FROM asset_pharmacology WHERE asset_id = 2")]
    fresh = conn.execute("SELECT COUNT(*) FROM asset_pharmacology WHERE asset_id = 1").fetchone()[0]
    conn.close()
    assert kept == ["kept from the last run"] and fresh > 0


# --- the time budget ---------------------------------------------------------------
# On Sunday 2026-12-27 ChEMBL took 18 to 48 seconds a call. The fetch carried on drug by
# drug and the weekly run was still fetching three and a half hours in, on its way to
# GitHub's six-hour kill with nothing published. Later that morning it answered in 4 to 8
# seconds: no single lookup slow enough to count, and still hours on the whole book.

def _slow_world(monkeypatch, seconds_a_call, budget=60.0):
    """Stand a clock and a source in: every lookup takes ``seconds_a_call``."""
    state = {"now": 1000.0, "calls": 0}

    def slow(url, params=None):
        state["calls"] += 1
        state["now"] += seconds_a_call
        return _fake_get(url, params)
    monkeypatch.setattr(P, "get_json", slow)
    monkeypatch.setattr(P, "_clock", lambda: state["now"])
    monkeypatch.setattr(P, "_POLITE_SLEEP_S", 0)
    monkeypatch.setattr(P, "SLOW_BUDGET_S", budget)
    return state


def _rows(path):
    conn = db.get_connection(path)
    try:
        return sorted((r["asset_id"], r["kind"], r["value"]) for r in conn.execute(
            "SELECT asset_id, kind, value FROM asset_pharmacology"))
    finally:
        conn.close()


def _newest_snapshot(path):
    conn = db.get_connection(path)
    try:
        row = conn.execute("SELECT payload FROM snapshots WHERE source = 'pharmacology'"
                           " ORDER BY id DESC LIMIT 1").fetchone()
        return json.loads(row["payload"]) if row else None
    finally:
        conn.close()


def _on_run(ticker, path, run_id):
    """A fetcher on a refresh run, as the refresh sets one up. The run's row is written
    first, since a snapshot names its run."""
    conn = db.get_connection(path)
    conn.execute("INSERT OR IGNORE INTO refresh_runs (id, status) VALUES (?, 'running')",
                 (run_id,))
    conn.commit()
    conn.close()
    fetcher = P.PharmacologyFetcher(ticker, path)
    fetcher.refresh_run_id = run_id
    return fetcher


def test_a_slow_source_is_left_alone_once_the_run_has_lost_its_budget(tmp_path, monkeypatch):
    path = _book(tmp_path)
    conn = db.get_connection(path)
    conn.executemany("INSERT INTO asset_pharmacology (asset_id, kind, value, source)"
                     " VALUES (?, 'mechanism', 'kept from the last run', 'chembl')",
                     [(1,), (2,)])
    conn.commit()
    conn.close()
    before = _rows(path)
    state = _slow_world(monkeypatch, seconds_a_call=30.0, budget=60.0)

    result = _on_run("LLY", path, 9001).run()

    # Two lookups of 30 seconds spend the 60 second budget; the third is never made.
    assert state["calls"] == 2
    assert len(result.errors) == 1 and "too slow on this run" in result.errors[0]
    assert "60 s lost to lookups of 10 s or more (budget 60 s)" in result.errors[0]
    assert result.rows_fetched == 0
    # Nothing of the company's is replaced, the drug that had answered included.
    assert _rows(path) == before
    # A failed fetch, not a live one: the TTL has still lapsed, so the next run asks again.
    snapshot = _newest_snapshot(path)
    assert snapshot["fetch_kind"] == "error" and "SourceTooSlow" in snapshot["error"]
    assert _on_run("LLY", path, 9001)._last_live_fetch_at() is None


def test_once_the_budget_is_spent_every_later_company_on_the_run_is_not_asked(
        tmp_path, monkeypatch, capsys):
    path = _book(tmp_path)
    state = _slow_world(monkeypatch, seconds_a_call=30.0, budget=60.0)
    _on_run("LLY", path, 9002).run()
    asked = state["calls"]

    # The budget is the run's: the next company's fetcher finds it spent and makes no call.
    again = _on_run("LLY", path, 9002).run()
    assert state["calls"] == asked
    assert "too slow on this run" in again.errors[0]
    assert P.tally(9002).slow >= 60.0
    # The job's log says so once, with the time on it, at the moment it happens.
    said = [line for line in capsys.readouterr().out.splitlines() if "pharmacology:" in line]
    assert len(said) == 1
    assert " UTC  pharmacology: too slow, 60 s lost to lookups of 10 s or more" in said[0]
    assert "not asked again on this run" in said[0]

    # The next run starts with a budget of its own, and asks.
    _on_run("LLY", path, 9003).run()
    assert state["calls"] > asked


def test_a_source_slow_on_average_is_left_alone_though_no_lookup_is_slow(tmp_path,
                                                                        monkeypatch):
    path = _book(tmp_path)
    before = _rows(path)
    # Six seconds a lookup: under SLOW_CALL_S every time, ten times a healthy one.
    state = _slow_world(monkeypatch, seconds_a_call=6.0, budget=300.0)
    monkeypatch.setattr(P, "MEAN_AFTER", 3)

    result = _on_run("LLY", path, 9005).run()

    assert state["calls"] == 3
    assert "3 lookups averaged 6.0 s (limit 3 s)" in result.errors[0]
    assert P.tally(9005).slow == 0.0
    assert _rows(path) == before and _newest_snapshot(path)["fetch_kind"] == "error"


def test_a_run_spends_no_more_than_its_whole_budget_on_the_source(tmp_path, monkeypatch):
    path = _book(tmp_path)
    # Two seconds a lookup: not slow, and not slow on average either.
    state = _slow_world(monkeypatch, seconds_a_call=2.0, budget=300.0)
    monkeypatch.setattr(P, "RUN_BUDGET_S", 8.0)

    result = _on_run("LLY", path, 9006).run()

    assert state["calls"] == 4
    assert "lookups took 8 s in all (budget 8 s)" in result.errors[0]


def test_a_quick_answer_after_the_budget_is_spent_does_not_reopen_the_source(monkeypatch):
    monkeypatch.setattr(P, "MEAN_AFTER", 2)
    spent = P._Tally()
    assert P._note(spent, 4.0) is None
    assert "2 lookups averaged 4.0 s" in P._note(spent, 4.0)
    # Another worker's lookup, in flight when the rule was met, comes back fast.
    for _ in range(20):
        assert P._note(spent, 0.1) is None
    assert spent.seconds / spent.lookups < P.SLOW_MEAN_S and "averaged 4.0 s" in spent.why


def test_ordinary_lookups_and_quick_failures_spend_none_of_the_budget(tmp_path, monkeypatch):
    path = _book(tmp_path)
    state = _slow_world(monkeypatch, seconds_a_call=0.6, budget=60.0)
    slow = P.get_json

    def flaky(url, params=None):
        name = ((params or {}).get("molecule_synonyms__molecule_synonym__iexact") or "")
        if name.lower().startswith("ly9999999"):
            state["now"] += 6.5              # three quick 500s and the pauses between them
            raise RuntimeError("HTTP Error 500")
        return slow(url, params)
    monkeypatch.setattr(P, "get_json", flaky)

    result = _on_run("LLY", path, 9004).run()

    assert P.tally(9004).slow == 0.0 and P.tally(9004).why is None
    assert not any("too slow" in e for e in result.errors)
    assert _newest_snapshot(path)["fetch_kind"] == "live"
    assert any(kind == "mechanism" for aid, kind, _ in _rows(path) if aid == 1)


def test_a_fetch_outside_a_refresh_run_keeps_a_tally_of_its_own(tmp_path, monkeypatch):
    path = _book(tmp_path)
    state = _slow_world(monkeypatch, seconds_a_call=30.0, budget=60.0)
    first = P.PharmacologyFetcher("LLY", path)
    assert "too slow on this run" in first.run().errors[0]
    asked = state["calls"]
    # Another fetcher with no run to share a budget with starts from nothing.
    P.PharmacologyFetcher("LLY", path).run()
    assert state["calls"] == asked + 2


def test_the_tallies_of_runs_long_past_are_forgotten():
    for run in range(9100, 9110):
        P._note(P.tally(run), 20.0)
    kept = [k for k in P._tallies if 9100 <= k < 9110]
    assert kept == [9107, 9108, 9109] or len(kept) <= P._RUNS_KEPT
    assert P.tally(9109).slow == 20.0 and 9100 not in P._tallies
