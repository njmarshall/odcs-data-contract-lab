"""Low and high boundary tests, worked out from the contract's own number limits."""

from decimal import Decimal

import duckdb
import pytest

from contract_lab.boundaries import boundary_cases
from contract_lab.checks import build_checks, run_checks
from contract_lab.duckdb_runner import load_tables
from contract_lab.loader import load_contract
from demos.breaking_changes.run_demo import CONTRACT_PATH

CONTRACT = load_contract(CONTRACT_PATH)
CASES = boundary_cases(CONTRACT)


def test_amount_has_a_low_and_a_high_limit():
    # The numbers belong to the business, so they are not repeated here. A limit that
    # disappears would take its boundary tests with it, so that must fail.
    kinds = {c.kind for c in CASES if (c.table, c.column) == ("payments", "amount")}
    assert kinds & {"minimum", "exclusiveMinimum"}
    assert kinds & {"maximum", "exclusiveMaximum"}


@pytest.mark.parametrize("new_maximum", [1000, 250000.5, 2000000])
def test_cases_follow_a_changed_maximum(new_maximum):
    contract = load_contract(CONTRACT_PATH)
    contract["schema"][0]["properties"][2]["logicalTypeOptions"]["maximum"] = new_maximum
    top = [c for c in boundary_cases(contract) if c.kind == "maximum"]
    limit, cent = Decimal(str(new_maximum)), Decimal("0.01")
    assert [(c.value, c.should_pass) for c in top] == [
        (limit - cent, True), (limit, True), (limit + cent, False)]


@pytest.mark.parametrize("case", CASES, ids=[f"{c.check_id}={c.value}" for c in CASES])
def test_boundary_on_real_rows(fintech_data_dir, case):
    con = load_tables(CONTRACT, fintech_data_dir)
    # A FAILED payment is in no settlement, so only the limit can react.
    con.execute(
        f"UPDATE {case.table} SET {case.column} = {case.value} WHERE payment_id = "
        "(SELECT MIN(payment_id) FROM payments WHERE status = 'FAILED')"
    )
    failed = [r.check.id for r in run_checks(con, build_checks(CONTRACT)) if not r.passed]
    assert failed == ([] if case.should_pass else [case.check_id])


@pytest.mark.parametrize("kind", ["minimum", "exclusiveMinimum", "maximum", "exclusiveMaximum"])
@pytest.mark.parametrize("physical", ["DECIMAL(10,3)", "INTEGER"])
def test_every_kind_of_limit(kind, physical):
    prop = {"name": "n", "logicalType": "number", "physicalType": physical,
            "logicalTypeOptions": {kind: 10}}
    contract = {"schema": [{"name": "t", "properties": [prop]}]}
    [check] = build_checks(contract)
    cases = boundary_cases(contract)
    assert cases[0].value == Decimal("9.999" if "DECIMAL" in physical else "9")
    for case in cases:
        con = duckdb.connect()
        con.execute(f"CREATE TABLE t AS SELECT CAST({case.value} AS {physical}) AS n")
        [result] = run_checks(con, [check])
        assert result.passed == case.should_pass, f"{kind} 10 with {case.value}"
