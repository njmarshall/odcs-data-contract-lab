"""Load the fintech CSVs into DuckDB with the contract's types."""

import shutil
from pathlib import Path

import pytest

from contract_lab.duckdb_runner import ContractDataError, load_tables
from contract_lab.loader import load_contract

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = load_contract(ROOT / "contracts" / "fintech" / "payments.odcs.yaml")


@pytest.fixture(scope="module")
def con(fintech_data_dir):
    con = load_tables(CONTRACT, fintech_data_dir)
    yield con
    con.close()


def scalar(con, sql):
    return con.execute(sql).fetchone()[0]


def test_row_counts(con):
    assert scalar(con, "SELECT COUNT(*) FROM payments") == 300
    assert scalar(con, "SELECT COUNT(*) FROM settlements") == 40


def test_amount_is_decimal(con):
    assert scalar(con, "SELECT typeof(amount) FROM payments LIMIT 1") == "DECIMAL(12,2)"


def test_failed_payments_have_no_settlement(con):
    sql = "SELECT COUNT(*) FROM payments WHERE status = 'FAILED' AND settlement_id IS NOT NULL"
    assert scalar(con, "SELECT COUNT(*) FROM payments WHERE status = 'FAILED'") > 0
    assert scalar(con, sql) == 0


def copy_with_header(src_dir, dst_dir, new_header):
    """Copy both CSVs, replacing the first line of payments.csv."""
    for name in ("payments.csv", "settlements.csv"):
        shutil.copy(src_dir / name, dst_dir / name)
    lines = (dst_dir / "payments.csv").read_text().splitlines(keepends=True)
    lines[0] = new_header + "\n"
    (dst_dir / "payments.csv").write_text("".join(lines))


def test_renamed_column_raises(fintech_data_dir, tmp_path):
    header = (fintech_data_dir / "payments.csv").read_text().splitlines()[0]
    copy_with_header(fintech_data_dir, tmp_path, header.replace("amount", "amt"))

    with pytest.raises(ContractDataError) as exc:
        load_tables(CONTRACT, tmp_path)

    assert "'amount'" in str(exc.value)
    assert "'amt'" in str(exc.value)


def test_dropped_column_raises(fintech_data_dir, tmp_path):
    header = (fintech_data_dir / "payments.csv").read_text().splitlines()[0]
    copy_with_header(fintech_data_dir, tmp_path, header.replace("currency,", ""))

    with pytest.raises(ContractDataError, match="currency"):
        load_tables(CONTRACT, tmp_path)
