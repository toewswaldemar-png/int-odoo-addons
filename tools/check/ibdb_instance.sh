#!/usr/bin/env bash
# A long-lived Odoo on Tower with the CURRENT working tree of int_ibdb, for testing by hand in a browser
# (DB ibdb_ui on odoo_db next to the copy of the old ERP, container ibdb_ui, port 8090, login admin / admin).
# It lives on the PostgreSQL server of the live Odoo because the foreign tables (postgres_fdw) need the database ibdb on the same
# server; it has a database of its own there and touches neither the live database nor the other test instances.
# Run again to update it to the latest working tree (the database is kept; the module is upgraded).
# `ibdb_instance.sh reset` drops the database ibdb_ui and starts from scratch.
set -euo pipefail

HOST="${CHECK_HOST:-unraid}"
BASE=/mnt/user/appdata/fmtest
R="$BASE/ibdbui"
LIVE_CONF=/mnt/user/appdata/odoo/config/odoo.conf
IMAGE=odoo:19.0-hm-test
DB=ibdb_ui
NAME=ibdb_ui
PORT=8090
MODULE=int_ibdb
PG=odoo_db
NET=odoo-net

cd "$(git rev-parse --show-toplevel)"
if [[ "${1:-}" == reset ]]; then
  ssh "$HOST" "docker rm -f $NAME >/dev/null 2>&1; docker exec $PG dropdb -U odoo --if-exists $DB; rm -rf $R"
fi

ssh "$HOST" "docker rm -f $NAME >/dev/null 2>&1 || true; mkdir -p $R/addons $R/config $R/data && chmod 777 $R $R/data; rm -rf $R/addons/*"
tar -c --exclude=__pycache__ $MODULE | ssh "$HOST" "tar -x -C $R/addons"
# The configuration of the live Odoo (it holds the password of the database user) with this instance's own database and no workers.
ssh "$HOST" "grep -v -E '^(db_name|data_dir|addons_path|workers|max_cron_threads|proxy_mode|list_db|x_sendfile) *=' $LIVE_CONF > $R/config/odoo.conf && \
  printf '%s\n' 'db_name = $DB' 'data_dir = /var/lib/odoo' 'addons_path = /mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons' \
  'workers = 0' 'max_cron_threads = 1' 'proxy_mode = False' 'list_db = False' >> $R/config/odoo.conf"
MOUNTS="-v $R/config:/etc/odoo:ro -v $R/addons:/mnt/extra-addons:ro -v $R/data:/var/lib/odoo"

exists="$(ssh "$HOST" "docker exec $PG psql -U odoo -lqt | cut -d'|' -f1 | tr -d ' ' | grep -x $DB || true")"
if [[ -z "$exists" ]]; then
  ssh "$HOST" "docker exec $PG createdb -U odoo -E UTF8 -T template0 $DB"
fi
# Connect the database to the copy of the old ERP (foreign tables); safe to run again.
"$(dirname "$0")/../ibdb/odoo_setup.sh" "$DB"

if [[ -z "$exists" ]]; then
  echo "== install"
  ssh "$HOST" "docker run --rm --network $NET $MOUNTS $IMAGE odoo -c /etc/odoo/odoo.conf -d $DB -i $MODULE \
    --stop-after-init --workers=0 --no-http --log-level=warn --without-demo=all --load-language=de_DE >$R/install.log 2>&1" || {
    ssh "$HOST" "tail -60 $R/install.log"; exit 1; }
  # German for the admin of a fresh database (--load-language only adds the language; the user keeps en_US)
  echo "env.ref('base.user_admin').partner_id.lang = 'de_DE'; env.cr.commit()" | ssh "$HOST" "docker run --rm -i --network $NET $MOUNTS $IMAGE \
    odoo shell -c /etc/odoo/odoo.conf -d $DB --no-http --workers=0 --log-level=warn >>$R/install.log 2>&1" || {
    ssh "$HOST" "tail -60 $R/install.log"; exit 1; }
else
  echo "== upgrade"
  ssh "$HOST" "docker run --rm --network $NET $MOUNTS $IMAGE odoo -c /etc/odoo/odoo.conf -d $DB -u $MODULE --i18n-overwrite \
    --stop-after-init --workers=0 --no-http --log-level=warn >$R/upgrade.log 2>&1" || {
    ssh "$HOST" "tail -60 $R/upgrade.log"; exit 1; }
fi

echo "== start"
ssh "$HOST" "docker run -d --name $NAME --network $NET -p $PORT:8069 $MOUNTS $IMAGE odoo -c /etc/odoo/odoo.conf -d $DB --log-level=info >/dev/null"

ip="$(ssh "$HOST" "hostname -I | awk '{print \$1}'")"
echo "http://$ip:$PORT/odoo   (login: admin / admin)"
