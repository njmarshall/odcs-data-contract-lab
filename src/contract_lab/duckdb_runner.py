"""Load contract data into DuckDB using the types declared in the contract."""

import csv
from pathlib import Path

import duckdb


class ContractDataError(Exception):
    """Raised when a data file does not match its contract."""


def check_header(contract_object: dict, csv_path) -> None:
    """Check the CSV header names the contract's columns, in the same order.

    DuckDB applies typed columns by position, so a renamed column would load silently.
    Names are compared first, then order, and every problem found goes in one message.
    """
    csv_path = Path(csv_path)
    if not csv_path.is_file():
        raise ContractDataError(f"{csv_path.name} is missing: no file at {csv_path}")
    with csv_path.open(newline="", encoding="utf-8") as f:
        found = next(csv.reader(f), [])
    expected = [p["name"] for p in contract_object["properties"]]

    missing = [name for name in expected if name not in found]
    unexpected = [name for name in found if name not in expected]
    duplicates = sorted({name for name in found if found.count(name) > 1})

    # One missing and one unexpected in the same place is almost certainly a rename.
    renamed = (
        len(missing) == 1
        and len(unexpected) == 1
        and expected.index(missing[0]) == found.index(unexpected[0])
    )

    problems = [f"missing column '{name}'" for name in missing]
    for name in unexpected:
        hint = f" (looks like '{missing[0]}' was renamed to '{name}')" if renamed else ""
        problems.append(f"unexpected column '{name}'{hint}")
    problems += [f"duplicate column '{name}'" for name in duplicates]

    # Order is judged on the columns both sides share, so a rename alone is not
    # also reported as an ordering problem.
    shared_expected = [name for name in expected if name in found]
    shared_found = list(dict.fromkeys(name for name in found if name in expected))
    if shared_expected != shared_found:
        problems.append(f"columns out of order: expected {expected}, found {found}")

    if problems:
        raise ContractDataError(
            f"{csv_path.name} header does not match the contract:\n"
            + "\n".join(f"  - {p}" for p in problems)
        )


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _quote_str(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def row_count(con: duckdb.DuckDBPyConnection, table: str) -> int:
    return con.execute(f"SELECT COUNT(*) FROM {_quote_ident(table)}").fetchone()[0]


def load_tables(contract: dict, data_dir) -> duckdb.DuckDBPyConnection:
    """Create one in-memory table per schema object, typed from the contract.

    Raises ContractDataError when a file is missing, has the wrong header, has a value
    that does not fit the contract's type, or has no rows. An empty file must fail here:
    every rule counts bad rows, so with zero rows every rule would pass.
    """
    con = duckdb.connect()
    for obj in contract["schema"]:
        path = Path(data_dir) / f"{obj['name']}.csv"
        check_header(obj, path)
        columns = ", ".join(
            f"{_quote_str(p['name'])}: {_quote_str(p['physicalType'])}"
            for p in obj["properties"]
        )
        table = _quote_ident(obj["name"])
        try:
            con.execute(
                f"CREATE TABLE {table} AS "
                f"SELECT * FROM read_csv({_quote_str(str(path))}, header=true, columns={{{columns}}})"
            )
        except duckdb.Error as e:
            # The first paragraph says what is wrong; the rest is CSV reader settings.
            reason = str(e).split("\n\n")[0]
            raise ContractDataError(
                f"{path.name} does not load with the contract's types:\n{reason}"
            ) from e
        if row_count(con, obj["name"]) == 0:
            raise ContractDataError(f"{path.name} has a header but no rows")
    return con
