# Partial invoice import: reconciliation and recovery review

A balanced conversion is proof of local source-to-candidate integrity, not proof of posting. For example, if a spreadsheet import stops partway through, resubmitting the whole batch could duplicate an invoice that is already present. Use this manual review procedure in an authorized test company before considering any production action. This is an operator checklist, not an implemented retry or target connector.

## Reproduce the local evidence

From the repository root, with Python 3.10+ and fresh output directories:

```sh
python -m iif_converter.demo --out partial-demo
python -m iif_converter partial-demo/clean.iif --out partial-review --adapter quickbooks-online --config partial-demo/quickbooks-online-demo.json
```

The generated candidate file `partial-review/qbo-invoice-candidate-001.csv` contains two invoices with three detail rows: `0007` has two lines and `0008` has one. Inspect `destination-lineage.csv` for the source invoice/split references and mapped customer and item. `destination-manifest.json` records the local reconciliation status. Preserve the entire generated review directory separately from any subsequent attempt; keep leading zeros, dates and exact amounts intact. All amounts are generated locally and must remain private.

## Evidence to collect after an interrupted attempt

- Original approved candidate, corresponding manifest and lineage, mapping version, import attempt reference/time, and target company identity. Do not regenerate over the evidence or treat a new mapping as the original.
- From an authorized target readback, record the company, capture time after the attempt has finished, scope and filters, pagination/completeness, stable target transaction/customer IDs, textual invoice number, dates, currency, status, and complete item/account/description and exact amount details. Confirm the mapped target customer and item/account identities against the approved crosswalk; identical display names alone are insufficient.
- Verify coverage includes existing, changed, voided and otherwise conflicting records; an open-invoice-only report, incomplete detail export or filtered subset cannot establish absence. If the target is still processing, stale, wrong-company, or coverage cannot be established, stop the review until corrected.
- Compare whole documents, including the multiplicity of repeated lines. An aggregate total, matching date or matching amount alone cannot establish an exact match. Keep a private exception log with a reviewer and the evidence reference for each intended invoice.

## Fictional recovery decision table

Assume the target readback is a fictional example constructed from the local candidate, not a result from an actual QuickBooks account. Apply these decisions independently for each approved invoice; there is no automatic upload or retry output.

| Observation | Review disposition |
|---|---|
| `0007` exists exactly once in the intended company, with the verified customer, complete matching details and confirmed active posted status | Present; exclude from any new import review. |
| `0008` is absent from a complete, fresh, relevant target snapshot with no conflicting identity | Missing candidate for human review only; not authorization to import. |
| `7` appears where `0007` is expected | Ambiguous; stop and resolve the textual-identity difference. |
| Matching number but different customer, date, currency or detail | Conflict; investigate before any retry. |
| More than one plausible match, even if identical in total | Duplicate/ambiguous; investigate. |
| An apparently matching invoice is voided, or target status cannot be established | Not confirmed posted; investigate, do not retry. |
| Snapshot is from the wrong company, stale, filtered or missing line detail | Inadequate evidence; stop. |

Even if only `0008` remains a missing candidate, this converter does not produce a filtered retry file or verify that a destination supports retrying safely. The responsible reviewer must resolve exceptions, recheck the current import eligibility, mapping and pending target activity, and approve any separately prepared whole-document candidate and its reconciliation. Obtain a new complete readback after any authorized test attempt and compare per document as well as in aggregate. Retain the prior evidence and approval trail.

Intuit's [US invoice import instructions](https://quickbooks.intuit.com/learn-support/en-us/help-article/import-export-data-files/import-multiple-invoices/L7E9Xrd8l_US_en_US) distinguish successful and failed invoices and exclude this spreadsheet path when sales tax is configured. Do not bypass that prerequisite when recovering a batch. The review procedure also does not establish payment allocation: an invoice present in the target is not proof of settlement. In particular, [Intuit's Desktop IIF guide](https://quickbooks.intuit.com/learn-support/en-us/help-article/import-export-data-files/export-import-edit-iif-files/L56LT9Z0Q_US_en_US) describes the separate linking step for invoices and receipts. Payment matching, live posting and automated recovery remain outside this converter's scope.

AI-assisted documentation maintenance. The local reproduction uses the existing synthetic demo; the target scenarios are manual review examples, not live integration tests.
