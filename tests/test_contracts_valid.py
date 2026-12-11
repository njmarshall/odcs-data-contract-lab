"""Every contract in contracts/ must pass the ODCS v3.2.0 JSON Schema."""

from pathlib import Path

import pytest

from contract_lab.loader import (
    ContractSchemaError,
    load_and_validate,
    load_contract,
    validate_contract,
)

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = sorted((ROOT / "contracts").glob("**/*.odcs.yaml"))
FINTECH = ROOT / "contracts" / "fintech" / "payments.odcs.yaml"


@pytest.mark.parametrize("path", CONTRACTS, ids=[p.name for p in CONTRACTS])
def test_contract_is_valid(path):
    assert validate_contract(load_contract(path)) == []


def test_misspelled_key_fails():
    contract = load_contract(FINTECH)
    prop = contract["schema"][0]["properties"][2]
    prop["logicalTyp"] = prop.pop("logicalType")

    errors = validate_contract(contract)

    assert errors
    assert any("logicalTyp" in e or "$.schema[0].properties[2]" in e for e in errors)


def test_invalid_logical_type_fails():
    contract = load_contract(FINTECH)
    contract["schema"][0]["properties"][2]["logicalType"] = "money"

    errors = validate_contract(contract)

    assert any("'money' is not one of" in e for e in errors)


def test_load_and_validate_raises(tmp_path):
    bad = tmp_path / "bad.odcs.yaml"
    bad.write_text(FINTECH.read_text().replace("logicalType: number", "logicalType: money", 1))

    with pytest.raises(ContractSchemaError, match="money"):
        load_and_validate(bad)
