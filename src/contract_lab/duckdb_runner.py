"""Load contract data into DuckDB using the types declared in the contract."""

import csv
from pathlib import Path

import duckdb


class ContractDataError(Exception):
    """Raised when a data file does not match its contract."""


def check_header(contract_object: dict, csv_path) -> None:
    """Check the CSV header names the contract's columns, in the same order.

    DuckDB applies typed columns by position, so a renamed column would load silently.
    """
    csv_path = Path(csv_path)
    with csv_path.open(newline="", encoding="utf-8") as f:
        found = next(csv.reader(f), [])
    expected = [p["name"] for p in contract_object["properties"]]

    for pos in range(max(len(expected), len(found))):
        want = expected[pos] if pos < len(expected) else None
        got = found[pos] if pos < len(found) else None
        if want == got:
            continue
        if got is None:
            problem = f"missing column '{want}' at position {pos + 1}"
        elif want is None:
            problem = f"unexpected extra column '{got}' at position {pos + 1}"
        else:
            problem = f"expected column '{want}' at position {pos + 1}, found '{got}'"
        raise ContractDataError(f"{csv_path.name}: {problem}")


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _quote_str(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def load_tables(contract: dict, data_dir) -> duckdb.DuckDBPyConnection:
    """Create one in-memory table per schema object, typed from the contract."""
    con = duckdb.connect()
    for obj in contract["schema"]:
        path = Path(data_dir) / f"{obj['name']}.csv"
        check_header(obj, path)
        columns = ", ".join(
            f"{_quote_str(p['name'])}: {_quote_str(p['physicalType'])}"
            for p in obj["properties"]
        )
        con.execute(
            f"CREATE TABLE {_quote_ident(obj['name'])} AS "
            f"SELECT * FROM read_csv({_quote_str(str(path))}, header=true, columns={{{columns}}})"
        )
    return con
