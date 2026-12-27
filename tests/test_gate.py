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
    assert "payments 300 rows, settlements 40 rows, 30 checks" in capsys.readouterr().out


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
        ("238.08", "238.084", "amount: 238.084 would become 238.08"),
        ("238.08", "238.0800000001", "amount: 238.0800000001 would become 238.08"),
        ("2026-11-02 19:46:29", "2026-11-02", "created_at: 2026-11-02 would become"),
        (",SET_10006", "", "line 2: 6 fields, expected 7"),
        (",SET_10006", ",SET_10006,extra", "line 2: 8 fields, expected 7"),
        ("238.08", "9999999999.99", "payments.amount.maximum"),
    ],
    ids=["renamed_column", "bad_currency", "text_in_amount", "third_decimal",
         "tenth_decimal", "date_without_time", "field_missing", "field_extra", "over_maximum"],
)
def test_bad_payments_file_fails(delivery, capsys, old, new, message):
    edit(delivery / "payments.csv", old, new)
    assert run_gate(CONTRACT_PATH, delivery) == 1
    assert message in capsys.readouterr().out


def test_empty_files_fail(delivery, capsys):
    # With zero rows in both files, every check would pass.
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


def test_file_that_is_not_utf8_fails(delivery, capsys):
    path = delivery / "payments.csv"
    path.write_bytes(path.read_bytes().replace(b"MER_1001", b"MER_\xe9001", 1))
    assert run_gate(CONTRACT_PATH, delivery) == 1
    assert "payments.csv is not a UTF-8 text file" in capsys.readouterr().out


def test_excel_utf8_marker_is_accepted(delivery):
    path = delivery / "payments.csv"
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    assert run_gate(CONTRACT_PATH, delivery) == 0


def test_wrong_contract_path_fails(delivery, capsys):
    assert run_gate("no_such_contract.yaml", delivery) == 1
    assert "file not found: no_such_contract.yaml" in capsys.readouterr().out
