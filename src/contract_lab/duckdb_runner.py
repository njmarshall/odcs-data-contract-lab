"""Load contract data into DuckDB using the types declared in the contract."""

import csv
import re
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
    found, bad_rows = _read_shape(csv_path)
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
    if bad_rows:
        raise ContractDataError(
            f"{csv_path.name} has rows with the wrong number of fields:\n"
            + _first_few([f"line {n}: {got} fields, expected {len(found)}" for n, got in bad_rows])
        )


def _read_shape(csv_path: Path) -> tuple[list[str], list[tuple[int, int]]]:
    """The header, and (line number, field count) for each row that does not fit it."""
    try:
        # utf-8-sig also accepts the marker that Excel puts at the start of a CSV.
        with csv_path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            header = next(reader, [])
            bad_rows = [(reader.line_num, len(r)) for r in reader if r and len(r) != len(header)]
    except UnicodeDecodeError as e:
        raise ContractDataError(f"{csv_path.name} is not a UTF-8 text file: {e}") from e
    return header, bad_rows


def _first_few(lines: list[str], limit: int = 5) -> str:
    more = [f"and {len(lines) - limit} more"] if len(lines) > limit else []
    return "\n".join(f"  - {line}" for line in lines[:limit] + more)


def _text_form(physical_type: str) -> str | None:
    """How a value must be written so that loading it changes nothing.

    Returns a regular expression, "" when any text is kept as it is, or None when the
    harness does not know the type.
    """
    kind = physical_type.upper().replace(" ", "")
    if re.fullmatch(r"(VARCHAR|TEXT|STRING)(\(\d+\))?", kind):
        return ""
    if re.fullmatch(r"TINYINT|SMALLINT|INTEGER|INT|BIGINT", kind):
        return r"[+-]?\d+"
    decimal = re.fullmatch(r"(?:DECIMAL|NUMERIC)\(\d+(?:,(\d+))?\)", kind)
    if decimal:
        # Up to `scale` decimals. More are allowed only if they are zeros.
        scale = int(decimal.group(1) or 0)
        return rf"[+-]?(\d+(\.\d{{0,{scale}}}0*)?|\.\d{{1,{scale or 1}}}0*)"
    if kind == "DATE":
        return r"\d{4}-\d{2}-\d{2}"
    if kind == "TIMESTAMP":
        # No time zone offset: DuckDB would move the time to UTC. At most microseconds.
        return r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2}(\.\d{1,6}0*)?)?Z?"
    return None


def check_nothing_changed(con: duckdb.DuckDBPyConnection, obj: dict, csv_path: Path) -> None:
    """Fail when loading changed a value: 238.084 becomes 238.08 in a DECIMAL(12,2).

    DuckDB rounds and cuts without a message, so the text in the file is checked
    against the way each type must be written.
    """
    text = f"read_csv({_quote_str(str(csv_path))}, header=true, all_varchar=true)"
    problems = []
    for prop in obj["properties"]:
        col, kind = _quote_ident(prop["name"]), prop["physicalType"]
        form = _text_form(kind)
        if form is None:
            raise ContractDataError(
                f"{csv_path.name}: cannot check that {prop['name']} loads unchanged, "
                f"because the harness does not know the type {kind}"
            )
        if not form:
            continue
        rows = con.execute(
            f"SELECT {col}, CAST(TRY_CAST({col} AS {kind}) AS VARCHAR) FROM {text} "
            f"WHERE NOT regexp_full_match({col}, {_quote_str(form)})"
        ).fetchall()
        problems += [f"{prop['name']}: {was} would become {now}" for was, now in rows]
    if problems:
        raise ContractDataError(
            f"{csv_path.name} has values that may change when they load:\n" + _first_few(problems)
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
        check_nothing_changed(con, obj, path)
    return con
