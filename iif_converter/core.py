"""Structural IIF parsing and strict AP/AR validation, without any integrations."""
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Iterable, TYPE_CHECKING

if TYPE_CHECKING:
    from .adapters import DestinationPlan

REQUIRED = {
    'TRNS': {'TRNSTYPE', 'DATE', 'ACCNT', 'NAME', 'AMOUNT', 'DOCNUM', 'DUEDATE'},
    'SPL': {'TRNSTYPE', 'DATE', 'ACCNT', 'AMOUNT'},
}
CENT = re.compile(r'-?\d{1,13}(?:\.\d{1,2})?\Z', re.ASCII)
DATE = re.compile(r'(\d{1,2})/(\d{1,2})/(\d{4})\Z', re.ASCII)
SUPPORTED = {'TRNS': REQUIRED['TRNS'] | {'TRNSID', 'CLASS', 'MEMO'},
             'SPL': REQUIRED['SPL'] | {'SPLID', 'NAME', 'DOCNUM', 'MEMO', 'CLASS', 'INVITEM'}}
TAX_FIELDS = {'TAX', 'TAXCODE', 'TAXRATE', 'TAXAMOUNT', 'SALESTAX', 'SALETAX', 'SALES TAX', 'TAXABLE', 'TAXITEM', 'TAXNAME'}


@dataclass(frozen=True)
class Issue:
    source_line: int
    document_line: int | None
    code: str
    message: str


@dataclass(frozen=True)
class Record:
    line: int
    fields: dict[str, str]

    def get(self, key: str) -> str:
        return self.fields.get(key, '')


@dataclass
class Block:
    header: Record
    splits: list[Record] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)

    def issue(self, n: int, code: str, message: str) -> None:
        self.issues.append(Issue(n, self.header.line, code, message))


@dataclass(frozen=True)
class Line:
    account: str
    item: str
    description: str
    class_name: str
    amount: int
    source_line: int


@dataclass(frozen=True)
class Document:
    kind: str
    number: str
    party: str
    date: date
    due_date: date
    control_account: str
    total: int
    class_name: str
    description: str
    source_line: int
    lines: tuple[Line, ...]


@dataclass(frozen=True)
class Conversion:
    documents: tuple[Document, ...]
    issues: tuple[Issue, ...]
    blocks_seen: int

    @property
    def summary(self) -> dict[str, int | str | bool]:
        invoices = [d for d in self.documents if d.kind == 'INVOICE']
        bills = [d for d in self.documents if d.kind == 'BILL']
        return {
            'status': 'review_required' if self.issues else 'clean_validation',
            'source_documents': self.blocks_seen,
            'accepted_documents': len(self.documents),
            'rejected_documents': self.blocks_seen - len(self.documents),
            'error_count': len(self.issues),
            'invoice_count': len(invoices),
            'invoice_line_count': sum(len(d.lines) for d in invoices),
            'invoice_total': dollars(sum(d.total for d in invoices)),
            'bill_count': len(bills),
            'bill_line_count': sum(len(d.lines) for d in bills),
            'bill_total': dollars(sum(d.total for d in bills)),
            'review_only': True,
        }


def dollars(cents: int) -> str:
    """Render exact decimal cents, independent of platform floating point."""
    return f'{Decimal(cents) / Decimal(100):.2f}'


def parse_amount(raw: str) -> int:
    if not CENT.fullmatch(raw):
        raise ValueError('Amount must be a plain signed decimal with at most two fractional digits.')
    return int(Decimal(raw) * 100)


def parse_date(raw: str) -> date:
    match = DATE.fullmatch(raw)
    if not match:
        raise ValueError('Date must use M/D/YYYY with a four-digit year.')
    month, day, year = map(int, match.groups())
    try:
        return date(year, month, day)
    except ValueError as exc:
        raise ValueError('Date is not a real calendar date.') from exc


def validate_text(value: str, *, required: bool = False) -> str:
    """Preserve literal identifiers; reject formula-leading and control characters."""
    if required and not value:
        raise ValueError('Required text is missing.')
    if value != value.strip():
        raise ValueError('Text must not begin or end with whitespace.')
    if any(ord(c) < 32 or ord(c) == 127 for c in value) or value.startswith(('=', '+', '-', '@')):
        raise ValueError('Control characters or spreadsheet-formula prefixes are not supported.')
    return value


