import pytest

from generators.fintech import (
    PAYMENT_COLUMNS,
    SETTLEMENT_COLUMNS,
    generate,
    write_csv,
)


@pytest.fixture(scope="session")
def fintech_data_dir(tmp_path_factory):
    """Fresh fintech CSVs in a temp folder (never in data/)."""
    out = tmp_path_factory.mktemp("fintech")
    payments, settlements = generate()
    write_csv(out / "payments.csv", PAYMENT_COLUMNS, payments)
    write_csv(out / "settlements.csv", SETTLEMENT_COLUMNS, settlements)
    return out
