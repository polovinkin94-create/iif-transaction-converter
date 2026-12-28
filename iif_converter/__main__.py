"""Command line entry point."""
import argparse
import json
import sys
from pathlib import Path
from .adapters import ADAPTERS
from .core import convert, write_review


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate JSON configuration key.')
        result[key] = value
    return result


def _without_amounts(value):
    if isinstance(value, dict):
        return {k: _without_amounts(v) for k, v in value.items() if k not in {'total', 'invoice_total', 'bill_total'}}
    if isinstance(value, list):
        return [_without_amounts(v) for v in value]
    return value


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description='Validate a tax-free IIF invoice/bill subset and generate review CSVs.')
    parser.add_argument('input', type=Path, help='IIF transaction text, UTF-8 or ASCII')
    parser.add_argument('--out', required=True, type=Path, help='New output directory; parent must exist')
    parser.add_argument('--ar-account', default='Accounts Receivable')
    parser.add_argument('--ap-account', default='Accounts Payable')
    parser.add_argument('--adapter', choices=['canonical', *ADAPTERS], default='canonical')
    parser.add_argument('--config', type=Path, help='Explicit destination mapping JSON for a non-canonical adapter')
    parser.add_argument('--show-amounts', action='store_true', help='Include local financial control totals in stdout (private research only)')
    args = parser.parse_args(argv)
    try:
        if args.input.stat().st_size > 25_000_000:
            raise ValueError('Input exceeds the 25 MB review limit.')
        with args.input.open(encoding='utf-8-sig') as f:
            result = convert(f, ar_account=args.ar_account, ap_account=args.ap_account)
        plan = None
        if args.adapter == 'canonical':
            if args.config:
                raise ValueError('Canonical review has no adapter configuration.')
        else:
            if args.config is None:
                raise ValueError('Destination adapter requires an explicit --config JSON.')
            if args.config.stat().st_size > 5_000_000:
                raise ValueError('Adapter config exceeds the 5 MB review limit.')
            config = json.loads(args.config.read_text(encoding='utf-8'), object_pairs_hook=_unique_pairs)
            if not isinstance(config, dict):
                raise ValueError('Adapter config must be a JSON object.')
            plan = ADAPTERS[args.adapter].plan(result, config)
        write_review(result, args.out, plan)
    except (OSError, UnicodeError, ValueError) as exc:
        print(f'Conversion failed: {exc}', file=sys.stderr)
        return 1
    printed = {'source': result.summary, 'destination': plan.manifest} if plan else result.summary
    print(json.dumps(printed if args.show_amounts else _without_amounts(printed), indent=2))
    return 2 if result.issues or (plan is not None and plan.issues) else 0


if __name__ == '__main__':
    raise SystemExit(main())
