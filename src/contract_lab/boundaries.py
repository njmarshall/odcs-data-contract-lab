"""Boundary values for every number limit in a contract.

The contract already says where each limit is, so the values to try can be worked out
from it: one step below the limit, the limit itself, and one step above. A new limit in
the contract gets its boundary tests with no new test code.
"""

import re
from dataclasses import dataclass
from decimal import Decimal

from contract_lab.checks import NUMBER_LIMITS


@dataclass(frozen=True)
class BoundaryCase:
    table: str
    column: str
    kind: str
    value: Decimal
    should_pass: bool

    @property
    def check_id(self) -> str:
        return f"{self.table}.{self.column}.{self.kind}"


def smallest_step(physical_type: str) -> Decimal:
    """The smallest difference a type can hold: 0.01 for DECIMAL(12,2), 1 for INTEGER."""
    scale = re.fullmatch(r"(?:DECIMAL|NUMERIC)\(\d+,\s*(\d+)\)", physical_type.upper())
    return Decimal(1).scaleb(-int(scale.group(1))) if scale else Decimal(1)


def boundary_cases(contract: dict) -> list[BoundaryCase]:
    # Which of (below, at, above) the limit allows.
    allowed = {
        "minimum": (False, True, True),
        "exclusiveMinimum": (False, False, True),
        "maximum": (True, True, False),
        "exclusiveMaximum": (True, False, False),
    }
    cases = []
    for obj in contract["schema"]:
        for prop in obj["properties"]:
            step = smallest_step(prop["physicalType"])
            for kind in NUMBER_LIMITS:
                if kind in prop.get("logicalTypeOptions", {}):
                    limit = Decimal(str(prop["logicalTypeOptions"][kind]))
                    values = (limit - step, limit, limit + step)
                    cases += [
                        BoundaryCase(obj["name"], prop["name"], kind, value, ok)
                        for value, ok in zip(values, allowed[kind])
                    ]
    return cases
