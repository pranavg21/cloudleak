"""A partial sum must not stand in for a complete quantity in variance evidence."""

import json

import pytest

from cloudleak.cli import main
from tests.test_export_shapes import write
from tests.test_report_decisions import charge


@pytest.mark.parametrize("gap", [False, True])
def test_partial_quantity_is_unknown_in_line_changes(tmp_path, capsys, gap):
    path = write(tmp_path / "usage.csv", [
        charge(ConsumedQuantity="2"), charge(ConsumedQuantity="", BilledCost="4"),
        charge("2026-10", BillingAccountId="other" if gap else "acct", ConsumedQuantity="3", BilledCost="20"),
    ])
    assert main(["variance", str(path), "--format", "json"]) == 0
    result, = json.loads(capsys.readouterr().out)["variance"]
    changes = result["top_line_changes"]
    base = next(row for row in changes if row["base_cost"] == "14.00")
    assert base["driver"] == ("coverage" if gap else "unquantified")
    assert base["base_quantity"] is None
    current = next(row for row in changes if row["current_cost"] == "20.00")
    assert current["current_quantity"] == "3.00"
