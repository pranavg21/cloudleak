"""Only file contents supply billing fields, including in Hive-looking folders."""

import duckdb
import pytest

from tests.conftest import write_csv
from tests.test_export_shapes import AWS, IID, reconcile


@pytest.mark.parametrize("suffix", [".csv", ".csv.gz", ".parquet"])
@pytest.mark.parametrize(("folder", "row", "invoice"), [
    ("line_item_unblended_cost=99.00", AWS, IID),
    ("bill_invoice_id=SYN-2", dict(AWS, bill_invoice_id=""), ["--invoice-id", "SYN-2"]),
])
def test_folder_cannot_supply_billing_values(tmp_path, capsys, suffix, folder, row, invoice):
    path = tmp_path / folder / ("part" + suffix)
    if suffix == ".parquet":
        path.parent.mkdir()
        with duckdb.connect() as con:
            columns = ", ".join(f"'{value}' AS {name}" for name, value in row.items())
            con.sql(f"SELECT {columns}").write_parquet(str(path))
    else:
        write_csv(path, list(row), [row], gz=suffix.endswith(".gz"))
    if invoice == IID:
        code, comparison = reconcile(capsys, [path], invoice, "99")
        assert comparison["export_total"] == "10.00"
        assert code == 1 and comparison["status"] == "difference"
    else:
        code, comparison = reconcile(capsys, [path], invoice, "10")
        assert code == 2 and comparison is None
