"""A cliff behind a product goes on falling where a competitor is on the market, and holds
where nothing copies it. The engine treated both as flat for ever.

From 2026-12-22 (roadmap R6a, audit W3-10) a line with a copy selling goes on down the same
erosion curve a cliff ahead of it runs on, from where the months since the copy's launch
leave it, rather than falling at the tail rate alone: a cliff a day either side of the base
is then worth about the same. The tail is the least it falls a year."""

import pytest

import assumptions
import competitors as C
import db
import forecast as F
from fetchers import exclusivity_purplebook as PB

DEFAULTS = {"small molecule": {"year1_pct": 0.71, "decay_pct": 0.31, "late_decay_pct": 0.23,
                               "late_from_year": 4, "tail_decay_pct": None, "source": "s"},
            "biologic": {"year1_pct": 0.25, "decay_pct": 0.25, "late_decay_pct": None,
                         "late_from_year": None, "tail_decay_pct": 0.08, "source": "s"}}
SELLING = {"kind": "generic", "since": "2023-07-31", "basis": "FDA Paragraph IV list"}
LAUNCH = F.cliff_instant("2023-07-31")


def _step(year, shape, cliff=LAUNCH):
    """The curve's own step into ``year``, from where the line stands in the year before."""
    return F.kept(year, cliff, *shape) / F.kept(year - 1, cliff, *shape)


SMALL = (0.71, 0.31, 0.23, 4)
BIOLOGIC = (0.25, 0.25, None, None)


def _past(modality="small molecule", growth=0.0, competitor=None, share_abroad=0.5,
          observed=True, **over):
    """A marketed product whose loss of exclusivity is three years behind the forecast.
    ``observed``: the record is a launch someone recorded, which is a copy on the market
    whether or not the competitor record carries it."""
    scalars = {"therapy_mode": "marketed", "base_revenue": 1000.0, "revenue_growth_pct": growth,
               "wacc": 0.08, "forecast_start_year": 2026, "forecast_years": 10,
               "cogs_pct": 0.2, "sga_pct": 0.2, "rd_pct": 0.1, "tax_rate": 0.2, "pos": 1.0}
    scalars.update(over)
    return {"scalars": scalars, "indications": [], "is_marketed": True, "modality": modality,
            "loe": ({"year": 2023, "basis": "generic marketed", "observed": True}
                    if observed else {"year": 2023, "basis": "compound patent"}),
            "erosion_defaults": DEFAULTS, "competitor": competitor,
            # the rule is for the US share, so the product has to report one
            "regions": [{"region": "INTL", "label": "Outside the US", "share": share_abroad,
                         "year": None, "in_base": True, "basis": "expired"}]
            if share_abroad else []}


def test_a_line_goes_on_falling_at_the_tail_rate_and_never_slower():
    flat = F.continue_decline([100.0, 100.0, 100.0], 100.0, 0.10)
    assert flat == pytest.approx([90.0, 81.0, 72.9])
    rising = F.continue_decline([110.0, 121.0], 100.0, 0.10)
    assert rising == pytest.approx([90.0, 81.0])                # a rise is not kept
    # a fall steeper than the tail is the path's own, and the tail takes over after it
    steep = F.continue_decline([70.0, 56.0, 53.2, 53.2], 100.0, 0.10)
    assert steep == pytest.approx([70.0, 56.0, 50.4, 45.36])
    # with nothing reported before the path, its first year stands
    assert F.continue_decline([100.0, 100.0], None, 0.10) == pytest.approx([100.0, 90.0])


def test_the_terminal_value_of_a_falling_line_is_the_falling_stream():
    rate, tail = 0.08, 0.10
    multiple = F.terminal_multiple(0.0, rate, 2035, 2023, True, 0.71, 0.31, 0.23, 4, tail)
    assert multiple == pytest.approx((1 - tail) / (rate + tail))
    assert multiple < F.terminal_multiple(0.0, rate, 2035, 2023, True, 0.71, 0.31, 0.23, 4)
    path = F.terminal_path(0.0, 2035, 2023, True, 0.71, 0.31, 0.23, 4,
                           years=range(2036, 2400), tail=tail)
    assert path[2036] == pytest.approx(0.9) and path[2037] == pytest.approx(0.81)
    present = sum(f / (1 + rate) ** (y - 2035) for y, f in path.items())
    assert present == pytest.approx(multiple, rel=1e-6)          # the stream it discounts


def test_nothing_copying_it_and_the_product_holds_as_it_always_did():
    got = F.build(_past(observed=False))
    assert got["loe_in_base"] is True and got["competitor_tail"] is None
    assert got["revenue_after_loe"] == pytest.approx([1000.0] * 10)
    assert all(len(part) == 3 for part in got["terminal_tail"]["parts"])


