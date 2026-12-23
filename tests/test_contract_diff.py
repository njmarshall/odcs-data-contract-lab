"""Every contract change is shown, and needs a new version number."""

import pytest

from contract_lab.contract_diff import compare
from demos.breaking_changes.run_demo import CONTRACT_PATH


def edited(tmp_path, *edits):
    text = CONTRACT_PATH.read_text(encoding="utf-8")
    for old, new in edits:
        assert old in text
        text = text.replace(old, new, 1)
    path = tmp_path / "new.odcs.yaml"
    path.write_text(text, encoding="utf-8")
    return path


NEW_VERSION = ("version: 1.", "version: 9.")


def test_same_contract_passes(capsys):
    assert compare(CONTRACT_PATH, CONTRACT_PATH) == 0
    assert "did not change" in capsys.readouterr().out


@pytest.mark.parametrize(
    "edit, line",
    [
        (("maximum: ", "maximum: 9"),
         "changed  schema.payments.properties.amount.logicalTypeOptions.maximum: "),
        (("          - value: USD\n", ""), "removed  schema.payments.properties.currency.enum.USD"),
        (("Unique id of the payment.", "Id."), "changed  schema.payments.properties.payment_id.descr"),
    ],
    ids=["maximum", "currency_removed", "description"],
)
def test_change_needs_a_new_version(tmp_path, capsys, edit, line):
    assert compare(CONTRACT_PATH, edited(tmp_path, edit)) == 1
    out = capsys.readouterr().out
    assert line in out and "give it a new version number" in out

    assert compare(CONTRACT_PATH, edited(tmp_path, edit, NEW_VERSION)) == 0
    assert line in capsys.readouterr().out
