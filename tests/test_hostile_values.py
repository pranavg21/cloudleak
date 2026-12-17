"""Hostile export values through every command and every output format.

A billing export is untrusted input. A resource ID, tag, service, region or account can carry terminal
escape sequences, Markdown links and images, HTML, bidirectional overrides or C1 controls. No output may
pass them through raw. Human-readable outputs show control characters visibly (as \\x1b) instead of
deleting them, and JSON keeps the exact value.
"""

from __future__ import annotations

import json
import os
import re

import pytest

from cloudleak.cli import main
from cloudleak.redact import ALIAS_TOKEN_RE
from tests.conftest import AWS_COLS, aws_month, aws_row, write_csv

PAYLOAD = ("\x1b]0;PWNED\x07\x1b[2J\x9b31m\u202e\x7f[click](http://evil.example)"
           "![pixel](http://evil.example/p.png)<script>alert(1)</script>`|\nFAKE MATCH")
RAW = ["\x1b", "\x07", "\x9b", "\u202e", "\x7f"]
RESOURCE = "eipalloc-" + PAYLOAD


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1795000000")


def hostile_delivery(tmp_path):
    row = aws_row(line_item_product_code="AmazonVPC" + PAYLOAD,
                  line_item_usage_type="PublicIPv4:IdleAddress" + PAYLOAD,
                  line_item_resource_id=RESOURCE, line_item_unblended_cost="2",
                  product_region_code="us-east-1" + PAYLOAD,
                  line_item_usage_account_id="444455556666" + PAYLOAD,
                  line_item_line_item_description=PAYLOAD,
                  resource_tags=json.dumps({"user_team" + PAYLOAD: "owner" + PAYLOAD}))
    root = tmp_path / "delivery"
    write_csv(root / "june.csv", AWS_COLS, aws_month([row], days=30, month="2026-06", invoice="INV-6"))
    write_csv(root / "july.csv", AWS_COLS, aws_month([row], days=31, month="2026-07", invoice="INV-7"))
    return root


def runs(root, after):
    yield "doctor", ["doctor", str(root)], ["text", "json", "junit", "sarif", "md"], \
        [".json", ".xml", ".sarif", ".md", ".html"]
    yield "audit", ["audit", str(root)], ["text", "json", "md", "sarif"], [".json", ".md", ".html", ".csv", ".sarif"]
    yield "variance", ["variance", str(root)], ["text", "json", "md"], [".json", ".md", ".html", ".csv"]
    yield "reconcile", ["reconcile", str(root), "--period", "2026-07", "--total", "62", "--currency", "USD"], \
        ["text", "json"], [".json", ".md", ".html", ".csv"]
    yield "diff", ["diff", str(root), str(after)], ["text", "json"], [".json"]


def assert_no_raw_controls(text: str, where: str) -> None:
    for ch in RAW:
        assert ch not in text, f"{where}: raw {ch!r}"


def test_every_command_and_format_neutralizes_hostile_values(tmp_path, capsys):
    root = hostile_delivery(tmp_path)
    after = tmp_path / "after"
    after.mkdir()
    for f in root.iterdir():
        (after / f.name).write_text(f.read_text().replace(',"2",', ',"3",').replace(",2,", ",3,"))
    seen_visible = set()
    for name, base, stdout_formats, extensions in runs(root, after):
        for fmt in stdout_formats:
            capsys.readouterr()
            main([*base, "--format", fmt])
            captured = capsys.readouterr()
            assert_no_raw_controls(captured.out, f"{name} --format {fmt} stdout")
            assert_no_raw_controls(captured.err, f"{name} --format {fmt} stderr")
            if fmt in ("text", "md") and "\\x1b" in captured.out:
                seen_visible.add((name, fmt))
            if fmt == "md":
                assert "[click](http" not in captured.out and "![pixel](http" not in captured.out
            if fmt == "json":
                json.loads(captured.out)
        outputs = [tmp_path / "out" / name / f"report{ext}" for ext in extensions]
        main([*base, "-q", *[arg for path in outputs for arg in ("-o", str(path))]])
        for path in outputs:
            text = path.read_text(encoding="utf-8")
            where = f"{name} {path.suffix}"
            assert_no_raw_controls(text, where)
            if path.suffix == ".md":
                assert "[click](http" not in text and "![pixel](http" not in text, where
                assert "<script" not in text, where
            if path.suffix == ".html":
                assert "<script" not in text.lower().replace("<script>", "", 0) or "&lt;script" in text, where
                assert "<script>alert" not in text, where
            if path.suffix in (".json", ".sarif"):
                json.loads(text)
            if path.suffix in (".md", ".html", ".csv") and "\\x1b" in text:
                seen_visible.add((name, path.suffix))
    # The resource appears in audit outputs; it must be visible there, not deleted.
    assert {("audit", "text"), ("audit", "md"), ("audit", ".md"), ("audit", ".html"), ("audit", ".csv")} <= seen_visible


def test_json_keeps_the_exact_hostile_value(tmp_path, capsys):
    root = hostile_delivery(tmp_path)
    out = tmp_path / "audit.json"
    main(["audit", "-q", "-o", str(out), str(root)])
    findings = json.loads(out.read_text(encoding="utf-8"))["findings"]
    assert RESOURCE in {f["resource_id"] for f in findings}


def test_terminal_line_cannot_be_forged_by_a_newline_in_a_value(tmp_path, capsys):
    row = aws_row(line_item_product_code="AmazonVPC", line_item_usage_type="PublicIPv4:IdleAddress",
                  line_item_resource_id="eip\nMATCH  forged", line_item_unblended_cost="2")
    path = write_csv(tmp_path / "cur.csv", AWS_COLS, aws_month([row], days=31))
    capsys.readouterr()
    main(["audit", str(path)])
    out = capsys.readouterr().out
    assert not any(line.startswith("MATCH  forged") for line in out.splitlines())
    assert "eip\\x0aMATCH  forged" in out


def test_redact_and_resolve_outputs_are_neutralized(tmp_path, capsys):
    root = hostile_delivery(tmp_path)
    bundle = tmp_path / "bundle"
    key = tmp_path / "k.key"
    capsys.readouterr()
    assert main(["redact", str(root), "-o", str(bundle), "--key-file", str(key)]) == 0
    captured = capsys.readouterr()
    assert_no_raw_controls(captured.out + captured.err, "redact")
    report = (bundle / "REDACTION_REPORT.json").read_text(encoding="utf-8")
    assert_no_raw_controls(report, "REDACTION_REPORT.json")
    aliases = sorted({m.group(0) for f in bundle.glob("*.csv") for m in ALIAS_TOKEN_RE.finditer(f.read_text())})
    assert aliases
    capsys.readouterr()
    main(["resolve", *aliases, "--source", str(root), "--key-file", str(key)])
    captured = capsys.readouterr()
    assert_no_raw_controls(captured.out + captured.err, "resolve")
    assert "\\x1b" in captured.out


@pytest.mark.skipif(os.name != "posix", reason="control characters are not valid in Windows file names")
def test_error_messages_show_control_characters_in_file_names(tmp_path, capsys):
    hostile = tmp_path / "evil\x1b[2J\u202e.txt"
    hostile.write_text("x")
    assert main(["doctor", str(hostile)]) == 2
    err = capsys.readouterr().err
    assert_no_raw_controls(err, "stderr")
    assert re.search(r"evil\\x1b\[2J\\u202e\.txt", err)
