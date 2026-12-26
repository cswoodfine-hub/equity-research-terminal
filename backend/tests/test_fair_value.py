"""Fair value across lenses: revenue against guidance, comparables, and the markers."""

import math

import pytest

import breakpoints as B
import db
import fair_value as F


def _company(tmp_path, close=300.0, guidance=None, fx_basis="reported"):
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = str(tmp_path / "fv.db")
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'AMGN', 'Amgen')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, is_marketed) VALUES (1, 1, 'Repatha', 1)")
    rows = [("therapy_mode", None, "marketed", "approved and selling"),
            ("base_revenue", 3000, None, "Amgen 10-K (0000318154-26-000010)"),
            ("revenue_growth_pct", 0.10, None, "Amgen 10-Q (0000318154-26-000126)"),
            ("terminal_growth_pct", 0.0, None, "convention: faded to flat"),
            ("forecast_start_year", 2026, None, "the year after the last reported full year"),
            ("forecast_years", 10, None, "convention"),
            ("wacc", 0.08, None, "judgement"), ("pos", 1.0, None, "approved and selling"),
            ("cogs_pct", 0.3, None, "filed lines"), ("sga_pct", 0.2, None, "filed lines"),
            ("rd_pct", 0.1, None, "filed lines"), ("tax_rate", 0.15, None, "filed lines")]
    import assumptions
    assumptions.save(conn, 1, [{"key": k, "value": v, "text_value": t, "source": s}
                               for k, v, t, s in rows])
    for metric, value in (("Revenues", 3000e6), ("WeightedAverageDilutedShares", 100e6)):
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, period_end, value, unit)"
                     " VALUES (1, ?, 'FY', 2025, '2025-12-31', ?, 'USD')", (metric, value))
    for metric, value in (("CashAndEquivalents", 1000e6), ("TotalDebt", 3000e6)):
        conn.execute("INSERT INTO financials (company_id, metric, period_type, fiscal_year, period_end, value, unit)"
                     " VALUES (1, ?, 'instant', 2025, '2025-12-31', ?, 'USD')", (metric, value))
    conn.execute("INSERT INTO prices (company_id, as_of, close, interval, source) VALUES (1, '2025-06-30', 250, '1d', 't')")
    conn.execute("INSERT INTO prices (company_id, as_of, close, interval, source) VALUES (1, '2025-12-31', ?, '1d', 't')", (close,))
    for metric, period, value, low, high in (guidance or []):
        # A growth guide draws a lens only where the release states a currency basis,
        # so the default here is the one a lens can be read from.
        conn.execute("INSERT INTO consensus_estimates (company_id, metric, period, value,"
                     " low, high, currency, source, as_of, note, fx_basis)"
                     " VALUES (1, ?, ?, ?, ?, ?, 'USD', 'guidance', '2025-12-01', 'q', ?)",
                     (metric, period, value, low, high, fx_basis))
    for period, eps in (("FY2025", 20.0), ("FY2026", 24.0)):
        conn.execute("INSERT INTO consensus_estimates (company_id, metric, period, value, currency, source, as_of)"
                     " VALUES (1, 'EPS', ?, ?, 'USD', 'nasdaq', '2025-12-01')", (period, eps))
    conn.execute("INSERT INTO consensus_estimates (company_id, metric, period, value, low, high, currency, source, as_of, note)"
                 " VALUES (1, 'PriceTarget', '12M', 320, 280, 400, 'USD', 'nasdaq', '2025-12-01', '3 buy')")
    conn.commit()
    conn.close()
    return path


def test_quartiles_need_four_values():
    assert F._quartiles([1, 2, 3]) is None
    assert F._quartiles([1, 2, 3, 4, 5]) == (2, 3, 4)
    assert F._quartiles([1, None, 2, float("nan"), 3, 4]) is not None


def test_growth_guidance_is_applied_to_the_prior_year_and_says_so(tmp_path):
    path = _company(tmp_path, guidance=[("RevenueGrowth", "FY2026", 4.0, 3.0, 5.0)])
    conn = db.get_connection(path)
    got = F.guidance(conn, 1, 2026, 3000e6, "USD")
    conn.close()
    assert (got["low"], got["mid"], got["high"]) == pytest.approx((3090, 3120, 3150))
    assert got["basis"] == ("growth of 3% to 5% on a reported basis, applied to "
                            "FY2025 reported revenue")


