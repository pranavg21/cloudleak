"""A command that did not evaluate signatures cannot report a clean scan."""

import pytest

from cloudleak.cli import main
from tests.conftest import AWS_COLS, aws_row, write_csv


@pytest.mark.parametrize("command", ["doctor", "reconcile", "variance", "audit"])
def test_signature_evaluation_in_reports(tmp_path, command):
    row = aws_row(line_item_usage_type="NatGateway-Bytes", line_item_unblended_cost="10")
    path = write_csv(tmp_path / "cur.csv", AWS_COLS, [row])
    args = [command, str(path)]
    if command == "variance":
        august = dict(row, bill_billing_period_start_date="2026-08-01", line_item_usage_start_date="2026-08-01")
        args.append(str(write_csv(tmp_path / "next.csv", AWS_COLS, [august])))
    if command == "reconcile":
        args.extend(["--total", "11", "--currency", "USD", "--invoice-id", "INV-1"])
    html, md = tmp_path / "report.html", tmp_path / "report.md"
    assert main([*args, "-q", "-o", str(html), "-o", str(md)]) == (1 if command == "reconcile" else 0)

    page = html.read_text(encoding="utf-8")
    for text in (page, md.read_text(encoding="utf-8")):
        assert "No billing signatures matched" not in text
        if command == "audit":
            assert "CL-SIG-002" in text
            assert "Billing signatures were not evaluated" not in text
        else:
            assert "Billing signatures were not evaluated" in text
            assert "Billing-signature findings" not in text
    if command == "reconcile":
        assert "Evidence:" in page
