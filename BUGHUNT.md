# CloudLeak bug hunt · 14 December 2026

Base `d3db102` on main. The initial audit tested `9ae5ccc` on `audit/bughunt-dec14`.
All billing inputs are synthetic.

**All 15 confirmed defects have fixes.** The approved redaction policy now rejects
floating-point Parquet billed amounts and credits. For older CSV bundles created
from Parquet, compare invoices against the original exports. The data lost by
previous conversions cannot be recovered from those CSVs.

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

Done means the named paths were traced and exercised or checked against their consumers.
The coverage report lists unexecuted lines and branches. It measures the test process,
so the separate CLI and installed wheel runs do not contribute to it.

| Module paths within src/cloudleak unless noted | Status | Scope and evidence |
|---|---|---|
| `__init__`, `__main__`, `_version`, `cli`, `errors` | done | Python and console dispatch, option validation, status codes, installed wheel and CLI tests |
| `sources`, `engine`, `money` | done | File selection, manifests, gzip, Parquet, exact amounts and UTC. Ingest, literal export and precision tests |
| `providers/__init__`, `base`, `aws`, `azure`, `focus`, `gcp` | done | Detection, aliases, fallback ordering, cost and usage expressions. Export shape and quantity tests |
| `doctor`, `reconcile` | done | Scope, delivery, finality, validation and tolerance. Delivery, invoice and doctor tests |
| `publication`, `redact` | done | POSIX report staging, rollback, keys, output permissions and round trips. Operational integrity, redaction and precision tests |
| `analysis`, `diff`, `variance` | done | Aggregates, period selection, deltas, units and attribution. Variance, diff and report decision tests |
| `rules`, `findings` | done | Evidence grouping, labels and printed commands. Finding and grouped-quantity tests |
| `report`, `render/__init__`, `render/formats`, `render/html`, `schemas/__init__`, `schemas/{finding,report}.v1.schema.json` | done | JSON contract, HTML, text, Markdown, CSV, SARIF and JUnit consumers. Formatting, schema and report tests |
| `fixtures`, `scripts/benchmark.py` | done | Re-generated bundled samples, compared contents, ran quoted paths and 500-row smoke |
| `tests/`, `samples/`, `pyproject.toml`, `Dockerfile` | done | Complete Linux suite, package builds, dependency checks, read-only offline container |
| README, docs, `action.yml`, `.github/workflows/{ci,release}.yml` | in progress | Configuration and trust-boundary review, CI quickstart run locally. Hosted jobs and publishing UNVERIFIED |
| Windows locking and macOS-specific paths | not started | Platform execution UNVERIFIED |

No service authentication endpoints, database migrations, infrastructure mutation or tenant
authorization flows are part of the runtime. This audit used Python 3.12 on Linux. Other Python
versions, 10–50 GB trials, third-party cloud data and real operator adoption are UNVERIFIED.
The synthetic benchmark only checks that both commands complete.

## Baseline environment

Python 3.12.14 with DuckDB 2.0.1. Baseline 298 passed with 90% branch-aware coverage.
Ruff, compileall, uv pip check, uv build (sdist and wheel), both CLI entry points,
sample regeneration and the 500-row benchmark passed. pip-audit found no known vulnerability
for the installed DuckDB. Default mypy reported 52 diagnostics, strict 261. Bandit reported
35 leads. These were pre-existing diagnostics. History review
identified recurring corrections in source discovery, scope selection and rendering.
The Docker build initially failed PyPI certificate verification inside pip. A temporary
BuildKit CA mount allowed the build to complete. A read-only container audit passed with networking off and a readable copy
of the synthetic samples. The Dockerfile in the repository is unchanged.

## Findings and fixes

Line references use `d3db102`. Source paths are relative to `src/cloudleak/`, scripts are relative
to the repository and tests are under `tests/`. File names in the evidence bundle map to the
per-fix commits in the verification table. The tests preceded the fixes.

