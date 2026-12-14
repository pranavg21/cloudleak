"""Signature totals must use a complete, comparable set of measurements."""

import pytest

from cloudleak import audit_path
from tests.test_export_shapes import GCP, write


@pytest.mark.parametrize("amount,unit,expected", [
    ("1073741824", "bytes", (None, None)),
    ("", "GiB", (None, None)),
    ("2", "", (None, None)),
    ("2", "GiB", ("3.00", "GiB")),
])
def test_signature_usage_total_requires_complete_matching_units(tmp_path, amount, unit, expected):
    row = dict(GCP, usage_amount="1", usage_unit="GiB", **{"sku.description": "Cloud NAT Data Processing"})
    path = write(tmp_path / "gcp.csv", [row, dict(row, usage_amount=amount, usage_unit=unit)])
    finding, = audit_path([path])["findings"]
    assert finding["rule_id"] == "CL-SIG-002"
    assert finding["exact_evidence"]["matched_rows"] == 2
    assert finding["financials"]["observed_cost"] == "18.00"
    details = finding["details"]
    assert (details["usage_quantity"], details["usage_unit"]) == expected
