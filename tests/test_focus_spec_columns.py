"""CloudLeak against the official FOCUS column list, release by release.

FOCUS_COLUMNS lists the Cost and Usage column IDs each FOCUS release introduced, read from the
specification's release tags (github.com/FinOps-Open-Cost-and-Usage-Spec/FOCUS_Spec, v1.0 to v1.5,
`## Column ID` in each column definition). ProviderName and PublisherName were removed in 1.4 but
still appear in earlier deliveries, so they stay listed under 1.0.
"""

from __future__ import annotations

import pytest

from cloudleak.providers.base import Columns
from cloudleak.providers.focus import detect_version

FOCUS_COLUMNS: dict[str, tuple[str, ...]] = {
    "1.0": ("AvailabilityZone", "BilledCost", "BillingAccountId", "BillingAccountName", "BillingCurrency",
            "BillingPeriodEnd", "BillingPeriodStart", "ChargeCategory", "ChargeClass", "ChargeDescription",
            "ChargeFrequency", "ChargePeriodEnd", "ChargePeriodStart", "CommitmentDiscountCategory",
            "CommitmentDiscountId", "CommitmentDiscountName", "CommitmentDiscountStatus", "CommitmentDiscountType",
            "ConsumedQuantity", "ConsumedUnit", "ContractedCost", "ContractedUnitPrice", "EffectiveCost",
            "InvoiceIssuerName", "ListCost", "ListUnitPrice", "PricingCategory", "PricingQuantity", "PricingUnit",
            "ProviderName", "PublisherName", "RegionId", "RegionName", "ResourceId", "ResourceName", "ResourceType",
            "ServiceCategory", "ServiceName", "SkuId", "SkuPriceId", "SubAccountId", "SubAccountName", "Tags"),
    "1.1": ("CapacityReservationId", "CapacityReservationStatus", "CommitmentDiscountQuantity",
            "CommitmentDiscountUnit", "ServiceSubcategory", "SkuMeter", "SkuPriceDetails"),
    "1.2": ("BillingAccountType", "InvoiceId", "PricingCurrency", "PricingCurrencyContractedUnitPrice",
            "PricingCurrencyEffectiveCost", "PricingCurrencyListUnitPrice", "SubAccountType"),
    "1.3": ("AllocatedMethodDetails", "AllocatedMethodId", "AllocatedResourceId", "AllocatedResourceName",
            "AllocatedTags", "ContractApplied", "HostProviderName", "ServiceProviderName"),
    "1.4": ("CommitmentProgramEligibilityDetails", "InvoiceDetailId"),
    "1.5": ("AllocatedServiceName", "CredentialId", "PrincipalId", "RequesterDetails"),
}


@pytest.mark.parametrize("column", FOCUS_COLUMNS["1.5"])
def test_a_focus_15_column_marks_the_file_as_15(column):
    assert detect_version(Columns.from_names(["BilledCost", "InvoiceDetailId", column])) == "1.5"


def test_a_14_file_is_still_14():
    assert detect_version(Columns.from_names(["BilledCost", *FOCUS_COLUMNS["1.4"]])) == "1.4"


