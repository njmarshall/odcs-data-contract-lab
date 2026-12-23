"""The gate reads the files it is given, and fails on every kind of bad delivery."""

import pytest

from contract_lab.gate import delivery_dir, run_gate
from contract_lab.loader import load_contract
from demos.breaking_changes.run_demo import CONTRACT_PATH, ROOT, write_clean_data


@pytest.fixture
def delivery(tmp_path):
    write_clean_data(tmp_path)
    return tmp_path


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text  # a change that does nothing would prove nothing
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def keep_header_only(path):
    path.write_text(path.read_text(encoding="utf-8").splitlines()[0] + "\n", encoding="utf-8")


def test_clean_delivery_passes(delivery, capsys):
    assert run_gate(CONTRACT_PATH, delivery) == 0
    assert "payments 300 rows, settlements 40 rows, 25 checks" in capsys.readouterr().out


def test_default_folder_is_the_committed_delivery():
    folder = ROOT / delivery_dir(load_contract(CONTRACT_PATH))
    assert folder == ROOT / "data" / "fintech"
    assert (folder / "payments.csv").is_file()
    assert (folder / "settlements.csv").is_file()


@pytest.mark.parametrize(
    "old, new, message",
    [
        ("amount", "amt", "looks like 'amount' was renamed to 'amt'"),
        ("GBP", "XYZ", "payments.currency.enum"),
        ("238.08", "abc", "payments.csv does not load with the contract's types"),
    ],
    ids=["renamed_column", "bad_currency", "text_in_amount"],
)
def test_bad_payments_file_fails(delivery, capsys, old, new, message):
    edit(delivery / "payments.csv", old, new)
    assert run_gate(CONTRACT_PATH, delivery) == 1
    assert message in capsys.readouterr().out


def test_empty_files_fail(delivery, capsys):
    # With zero rows in both files, all 25 checks would pass.
    keep_header_only(delivery / "payments.csv")
    keep_header_only(delivery / "settlements.csv")
    assert run_gate(CONTRACT_PATH, delivery) == 1
    assert "payments.csv has a header but no rows" in capsys.readouterr().out


def test_missing_file_fails(delivery, capsys):
    (delivery / "settlements.csv").unlink()
    assert run_gate(CONTRACT_PATH, delivery) == 1
    assert "settlements.csv is missing" in capsys.readouterr().out


def test_invalid_contract_fails(delivery, tmp_path, capsys):
    bad = tmp_path / "bad.odcs.yaml"
    bad.write_text(CONTRACT_PATH.read_text().replace("logicalType: number", "logicalType: money", 1))
    assert run_gate(bad, delivery) == 1
    assert "money" in capsys.readouterr().out
