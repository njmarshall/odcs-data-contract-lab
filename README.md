# odcs-data-contract-lab

[![Contract gate](https://github.com/njmarshall/odcs-data-contract-lab/actions/workflows/contract-gate.yml/badge.svg)](https://github.com/njmarshall/odcs-data-contract-lab/actions/workflows/contract-gate.yml)

An experiment with [ODCS](https://bitol-io.github.io/open-data-contract-standard/latest/)
(Open Data Contract Standard) v3.2.0 data contracts, using synthetic data. Only the
fintech contract is built so far; healthcare is the next step. A Python harness loads each table into DuckDB and runs the
contract's supported rules as SQL. A GitHub Actions gate fails the build when the data files
in `data/fintech/` break the contract.

**Status: work in progress.** This is a portfolio experiment with made up data.
It is not production code and has not been used by any company.

## What is here so far

| Path | What it is |
|---|---|
| `schemas/odcs-json-schema-v3.2.0.json` | Official ODCS JSON Schema, pinned from the Bitol v3.2.0 release |
| `contracts/fintech/payments.odcs.yaml` | Contract for payments and settlements, with five SQL quality rules |
| `generators/fintech.py` | Synthetic data generator with a fixed seed |
| `data/fintech/` | The delivered files the gate checks: synthetic payments and settlements |
| `src/contract_lab/` | The harness: loads and validates contracts, loads CSVs into DuckDB with the contract's types, and runs the supported rules as SQL. `gate.py` runs it on the delivered files |
| `tests/` | pytest suite: contract validation, loading, one named test per contract check, and one test per breaking change scenario |
| `demos/breaking_changes/` | Breaking change scenarios and the script that runs them |
| `docs/breaking-change-demo.md` | Breaking change demo report: what the contract caught and what it missed |
| `docs/findings.md` | What the contracts caught and missed, written as we build |

## The contract gate

Every push runs `python -m contract_lab.gate` in GitHub Actions
(`.github/workflows/contract-gate.yml`). It reads the files in `data/fintech/`. The build
fails if a file is missing, is empty, has the wrong columns, has a value that cannot be
converted to the contract's type, or breaks a supported rule. The pytest suite then tests
the harness itself, using its own fresh data.

The two runs below are from before the gate read delivered files. At that time the tests
checked freshly generated data, so the red run comes from a change in the generator.

- [Green run on `main`](https://github.com/njmarshall/odcs-data-contract-lab/actions/runs/49200803657):
  the data matches the contract and the gate passes.
- [Red run on `demo/broken-producer`](https://github.com/njmarshall/odcs-data-contract-lab/actions/runs/49200906484):
  the producer renames `amount` to `amt` and the gate fails. This red run is on purpose,
  to show the gate catching a breaking change. That branch will not be merged.

## Honest limits

- The data is synthetic. Nothing here has run against real production data.
- Only the fintech contract is built so far.
- Contracts check structure and consistency, not truth. The demo shows a change that
  every rule misses: see [docs/breaking-change-demo.md](docs/breaking-change-demo.md).
- An amount with more than two decimals is rounded when it loads, so the gate does not catch it yet.
- Failures from custom SQL quality rules show the rule's result but no sample rows.
- The comparison with the Data Contract CLI is not done yet.

## Coming next

- The healthcare contract.
- A comparison with the Data Contract CLI.
- Report every contract rule the harness skips.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python -m contract_lab.gate      # check the files in data/fintech
pytest -v                        # test the harness
python demos/breaking_changes/run_demo.py
```

## License

Apache 2.0. The ODCS JSON Schema in `schemas/` is from the Bitol project, also Apache 2.0.
