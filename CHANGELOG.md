# Changelog

All notable changes are documented here. This project uses semantic versioning; the
`cloudleak.finding.v1` and `cloudleak.report.v1` schemas change version on any breaking change.

## Unreleased

### Changes

- `cloudleak demo` ended with a literal `\x0a` before its closing hint instead of a blank line.

## 0.3.0 (2026-12-21)

FOCUS 1.5 support, and FOCUS test data checked by the FinOps Foundation's own validator. 0.3.0rc1
preceded this release.

0.1.0 is yanked on PyPI: its `reconcile` can report a finalized match while a manifest partition is
missing, which 0.2.0 fixed. Exact pins (`==0.1.0`) still install it.

### Upgrade notes

These changes can alter an exit code or a parsed output for existing users:

- A FOCUS file carrying a 1.5 column reports `focus_version` `1.5` and dataset `focus_1_5` where 0.2.0
  reported `1.4` and `focus_1_4`.
- `redact` exits 0 instead of 2 on FOCUS exports with the twelve newly registered columns or a consumption
  currency in `PricingCurrency`. Bundles now contain aliased `principal_id`, `credential_id`,
  `allocated_resource_id`, `allocated_resource_name` and `pricing_currency` values; `requester_details`,
  `allocated_method_details` and `commitment_program_eligibility_details` are dropped.
- `doctor` CL-ING-001 for a FOCUS SKU Price, Contract Commitment or Invoice Detail file reads "This is the
  FOCUS … dataset, not cost and usage data." The status (FAIL) and exit code are unchanged.

### Changes

- A redacted FOCUS bundle could attribute a provider's spend to GCP or Azure. `redact` replaces an
  unrecognized provider name with a keyed alias, and provider detection matched substrings such as `gcp`,
  `google` and `azure`, which a random alias can contain (about one key in 140 for the bundled sample).
  Alias-shaped provider names are now never taken for a cloud.
- FOCUS 1.5 (December 2026): files carrying its new columns (`AllocatedServiceName`, `PrincipalId`,
  `CredentialId`, `RequesterDetails`) are labeled 1.5 instead of 1.4, and a delivery with every 1.5 column
  reconciles in CI.
- `redact` no longer stops on official FOCUS columns. Twelve, added from FOCUS 1.1 to 1.5, were missing
  from its registry, so a full FOCUS export from 1.1 onward needed `--drop-unclassified`. `PrincipalId`,
  `CredentialId`, `AllocatedResourceId` and `AllocatedResourceName` now receive aliases, `AllocatedTags`
  is handled like `Tags`, and the free-form JSON columns `RequesterDetails`, `AllocatedMethodDetails` and
  `CommitmentProgramEligibilityDetails` are dropped.
- `redact` accepts a FOCUS 1.5 consumption currency (a provider unit such as platform credits) in
  `PricingCurrency`; it stopped with "unreadable structured value in pricing_currency". The unit receives an
  alias, and national currency codes are still published as they are.
- A FOCUS SKU Price (new in 1.5, preview), Contract Commitment or Invoice Detail file is named as that
  dataset, with a pointer to the Cost and Usage export, instead of "Unrecognized billing format".
- The bundled FOCUS 1.2 sample (and `cloudleak demo`) is now valid FOCUS. The FinOps Foundation's
  `focus-validator` failed it on 32 rules: it lacked the mandatory `PricingQuantity` and `PricingUnit`
  columns and filled `ConsumedQuantity` on purchase and unused-commitment rows, where the spec requires
  null. CloudLeak's FOCUS tests had therefore never seen a spec-conformant unused commitment row; they
  now do, with unchanged totals. A CI job now runs `focus-validator` on the generated sample, so it
  cannot drift out of the spec again.
- Python 3.14 and 3.15 are tested in CI and declared in the package classifiers. CI also runs weekly on
  main, so a new DuckDB release is tested before users hit it.

## 0.2.0 (2026-12-20)

### Upgrade notes

These changes can alter an exit code or a parsed output for existing users:

- A timestamp with a non-UTC offset or a named time zone now exits 2 instead of being converted.
- A billing period start on the last day of a month at a time other than 00:00 UTC (a local midnight
  converted to UTC, such as 2026-09-30T18:30:00Z) now exits 2 instead of assigning the previous month.
- Without a provider manifest, `CL-ING-003` is now a WARN. `--fail-on warn` therefore exits 1 for
  manifest-less deliveries; use `--fail-on fail` (the default) to keep exit 0, or supply the manifest.
