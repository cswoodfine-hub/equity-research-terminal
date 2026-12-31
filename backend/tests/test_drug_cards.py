"""What a drug's card is told (backend/drug_cards.py, GET /companies/{ticker}/drugs).

What can go wrong: a disease a label only mentions read as one it treats, an exclusivity shown
as a patent, a retired programme given a card, a shared brand losing the label its partner
holds, or the read writing to the book.
"""

import db
import drug_cards as D
import seed

NOW = "2026-12-01 06:00:00"


def _book(path):
    db.init(path)
    seed.load_companies(path)
    conn = db.get_connection(path)
    who = {r[0]: r[1] for r in conn.execute("SELECT ticker, id FROM companies")}

    def asset(ticker, brand, generic, marketed=1):
        return conn.execute("INSERT INTO assets (owner_company_id, brand_name, generic_name, is_marketed)"
                            " VALUES (?, ?, ?, ?)", (who[ticker], brand, generic, marketed)).lastrowid
    ids = {"mine": asset("SNY", "Sharedex", "sharedumab"), "theirs": asset("REGN", "Sharedex", "sharedumab"),
           "gone": asset("SNY", None, "retiredumab", 0)}
    conn.execute("INSERT INTO retired_programmes (asset_id, basis) VALUES (?, 'stopped')", (ids["gone"],))
    conn.executemany("INSERT INTO exclusivities (asset_id, region, protection_type, expiry_date, source, fetched_at)"
                     " VALUES (?, 'US', ?, ?, 'test', ?)",
                     [(ids["mine"], "patent", "2033-05-01", NOW),
                      (ids["mine"], "reference product exclusivity (12y)", "2036-05-01", NOW)])
    conn.executemany("INSERT INTO news (company_id, title, url, published_at, source) VALUES (?, ?, ?, ?, 'press')",
                     [(who["REGN"], "Sharedex approved in Japan", "https://example.com/a", "2026-11-02"),
                      (who["SNY"], "Quarterly results", "https://example.com/b", "2026-11-03")])
    conn.commit()
    conn.close()
    return ids


def test_a_company_the_book_does_not_cover_has_no_cards(tmp_path):
    path = str(tmp_path / "b.db")
    _book(path)
    assert D.cards(path, "NOPE") is None


def test_a_card_for_each_drug_and_none_for_a_retired_one(tmp_path):
    path = str(tmp_path / "b.db")
    ids = _book(path)
    read = D.cards(path, "sny")
    assert read["ticker"] == "SNY"
    assert set(read["drugs"]) == {str(ids["mine"])}
    card = read["drugs"][str(ids["mine"])]
    assert (card["name"], card["generic"], card["marketed"]) == ("Sharedex", "sharedumab", True)
    # Nothing on file is nothing said, never a guess.
    assert card["label"] is None and card["sales"] is None and card["approved"] is None


def test_the_last_patent_is_a_patent(tmp_path):
    path = str(tmp_path / "b.db")
    ids = _book(path)
    assert D.cards(path, "SNY")["drugs"][str(ids["mine"])]["protection"]["last"] == "2033-05-01"


def test_a_shared_drug_names_its_partner_and_carries_the_partners_news(tmp_path):
    path = str(tmp_path / "b.db")
    ids = _book(path)
    card = D.cards(path, "SNY")["drugs"][str(ids["mine"])]
    assert [w for w in card["shared"] if "Regeneron" in w]
    assert [n["title"] for n in card["news"]] == ["Sharedex approved in Japan"]


def test_a_boxed_warning_is_shown_only_off_the_drugs_own_label(tmp_path):
    path = str(tmp_path / "b.db")
    ids = _book(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO labels (asset_id, setid, indications_text) VALUES (?, 'mine', 'SHAREDEX is indicated for asthma.')",
                 (ids["mine"],))
    conn.execute("INSERT INTO asset_pharmacology (asset_id, kind, value, source, source_url, fetched_at) VALUES"
                 " (?, 'boxed_warning', 'WARNING: LACTIC ACIDOSIS It happens.', 'openfda_label', 'https://x/lookup.cfm?setid=another', ?)",
                 (ids["mine"], NOW))
    conn.commit()
    card = D.cards(path, "SNY")["drugs"][str(ids["mine"])]
    assert card["warning"] == "" and card["warningElsewhere"] is True
    conn.execute("UPDATE asset_pharmacology SET source_url = 'https://x/lookup.cfm?setid=mine'")
    conn.commit()
    conn.close()
    card = D.cards(path, "SNY")["drugs"][str(ids["mine"])]
    assert card["warning"] == "LACTIC ACIDOSIS It happens." and card["warningElsewhere"] is False


def test_a_lung_cancer_the_label_names_is_not_a_trial_beyond_it():
    label = ("ACME is a programmed death receptor-1 blocking antibody indicated for the treatment of adults with metastatic "
             "non-small cell lung cancer.")
    assert D.treats(label, "Carcinoma, Non-Small-Cell Lung")
    assert not D.treats(label, "Small Cell Lung Carcinoma")
    assert not D.treats(label.replace("non-small", "non\u2013small"), "Small Cell Lung Carcinoma")


def test_the_read_writes_nothing(tmp_path):
    path = tmp_path / "b.db"
    _book(str(path))
    conn = db.get_connection(str(path))
    before = "\n".join(conn.iterdump())
    D.cards(str(path), "SNY")
    assert "\n".join(conn.iterdump()) == before
    conn.close()


def test_a_disease_is_treated_only_where_the_label_says_so():
    label = ("ACME is indicated as an adjunct to diet and exercise to improve glycemic control in adults with "
             "type 2 diabetes mellitus. Limitations of Use: not for use in patients with type 1 diabetes mellitus.")
    assert D.treats(label, "Type 2 Diabetes")
    assert not D.treats(label, "Type 1 Diabetes")
    assert not D.treats(label, "Breast Cancer")


def test_text_is_cut_at_a_word():
    said = D.clip("one two three four five", 12)
    assert len(said) <= 13 and "thre " not in said and said.startswith("one two")


def test_the_route_answers_and_refuses(monkeypatch):
    import pytest
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    import main
    monkeypatch.setattr(main.drug_cards, "cards",
                        lambda path, t: {"ticker": t, "company": "x", "drugs": {}} if t.upper() == "SNY" else None)
    client = TestClient(main.app)
    assert client.get("/companies/SNY/drugs").json()["drugs"] == {}
    assert client.get("/companies/NOPE/drugs").status_code == 404


def test_a_drug_for_wasting_is_no_rival_in_obesity(tmp_path):
    path = str(tmp_path / "b.db")
    ids = _book(path)
    conn = db.get_connection(path)
    conn.executemany("INSERT INTO labels (asset_id, setid, indications_text) VALUES (?, ?, ?)", [
        (ids["mine"], "a", "SHAREDEX is indicated for chronic weight management in adults with obesity."),
        (ids["theirs"], "b", "SHAREDEX is indicated for significant weight loss in patients with AIDS.")])
    vocabulary = {1: "Obesity", 2: "Weight Loss"}
    conn.execute("DELETE FROM indication_groups")
    conn.executemany("INSERT INTO indication_groups (indication_name, group_key) VALUES (?, 'weight')",
                     [(n,) for n in vocabulary.values()])
    groups, group_of = D._rivals(conn, {1}, vocabulary, {})
    conn.close()
    assert [r["id"] for r in groups[group_of[1]]] == [ids["mine"]]
