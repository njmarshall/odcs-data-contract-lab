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


def test_amounts_in_cents_is_not_caught():
    # A documented limit, not a bug. Switching from dollars to cents makes every
    # amount 100 times too big, but payments and settlements still agree with each
    # other, and the largest wrong amount (49,665.00) is under the maximum of
    # 1,000,000. This test pins that limit so a change that catches it is deliberate.
    [scenario] = [s for s in SCENARIOS if s.name == "amounts_in_cents"]
    outcome = run_scenario(scenario)

    assert outcome.checks_run == ALL_CHECKS  # every check really ran
    assert outcome.failures == set()