- Report periods gain `completeness` and `completeness_reason`; findings CSV gains a trailing
  `period_completeness` column and variance CSV a trailing `completeness` column. Markdown no longer wraps
  resource IDs in code spans.
- `reconcile` exits 2 when a manifest partition is missing (0.1.0 could report a finalized match).
- Building the container image locally needs a wheel in `dist/` first (`python -m build --wheel`).
- The GitHub Action example pins a release tag. `@main` runs unreleased code.

### Changes

- Timestamps with a non-UTC offset or a named time zone stop the run with exit 2, naming the file, column and a
  sample value. They were previously converted to UTC, which could move a whole FOCUS file into the previous
  billing month. Only these zones are accepted, matched exactly: `Z`, `UTC`, `Etc/UTC`, `GMT` and zero
  offsets such as `+00:00` (a value ending in `NZ`, New Zealand time, is refused).
- Billing period starts (AWS, Azure and FOCUS; CSV and Parquet, including TIMESTAMPTZ) must begin at 00:00 UTC
  on the first day. A start on a month's last day at another time exits 2, naming the file, column and value.
  Other non-midnight starts keep the month of their UTC date and are reported as `CL-ING-006` INFO: Google-style
  FOCUS views use Los Angeles time, so 07:00 or 08:00 UTC on the 1st is the right month.
- Finality and completeness are reported separately. Every period carries `completeness` (`verified`,
  `unverified` or `incomplete`) next to `finality` in JSON, text, Markdown, HTML, CSV, SARIF and JUnit output.
  Without a provider manifest, `CL-ING-003` is a WARN (it was INFO), and audit, variance and reconcile print
  `WARN completeness unverified`, including next to a reconcile match. The exit code stays 0 by default;
  `--require-complete` on doctor, audit and reconcile exits 1 instead. Reconciliation's `delivery_completeness`
  value `partitions_checked` is now `verified`.
- An input file that changes between hashing and the end of loading (a download or sync still writing, a
  file replaced) stops the run with exit 2. Previously the report could record one file's SHA-256 next
  to totals read from different bytes.
- Export values can no longer inject terminal escape sequences or Markdown links. Each output format has
  one escaping function. Terminal text, Markdown, HTML, CSV and JUnit show control characters and
  bidirectional overrides visibly (`\x1b`), so a resource ID can no longer clear the screen or forge a
  `MATCH` line. Markdown escapes `[`, `]`, backticks, `|` and `<`; JSON escapes DEL, C1 and bidi controls
  losslessly. Error messages, `resolve` output and the redaction report use the same functions.
- Release pipeline: the full CI matrix runs on the tagged commit before the build. The container job waits
  for the approved PyPI release and builds the image from that attested wheel, after verifying its
  attestation, instead of rebuilding from source. The base image is pinned by digest and Dependabot
  updates it. Building the image locally now needs `python -m build --wheel` first.
- Container: the image now runs Python 3.15 (`python:3.15.3-slim`) instead of 3.12. 0.2.0rc1 shipped on 3.12.
- Release process: [RELEASING.md](RELEASING.md) covers release, verification, rollback and yanking. After a
  release, main moves to the next `.dev0` version, and CI refuses a released version number on any commit
  other than its tag, so an install from main is distinguishable from a release. Each release starts as a
  candidate (`X.Y.ZrcN`), published as a PyPI and GitHub pre-release; 0.2.0rc1 preceded this release.
- Variance and restatement comparisons fail when a delivery has missing partitions, duplicate files or unreadable
  amounts in scope. Financial comparisons also reject substantial overlap across unverified deliveries, and
  reconciliation flags smaller overlaps as inconclusive. Audit reports with failed checks omit the variance bridge.
- Legacy AWS CUR and CUR 2.0 are rejected when they describe the same delivery scope. Azure partitioned exports
  use the cost basis declared in their manifests.
- Variance preserves totals when missing labels coexist with literal service names. Its CSV includes exact bridge
  amounts. Reconciliation reports whether the supplied manifests covered all matched billed sources.
- Doctor reports missing amounts, unsupported decimal scale, and loss of cent precision in Parquet. Invalid native
  billing dates are no longer assigned to a month inferred from usage.
- Invoice comparison stops if the supplied delivery contains duplicate file content on the same cost basis,
  missing manifest partitions, stale deliveries, or a discrepancy in the declared row counts.