def test_growth_guidance_on_the_wrong_basis_is_withheld(tmp_path):
    """A rate guided at constant exchange rates cannot be applied to reported revenue,
    and a rate with no stated basis cannot be assumed onto one."""
    cer = _company(tmp_path / "cer", guidance=[("RevenueGrowth", "FY2026", 4.0, 3.0, 5.0)],
                   fx_basis="cer")
    conn = db.get_connection(cer)
    assert "constant exchange rates" in F.guidance(conn, 1, 2026, 3000e6, "USD")["reason"]
    conn.close()

    unstated = _company(tmp_path / "none",
                        guidance=[("RevenueGrowth", "FY2026", 4.0, 3.0, 5.0)],
                        fx_basis=None)
    conn = db.get_connection(unstated)
    assert "states no currency basis" in F.guidance(conn, 1, 2026, 3000e6, "USD")["reason"]
    conn.close()


def test_guidance_in_another_currency_is_not_read_against_the_book(tmp_path):
    path = _company(tmp_path, guidance=[("Revenue", "FY2026", 3300e6, None, None)])
    conn = db.get_connection(path)
    assert F.guidance(conn, 1, 2026, 3000e6, "DKK") == {"reason": "FY2026 guidance is in USD, the book in DKK"}
    assert F.guidance(conn, 1, 2026, 3000e6, "USD")["mid"] == pytest.approx(3300)
    conn.close()


def test_matching_revenue_to_guidance_moves_value_by_the_revenue_it_explains(tmp_path):
    # The book grows 3,000 to 3,300 in 2026; guidance says 3,630, ten percent higher.
    path = _company(tmp_path, guidance=[("Revenue", "FY2026", 3630e6, 3465e6, 3795e6)])
    book = B.Book(path, "AMGN")
    split = F.revenue_split(book)
    assert split["ok"] and split["modelled"]["total"] == pytest.approx(3300)
    assert split["gap_pct"] == pytest.approx(0.10)
    assert split["matched_low"] < split["matched_equity"] < split["matched_high"]
    # One marketed product with no costs that move off revenue: the value scales with it.
    enterprise = book.equity - book.per_share(book.net_cash)
    assert split["matched_equity"] - book.per_share(book.net_cash) == pytest.approx(enterprise * 1.1, rel=1e-6)
    assert split["explained_by_revenue"] == pytest.approx(split["matched_equity"] - book.equity)
    assert split["left_for_conventions"] == pytest.approx(book.close - split["matched_equity"])


def test_no_guidance_is_a_reason_not_a_number(tmp_path):
    split = F.revenue_split(B.Book(_company(tmp_path), "AMGN"))
    assert split == {"ok": False, "reason": "no FY2026 revenue guidance on file"}


def test_next_twelve_months_eps_weights_the_two_years():
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE consensus_estimates (company_id, metric, period, value, source, as_of)")
    conn.executemany("INSERT INTO consensus_estimates VALUES (1, 'EPS', ?, ?, 'nasdaq', '2026-09-01')",
                     [("FY2026", 36.53), ("FY2027", 46.16)])
    got = F._ntm_eps(conn, 1, "2026-09-16")
    weight = 106 / 365.0
    assert got["weight_this_year"] == pytest.approx(weight)
    assert got["value"] == pytest.approx(36.53 * weight + 46.16 * (1 - weight))


def test_comps_value_the_company_at_its_peers_quartiles(tmp_path):
    book = B.Book(_company(tmp_path), "AMGN")
    own = F._metrics(book)
    peers = [{"ticker": t, "pe_ntm": pe, "ev_sales": evs}
             for t, pe, evs in (("A", 10, 2), ("B", 12, 3), ("C", 14, 4), ("D", 16, 5), ("E", 18, 6))]
    lenses = {l["key"]: l for l in F.comps(book, peers + [{"ticker": "AMGN", "pe_ntm": 99, "ev_sales": 99}])}
    assert lenses["pe_ntm"]["mid"] == pytest.approx(14 * own["eps_ntm"])
    assert lenses["pe_ntm"]["peers"] == 5
    assert lenses["ev_sales"]["low"] == pytest.approx(3 * own["revenue_ps"] + own["net_cash_ps"])


