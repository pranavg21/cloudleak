"""Stable SKU IDs distinguish charges even when labels coincide or change."""

import json

import pytest

from cloudleak import audit_path
from cloudleak.cli import main
from tests.test_export_shapes import GCP, write
from tests.test_report_decisions import charge


@pytest.mark.parametrize("provider", ["focus", "gcp"])
@pytest.mark.parametrize("changed_id", [False, True])
def test_variance_uses_sku_id_when_present(tmp_path, capsys, provider, changed_id):
    label, sku = ("storage", "B") if changed_id else ("renamed", "A")
    if provider == "focus":
        rows = [charge(ChargeDescription="storage", SkuId="A"),
                charge("2026-10", ChargeDescription=label, SkuId=sku, BilledCost="25")]
    else:
        row = dict(GCP, usage_start_time="2025-02-01", cost="10", credits="[]", usage_amount="1",
                   usage_unit="unit", **{"sku.id": "A", "sku.description": "storage"})
        rows = [row, dict(row, cost="25", usage_start_time="2025-03-01",
                          **{"invoice.month": "202503", "sku.id": sku, "sku.description": label})]
    path = write(tmp_path / "usage.csv", rows)
    assert main(["variance", str(path), "--format", "json"]) == 0
    result, = json.loads(capsys.readouterr().out)["variance"]
    amounts = {row["driver"]: row["amount"] for row in result["bridge"]}
    assert (amounts["new"], amounts["discontinued"], amounts["rate"]) == (
        ("25.00", "-10.00", "0.00") if changed_id else ("0.00", "0.00", "15.00"))
    assert {r["sku"] for r in result["top_line_changes"]} == ({"A", "B"} if changed_id else {"A"})


def test_focus_different_skus_are_not_duplicate_charges(tmp_path, capsys):
    for sku in ("A", "B"):
        write(tmp_path / f"{sku}.csv", [charge(SkuId=sku, ChargeDescription="storage")])
    assert main(["reconcile", str(tmp_path), "--invoice-id", "I", "--total", "20",
                 "--currency", "USD", "--format", "json"]) == 0
    result, = json.loads(capsys.readouterr().out)["reconciliation"]
    assert (result["export_total"], result["rows"]) == ("20.00", 2)


def test_focus_meter_and_description_remain_available_for_signatures(tmp_path):
    path = write(tmp_path / "usage.csv", [charge(SkuMeter="NAT", ChargeDescription="Processing", SkuId="A")])
    assert "CL-SIG-002" in {f["rule_id"] for f in audit_path([path])["findings"]}