- Reconciliation CSV, Markdown and HTML include each invoice comparison and its exact signed residual,
  including amounts accepted within tolerance. Reconciliation CSV now contains comparison rows;
  audit CSV continues to contain findings.

## 0.1.0 (2026-11-23)

CloudLeak is rebuilt as an offline command-line tool. The earlier Next.js upload UI and FastAPI job
server are retired (preserved in history at `489fbff`): a local tool should not need a web server, API
keys or a 20 MiB upload cap.

### Added
- `cloudleak doctor`: 30 data-quality, finality, accounting and FOCUS conformance-gap checks with stable
  IDs; text, JSON, JUnit XML, SARIF and Markdown output.
- `cloudleak audit`: single-file offline HTML brief plus JSON, Markdown, CSV and SARIF.
- `cloudleak variance`: exact month-over-month bridge (new, discontinued, volume, rate, credits, tax,
  purchases, adjustments) with per-day normalization for unequal coverage.
- `cloudleak reconcile`: exact invoice reconciliation by invoice ID or period, with tolerance.
- `cloudleak diff`: restatement diff between two deliveries of the same period.
- `cloudleak redact` / `resolve`: keyed pseudonymization with a column registry and a residual-identifier
  gate; fail-closed.
- `cloudleak demo`, `checks`, `rules`, `schema`.
- Adapters for AWS CUR legacy and 2.0, Azure Cost Management actual and amortized, GCP standard and
  detailed usage costs, and FOCUS Cost and Usage. Tests include synthetic FOCUS 1.0 through 1.4 headers.
- `cloudleak.finding.v1` evidence contract with an L1-L5 ladder and a Level-2 ceiling for billing data.
- Eight Level-2 billing-signature rules (idle IPv4, NAT processing, cross-zone transfer, log ingestion,
  snapshots, unused commitments, gp2 volumes, extended support).
- DuckDB engine: DECIMAL amounts, a configurable DuckDB memory budget with disk spill, file-access sandbox, no
  extension downloads.
- GitHub Action, Dockerfile, CI on Linux/macOS/Windows and Python 3.10-3.13, trusted-publishing release
  workflow with SBOM and provenance attestations.

### Fixed (adversarial audit before first release)
- A re-delivered month (two Azure export runs, two downloads of one AWS period) doubled totals with only a
  warning. Doctor now fails when at least half of a file reappears in another (CL-ACC-006).
- Manifest checks matched files by name only, so an older AWS CUR assembly or Azure export run beside the
  current one passed and doubled totals. Files are now matched on their run folder; stale files and two
  deliveries of the same export and period fail (CL-ING-003).
- A provider or billing account missing from one month was narrated as "discontinued spend". It is now an
  export gap: a separate bridge driver, no percentage change, a warning in the narrative, and a new check
  (CL-ACC-008).
- GCP BigQuery Parquet exports (nested STRUCT columns) were rejected as unrecognized. Structs are flattened.
- Redaction leaked: an ARN's resource name survived when the account ID inside it was replaced first; tag
  values written into free text were not scrubbed; matching was case-sensitive; AWS FOCUS
  `x_CostCategories` passed as a safe column. All fixed, with tests.
- Redaction took ~36 s per 10,000 rows (a regex alternation over every identifier). It now uses a token
  index: 10k rows in ~1.6 s, 1M rows in ~2 minutes. The residual scan streams instead of loading files.
- Real Azure EA, GCP and FOCUS column sets no longer stop redaction on unclassified columns (`PartNumber`,
  `project.ancestors`, `adjustment_info.mode`).
- Header-only inputs passed the doctor; they now fail. Filesystem errors print the path instead of
  "internal error".
- Reconciling a period that spans several invoices (AWS and AWS Marketplace) now lists each invoice, and no
  longer suggests missing tax when the export is higher than the invoice.
- Azure actual/amortized detection matched substrings (`contractual`); it now matches whole words.
- Concurrent first runs of `redact` could race creating the key; the key is now published atomically.
- Reports no longer present an account name as a resource owner.

### Changed
- License changed from MIT to Apache-2.0 (see NOTICE).
- PyPI distribution name is `cloudleak-cli` (the name `cloudleak` belongs to an unrelated project).

### Removed
- Web UI, HTTP API, API keys, job queue, pandas dependency.
- Disk-capacity, generic public-IP, load-balancer and premium-storage "review candidates": billing data
  cannot distinguish them from legitimate production use.
