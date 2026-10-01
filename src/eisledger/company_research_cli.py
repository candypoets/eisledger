"""Small agent-facing client for the public company reference service."""
import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import urlopen


def main():
    parser = argparse.ArgumentParser(description='Search STATEC published accounts by name or RCS; all output is public source evidence.')
    commands = parser.add_subparsers(dest='command', required=True)
    search = commands.add_parser('search')
    identity = search.add_mutually_exclusive_group(required=True)
    identity.add_argument('--name')
    identity.add_argument('--rcs')
    for action in ('profile', 'filings'):
        commands.add_parser(action).add_argument('rcs')
    commands.add_parser('filing').add_argument('filing_id')
    commands.add_parser('status')
    for action in (search, commands.choices['filings']):
        action.add_argument('--limit', type=int, default=10)
        action.add_argument('--offset', type=int, default=0)
    args = parser.parse_args()
    base = os.getenv('EISLEDGER_COMPANY_RESEARCH_URL', 'http://company-research:8080').rstrip('/')
    path = '/v1/company-research/'
    if args.command == 'search':
        path += 'search?' + urlencode({k: v for k, v in vars(args).items() if k != 'command' and v is not None})
    elif args.command in ('profile', 'filings'):
        path += 'companies/' + quote(args.rcs, safe='')
        if args.command == 'filings':
            path += '/filings?' + urlencode({'limit': args.limit, 'offset': args.offset})
    elif args.command == 'filing':
        path += 'filings/' + quote(args.filing_id, safe='')
    else:
        path += 'status'
    try:
        with urlopen(base + path, timeout=20) as response:
            print(json.dumps(json.load(response), ensure_ascii=False, indent=2))
    except (HTTPError, URLError, TimeoutError) as exc:
        print(json.dumps({'error': str(exc), 'hint': 'Record the lookup exception and continue unaffected work.'}), file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == '__main__':
    main()
