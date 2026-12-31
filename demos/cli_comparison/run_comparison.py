"""Run the same contract and the same bad files through this gate and the Data Contract CLI.

The CLI is not a dependency of this project. Install it in its own environment:

    python -m venv .venv-cli
    .venv-cli/bin/pip install "datacontract-cli[duckdb]==1.3.1"
    python demos/cli_comparison/run_comparison.py --cli .venv-cli/bin/datacontract

Writes docs/cli-comparison.md.
"""

import argparse
import contextlib
import csv
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from contract_lab.gate import run_gate
from contract_lab.loader import load_contract
from demos.breaking_changes.run_demo import CONTRACT_PATH, write_clean_data
from demos.breaking_changes.scenarios import SCENARIOS

REPORT_PATH = ROOT / "docs" / "cli-comparison.md"

# The CLI reads a CSV `number` column as DOUBLE, so sums of money drift. These two casts
# are the only change in the "with casts" run.
CASTS = [
    ("SUM(amount) AS paid", "SUM(CAST(amount AS DECIMAL(18,6))) AS paid"),
    ("p.paid <> s.total_amount", "p.paid <> CAST(s.total_amount AS DECIMAL(18,6))"),
]


# (this gate passes, CLI passes as is, CLI passes with casts). The conclusions written in
# build_report depend on these, so the script stops if a result changes.
CAUGHT = (False, False, False)
EXPECTED = {
    "clean data": (True, False, True),
    **{s.name: CAUGHT for s in SCENARIOS},
    "missing_settlement_batch": (True, False, True),
    "offsetting_errors": (True, False, True),
    "empty_files": (False, True, True),
    "third_decimal_captured": (False, False, False),
    "third_decimal_failed": (False, False, True),
}


def empty_files(data_dir: Path, contract: dict) -> None:
    for path in data_dir.glob("*.csv"):
        header = path.read_text(encoding="utf-8").splitlines()[0]
        path.write_text(header + "\n", encoding="utf-8")


def add_third_decimal(data_dir: Path, status: str) -> None:
    """Add a third decimal to the first payment with this status."""
    path = data_dir / "payments.csv"
    with path.open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    next(row for row in rows if row["status"] == status)["amount"] += "4"
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def third_decimal_captured(data_dir: Path, contract: dict) -> None:
    add_third_decimal(data_dir, "CAPTURED")  # part of a settlement total


def third_decimal_failed(data_dir: Path, contract: dict) -> None:
    add_third_decimal(data_dir, "FAILED")  # part of no settlement total


CASES = [("clean data", None)]
CASES += [(s.name, s.apply) for s in SCENARIOS]
CASES += [
    ("empty_files", empty_files),
    ("third_decimal_captured", third_decimal_captured),
    ("third_decimal_failed", third_decimal_failed),
]


def run_cli(cli: str, folder: Path, contract_name: str) -> list[str]:
    """Names of the checks that did not pass. An empty list means the CLI passed."""
    report = folder / f"{contract_name}.json"
    done = subprocess.run(
        [cli, "test", contract_name, "--output", str(report), "--output-format", "json"],
        cwd=folder, capture_output=True, text=True, check=False,  # exits 1 on failed checks
    )
    if not report.is_file():
        sys.exit(f"The CLI wrote no report:\n{done.stdout}{done.stderr}")
    result = json.loads(report.read_text(encoding="utf-8"))
    failed = [c.get("key") or c["name"] for c in result["checks"] if c["result"] != "passed"]
    if (result["result"] == "passed") != (not failed):
        sys.exit(f"The CLI result and its checks disagree in {folder}")
    return failed


def run_case(cli: str, change) -> tuple[bool, list[str], list[str]]:
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        data_dir = folder / "data" / "fintech"
        write_clean_data(data_dir)
        text = CONTRACT_PATH.read_text(encoding="utf-8")
        edited = False
        if change:
            contract = load_contract(CONTRACT_PATH)
            untouched = load_contract(CONTRACT_PATH)
            change(data_dir, contract)
            edited = contract != untouched  # the scenario edits the contract, not the data
            if edited:
                text = yaml.safe_dump(contract, sort_keys=False)
        (folder / "as_is.yaml").write_text(text, encoding="utf-8")
        for old, new in CASTS:
            if old not in text and not edited:
                sys.exit(f"Cast target not found in the contract: {old}")
            text = text.replace(old, new)
        (folder / "with_casts.yaml").write_text(text, encoding="utf-8")

        with contextlib.redirect_stdout(io.StringIO()):
            gate_passed = run_gate(folder / "as_is.yaml", data_dir) == 0
        return gate_passed, run_cli(cli, folder, "as_is.yaml"), run_cli(cli, folder, "with_casts.yaml")


# The one check that fails when the settlement totals are compared as approximate numbers.
TOTALS = ["settlements__quality_sql_0"]


def set_physical_type(text: str, value: str | None) -> str:
    """Change or remove `physicalType` on every DECIMAL column in the contract."""
    contract = yaml.safe_load(text)
    columns = [
        column
        for table in contract["schema"]
        for column in table["properties"]
        if str(column.get("physicalType", "")).startswith("DECIMAL")
    ]
    if not columns:
        sys.exit("No DECIMAL column found in the contract.")
    for column in columns:
        if value is None:
            del column["physicalType"]
        else:
            column["physicalType"] = value
    return yaml.safe_dump(contract, sort_keys=False)


