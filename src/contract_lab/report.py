"""Readable failure messages for contract checks."""

import duckdb

from contract_lab.checks import SAMPLE_LIMIT, CheckResult

NO_SAMPLE_FOR_SQL = "sample rows: not available for custom SQL rules"


def _indent(text: str, prefix: str = "    ") -> str:
    return "\n".join(prefix + line for line in text.splitlines())


def _sample_rows(con: duckdb.DuckDBPyConnection, sample_sql: str) -> list[str]:
    """Run the sample query and lay its rows out as a small aligned table."""
    cursor = con.execute(sample_sql)
    header = [d[0] for d in cursor.description]
    rows = [["NULL" if v is None else str(v) for v in row] for row in cursor.fetchall()]
    if not rows:
        return ["sample rows: none returned"]
    widths = [max(len(cell) for cell in col) for col in zip(header, *rows)]

    def line(cells: list[str]) -> str:
        return "  ".join(cell.ljust(w) for cell, w in zip(cells, widths)).rstrip()

    return [f"sample rows ({len(rows)} shown, at most {SAMPLE_LIMIT}):", _indent(line(header), "  ")] + [
        _indent(line(r), "  ") for r in rows
    ]


def format_failure(result: CheckResult, con: duckdb.DuckDBPyConnection) -> str:
    """A block of text that says which rule broke, where, by how much, and on which rows."""
    check = result.check
    lines = [
        f"FAILED {check.id}: {check.name or check.id}",
        f"  table:    {check.table}",
        f"  column:   {check.column or 'n/a (custom SQL rule)'}",
        f"  expected: {check.operator} {check.expected!r}",
        f"  actual:   {result.actual!r}",
        "  sql:",
        _indent(check.sql),
    ]
    if check.sample_sql:
        lines += ["  " + line for line in _sample_rows(con, check.sample_sql)]
    else:
        lines.append("  " + NO_SAMPLE_FOR_SQL)
    return "\n".join(lines)
