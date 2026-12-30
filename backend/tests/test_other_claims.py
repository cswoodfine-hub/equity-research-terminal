"""The claims between enterprise value and the shareholders, read from the filings."""

from __future__ import annotations

import pathlib
import zipfile

import pytest

import db
import other_claims as OC

FIXTURES = pathlib.Path(__file__).parent / "fixtures"


@pytest.fixture
def cache(tmp_path):
    """A data-set archive of the shape the SEC publishes, from the saved sample."""
    directory = tmp_path / "cache"
    directory.mkdir()
    with zipfile.ZipFile(directory / "fsds_2026q1.zip", "w") as archive:
        archive.writestr("sub.txt", (FIXTURES / "fsds_sub_sample.txt").read_text())
        archive.writestr("num.txt", (FIXTURES / "fsds_num_sample.txt").read_text())
    return directory


@pytest.fixture
def empty_curated(tmp_path):
    return tmp_path / "none.csv"


def test_each_item_is_read_from_its_own_concept(cache):
    got = OC.build([200406, 1131399, 879169], cache)
    jnj = got["200406"]["items"]
    assert jnj["pension_deficit"]["value"] == 6957000000.0
    assert jnj["pension_deficit"]["as_of"] == "20251231"      # not the prior year end
    assert "noncontrolling_interests" not in jnj              # a segmented row is not the group
    gsk = got["1131399"]["items"]
    assert gsk["pension_deficit"]["value"] == 1687000000.0
    assert gsk["equity_method_investments"]["value"] == 89000000.0
    assert got["1131399"]["form"] == "20-F"


def test_a_current_and_non_current_half_are_added(cache):
    incy = OC.build([879169], cache)["879169"]["items"]
    assert incy["contingent_consideration"]["value"] == 121000000.0
    assert "+" in incy["contingent_consideration"]["tag"]     # the source names both


def test_a_negative_minority_interest_is_taken_as_nil_with_the_reason(cache,
                                                                     empty_curated):
    filing = OC.build([1131399], cache)["1131399"]
    lines = {l["item"]: l for l in OC._lines(filing, "GSK", {})}
    nci = lines["noncontrolling_interests"]
    assert nci["value"] == 0.0
    assert "not a credit" in nci["note"] and "-421" in nci["note"]
    # The other three still stand, so the company's net claim is a deduction.
    assert round(sum(l["sign"] * l["value"] for l in lines.values()), 3) == -2946.0


def test_the_curated_file_carries_a_sign_and_a_source(tmp_path):
    path = tmp_path / "c.csv"
    path.write_text("# note\nticker,item,label,kind,value,as_of,source,note\n"
                    "JNJ,talc_reserve,talc,liability,3400,2025-12-28,10-K note 19,tail not counted\n"
                    "SNY,stake,a stake,asset,3259,2025-12-31,20-F note D.1,\n"
                    "SNY,broken,,asset,not a number,,,\n")
    got = OC.curated(path)
    assert [r["sign"] for r in got["JNJ"]] == [-1]
    assert got["SNY"][0]["value"] == 3259.0 and got["SNY"][0]["sign"] == 1
    assert len(got["SNY"]) == 1              # the unparseable row is dropped, not guessed


def test_store_writes_the_rows_and_clears_what_a_filer_no_longer_reports(tmp_path, cache):
    path = str(tmp_path / "claims.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (ticker, name, cik) VALUES"
                 " ('JNJ', 'J&J', 200406), ('GSK', 'GSK', 1131399),"
                 " ('AMGN', 'Amgen', 318154)")
    conn.commit()
    curated_path = tmp_path / "c.csv"
    curated_path.write_text("ticker,item,label,kind,value,as_of,source,note\n"
                            "JNJ,talc_reserve,talc claims,liability,3400,2025-12-28,10-K,\n")

    got = OC.store(conn, cache, curated_path)
    assert got["companies"] == 3
    jnj = OC.for_company(conn, "JNJ")
    assert round(jnj["total"], 3) == -10357.0          # 6,957 pension plus 3,400 talc
    assert {l["item"] for l in jnj["lines"]} == {"pension_deficit", "talc_reserve"}
    assert any(l["basis"] == "filed" for l in jnj["lines"])
    # A filer with no claims tagged says so rather than reading nil.
    assert OC.for_company(conn, "AMGN")["reason"]

    # Run again with the talc row settled: the stale row goes and the filed one stays.
    curated_path.write_text("ticker,item,label,kind,value,as_of,source,note\n")
    again = OC.store(conn, cache, curated_path)
    assert again["removed"] == 1
    assert {l["item"] for l in OC.for_company(conn, "JNJ")["lines"]} == {"pension_deficit"}
    conn.close()


