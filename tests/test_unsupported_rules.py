"""A rule the harness cannot run must stop the gate, never disappear."""

import pytest

from contract_lab.checks import UnsupportedRuleError, build_checks, unsupported_rules
from contract_lab.gate import run_gate
from contract_lab.loader import ContractSchemaError, load_contract, validate_contract
from demos.breaking_changes.run_demo import CONTRACT_PATH, write_clean_data

PAYMENTS, AMOUNT, CREATED_AT = 0, 2, 5


def add(target, key, value):
    target.setdefault(key, []).append(value)


CHANGES = {
    "library_rule": (
        lambda c: add(c["schema"][PAYMENTS], "quality",
                      {"id": "rows", "type": "library", "metric": "rowCount", "mustBe": 999}),
        "payments: quality rule 'rows' has type library",
    ),
    "rule_without_type": (
        lambda c: add(c["schema"][PAYMENTS], "quality", {"metric": "rowCount", "mustBe": 999}),
        "payments: quality rule 'rowCount' has type library",
    ),
    "custom_rule": (
        lambda c: add(c["schema"][PAYMENTS], "quality",
                      {"id": "x", "type": "custom", "engine": "soda", "implementation": "a: b"}),
        "payments: quality rule 'x' has type custom",
    ),
    "rule_on_a_column": (
        lambda c: add(c["schema"][PAYMENTS]["properties"][AMOUNT], "quality",
                      {"id": "y", "type": "sql", "query": "SELECT 1", "mustBe": 0}),
        "payments.amount: quality rule 'y' on a column",
    ),
    "option_not_supported": (
        lambda c: c["schema"][PAYMENTS]["properties"][AMOUNT]["logicalTypeOptions"].update(
            multipleOf=0.05),
        "payments.amount: logicalTypeOptions.multipleOf",
    ),
    "date_limit": (
        lambda c: c["schema"][PAYMENTS]["properties"][CREATED_AT].update(
            logicalTypeOptions={"maximum": "2026-12-31T00:00:00Z"}),
        "payments.created_at: logicalTypeOptions.maximum",
    ),
    "relationship": (
        lambda c: c["schema"][PAYMENTS]["properties"][6].update(
            relationships=[{"type": "foreignKey", "to": "settlements.settlement_id"}]),
        "payments.settlement_id: relationships",
    ),
    "primary_key_alone": (
        lambda c: c["schema"][PAYMENTS]["properties"][0].pop("unique"),
        "payments.payment_id: primaryKey without unique and required",
    ),
}


def test_the_fintech_contract_has_none():
    assert unsupported_rules(load_contract(CONTRACT_PATH)) == []


@pytest.mark.parametrize("change, message", CHANGES.values(), ids=CHANGES)
def test_unsupported_rule_is_named(change, message):
    contract = load_contract(CONTRACT_PATH)
    change(contract)
    assert validate_contract(contract) == []  # valid ODCS, so only the harness can object
    with pytest.raises(UnsupportedRuleError) as exc:
        build_checks(contract)
    assert message in str(exc.value)


def changed_contract(tmp_path, old, new):
    text = CONTRACT_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "changed.odcs.yaml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    return path


def test_gate_fails_and_names_the_rule(tmp_path, capsys):
    write_clean_data(tmp_path)
    contract = changed_contract(tmp_path, "    quality:\n", (
        "    quality:\n      - id: rows\n        type: library\n"
        "        metric: rowCount\n        mustBe: 999\n"))
    assert run_gate(contract, tmp_path) == 1
    assert "quality rule 'rows' has type library" in capsys.readouterr().out


def test_gate_lists_text_rules_but_passes(tmp_path, capsys):
    write_clean_data(tmp_path)
    contract = changed_contract(tmp_path, "    quality:\n", (
        "    quality:\n      - id: owner_review\n        type: text\n"
        "        description: Finance reviews this table each month.\n"))
    assert run_gate(contract, tmp_path) == 0
    assert "Not checked, written for people: payments: owner_review" in capsys.readouterr().out


def test_repeated_yaml_key_is_refused(tmp_path):
    # Without this, the second quality block would silently replace the first.
    contract = changed_contract(tmp_path, "    quality:\n", "    quality: []\n    quality:\n")
    with pytest.raises(ContractSchemaError, match="repeated key 'quality'"):
        load_contract(contract)
