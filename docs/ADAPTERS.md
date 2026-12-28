# Destination adapters

The canonical source validation layer is independent of destination mappings. An adapter implements `DestinationAdapter.plan(source: Conversion, config: Mapping[str, Any]) -> DestinationPlan`: it accepts normalized validated `Document` instances, validates explicit target mapping configuration, and returns local `CsvTable` objects, a manifest, and typed `Issue` exceptions. Add the adapter to the `ADAPTERS` registry; the CLI exposes registered names without changes to source parsing. No adapter is allowed to post to an external account.

The plan should not change amounts, silently omit dimensions, guess target entities, or fragment documents. Each mapped output row must have an unambiguous source document and split and target file/row identity. Verify exact emitted control totals against source accepted totals, mapped+blocked dispositions, target row counts, and complete lineage before output. A source review error blocks all destination candidates; a mapping issue blocks that entire document from target output. Exceptions are reported without speculative correction.

## First adapter: QuickBooks Online, US

### Account prerequisites and constraints

This adapter projects the documented US invoice spreadsheet fields `Invoice number`, `Customer`, `Invoice date`, `Due date`, and `Item amount`. It adds `Product/Service` and `Item description` source mappings for human mapping in the import screen, **not** a claim that optional field headings are identical in every account. Dates are formatted `MM/DD/YYYY`; doc numbers are preserved as text. Source control/line accounts, all class and memo values are retained in canonical review; the target product/service must be verified against its mapped income account. Nonempty invoice class/header memo or unsupported metadata blocks the candidate instead of dropping it.

The workflow is conditional on confirmed invoice-import availability, sales tax not configured, a single USD scope, and verified customer and product/service mappings. Intuit documents up to 100 invoices and 1,000 rows per invoice spreadsheet; the adapter conservatively uses **999 detail rows plus header** and never fragments an invoice. A single larger invoice is blocked. Negative detail charges are outside this supported source model. Actual field mapping and prerequisites must be checked in the target account's own sample CSV. No target account or import behavior has been tested.

Intuit’s US import FAQ says that bill import is restricted to QuickBooks Online Advanced and higher subscription tiers; other tiers have a different upload workflow. No account-specific US native bill template was supplied or verified, so this project's bill adapter produces **only a configurable review file**, never a native import claim. It is for account-based expense bills, not item-based bills. If a populated bill document/line class or memo would be omitted, or multiple source vendor identities collapse into the same target vendor+bill number, that document is blocked. Use the verified account-specific template and mapping flow separately.

Primary product documentation:

- [Intuit: Import multiple invoices at once (US)](https://quickbooks.intuit.com/learn-support/en-us/help-article/import-export-data-files/import-multiple-invoices/L7E9Xrd8l_US_en_US)
- [Intuit: Common questions about importing data to QuickBooks Online (US)](https://quickbooks.intuit.com/learn-support/en-us/help-article/import-export-data-files/common-questions-importing-data-quickbooks-online/L4OYJRFdj_US_en_US)

### Configuration contract

The on-demand demo command writes an example JSON config with fictitious names. For a real, authorized review, prepare a separate **local private** JSON file based on the target's approved master-data mapping. Do not assume the demo values describe any service account. Strict version `1` uses these required top-level keys:

| Key | Meaning |
|---|---|
| `schema_version` | Integer version `1` |
| `invoice_import_available` | Boolean; user confirms target supports this invoice workflow |
| `sales_tax_configured` | Boolean; true blocks invoice candidates |
| `single_currency_usd` | Boolean; false blocks all mappings |
| `customers` | Source customer names → verified target customer names |
| `items` | Source item names → object with `target_name`, `source_income_account`, `target_income_account_verified` (explicit boolean) |
| `bill_review` | `null` to disable, or object with `headers`, `vendors`, and `accounts` |

`bill_review.headers` maps canonical field names to unique target review heading labels. Required canonical fields: `document_number`, `counterparty`, `document_date`, `due_date`, `line_account`, `line_amount`. Optional: `line_description`, `line_class`, `document_class`, `document_description`; when present in source data, they must be mapped. `vendors` maps source to target vendor names; `accounts` maps source expense account names to the target's verified account names. An item-based bill is deliberately blocked in this expense-only mapper. Duplicate JSON keys, unexpected schema keys, formula-leading headings, missing mappings and unknown or unverified item/account relationships are rejected.

### Future adapters: documented direction, not implemented

| Destination | Technical starting point | Work remaining |
|---|---|---|
| Xero | [Accounting Invoices API](https://developer.xero.com/documentation/api/accounting/invoices/) | Model ACCREC and ACCPAY types, contact/account/tax and tracking mappings; validate against a target organization and local mock fixtures first. |
| Oracle NetSuite | [Vendor Bill Import guide](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/section_N427250.html) | Confirm customer invoice and vendor bill CSV definitions; add subsidiary, internal IDs, currency and item/account dimensions; test official account-specific mappings. |
| Sage Intacct | [Platform API documentation](https://developer.sage.com/intacct/apis/intacct/1/intacct-openapi) | Define AR/AP object adapters, entity and dimension crosswalks, and accounting-period controls; validate schemas and offline fixtures before authorized sandbox work. |

The adapter interface is the plug-in boundary, not evidence that these systems support the existing QBO output. All future integrations need their own product rules, fixtures, account/plan prerequisites and review controls. There are no installed live connectors, API tokens, or authorized posting workflows.