def full_15_rows() -> list[dict[str, str]]:
    """A FOCUS 1.5 delivery carrying every 1.5 column (none of the columns removed in 1.4)."""
    columns = [c for v in FOCUS_COLUMNS.values() for c in v if c not in ("ProviderName", "PublisherName")]
    base = dict.fromkeys(columns, "") | dict(
        BillingAccountId="acct-1", BillingAccountName="Synthetic", BillingAccountType="Billing Account",
        BillingCurrency="USD", BillingPeriodStart="2026-11-01T00:00:00Z", BillingPeriodEnd="2026-12-01T00:00:00Z",
        ChargePeriodStart="2026-11-03T00:00:00Z", ChargePeriodEnd="2026-11-04T00:00:00Z", ChargeFrequency="Usage-Based",
        InvoiceId="INV-15", InvoiceIssuerName="Synthetic Cloud", ServiceProviderName="Synthetic Cloud",
        HostProviderName="Synthetic Cloud", ServiceName="Synthetic Compute", ServiceCategory="Compute",
        RegionId="region-1", SubAccountId="sub-1", SubAccountName="Team", SubAccountType="Project")
    usage = base | dict(
        ChargeCategory="Usage", BilledCost="10.00", EffectiveCost="10.00", ListCost="12.00", ContractedCost="10.00",
        ConsumedQuantity="5", ConsumedUnit="Hours", PricingQuantity="5", PricingUnit="Hours",
        PricingCategory="Standard", ResourceId="vm-1", SkuId="sku-1", SkuPriceId="price-1", InvoiceDetailId="detail-1",
        PrincipalId="alice@corp.example", CredentialId="AKIASYNTHETIC0000001",
        RequesterDetails='{"DisplayName":"Alice","SourceIp":"203.0.113.7"}', Tags='{"team":"payments"}')
    unused = base | dict(
        # FOCUS 1.2+: ConsumedQuantity MUST be null for an unused commitment row.
        ChargeCategory="Usage", BilledCost="0.00", EffectiveCost="2.00", ListCost="0.00", ContractedCost="0.00",
        CommitmentDiscountId="cd-1", CommitmentDiscountStatus="Unused", CommitmentDiscountType="Savings Plan",
        CommitmentDiscountCategory="Spend", PricingQuantity="1", PricingUnit="Hours", PricingCategory="Committed")
    tax = base | dict(ChargeCategory="Tax", BilledCost="1.50", EffectiveCost="1.50", ListCost="0.00",
                      ContractedCost="0.00", ChargeFrequency="One-Time", ServiceName="Tax")
    return [usage, unused, tax]


def test_a_full_15_delivery_reconciles(tmp_path):
    from decimal import Decimal

    from cloudleak.engine import Workspace
    from cloudleak.reconcile import Expectation, reconcile
    from tests.conftest import write_csv

    rows = full_15_rows()
    p = write_csv(tmp_path / "focus15.csv", list(rows[0]), rows)
    with Workspace([p]) as ws:
        assert ws.sources[0].to_dict()["focus_version"] == "1.5"
        result = reconcile(ws, [Expectation(Decimal("11.50"), "USD", "INV-15")])[0]
        assert result.difference == 0


@pytest.mark.parametrize("column", [c for v in FOCUS_COLUMNS.values() for c in v])
def test_every_official_column_has_a_redaction_rule(column):
    from cloudleak.redact import classify

    assert classify(column) != "UNCLASSIFIED"


def test_redacting_a_full_15_delivery_hides_requester_identity(tmp_path):
    from cloudleak.engine import Workspace
    from cloudleak.redact import redact
    from tests.conftest import write_csv

    rows = full_15_rows()
    p = write_csv(tmp_path / "in" / "focus15.csv", list(rows[0]), rows)
    out = tmp_path / "out"
    redact([str(p)], str(out), key_file=str(tmp_path / "k"))
    text = "".join(f.read_text() for f in out.glob("*.csv"))
    for secret in ("alice@corp.example", "AKIASYNTHETIC0000001", "203.0.113.7", "Alice", "vm-1", "payments"):
        assert secret not in text
    header = text.splitlines()[0].split(",")
    assert "principal_id" in header and "credential_id" in header  # pseudonymized, so still countable
    assert "requester_details" not in header  # free-form JSON: dropped
    with Workspace([str(f) for f in out.glob("*.csv")]) as ws:
        assert ws.sources[0].to_dict()["focus_version"] == "1.5"


