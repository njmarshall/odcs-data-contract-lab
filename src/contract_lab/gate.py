"""The contract gate: check delivered data files against their contract.

Usage:
    python -m contract_lab.gate                      # the folder named in the contract
    python -m contract_lab.gate --data-dir FOLDER    # any other folder

Exit code 0 means the files keep the contract. Exit code 1 means they do not.
"""

import argparse
import sys
from pathlib import Path

from contract_lab.checks import (
    UnsupportedRuleError,
    build_checks,
    run_checks,
    text_rules,
)
from contract_lab.duckdb_runner import ContractDataError, load_tables, row_count
from contract_lab.loader import ContractSchemaError, load_and_validate
from contract_lab.report import format_failure

DEFAULT_CONTRACT = "contracts/fintech/payments.odcs.yaml"


def delivery_dir(contract: dict) -> Path:
    """The folder of the contract's local server, for example ./data/fintech."""
    for server in contract.get("servers", []):
        if server.get("type") == "local":
            return Path(server["path"]).parent
    raise ContractDataError("the contract has no local server, so pass --data-dir")


def run_gate(contract_path, data_dir=None) -> int:
    """Check one delivery, print the result, and return the exit code."""
    try:
        contract = load_and_validate(contract_path)
        checks = build_checks(contract)
        data_dir = Path(data_dir) if data_dir else delivery_dir(contract)
        con = load_tables(contract, data_dir)
    except (ContractSchemaError, UnsupportedRuleError, ContractDataError) as e:
        print(f"GATE FAILED\n\n{e}")
        return 1
    except FileNotFoundError as e:
        print(f"GATE FAILED\n\nfile not found: {e.filename}")
        return 1

    with con:
        try:
            results = run_checks(con, checks)
        except UnsupportedRuleError as e:
            print(f"GATE FAILED\n\n{e}")
            return 1
        failures = [format_failure(r, con) for r in results if not r.passed]
        counts = ", ".join(
            f"{obj['name']} {row_count(con, obj['name'])} rows" for obj in contract["schema"]
        )

    print(f"Checked {data_dir}: {counts}, {len(results)} checks")
    for rule in text_rules(contract):
        print(f"Not checked, written for people: {rule}")
    if failures:
        print(f"\nGATE FAILED: {len(failures)} of {len(results)} checks\n")
        print("\n\n".join(failures))
        return 1
    print("GATE PASSED")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Check delivered files against a contract.")
    parser.add_argument("--contract", default=DEFAULT_CONTRACT)
    parser.add_argument("--data-dir", help="default: the local server path in the contract")
    args = parser.parse_args()
    sys.exit(run_gate(args.contract, args.data_dir))


if __name__ == "__main__":
    main()
