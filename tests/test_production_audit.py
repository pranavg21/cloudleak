"""End-to-end regressions for publication and billing scope integrity."""

import json
from decimal import Decimal

import duckdb
import pytest

from cloudleak import audit_path
from cloudleak.cli import main
from cloudleak.engine import Workspace
from tests.conftest import write_csv
from tests.test_export_shapes import AZ, GCP, IID, reconcile, write
from tests.test_report_decisions import COLS, charge


@pytest.mark.parametrize("exists", [True, False])
def test_report_does_not_follow_terminal_links(tmp_path, exists, capsys):
    source = write_csv(tmp_path / "data.csv", COLS, [charge()])
    other = tmp_path / "other"
    if exists:
        other.write_bytes(b"keep")
    dest = tmp_path / "output.json"
    dest.symlink_to(other)
    first = tmp_path / "first.html"
    code = main(["doctor", str(source), "-o", str(first), "-o", str(dest)])
    assert (other.read_bytes() if other.exists() else None) == (b"keep" if exists else None)
    assert dest.is_symlink() and not first.exists()
    assert code == 2 and "symlink" in capsys.readouterr().err


def test_azure_manifest_blob_count_blocks_partial_match(tmp_path, capsys):
    write(tmp_path / "part.csv", [AZ])
    manifest = {"exportConfig": {"type": "ActualCost"}, "blobCount": 2, "blobs": [{"blobName": "part.csv"}]}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    code, result = reconcile(capsys, [tmp_path], IID, "70")
    assert (code, result) == (2, None)


@pytest.mark.parametrize("flags", [[], ["--drop-unclassified"]])
def test_gcp_redaction_preserves_primary_cost(tmp_path, flags):
    source = write(tmp_path / "gcp.csv", [dict(GCP, unrounded_cost="10.754")])
    bundle = tmp_path / "bundle"
    with Workspace([source]) as ws:
        total = ws.scalar("SELECT sum(cost) FROM valid")
    assert total == Decimal("9.004")
    assert main(["redact", str(source), "-o", str(bundle), "--key-file", str(tmp_path / "key"), *flags]) == 0
    with Workspace([bundle]) as ws:
        assert ws.scalar("SELECT sum(cost) FROM valid") == total


def test_inferred_variance_cannot_skip_invalid_latest_month(tmp_path, capsys):
    source = write_csv(tmp_path / "data.csv", COLS, [
        charge("2026-08"), charge(), charge("2026-10", BilledCost="bad")])
    cmd = ["variance", str(source), "--format", "json"]
    assert main(cmd) == 2
    result = capsys.readouterr()
    assert not result.out and "invalid cost" in result.err
    assert main([*cmd, "--base", "2026-08", "--current", "2026-09"]) == 0


def test_python_audit_omits_bridge_on_failed_doctor(tmp_path):
    source = write_csv(tmp_path / "data.csv", COLS, [
        charge(), charge("2026-10"), charge("2026-10", BilledCost="bad")])
    report = audit_path([source])
    assert report["doctor"]["status"] == "FAIL"
    assert report["variance"] is None


def test_diff_distinguishes_missing_and_literal_none(tmp_path, capsys):
    before = write_csv(tmp_path / "old.csv", COLS, [charge(ServiceName="", SubAccountId="")])
    after = write_csv(tmp_path / "new.csv", COLS, [charge(ServiceName="(none)", SubAccountId="(none)")])
    assert main(["diff", str(before), str(after), "--fail-on-change", "--format", "json"]) == 1
    scope, = json.loads(capsys.readouterr().out)["scopes"]
    for name in ("by_service", "by_account"):
        assert {row["delta"] for row in scope[name]} == {"10.00", "-10.00"}
        assert len({row["item"] for row in scope[name]}) == 2


def test_subcent_variance_driver_visible(tmp_path, capsys):
    source = write_csv(tmp_path / "data.csv", COLS, [charge(), charge("2026-10", BilledCost="10.001")])
    html, md = tmp_path / "report.html", tmp_path / "report.md"
    assert main(["variance", str(source), "-o", str(html), "-o", str(md)]) == 0
    assert "+0.001 USD" in capsys.readouterr().out
    assert "Unit rate</td><td class=\"n\">0.001 USD" in html.read_text(encoding="utf-8")
    assert "| Unit rate | 0.001 USD |" in md.read_text(encoding="utf-8")


@pytest.mark.parametrize("suffix", [".csv", ".csv.gz", ".parquet"])
def test_literal_input_names(tmp_path, suffix):
    for name, amount in (("bill[1]", "10"), ("bill1", "99")):
        path = tmp_path / (name + suffix)
        if suffix == ".parquet":
            with duckdb.connect() as db:
                db.sql(f"""SELECT '{amount}' AS BilledCost, 'Usage' AS ChargeCategory,
                           'USD' AS BillingCurrency, '2026-09-01' AS ChargePeriodStart,
                           '2026-09-01' AS BillingPeriodStart, 'Storage' AS ServiceName,
                           'Synthetic' AS ProviderName""").write_parquet(str(path))
        else:
            write_csv(path, COLS, [charge(BilledCost=amount)], gz=suffix.endswith(".gz"))
    with Workspace([tmp_path / ("bill[1]" + suffix)]) as ws:
        assert ws.scalar("SELECT sum(cost) FROM valid") == 10


