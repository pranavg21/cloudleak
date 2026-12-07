"""Synthetic regressions for comparisons and their published evidence."""

import csv
import json

import pytest

from cloudleak.cli import main
from tests.conftest import AWS_COLS, aws_row, write_csv
from tests.test_report_decisions import COLS, charge


@pytest.mark.parametrize("command", ["variance", "diff"])
@pytest.mark.parametrize("fault", ["blank_cost", "invalid_cost", "missing_partition", "duplicate_file"])
def test_comparisons_refuse_unsound_delivery(tmp_path, capsys, command, fault):
    before = write_csv(tmp_path / "before.csv", COLS, [charge()])
    delivery = tmp_path / "delivery"
    period = "2026-10" if command == "variance" else "2026-09"
    rows = [charge(period)]
    if fault in ("blank_cost", "invalid_cost"):
        rows.append(charge(period, BilledCost={"blank_cost": "", "invalid_cost": "12,50"}[fault]))
    part = write_csv(delivery / "part.csv", COLS, rows)
    if fault == "missing_partition":
        (delivery / "manifest.json").write_text(json.dumps({"reportKeys": ["part.csv", "missing.csv"]}))
    if fault == "duplicate_file":
        (delivery / "copy.csv").write_bytes(part.read_bytes())
    output = tmp_path / "result.json"
    assert main([command, str(before), str(delivery), "--format", "json", "-o", str(output)]) == 2
    captured = capsys.readouterr()
    assert not captured.out and not output.exists()
    assert "internal error" not in captured.err


@pytest.mark.parametrize("cost", ["", "0.0000000000001"])
def test_doctor_rejects_missing_cost_and_never_claims_rounding(tmp_path, capsys, cost):
    source = write_csv(tmp_path / "part.csv", COLS, [charge(), charge(BilledCost=cost)])
    assert main(["doctor", str(source), "--format", "json"]) == 1
    doc = json.loads(capsys.readouterr().out)["doctor"]["results"]
    assert any(c["check_id"] == "CL-ING-005" and c["status"] == "FAIL" for c in doc)
    assert not any("were rounded" in c["message"] for c in doc)


def test_aws_cur_generations_cannot_be_summed_for_one_delivery(tmp_path, capsys):
    native = write_csv(tmp_path / "cur2.csv", AWS_COLS, [aws_row(line_item_unblended_cost="10")])
    legacy = write_csv(tmp_path / "legacy.csv",
                       ["bill/InvoiceId", "bill/PayerAccountId", "bill/BillingPeriodStartDate",
                        "lineItem/UsageStartDate", "lineItem/UnblendedCost", "lineItem/CurrencyCode",
                        "lineItem/LineItemType"],
                       [["INV-1", aws_row()["bill_payer_account_id"], aws_row()["bill_billing_period_start_date"],
                         aws_row()["line_item_usage_start_date"], "11", "USD", "Usage"]])
    result = tmp_path / "result.json"
    assert main(["reconcile", str(native), str(legacy), "--invoice-id", "INV-1", "--currency", "USD",
                 "--total", "21", "-o", str(result)]) == 2
    assert "Overlapping billing scopes" in capsys.readouterr().err
    assert not result.exists()


def test_variance_preserves_unknown_and_literal_service_labels(tmp_path, capsys):
    before = write_csv(tmp_path / "before.csv", COLS, [
        charge(ServiceName="", BilledCost="4"), charge(ServiceName="(no service)", BilledCost="6")])
    after = write_csv(tmp_path / "after.csv", COLS, [charge("2026-10", BilledCost="11")])
    assert main(["variance", str(before), str(after), "--format", "json"]) == 0
    bridge, = json.loads(capsys.readouterr().out)["variance"]
    assert (bridge["base_total"], bridge["current_total"], bridge["delta"]) == ("10.00", "11.00", "1.00")


def test_variance_csv_contains_the_exact_bridge_without_findings(tmp_path):
    before = write_csv(tmp_path / "before.csv", COLS, [charge()])
    after = write_csv(tmp_path / "after.csv", COLS, [charge("2026-10", BilledCost="10.001")])
    output = tmp_path / "bridge.csv"
    assert main(["variance", str(before), str(after), "-o", str(output), "-q"]) == 0
    rows = list(csv.DictReader(output.read_text(encoding="utf-8").splitlines()))
    assert any(r["amount"] == "0.001" and r["delta"] == "0.001" and r["currency"] == "USD" for r in rows)


