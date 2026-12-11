"""Failure messages name the rule, the place, the numbers and the bad rows."""

import pytest

from contract_lab.checks import build_checks, run_checks
from contract_lab.duckdb_runner import ContractDataError, load_tables
from contract_lab.loader import load_contract
from contract_lab.report import NO_SAMPLE_FOR_SQL, format_failure
from demos.breaking_changes.run_demo import CONTRACT_PATH, write_clean_data
from demos.breaking_changes.scenarios import (
    bad_currency,
    negative_amount_captured,
    rename_amount_column,
)


@pytest.fixture
def contract():
    return load_contract(CONTRACT_PATH)


def apply_scenario(scenario, data_dir, contract):
    write_clean_data(data_dir)
    scenario(data_dir, contract)


def failure_message(contract, data_dir, check_id):
    con = load_tables(contract, data_dir)
    [check] = [c for c in build_checks(contract) if c.id == check_id]
    [result] = run_checks(con, [check])
    assert not result.passed
    message = format_failure(result, con)
    con.close()
    return message


def test_bad_currency_message(contract, tmp_path):
    apply_scenario(bad_currency, tmp_path, contract)

    message = failure_message(contract, tmp_path, "payments.currency.enum")

    assert "payments" in message
    assert "currency" in message
    assert "currency must be one of USD, CAD, EUR, GBP" in message
    assert "sample rows" in message
    # XYZ is not in the SQL, so finding it means it came from the sample rows.
    [sample] = message.split("sample rows", 1)[1:]
    assert "XYZ" in sample


def test_custom_sql_rule_has_no_sample_rows(contract, tmp_path):
    apply_scenario(negative_amount_captured, tmp_path, contract)

    message = failure_message(contract, tmp_path, "amount_positive")

    assert "Amount is greater than zero" in message
    assert NO_SAMPLE_FOR_SQL in message


def test_dropped_currency_column_message(contract, tmp_path):
    write_clean_data(tmp_path)
    path = tmp_path / "payments.csv"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    lines[0] = lines[0].replace("currency,", "")
    path.write_text("".join(lines), encoding="utf-8")

    with pytest.raises(ContractDataError) as exc:
        load_tables(contract, tmp_path)

    assert "missing column 'currency'" in str(exc.value)


def test_renamed_amount_message(contract, tmp_path):
    apply_scenario(rename_amount_column, tmp_path, contract)

    with pytest.raises(ContractDataError) as exc:
        load_tables(contract, tmp_path)

    assert "looks like 'amount' was renamed to 'amt'" in str(exc.value)
