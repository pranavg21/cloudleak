# CloudLeak bug hunt · 14 December 2026

Base d3db102 on main. Reversible audit branch audit/bughunt-dec14. All inputs are synthetic.

## System map

Python 3.10+ console script and module entry point call cli.main. Python callers use doctor_path
and audit_path. Local CSV, gzip, Parquet and provider manifests enter through sources. DuckDB
projects text into UTC, fixed-scale canonical rows. Doctor checks those rows and deliveries.
Analysis, invoice comparison, diff, variance and signatures feed typed findings and reports.
Report writes use staging and directory locks. Redaction uses a private local HMAC key,
a staged CSV or ZIP bundle and a final scan. Resolve reads the original exports again.
DuckDB spill and temporary files live on disk. No application server, remote database, user
accounts, migrations, job queue or scheduler. Printed provider verification commands stay inert.

Trust boundaries include CLI and Python options, paths and links, billing fields and metadata,
invoice CSV, aliases and keys, the filesystem during concurrent writes, output parsers, stdout
and stderr, SOURCE_DATE_EPOCH, NO_COLOR, CLOUDLEAK_MEMORY_LIMIT, CLOUDLEAK_TEMP_DIR and
CLOUDLEAK_DEBUG. Installation, CI and tagged releases depend on external packages, GitHub
Actions, registry credentials and OIDC. Normal billing runs need no cloud login.

## Coverage

Status refers to the listed paths and their tests. Done does not imply every input was exercised.

| Modules under src/cloudleak unless noted | Status | Scope |
|---|---|---|
| __init__, __main__, _version, cli, errors | in progress | Entrypoints, dispatch, input policy, errors |
| sources, engine, money | in progress | Discovery, ingestion, decimal and date conversion |
| providers/__init__, base, aws, azure, focus, gcp | in progress | Detection and source-to-ledger mapping |
| doctor, reconcile | in progress | Scope, delivery identity, invoice comparisons |
| publication, redact | in progress | File integrity, key handling, round trips |
| analysis, diff, variance | in progress | Period scope, attribution and calculations |
| rules, findings | in progress | Evidence, grouping and financial claims |
| report, render/__init__, formats, html, schemas/__init__, both JSON schemas | in progress | Consumers, serialization |
| fixtures, scripts/benchmark.py | in progress | Generation and benchmark correctness |
| tests, samples, docs, pyproject.toml, Dockerfile, action.yml, .github/workflows | in progress | Build, CI and contracts |

## Baseline and verification

Python 3.12.14 with DuckDB 2.0.1. Baseline 298 passed with 90% branch-aware coverage.
Ruff, compileall, uv pip check, uv build (sdist and wheel), both CLI entry points,
sample regeneration and the 500-row benchmark passed. pip-audit found no known vulnerability
for the installed DuckDB. Default mypy reported 52 diagnostics, strict 261. Bandit reported
35 leads. Counts include pre-existing diagnostics, not 35 confirmed bugs. History review
identified recurring corrections in source discovery, scope selection and rendering.
The Docker build failed registry certificate validation locally. A temporary BuildKit CA
mount fixed that. A read-only container audit passed with networking off and a readable copy
of the synthetic samples. Neither workaround changes the repository.

## Findings and fixes

Line references use d3db102. Each new regression was run against the unfixed path first.

