"""Generate synthetic payments and settlements data.

All values are made up. The random seed is fixed, so every run gives the same files.

Usage:
    python generators/fintech.py            # writes data/fintech/*.csv
    python generators/fintech.py --out DIR
"""

from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

SEED = 20261210
NUM_MERCHANTS = 8
NUM_DAYS = 5
PAYMENTS_PER_DAY = 60
FAILED_RATE = 0.08
CURRENCIES = ["USD", "CAD", "EUR", "GBP"]
START_DAY = date(2026, 11, 2)

PAYMENT_COLUMNS = [
    "payment_id", "merchant_id", "amt", "currency",
    "status", "created_at", "settlement_id",
]
SETTLEMENT_COLUMNS = [
    "settlement_id", "merchant_id", "currency",
    "total_amount", "payment_count", "settled_date",
]


def generate(seed: int = SEED) -> tuple[list[dict], list[dict]]:
    """Return (payments, settlements) as lists of row dicts."""
    rng = random.Random(seed)

    # Each merchant settles in one currency, like a real account would.
    merchants = {
        f"MER_{1000 + i}": rng.choice(CURRENCIES) for i in range(NUM_MERCHANTS)
    }

    payments: list[dict] = []
    # (merchant_id, currency, day) -> list of captured payments
    batches: dict[tuple[str, str, date], list[dict]] = defaultdict(list)

    payment_no = 100000
    for day_offset in range(NUM_DAYS):
        day = START_DAY + timedelta(days=day_offset)
        for _ in range(PAYMENTS_PER_DAY):
            payment_no += 1
            merchant_id = rng.choice(list(merchants))
            currency = merchants[merchant_id]
            # Work in cents so the money math is exact.
            cents = rng.randint(100, 50000)
            created = datetime.combine(day, datetime.min.time()) + timedelta(
                seconds=rng.randint(0, 86399)
            )
            status = "FAILED" if rng.random() < FAILED_RATE else "CAPTURED"
            row = {
                "payment_id": f"PAY_{payment_no}",
                "merchant_id": merchant_id,
                "amount": Decimal(cents) / 100,
                "currency": currency,
                "status": status,
                "created_at": created.isoformat(sep=" "),
                "settlement_id": None,
            }
            payments.append(row)
            if status == "CAPTURED":
                batches[(merchant_id, currency, day)].append(row)

    settlements: list[dict] = []
    for set_no, ((merchant_id, currency, day), rows) in enumerate(
        sorted(batches.items()), start=10001
    ):
        settlement_id = f"SET_{set_no}"
        for row in rows:
            row["settlement_id"] = settlement_id
        settlements.append({
            "settlement_id": settlement_id,
            "merchant_id": merchant_id,
            "currency": currency,
            "total_amount": sum((r["amount"] for r in rows), Decimal("0")),
            # Paid out the next day.
            "settled_date": (day + timedelta(days=1)).isoformat(),
            "payment_count": len(rows),
        })

    return payments, settlements


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in rows:
            # None becomes an empty cell, which DuckDB reads as NULL.
            # Producer bug: the "amount" column ships under the header "amt".
            row = {("amt" if k == "amount" else k): v for k, v in row.items()}
            writer.writerow({c: ("" if row[c] is None else row[c]) for c in columns})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="data/fintech", help="output folder")
    args = parser.parse_args()

    payments, settlements = generate()
    out = Path(args.out)
    write_csv(out / "payments.csv", PAYMENT_COLUMNS, payments)
    write_csv(out / "settlements.csv", SETTLEMENT_COLUMNS, settlements)
    print(f"Wrote {len(payments)} payments and {len(settlements)} settlements to {out}/")


if __name__ == "__main__":
    main()
