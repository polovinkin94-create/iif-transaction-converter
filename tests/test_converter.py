import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from iif_converter.core import convert, dollars, parse_amount, parse_date, write_review
from iif_converter.demo import HEADERS, demo_config, fictional_cents, fixtures, render

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = fixtures()
SAMPLE, MIXED = FIXTURES['clean.iif'], FIXTURES['mixed-errors.iif']
FIRST = SAMPLE.splitlines()[3:7]
HEADER = render(HEADERS)


def first_only():
    return HEADER + '\n'.join(FIRST) + '\n'


def mutate(field_index, row_index, transform):
    lines = first_only().splitlines()
    row = lines[row_index].split('\t')
    row[field_index] = transform(row[field_index])
    lines[row_index] = '\t'.join(row)
    return '\n'.join(lines) + '\n'


def evaluate(src, **kwargs):
    return convert(src.splitlines(), **kwargs)


class ConversionTests(unittest.TestCase):
    def assert_issue(self, src, code, **kwargs):
        result = evaluate(src, **kwargs)
        self.assertIn(code, {e.code for e in result.issues})
        self.assertEqual(len(result.documents), 0, result)
        self.assertEqual(result.summary['status'], 'review_required')
        return result

    def test_valid_sample_totals_and_lineage(self):
        result = evaluate(SAMPLE)
        self.assertEqual(result.issues, ())
        self.assertEqual([d.kind for d in result.documents], ['INVOICE', 'INVOICE', 'BILL', 'BILL'])
        self.assertEqual(result.documents[0].number, '0007')
        self.assertEqual(result.documents[0].source_line, 4)
        self.assertEqual([l.source_line for l in result.documents[0].lines], [5, 6])
        self.assertEqual(result.documents[2].number, result.documents[3].number)
        for kind, key in [('INVOICE','invoice_total'), ('BILL','bill_total')]:
            docs = [d for d in result.documents if d.kind == kind]
            self.assertEqual(parse_amount(result.summary[key]), sum(d.total for d in docs))
            self.assertEqual(sum(d.total for d in docs), sum(l.amount for d in docs for l in d.lines))
            for d in docs:
                self.assertEqual(d.total, abs(parse_amount(SAMPLE.splitlines()[d.source_line-1].split('\t')[7])))

    def test_mixed_errors_isolates_whole_documents(self):
        result = evaluate(MIXED)
        self.assertEqual(result.summary['rejected_documents'], 4)
        self.assertEqual(result.summary['invoice_total'], evaluate(first_only()).summary['invoice_total'])
        self.assertEqual(result.summary['bill_count'], 0)
        self.assertEqual([e.code for e in result.issues], ['unbalanced', 'duplicate_document', 'duplicate_document', 'unsupported_tax'])
        self.assertEqual(result.documents[0].number, '0007')

    def test_precision_and_exact_cents(self):
        n = fictional_cents('test', 'precision')
        self.assertEqual(parse_amount(dollars(-n)), -n)
        self.assertEqual(parse_amount(dollars(n)), n)
        for value in (dollars(n)+'0', 'NaN', f'{n}e3', '+'+dollars(n), 'Inf', ' '+dollars(n), str(n)*15):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_amount(value)
        self.assert_issue(mutate(7, 3, lambda v: v+'0'), 'invalid_amount')
        self.assert_issue(mutate(7, 5, lambda v: dollars(parse_amount(v)-1)), 'unbalanced')

    def test_invalid_calendar_date(self):
        self.assertEqual(parse_date('2/29/2028').isoformat(), '2028-02-29')
        self.assert_issue(first_only().replace('1/5/2027', '2/29/2027'), 'invalid_date')
        self.assert_issue(first_only().replace('1/5/2027', '2027-01-05'), 'invalid_date')

    def test_due_date_precedes_invoice(self):
        self.assert_issue(first_only().replace('2/28/2027', '1/4/2027'), 'invalid_due_date')

    def test_header_sign(self):
        self.assert_issue(mutate(7, 3, lambda v: '-' + v), 'wrong_header_sign')

    def test_split_sign(self):
        self.assert_issue(mutate(7, 4, lambda v: v.removeprefix('-')), 'wrong_split_sign')

    def test_bill_sign(self):
        bill = HEADER + '\n'.join(SAMPLE.splitlines()[10:14]) + '\n'
        self.assertEqual(evaluate(bill).summary['bill_count'], 1)
        rows = bill.splitlines()
        for index, code in [(3, 'wrong_header_sign'), (4, 'wrong_split_sign')]:
            mutated = list(rows)
            row = mutated[index].split('\t')
            row[7] = dollars(-parse_amount(row[7]))
            mutated[index] = '\t'.join(row)
            self.assert_issue('\n'.join(mutated)+'\n', code)

    def test_blank_document_number(self):
        self.assert_issue(first_only().replace('\t0007\t', '\t\t'), 'invalid_text')

    def test_formula_injection(self):
        self.assert_issue(first_only().replace('Example Customer A', '=HYPERLINK("example")'), 'invalid_text')
        self.assert_issue(first_only().replace('Fictional line', '@formula'), 'invalid_text')

    def test_duplicate_rejects_both_and_case_insensitive_invoice_key(self):
        first = '\n'.join(FIRST).replace('0007','DUP')
        second = first.replace('T-0001', 'T-0010').replace('Example Customer A', 'Another Customer').replace('DUP','dup')
        result = evaluate(HEADER + first + '\n' + second + '\n')
        self.assertEqual(len(result.documents), 0)
        self.assertEqual(sum(e.code == 'duplicate_document' for e in result.issues), 2)

    def test_duplicate_transaction_identity_different_document(self):
        second = '\n'.join(FIRST).replace('0007', '0009')
        self.assert_issue(first_only()+second+'\n', 'duplicate_transaction_id')

    def test_duplicate_split_identity(self):
        self.assert_issue(first_only().replace('S-0001-2', 'S-0001-1'), 'duplicate_split_id')

    def test_missing_end(self):
        self.assert_issue(first_only().removesuffix('ENDTRNS\n'), 'missing_end')

    def test_missing_end_header(self):
        self.assert_issue(first_only().replace('!ENDTRNS\n', ''), 'missing_header')

    def test_missing_end_isolated_before_next_transaction(self):
        first = '\n'.join(FIRST).removesuffix('ENDTRNS')
        second = '\n'.join(FIRST).replace('0007', '0008').replace('T-0001', 'T-0002')
        result = evaluate(HEADER + first + '\n' + second + '\n')
        self.assertEqual(len(result.documents), 1)
        self.assertEqual(result.documents[0].number, '0008')
        self.assertIn('missing_end', {e.code for e in result.issues})

    def test_orphan_split_report(self):
        result = evaluate(HEADER + SAMPLE.splitlines()[4] + '\n')
        self.assertEqual(result.documents, ())
        self.assertIn('orphan_split', {e.code for e in result.issues})

    def test_no_documents(self):
        self.assert_issue(HEADER, 'no_documents')
        self.assert_issue('', 'no_documents')

    def test_missing_split(self):
        self.assert_issue(HEADER + SAMPLE.splitlines()[3] + '\nENDTRNS\n', 'missing_split')

    def test_missing_header_fields(self):
        self.assert_issue(first_only().replace('\tDUEDATE', ''), 'missing_fields')

    def test_excess_columns(self):
        self.assert_issue(first_only().replace('Core Subscription\n', 'Core Subscription\tUNEXPECTED\n'), 'extra_columns')

    def test_invalid_duplicate_header(self):
        self.assert_issue(first_only().replace('\tDUEDATE', '\tDOCNUM', 1), 'invalid_header')

    def test_mismatch_detail_date(self):
        self.assert_issue(mutate(3, 4, lambda v: '1/6/2027'), 'split_date_mismatch')

    def test_mismatch_detail_docnum(self):
        self.assert_issue(mutate(8, 4, lambda v: '0009'), 'split_number_mismatch')

    def test_mismatch_detail_kind(self):
        self.assert_issue(mutate(2, 4, lambda v: 'BILL'), 'split_type_mismatch')

    def test_configurable_control_account(self):
        custom = first_only().replace('Accounts Receivable', '1100 Receivables')
        self.assert_issue(custom, 'wrong_control_account')
        self.assertEqual(len(evaluate(custom, ar_account='1100 Receivables').documents), 1)
        with self.assertRaises(ValueError):
            evaluate(custom, ar_account='same', ap_account='SAME')

    def test_control_account_split_rejected(self):
        self.assert_issue(first_only().replace('Subscription Revenue', 'accounts receivable'), 'control_account_split')

    def test_unmapped_populated_metadata_rejected(self):
        rows=first_only().splitlines()
        rows[0]+='\tCURRENCY'
        rows[3]+='\tEUR'
        self.assert_issue('\n'.join(rows)+'\n','unsupported_field')

    def test_explicit_tax_rejected(self):
        self.assert_issue(first_only().replace('Service Revenue', 'Sales Tax Payable'), 'unsupported_tax')

    def test_unsupported_transaction_type(self):
        self.assert_issue(first_only().replace('INVOICE', 'PAYMENT'), 'unsupported_type')

    def test_invoice_item_required(self):
        self.assert_issue(mutate(10, 4, lambda v: ''), 'invalid_text')

    def test_utf8_bom_and_crlf(self):
        result = convert(('\ufeff' + SAMPLE.replace('\n', '\r\n')).splitlines(keepends=True))
        self.assertEqual(result.summary['status'], 'clean_validation')

    def test_write_does_not_replace_existing_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'review'
            output.mkdir()
            path = output / 'marker.txt'
            path.write_text('preserved')
            with self.assertRaises(FileExistsError):
                write_review(evaluate(SAMPLE), output)
            self.assertEqual(path.read_text(), 'preserved')


