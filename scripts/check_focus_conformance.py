"""Turn the FinOps Foundation's focus-validator results into a CI verdict.

CI generates CloudLeak's synthetic FOCUS sample and validates it with focus-validator (pinned in
.github/workflows/ci.yml), writing JUnit XML. This script fails on any failed rule except the known
validator defects below, each checked against the FOCUS specification text. When a validator upgrade
fixes one, it prints that the entry is no longer needed.

Exit 0 when only known defects failed, 1 when any other rule failed, 2 when a results file is missing,
unreadable or empty.
"""

from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

KNOWN_VALIDATOR_DEFECTS = {
    "CommitmentDiscountStatus-C-005-M": (
        "focus-validator 2.3.0's FOCUS 1.2 model allows Active, Expired and Pending; the 1.2 specification "
        "defines Used and Unused (commitmentdiscountstatus.md)"
    ),
    "InvoiceId-C-005-C": (
        "the specification requires InvoiceId to be null when no invoice or provisional invoice exists "
        "(invoiceid.md); the validator checks non-null unconditionally, and the synthetic months have no invoice"
    ),
}


def failed_rules(path: Path) -> tuple[list[str], int]:
    """Failed rule IDs and the number of evaluated (not skipped) rules in one JUnit file."""
    root = ET.parse(path).getroot()  # noqa: S314 - the CI job's own output
    failed, evaluated = [], 0
    for case in root.iter("testcase"):
        if case.find("skipped") is not None:
            continue
        evaluated += 1
        if case.find("failure") is not None or case.find("error") is not None:
            failed.append((case.get("name") or "").split(" ::", 1)[0])
    return failed, evaluated


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("results", nargs="*", type=Path, help="focus-validator JUnit XML files")
    args = parser.parse_args(argv)
    if not args.results:
        print("error: no results files given", file=sys.stderr)
        return 2
    unexpected, seen_defects = [], set()
    for path in args.results:
        try:
            failed, evaluated = failed_rules(path)
        except (OSError, ET.ParseError) as exc:
            print(f"error: cannot read {path}: {exc}", file=sys.stderr)
            return 2
        if evaluated == 0:
            print(f"error: {path} evaluated no rules", file=sys.stderr)
            return 2
        print(f"{path.name}: {evaluated} rules evaluated, {len(failed)} failed")
        for rule in failed:
            if rule in KNOWN_VALIDATOR_DEFECTS:
                seen_defects.add(rule)
                print(f"  accepted {rule}: {KNOWN_VALIDATOR_DEFECTS[rule]}")
            else:
                unexpected.append(f"{path.name}: {rule}")
    for rule in sorted(KNOWN_VALIDATOR_DEFECTS.keys() - seen_defects):
        print(f"note: {rule} no longer fails; remove it from KNOWN_VALIDATOR_DEFECTS")
    for item in unexpected:
        print(f"FAILED {item}")
    return 1 if unexpected else 0


if __name__ == "__main__":
    raise SystemExit(main())
