# IIF Transaction Converter | Design and code walkthrough

[Project overview and quick start](../README.md) · [Contributing](../CONTRIBUTING.md) · [Security and private data](../SECURITY.md)

## Business problem

Move legacy accounting documents into inspectable, consistent review formats without losing invoice identity, traceable detail, or accounting balance. Useful when preparing an AP/AR migration or validating batches before a software transition.

## System design

```mermaid
flowchart LR
  A["IIF transaction blocks"] --> B["Strict parser / validator"]
  B -->|Valid| C["Canonical invoice and bill model"]
  B -->|Invalid| H["Exception report"]
  C --> D["Canonical CSV review"]
  C --> E["Destination adapter contract"]
  E --> F["QuickBooks invoice candidates"]
  E --> G["Configurable bill review"]
  F --> I["Lineage + controls"]
  G --> I
  D --> I
  H --> I
  I --> J["Human review"]
```

The diagram shows implemented local data flows, not a claim that all external actions are connected. Offline source validation and destination preview. No raw live import, payment action, inventory, tax or multicurrency claim.

## Code map

| File or directory | Responsibility |
| --- | --- |
| [iif_converter/core.py](../iif_converter/core.py) | Parsing and canonical record model; exact-cent validation, document-level disposition and local exports. |
| [iif_converter/adapters.py](../iif_converter/adapters.py) | Destination boundary, QuickBooks Online invoice batches, configurable bill review and target-level controls. |
| [iif_converter/__main__.py](../iif_converter/__main__.py) | Command-line interface and exit statuses. |
| [iif_converter/demo.py](../iif_converter/demo.py) | Local synthetic data and configuration generator. |
| [tests/test_converter.py](../tests/test_converter.py) | Parser, balance, metadata and lineage regression controls. |
| [tests/test_adapters.py](../tests/test_adapters.py) | Mapping, batching, output reconciliations and negative cases. |
| [docs/INPUT.md](../docs/INPUT.md) | Source schema and supported subset. |
| [docs/ADAPTERS.md](../docs/ADAPTERS.md) | Configuration contract and destination roadmap. |

## Design decisions

| Decision | Reason |
| --- | --- |
| Canonical model before mapping | A source validator can be reused for future adapters; invalid source documents cannot create target candidates. |
| Exact decimal values, no automatic rounding | Header/split reconciliation must agree and identifiers must survive conversion. |
| Reject ambiguous fields | The converter reports unsupported populated metadata instead of silently discarding it. |
| Separate candidate vs review outputs | The US invoice path is a candidate; the bill path is explicitly a configurable review export, not a verified native importer. |

## How to validate

Follow the [reproducible quick start](../README.md) with generated fictional data, then run:

```bash
python -m unittest discover -s tests -v
```

Verified behavior includes:

- Complete source control totals and destination row lineage.
- Clean and intentionally invalid batches; duplicates, date/sign errors, leading-zero IDs and unsupported metadata.
- Source-only and adapter-driven command-line entry points, local deterministic synthetic fixtures.

Use the repository's test workflow to reproduce results; the first private GitHub workflow completed successfully; consult the Actions tab for current status. No fixed financial samples, company data, secrets, private output or certifications are included.

## Next milestones

- Authorized QuickBooks sandbox import and readback against verified plan, tax, product and master-data settings.
- Add Xero, NetSuite and Sage Intacct adapters only after their native contracts and reconciliation checks are verified.

Feedback on correctness, data contracts and clearer documentation is welcome. Do not share confidential data in public issues or pull requests.