def test_a_competitor_on_the_market_and_the_us_line_goes_on_down_the_curve():
    held, falling = F.build(_past(observed=False)), F.build(_past(competitor=SELLING))
    assert falling["competitor_tail"]["rate"] == pytest.approx(0.23)     # the late rate
    assert falling["competitor_tail"]["cliff"] == pytest.approx(LAUNCH)
    # 2.4 years past the generic's launch the curve still falls at its early rate, 31% a
    # year, where the tail alone took 23%: the line is where the curve has it, not where
    # a tail that ignored the curve did.
    first = _step(2026, SMALL)
    assert first == pytest.approx(1.0 - 0.31)
    assert falling["revenue_after_loe"][0] == pytest.approx(500.0 + 500.0 * first)
    assert falling["revenue_after_loe"][1] == pytest.approx(
        500.0 + 500.0 * first * _step(2027, SMALL))
    us, abroad = falling["terminal_tail"]["parts"]
    assert us[2] is False and us[4] == {"cliff": pytest.approx(LAUNCH), "floor": 0.23}
    assert len(abroad) == 3
    assert falling["rnpv"] < held["rnpv"]
    assert any("goes on down the erosion curve from where it stands" in n
               and "never slower than 23% a year" in n for n in falling["notes"])
    # the terminal value of the US share is the falling stream, not a flat one
    assert falling["terminal_pv"] < held["terminal_pv"]


def test_a_biologic_goes_on_down_its_own_curve_and_the_tail_is_a_floor():
    """The biologic row's 8% was measured on worldwide revenue three or more years on and
    applied to the US share; the filers' own US lines fall 16% to 57% a year through year
    eight (data/erosion_defaults.csv), and a biologic cliff ahead runs at 25%. Behind the
    base it runs on the same 25%, so the date no longer decides which rate applies."""
    got = F.build(_past(modality="biologic", competitor={**SELLING, "kind": "biosimilar"}))
    assert got["competitor_tail"]["rate"] == pytest.approx(0.08)
    assert got["revenue_after_loe"][:2] == pytest.approx([500.0 + 375.0, 500.0 + 281.25])
    # a seed's own tail is still the least the line falls, where it is the steeper
    own = F.build(_past(modality="biologic", competitor=SELLING, erosion_tail_decay_pct=0.30))
    assert own["revenue_after_loe"][0] == pytest.approx(500.0 + 350.0)


def test_a_steeper_reported_fall_runs_first_and_the_curve_takes_over_from_it():
    """Stelara fell 41% in its first year of biosimilars. The model fades that to nil in
    five years; the line takes the steeper of the reported fall and the curve each year,
    never both, so the fall runs first and the curve's own rate takes over and stays."""
    got = F.build(_past(modality="biologic", growth=-0.40, terminal_growth_pct=0.0,
                        growth_fade_years=5, competitor={**SELLING, "kind": "biosimilar"}))
    abroad = got["regions"][0]["revenue_after_loe"]
    revenue = [total - other for total, other in zip(got["revenue_after_loe"], abroad)]
    revenue = [v * 2 for v in revenue]                         # the US half, as a whole
    changes = [b / a - 1 for a, b in zip([1000.0] + revenue, revenue)]
    assert changes[:3] == pytest.approx([-0.40, -0.32, -0.25])
    assert all(c <= -0.25 + 1e-9 for c in changes)
    assert changes[-1] == pytest.approx(-0.25)


def test_only_the_us_share_falls():
    """Symbicort earns 59% outside the United States, where the generic is not the
    question. The regions hold; the US share falls."""
    got = F.build(_past(competitor=SELLING, share_abroad=0.6))
    europe = got["regions"][0]["revenue_after_loe"]
    assert europe == pytest.approx([600.0] * 10)
    assert got["revenue_after_loe"][0] == pytest.approx(600.0 + 400.0 * _step(2026, SMALL))
    parts = got["terminal_tail"]["parts"]
    assert parts[0][4]["floor"] == pytest.approx(0.23) and len(parts[1]) == 3


