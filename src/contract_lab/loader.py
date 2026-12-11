"""Load ODCS contracts and validate them against the pinned v3.2.0 JSON Schema."""

import json
from functools import lru_cache
from pathlib import Path

import yaml
from jsonschema import Draft201909Validator

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "odcs-json-schema-v3.2.0.json"


class ContractSchemaError(Exception):
    """Raised when a contract does not match the ODCS schema."""

    def __init__(self, path, errors):
        self.errors = errors
        super().__init__(f"{path} has {len(errors)} schema error(s):\n" + "\n".join(errors))


def load_contract(path) -> dict:
    """Read one ODCS YAML file."""
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=1)
def load_odcs_schema() -> dict:
    """Read the pinned ODCS JSON Schema (cached after the first call)."""
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _validator() -> Draft201909Validator:
    return Draft201909Validator(load_odcs_schema())


def validate_contract(contract: dict) -> list[str]:
    """Return readable schema errors as "<json path>: <message>"; empty if valid."""
    errors = sorted(_validator().iter_errors(contract), key=lambda e: list(e.absolute_path))
    # dict.fromkeys drops duplicates: the schema can report one problem via two branches.
    return list(dict.fromkeys(f"{e.json_path}: {e.message}" for e in errors))


def load_and_validate(path) -> dict:
    """Load a contract and raise ContractSchemaError if it is invalid."""
    contract = load_contract(path)
    errors = validate_contract(contract)
    if errors:
        raise ContractSchemaError(path, errors)
    return contract
