"""Show every change between two versions of a contract, and ask for a new version number.

Usage:
    python -m contract_lab.contract_diff OLD.yaml NEW.yaml

Exit code 0: nothing changed, or the version changed too.
Exit code 1: the contract changed but its version did not, or a contract is invalid.

The boundary tests follow the contract, so they also follow a wrong number. This check
makes the change visible, so a person can decide whether it is right.
"""

import sys

from contract_lab.loader import ContractSchemaError, load_and_validate


def flatten(value, path="") -> dict[str, object]:
    """One entry per value. List items are named by name, id or value, not by position."""
    if isinstance(value, dict):
        items = value.items()
    elif isinstance(value, list):
        items = [(_label(item, i), item) for i, item in enumerate(value)]
    else:
        return {path: value}
    flat = {}
    for key, item in items:
        flat.update(flatten(item, f"{path}.{key}" if path else str(key)))
    return flat


def _label(item, position: int):
    if isinstance(item, dict):
        for key in ("name", "id", "value"):
            if key in item:
                return item[key]
    return position


def changes(old: dict, new: dict) -> list[str]:
    before, after = flatten(old), flatten(new)
    lines = []
    for path in dict.fromkeys([*before, *after]):
        if path == "version":
            continue
        if path not in after:
            lines.append(f"removed  {path}: {before[path]}")
        elif path not in before:
            lines.append(f"added    {path}: {after[path]}")
        elif before[path] != after[path]:
            lines.append(f"changed  {path}: {before[path]} -> {after[path]}")
    return lines


def compare(old_path, new_path) -> int:
    try:
        old, new = load_and_validate(old_path), load_and_validate(new_path)
    except ContractSchemaError as e:
        print(e)
        return 1
    found = changes(old, new)
    if not found:
        print("The contract did not change.")
        return 0
    print(f"{len(found)} contract change(s), version {old['version']} -> {new['version']}:")
    print("\n".join(f"  {line}" for line in found))
    if old["version"] == new["version"]:
        print("\nFAILED: the contract changed, so give it a new version number.")
        return 1
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python -m contract_lab.contract_diff OLD.yaml NEW.yaml")
    sys.exit(compare(sys.argv[1], sys.argv[2]))
