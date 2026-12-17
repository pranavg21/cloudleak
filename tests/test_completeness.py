"""Finality and completeness are separate facts.

"Finalized" says the provider has issued the invoice. It says nothing about whether every file of the
delivery arrived. Only a provider manifest can show that. Without one, completeness is "unverified" at
WARN in every output, exit codes stay 0 by default, and --require-complete (or --fail-on warn) fails.
"""

from __future__ import annotations

import json
import re

import pytest

from cloudleak.cli import main
from tests.conftest import AWS_COLS, aws_month, aws_row, write_csv

TAGS = '{"user_team": "core"}'
ROWS = [aws_row(resource_tags=TAGS),
        aws_row(line_item_product_code="AmazonVPC", line_item_usage_type="PublicIPv4:IdleAddress",
                line_item_resource_id="eipalloc-1", line_item_unblended_cost="2", resource_tags=TAGS)]
JULY_TOTAL = "133.424"  # (2.304 + 2) x 31 days


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch):
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1795000000")


def delivery(tmp_path, *, manifest: bool):
    root = tmp_path / "delivery"
    write_csv(root / "june.csv", AWS_COLS, aws_month(ROWS, days=30, month="2026-06", invoice="INV-6"))
    write_csv(root / "july.csv", AWS_COLS, aws_month(ROWS, days=31, month="2026-07", invoice="INV-7"))
    if manifest:
        (root / "manifest.json").write_text(json.dumps({"reportKeys": ["june.csv", "july.csv"]}))
    return root


def reconcile_args(root):
    return ["reconcile", str(root), "--invoice-id", "INV-7", "--total", JULY_TOTAL, "--currency", "USD"]


COMMANDS = {
    "doctor": (lambda root: ["doctor", str(root)], [".json", ".xml", ".sarif", ".md", ".html"]),
    "audit": (lambda root: ["audit", str(root)], [".json", ".md", ".html", ".csv", ".sarif"]),
    "reconcile": (reconcile_args, [".json", ".md", ".html", ".csv"]),
    "variance": (lambda root: ["variance", str(root)], [".json", ".md", ".html", ".csv"]),
}


def run(capsys, args):
    capsys.readouterr()
    code = main(args)
    captured = capsys.readouterr()
    return code, captured.out


def test_finalized_period_without_manifest_is_unverified_in_json(tmp_path, capsys):
    root = delivery(tmp_path, manifest=False)
    out = tmp_path / "doctor.json"
    assert main(["doctor", "-q", "-o", str(out), str(root)]) == 0
    report = json.loads(out.read_text())
    for period in report["periods"]:
        assert period["finality"] == "finalized"
        assert period["completeness"] == "unverified"
        assert "manifest" in period["completeness_reason"]
    ing = [r for r in report["doctor"]["results"] if r["check_id"] == "CL-ING-003"]
    assert [r["status"] for r in ing] == ["WARN"]
    assert report["doctor"]["status"] == "WARN"


def test_manifest_listing_every_file_makes_completeness_verified(tmp_path):
    root = delivery(tmp_path, manifest=True)
    out = tmp_path / "doctor.json"
    assert main(["doctor", "-q", "-o", str(out), str(root)]) == 0
    report = json.loads(out.read_text())
    assert {p["completeness"] for p in report["periods"]} == {"verified"}
    assert {r["status"] for r in report["doctor"]["results"] if r["check_id"] == "CL-ING-003"} == {"PASS"}


def test_file_outside_the_manifest_is_unverified(tmp_path):
    root = delivery(tmp_path, manifest=False)
    (root / "manifest.json").write_text(json.dumps({"reportKeys": ["june.csv"]}))
    extra = tmp_path / "elsewhere"
    (root / "july.csv").rename(extra.with_suffix(".csv"))
    out = tmp_path / "doctor.json"
    assert main(["doctor", "-q", "-o", str(out), str(root), str(extra.with_suffix(".csv"))]) == 0
    report = json.loads(out.read_text())
    assert {p["billing_period"]: p["completeness"] for p in report["periods"]} == {
        "2026-06": "verified", "2026-07": "unverified"}
    warn = [r for r in report["doctor"]["results"] if r["check_id"] == "CL-ING-003" and r["status"] == "WARN"]
    assert warn and "elsewhere.csv" in warn[0]["message"]


