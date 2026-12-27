"""Each rule that links a payment to its settlement fails on the mistake it names."""

import shutil

import pytest

from contract_lab.checks import build_checks, run_checks
from contract_lab.duckdb_runner import load_tables
from contract_lab.loader import load_contract
from demos.breaking_changes.run_demo import CONTRACT_PATH
from demos.breaking_changes.scenarios import read_rows, write_rows

CONTRACT = load_contract(CONTRACT_PATH)
DATA_DIR = CONTRACT_PATH.parents[2] / "data" / "fintech"


@pytest.mark.parametrize(
    "status, column, value, rule",
    [
        ("FAILED", "settlement_id", None, "failed_has_no_settlement"),
        ("CAPTURED", "merchant_id", "MER_9999", "payment_merchant_matches_settlement"),
        ("CAPTURED", "created_at", "2030-01-01 00:00:00", "settled_not_before_payment"),
    ],
)
def test_rule_catches_the_mistake(tmp_path, status, column, value, rule):
    folder = tmp_path / "delivery"
    shutil.copytree(DATA_DIR, folder)
    path = folder / "payments.csv"
    columns, rows = read_rows(path)
    row = next(r for r in rows if r["status"] == status)
    if value is None:  # a real settlement with the same merchant and currency
        _, settlements = read_rows(folder / "settlements.csv")
        value = next(
            s["settlement_id"] for s in settlements
            if (s["merchant_id"], s["currency"]) == (row["merchant_id"], row["currency"])
            and s["settled_date"] >= row["created_at"][:10]
        )
    row[column] = value
    write_rows(path, columns, rows)

    con = load_tables(CONTRACT, folder)
    failed = [r.check.id for r in run_checks(con, build_checks(CONTRACT)) if not r.passed]
    assert failed == [rule]
