"""Each breaking change scenario triggers exactly the failures we expect."""

import pytest

from contract_lab.checks import build_checks
from contract_lab.loader import load_contract
from demos.breaking_changes.run_demo import CONTRACT_PATH, run_scenario
from demos.breaking_changes.scenarios import SCENARIOS

ALL_CHECKS = len(build_checks(load_contract(CONTRACT_PATH)))


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s.name for s in SCENARIOS])
def test_scenario_fails_expected_checks(scenario):
    outcome = run_scenario(scenario)
    assert outcome.failures == scenario.expected, "\n".join(outcome.messages)


def test_only_the_maximum_catches_amounts_in_cents():
    # Payments and settlements still agree with each other, so only the limit reacts.
    # It sees 294 of the 300 payments. The other 6 are 10.00 or less, so x100 they are
    # still allowed. The limit knows nothing about cents, only that a number is too big.
    [scenario] = [s for s in SCENARIOS if s.name == "amounts_in_cents"]
    outcome = run_scenario(scenario)

    assert outcome.checks_run == ALL_CHECKS  # every check really ran
    assert outcome.failures == {"payments.amount.maximum"}
    assert "actual:   294" in "\n".join(outcome.messages)
