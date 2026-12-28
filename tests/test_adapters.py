import unittest
from iif_converter.adapters import QuickBooksOnlineAdapter, QboConfig, MAX_INVOICES, MAX_DATA_ROWS, INVOICE_COLUMNS, ADAPTERS
from iif_converter.core import convert, parse_amount
from iif_converter.demo import HEADERS, fixtures, demo_config, transaction, render


def source(name='clean.iif', seed='test'):
    return convert(fixtures(seed)[name].splitlines())


def plan(config=None, result=None):
    return QuickBooksOnlineAdapter().plan(result or source(), config if config is not None else demo_config())


def tables(p):
    return {t.name:t for t in p.tables}


class AdapterTests(unittest.TestCase):
    def test_registry(self):
        self.assertEqual(set(ADAPTERS), {'quickbooks-online'})
        self.assertEqual(ADAPTERS['quickbooks-online'].slug, 'quickbooks-online')

    def test_clean_mapping_lineage_and_exact_source_target_totals(self):
        result = source()
        p = plan(result=result)
        self.assertFalse(p.issues)
        self.assertTrue(p.manifest['control_totals_reconciled'])
        self.assertTrue(p.manifest['lineage_reconciled'])
        t = tables(p)
        invoice, bill, lineage = t['qbo-invoice-candidate-001.csv'],t['qbo-bills-review.csv'],t['destination-lineage.csv']
        self.assertEqual(invoice.columns,INVOICE_COLUMNS)
        self.assertEqual(invoice.rows[0][0], '0007')
        self.assertEqual(invoice.rows[0][1], 'Mapped Customer A')
        self.assertEqual(invoice.rows[0][2], '01/05/2027')
        self.assertEqual(invoice.rows[0][5], 'Mapped Subscription')
        self.assertEqual(bill.columns[1],'Vendor reference')
        self.assertEqual(bill.rows[0][1],'Mapped Vendor A')
        self.assertEqual(len(lineage.rows),sum(len(d.lines) for d in result.documents))
        assert len({(r[0],r[1]) for r in lineage.rows})==len(lineage.rows)
        source_lines = {l.source_line:(d,l) for d in result.documents for l in d.lines}
        for r in lineage.rows:
            d,l = source_lines[r[4]]
            target = t[r[0]]
            payload = target.rows[r[1]-2]
            self.assertEqual((r[2],r[3],r[5],r[6],r[7]),(d.number,d.source_line,d.party,l.account,l.item))
            self.assertEqual(payload[0], d.number)
            self.assertEqual((r[8],r[9],r[10],r[11]),(d.class_name,d.description,l.class_name,l.description))
            self.assertEqual(payload[1], r[12])
            self.assertEqual(parse_amount(r[-1]), l.amount)
            col = 'Item amount' if d.kind=='INVOICE' else 'Line amount'
            self.assertEqual(parse_amount(payload[target.columns.index(col)]), l.amount)
        for kind, key, table, col in [('invoice','invoice_candidates',invoice,'Item amount'),('bill','bill_review',bill,'Line amount')]:
            self.assertEqual(p.manifest[key],p.manifest['source_accepted'][kind])
            self.assertEqual(parse_amount(p.manifest[key]['total']),sum(parse_amount(r[table.columns.index(col)]) for r in table.rows))

    def test_source_review_required_stops_every_destination_file(self):
        p=plan(result=source('mixed-errors.iif'))
        self.assertEqual({i.code for i in p.issues},{'source_review_required'})
        self.assertFalse(any(k.startswith('qbo-') for k in tables(p)))
        self.assertEqual(len(tables(p)['destination-lineage.csv'].rows),0)

    def test_tax_enabled_blocks_invoice_but_review_only_bill_mapping_remains(self):
        c=demo_config(); c['sales_tax_configured']=True
        p=plan(c)
        self.assertEqual({i.code for i in p.issues},{'qbo_sales_tax_configured'})
        self.assertEqual(p.manifest['invoice_candidates']['documents'],0)
        self.assertEqual(p.manifest['bill_review']['documents'],source().summary['bill_count'])

    def test_invoice_import_availability_required(self):
        c=demo_config(); c['invoice_import_available']=False
        self.assertEqual({i.code for i in plan(c).issues},{'invoice_import_not_available'})

    def test_single_currency_required(self):
        c=demo_config(); c['single_currency_usd']=False
        p=plan(c)
        self.assertEqual({i.code for i in p.issues},{'currency_not_verified'})
        self.assertFalse(any(k.startswith('qbo-') for k in tables(p)))

    def test_nonempty_invoice_class_or_header_memo_blocks_candidate(self):
        for kwargs,code in [({'line_class':'Region'},'invoice_class_unsupported'),({'document_class':'Region'},'invoice_class_unsupported'),
                            ({'document_description':'Header notes'},'invoice_header_memo_unsupported')]:
            with self.subTest(kwargs=kwargs):
                rows=[*HEADERS,*transaction('dims',index=1,kind='INVOICE',number='I-1',party='Example Customer A',detail=(('Service Revenue','Support'),),**kwargs)]
                result=convert(render(rows).splitlines())
                self.assertFalse(result.issues)
                p=plan(result=result)
                self.assertIn(code,{i.code for i in p.issues})
                self.assertFalse(any(k.startswith('qbo-invoice') for k in tables(p)))

    def test_bill_dimensions_cannot_be_silently_dropped(self):
        cfg=demo_config(); del cfg['bill_review']['headers']['line_class']
        p=plan(cfg)
        self.assertIn('bill_dimension_unmapped',{i.code for i in p.issues})
        self.assertEqual(len(tables(p)['qbo-bills-review.csv'].rows), 1)
        for kwargs,field in [({'document_class':'Region'},'document_class'),({'document_description':'Header notes'},'document_description')]:
            rows=[*HEADERS,*transaction('dims',index=1,kind='BILL',number='B-1',party='Example Vendor A',detail=(('Hosting Expense',''),),**kwargs)]
            result=convert(render(rows).splitlines())
            self.assertFalse(result.issues)
            p=plan(result=result)
            self.assertIn('bill_dimension_unmapped',{i.code for i in p.issues})
            cfg=demo_config(); cfg['bill_review']['headers'][field]=field
            p=plan(cfg,result)
            self.assertFalse(p.issues)
            self.assertIn(field,tables(p)['qbo-bills-review.csv'].columns)

    def test_missing_item_drops_entire_document_and_not_others(self):
        c=demo_config(); del c['items']['Core Subscription']
        p=plan(c); result=source()
        self.assertEqual({i.code for i in p.issues},{'item_unmapped'})
        mapped=tables(p)['qbo-invoice-candidate-001.csv']; self.assertEqual({r[0] for r in mapped.rows},{'0008'})
        accepted=next(d for d in result.documents if d.number=='0008')
        self.assertEqual(parse_amount(p.manifest['invoice_candidates']['total']),accepted.total)
        self.assertEqual(parse_amount(p.manifest['blocked']['invoice']['total'])+accepted.total,
                         parse_amount(result.summary['invoice_total']))

    def test_income_account_scope_not_inferred(self):
        c=demo_config(); c['items']['Core Subscription']['target_income_account_verified']=False
        self.assertIn('income_account_unverified',{i.code for i in plan(c).issues})
        c=demo_config(); c['items']['Core Subscription']['source_income_account']='Other Account'
        self.assertIn('income_account_unverified',{i.code for i in plan(c).issues})

    def test_missing_customer(self):
        c=demo_config();del c['customers']['Example Customer A']
        self.assertIn('customer_unmapped',{i.code for i in plan(c).issues})

    def test_missing_bill_review_mapping(self):
        c=demo_config();c['bill_review']=None
        p=plan(c); self.assertEqual({i.code for i in p.issues},{'bill_review_not_configured'})
        self.assertFalse('qbo-bills-review.csv' in tables(p))

    def test_item_based_bill_requires_separate_mapper(self):
        rows=[*HEADERS,*transaction('dims',index=1,kind='BILL',number='B-1',party='Example Vendor A',detail=(('Hosting Expense','Item'),))]
        result=convert(render(rows).splitlines())
        self.assertFalse(result.issues)
        p=plan(result=result)
        self.assertIn('bill_item_unsupported',{i.code for i in p.issues})
        self.assertFalse('qbo-bills-review.csv' in tables(p))

    def test_missing_bill_expense_account_blocks_whole_bill(self):
        c=demo_config();del c['bill_review']['accounts']['Software Expense']
        p=plan(c)
        self.assertEqual({i.code for i in p.issues},{'expense_account_unmapped'})
        self.assertEqual(len(tables(p)['qbo-bills-review.csv'].rows),1)
        self.assertEqual(tables(p)['qbo-bills-review.csv'].rows[0][1],'Mapped Vendor B')

    def test_target_vendor_collapse_detects_duplicate_bill(self):
        c=demo_config();c['bill_review']['vendors']['Example Vendor B']='Mapped Vendor A'
        p=plan(c);self.assertEqual({i.code for i in p.issues},{'target_duplicate_bill'})
        self.assertFalse('qbo-bills-review.csv' in tables(p))

    def test_invalid_and_unsafe_config_rejected(self):
        for change in ({'schema_version':True},{'sales_tax_configured':None},{'invoice_import_available':'yes'},
                       {'customers':{'Example Customer A':'=formula'}},{'unexpected_field':True}):
            c=demo_config();c.update(change)
            with self.subTest(change=change), self.assertRaises(ValueError): QboConfig.parse(c)
        c=demo_config();c['bill_review']['headers']['counterparty']=c['bill_review']['headers']['document_number']
        with self.assertRaises(ValueError):QboConfig.parse(c)
        c=demo_config();del c['bill_review']['headers']['line_amount']
        with self.assertRaises(ValueError):QboConfig.parse(c)

    def test_invoice_count_limit_batches_whole_documents(self):
        rows=list(HEADERS)
        for i in range(1,MAX_INVOICES+2):
            rows += transaction('batch',index=i,kind='INVOICE',number=f'I-{i}',party='Example Customer A',detail=(('Service Revenue','Support'),))
        p=plan(result=convert(render(rows).splitlines()))
        self.assertFalse(p.issues)
        self.assertEqual([b['documents'] for b in p.manifest['invoice_batches']],[MAX_INVOICES,1])
        self.assertEqual(len(tables(p)['destination-lineage.csv'].rows),MAX_INVOICES+1)

    def test_invoice_row_limit_batches_without_splitting_document(self):
        rows=list(HEADERS)
        for i in (1,2):
            rows += transaction('batch',index=i,kind='INVOICE',number=f'I-{i}',party='Example Customer A',detail=(('Service Revenue','Support'),)*(MAX_DATA_ROWS//2+1))
        p=plan(result=convert(render(rows).splitlines()))
        self.assertFalse(p.issues)
        self.assertEqual(len(p.manifest['invoice_batches']),2)
        self.assertTrue(all(b['data_rows']<=MAX_DATA_ROWS and b['documents']==1 for b in p.manifest['invoice_batches']))

    def test_overlarge_invoice_not_fragmented(self):
        rows=[*HEADERS,*transaction('batch',index=1,kind='INVOICE',number='I-1',party='Example Customer A',detail=(('Service Revenue','Support'),)*(MAX_DATA_ROWS+1))]
        p=plan(result=convert(render(rows).splitlines()))
        self.assertEqual({i.code for i in p.issues},{'invoice_too_large'})
        self.assertFalse(any(k.startswith('qbo-invoice') for k in tables(p)))


if __name__=='__main__':unittest.main()