def parse(lines: Iterable[str]) -> tuple[list[Block], list[Issue]]:
    """Parse IIF headers/blocks; malformed blocks are isolated, never partly emitted."""
    headers: dict[str, tuple[str, ...]] = {}
    blocks: list[Block] = []
    issues: list[Issue] = []
    current: Block | None = None
    end_header_declared = False
    def issue(n: int, code: str, message: str) -> None:
        if current:
            current.issue(n, code, message)
        else:
            issues.append(Issue(n, None, code, message))

    def fields(n: int, kind: str, values: list[str]) -> dict[str, str]:
        header = headers.get(kind)
        if header is None:
            issue(n, 'missing_header', f'Missing a valid !{kind} header.')
            return {}
        if len(values) > len(header) and any(values[len(header):]):
            issue(n, 'extra_columns', 'Data row has more values than its header.')
        return dict(zip(header, values + [''] * max(0, len(header) - len(values))))

    for n, raw in enumerate(lines, 1):
        if n == 1:
            raw = raw.removeprefix('\ufeff')
        if not raw.strip():
            continue
        marker, *values = raw.rstrip('\r\n').split('\t')
        if marker in ('!TRNS', '!SPL', '!ENDTRNS'):
            if current is not None:
                current.issue(n, 'header_inside_document', 'Header encountered before ENDTRNS.')
                continue
            kind = marker[1:]
            while values and not values[-1]:
                values.pop()
            if kind == 'ENDTRNS':
                end_header_declared = not values
                if values:
                    issues.append(Issue(n, None, 'invalid_header', '!ENDTRNS cannot have fields.'))
                continue
            if any(not re.fullmatch(r'[A-Z][A-Z0-9_ ]*', v) for v in values) or len(set(values)) != len(values):
                issues.append(Issue(n, None, 'invalid_header', 'Header names must be unique uppercase identifiers.'))
                headers.pop(kind, None)
            elif not REQUIRED[kind] <= set(values):
                issues.append(Issue(n, None, 'missing_fields', f'!{kind} lacks required fields.'))
                headers.pop(kind, None)
            else:
                headers[kind] = tuple(values)
        elif marker == 'TRNS':
            if current is not None:
                current.issue(n, 'missing_end', 'Another TRNS appeared before ENDTRNS.')
                blocks.append(current)
            current = Block(Record(n, {}))
            current.header = Record(n, fields(n, 'TRNS', values))
        elif marker == 'SPL':
            if current is None:
                issue(n, 'orphan_split', 'SPL appears outside a TRNS block.')
            else:
                current.splits.append(Record(n, fields(n, 'SPL', values)))
        elif marker == 'ENDTRNS':
            if current is None:
                issue(n, 'orphan_end', 'ENDTRNS appears outside a TRNS block.')
            else:
                if not end_header_declared:
                    current.issue(n, 'missing_header', 'Missing a valid !ENDTRNS header.')
                if any(values):
                    current.issue(n, 'invalid_end', 'ENDTRNS cannot contain data.')
                blocks.append(current)
                current = None
        else:
            issue(n, 'unsupported_record', 'Only TRNS, SPL, ENDTRNS and associated headers are supported.')
    if current is not None:
        current.issue(current.header.line, 'missing_end', 'File ended before ENDTRNS.')
        blocks.append(current)
    if not blocks:
        issues.append(Issue(1, None, 'no_documents', 'No TRNS document was found.'))
    return blocks, issues


def duplicate_key(header: Record) -> tuple[str, ...] | None:
    kind, doc, party = (header.get(k).casefold().strip() for k in ('TRNSTYPE', 'DOCNUM', 'NAME'))
    if kind == 'invoice' and doc:
        return kind, doc
    if kind == 'bill' and doc and party:
        return kind, party, doc
    return None


