"""Turn contract rules into SQL checks and run them in DuckDB."""

import operator as op
from dataclasses import dataclass
from decimal import Decimal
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
    "mustNotBe": op.ne,
    "mustNotBeBetween": lambda actual, bounds: not bounds[0] <= actual <= bounds[1],
}

# Number limits from logicalTypeOptions: how a bad row compares, and the words for it.
NUMBER_LIMITS = {
    "minimum": ("<", "at least"),
    "exclusiveMinimum": ("<=", "greater than"),
    "maximum": (">", "at most"),
    "exclusiveMaximum": (">=", "less than"),
}

SUPPORTED_OPTIONS = {
    "string": {"pattern"},
    "number": set(NUMBER_LIMITS),
    "integer": set(NUMBER_LIMITS),
}


class UnsupportedRuleError(Exception):
    """Raised when the contract has a rule that this harness cannot run."""


@dataclass(frozen=True)
class Check:
    id: str
    table: str
    column: str | None
    kind: str
    sql: str
    operator: str
    expected: Any
    # A readable rule name: the quality rule's name, or a short phrase for generated checks.
    name: str = ""
    # Returns a few offending rows. Only generated property checks have one.
    sample_sql: str | None = None


@dataclass(frozen=True)
class CheckResult:
    check: Check
    actual: Any
    passed: bool


SAMPLE_LIMIT = 5


def _property_checks(table: str, prop: dict) -> list[Check]:
    col = prop["name"]
    t, c = _quote_ident(table), _quote_ident(col)

    def zero(kind: str, name: str, sql: str, bad_rows: str) -> Check:
        """A check that counts bad rows; bad_rows is the WHERE clause that finds them."""
        sample = f"SELECT * FROM {t} WHERE {bad_rows} LIMIT {SAMPLE_LIMIT}"
        return Check(f"{table}.{col}.{kind}", table, col, kind, sql, "mustBe", 0, name, sample)

    checks = []
    if prop.get("required"):
        where = f"{c} IS NULL"
        checks.append(zero(
            "required", f"{col} must not be empty",
            f"SELECT COUNT(*) FROM {t} WHERE {where}", where,
        ))
    if prop.get("unique"):
        checks.append(zero(
            "unique", f"{col} must be unique",
            f"SELECT COUNT({c}) - COUNT(DISTINCT {c}) FROM {t}",
            f"{c} IN (SELECT {c} FROM {t} GROUP BY {c} HAVING COUNT(*) > 1) ORDER BY {c}",
        ))
    if prop.get("enum"):
        allowed = [str(e["value"]) for e in prop["enum"]]
        values = ", ".join(_quote_str(v) for v in allowed)
        where = f"{c} IS NOT NULL AND {c} NOT IN ({values})"
        checks.append(zero(
            "enum", f"{col} must be one of {', '.join(allowed)}",
            f"SELECT COUNT(*) FROM {t} WHERE {where}", where,
        ))
    pattern = prop.get("logicalTypeOptions", {}).get("pattern")
    if pattern:
        where = f"{c} IS NOT NULL AND NOT regexp_full_match({c}, {_quote_str(pattern)})"
        checks.append(zero(
            "pattern", f"{col} must match {pattern}",
            f"SELECT COUNT(*) FROM {t} WHERE {where}", where,
        ))
    for option, (bad, words) in NUMBER_LIMITS.items():
        if option in prop.get("logicalTypeOptions", {}):
            limit = f"{Decimal(str(prop['logicalTypeOptions'][option])):f}"
            where = f"{c} {bad} {limit}"
            checks.append(zero(
                option, f"{col} must be {words} {limit}",
                f"SELECT COUNT(*) FROM {t} WHERE {where}", where,
            ))
    return checks


def _quality_check(table: str, rule: dict) -> Check:
    found = [name for name in OPERATORS if name in rule]
    if len(found) != 1:
        raise ValueError(f"quality rule {rule.get('id')!r} needs exactly one operator, found {found}")
    name = found[0]
    return Check(
        id=rule["id"],
        table=table,
        column=None,
        kind="sql",
        sql=rule["query"].strip(),
        operator=name,
        expected=rule[name],
        name=rule.get("name") or rule["id"],
    )


def _rule_name(rule: dict) -> str:
    return rule.get("id") or rule.get("name") or rule.get("metric") or "no id"


def unsupported_rules(contract: dict) -> list[str]:
    """Every rule in the contract that this harness cannot run, one line each."""
    found = ["slaProperties"] if contract.get("slaProperties") else []
    for obj in contract["schema"]:
        table = obj["name"]
        for rule in obj.get("quality", []):
            kind = rule.get("type", "library")  # library is the ODCS default
            if kind not in ("sql", "text"):
                found.append(f"{table}: quality rule '{_rule_name(rule)}' has type {kind}")
        if obj.get("relationships"):
            found.append(f"{table}: relationships")
        for prop in obj.get("properties", []):
            where = f"{table}.{prop['name']}"
            for rule in prop.get("quality", []):
                if rule.get("type") != "text":
                    found.append(f"{where}: quality rule '{_rule_name(rule)}' on a column")
            supported = SUPPORTED_OPTIONS.get(prop.get("logicalType"), set())
            for option in prop.get("logicalTypeOptions", {}):
                if option not in supported:
                    found.append(f"{where}: logicalTypeOptions.{option}")
            if prop.get("relationships"):
                found.append(f"{where}: relationships")
            if prop.get("primaryKey") and not (prop.get("unique") and prop.get("required")):
                found.append(f"{where}: primaryKey without unique and required")
    return found


def text_rules(contract: dict) -> list[str]:
    """Rules written for people. No tool can run them, so the gate only lists them."""
    found = []
    for obj in contract["schema"]:
        for holder in [obj, *obj.get("properties", [])]:
            where = obj["name"] if holder is obj else f"{obj['name']}.{holder['name']}"
            found += [
                f"{where}: {_rule_name(rule)}"
                for rule in holder.get("quality", [])
                if rule.get("type") == "text"
            ]
    return found


def build_checks(contract: dict) -> list[Check]:
    """One Check per property rule and per SQL quality rule, in contract order.

    Raises UnsupportedRuleError for any rule it cannot turn into a check, because a
    rule that is skipped without a message looks the same as a rule that passed.
    """
    unsupported = unsupported_rules(contract)
    if unsupported:
        raise UnsupportedRuleError(
            "The contract has rules that this harness cannot run:\n"
            + "\n".join(f"  - {line}" for line in unsupported)
        )
    checks = []
    for obj in contract["schema"]:
        table = obj["name"]
        for prop in obj.get("properties", []):
            checks.extend(_property_checks(table, prop))
        for rule in obj.get("quality", []):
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
