"""The launch productivity study's own arithmetic (research/launch_productivity/study.py)."""
import importlib.util
import math
import pathlib
import random

import pytest

_PATH = pathlib.Path(__file__).resolve().parents[2] / "research" / "launch_productivity" / "study.py"
_spec = importlib.util.spec_from_file_location("lp_study", _PATH)
study = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(study)

CURVE = [(0.0, 0.1), (0.5, 0.6), (1.0, 1.0)]


def test_the_ramp_interpolates_and_holds_at_peak():
    assert study.share_of_peak(0.25, CURVE) == pytest.approx(0.35)
    assert study.share_of_peak(1.7, CURVE) == 1.0


def test_a_launch_at_peak_is_carried_at_the_lifes_average_level():
    mean = sum(min(study.share_of_peak(a / 4, CURVE), 1.0) for a in range(study.LIFE)) / study.LIFE
    assert study.life_level(100.0, 8, CURVE, 4) == pytest.approx(100.0 * mean)
    # A first-year launch is scaled up by its distance from peak.
    assert study.life_level(10.0, 0, CURVE, 4) == pytest.approx(10.0 / 0.1 * mean)


def test_out_of_sample_k_recovers_the_pool_when_own_records_mislead():
    pool = 0.3
    panel = [{"ticker": str(i), "own": own, "n": 10, "real": pool}
             for i, own in enumerate((0.1, 0.6, 0.2, 0.9, 0.05))]
    assert all(math.isinf(row["k"]) for row in study.loo_k(panel, pool))


def test_out_of_sample_k_trusts_own_records_that_hold():
    panel = [{"ticker": str(i), "own": own, "n": 10, "real": own}
             for i, own in enumerate((0.1, 0.6, 0.2, 0.9, 0.05))]
    assert all(row["k"] == 1 for row in study.loo_k(panel, 0.3))


def test_a_factor_that_explains_the_miss_is_fitted_on_the_others():
    zs = (-1.0, -0.5, 0.0, 0.5, 1.0)
    panel = [{"ticker": str(i), "e2": 0.3, "F": z, "real": 0.3 * math.exp(0.4 * z)}
             for i, z in enumerate(zs)]
    got = study.loo_factor(panel, "F")
    for row, f in zip(got, panel):
        assert row["pred"] == pytest.approx(f["real"], rel=1e-6)


def test_a_constant_factor_cannot_be_tested():
    panel = [{"ticker": str(i), "e2": 0.3, "F": 0.0, "real": 0.2} for i in range(4)]
    assert study.loo_factor(panel, "F") is None


def test_the_decline_is_the_annual_rate_from_early_to_late():
    rows = [{"ticker": str(i), "early": {"level": 40.0, "rd": 100.0},
             "late": {"level": 20.0, "rd": 100.0}} for i in range(5)]
    got = study.decline(rows, random.Random(1))
    assert got["d"] == pytest.approx(1 - 0.5 ** (1 / 6))
    assert got["interval"][0] == pytest.approx(got["d"]) and got["passes"]