| ID | Severity and location | Trigger and observed failure | Correction and test |
|---|---|---|---|
| 1 | Critical · engine.py:326,331,347 | Under line_item_unblended_cost=99.00 a $10 row became $99. Under bill_invoice_id=SYN-2 a blank invoice ID produced a finalized match. | Disable implicit Hive columns for CSV, gzip, and both Parquet reads. Six cases in test_literal_exports.py. |
| 2 | Critical · doctor.py:683, sources.py:208,212,241 | $10 and $9 revisions of the same July export in different parent folders produced $19. AWS legacy CUR and Data Exports returned MATCH, Azure returned NOT_CONCLUSIVE. All exited 0 instead of rejecting overlapping deliveries. | Group known export identities across local roots. Keep unnamed exports scoped locally and Azure daily starts separate. Three failing cases and three controls in test_delivery_revisions.py. |
| 3 | Critical · redact.py:342,347,355–357,460,629 | Blank AWS invoice or payer IDs were aliased as evidence, turning inconclusive comparisons into matches. Padded DiscountedUsage changed effective cost from $2.75 to $10, a blank reservation ARN changed a $10 fee to zero, and tabs in distinct IDs were collapsed. | Apply the same DuckDB trim as the adapters in both directions. Preserve legacy opaque tag lookup. Seven red cases plus one compatibility check in test_redaction_padding.py. |
| 4 | Critical · providers/focus.py:122–123, providers/gcp.py:123–124 | Independent fallbacks combined quantities and unrelated units. Doubling same-rate usage from $10 to $20 produced a $20,470 volume driver and −$20,460 rate driver on GCP. | Choose complete measurement pairs together. Four cases in test_quantity_pairs.py verify volume +$10, rate zero and missing-unit cases. |
| 5 | Critical · doctor.py:471,553,560 | Azure $70 billed and $40 amortized became $110 untagged. Resource coverage became 45% instead of 30% billed and 60% amortized. Negative usage and unknown charges mixed bases, the latter also summed dollars and euros. | Partition four metrics by provider, currency and basis. Four failures reproduced and corrected in test_quality_scope.py. |
| 6 | Critical · variance.py:183,191 | With June–September totals of $10/$20/$30/$40, selecting July alone used August as base, showing −$10 instead of +$10. On two inputs it used September. | Infer the latest preceding base period on the base side. If none, ask for an explicit base. Explicit reverse comparisons still work. Five cases in test_variance_period_choice.py. |
| 7 | Critical · providers/focus.py:118–119, providers/gcp.py:119–120, variance.py:230–242, doctor.py:208 | A $10 → $25 FOCUS or GCP SKU swap with identical text became $15 of rate. Renaming one SKU had the inverse effect. Two distinct $10 FOCUS SKUs in different files failed the overlap check. | Use IDs for variance where available and keep descriptions for signatures. Retain the FOCUS ID in overlap evidence. Five failures and one control in test_variance_sku_identity.py. |
| 8 | High · rules.py:346 | Two GCP NAT rows with 1 GiB and 1,073,741,824 bytes produced 1,073,741,825 GiB. A missing quantity or unit also produced an unsupported total. | Require complete comparable units before summing groups. Preserve cost and individual observations. Three failures and one control in test_signature_quantities.py. |
| 9 | High · render/html.py:232–234,304–309 and render/formats.py:157–164 | For a $10 NAT row, doctor, reconcile and variance HTML claimed no matches. Markdown showed an empty signature table. Only audit ran the rules and found the charge. | Mark these checks unevaluated outside audit. Retain invoice differences. Three failures and an audit control in test_signature_reports.py. |
| 14 | High · variance.py:233,301,343 | A $14 group with one known quantity of 2 and one missing quantity was correctly classified as unquantified but still showed 2 as the total. Same failure for a coverage gap. | Gate both reported quantities on completeness and retain the known opposite side. Both test_variance_partial_quantity.py cases passed. |
| 10 | Medium · cli.py:218–219 | On a $10 AWS invoice, --provider AWS or a space-padded Aws returned no rows and exit 1. The invoice CSV already normalized provider names. | Trim and lowercase the CLI selector, rejecting explicit blanks. Three cases in test_reconcile_provider_selector.py. |
| 11 | Medium · doctor.py:535–542 | A February GCP invoice with $10 January usage and $20 March usage reported $30 used earlier. | Group and label earlier and later usage independently. Keep February as the invoice month. test_doctor_usage_timing.py. |
| 12 | Medium · render/formats.py:255–266 | A vertical tab in a payer ID produced exit 0 and malformed JUnit XML. Control characters in messages and remediation had the same effect. | Encode XML 1.0 forbidden characters as visible escapes after markup generation. Both test_junit_controls.py cases parse the result. |
| 13 | Medium · scripts/benchmark.py:54 | Writing one synthetic row under Ann's results raised an unterminated string literal from COPY. | Use the existing SQL string quoting helper. test_benchmark_path.py passed on DuckDB 1.3.0 and 2.0.1 and both benchmark subprocesses returned 0. |