def test_the_company_view_carries_its_lenses_with_bases(tmp_path, monkeypatch):
    # Repatha grows 10% a year on a filed rate: its band's fade quartiles are 3 and 8 years.
    measured = {"bands": [{"band": (0.0, 0.10), "n": 9, "peaked": 6, "censored": 3,
                           "low": 3, "median": 5, "high": 8}]}
    monkeypatch.setattr(F.GA, "measure", lambda path=None: measured)
    monkeypatch.setattr(F, "precedents", lambda path=None: [])      # tested on its own below
    path = _company(tmp_path, guidance=[("Revenue", "FY2026", 3630e6, 3465e6, 3795e6)])
    got = F.company(path, "AMGN", peers=[])
    keys = [l["key"] for l in got["lenses"]]
    assert keys == ["sotp_wacc", "sotp_fade", "sotp_guidance", "sourced_corrections",
                    "targets", "range"]
    fade = got["lenses"][1]
    assert fade["products"] == 1 and fade["low"] < got["equity_per_share"] < fade["high"]
    wacc = got["lenses"][0]
    assert wacc["mid"] == pytest.approx(got["equity_per_share"])
    assert wacc["low"] < wacc["mid"] < wacc["high"]
    assert (got["lenses"][4]["low"], got["lenses"][4]["high"]) == (280, 400)
    assert (got["lenses"][5]["low"], got["lenses"][5]["high"]) == (250, 300)
    assert all(l["basis"] for l in got["lenses"])


def test_guidance_that_cannot_be_read_against_the_book_says_why(tmp_path):
    cases = (([("RevenueGrowth", "FY2026", None, None, None)], "FY2026 revenue guidance is stated in words, not a number"),
             ([("Revenue", "FY2026", None, None, None)], "the company gives no FY2026 revenue guidance"),
             ([("ProductSales", "FY2026", 5195e6, 5130e6, 5260e6)], "FY2026 guidance covers product sales only, not total revenue"))
    for i, (rows, reason) in enumerate(cases):
        path = _company(tmp_path / str(i), guidance=rows)
        assert F.revenue_split(B.Book(path, "AMGN")) == {"ok": False, "reason": reason}


def test_takeover_precedents_read_the_file_and_skip_small_targets(tmp_path):
    csv_path = tmp_path / "p.csv"
    csv_path.write_text(
        "# c\nacquirer,target,announced,offer_per_share_usd,equity_value_musd,enterprise_value_musd,ev_basis,"
        "target_cash_musd,target_debt_musd,balance_sheet_date,revenue_fy_musd,revenue_fy_year,revenue_ttm_musd,"
        "ttm_end,premium_pct,accessions,quotes,note\n"
        "A,T1,2020-01-01,1,,40000,stated,,,,10000,2019,,,,a,q,\n"
        "A,T2,2020-01-01,1,30000,,computed,2000,4000,2019-12-31,5000,2019,,,,a,q,\n"
        "A,T3,2020-01-01,1,,24000,stated,,,,4000,2019,,,,a,q,\n"
        "A,T4,2020-01-01,1,,50000,stated,,,,5000,2019,,,,a,q,\n"
        "A,T5,2020-01-01,1,,9000,stated,,,,300,2019,,,,a,q,\n"
        "A,T6,2020-01-01,1,20000,,computed,,,,2000,2019,,,,a,q,\n"
        "A,T7,2020-01-01,1,,8000,stated,,,,900,2019,1600,2019-09-30,,a,q,\n")
    deals = F.precedents(csv_path)
    assert [d["target"] for d in deals] == ["T1", "T2", "T3", "T4", "T5", "T7"]
    assert deals[-1]["revenue_musd"] == 1600             # trailing twelve months win
    assert deals[1]["ev_musd"] == 32000 and deals[1]["multiple"] == pytest.approx(6.4)
    book = B.Book(_company(tmp_path / "c"), "AMGN")
    got = F.takeover(book, deals)
    own = F._metrics(book)
    assert got["deals"] == 5                         # T5's 300mm of revenue is left out
    assert got["peer_quartiles"] == pytest.approx((5.0, 6.0, 6.4))   # multiples 4, 5, 6, 6.4, 10
    assert got["mid"] == pytest.approx(6.0 * own["revenue_ps"] + own["net_cash_ps"])


def _band(low, high):
    return [{"key": "sotp_wacc", "lens": "sum of the parts, discount rate ±1 point",
             "low": low, "mid": 100.0, "high": high},
            # Another way of pricing the share, not the model's own range: never widens it.
            {"key": "targets", "lens": "analyst price targets", "low": 10.0, "mid": 50.0,
             "high": 900.0}]


