"""Provider filters should match the same scope in CLI and invoice CSV mode."""

import json

import pytest

from cloudleak.cli import main
from tests.conftest import AWS_COLS, aws_row, write_csv


@pytest.mark.parametrize("provider", ["AWS", " Aws "])
def test_reconcile_normalizes_provider_filter(tmp_path, capsys, provider):
    path = write_csv(tmp_path / "bill.csv", AWS_COLS, [aws_row(line_item_unblended_cost="10")])
    assert main(["reconcile", str(path), "--provider", provider, "--invoice-id", "INV-1",
                 "--total", "10", "--currency", "USD", "--format", "json"]) == 0
    result, = json.loads(capsys.readouterr().out)["reconciliation"]
    assert (result["status"], result["export_total"], result["rows"]) == ("match", "10.00", 1)


def test_blank_provider_does_not_broaden_scope(tmp_path, capsys):
    path = write_csv(tmp_path / "bill.csv", AWS_COLS, [aws_row(line_item_unblended_cost="10")])
    assert main(["reconcile", str(path), "--provider", " ", "--invoice-id", "INV-1",
                 "--total", "10", "--currency", "USD"]) == 2
    assert "--provider" in capsys.readouterr().err
