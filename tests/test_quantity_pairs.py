"""Regression tests for pricing and consumed quantity selection."""

import json

import pytest

from cloudleak.cli import main
from cloudleak.engine import Workspace
from tests.test_export_shapes import GCP, write
from tests.test_report_decisions import charge


@pytest.mark.parametrize("provider", ["focus", "gcp"])
def test_variance_prefers_a_complete_quantity_unit_pair(tmp_path, capsys, provider):
    if provider == "focus":
        rows = [
            charge(ConsumedQuantity="1024", ConsumedUnit="", PricingQuantity="1", PricingUnit="GiB"),
            charge("2026-10", ConsumedQuantity="", ConsumedUnit="", PricingQuantity="2", PricingUnit="GiB",
                   BilledCost="20"),
        ]
    else:
        rows = [
            dict(GCP, usage_start_time="2025-02-01", cost="10", credits="[]", usage_amount="1024",
                 usage_unit="bytes", usage_amount_in_pricing_units="1", usage_pricing_unit=""),
            dict(GCP, usage_start_time="2025-03-01", cost="20", credits="[]", usage_amount="2048",
                 usage_unit="bytes", usage_amount_in_pricing_units="", usage_pricing_unit="",
                 **{"invoice.month": "202503"}),
        ]
    source = write(tmp_path / "data.csv", rows)
    assert main(["variance", str(source), "--format", "json"]) == 0
    bridge, = json.loads(capsys.readouterr().out)["variance"]
    effects = {row["driver"]: row["amount"] for row in bridge["bridge"]}
    assert (effects["volume"], effects["rate"]) == ("10.00", "0.00")


@pytest.mark.parametrize("provider", ["focus", "gcp"])
def test_usage_unit_always_belongs_to_selected_quantity(tmp_path, provider):
    if provider == "focus":
        row = charge(ConsumedQuantity="", ConsumedUnit="seconds", PricingQuantity="1", PricingUnit="hours")
        rows = [row, dict(row, PricingUnit="")]
    else:
        row = dict(GCP, usage_amount_in_pricing_units="", usage_pricing_unit="seconds",
                   usage_amount="1", usage_unit="hours")
        rows = [row, dict(row, usage_unit="")]
    source = write(tmp_path / "data.csv", rows)
    with Workspace([source]) as ws:
        pairs = ws.con.execute("SELECT usage_quantity, usage_unit FROM valid ORDER BY source_row").fetchall()
    assert pairs == [(1, "hours"), (1, None)]
