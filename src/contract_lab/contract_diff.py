"""Show every change between two versions of a contract, and ask for a new version number.

Usage:
    python -m contract_lab.contract_diff OLD.yaml NEW.yaml

Exit code 0: nothing changed, or the version changed too.
Exit code 1: the contract changed but its version did not, or a contract is invalid.

The boundary tests follow the contract, so they also follow a wrong number. This check
makes the change visible, so a person can decide whether it is right.
"""

import sys
from collections import Counter

from contract_lab.loader import ContractSchemaError, load_and_validate

ORDER = ".(order)"


def flatten(value, path="") -> dict[str, object]:
    """One entry per value. List items are named by name, id or value, not by position.

    Each list also gets an entry with the order of its names, because order can matter:
    the gate checks the columns of a file in the contract's order.
    """
    flat = {}
    if isinstance(value, dict):
        items = value.items()
    elif isinstance(value, list):
        items = list(zip(_labels(value), value))
        flat[f"{path}{ORDER}"] = [label for label, _ in items]
    else:
        return {path: value}
    for key, item in items:
        flat.update(flatten(item, f"{path}.{key}" if path else str(key)))
    return flat


def _labels(items: list) -> list:
    """A label for each item. A repeated name gets #2, #3, so no item hides another."""
    labels, seen = [], Counter()
    for position, item in enumerate(items):
        label = position
        if isinstance(item, dict):
            label = next((item[k] for k in ("name", "id", "value") if k in item), position)
        seen[label] += 1
        labels.append(label if seen[label] == 1 else f"{label}#{seen[label]}")
    return labels


def changes(old: dict, new: dict) -> list[str]:
    before, after = flatten(old), flatten(new)
    lines = []
    for path in dict.fromkeys([*before, *after]):
        if path == "version":
            continue
        if path.endswith(ORDER):
            # Added and removed items are listed below. Here only a new order counts.
            old_order, new_order = before.get(path, []), after.get(path, [])
            kept = [x for x in old_order if x in new_order]
            moved = [x for x in new_order if x in old_order]
            if kept != moved:
                lines.append(f"reordered {path.removesuffix(ORDER)}: {kept} -> {moved}")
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
