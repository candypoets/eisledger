"""Host-only fault-injection driver for an explicitly owned FX test environment."""
import argparse
import fcntl
import io
import json
from pathlib import Path
import shlex
import tarfile
from odoo_test_env import Environment, ROOT, OWNER


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tenant',type=Path,required=True)
    args=parser.parse_args()
    tenant=json.loads(args.tenant.read_text())
    root=Path(tenant['root']).resolve()
    if not root.is_relative_to('/srv/eisledger-fx-tests') or tenant.get('createdBy')!=OWNER:
        raise ValueError('Dedicated FX test tenant required')
    controller=Environment(root)
    manifest=controller.read()
    owned=manifest['tenants'][tenant['tenant']]
    if manifest['port']==18089 or owned.get('run')!=tenant['run'] or owned['database']!=tenant['database'] or owned['state']!='acquired':
        raise ValueError('FX environment ownership mismatch')
    controller.doctor()
    with (args.tenant.parent/'run.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        server=controller.owned(controller.docker.containers.get(controller.name+'-odoo'))
        data=io.BytesIO()
        with tarfile.open(fileobj=data,mode='w') as archive:
            archive.add(ROOT/'experiments/jev/workflows/fx_native_edges.py',arcname='eisledger-fx-native-edges.py')
        data.seek(0)
        server.put_archive('/tmp',data)
        command='odoo shell --config=/etc/odoo/odoo.conf --database='+shlex.quote(tenant['database'])+' --no-http --log-level=warn < /tmp/eisledger-fx-native-edges.py'
        result=server.exec_run(['bash','-c',command],user='odoo',workdir='/tmp')
        output=args.tenant.parent/'native-edge-tests.log'
        output.write_bytes(result.output)
        marker=next((line.removeprefix('FX_EDGE_RESULT=') for line in result.output.decode().splitlines() if line.startswith('FX_EDGE_RESULT=')),None)
        if result.exit_code or marker is None:
            raise RuntimeError(f'Native edge tests failed; see {output}')
        print(marker)


if __name__=='__main__':
    main()
