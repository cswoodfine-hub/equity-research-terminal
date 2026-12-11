"""A stopping rate is read for the price it meets (forecast.billed_stopping, 2026-12-11):
on a labelled-year price the cited annual share is the hazard, so a start is billed its
mean time on drug, not half a year more."""
import math

import pytest

import forecast as F


def test_per_beneficiary_is_the_default_and_unchanged():
    assert F.billed_stopping(0.3, None) == 0.3 == F.billed_stopping(0.3, "per_beneficiary")


@pytest.mark.parametrize("median_months", [8.5, 17.1, 32.0])
def test_a_median_derived_rate_bills_the_mean_duration(median_months):
    d = 1 - 0.5 ** (12 / median_months)
    billed_years = 1 / F.billed_stopping(d, "labelled_year")
    assert billed_years == pytest.approx(median_months / 12 / math.log(2))


def test_a_rate_at_or_past_one_year_on_drug_caps_at_one_and_a_course_is_left_alone():
    assert F.billed_stopping(0.745, "labelled_year") == 1.0
    assert F.billed_stopping(1.0, "labelled_year") == 1.0


def test_an_unknown_basis_is_refused():
    with pytest.raises(F.ForecastError, match="price_basis"):
        F.billed_stopping(0.3, "monthly")


def test_a_layer_with_its_own_price_takes_its_own_basis_not_the_products():
    scalars = {"list_price_per_patient": 0.1, "gross_to_net_pct": 0.0,
               "discontinuation_pct": 0.5, "price_basis": "labelled_year"}
    _, d_inherit = F.layer_terms(scalars, {"base_pool_overlap_pct": 0.0})
    _, d_own = F.layer_terms(scalars, {"list_price_per_patient": 0.2, "discontinuation_pct": 0.5})
    assert d_inherit == pytest.approx(-math.log(0.5)) and d_own == 0.5