def build(block: Block, ar: str, ap: str) -> Document | None:
    h = block.header
    def check(rec: Record, key: str, fn, code: str):
        try:
            return fn(rec.get(key))
        except ValueError as exc:
            block.issue(rec.line, code, f'{key}: {exc}')
            return None

    def text(rec: Record, key: str, required: bool = False):
        return check(rec, key, lambda v: validate_text(v, required=required), 'invalid_text')

    def tax(rec: Record):
        # This is a bounded tax-free subset, not tax determination. Reject explicit tax fields
        # and recognizable sales-tax account/item names; an arbitrary non-tax label is not proof.
        if any(rec.get(k) for k in TAX_FIELDS) or any(
                'sales tax' in rec.get(k).casefold() for k in ('ACCNT', 'INVITEM')):
            block.issue(rec.line, 'unsupported_tax', 'Explicit tax information is not supported.')

    def unsupported(rec: Record, record_type: str):
        for key, value in rec.fields.items():
            if value and key not in SUPPORTED[record_type] and key not in TAX_FIELDS:
                block.issue(rec.line, 'unsupported_field', f'{key}: populated metadata is outside this converter subset.')

    kind = h.get('TRNSTYPE')
    if kind not in ('INVOICE', 'BILL'):
        block.issue(h.line, 'unsupported_type', 'Only INVOICE and BILL transactions are supported.')
    party = text(h, 'NAME', True)
    number = text(h, 'DOCNUM', True)
    control_account = text(h, 'ACCNT', True)
    tran_date = check(h, 'DATE', parse_date, 'invalid_date')
    due = check(h, 'DUEDATE', parse_date, 'invalid_date')
    amount = check(h, 'AMOUNT', parse_amount, 'invalid_amount')
    text(h, 'TRNSID')
    doc_class = text(h, 'CLASS')
    doc_memo = text(h, 'MEMO')
    tax(h)
    unsupported(h, 'TRNS')
    if tran_date and due and due < tran_date:
        block.issue(h.line, 'invalid_due_date', 'Due date cannot be before the document date.')
    if kind in ('INVOICE', 'BILL'):
        expected = ar if kind == 'INVOICE' else ap
        if control_account != expected:
            block.issue(h.line, 'wrong_control_account', 'Control account does not match the configured A/R or A/P account.')
        if amount is not None and (amount <= 0 if kind == 'INVOICE' else amount >= 0):
            block.issue(h.line, 'wrong_header_sign', 'Invoice control amount must be positive; bill control amount must be negative.')
    if not block.splits:
        block.issue(h.line, 'missing_split', 'The document has no SPL records.')
    converted: list[Line] = []
    signed_totals: list[int] = []
    split_ids = Counter(s.get('SPLID').strip().casefold() for s in block.splits if s.get('SPLID').strip())
    for s in block.splits:
        tax(s)
        unsupported(s, 'SPL')
        if s.get('TRNSTYPE') != kind:
            block.issue(s.line, 'split_type_mismatch', 'Split transaction type must match its TRNS.')
        split_date = check(s, 'DATE', parse_date, 'invalid_date')
        if split_date and tran_date and split_date != tran_date:
            block.issue(s.line, 'split_date_mismatch', 'Split date must match its TRNS.')
        split_no = text(s, 'DOCNUM')
        if split_no and split_no != number:
            block.issue(s.line, 'split_number_mismatch', 'Nonempty split document number must match its TRNS.')
        split_party = text(s, 'NAME')
        if split_party and split_party != party:
            block.issue(s.line, 'split_party_mismatch', 'Nonempty split name must match its TRNS.')
        split_id = text(s, 'SPLID')
        if split_id and split_ids[split_id.casefold()] > 1:
            block.issue(s.line, 'duplicate_split_id', 'Nonempty split identifier repeats within this document.')
        account = text(s, 'ACCNT', True)
        if account and account.casefold() in (ar.casefold(), ap.casefold()):
            block.issue(s.line, 'control_account_split', 'A detail split cannot post to a configured A/R or A/P control account.')
        item = text(s, 'INVITEM', kind == 'INVOICE')
        memo = text(s, 'MEMO')
        class_name = text(s, 'CLASS')
        val = check(s, 'AMOUNT', parse_amount, 'invalid_amount')
        if val is not None:
            signed_totals.append(val)
            if kind in ('INVOICE', 'BILL') and (val >= 0 if kind == 'INVOICE' else val <= 0):
                block.issue(s.line, 'wrong_split_sign', 'Invoice splits must be negative; bill splits must be positive.')
            if None not in (account, item, memo, class_name):
                converted.append(Line(account, item, memo, class_name, abs(val), s.line))
    if amount is not None and len(signed_totals) == len(block.splits) and amount + sum(signed_totals) != 0:
        block.issue(h.line, 'unbalanced', 'TRNS and SPL amounts do not sum to zero exactly.')
    if block.issues:
        return None
    assert None not in (number, party, tran_date, due, control_account, amount, doc_class, doc_memo)
    return Document(kind, number, party, tran_date, due, control_account, abs(amount), doc_class, doc_memo, h.line, tuple(converted))


