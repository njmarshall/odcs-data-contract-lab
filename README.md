# odcs-data-contract-lab

[![Contract gate](https://github.com/njmarshall/odcs-data-contract-lab/actions/workflows/contract-gate.yml/badge.svg)](https://github.com/njmarshall/odcs-data-contract-lab/actions/workflows/contract-gate.yml)

An experiment with [ODCS](https://bitol-io.github.io/open-data-contract-standard/latest/)
(Open Data Contract Standard) v3.2.0 data contracts, using synthetic healthcare and
fintech data. A pytest harness loads each table into DuckDB and runs every
contract rule as SQL. A GitHub Actions gate fails the build when data breaks a contract.

**Status: work in progress.** This is a portfolio experiment with made up data.
It is not production code and has not been used by any company.

## What is here so far

| Path | What it is |
|---|---|
| `schemas/odcs-json-schema-v3.2.0.json` | Official ODCS JSON Schema, pinned from the Bitol v3.2.0 release |
| `contracts/fintech/payments.odcs.yaml` | Contract for payments and settlements, with five SQL quality rules |
| `generators/fintech.py` | Synthetic data generator with a fixed seed |
| `src/contract_lab/` | The harness: loads and validates contracts, loads CSVs into DuckDB with the contract's types, and runs every rule as SQL |
| `tests/` | pytest suite: contract validation, loading, one named test per contract check, and one test per breaking change scenario |
| `demos/breaking_changes/` | Breaking change scenarios and the script that runs them |
| `docs/breaking-change-demo.md` | Breaking change demo report: what the contract caught and what it missed |
| `docs/findings.md` | What the contracts caught and missed, written as we build |

Coming next: the healthcare contract, the CI gate, and clearer failure messages.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python generators/fintech.py
pytest -v
python demos/breaking_changes/run_demo.py
```

## License

Apache 2.0. The ODCS JSON Schema in `schemas/` is from the Bitol project, also Apache 2.0.