def cast_to_two_places(text: str) -> str:
    for old, new in CASTS:
        if old not in text:
            sys.exit(f"Cast target not found in the contract: {old}")
        text = text.replace(old, new.replace("DECIMAL(18,6)", "DECIMAL(18,2)"))
    return text


# (statement, data change, contract edit, failed checks the statement predicts)
STATEMENTS = [
    ("`physicalType: decimal` does not fix the clean data", None,
     lambda text: set_physical_type(text, "decimal"), TOTALS),
    ("Removing `physicalType` does not fix the clean data", None,
     lambda text: set_physical_type(text, None), TOTALS),
    ("Casts with 2 places pass the clean data", None, cast_to_two_places, []),
    ("Casts with 2 places hide a third decimal", third_decimal_captured, cast_to_two_places, []),
]


def check_statement(cli: str, change, edit) -> list[str]:
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        data_dir = folder / "data" / "fintech"
        write_clean_data(data_dir)
        if change:
            change(data_dir, load_contract(CONTRACT_PATH))
        text = edit(CONTRACT_PATH.read_text(encoding="utf-8"))
        (folder / "edited.yaml").write_text(text, encoding="utf-8")
        return run_cli(cli, folder, "edited.yaml")


def word(passed: bool) -> str:
    return "passes" if passed else "**fails**"


def build_report(rows, statements, version: str) -> str:
    lines = [
        "# This gate compared with the Data Contract CLI",
        "",
        f"Generated by `demos/cli_comparison/run_comparison.py` with Data Contract CLI {version}.",
        "Same contract, same synthetic files. One contract, local CSV files only.",
        "",
        '"With casts" means two money columns in one SQL query are cast to DECIMAL with 6 places.',
        "",
        "| Case | This gate | CLI as is | CLI with casts |",
        "|---|---|---|---|",
    ]
    for name, (gate, as_is, cast) in rows:
        lines.append(f"| `{name}` | {word(gate)} | {word(not as_is)} | {word(not cast)} |")
    lines += [
        "",
        "## What this shows",
        "",
        "- **The CLI rejects the clean data as is.** It reads a CSV `number` column as DOUBLE,",
        "  even though the contract says DECIMAL(12,2), so the settlement totals do not match.",
        "  A gate that fails on good data cannot be used. Ignore the \"as is\" column for bad",
        "  data too, because that false alarm is part of every result in it.",
        "- **Changing `physicalType` did not help.** Setting it to `decimal` or removing it gave",
        "  the same result. The [CLI docs](https://cli.datacontract.com/reference/local) say",
        "  `physicalType` is never checked against file sources. Other settings were not tried.",
        "- **The number of places in the cast matters.** With 2 places, a third decimal is",
        "  rounded away and the CLI passes it. With 6 places it is kept.",
        "- **With two casts, the CLI and this gate agree on every breaking change in the demo.**",
        "  The CLI needed no harness code to do it.",
        "- **They differ on two of the extra cases.** The CLI passes files with a header and no",
        "  rows. It also passes a third decimal on a failed payment, because no settlement total",
        "  includes that payment. This gate fails both. The CLI catches a third decimal on a",
        "  captured payment only because the settlement total no longer matches.",
        "- **The CLI is a general tool.** It connects to many kinds of data source. This gate",
        "  only reads local CSV files and was built for this one contract.",
        "",
        "## Other statements, checked by the script",
        "",
        "| Statement | CLI run | Statement holds |",
        "|---|---|---|",
    ]
    # Always "yes": main stops before writing the report if a statement does not hold.
    lines += [f"| {statement} | {word(not failed)} | yes |" for statement, failed in statements]
    lines += [
        "",
        "## Failed CLI checks, with casts",
        "",
    ]
    lines += [f"- `{name}`: {', '.join(f'`{c}`' for c in cast) or 'none'}" for name, (_, _, cast) in rows]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cli", default="datacontract", help="path to the datacontract program")
    args = parser.parse_args()
    cli = str(Path(args.cli).resolve()) if Path(args.cli).exists() else args.cli
    version = subprocess.run(
        [cli, "--version"], capture_output=True, text=True, check=True
    ).stdout.strip()

    rows = []
    for name, change in CASES:
        rows.append((name, run_case(cli, change)))
        gate, as_is, cast = rows[-1][1]
        print(f"{name:26} gate {word(gate):10} as is {word(not as_is):10} casts {word(not cast)}")

    changed = [n for n, (g, a, c) in rows if (g, not a, not c) != EXPECTED[n]]

    statements = []
    for statement, change, edit, expected in STATEMENTS:
        failed = check_statement(cli, change, edit)
        statements.append((statement, failed))
        print(f"{statement:55} CLI {word(not failed)}")
        if failed != expected:
            changed.append(statement)

    if changed:
        sys.exit(f"Results changed for {changed}. Review the conclusions before publishing.")

    REPORT_PATH.write_text(build_report(rows, statements, version), encoding="utf-8")
    print(f"\nWrote {REPORT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
