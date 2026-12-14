"""Doctor must keep billed and amortized amounts and distinct currencies separate."""

import pytest

from cloudleak.doctor import run_doctor
from cloudleak.engine import Workspace
from tests.test_export_shapes import AZ, write


@pytest.fixture(scope="module")
def quality(tmp_path_factory):
    root = tmp_path_factory.mktemp("quality")
    for name, amount, tagged in (("actual", "70", "30"), ("amortized", "40", "60")):
        write(root / f"{name}.csv", [
            dict(AZ, CostInBillingCurrency=amount),
            dict(AZ, CostInBillingCurrency=tagged, ResourceId="disk", Tags='{"team":"ops"}'),
            dict(AZ, CostInBillingCurrency=f"-{amount}"),
            dict(AZ, ChargeType="Other", CostInBillingCurrency=amount),
            dict(AZ, ChargeType="Other", CostInBillingCurrency="5", BillingCurrency="EUR"),
        ])
    with Workspace([root]) as ws:
        return run_doctor(ws).results


def test_resource_coverage_by_basis(quality):
    assert {r.scope: r.metrics["share"] for r in quality if r.check_id == "CL-DQ-001"} == {
        "azure USD (billed)": "30.0%", "azure USD (amortized)": "60.0%",
    }


def test_tag_coverage_by_basis(quality):
    assert {r.scope: (r.status, r.metrics["untagged_cost"]) for r in quality if r.check_id == "CL-DQ-002"} == {
        "azure USD (billed)": ("WARN", "70.00"), "azure USD (amortized)": ("PASS", "40.00"),
    }


def test_negative_usage_by_basis(quality):
    corrections = {r.scope: r.message for r in quality if r.check_id == "CL-DQ-008"}
    assert len(corrections) == 2
    assert "-70.00 USD" in corrections["azure USD (billed)"]
    assert "-40.00 USD" in corrections["azure USD (amortized)"]


def test_unknown_charges_by_currency_and_basis(quality):
    unknown = {r.scope: r.message for r in quality if r.check_id == "CL-DQ-009"}
    assert len(unknown) == 4
    assert "70.00 USD" in unknown["azure USD (billed)"]
    assert "40.00 USD" in unknown["azure USD (amortized)"]
    assert "5.00 EUR" in unknown["azure EUR (billed)"]
    assert "5.00 EUR" in unknown["azure EUR (amortized)"]
