#!/bin/sh
set -eu

set -a
. /run/secrets/odoo.env
set +a

exec python3 /acceptance/odoo_admin.py "$@"

