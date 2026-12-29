"""The Financials frame's JavaScript tests (frontend/tests/financials), run from pytest the way
``test_comps_js.py`` runs the Comps frame's. A machine without node skips them."""

from __future__ import annotations

import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
NODE = shutil.which("node")
TESTS = "frontend/tests/financials/*.test.mjs"


@pytest.mark.skipif(NODE is None, reason="node not installed")
def test_financials_js():
    assert list(ROOT.glob(TESTS)), f"no JavaScript tests match {TESTS}"
    result = subprocess.run([NODE, "--test", TESTS], cwd=ROOT, capture_output=True,
                            text=True, timeout=300)
    assert result.returncode == 0, result.stdout[-4000:] + result.stderr[-2000:]