def convert(lines: Iterable[str], *, ar_account='Accounts Receivable', ap_account='Accounts Payable') -> Conversion:
    ar, ap = validate_text(ar_account, required=True), validate_text(ap_account, required=True)
    if ar.casefold() == ap.casefold():
        raise ValueError('A/R and A/P account names must be distinct.')
    blocks, issues = parse(lines)
    keys = Counter(k for b in blocks if (k := duplicate_key(b.header)) is not None)
    trns_ids = Counter(b.header.get('TRNSID').strip().casefold() for b in blocks if b.header.get('TRNSID').strip())
    docs: list[Document] = []
    for b in blocks:
        key = duplicate_key(b.header)
        if key and keys[key] > 1:
            b.issue(b.header.line, 'duplicate_document', 'Document identity repeats within the source; all copies are rejected.')
        tid = b.header.get('TRNSID').strip().casefold()
        if tid and trns_ids[tid] > 1:
            b.issue(b.header.line, 'duplicate_transaction_id', 'Nonempty TRNSID repeats within the source; all copies are rejected.')
        doc = build(b, ar, ap)
        if doc:
            docs.append(doc)
        issues.extend(b.issues)
    return Conversion(tuple(docs), tuple(sorted(issues, key=lambda e: (e.source_line, e.code))), len(blocks))


COMMON = ['document_number', 'counterparty', 'document_date', 'due_date', 'control_account', 'document_total',
          'document_class', 'document_description', 'line_number', 'line_account', 'line_item', 'line_description', 'line_class', 'line_amount',
          'source_document_line', 'source_split_line']


def write_review(result: Conversion, output: Path, plan: DestinationPlan | None = None) -> None:
    """Create a fresh directory. Never overwrite a previous review run."""
    output.mkdir(parents=False, exist_ok=False)
    created: list[Path] = []
    def csv_rows(name: str, cols: list[str], rows: Iterable[Iterable[object]]) -> None:
        path = output / name
        with path.open('x', encoding='utf-8', newline='') as f:
            created.append(path)
            writer = csv.writer(f, lineterminator='\n')
            writer.writerow(cols)
            writer.writerows(rows)

    try:
        for kind, filename in [('INVOICE', 'invoices.csv'), ('BILL', 'bills.csv')]:
            rows = ((d.number, d.party, d.date.isoformat(), d.due_date.isoformat(), d.control_account,
                     dollars(d.total), d.class_name, d.description, i, line.account, line.item, line.description, line.class_name,
                     dollars(line.amount), d.source_line, line.source_line)
                    for d in result.documents if d.kind == kind for i, line in enumerate(d.lines, 1))
            csv_rows(filename, COMMON, rows)
        csv_rows('errors.csv', ['source_line', 'document_line', 'code', 'message'],
                 ((i.source_line, i.document_line or '', i.code, i.message) for i in result.issues))
        path = output / 'summary.json'
        with path.open('x', encoding='utf-8') as f:
            created.append(path)
            json.dump(result.summary, f, indent=2, ensure_ascii=False)
            f.write('\n')
        if plan is not None:
            for table in plan.tables:
                if Path(table.name).name != table.name or not table.name.endswith('.csv'):
                    raise ValueError('Adapter table names must be simple CSV filenames.')
                csv_rows(table.name, list(table.columns), table.rows)
            path = output / 'destination-manifest.json'
            with path.open('x', encoding='utf-8') as f:
                created.append(path)
                json.dump(plan.manifest, f, indent=2, ensure_ascii=False)
                f.write('\n')
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        try:
            output.rmdir()
        except OSError:
            pass
        raise