def test_ambiguous_invoice_csv_reports_the_path_and_line(tmp_path, capsys):
    source = write_csv(tmp_path / "part.csv", COLS, [charge()])
    invoice = tmp_path / "invoice.csv"
    invoice.write_text('invoice_id,currency,total\nI,USD,"10\n', encoding="utf-8")
    assert main(["reconcile", str(source), "--invoices", str(invoice)]) == 2
    err = capsys.readouterr().err
    assert str(invoice) in err and "line 2" in err and "internal error" not in err


def test_audit_invalid_cost_threshold_is_actionable(tmp_path, capsys):
    source = write_csv(tmp_path / "part.csv", COLS, [charge()])
    assert main(["audit", str(source), "--min-cost", "NaN"]) == 2
    assert "--min-cost" in capsys.readouterr().err


@pytest.mark.parametrize(("kind", "status"), [("ActualCost", 0), ("AmortizedCost", 1)])
def test_azure_manifest_sets_basis_for_neutral_partition_names(tmp_path, capsys, kind, status):
    fields = ["InvoiceId", "CostInBillingCurrency", "BillingCurrency", "BillingProfileId", "ChargeType",
              "Date", "MeterCategory", "SubscriptionId"]
    write_csv(tmp_path / "part0.csv", fields, [["I", "10", "USD", "acct", "Usage", "09/01/2026", "VM", "s"]])
    (tmp_path / "_manifest.json").write_text(json.dumps({
        "exportConfig": {"exportName": "synthetic", "type": kind},
        "runInfo": {"startDate": "2026-09-01T00:00:00"},
        "blobs": [{"blobName": "synthetic/snapshot/part0.csv", "dataRowCount": 1}]}))
    assert main(["reconcile", str(tmp_path), "--invoice-id", "I", "--total", "10", "--currency", "USD",
                 "--format", "json"]) == status
    report = json.loads(capsys.readouterr().out)
    basis = "billed" if kind == "ActualCost" else "amortized"
    assert report["inputs"][0]["cost_basis"] == basis
    assert report["inputs"][0]["basis_evidence"] == "Azure manifest exportConfig.type"
    assert report["manifests"][0]["billing_period"] == "2026-09"
    assert report["reconciliation"][0]["export_total"] == ("10.00" if status == 0 else "0.00")


@pytest.mark.parametrize("command", ["variance", "diff"])
def test_analytical_comparisons_refuse_ambiguous_amount_headers(tmp_path, capsys, command):
    before = write_csv(tmp_path / "before.csv", COLS, [charge()])
    period = "2026-10" if command == "variance" else "2026-09"
    after = write_csv(tmp_path / "after.csv", [*COLS, "billed_cost"], [
        charge(period, BilledCost="20", billed_cost="14")])
    assert main([command, str(before), str(after), "--format", "json"]) == 2
    assert "Ambiguous invoice columns" in capsys.readouterr().err


