"""Breaking change scenarios: the bad files a real producer might send.

Each scenario changes a folder of clean fintech CSVs on disk. One scenario
(contract_typo) changes the contract instead, so every scenario function takes
both the data folder and the loaded contract.

The expected failures use check ids from contract_lab.checks, plus two names for
errors raised before any check runs:
    HEADER_CHECK  - the CSV header does not match the contract (ContractDataError)
    ODCS_SCHEMA   - the contract itself is not valid ODCS (schema validation)
"""

import csv
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

HEADER_CHECK = "header check"
ODCS_SCHEMA = "ODCS schema validation"


# --- Helpers for editing CSV files in place -------------------------------------

def read_rows(path: Path) -> tuple[list[str], list[dict]]:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames), list(reader)


def write_rows(path: Path, columns: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def first_with_status(rows: list[dict], status: str) -> dict:
    return next(row for row in rows if row["status"] == status)


# --- Scenarios ------------------------------------------------------------------

def rename_amount_column(data_dir: Path, contract: dict) -> None:
    """The producer renames the column amount to amt."""
    path = data_dir / "payments.csv"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    lines[0] = lines[0].replace("amount", "amt")
    path.write_text("".join(lines), encoding="utf-8")


def negative_amount_captured(data_dir: Path, contract: dict) -> None:
    """One captured payment arrives with a negative amount."""
    path = data_dir / "payments.csv"
    columns, rows = read_rows(path)
    first_with_status(rows, "CAPTURED")["amount"] = "-25.00"
    write_rows(path, columns, rows)


def duplicate_payment_id(data_dir: Path, contract: dict) -> None:
    """A retry sends the same failed payment twice."""
    path = data_dir / "payments.csv"
    columns, rows = read_rows(path)
    rows.append(dict(first_with_status(rows, "FAILED")))
    write_rows(path, columns, rows)


def bad_currency(data_dir: Path, contract: dict) -> None:
    """One payment has a currency code that is not in the contract's list."""
    path = data_dir / "payments.csv"
    columns, rows = read_rows(path)
    rows[0]["currency"] = "XYZ"
    write_rows(path, columns, rows)


def one_cent_drift(data_dir: Path, contract: dict) -> None:
    """A rounding bug adds one cent to one captured payment."""
    path = data_dir / "payments.csv"
    columns, rows = read_rows(path)
    row = first_with_status(rows, "CAPTURED")
    row["amount"] = str(Decimal(row["amount"]) + Decimal("0.01"))
    write_rows(path, columns, rows)


def contract_typo(data_dir: Path, contract: dict) -> None:
    """Not a data change: someone misspells logicalType in the contract."""
    amount = contract["schema"][0]["properties"][2]
    amount["logicalTyp"] = amount.pop("logicalType")


def amounts_in_cents(data_dir: Path, contract: dict) -> None:
    """The producer switches from dollars to cents, in both tables."""
    for name, column in [("payments.csv", "amount"), ("settlements.csv", "total_amount")]:
        path = data_dir / name
        columns, rows = read_rows(path)
        for row in rows:
            row[column] = str(Decimal(row[column]) * 100)
        write_rows(path, columns, rows)


def currency_mismatch(data_dir: Path, contract: dict) -> None:
    """One captured payment changes to another valid currency. Its settlement does not."""
    path = data_dir / "payments.csv"
    columns, rows = read_rows(path)
    row = first_with_status(rows, "CAPTURED")
    row["currency"] = "EUR" if row["currency"] != "EUR" else "GBP"
    write_rows(path, columns, rows)


def missing_settlement_batch(data_dir: Path, contract: dict) -> None:
    """A whole batch never arrives: the settlement row and its payments are both gone."""
    payments_path, settlements_path = data_dir / "payments.csv", data_dir / "settlements.csv"
    columns, settlements = read_rows(settlements_path)
    lost = settlements[0]["settlement_id"]
    write_rows(settlements_path, columns, settlements[1:])
    columns, payments = read_rows(payments_path)
    write_rows(payments_path, columns, [r for r in payments if r["settlement_id"] != lost])


def offsetting_errors(data_dir: Path, contract: dict) -> None:
    """One payment is 1.00 too high and another in the same batch is 1.00 too low."""
    path = data_dir / "payments.csv"
    columns, rows = read_rows(path)
    batches: dict[str, list[dict]] = {}
    for row in rows:
        if row["status"] == "CAPTURED" and Decimal(row["amount"]) > 1:
            batches.setdefault(row["settlement_id"], []).append(row)
    first, second = next(b for b in batches.values() if len(b) > 1)[:2]
    first["amount"] = str(Decimal(first["amount"]) + 1)
    second["amount"] = str(Decimal(second["amount"]) - 1)
    write_rows(path, columns, rows)


# --- What each scenario should trigger ------------------------------------------

@dataclass(frozen=True)
class Scenario:
    name: str
    what_changed: str
    apply: Callable[[Path, dict], None]
    expected: frozenset[str]
    # A failure that is a knock-on effect of the cause, not a second problem.
    side_effect: str | None = None


SCENARIOS = [
    Scenario(
        "rename_amount_column",
        "payments header `amount` renamed to `amt`",
        rename_amount_column,
        frozenset({HEADER_CHECK}),
    ),
    Scenario(
        "negative_amount_captured",
        "one CAPTURED payment set to -25.00",
        negative_amount_captured,
        frozenset({"payments.amount.exclusiveMinimum", "settlement_totals_reconcile"}),
        side_effect="settlement_totals_reconcile",
    ),
    Scenario(
        "duplicate_payment_id",
        "one FAILED payment row sent twice",
        duplicate_payment_id,
        frozenset({"payments.payment_id.unique", "no_duplicate_payment_ids"}),
    ),
    Scenario(
        "bad_currency",
        "one payment currency set to `XYZ`",
        bad_currency,
        frozenset({"payments.currency.enum", "payment_currency_matches_settlement"}),
        side_effect="payment_currency_matches_settlement",
    ),
    Scenario(
        "one_cent_drift",
        "one CAPTURED payment amount + 0.01",
        one_cent_drift,
        frozenset({"settlement_totals_reconcile"}),
    ),
    Scenario(
        "contract_typo",
        "contract key `logicalType` misspelled `logicalTyp`",
        contract_typo,
        frozenset({ODCS_SCHEMA}),
    ),
    Scenario(
        "amounts_in_cents",
        "every payment amount and settlement total x100 (dollars to cents)",
        amounts_in_cents,
        # Still consistent between the tables, but most amounts pass the maximum.
        frozenset({"payments.amount.maximum"}),
    ),
    Scenario(
        "currency_mismatch",
        "one CAPTURED payment currency changed to another valid code; its settlement keeps the old one",
        currency_mismatch,
        frozenset({"payment_currency_matches_settlement"}),
    ),
    Scenario(
        "missing_settlement_batch",
        "one settlement and all its payments never arrive",
        missing_settlement_batch,
        frozenset(),  # What is left agrees with itself. No rule knows what should be there.
    ),
    Scenario(
        "offsetting_errors",
        "one payment +1.00, another in the same settlement -1.00",
        offsetting_errors,
        frozenset(),  # The batch total is unchanged.
    ),
]
