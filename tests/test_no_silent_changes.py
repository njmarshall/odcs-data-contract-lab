"""A value that loading would change fails the gate, and a broken rule gives a clear message."""

import csv
import shutil

import pytest
import yaml

from contract_lab.gate import run_gate
from contract_lab.loader import load_and_validate
from demos.breaking_changes.run_demo import CONTRACT_PATH

DATA_DIR = CONTRACT_PATH.parents[2] / "data" / "fintech"


def delivery(tmp_path, table, column, value):
    """A copy of the delivered files with one value in the first row replaced."""
    folder = tmp_path / "delivery"
    shutil.copytree(DATA_DIR, folder)
    path = folder / f"{table}.csv"
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    rows[1][rows[0].index(column)] = value
    with path.open("w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(rows)
    return folder


@pytest.mark.parametrize(
    "table, column, value",
    [
        ("payments", "amount", "238.084"),
        ("settlements", "payment_count", "4.4"),
        ("settlements", "settled_date", "2026-11-03 13:00:00"),
        ("payments", "created_at", "2026-11-02"),
        ("payments", "created_at", "2026-11-02T19:46:29+05:00"),
        ("payments", "created_at", "2026-11-02 19:46:29.123456789"),
    ],
)
def test_value_that_would_change_fails(tmp_path, capsys, table, column, value):
    assert run_gate(CONTRACT_PATH, delivery(tmp_path, table, column, value)) == 1
    assert f"{column}" in capsys.readouterr().out


@pytest.mark.parametrize(
    "column, value",
    [("amount", "238.080"), ("created_at", "2026-11-02T19:46:29Z")],
)
def test_same_value_written_another_way_passes(tmp_path, column, value):
    assert run_gate(CONTRACT_PATH, delivery(tmp_path, "payments", column, value)) == 0


@pytest.mark.parametrize(
    "edit, message",
    [
        (lambda c: c["schema"][0]["quality"][0].update(query="SELEC nope"), "could not run"),
        (lambda c: c["schema"][0]["quality"][0].update(query="SELECT 1 WHERE 1 = 0"), "could not run"),
        (lambda c: c["schema"][0]["quality"][0].pop("query"), "schema error"),
        (lambda c: c["schema"][0]["quality"][0].pop("mustBe"), "schema error"),
        (lambda c: c.pop("schema"), "no schema section"),
    ],
    ids=["bad_sql", "no_result", "no_query", "no_operator", "no_schema"],
)
def test_broken_rule_fails_with_a_message(tmp_path, capsys, edit, message):
    contract = load_and_validate(CONTRACT_PATH)
    edit(contract)
    path = tmp_path / "broken.odcs.yaml"
    path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")
    assert run_gate(path, DATA_DIR) == 1
    out = capsys.readouterr().out
    assert "GATE FAILED" in out and message in out


def test_sql_rule_without_an_id_still_runs(tmp_path, capsys):
    contract = load_and_validate(CONTRACT_PATH)
    del contract["schema"][0]["quality"][0]["id"]
    path = tmp_path / "noid.odcs.yaml"
    path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")
    assert run_gate(path, DATA_DIR) == 0
    assert "26 checks" in capsys.readouterr().out


def test_rule_that_returns_null_fails(tmp_path, capsys):
    contract = load_and_validate(CONTRACT_PATH)
    rule = contract["schema"][0]["quality"][0]
    del rule["mustBe"]
    rule.update(query="SELECT NULL", mustNotBe=0)
    path = tmp_path / "null.odcs.yaml"
    path.write_text(yaml.safe_dump(contract, sort_keys=False), encoding="utf-8")
    assert run_gate(path, DATA_DIR) == 1
    assert "actual:   None" in capsys.readouterr().out