@pytest.mark.parametrize("close, call", [(79.0, "Strong buy"), (95.0, "Buy"),
                                         (100.0, "Hold"), (115.0, "Hold"),
                                         (121.0, "Sell")])
def test_the_rating_is_where_the_price_sits_in_the_models_own_range(close, call):
    got = F.rating(100.0, close, 0.08, 2.0, _band(80.0, 120.0))
    assert got["ok"] and got["rating"] == call
    assert got["lenses"] == ["sotp_wacc"]


def test_the_twelve_month_value_rolls_at_the_cost_of_equity_less_the_dividend():
    got = F.rating(100.0, 90.0, 0.08, 2.0, _band(80.0, 120.0))
    assert got["forward_12m"] == pytest.approx(106.0)
    assert got["forward_low"] == pytest.approx(80.0 * 1.08 - 2.0)
    assert got["upside_12m"] == pytest.approx(106.0 / 90.0 - 1)
    assert got["total_return"] == pytest.approx(108.0 / 90.0 - 1)


def test_a_fairly_priced_share_is_a_hold_not_a_buy_on_the_cost_of_equity():
    """At the price the model reads as fair, the twelve-month value sits above the price
    by the cost of equity. That is the return the share owes, not upside."""
    got = F.rating(100.0, 100.0, 0.08, 0.0, _band(80.0, 120.0))
    assert got["upside_12m"] == pytest.approx(0.08)
    assert got["rating"] == "Hold"


def test_no_value_or_no_price_is_a_reason_not_a_rating():
    assert F.rating(None, 100.0, 0.08, 0.0, [])["ok"] is False
    assert F.rating(100.0, None, 0.08, 0.0, [])["reason"] == "no share price on file"
    lone = F.rating(100.0, 90.0, None, None, [])
    assert lone["rating"] is None and lone["reason"] and lone["forward_12m"] is None


def test_the_sourced_corrections_lens_moves_only_what_it_registered():
    """L5 (research/edge/PREREGISTRATION.md): Phase 3 odds recalibrated, products still
    climbing at their mean peak, a takeover option only at $25bn or less. Never in the
    rating's lenses, so it moves no call."""
    import fair_value as F

    # The Phase 3 line's gate: the readout at even odds, failing leaves the development
    # spent (-2.0), passing is worth 22.0, so today's 10.0 is -2.0 + 0.5 x 24.0.
    gate = {"gate": "p3_to_nda", "p_gate": 0.5, "pos_now": 0.44, "pos_success": 0.88,
            "pos_failure": 0.0, "rnpv_now": 10.0, "rnpv_success": 22.0, "rnpv_failure": -2.0}

    class Stub:
        sotp = {"enterprise": 100.0, "enterprise_today": 100.0, "price_date": "2026-11-30"}
        shares, close, equity = 1e6, 10.0, 50.0
        counted = [{"rnpv_share": 10.0, "pos": 0.44, "phase": "Phase 3", "is_marketed": False,
                    "gate": gate},
                   {"rnpv_share": 20.0, "pos": 1.0, "is_marketed": True, "peak_year": 2024}]

        def per_share(self, mm):
            return mm * 1e6 / self.shares
    got = F.sourced_corrections(Stub())
    p3 = -2.0 + F._recalibrated(0.5) * 24.0        # the Phase 3 product after its odds
    take = lambda r: 1 + (1 - (1 - r) ** 3) * 0.53
    assert got["low"] == pytest.approx((50.0 + (p3 - 10.0) + 0.3 * p3) * take(0.02))
    assert got["high"] == pytest.approx((50.0 + (p3 - 10.0) + 0.65 * p3) * take(0.05))
    assert got["phase3_recalibrated"] == 1 and got["takeover_option"]
    assert "sourced_corrections" not in F.MODEL_LENSES


