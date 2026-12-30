# IIF Transaction Converter

**Verification:** 59/59 local automated tests passed; the initial private GitHub Actions workflow completed successfully. Check Actions for the current workflow status.

[Design & code walkthrough](docs/PROJECT_GUIDE.md) · [Public-source validation](docs/PUBLIC_VALIDATION.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md)

A local accounting-data utility for validating and converting ordinary accounts-receivable invoices and accounts-payable bills from Intuit Interchange Format (IIF) into normalized review CSVs and destination-specific mappings. The initial destination adapter targets the documented US QuickBooks Online invoice spreadsheet workflow, with a configurable expense-bill review mapper. It is built to add other accounting-system adapters without rewriting source validation.

**Portfolio demonstration.** No employer data, fixed monetary examples, credentials, or generated financial reports are committed. Original fictional inputs are generated locally on demand. All processing is offline; no accounting platform is contacted or modified.

## Install locally (v1.1.0)

Python 3.10+; the core has no third-party runtime dependencies. A source checkout or owner-authorized source archive is required. These packages are not published to a public package registry.

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell instead: .venv\Scripts\Activate.ps1
python -m pip install .
iif-converter-demo --out demo
iif-converter demo/clean.iif --out review-clean --adapter quickbooks-online --config demo/quickbooks-online-demo.json
```

Run installed commands from a private working directory; they do not require a source checkout after installation. The original source-based commands below remain supported. See [developer reproduction and backup guide](docs/DEVELOPMENT.md) for wheel/source builds, private config, data backup and restoration.

## Why this exists

An import can appear to succeed even when a header and split lines fail to reconcile, invoice identifiers lose leading zeros, dimensions are dropped, or duplicate records survive. This utility tests those controls before mapping anything to a destination. It preserves each document and line's source identity and reports exceptions without changing source data.

```mermaid
flowchart LR
  A[Local IIF file] --> B[Parse and validate complete documents]
  B -->|Accepted| C[Canonical accounting model]
  B -->|Rejected| D[Source errors]
  C --> E[Canonical review CSVs]
  C -->|Adapter contract| F[QuickBooks Online mapper]
  F --> G[Invoice candidate batches and bill review]
  F --> H[Destination errors]
  G --> I[Lineage and control reconciliation]
  H --> I
  D --> I
  E --> I
  I --> J[Human review, mapping and authorized test]