## Finding 15 · critical · precision loss during redaction

Critical · redact.py:457–463, engine.py:213–240, reconcile.py:182,224–225,277.
Redacting Parquet to a text CSV removes the binary precision evidence used in invoice reconciliation.
On a synthetic AWS export with DOUBLE 10.01, the original said not_conclusive, but the CSV said match.
For 9007199254740993 stored as DOUBLE 9007199254740992, comparison to 9007199254740992 returned
exit 2 on the original and match on the shared CSV. The expected outcome is never stronger than
the source. The original reproduction is `parquet-precision.py` in the initial evidence archive.

The approved fix checks the same row-level precision evidence used by reconciliation,
including GCP credit amounts. It checks all input rows before creating a key or staging a
bundle. An approximate billed amount stops the whole batch with exit 2 even with `--force`
and `--drop-unclassified`. An existing ZIP stays intact. Exact decimal bills with
floating-point usage remain supported. Neither the bundle format nor reconciliation changed.

In `tests/test_redaction_precision.py`, four cases incorrectly succeeded before the change.
The decimal control passed. All five passed after the change on DuckDB 1.3.0, 1.3.2 and 2.0.1.
Replaying the two original examples now returns exit 2 from redaction in both cases.

## Initial verification record

| Check | d3db102 | 9ae5ccc |
|---|---|---|
| Python 3.12.14, DuckDB 2.0.1, pytest with branch coverage | 298 passed, 90% | 354 passed, 91% |
| 56 added cases replayed against each tree | 49 failed, 7 controls passed | 56 passed |
| Ruff, compileall, uv pip check | passed | passed |
| Default mypy | 52 errors in 8 files | 52 errors in 8 files |
| Strict mypy | 261 errors in 17 files | 261 errors in 17 files |
| Bandit | 35 alerts | 35 alerts |
| pip-audit of DuckDB 2.0.1, the sole runtime dependency | no known advisory returned | no known advisory returned |
| Wheel, sdist, sample comparison, offline container, 500-row synthetic benchmark | passed | passed |

The baseline pip-audit invocation first hit a read-only home cache. It completed with a writable
cache. Both mypy modes still fail. Their diagnostic text and multiplicity by file, ignoring line
numbers, are unchanged. Bandit counts by rule, file, message and severity also match. The scan
reported 29 SQL construction sites, two constants in the renderer, two subprocess alerts in the
benchmark, synthetic randomness and XML escaping. None of these counts alone establish a defect.
The quoted-path benchmark failure was reproduced separately. Development packages and the full
transitive build environment were outside the runtime dependency check.

