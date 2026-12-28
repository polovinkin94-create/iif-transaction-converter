# Independent public-source validation

Reviewed 2026-12-28 UTC. This is an offline evidence review, not certification by Intuit or accreditation under a reporting standard.

## Actual vendor-distributed input

The [official US IIF overview](https://quickbooks.intuit.com/learn-support/en-us/help-article/list-management/iif-overview-import-kit-sample-files-headers/L5CZIpJne_US_en_US) (article updated August 2026) describes tab-separated transaction/list records and supplies downloadable practice templates. Four ZIPs from its individual sample links were downloaded privately and tested. Their archive members were created in 2001; they are legacy vendor-authored training data, **not live current corporate invoices, customer records, or representative samples of every QuickBooks version**.

The ZIPs and their paired readme files were inspected. The official article permits practice/template use; the readmes do not establish a redistribution license. The [website terms](https://quickbooks.intuit.com/software-licenses/website_terms_of_service/) do not confer a general open-data license. No vendor files, text, account/party names, financial values or generated review data are included in this repository or release archives. Obtain the originals individually from Intuit to repeat the test.

| Official input | Transaction headers | Split rows | Full original input | Result |
|---|---:|---:|---|---|
| [Bill ZIP](https://support.quickbooks.intuit.com/support/Pages/Executable/IIF/bill.zip) | 1 | 1 | Rejected | Mixed list records, unsupported populated fields and additional validation exceptions |
| [No-tax invoice ZIP](https://support.quickbooks.intuit.com/support/pages/executable/iif/invoice.zip) | 1 | 3 | Rejected | Mixed list records, legacy/missing required fields, tax-related metadata and additional exceptions |
| [Bill payment ZIP](https://support.quickbooks.intuit.com/support/Pages/Executable/IIF/bill_payment.zip) | 1 | 1 | Rejected | Unsupported payment document and legacy/list format |
| [Tax invoice ZIP](https://support.quickbooks.intuit.com/support/pages/executable/iif/invoice_sales_tax_charged.zip) | 1 | 4 | Rejected | Unsupported explicit tax/legacy/list data and other exceptions |

**4/4 expected fail-closed observations:** local CLI returned review-required exit code 2, and accepted zero documents from each unmodified original. All four vendor transaction amount vectors independently sum to zero under signed double-entry arithmetic. The converter's strict subset deliberately does not interpret missing dates, silently drop populated legacy fields, convert tax flags, invent vendor invoice references, or reinterpret payments as bills. Successful source-suite results alone would have missed these genuine provider-file incompatibilities.

## Separate numerical benchmark

For the no-tax invoice and bill only, an independently generated supported-subset benchmark used the original signed amount vectors in private, substituting invented document identifiers, dates, account names, party and item names, and omitting all unsupported original metadata. This was explicitly **not** a faithful document-projection/migration path and is unsuitable for posting or source-books preservation. It tests numeric parsing and sign reconciliation only.

Both benchmarks returned exit 0, one accepted document each and the original split counts (four lines combined). Exact original signed cent totals independently tied to accepted canonical detail amounts. No actual provider input was made import-ready automatically, and no destination QBO mapping or upload was attempted for these sample vectors.

Repeat locally without vendor figures in your code: download the original from the official links, extract the IIF manually into a new private directory, and run `iif-converter private/original.iif --out private/review-new`. For successful supported-subset review use the project's own generator; the private numerical benchmark is not shipped.

## Current public documentation cross-check

- [US QBO multi-invoice import](https://quickbooks.intuit.com/learn-support/en-us/help-article/import-export-data-files/import-multiple-invoices/L7E9Xrd8l_US_en_US): repeated invoice identification/date/customer/due date and detail amount fields are required; the stated workflow does not support accounts configured for sales tax. This supports the converter's narrow invoice-candidate contract and explicit account setting gate.
- [US QBO importing FAQs](https://quickbooks.intuit.com/learn-support/en-us/help-article/import-export-data-files/common-questions-importing-data-quickbooks-online/L4OYJRFdj_US_en_US): bill import availability depends on subscription tier; account-specific sample files must be verified. Bill output remains a review mapping, not a validated native import template.
- [IRS Publication 583, December 2024 edition](https://www.irs.gov/publications/p583) and [IRS business-record guidance](https://www.irs.gov/businesses/small-businesses-self-employed/how-should-i-record-my-business-transactions): source evidence, complete/retrievable records and appropriate accounting records remain distinct from mere transfer formatting. The converter's exceptions, row lineage and reconciliations support review, not legal/tax compliance or source truth.

No live QuickBooks account, actual customer records, complete native template compatibility, tax determination, or actual corporate data was validated. Independent customer-specific sandbox acceptance and source/target tie-out remain mandatory.
