"""Generate original, deterministic fictional inputs locally; never ship monetary fixtures."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from .core import dollars

HEADERS = (
    ('!TRNS', 'TRNSID', 'TRNSTYPE', 'DATE', 'ACCNT', 'NAME', 'CLASS', 'AMOUNT', 'DOCNUM', 'MEMO', 'DUEDATE'),
    ('!SPL', 'SPLID', 'TRNSTYPE', 'DATE', 'ACCNT', 'NAME', 'CLASS', 'AMOUNT', 'DOCNUM', 'MEMO', 'INVITEM'),
    ('!ENDTRNS',),
)


def fictional_cents(seed: str, label: str) -> int:
    """Use the seed/hash, rather than embedding demonstration amounts in source files."""
    return int.from_bytes(hashlib.sha256(f'{seed}:{label}'.encode()).digest()[:4], 'big') % (10**5) + 1


def transaction(seed: str, *, index: int, kind: str, number: str, party: str,
                detail: tuple[tuple[str, str], ...], day: int = 5, unbalanced: bool = False,
                document_class: str = '', document_description: str = '', line_class: str = ''):
    sign = 1 if kind == 'INVOICE' else -1
    control = 'Accounts Receivable' if kind == 'INVOICE' else 'Accounts Payable'
    tran_date, due_date = f'1/{day}/2027', '2/28/2027'
    amounts = [fictional_cents(seed, f'{index}:{i}') for i in range(len(detail))]
    total = sign * (sum(amounts) + int(unbalanced))
    rows = [('TRNS', f'T-{index:04}', kind, tran_date, control, party, document_class, dollars(total), number, document_description, due_date)]
    for i, ((account, item), amount) in enumerate(zip(detail, amounts), 1):
        rows.append(('SPL', f'S-{index:04}-{i}', kind, tran_date, account, '', line_class, dollars(-sign * amount), number,
                     'Fictional line', item))
    rows.append(('ENDTRNS',))
    return rows


def render(rows) -> str:
    return '\n'.join('\t'.join(row) for row in rows) + '\n'


def fixtures(seed='fictional-iif-v1') -> dict[str, str]:
    invoice = transaction(seed, index=1, kind='INVOICE', number='0007', party='Example Customer A',
                          detail=(('Subscription Revenue', 'Core Subscription'), ('Service Revenue', 'Support')))
    second = transaction(seed, index=2, kind='INVOICE', number='0008', party='Example Customer B',
                         detail=(('Service Revenue', 'Support'),))
    bill = transaction(seed, index=3, kind='BILL', number='B-010', party='Example Vendor A',
                       detail=(('Hosting Expense', ''), ('Software Expense', '')), line_class='Demo')
    bill2 = transaction(seed, index=4, kind='BILL', number='B-010', party='Example Vendor B',
                        detail=(('Office Expense', ''),))
    broken = transaction(seed, index=5, kind='BILL', number='BROKEN', party='Example Vendor C',
                         detail=(('Hosting Expense', ''),), unbalanced=True)
    duplicate1 = transaction(seed, index=6, kind='INVOICE', number='DUP-1', party='Example Customer C',
                             detail=(('Service Revenue', 'Support'),))
    duplicate2 = transaction(seed, index=7, kind='INVOICE', number='dup-1', party='Example Customer D',
                             detail=(('Service Revenue', 'Support'),))
    tax = transaction(seed, index=8, kind='INVOICE', number='TAX-1', party='Example Customer E',
                      detail=(('Service Revenue', 'Support'), ('Sales Tax Payable', 'Sales Tax')))
    return {'clean.iif': render([*HEADERS, *invoice, *second, *bill, *bill2]),
            'mixed-errors.iif': render([*HEADERS, *invoice, *broken, *duplicate1, *duplicate2, *tax])}


def demo_config() -> dict:
    return {
        'schema_version': 1,
        'invoice_import_available': True,
        'sales_tax_configured': False,
        'single_currency_usd': True,
        'customers': {'Example Customer A': 'Mapped Customer A', 'Example Customer B': 'Mapped Customer B'},
        'items': {'Core Subscription': {'target_name': 'Mapped Subscription',
                                        'source_income_account': 'Subscription Revenue', 'target_income_account_verified': True},
                  'Support': {'target_name': 'Mapped Support', 'source_income_account': 'Service Revenue',
                              'target_income_account_verified': True}},
        'bill_review': {
            'headers': {'document_number': 'Bill reference', 'counterparty': 'Vendor reference',
                        'document_date': 'Bill date', 'due_date': 'Due date', 'line_account': 'Account reference',
                        'line_amount': 'Line amount', 'line_description': 'Notes', 'line_class': 'Line class'},
            'vendors': {'Example Vendor A': 'Mapped Vendor A', 'Example Vendor B': 'Mapped Vendor B'},
            'accounts': {'Hosting Expense': 'Mapped Hosting', 'Software Expense': 'Mapped Software',
                         'Office Expense': 'Mapped Office'},
        },
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Generate local synthetic IIF fixtures and a fictional adapter config.')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--seed', default='fictional-iif-v1')
    args = parser.parse_args(argv)
    try:
        args.out.mkdir(parents=False, exist_ok=False)
        for name, content in fixtures(args.seed).items():
            (args.out / name).write_text(content, encoding='utf-8', newline='\n')
        (args.out / 'quickbooks-online-demo.json').write_text(json.dumps(demo_config(), indent=2) + '\n', encoding='utf-8')
    except OSError as exc:
        parser.exit(1, f'Fixture generation failed: {exc}\n')
    print('Local fictional fixtures and configuration generated. No target connection opened.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