```

## Quick start

Requires **Python 3.10+**. No third-party dependencies. Run these from the project directory:

```sh
python -m iif_converter.demo --out demo
python -m iif_converter demo/clean.iif --out review-clean --adapter quickbooks-online --config demo/quickbooks-online-demo.json
python -m iif_converter demo/mixed-errors.iif --out review-errors --adapter quickbooks-online --config demo/quickbooks-online-demo.json
python -m unittest discover -s tests -v
```

The mixed run intentionally exits `2`; this demonstrates that source-review failures prevent destination candidates. Inputs and output CSVs are generated and stored locally. Console summaries show document/line counts and control status without monetary values by default. For private research only, the generated files contain exact local financial details and `--show-amounts` enables monetary totals in console output. **Do not commit generated inputs, reports, or real data.** The output and demo directories must be new, so a prior review is not overwritten. On Windows, use `py -3` if `python` is unavailable.

The canonical converter works independently of any destination (remove `--adapter` and `--config` from the command). For alternate test data, choose a new `--seed` on the generator; the same seed deterministically reconstructs the same fictional examples.

### Demonstration outcomes, without financial figures

| Generated fixture | Source documents | Accepted | Rejected | Destination behavior |
|---|---:|---:|---:|---|
| Clean | 4 | 4 | 0 | 2 invoice candidates, 2 bill-review documents; each has 3 detail lines overall |
| Mixed | 5 | 1 | 4 | No destination candidate files; error report identifies imbalance, duplicates, and explicit tax |

The first clean invoice number is `0007`; the leading zero survives every output. Tests assert source totals equal accepted detail sums and mapped target totals, without embedding sample amounts. The tests replay generated files, compare deterministic outputs byte-for-byte, check CLI exit codes, and validate complete destination-row lineage.

## What it does

- Header-driven parsing of `!TRNS`, `!SPL`, `!ENDTRNS` with explicit validation of each transaction block.
- Exact-cent accounting, control-account signs and balancing, real calendar dates, due dates, duplicate IDs, and document/type/party consistency.
- Whole-document error isolation: no partial invoice/bill; no inferred corrections or silent rounding. Formula-leading text and populated unsupported metadata are rejected.
- Canonical review for invoice and bill lines, with source/control account, header and line dimensions, and line provenance preserved.
- US QuickBooks Online first: configurable customer/item mappings, documented required invoice fields, conservative whole-invoice batching, fail-closed handling of sales-tax settings, missing mappings and class/header-memo loss.
- Configurable bill **review** headers plus vendor/expense-account mappings; missing dimensions and collapsed duplicate target bills block export. This is **not** a verified native bill template.
- Destination lineage identifies each candidate CSV file/row and exact source document/split. A manifest independently reconciles source/document dispositions, emitted rows, and control totals.

| Output | Purpose |
|---|---|
| `invoices.csv`, `bills.csv` | Canonical accepted detail rows. Sum `line_amount`, not repeated `document_total`. |
| `errors.csv`, `summary.json` | Source exceptions and local control totals. |
| `qbo-invoice-candidate-*.csv` | US invoice mapping candidates, one or more whole-document batches. Generated only when eligible. |
| `qbo-bills-review.csv` | User-configured account-based bill review, when supported mapping is complete. |
| `destination-lineage.csv`, `destination-errors.csv`, `destination-manifest.json` | Target row provenance, exceptions, and reconciled local control totals. |

Exit codes: `0` clean source and any selected destination mapping; `2` review required (canonical accepted documents may still exist); `1` fatal configuration, input, or filesystem failure. A safe local output is not evidence of a successful import or accurate target posting.

## Destination and product scope

The converter does **not** call QuickBooks or other platforms. The QuickBooks US invoice importer requires account eligibility, mapping and review; the documented workflow excludes invoices when sales tax is configured. Intuit limits bill import availability in the US by subscription tier. The project does not infer the user's settings, plan, tax treatment, customer/item existence, or target GL mappings. An explicit configuration documents *user-verified* settings and mappings; the fictional demo config is not evidence of an actual account. Use an account-specific sample file and authorized test company before any live action.

Only ordinary tax-free, single-currency, amount-based invoice and expense-bill source documents are supported. No credits, discounts, payments, inventory quantities/rates, tax determination, multicurrency, customer/item-list imports, payment links, live API posting, or reconstruction of unsupported records. Populated unknown fields are rejected instead of silently discarded. Invoice classes and header memo are kept in canonical review and block the destination candidate because the supported mapping does not establish faithful target representation.

[Adapter contract, QuickBooks configuration, and future-system roadmap](docs/ADAPTERS.md) explain the exact implementation and boundaries. [Input schema and validation](docs/INPUT.md) explains the accepted IIF subset.

[Partial invoice import review](docs/PARTIAL_IMPORT_REVIEW.md) shows how to reconcile a fictional interrupted batch without mistaking balanced local output for target posting or retry authorization.

## Development

`iif_converter/core.py` contains parsing, normalized records and local export. `iif_converter/adapters.py` holds the destination protocol and QBO adapter. `iif_converter/demo.py` generates the fictional inputs/configuration locally. The test suite includes unit, batching, reconciliation, schema and subprocess end-to-end checks. Local Python 3.12 tests pass; a CI matrix is configured for Python 3.10–3.12, with the initial private hosted run passing.

Useful feedback and reproducible issue reports are welcome. Keep all financial records, credentials, employer information and generated reports out of contributions.
