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
| rules, findings | not started | Evidence, grouping and financial claims |
| report, render/__init__, formats, html, schemas/__init__, both JSON schemas | not started | Consumers, serialization |
| fixtures, scripts/benchmark.py | not started | Generation and benchmark correctness |
| tests, samples, docs, pyproject.toml, Dockerfile, action.yml, .github/workflows | in progress | Build, CI and contracts |

## Baseline and verification

Running the full branch coverage suite, Ruff, mypy in default and strict modes, Bandit, pip-audit,
package build and CLI checks. History review identified recurring corrections in source discovery,
invoice scopes, doctor checks and rendering.

## Findings and fixes

Reproductions under investigation. No code changes yet.