def test_the_generated_focus_sample_meets_the_spec_rules_the_official_validator_failed(tmp_path):
    # focus-validator 2.3.0 (FOCUS 1.2 model) failed the bundled sample on these MUST rules:
    # CostAndUsage-D-036-M, CostAndUsage-D-068-M and ConsumedQuantity-C-004-C.
    import csv

    from cloudleak.fixtures import generate

    generate(tmp_path)
    for path in tmp_path.rglob("*focus-1.2-*.csv"):
        with path.open(newline="") as f:
            rows = list(csv.DictReader(f))
        assert {"PricingQuantity", "PricingUnit"} <= set(rows[0]), path.name
        for row in rows:
            if row["ChargeCategory"] != "Usage" or row["CommitmentDiscountStatus"] == "Unused":
                assert row["ConsumedQuantity"] == row["ConsumedUnit"] == "", row
            if row["ChargeCategory"] in ("Usage", "Purchase"):
                assert row["PricingQuantity"] and row["PricingUnit"], row


def test_redacting_a_15_delivery_priced_in_a_consumption_currency(tmp_path):
    # FOCUS 1.5: PricingCurrency may be a provider unit such as platform credits, never an ISO 4217 code.
    from cloudleak.redact import redact
    from tests.conftest import write_csv

    rows = full_15_rows()
    rows[0] |= {"PricingCurrency": "Credits", "PricingCurrencyEffectiveCost": "250",
                "RequesterDetails": '[{"Type":"Principal","DisplayName":"Alice","Email":"alice@corp.example"}]'}
    for row in rows[1:]:
        row["PricingCurrency"] = "USD"
    p = write_csv(tmp_path / "in" / "focus15.csv", list(rows[0]), rows)
    out = tmp_path / "out"
    redact([str(p)], str(out), key_file=str(tmp_path / "k"))
    text = "".join(f.read_text() for f in out.glob("*.csv"))
    assert "Credits" not in text and "alice@corp.example" not in text
    assert ",USD," in text  # national currency codes keep their accounting meaning


@pytest.mark.parametrize("dataset,columns", [
    ("SKU Price", ["SkuPriceId", "SkuId", "ServiceProviderName", "UnitPrice", "UnitPriceType", "PricingCurrency",
                   "PricingUnit", "SkuPriceEffectiveStart", "SkuPriceEffectiveEnd", "ChargeCategory"]),
    ("Contract Commitment", ["ContractId", "ContractCommitmentId", "ContractCommitmentCost", "ContractCommitmentType",
                             "ContractCommitmentPeriodStart", "ContractCommitmentPeriodEnd", "BillingCurrency"]),
])
def test_focus_companion_datasets_are_named_not_just_unrecognized(tmp_path, capsys, dataset, columns):
    from cloudleak.cli import main
    from tests.conftest import write_csv

    p = write_csv(tmp_path / "x.csv", columns, [dict.fromkeys(columns, "1")])
    assert main(["doctor", str(p)]) == 1
    assert f"FOCUS {dataset} dataset" in capsys.readouterr().out
    assert main(["reconcile", str(p), "--invoice-id", "I", "--total", "1", "--currency", "USD"]) == 2
    assert f"FOCUS {dataset} dataset" in capsys.readouterr().err


@pytest.mark.parametrize("alias", ["text-xaclhgcpfx2ocl5f", "text-googleaaaaaaaaaa", "text-aazureaaaaaaaaaa"])
def test_a_redacted_provider_name_is_never_taken_for_a_cloud(tmp_path, alias):
    # redact replaces an unrecognized ProviderName with a keyed alias; a random alias can contain "gcp",
    # "google" or "azure", which must not move that provider's spend under GCP or Azure.
    from cloudleak.engine import Workspace
    from tests.conftest import write_csv

    rows = full_15_rows()
    for row in rows:
        row["ServiceProviderName"] = row["HostProviderName"] = row["InvoiceIssuerName"] = alias
    p = write_csv(tmp_path / "focus15.csv", list(rows[0]), rows)
    with Workspace([p]) as ws:
        assert {r[0] for r in ws.con.execute("SELECT DISTINCT provider FROM valid").fetchall()} == {alias}