The built wheel was installed in an empty virtual environment with the source checkout off
PYTHONPATH. The demo wrote HTML. The sample invoice CSV returned its expected difference exit 1.
The individual sample invoice with a $0.01 tolerance matched at 27206.8066200011 versus
27206.81 USD. Doctor and variance completed, and the variance HTML was nonempty.

### Per-fix verification

Each snapshot used the complete test suite present in that commit and a clean source tree
on PYTHONPATH. These runs include the minimum declared DuckDB version 1.3.0. Ruff passed,
default mypy returned 52 diagnostics and strict mypy returned 261 at every step. The three
reruns below used the same revision and engine with fewer concurrent jobs. Logs include
the initial timing failures.

| Finding | Commit | DuckDB | Tests passed |
|---|---|---|---|
| 1 | `ad1df81` | 2.0.1 | 304 |
| 3 | `461b6bd` | 2.0.1 | 312 |
| 4 | `0f734b4` | 2.0.1 | 316 |
| 5 | `3503951` | 2.0.1 | 320 (rerun) |
| 2 | `72d366f` | 2.0.1 | 326 |
| 6 | `c3bedf5` | 1.3.0 | 331 |
| 7 | `ee71027` | 1.3.0 | 337 |
| 8 | `4e86f06` | 1.3.0 | 341 (rerun) |
| 9 | `2d15e6a` | 1.3.0 | 345 (rerun) |
| 10 | `536f331` | 1.3.0 | 348 |
| 11 | `22bf209` | 1.3.0 | 349 |
| 12 | `5ee89fb` | 1.3.0 | 351 |
| 13 | `e41d24b` | 1.3.0 | 352 |
| 14 | `9ae5ccc` | 2.0.1 | 354 |

### Reproduction

Use the audit branch with the development dependencies, coverage, mypy, Bandit, pip-audit and
uv installed. From a clean checkout, run these commands separately. The evidence archive
contains the list of new test paths in `checks/regressions.txt`.

```sh
python -m coverage run --branch --source=cloudleak -m pytest -o addopts='' -q
python -m coverage report -m
ruff check src tests scripts
mypy --no-incremental src
mypy --strict --no-incremental src
bandit -r src scripts -f json
python -m compileall -q src scripts
uv pip check
uv build
printf 'duckdb==2.0.1\n' > /tmp/cloudleak-runtime.txt
pip-audit --no-deps --disable-pip -r /tmp/cloudleak-runtime.txt
python scripts/benchmark.py --rows 500 --out /tmp/cloudleak-check-500
```

The baseline replay copied only the 14 new test modules into a clean archive of d3db102 and ran
them with that archive's `src` on PYTHONPATH. The original tests are unchanged.
The 56 cases also passed on DuckDB 1.3.2, the version pinned by CI's oldest-DuckDB job. To replay the
original precision defect, run `PYTHONPATH=src:. python /path/to/parquet-precision.py` on Linux in the checkout.

## Residual uncertainty and design recommendations

The 15-second synthetic redaction test at `tests/test_audit_regressions.py:152` exceeded its
limit in three concurrent intermediate runs. Timings were 17.85 s on 3503951, 17.57 s on
4e86f06 and 15.62 s on 2d15e6a. The threshold and test code were left intact. The baseline and
initial audit coverage runs passed. CPU contention is a suspected cause. A controlled comparison
using the same revision at different worker counts and recording CPU usage would distinguish
contention from a persistent slowdown. The other UNVERIFIED items above describe test boundaries.

### Structural changes to consider separately

- Carry source precision through every conversion, including detached CSV files. Specify how
  older bundles without precision metadata should be treated before versioning a format.
- Define the identity of a charge, an export revision and a comparable measurement once.
  Invariant tests should check that moving, splitting or pseudonymizing a delivery preserves
  its totals and never strengthens the invoice evidence.
- Record which analyses ran in the report contract so all renderers can distinguish a skipped
  check from an evaluated check with zero results.