def test_a_company_with_no_cik_takes_its_curated_claims(tmp_path, cache):
    """Bayer is not an SEC registrant, so nothing is read from the data sets for it, but
    the provisions its own annual report states are still claims on its equity."""
    path = str(tmp_path / "claims.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (ticker, name, cik) VALUES"
                 " ('JNJ', 'J&J', 200406), ('BAYN', 'Bayer', NULL), ('ROG', 'Roche', NULL)")
    conn.commit()
    curated_path = tmp_path / "c.csv"
    curated_path.write_text("ticker,item,label,kind,value,as_of,source,note\n"
                            "BAYN,litigation_provisions,litigation,liability,10811,"
                            "2025-12-31,Annual Report 2025 note 23,\n")
    got = OC.store(conn, cache, curated_path)
    assert got["companies"] == 2            # JNJ by its CIK, Bayer by its curated row
    assert OC.for_company(conn, "BAYN")["total"] == -10811.0
    assert OC.for_company(conn, "ROG")["reason"]
    conn.close()


def test_a_filer_outside_the_book_is_not_indexed(cache):
    assert "999999" not in OC.build([200406], cache)


def test_the_committed_curated_file_sources_every_row():
    rows = OC.curated()
    assert rows, "the curated claims file read nothing"
    for ticker, lines in rows.items():
        for line in lines:
            assert line["source"], f"{ticker} {line['item']} has no source"
            assert line["value"] >= 0, "a claim is stored with its sign, not a negative value"
            # A nil row takes a tagged line out, so it says why.
            assert line["value"] > 0 or line.get("note"), f"{ticker} {line['item']} says no why"


def test_sanofis_claims_run_both_ways_and_none_is_charged_twice():
    """Its 20-F for 2025 owes Sobi a royalty on Beyfortus and tax on past years, and holds tax losses and
    stakes; none of them is in net cash. Its leases and its provisions are, by way of the yearly charge
    (cash_charge.py takes lease repayments out of the cash), so they get no row here."""
    rows = {r["item"]: r["sign"] * r["value"] for r in OC.curated()["SNY"]}
    assert rows["royalty_payable"] == -(1560 + 147)
    assert rows["uncertain_tax"] == -(2081 - 550)
    assert rows["tax_losses"] == 1836
    assert rows["long_term_investments"] == 2200 + (389 - 90) + 230 + 86
    assert not [i for i in rows if "lease" in i or "restructuring" in i or "provision" in i]


# --- the owner's method choices of 27 December 2026 (audit BS-6, CR-7) ---------------------

def test_a_curated_stake_replaces_the_tagged_equity_method_line_it_includes(tmp_path, cache):
    """A stake row is named equity_method_investments so that it stands in place of the
    tagged line, which it includes: GSK tags 89mm, and a curated total of 500mm is the one
    claim, not 589mm."""
    path = str(tmp_path / "claims.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (ticker, name, cik) VALUES ('GSK', 'GSK', 1131399)")
    conn.commit()
    curated_path = tmp_path / "c.csv"
    curated_path.write_text("ticker,item,label,kind,value,as_of,source,note\n"
                            "GSK,equity_method_investments,stakes,asset,500,2025-12-31,20-F,\n")
    OC.store(conn, cache, curated_path)
    lines = [l for l in OC.for_company(conn, "GSK")["lines"]
             if l["item"] == "equity_method_investments"]
    assert len(lines) == 1 and lines[0]["value"] == 500.0
    assert lines[0]["basis"] == "filed, curated"
    conn.close()


def test_a_claim_with_a_tax_shield_is_taken_after_it_and_keeps_the_filed_figure(tmp_path):
    """Bayer's litigation provisions were deducted before tax while the model has Bayer
    paying tax: the payments' deduction was lost. A row may carry the share its tax
    relieves; the claim is taken after it, and the filed amount stays in the note."""
    path = tmp_path / "c.csv"
    path.write_text("ticker,item,label,kind,value,as_of,source,note,tax_shield\n"
                    "BAYN,litigation_provisions,litigation,liability,10811,2025-12-31,AR note 23,"
                    "as filed,0.25\n"
                    "BAYN,pension_deficit,pension,liability,2090,2025-12-31,AR,,\n"
                    "BAYN,odd,odd,liability,100,2025-12-31,AR,,1.5\n")
    got = {r["item"]: r for r in OC.curated(path)["BAYN"]}
    assert got["litigation_provisions"]["value"] == pytest.approx(8108.25)
    assert got["litigation_provisions"]["basis"] == "filed, curated, after tax"
    assert got["litigation_provisions"]["note"].startswith(
        "filed at 10,811.0mm, taken after a 25% tax shield; as filed")
    assert got["pension_deficit"]["value"] == 2090.0      # no shield, as before
    assert got["odd"]["value"] == 100.0                   # a share outside (0, 1) is ignored