def test_doctor_flags_missing_cent_precision_in_parquet(tmp_path, capsys):
    import duckdb

    path = tmp_path / "coarse.parquet"
    with duckdb.connect() as db:
        db.sql("""SELECT 9007199254740992.01::DOUBLE AS BilledCost, 'I' AS InvoiceId,
                  'USD' AS BillingCurrency, 'Usage' AS ChargeCategory,
                  '2026-09-01' AS ChargePeriodStart, '2026-09-01' AS BillingPeriodStart""").write_parquet(str(path))
    assert main(["doctor", str(path), "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert any(r["check_id"] == "CL-ING-007" and r["status"] == "FAIL" for r in report["doctor"]["results"])


def test_invalid_explicit_aws_period_does_not_fall_back_to_usage(tmp_path, capsys):
    source = write_csv(tmp_path / "cur.csv", AWS_COLS, [
        aws_row(line_item_unblended_cost="10", bill_billing_period_start_date="invalid")])
    assert main(["reconcile", str(source), "--period", "2026-07", "--total", "10", "--currency", "USD"]) == 2
    assert "billing_period" in capsys.readouterr().err


def test_reconcile_exposes_manifest_coverage_in_saved_formats(tmp_path, capsys):
    delivery = tmp_path / "delivery"
    write_csv(delivery / "part.csv", COLS, [charge()])
    output = tmp_path / "result.csv"
    arguments = ["reconcile", str(delivery), "--invoice-id", "I", "--currency", "USD", "--total", "10",
                 "--format", "json", "-o", str(output)]
    for expected in ("unverified", "partitions_checked"):
        if expected == "partitions_checked":
            (delivery / "manifest.json").write_text(json.dumps({"reportKeys": ["part.csv"]}))
        assert main(arguments) == 0
        result, = json.loads(capsys.readouterr().out)["reconciliation"]
        assert result["delivery_completeness"] == expected
        rows = list(csv.DictReader(output.read_text(encoding="utf-8").splitlines()))
        assert rows[0]["delivery_completeness"] == expected


@pytest.mark.parametrize("period", ["infinity", "-infinity", "10000-01-01", "0000-12-01"])
def test_doctor_reports_out_of_range_billing_dates(tmp_path, capsys, period):
    source = write_csv(tmp_path / "part.csv", COLS, [charge(BillingPeriodStart=period)])
    assert main(["doctor", str(source), "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert any(r["check_id"] == "CL-ING-006" and r["status"] == "FAIL" for r in report["doctor"]["results"])


def test_azure_usd_only_cost_does_not_inherit_non_usd_billing_currency(tmp_path, capsys):
    fields = ["CostInUsd", "BillingCurrency", "ChargeType", "Date", "MeterCategory", "SubscriptionId"]
    source = write_csv(tmp_path / "actual.csv", fields, [["10", "EUR", "Usage", "09/01/2026", "VM", "s"]])
    assert main(["audit", str(source), "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    total, = report["totals"]
    assert (total["total"], total["currency"], total["cost_basis"]) == ("10.00", "USD", "unknown")


def test_hardlinked_source_is_available_to_both_snapshot_roles(tmp_path, capsys):
    import os

    before, after = tmp_path / "before", tmp_path / "after"
    shared = write_csv(before / "shared.csv", COLS, [charge(), charge("2026-10")])
    write_csv(after / "additional.csv", COLS, [charge("2026-10", BilledCost="1")])
    os.link(shared, after / "shared.csv")
    assert main(["variance", str(before), str(after), "--base", "2026-09", "--current", "2026-10",
                 "--format", "json"]) == 0
    bridge, = json.loads(capsys.readouterr().out)["variance"]
    assert (bridge["base_total"], bridge["current_total"], bridge["delta"]) == ("10.00", "11.00", "1.00")


def test_unmanifested_overlapping_deliveries_cannot_match_invoice(tmp_path, capsys):
    rows = [aws_row(lid="1", line_item_unblended_cost="10"),
            aws_row(lid="2", line_item_unblended_cost="20", line_item_resource_id="other")]
    before = write_csv(tmp_path / "first.csv", AWS_COLS, rows)
    after = write_csv(tmp_path / "restated.csv", AWS_COLS, rows + [
        aws_row(lid="3", line_item_unblended_cost="1", line_item_resource_id="additional")])
    report = tmp_path / "invoice.json"
    assert main(["reconcile", str(before), str(after), "--invoice-id", "INV-1", "--currency", "USD",
                 "--total", "61", "-o", str(report)]) == 2
    assert "CL-ACC-006" in capsys.readouterr().err
    assert not report.exists()


def test_small_overlap_cannot_produce_finalized_match_status(tmp_path, capsys):
    shared = aws_row(lid="same", line_item_unblended_cost="10")
    sources = [
        write_csv(tmp_path / f"{name}.csv", AWS_COLS, [shared] + [
            aws_row(lid=f"{name}-{i}", line_item_resource_id=f"{name}-{i}", line_item_unblended_cost="5")
            for i in range(2)])
        for name in ("first", "second")
    ]
    assert main(["reconcile", *map(str, sources), "--invoice-id", "INV-1", "--currency", "USD",
                 "--total", "40", "--format", "json"]) == 0
    comparison, = json.loads(capsys.readouterr().out)["reconciliation"]
    assert (comparison["status"], comparison["period_finality"]) == ("not_conclusive", "finalized")
    assert any("CL-ACC-006" in note for note in comparison["notes"])


def test_repeated_manifest_field_cannot_hide_a_missing_partition(tmp_path, capsys):
    write_csv(tmp_path / "part.csv", COLS, [charge()])
    (tmp_path / "manifest.json").write_text(
        '{"reportKeys":["part.csv","missing.csv"], "reportKeys":["part.csv"]}', encoding="utf-8")
    assert main(["reconcile", str(tmp_path), "--invoice-id", "I", "--total", "10", "--currency", "USD"]) == 2
    assert "manifest has duplicate JSON fields" in capsys.readouterr().err
