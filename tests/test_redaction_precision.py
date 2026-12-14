"""CSV redaction must not upgrade approximate Parquet bills to exact amounts."""

import duckdb
import pytest

from cloudleak.cli import main
from tests.test_export_shapes import AWS, FEB, reconcile, write


@pytest.mark.parametrize("storage,amount", [
    ("FLOAT", "10.01"), ("DOUBLE", "10.01"), ("DOUBLE", "9007199254740993"),
])
def test_redact_refuses_floating_bills_before_creating_key_or_bundle(tmp_path, capsys, storage, amount):
    csv = write(tmp_path / "original.csv", [dict(AWS, line_item_unblended_cost=amount)])
    source = tmp_path / "private-account.parquet"
    with duckdb.connect() as db:
        db.read_csv(str(csv), all_varchar=True).project(
            f"* REPLACE (line_item_unblended_cost::{storage} AS line_item_unblended_cost)"
        ).write_parquet(str(source))
    output, key = tmp_path / "bundle", tmp_path / "key"
    assert main(["redact", str(source), "-o", str(output), "--key-file", str(key), "-q"]) == 2
    err = capsys.readouterr().err
    assert "floating-point" in err and "decimal" in err and source.name not in err
    assert not output.exists() and not key.exists()


def test_redact_refuses_nested_float_credit_in_mixed_batch_before_replacing_zip(tmp_path, capsys):
    csv = write(tmp_path / "ordinary.csv", [AWS])
    source = tmp_path / "credits.parquet"
    with duckdb.connect() as db:
        db.sql("""SELECT 10.75::DECIMAL(10,2) AS cost, [{'amount': -1.25::DOUBLE}] AS credits,
                         'USD' AS currency, 'Compute' AS "service.description", 'SKU' AS "sku.description",
                         '2025-02-01' AS usage_start_time, '202502' AS "invoice.month",
                         'SYN-P' AS billing_account_id, 'regular' AS cost_type""").write_parquet(str(source))
    output, key = tmp_path / "bundle.zip", tmp_path / "key"
    output.write_bytes(b"previous")
    assert main(["redact", str(csv), str(source), "-o", str(output), "--key-file", str(key),
                 "--force", "--drop-unclassified", "-q"]) == 2
    assert "floating-point" in capsys.readouterr().err
    assert output.read_bytes() == b"previous" and not key.exists()


def test_redact_preserves_decimal_bill_with_floating_usage(tmp_path, capsys):
    csv = write(tmp_path / "original.csv", [dict(AWS, line_item_unblended_cost="10.01")])
    source = tmp_path / "exact.parquet"
    with duckdb.connect() as db:
        db.read_csv(str(csv), all_varchar=True).project(
            "* REPLACE (line_item_unblended_cost::DECIMAL(10,2) AS line_item_unblended_cost), "
            "3.5::DOUBLE AS line_item_usage_amount"
        ).write_parquet(str(source))
    output = tmp_path / "bundle"
    assert main(["redact", str(source), "-o", str(output), "--key-file", str(tmp_path / "key"), "-q"]) == 0
    code, result = reconcile(capsys, [output], FEB, "10.01")
    assert code == 0 and result["status"] == "match" and result["export_total"] == "10.01"
