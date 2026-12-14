"""Valid CSV text can contain characters forbidden in XML 1.0."""

from xml.etree import ElementTree

from cloudleak.cli import main
from tests.conftest import AWS_COLS, aws_row, write_csv


def test_doctor_xml_escapes_control_characters_in_account(tmp_path):
    path = write_csv(tmp_path / "bill.csv", AWS_COLS, [aws_row(bill_payer_account_id="test\x0bfield")])
    report = tmp_path / "doctor.xml"
    assert main(["doctor", str(path), "-q", "-o", str(report)]) == 0
    xml = ElementTree.parse(report)
    assert any(r"test\x0bfield" in case.get("name", "") for case in xml.iter("testcase"))


def test_junit_escapes_controls_in_messages_and_remediation():
    from cloudleak.render.formats import junit

    case = {"status": "FAIL", "check_id": "CL-ING-003", "title": "A & B", "scope": "costs",
            "message": "unexpected\x01value", "category": "ingestion", "remediation": "review\ufffeinput"}
    report = {"run": {"report_run_id": "abc"}, "doctor": {"results": [case]}}
    failure = ElementTree.fromstring(junit(report)).find(".//failure")
    assert failure.get("message") == r"unexpected\x01value"
    assert failure.text == r"review\ufffeinput"