@pytest.mark.parametrize("command", sorted(COMMANDS))
def test_default_text_output_shows_unverified_at_warn(tmp_path, capsys, command):
    root = delivery(tmp_path, manifest=False)
    code, out = run(capsys, COMMANDS[command][0](root))
    assert code == 0
    assert re.search(r"^.*WARN.*completeness unverified", out, re.MULTILINE | re.IGNORECASE), out


def test_reconcile_match_carries_completeness_on_its_own_line(tmp_path, capsys):
    root = delivery(tmp_path, manifest=False)
    code, out = run(capsys, reconcile_args(root))
    assert code == 0
    match = [line for line in out.splitlines() if line.startswith("MATCH")]
    assert match and "completeness unverified" in match[0]
    root2 = delivery(tmp_path / "with", manifest=True)
    code, out = run(capsys, reconcile_args(root2))
    assert code == 0
    match = [line for line in out.splitlines() if line.startswith("MATCH")]
    assert match and "completeness verified" in match[0]
    assert "WARN" not in out


@pytest.mark.parametrize("command", sorted(COMMANDS))
def test_every_report_format_shows_completeness(tmp_path, capsys, command):
    build, extensions = COMMANDS[command]
    for manifest, expected in ((False, "unverified"), (True, "verified")):
        root = delivery(tmp_path / expected, manifest=manifest)
        outputs = [tmp_path / expected / f"report{ext}" for ext in extensions]
        args = build(root) + [arg for path in outputs for arg in ("-o", str(path))]
        code, _ = run(capsys, args)
        assert code == 0
        for path in outputs:
            text = path.read_text(encoding="utf-8").lower()
            if expected == "unverified":
                assert "unverified" in text, path.name
            else:
                assert "unverified" not in text, path.name
                assert "verified" in text, path.name


def test_diff_reports_completeness_per_snapshot(tmp_path, capsys):
    before = delivery(tmp_path / "before", manifest=False)
    after = delivery(tmp_path / "after", manifest=True)
    (after / "july.csv").write_text((after / "july.csv").read_text().replace("2.304", "2.305"))
    code, out = run(capsys, ["diff", str(before), str(after), "--format", "json"])
    assert code == 0
    scopes = {s["billing_period"]: s for s in json.loads(out)["scopes"]}
    assert scopes["2026-07"]["before_completeness"] == "unverified"
    assert scopes["2026-07"]["after_completeness"] == "verified"
    code, out = run(capsys, ["diff", str(before), str(after)])
    assert "completeness unverified -> verified" in out


@pytest.mark.parametrize("command", ["doctor", "audit", "reconcile"])
def test_require_complete_turns_unverified_into_exit_1(tmp_path, capsys, command):
    build = COMMANDS[command][0]
    assert run(capsys, build(delivery(tmp_path / "a", manifest=False)) + ["--require-complete"])[0] == 1
    assert run(capsys, build(delivery(tmp_path / "b", manifest=True)) + ["--require-complete"])[0] == 0


@pytest.mark.parametrize("command", ["doctor", "audit"])
def test_fail_on_warn_also_fails_on_unverified_completeness(tmp_path, capsys, command):
    build = COMMANDS[command][0]
    assert run(capsys, build(delivery(tmp_path / "a", manifest=False)) + ["--fail-on", "warn"])[0] == 1
    assert run(capsys, build(delivery(tmp_path / "b", manifest=True)) + ["--fail-on", "warn"])[0] == 0
