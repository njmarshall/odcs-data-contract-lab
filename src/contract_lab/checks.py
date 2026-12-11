"""Turn contract rules into SQL checks and run them in DuckDB."""

import operator as op
from dataclasses import dataclass
from typing import Any

import duckdb

from contract_lab.duckdb_runner import _quote_ident, _quote_str

# ODCS comparison operators. mustBeBetween takes [low, high], inclusive.
OPERATORS = {
    "mustBe": op.eq,
    "mustBeGreaterThan": op.gt,
    "mustBeLessThan": op.lt,
    "mustBeGreaterOrEqualTo": op.ge,
    "mustBeLessOrEqualTo": op.le,
    "mustBeBetween": lambda actual, bounds: bounds[0] <= actual <= bounds[1],
}


@dataclass(frozen=True)
class Check:
    id: str
    table: str
    column: str | None
    kind: str
    sql: str
    operator: str
    expected: Any


@dataclass(frozen=True)
class CheckResult:
    check: Check
    actual: Any
    passed: bool


def _property_checks(table: str, prop: dict) -> list[Check]:
    col = prop["name"]
    t, c = _quote_ident(table), _quote_ident(col)

    def zero(kind: str, sql: str) -> Check:
        return Check(f"{table}.{col}.{kind}", table, col, kind, sql, "mustBe", 0)

    checks = []
    if prop.get("required"):
        checks.append(zero("required", f"SELECT COUNT(*) FROM {t} WHERE {c} IS NULL"))
    if prop.get("unique"):
        checks.append(zero("unique", f"SELECT COUNT({c}) - COUNT(DISTINCT {c}) FROM {t}"))
    if prop.get("enum"):
        values = ", ".join(_quote_str(str(e["value"])) for e in prop["enum"])
        checks.append(zero(
            "enum",
            f"SELECT COUNT(*) FROM {t} WHERE {c} IS NOT NULL AND {c} NOT IN ({values})",
        ))
    pattern = prop.get("logicalTypeOptions", {}).get("pattern")
    if pattern:
        checks.append(zero(
            "pattern",
            f"SELECT COUNT(*) FROM {t} "
            f"WHERE {c} IS NOT NULL AND NOT regexp_full_match({c}, {_quote_str(pattern)})",
        ))
    return checks


def _quality_check(table: str, rule: dict) -> Check:
    found = [name for name in OPERATORS if name in rule]
    if len(found) != 1:
        raise ValueError(f"quality rule {rule.get('id')!r} needs exactly one operator, found {found}")
    name = found[0]
    return Check(rule["id"], table, None, "sql", rule["query"].strip(), name, rule[name])


def build_checks(contract: dict) -> list[Check]:
    """One Check per property rule and per SQL quality rule, in contract order."""
    checks = []
    for obj in contract["schema"]:
        table = obj["name"]
        for prop in obj.get("properties", []):
            checks.extend(_property_checks(table, prop))
        for rule in obj.get("quality", []):
            # Only type: sql for now. library, text and custom rules are skipped.
            if rule.get("type") == "sql":
                checks.append(_quality_check(table, rule))
    return checks


def run_checks(con: duckdb.DuckDBPyConnection, checks: list[Check]) -> list[CheckResult]:
    """Run each check's SQL and compare the single value it returns."""
    results = []
    for check in checks:
        actual = con.execute(check.sql).fetchone()[0]
        passed = OPERATORS[check.operator](actual, check.expected)
        results.append(CheckResult(check, actual, passed))
    return results