class CLITests(unittest.TestCase):
    def run_cli(self, *args, module='iif_converter'):
        return subprocess.run([sys.executable, '-m', module, *map(str, args)], cwd=ROOT,
                              capture_output=True, text=True)

    def test_clean_and_error_fixtures_reproducible_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = self.run_cli('--out', root/'demo', module='iif_converter.demo')
            self.assertEqual(result.returncode, 0, result.stderr)
            for source, code in [('clean.iif', 0), ('mixed-errors.iif', 2)]:
                with self.subTest(source=source):
                    outputs = [root / f'{source}-{i}' for i in range(2)]
                    for out in outputs:
                        completed = self.run_cli(root/'demo'/source, '--out', out, '--show-amounts')
                        self.assertEqual(completed.returncode, code, completed.stderr)
                        self.assertEqual(sorted(p.name for p in out.iterdir()), ['bills.csv', 'errors.csv', 'invoices.csv', 'summary.json'])
                        self.assertEqual(json.loads(completed.stdout), json.loads((out / 'summary.json').read_text()))
                    for name in ('bills.csv', 'errors.csv', 'invoices.csv', 'summary.json'):
                        self.assertEqual((outputs[0]/name).read_bytes(), (outputs[1]/name).read_bytes())
                    with (outputs[0]/'invoices.csv').open(newline='', encoding='utf-8') as f:
                        rows = list(csv.DictReader(f))
                    self.assertEqual(rows[0]['document_number'], '0007')
                    self.assertEqual(sum(parse_amount(row['line_amount']) for row in rows),
                                     parse_amount(json.loads((outputs[0]/'summary.json').read_text())['invoice_total']))

    def test_missing_input_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'review'
            completed = self.run_cli(Path(tmp) / 'missing.iif', '--out', out)
            self.assertEqual(completed.returncode, 1)
            self.assertFalse(out.exists())

    def test_invalid_encoding_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'invalid.iif'
            src.write_bytes(b'\xff\xfe')
            out = Path(tmp) / 'review'
            completed = self.run_cli(src, '--out', out)
            self.assertEqual(completed.returncode, 1)
            self.assertFalse(out.exists())

    def test_generator_is_reproducible_and_seeded(self):
        self.assertEqual(fixtures('alpha'), fixtures('alpha'))
        self.assertNotEqual(fixtures('alpha'), fixtures('beta'))

    def test_stdout_amounts_hidden_by_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertEqual(self.run_cli('--out',root/'demo',module='iif_converter.demo').returncode,0)
            done=self.run_cli(root/'demo'/'clean.iif','--out',root/'review','--adapter','quickbooks-online','--config',root/'demo'/'quickbooks-online-demo.json')
            self.assertEqual(done.returncode,0,done.stderr)
            def check(value):
                if isinstance(value,dict):
                    self.assertFalse({'total','invoice_total','bill_total'} & value.keys())
                    for v in value.values(): check(v)
                elif isinstance(value,list):
                    for v in value: check(v)
            check(json.loads(done.stdout))
            self.assertIn('invoice_total',json.loads((root/'review'/'summary.json').read_text()))

    def test_qbo_cli_requires_config_and_rejects_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(self.run_cli('--out', root/'demo', module='iif_converter.demo').returncode, 0)
            cmd = (root/'demo'/'clean.iif','--out',root/'review','--adapter','quickbooks-online')
            self.assertEqual(self.run_cli(*cmd).returncode, 1)
            config = root/'bad.json'
            config.write_text('{"customers":{},"customers":{}}')
            self.assertEqual(self.run_cli(*cmd,'--config',config).returncode, 1)
            self.assertFalse((root/'review').exists())

    def test_qbo_cli_outputs_validated_candidate_lineage_manifests(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(self.run_cli('--out', root/'demo',module='iif_converter.demo').returncode, 0)
            for input_name, code in [('clean.iif',0),('mixed-errors.iif',2)]:
                out = root/input_name
                result = self.run_cli(root/'demo'/input_name,'--out',out,'--adapter','quickbooks-online','--config',root/'demo'/'quickbooks-online-demo.json','--show-amounts')
                self.assertEqual(result.returncode,code,result.stderr)
                self.assertTrue((out/'destination-manifest.json').exists())
                manifest=json.loads((out/'destination-manifest.json').read_text())
                self.assertEqual(json.loads(result.stdout)['destination'],manifest)
                if code == 0:
                    self.assertTrue((out/'qbo-invoice-candidate-001.csv').exists())
                    self.assertTrue((out/'qbo-bills-review.csv').exists())
                else:
                    self.assertFalse((out/'qbo-invoice-candidate-001.csv').exists())
                    self.assertFalse((out/'qbo-bills-review.csv').exists())


if __name__ == '__main__':
    unittest.main()
