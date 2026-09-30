"""One tenant-bound RPC over stdin/stdout. No retries; credential values never output."""
import argparse
import json
import math
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'src'))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--secret', required=True)
    parser.add_argument('--tenant', required=True)
    parser.add_argument('--database', required=True)
    parser.add_argument('--timeout', type=float, default=60)
    args = parser.parse_args()
    if not math.isfinite(args.timeout) or not 0 < args.timeout <= 300:
        parser.error('timeout must be between zero and 300 seconds')
    from eisledger.odoo import OdooCredentials, OdooClient
    credentials = OdooCredentials.from_file(Path(args.secret), expected_tenant_id=args.tenant, expected_database=args.database)
    request = json.load(sys.stdin)
    client = OdooClient(credentials, timeout=args.timeout)
    try:
        result = client.execute_kw(request['model'], request['method'], request.get('args', []), request.get('kwargs', {}))
    except Exception as error:
        message = str(error)
        for private in (credentials.password, credentials.username, credentials.url):
            if private:
                message = message.replace(private, '[redacted]')
        print(json.dumps({'ok': False, 'error': {'type': type(error).__name__, 'message': message[:2000], 'remoteException': getattr(error, 'remote_exception', None)}}))
        return
    print(json.dumps({'ok':True, 'result':result}))

if __name__ == '__main__':
    try:
        main()
    except Exception:
        # A lost reply may follow a committed mutation. Never retry automatically.
        print(json.dumps({'ok':False,'error':'rpc_failed_reconciliation_required'}))
        sys.exit(1)

