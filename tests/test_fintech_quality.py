"""One named test per contract check, so a failure shows the rule that broke."""

from pathlib import Path

import pytest

from contract_lab.checks import build_checks, run_checks
from contract_lab.duckdb_runner import load_tables
from contract_lab.loader import load_contract

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = load_contract(ROOT / "contracts" / "fintech" / "payments.odcs.yaml")
CHECKS = build_checks(CONTRACT)


@pytest.fixture(scope="module")
def con(fintech_data_dir):
    """Clean generated data, loaded once for all checks in this module."""
    return load_tables(CONTRACT, fintech_data_dir)


@pytest.mark.parametrize("check", CHECKS, ids=[c.id for c in CHECKS])
def test_check(con, check):
    [result] = run_checks(con, [check])
    assert result.passed, (
        f"check {check.id} failed\n"
        f"  expected: {check.operator} {check.expected!r}\n"
        f"  actual:   {result.actual!r}\n"
        f"  sql:\n{check.sql}"
    )
