"""Redacted fields must have the same padding semantics as the source ledger."""

from decimal import Decimal

import pytest

from cloudleak.cli import main
from cloudleak.engine import Workspace
from cloudleak.redact import Aliaser, build_resolver, load_key, resolve_text
from tests.test_export_shapes import AWS, FEB, reconcile, write


def _bundle(tmp_path, source):
    bundle = tmp_path / "bundle"
    assert main(["redact", str(source), "-o", str(bundle), "--key-file", str(tmp_path / "key")]) == 0
    return bundle


@pytest.mark.parametrize("field", ["bill_invoice_id", "bill_payer_account_id"])
def test_blank_identity_cannot_become_invoice_evidence(tmp_path, capsys, field):
    source = write(tmp_path / "bill.csv", [dict(AWS, **{field: " \u00a0 "})])
    for path in (source, _bundle(tmp_path, source)):
        code, result = reconcile(capsys, [path], FEB, "10")
        assert code == 0 and result["status"] == "not_conclusive"


@pytest.mark.parametrize(("fields", "cost"), [
    (dict(line_item_line_item_type=" DiscountedUsage ", reservation_effective_cost="2.75"), "2.75"),
    (dict(line_item_line_item_type="Fee", reservation_reservation_arn="  "), "10"),
    (dict(line_item_line_item_type="DiscountedUsage", reservation_effective_cost="  "), None),
])
def test_redacted_aws_effective_cost_respects_padding(tmp_path, fields, cost):
    source = write(tmp_path / "bill.csv", [dict(AWS, **fields)])
    for path in (source, _bundle(tmp_path, source)):
        with Workspace([path]) as ws:
            assert ws.scalar("SELECT effective_cost FROM valid") == (Decimal(cost) if cost else None)


def test_redact_does_not_repair_invalid_tab_prefixed_cost(tmp_path):
    source = write(tmp_path / "bill.csv", [dict(AWS, line_item_unblended_cost="\t10")])
    with Workspace([source]) as ws:
        assert ws.scalar("SELECT cost_parse_error FROM items")
    bundle = tmp_path / "bundle"
    assert main(["redact", str(source), "-o", str(bundle), "--key-file", str(tmp_path / "key")]) == 2
    assert not bundle.exists()


def test_resolver_distinguishes_invoices_that_only_differ_by_a_tab(tmp_path):
    source = write(tmp_path / "bill.csv", [AWS, dict(AWS, bill_invoice_id="\tSYN-1")])
    bundle = _bundle(tmp_path, source)
    table = build_resolver([str(source)], str(tmp_path / "key"))
    with Workspace([bundle]) as ws:
        ids = ws.rows("SELECT invoice_id FROM valid ORDER BY source_row")
    assert [resolve_text(r["invoice_id"], table)[0] for r in ids] == ["SYN-1", "\tSYN-1"]


def test_resolver_keeps_existing_opaque_padded_tag_aliases(tmp_path):
    value = " unstructured-tag "
    source = write(tmp_path / "bill.csv", [dict(AWS, resource_tags=value)])
    key = tmp_path / "key"
    # Older bundles hashed non-JSON tags as a single value including their outer spaces.
    alias = Aliaser(load_key(key, create=True)[0]).alias("tag", value)
    table = build_resolver([str(source)], str(key))
    assert resolve_text(alias, table) == (value, 1, 0)
