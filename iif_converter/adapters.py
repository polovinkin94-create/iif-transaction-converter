"""Destination adapter boundary. Only QuickBooks Online (offline review) is implemented."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Mapping, Any
from .core import Conversion, Document, Issue, dollars, parse_amount, validate_text


@dataclass(frozen=True)
class CsvTable:
    name: str
    columns: tuple[str, ...]
    rows: tuple[tuple[Any, ...], ...]


@dataclass(frozen=True)
class DestinationPlan:
    tables: tuple[CsvTable, ...]
    manifest: dict[str, Any]
    issues: tuple[Issue, ...]


class DestinationAdapter(Protocol):
    slug: str
    def plan(self, source: Conversion, config: Mapping[str, Any]) -> DestinationPlan:
        """Map complete validated documents and report every blocked document without writing to a service."""
        ...


INVOICE_COLUMNS = ('Invoice number', 'Customer', 'Invoice date', 'Due date', 'Item amount',
                   'Product/Service', 'Item description')
LINEAGE_COLUMNS = ('destination_file', 'destination_csv_row', 'document_number', 'source_document_line',
                   'source_split_line', 'source_counterparty', 'source_line_account', 'source_line_item',
                   'source_document_class', 'source_document_description', 'source_line_class', 'source_line_description',
                   'target_counterparty', 'target_item_or_account', 'line_amount')
BILL_FIELDS = ('document_number', 'counterparty', 'document_date', 'due_date', 'line_account', 'line_amount')
BILL_OPTIONAL_FIELDS = ('line_description', 'line_class', 'document_class', 'document_description')
MAX_INVOICES = 100
# Intuit's invoice-specific guide permits up to 1,000 rows; generic FAQ says fewer.
# Reserve one row for the header so the entire candidate is at most 1,000 rows.
MAX_DATA_ROWS = 999


def _object(value: Any, field: str) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f'{field} must be a JSON object.')
    return value


def _mapping(value: Any, field: str) -> dict[str, str]:
    result = _object(value, field)
    for src, dst in result.items():
        if not isinstance(src, str) or not isinstance(dst, str):
            raise ValueError(f'{field} entries must map nonempty strings to nonempty strings.')
        validate_text(src, required=True)
        validate_text(dst, required=True)
    return result


def _date(d) -> str:
    return f'{d.month:02}/{d.day:02}/{d.year:04}'


@dataclass(frozen=True)
class QboConfig:
    invoice_import_available: bool
    sales_tax_configured: bool
    single_currency_usd: bool
    customers: dict[str, str]
    items: dict[str, dict]
    bill_headers: dict[str, str]
    bill_vendors: dict[str, str]
    bill_accounts: dict[str, str]

    @classmethod
    def parse(cls, raw: Mapping[str, Any]) -> QboConfig:
        expected = {'schema_version', 'invoice_import_available', 'sales_tax_configured', 'single_currency_usd',
                    'customers', 'items', 'bill_review'}
        if set(raw) != expected or type(raw['schema_version']) is not int or raw['schema_version'] != 1:
            raise ValueError('Adapter config requires the documented version-1 keys; no unknown keys allowed.')
        for key in ('invoice_import_available', 'sales_tax_configured', 'single_currency_usd'):
            if type(raw[key]) is not bool:
                raise ValueError(f'{key} must be explicitly true or false; never inferred.')
        customers = _mapping(raw['customers'], 'customers')
        items = _object(raw['items'], 'items')
        for key, item in items.items():
            if not isinstance(key, str):
                raise ValueError('Item keys must be strings.')
            validate_text(key, required=True)
            item = _object(item, 'item mapping')
            if set(item) != {'target_name', 'source_income_account', 'target_income_account_verified'}:
                raise ValueError('Each item mapping requires target_name, source_income_account and target_income_account_verified.')
            for k in ('target_name', 'source_income_account'):
                if not isinstance(item[k], str):
                    raise ValueError(f'Item {k} must be a string.')
                validate_text(item[k], required=True)
            if type(item['target_income_account_verified']) is not bool:
                raise ValueError('Item verification must be explicitly true or false.')
        review = raw['bill_review']
        headers, vendors, accounts = {}, {}, {}
        if review is not None:
            review = _object(review, 'bill_review')
            if set(review) != {'headers', 'vendors', 'accounts'}:
                raise ValueError('Bill review requires headers, vendors and accounts mappings.')
            headers = _mapping(review['headers'], 'bill_review.headers')
            if not set(BILL_FIELDS) <= set(headers) or set(headers) - set(BILL_FIELDS) - set(BILL_OPTIONAL_FIELDS):
                raise ValueError('Bill-review headers must cover all required canonical fields and only listed optional fields.')
            if len({v.casefold() for v in headers.values()}) != len(headers):
                raise ValueError('Bill-review headers must be unique.')
            vendors = _mapping(review['vendors'], 'bill_review.vendors')
            accounts = _mapping(review['accounts'], 'bill_review.accounts')
        return cls(raw['invoice_import_available'], raw['sales_tax_configured'], raw['single_currency_usd'],
                   customers, items, headers, vendors, accounts)


class QuickBooksOnlineAdapter:
    """Prepare US QBO invoice CSV candidates and a configurable bill *review* mapper."""
    slug = 'quickbooks-online'

    def plan(self, source: Conversion, config: Mapping[str, Any]) -> DestinationPlan:
        cfg = QboConfig.parse(config)
        issues: list[Issue] = []
        invoice_docs: list[Document] = []
        bill_docs: list[Document] = []
        blocked: list[Document] = []

        def flag(doc: Document, code: str, message: str, line: int | None = None):
            issues.append(Issue(line or doc.source_line, doc.source_line, code, message))

        for doc in source.documents:
            before = len(issues)
            if source.issues:
                flag(doc, 'source_review_required', 'Resolve every source error before preparing any destination candidates.')
            elif not cfg.single_currency_usd:
                flag(doc, 'currency_not_verified', 'This adapter requires an explicitly verified single USD currency scope.')
            elif doc.kind == 'INVOICE':
                if not cfg.invoice_import_available:
                    flag(doc, 'invoice_import_not_available', 'Invoice import must be confirmed available in the target account.')
                if cfg.sales_tax_configured:
                    flag(doc, 'qbo_sales_tax_configured', 'US QBO invoice CSV import is not supported when sales tax is configured.')
                if doc.party not in cfg.customers:
                    flag(doc, 'customer_unmapped', 'Customer mapping missing.')
                if doc.class_name or any(line.class_name for line in doc.lines):
                    flag(doc, 'invoice_class_unsupported', 'US invoice candidate cannot preserve source class; no candidate emitted.')
                if doc.description:
                    flag(doc, 'invoice_header_memo_unsupported', 'US invoice candidate cannot preserve source header memo; no candidate emitted.')
                if len(doc.lines) > MAX_DATA_ROWS:
                    flag(doc, 'invoice_too_large', 'An individual invoice exceeds the safe row limit; no split invoice emitted.')
                for line in doc.lines:
                    item = cfg.items.get(line.item)
                    if item is None:
                        flag(doc, 'item_unmapped', 'Product/service mapping missing.', line.source_line)
                    elif (item['source_income_account'] != line.account or
                          not item['target_income_account_verified']):
                        flag(doc, 'income_account_unverified', 'Item/source income account mapping is not verified.', line.source_line)
            else:
                if any(line.item for line in doc.lines):
                    flag(doc, 'bill_item_unsupported', 'Item-based bill lines are outside the account-based bill review mapper.')
                if not cfg.bill_headers:
                    flag(doc, 'bill_review_not_configured', 'No account-specific bill-review mapping is configured.')
                elif doc.party not in cfg.bill_vendors:
                    flag(doc, 'vendor_unmapped', 'Vendor mapping missing.')
                if cfg.bill_headers:
                    for field, present in (('document_class', bool(doc.class_name)),
                                           ('document_description', bool(doc.description)),
                                           ('line_class', any(line.class_name for line in doc.lines)),
                                           ('line_description', any(line.description for line in doc.lines))):
                        if present and field not in cfg.bill_headers:
                            flag(doc, 'bill_dimension_unmapped', f'Bill-review mapping would omit nonempty {field}.')
                for line in doc.lines:
                    if cfg.bill_headers and line.account not in cfg.bill_accounts:
                        flag(doc, 'expense_account_unmapped', 'Expense account mapping missing.', line.source_line)
            if len(issues) > before:
                blocked.append(doc)
            elif doc.kind == 'INVOICE':
                invoice_docs.append(doc)
            else:
                bill_docs.append(doc)

        # A blocked document is never split into partial destination rows. No destination-ready claim.
        # Bill mapping collisions may occur when two source vendors map to the same target vendor.
        # Reject every impacted bill document before writing.
        from collections import Counter
        target_bill_keys = Counter((cfg.bill_vendors[d.party].casefold(), d.number.casefold()) for d in bill_docs)
        accepted_bills = []
        for d in bill_docs:
            if target_bill_keys[(cfg.bill_vendors[d.party].casefold(), d.number.casefold())] > 1:
                flag(d, 'target_duplicate_bill', 'Vendor mapping collapses distinct source bills into one target identity.')
                blocked.append(d)
            else:
                accepted_bills.append(d)
        bill_docs = accepted_bills

        tables: list[CsvTable] = []
        lineage: list[tuple] = []
        batches: list[list[Document]] = []
        batch: list[Document] = []
        row_count = 0
        for doc in invoice_docs:
            if batch and (len(batch) >= MAX_INVOICES or row_count + len(doc.lines) > MAX_DATA_ROWS):
                batches.append(batch)
                batch, row_count = [], 0
            batch.append(doc)
            row_count += len(doc.lines)
        if batch:
            batches.append(batch)
        for i, docs in enumerate(batches, 1):
            name = f'qbo-invoice-candidate-{i:03}.csv'
            rows = []
            for doc in docs:
                for line in doc.lines:
                    dest_party = cfg.customers[doc.party]
                    dest_item = cfg.items[line.item]['target_name']
                    rows.append((doc.number, dest_party, _date(doc.date), _date(doc.due_date), dollars(line.amount),
                                 dest_item, line.description))
                    lineage.append((name, len(rows) + 1, doc.number, doc.source_line, line.source_line,
                                    doc.party, line.account, line.item, doc.class_name, doc.description, line.class_name, line.description,
                                    dest_party, dest_item, dollars(line.amount)))
            tables.append(CsvTable(name, INVOICE_COLUMNS, tuple(rows)))
        if bill_docs:
            fields = [field for field in (*BILL_FIELDS, *BILL_OPTIONAL_FIELDS) if field in cfg.bill_headers]
            name = 'qbo-bills-review.csv'
            rows = []
            for doc in bill_docs:
                for line in doc.lines:
                    mapped_vendor = cfg.bill_vendors[doc.party]
                    mapped_account = cfg.bill_accounts[line.account]
                    values = {'document_number': doc.number, 'counterparty': mapped_vendor, 'document_date': _date(doc.date),
                              'due_date': _date(doc.due_date), 'line_account': mapped_account,
                              'line_amount': dollars(line.amount), 'line_description': line.description, 'line_class': line.class_name,
                              'document_class': doc.class_name, 'document_description': doc.description}
                    rows.append(tuple(values[field] for field in fields))
                    lineage.append((name, len(rows) + 1, doc.number, doc.source_line, line.source_line, doc.party,
                                    line.account, line.item, doc.class_name, doc.description, line.class_name, line.description,
                                    mapped_vendor, mapped_account, dollars(line.amount)))
            tables.append(CsvTable(name, tuple(cfg.bill_headers[f] for f in fields), tuple(rows)))
        tables.append(CsvTable('destination-lineage.csv', LINEAGE_COLUMNS, tuple(lineage)))
        tables.append(CsvTable('destination-errors.csv', ('source_line', 'document_line', 'code', 'message'),
                               tuple((i.source_line, i.document_line, i.code, i.message) for i in issues)))

        def counts(docs):
            return {'documents': len(docs), 'lines': sum(len(d.lines) for d in docs),
                    'total': dollars(sum(d.total for d in docs))}
        # Verify the actual emitted rows, rather than trusting the plan's copied totals.
        actual_invoice = [r for t in tables if t.name.startswith('qbo-invoice-candidate-') for r in t.rows]
        actual_bill = next((t for t in tables if t.name == 'qbo-bills-review.csv'), None)
        invoice_rows_total = sum(parse_amount(r[INVOICE_COLUMNS.index('Item amount')]) for r in actual_invoice)
        bill_rows_total = (sum(parse_amount(r[actual_bill.columns.index(cfg.bill_headers['line_amount'])])
                               for r in actual_bill.rows) if actual_bill is not None else 0)
        if invoice_rows_total != sum(d.total for d in invoice_docs) or bill_rows_total != sum(d.total for d in bill_docs):
            raise ValueError('Adapter control totals do not reconcile.')
        if len(actual_invoice) != sum(len(d.lines) for d in invoice_docs) or (len(actual_bill.rows) if actual_bill else 0) != sum(len(d.lines) for d in bill_docs):
            raise ValueError('Adapter row counts do not reconcile.')
        if len(lineage) != len(actual_invoice) + (len(actual_bill.rows) if actual_bill else 0) or len({(r[0], r[1]) for r in lineage}) != len(lineage):
            raise ValueError('Adapter lineage is incomplete or duplicated.')
        source_ids = {d.source_line for d in source.documents}
        accounted = [d.source_line for d in (*invoice_docs, *bill_docs, *blocked)]
        if len(accounted) != len(source_ids) or set(accounted) != source_ids:
            raise ValueError('Adapter document dispositions do not reconcile.')
        manifest = {'adapter': self.slug, 'schema_version': 1, 'review_only': True,
                    'status': 'review_required' if issues or source.issues else 'mapped_for_review',
                    'control_totals_reconciled': True, 'lineage_reconciled': True,
                    'source_accepted': {kind.lower(): counts([d for d in source.documents if d.kind == kind]) for kind in ('INVOICE', 'BILL')},
                    'invoice_candidates': counts(invoice_docs), 'bill_review': counts(bill_docs),
                    'blocked': {kind.lower(): counts([d for d in blocked if d.kind == kind]) for kind in ('INVOICE', 'BILL')},
                    'source_errors': len(source.issues), 'destination_errors': len(issues),
                    'invoice_batches': [{'file': t.name, 'data_rows': len(t.rows),
                                         'documents': len({r[0] for r in t.rows})} for t in tables if t.name.startswith('qbo-invoice-candidate-')],
                    'mapping_note': 'Invoice candidates require account-specific sample mapping and manual import verification; bills are configurable review only.'}
        return DestinationPlan(tuple(tables), manifest, tuple(issues))


ADAPTERS: dict[str, DestinationAdapter] = {'quickbooks-online': QuickBooksOnlineAdapter()}