def test_the_recalibration_moves_the_readout_odds_and_chains_the_rest():
    """Audit W2-11: RECAL was fitted on the Phase 3 readout's own odds, so it is applied to
    p_gate, and the NDA/BLA step after the readout stays in the success leg. The line is
    worth rnpv_failure + recal(p_gate) x swing. In probability, the all-indication chain
    (0.578 then 0.906, 0.524) reads 0.736 this way, the audit's figure, where the
    cumulative odds gave 0.750; Oncology's (0.477 then 0.920) reads 0.632 against 0.629."""
    import fair_value as F
    gate = {"gate": "p3_to_nda", "p_gate": 0.477, "pos_now": 0.4388, "pos_success": 0.92,
            "pos_failure": 0.0, "rnpv_now": 0.477 * 300.0 - 40.0, "rnpv_success": 260.0,
            "rnpv_failure": -40.0}
    assert F.recalibrated_value(gate) == pytest.approx(-40.0 + F._recalibrated(0.477) * 300.0)
    # In probability: the gate's odds recalibrated, times the step still ahead of it.
    assert F._recalibrated(0.578) * 0.906 == pytest.approx(0.736, abs=0.001)
    assert F._recalibrated(0.524) == pytest.approx(0.750, abs=0.001)
    assert F._recalibrated(0.477) * 0.92 == pytest.approx(0.632, abs=0.001)
    assert F._recalibrated(0.4388) == pytest.approx(0.629, abs=0.001)
    # A stated-leg gate has no p_gate: its odds are read off its legs.
    stated = {**gate, "p_gate": None, "pos_now": 0.6, "pos_success": 0.9, "pos_failure": 0.15}
    assert F.recalibrated_value(stated) == pytest.approx(
        -40.0 + F._recalibrated(0.6) * 300.0)


def test_a_line_past_its_readout_or_without_a_gate_is_unchanged():
    """A line at the NDA/BLA gate has read out: recalibrating readout odds on it would
    carry an FDA step of 0.92 to 0.99. It stands, as does a line with no gate."""
    import fair_value as F
    nda = {"gate": "nda_to_approval", "p_gate": 0.92, "pos_now": 0.92, "pos_success": 1.0,
           "pos_failure": 0.0, "rnpv_now": 92.0, "rnpv_success": 100.0, "rnpv_failure": 0.0}
    assert F.recalibrated_value(nda) is None and F.recalibrated_value(None) is None

    class Stub:
        sotp = {"enterprise": 100.0, "enterprise_today": 100.0, "price_date": "2026-11-30"}
        shares, close, equity = 1e6, 10.0, 50.0
        counted = [{"rnpv_share": 92.0, "pos": 0.92, "phase": "Phase 3", "is_marketed": False,
                    "gate": nda, "peak_year": 2020},
                   {"rnpv_share": 8.0, "pos": 0.5, "phase": "Phase 3", "is_marketed": False,
                    "gate": None, "peak_year": 2020}]

        def per_share(self, mm):
            return mm * 1e6 / self.shares
    got = F.sourced_corrections(Stub())
    assert got["phase3_recalibrated"] == 0 and got["phase3_left"] == 2
    take = lambda r: 1 + (1 - (1 - r) ** 3) * 0.53
    # Only the climbing products' mean peak and the takeover option move it.
    assert got["low"] == pytest.approx((50.0 + 0.3 * 100.0) * take(0.02))


def _launch_book(future):
    from types import SimpleNamespace
    calls = []

    def price_gap(book, parts, rate=None):
        calls.append(rate)
        return 100.0 * (rate if rate is not None else 0.3) - 50.0
    return SimpleNamespace(sotp={"future": future}, price_gap=price_gap, book=1.0,
                           parts=[], close=50.0, equity=30.0), calls


def test_the_launch_record_lens_reruns_the_sum_at_the_own_rate_and_the_pools():
    import fair_value as FVL
    book, calls = _launch_book({"own_rate": 0.15, "rate": 0.33, "rate_used": 0.30,
                                "own_launches": 7, "credibility": 0.18, "value": 1.0,
                                "own_counted": True})
    got = FVL.launch_record_range(book)
    assert calls == [0.15, 0.33]
    assert got["own_equity"] == pytest.approx(15.0) and got["pool_equity"] == pytest.approx(33.0)
    assert (got["low"], got["mid"], got["high"]) == (pytest.approx(15.0), 30.0, pytest.approx(33.0))
    # Shown, never rated on.
    assert "sotp_launch_record" not in FVL.MODEL_LENSES


def test_no_launch_record_is_no_lens():
    import fair_value as FVL
    book, _ = _launch_book({"own_rate": None, "rate": 0.33, "own_launches": 0, "value": 1.0})
    assert FVL.launch_record_range(book) is None
