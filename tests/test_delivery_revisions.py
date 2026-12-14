"""Copies of a provider export can land in unrelated local folders."""

import json

import pytest

from cloudleak.cli import main
from tests.conftest import AWS_COLS, aws_row, write_csv
from tests.test_export_shapes import AZ, write


@pytest.mark.parametrize("kind", ["aws", "legacy", "azure"])
def test_same_export_refresh_across_download_roots(tmp_path, capsys, kind):
    for folder, amount in [("first", "10"), ("revision", "9")]:
        root = tmp_path / folder / "July"
        if kind == "azure":
            write(root / "part.csv", [dict(AZ, Date="07/01/2026", InvoiceId="INV-1", CostInBillingCurrency=amount)])
            manifest = {"exportConfig": {"type": "ActualCost", "exportName": "daily", "resourceId": "/billing/X",
                                         "timePeriod": {"from": "2026-07-01"}},
                        "blobs": [{"blobName": "part.csv"}]}
        else:
            write_csv(root / "part.csv", AWS_COLS, [aws_row(line_item_unblended_cost=amount)])
            manifest = {"account": "111122223333", "billingPeriod": {"start": "20260701"}}
            if kind == "legacy":
                manifest.update(reportName="daily", reportKeys=["part.csv"])
            else:
                manifest.update(exportArn="arn:aws:bcm-data-exports:us-east-1:111122223333:export/daily/id",
                                dataFiles=["part.csv"])
        (root / "manifest.json").write_text(json.dumps(manifest))
    code = main(["reconcile", str(tmp_path), "--currency", "USD", "--total", "19", "--invoice-id", "INV-1"])
    captured = capsys.readouterr()
    assert code == 2, captured.out
    assert "2 deliveries" in captured.err and not captured.out


@pytest.mark.parametrize("named", [True, False])
def test_separate_deliveries_without_common_export_identity(tmp_path, named):
    for folder, amount in [("A", "10"), ("B", "9")]:
        root = tmp_path / folder / "July"
        write_csv(root / "part.csv", AWS_COLS, [aws_row(lid=folder, line_item_unblended_cost=amount)])
        manifest = {"account": "111122223333", "billingPeriod": {"start": "20260701"}, "dataFiles": ["part.csv"]}
        if named:
            manifest["exportName"] = folder
        (root / "manifest.json").write_text(json.dumps(manifest))
    assert main(["reconcile", str(tmp_path), "--currency", "USD", "--total", "19", "--invoice-id", "INV-1"]) == 0


def test_disjoint_azure_daily_exports_in_separate_folders(tmp_path):
    for day in ("01", "02"):
        root = tmp_path / day / "July"
        write(root / "part.csv", [dict(AZ, Date=f"07/{day}/2026", InvoiceId="INV-1")])
        date = f"2026-07-{day}"
        manifest = {"exportConfig": {"type": "ActualCost", "exportName": "daily", "resourceId": "/billing/X",
                                     "timePeriod": {"from": date, "to": date}},
                    "blobs": [{"blobName": "part.csv"}]}
        (root / "manifest.json").write_text(json.dumps(manifest))
    assert main(["reconcile", str(tmp_path), "--currency", "USD", "--total", "140", "--invoice-id", "INV-1"]) == 0
