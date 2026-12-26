"""Checks built from the contract pass on clean data and catch single bad values."""

from pathlib import Path

import pytest

from contract_lab.checks import build_checks, run_checks
from contract_lab.duckdb_runner import load_tables
from contract_lab.loader import load_contract

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = load_contract(ROOT / "contracts" / "fintech" / "payments.odcs.yaml")
CHECKS = build_checks(CONTRACT)

# payments:    6 required, 1 unique, 2 enum, 2 pattern, 2 number limits, 3 sql
# settlements: 6 required, 1 unique, 1 enum, 1 pattern, 1 sql
EXPECTED_CHECK_COUNT = 30


def failed_ids(con):
    return [r.check.id for r in run_checks(con, CHECKS) if not r.passed]


def test_check_count():
    assert len(CHECKS) == EXPECTED_CHECK_COUNT
    assert len({c.id for c in CHECKS}) == EXPECTED_CHECK_COUNT


def test_clean_data_passes_every_check(fintech_data_dir):
    con = load_tables(CONTRACT, fintech_data_dir)
    failures = [r for r in run_checks(con, CHECKS) if not r.passed]
    assert not failures, "\n".join(
        f"{r.check.id}: got {r.actual}, {r.check.operator} {r.check.expected}\n{r.check.sql}"
        for r in failures
    )


# The amount and currency changes use a FAILED payment, so the settlement totals still reconcile.
@pytest.mark.parametrize(
    "update, expected_failure",
    [
        (("UPDATE payments SET merchant_id = NULL WHERE payment_id = "
         "(SELECT MIN(payment_id) FROM payments)"), "payments.merchant_id.required"),
        (("UPDATE payments SET currency = 'XYZ' WHERE payment_id = "
         "(SELECT MIN(payment_id) FROM payments WHERE status = 'FAILED')"), "payments.currency.enum"),
        (("UPDATE payments SET payment_id = 'BAD_1' WHERE payment_id = "
         "(SELECT MIN(payment_id) FROM payments)"), "payments.payment_id.pattern"),
        (("UPDATE payments SET amount = -5.00 WHERE payment_id = "
         "(SELECT MIN(payment_id) FROM payments WHERE status = 'FAILED')"), "payments.amount.exclusiveMinimum"),
    ],
    ids=["null_merchant", "bad_currency", "bad_payment_id", "negative_amount"],
)
def test_single_bad_value_fails_one_check(fintech_data_dir, update, expected_failure):
    con = load_tables(CONTRACT, fintech_data_dir)
    con.execute(update)
    assert failed_ids(con) == [expected_failure]