| ID | Severity and location | Trigger and observed failure | Correction and test |
|---|---|---|---|
| 1 | Critical · engine.py:326,331,347 | Under line_item_unblended_cost=99.00 a $10 row became $99. Under bill_invoice_id=SYN-2 a blank invoice ID produced a finalized match. | Disable implicit Hive columns for CSV, gzip, and both Parquet reads. Six cases in test_literal_exports.py. |
| 2 | Critical · doctor.py:683 | $10 and $9 revisions of the same July export in different parent folders compared equal to $19. | Group known export identities across local roots. Keep unnamed exports scoped locally and Azure daily starts separate. Three failing cases and three controls in test_delivery_revisions.py. |
| 3 | Critical · redact.py:342,347,355–357,460,629 | Space-only AWS IDs were aliased as evidence and an unissued invoice became finalized. Padded DiscountedUsage changed effective cost from $2.75 to $10, a blank reservation ARN changed a $10 fee to zero, and tabs in distinct IDs were collapsed. | Apply the same DuckDB trim as the adapters in both directions. Preserve legacy opaque tag lookup. Seven red cases plus one compatibility check in test_redaction_padding.py. |
| 4 | Critical · providers/focus.py:122–123, gcp.py:123–124 | Independent fallbacks combined quantities and unrelated units. Doubling same-rate usage from $10 to $20 produced a $20,470 volume driver and −$20,460 rate driver on GCP. | Choose complete measurement pairs together. Four cases in test_quantity_pairs.py verify volume +$10, rate zero and missing-unit cases. |
| 5 | Critical · doctor.py:471,553,560 | Azure $70 billed and $40 amortized became $110 untagged. Negative usage and unknown charges mixed bases, the latter also summed dollars and euros. | Partition four metrics by provider, currency and basis. Four failures reproduced and corrected in test_quality_scope.py. |
| 6 | Critical · variance.py:182–191 | With June–September totals of $10/$20/$30/$40, selecting July alone used August as base, showing −$10 instead of +$10. On two inputs it used September. | Infer the latest preceding base period on the base side. If none, ask for an explicit base. Explicit reverse comparisons still work. Five cases in test_variance_period_choice.py. |
| 7 | Critical · providers/focus.py:118–119, variance.py:230–242, doctor.py:208 | A $10 → $25 FOCUS or GCP SKU swap with identical text became $15 of rate. Renaming one SKU had the inverse effect. Two distinct $10 FOCUS SKUs in different files failed the overlap check. | Use IDs for variance where available and keep descriptions for signatures. Retain the FOCUS ID in overlap evidence. Five failures and one control in test_variance_sku_identity.py. |
| 8 | High · rules.py:346 | Two GCP NAT rows with 1 GiB and 1,073,741,824 bytes produced 1,073,741,825 GiB. A missing quantity or unit also produced an unsupported total. | Require complete comparable units before summing groups. Preserve cost and individual observations. Three failures and one control in test_signature_quantities.py. |
| 9 | High · render/html.py:232–234,304–309 and render/formats.py:157–164 | A $10 NAT input passed to doctor, reconcile or variance showed no signature matches even though only audit ran the rules and found the charge. | Mark these checks unevaluated outside audit. Retain invoice differences. Three failures and an audit control in test_signature_reports.py. |
| 10 | Medium · cli.py:218–219 | On a $10 AWS invoice, --provider AWS or a space-padded Aws returned no rows and exit 1. The invoice CSV already normalized provider names. | Trim and lowercase the CLI selector, rejecting explicit blanks. Three cases in test_reconcile_provider_selector.py. |
| 11 | Medium · doctor.py:534–541 | A February GCP invoice with $10 January usage and $20 March usage reported $30 used earlier. | Group and label earlier and later usage independently. Keep February as the invoice month. test_doctor_usage_timing.py. |
| 12 | Medium · render/formats.py:255–266 | A vertical tab in a payer ID produced exit 0 and malformed JUnit XML. Control characters in messages and remediation had the same effect. | Encode XML 1.0 forbidden characters as visible escapes after markup generation. Both test_junit_controls.py cases parse the result. |
| 13 | Medium · scripts/benchmark.py:54 | Writing one synthetic row under Ann's results raised an unterminated string literal from COPY. | Use the existing SQL string quoting helper. test_benchmark_path.py passed on both supported DuckDB endpoints tested and both benchmark subprocesses returned 0. |
| 14 | High · variance.py:233,301,343 | A $14 group with one known quantity of 2 and one missing quantity was correctly classified as unquantified but still showed 2 as the total. Same failure for a coverage gap. | Gate both reported quantities on completeness and retain the known opposite side. Both test_variance_partial_quantity.py cases passed. |

## Confirmed and pending a product decision

Critical · redact.py:457–463, engine.py:213–240, reconcile.py:182,224–225,277.
Redacting Parquet to a text CSV removes the binary precision evidence used in invoice reconciliation.
On a synthetic AWS export with DOUBLE 10.01, the original said not_conclusive, but the CSV said match.
For 9007199254740993 stored as DOUBLE 9007199254740992, comparison to 9007199254740992 returned
exit 2 on the original and match on the shared CSV. The expected outcome is never stronger than
the source. The reproduction is file-parquet.py in the evidence archive. Until resolved, run invoice
comparisons on the original export. Approval requested to reject floating-point billed values and
credits before redaction publishes anything. A versioned precision marker would require a format
decision. No change to accepted Parquet input or the bundle format was made for this issue.