def _register(tmp_path):
    path = tmp_path / "m.csv"
    path.write_text("# note\nticker,item,minority_profit,group_profit,year,source,note\n"
                    "ROG,noncontrolling_interests,919,13799,2025,workbook,Chugai\n"
                    "NIL,noncontrolling_interests,573,6289,2025,20-F,\n"
                    "BAD,noncontrolling_interests,900,800,2025,x,\n")
    return path


def test_a_minority_is_its_share_of_the_groups_earnings_applied_to_the_groups_equity(
        tmp_path):
    """Roche: CHF 919mm of CHF 13,799mm of 2025 earnings were the minority's. Its claim is
    6.66% of the group's equity (the parent's 296,646 with the carrying 4,078 put back),
    CHF 20,028mm, in place of the 4,078."""
    register = _register(tmp_path)
    claims = {"lines": [{"item": "noncontrolling_interests", "label": "nci", "value": 4078.0,
                         "sign": -1, "unit": None, "as_of": "2025-12-31"},
                        {"item": "pension_deficit", "label": "pension", "value": 100.0,
                         "sign": -1, "unit": None, "as_of": "2025-12-31"}],
              "total": -4178.0, "reason": None}
    got = OC.minority_at_value("ROG", claims, 296_646.0, register)
    share = 919.0 / 13_799.0
    assert got["share"] == pytest.approx(share)
    assert got["value"] == pytest.approx(share * 300_724.0)
    assert got["equity"] == pytest.approx(300_724.0 * (1.0 - share))
    line = next(l for l in got["claims"]["lines"] if l["item"] == "noncontrolling_interests")
    assert line["value"] == pytest.approx(got["value"]) and line["sign"] == -1
    assert "in place of the carrying amount, 4,078mm" in line["note"]
    assert got["claims"]["total"] == pytest.approx(-got["value"] - 100.0)
    assert claims["lines"][0]["value"] == 4078.0          # the caller's claims are not changed


def test_a_minority_carried_at_nil_is_valued_and_the_rule_reaches_only_the_register(tmp_path):
    """A minority carried at a negative amount is on file as nil, and its claim becomes its
    share of the group's equity all the same. A company the register does not name, a
    register row that cannot be a share, and a group with no equity above nil are left as
    they are."""
    register = _register(tmp_path)
    held = {"lines": [{"item": "noncontrolling_interests", "label": "nci", "value": 0.0,
                      "sign": -1}], "total": 0.0, "reason": None}
    got = OC.minority_at_value("NIL", held, 100_000.0, register)
    assert got["carrying"] == 0.0
    assert got["value"] == pytest.approx(100_000.0 * 573.0 / 6289.0)
    # no claims on file at all: the line is added
    none = OC.minority_at_value("NIL", {"lines": [], "total": 0.0, "reason": "none"}, 1000.0,
                                register)
    assert none["claims"]["reason"] is None and len(none["claims"]["lines"]) == 1
    assert OC.minority_at_value("AZN", held, 100_000.0, register) is None
    assert OC.minority_at_value("BAD", held, 100_000.0, register) is None
    assert OC.minority_at_value("NIL", held, -5.0, register) is None
    assert OC.minority_at_value("NIL", held, None, register) is None


def test_the_committed_minorities_register_sources_every_row():
    rows = OC.minorities()
    assert set(rows) == {"ROG"}      # GSK's ViiV is a price paid, not a share of earnings
    for ticker, row in rows.items():
        assert row["source"] and row["year"], ticker
        assert 0 < row["share"] < 0.5, ticker


def test_viivs_outside_owner_is_taken_at_the_price_paid_for_the_stake(tmp_path, cache):
    """Shionogi paid $2.125bn for 11.7% of ViiV in March 2026, so the 21.7% GSK does not own
    is $3,941mm, GBP 3,084mm at the book's 1.2781. The row stands in place of the filed minus
    GBP 421mm, and GSK is not in the register of minorities at a share of earnings."""
    rows = [r for r in OC.curated()["GSK"] if r["item"] == "noncontrolling_interests"]
    assert len(rows) == 1 and rows[0]["sign"] == -1
    assert rows[0]["value"] == pytest.approx(2125 / 0.117 * 0.217 / 1.2781, abs=1.0)
    assert "GSK" not in OC.minorities()
    path = str(tmp_path / "claims.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (ticker, name, cik) VALUES ('GSK', 'GSK', 1131399)")
    conn.commit()
    OC.store(conn, cache)                                 # the committed curated file
    lines = [l for l in OC.for_company(conn, "GSK")["lines"]
             if l["item"] == "noncontrolling_interests"]
    assert len(lines) == 1 and lines[0]["value"] == rows[0]["value"]
    conn.close()
