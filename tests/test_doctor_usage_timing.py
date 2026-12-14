"""A GCP invoice month can differ from both earlier and later usage months."""

from cloudleak import doctor_path
from tests.test_export_shapes import GCP, write


def test_usage_before_and_after_invoice_month(tmp_path):
    path = write(tmp_path / "bill.csv", [dict(GCP, cost=amount, credits="[]", usage_start_time=date)
                                        for amount, date in [("10", "2025-01-31"), ("20", "2025-03-01")]])
    checks = doctor_path([path])["doctor"]["results"]
    messages = [r["message"] for r in checks if r["check_id"] == "CL-DQ-006"]
    assert len(messages) == 2
    assert any("earlier" in message and "10.00" in message for message in messages)
    assert any("later" in message and "20.00" in message for message in messages)