def test_a_line_with_no_split_on_file_is_not_made_to_fall():
    """The record is of the US market. With no regional split there is no US share to
    apply it to, and taking the whole line as American cut Yaz by 88%."""
    got = F.build(_past(competitor=SELLING, share_abroad=None))
    assert got["competitor_tail"] is None
    assert got["competitor_unsplit"] == {"kind": "generic", "since": "2023-07-31"}
    assert got["revenue_after_loe"] == pytest.approx([1000.0] * 10)
    assert any("US share of revenue is not on file" in n for n in got["notes"])
    assert F.build(_past(share_abroad=None, observed=False))["competitor_unsplit"] is None
    # a launch on the record is a copy as much as the competitor record's, and is held
    # for want of a split the same way
    recorded = F.build(_past(share_abroad=None))
    assert recorded["competitor_unsplit"] == {"kind": "generic or biosimilar", "since": None}
    assert recorded["revenue_after_loe"] == pytest.approx([1000.0] * 10)


def test_a_launch_on_the_record_is_a_copy_without_a_competitor_row():
    """J&J's Xarelto: a generic marketed in October 2025 on the record and no competitor
    row. Dated a year earlier it held its base for ever (audit W3-10); a launch someone
    recorded is a copy on the market, so the line goes on down the curve."""
    got = F.build(_past())
    assert got["competitor_tail"]["kind"] == "generic or biosimilar"
    assert got["competitor_tail"]["cliff"] == 2023.5
    assert got["revenue_after_loe"][0] == pytest.approx(
        500.0 + 500.0 * F.kept(2026, 2023.5, *SMALL) / F.kept(2025, 2023.5, *SMALL))
    # with the region all American the line is split, and falls whole
    alone = _past(share_abroad=None)
    alone["regions"] = [{"region": "INTL", "label": "Outside the US", "share": 0.0,
                         "year": None, "in_base": True, "basis": "none sold"}]
    whole = F.build(alone)
    assert whole["competitor_unsplit"] is None
    assert whole["revenue_after_loe"][0] == pytest.approx(
        1000.0 * F.kept(2026, 2023.5, *SMALL) / F.kept(2025, 2023.5, *SMALL))


def test_a_cliff_still_ahead_is_untouched_by_a_competitor_record():
    inputs = _past(competitor=SELLING)
    inputs["loe"] = {"year": 2030, "basis": "patent"}
    ahead = F.build(inputs)
    inputs["competitor"] = None
    assert ahead["revenue_after_loe"] == F.build(inputs)["revenue_after_loe"]
    assert ahead["competitor_tail"] is None


def test_the_engine_is_told_only_where_a_competitor_is_selling(tmp_path):
    PURPLE = (
        "N/R/U,Applicant,BLA Number,Proprietary Name,Proper Name,License Type,Marketing Status,"
        "Approval Date,Ref. Product Proper Name,Ref. Product Proprietary Name\n"
        ',Amgen Inc.,761024,Amjevita,adalimumab-atto,351(k) Biosimilar,Rx,"April 6, 2023",'
        "adalimumab,Humira\n")
    path = tmp_path / "t.db"
    db.init(path)
    conn = db.get_connection(path)
    conn.execute("INSERT INTO companies (id, ticker, name) VALUES (1, 'ABBV', 'AbbVie')")
    conn.execute("INSERT INTO assets (id, owner_company_id, brand_name, modality, is_marketed,"
                 " internal_code) VALUES (1, 1, 'Humira', 'biologic', 1, 'BLA125057'),"
                 " (2, 1, 'Botox', 'biologic', 1, 'BLA103000')")
    PB.write_biosimilars(conn, PB.parse_biosimilars(PURPLE))
    conn.commit()
    none = tmp_path / "none.csv"
    none.write_text("ticker,brand,loe,basis,note\n")
    launches = tmp_path / "launches.csv"
    launches.write_text(
        "ticker,product,market,kind,status,launched,accession,form,filed,quote,note\n"
        "ABBV,Humira,US,biosimilar,on the market,2023-01,0001551152-24-000011,10-K,"
        '2024-02-20,"direct biosimilar competition",\n')
    # licensed and listed is not selling
    assert C.selling(conn, 1, launches=none, disclosed=none) is None
    got = C.selling(conn, 1, launches=launches, disclosed=none)
    assert got["kind"] == "biosimilar" and got["since"] == "2023-01"
    assert "0001551152-24-000011" in got["basis"]
    assert C.selling(conn, 2, launches=launches, disclosed=none) is None    # nothing copies it
    assert C.selling(conn, 99, launches=launches, disclosed=none) is None
    conn.close()


def test_the_file_gives_a_biologic_its_tail_and_a_small_molecule_its_late_rate():
    rows = assumptions.erosion_defaults()
    assert rows["biologic"]["tail_decay_pct"] == pytest.approx(0.08)
    assert rows["biologic"]["late_decay_pct"] is None        # a cliff ahead keeps one rate
    assert rows["small molecule"]["tail_decay_pct"] is None
    assert rows["small molecule"]["late_decay_pct"] == pytest.approx(0.23)