def test_literal_input_directory(tmp_path):
    source = write_csv(tmp_path / "a[1]" / "data.csv", COLS, [charge()])
    write_csv(tmp_path / "a1" / "data.csv", COLS, [charge(BilledCost="99")])
    with Workspace([source]) as ws:
        assert ws.scalar("SELECT sum(cost) FROM valid") == 10


def test_azure_redaction_preserves_fx_and_direct_prices(tmp_path):
    row = dict(AZ, PricingCurrencyCode="EUR", ExchangeRatePricingToBilling="2", paygPrice="4", Quantity="3")
    source = write(tmp_path / "actual.csv", [dict(row, paygCostInBillingCurrency="22"), row])
    bundle = tmp_path / "bundle"
    prices = "SELECT list_cost FROM valid ORDER BY source_row"
    with Workspace([source]) as ws:
        assert ws.con.execute(prices).fetchall() == [(22,), (24,)]
    assert main(["redact", str(source), "-o", str(bundle), "--key-file", str(tmp_path / "key"),
                 "--drop-unclassified"]) == 0
    with Workspace([bundle]) as ws:
        assert ws.con.execute(prices).fetchall() == [(22,), (24,)]


def test_azure_focus_redaction_preserves_private_invoice_alias(tmp_path):
    row = charge(ProviderName="Azure", x_InvoiceId="private-invoice", InvoiceId="")
    source = write(tmp_path / "focus.csv", [row])
    bundle = tmp_path / "bundle"
    with Workspace([source]) as ws:
        assert ws.scalar("SELECT invoice_id FROM valid") == "private-invoice"
    assert main(["redact", str(source), "-o", str(bundle), "--key-file", str(tmp_path / "key"),
                 "--drop-unclassified"]) == 0
    with Workspace([bundle]) as ws:
        invoice = ws.scalar("SELECT invoice_id FROM valid")
        assert invoice and "private-invoice" not in invoice


def test_gcp_redaction_preserves_usage_dates(tmp_path):
    row = dict(GCP, usage_start_date="2025-01-28", usage_end_date="2025-01-29")
    del row["usage_start_time"]
    source = write(tmp_path / "gcp.csv", [row])
    bundle = tmp_path / "bundle"
    dates = "SELECT charge_start, charge_end FROM valid"
    with Workspace([source]) as ws:
        expected = ws.con.execute(dates).fetchone()
        assert all(expected)
    assert main(["redact", str(source), "-o", str(bundle), "--key-file", str(tmp_path / "key"),
                 "--drop-unclassified"]) == 0
    with Workspace([bundle]) as ws:
        assert ws.con.execute(dates).fetchone() == expected


def test_breakdown_does_not_assign_shared_service_to_one_provider(tmp_path, capsys):
    source = write_csv(tmp_path / "multi.csv", COLS, [
        charge(ProviderName="AWS"), charge(ProviderName="Azure", BilledCost="15")])
    assert main(["doctor", str(source), "--format", "json", "--fail-on", "never"]) == 0
    service, = json.loads(capsys.readouterr().out)["breakdowns"]["service"]
    assert service["cost"] == "25.00" and service["provider"] is None


def test_missing_service_never_absorbs_literal_label(tmp_path, capsys):
    source = write_csv(tmp_path / "services.csv", COLS, [
        charge(ServiceName=""), charge("2026-10", ServiceName="(none)")])
    assert main(["variance", str(source), "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    bridge, = report["variance"]
    assert {row["delta"] for row in bridge["by_service"]} == {"-10.00", "10.00"}
    assert len({row["key"] for row in report["breakdowns"]["service"]}) == 2


@pytest.mark.parametrize("current_cost", ["10", "11"])
def test_gcp_line_variance_explains_credit_change(tmp_path, capsys, current_cost):
    first = dict(GCP, cost="10", credits="[]", usage_start_time="2025-02-01", usage_amount="1")
    second = dict(first, cost=current_cost, credits='[{"amount":-4}]',
                  usage_start_time="2025-03-01", **{"invoice.month": "202503"})
    source = write(tmp_path / "gcp.csv", [first, second])
    assert main(["variance", str(source), "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    line, = report["variance"][0]["top_line_changes"]
    finding, = report["findings"]
    assert line["credit_effect"] == "-4.00"
    assert "credit" in line["driver"]
    assert "credit" in finding["summary"].lower() and "-4.00" in finding["summary"]
    if current_cost == "10":
        assert line["driver"] == "credits"
    else:
        assert "rate" in finding["summary"] and line["rate_effect"] == "1.00"


def test_breakdown_keeps_literal_all_others_separate_from_tail(tmp_path, capsys):
    rows = [charge(ServiceName="(all others)", BilledCost="100")]
    rows.extend(charge(ServiceName=f"s{i}", BilledCost="1") for i in range(12))
    source = write_csv(tmp_path / "services.csv", COLS, rows)
    assert main(["doctor", str(source), "--format", "json", "--fail-on", "never"]) == 0
    services = json.loads(capsys.readouterr().out)["breakdowns"]["service"]
    assert len({row["key"] for row in services}) == 13
    assert services[0]["cost"] == "100.00" and services[-1]["cost"] == "1.00"
