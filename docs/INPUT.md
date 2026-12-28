# Supported IIF subset and validation

Input is ASCII or UTF-8 tab-separated text (UTF-8 BOM and CRLF accepted, maximum 25 MB). The supported transaction structure is declared by `!TRNS`, `!SPL`, and `!ENDTRNS`, followed by a `TRNS`, one or more `SPL` records, and an `ENDTRNS` marker. Generate fictional examples with:

```sh
python -m iif_converter.demo --out demo
```

Header field order is determined from declarations, not guessed by position. Empty trailing optional fields are allowed. All populated metadata outside this explicitly supported model is rejected; unsupported fields are not silently dropped.

| Header | Required supported fields | Optional recognized fields |
|---|---|---|
| `!TRNS` | `TRNSTYPE`, `DATE`, `ACCNT`, `NAME`, `AMOUNT`, `DOCNUM`, `DUEDATE` | `TRNSID`, `CLASS`, `MEMO` |
| `!SPL` | `TRNSTYPE`, `DATE`, `ACCNT`, `AMOUNT`; `INVITEM` is required on invoice rows | `SPLID`, `NAME`, `DOCNUM`, `MEMO`, `CLASS`, `INVITEM` |
| `!ENDTRNS` | None | None |

Dates use four-digit years (`M/D/YYYY`). Document numbers remain strings. Use explicit spreadsheet text import for identifiers to prevent a spreadsheet from stripping leading zeros. The output document total repeats per line; sum `line_amount` for detail reconciliation. The file summary counts each document once.

## Controls

- Structure: reject orphan splits/terminators, misplaced or missing headers, missing terminators, unexpected nonempty columns, unknown populated metadata, and unsupported record types.
- Signs: ordinary invoices require a positive A/R control amount and negative splits; bills require a negative A/P control amount and positive splits. No mixed signs, credits, or zero lines.
- Exact balance: strict decimal parsing to integer cents, no float conversion or automatic rounding; the signed document header and split amounts must net exactly to zero.
- Identity: case-insensitive invoice-number uniqueness and source vendor + bill-number uniqueness. All duplicate occurrences are rejected. Nonempty TRNSID values must be unique in the source; nonempty SPLID values must be unique within a document.
- Dates and references: valid date, due date not before transaction, type/date and any supplied split document/party match the header.
- Account scope: distinct configurable A/R and A/P account names, expected control account on the header, neither control account on detail, invoice product/service item required.
- Text: reject control characters and formula-leading strings; preserve identifiers as literal text. Header/line class and memo are retained where supported.
- Taxes and dimensions: reject known explicit tax fields and recognizable tax account/item names. This is not legal tax determination or proof that the source is tax-free. Unsupported populated fields, including alternate currency and unsupported quantity/rate fields, are not reconstructed.

A `review_required` output can contain complete valid source documents, while rejected blocks have no detail output. Resolve errors and reconcile to authorized source reports before mapping. The destination adapter refuses all candidates when source-level errors remain.

Official references:

- [Intuit IIF overview, sample files, and headers](https://quickbooks.intuit.com/learn-support/en-us/help-article/list-management/iif-overview-import-kit-sample-files-headers/L5CZIpJne_US_en_US)
- [Intuit export, import, and edit IIF files](https://quickbooks.intuit.com/learn-support/en-us/help-article/import-export-data-files/export-import-edit-iif-files/L56LT9Z0Q_US_en_US)

A general Desktop export may include unsupported lists, payments, inventory quantities, discounts, taxes, or transaction types requiring separate source adapters. Do not treat validation as proof of target accounting accuracy or invoice/payment linkage. Never change source files or use this output in live accounts without review and authorized testing.
