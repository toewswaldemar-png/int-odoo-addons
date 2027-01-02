#!/usr/bin/env bash
# Tests of int_kalender on the Tower with a test database that stays: the first run installs the module,
# every later run only updates it. Never touches the live instance or its database.
#
# Usage (from the repo, Git Bash):  tools/check/kalender_tests.sh [--reset]
#   --reset  drop the kept test database first and install from scratch
#
# Kept on the Tower: $BASE (PostgreSQL data and filestore), the stopped container $PG and the network $NET.
set -euo pipefail

HOST="${CHECK_HOST:-unraid}"
BASE=/mnt/user/appdata/kalender_test
IMAGE=odoo:19.0-hm
NET=kalender_test
PG=kalender_test_pg
RESET=0
[[ "${1:-}" == "--reset" ]] && RESET=1

cd "$(git rev-parse --show-toplevel)"

ssh "$HOST" "rm -rf $BASE/addons && mkdir -p $BASE/addons $BASE/data $BASE/pg && chmod 777 $BASE/data"
tar --exclude=__pycache__ --exclude=node_modules --exclude=.env.local -c int_kalender | ssh "$HOST" "tar -x --no-same-owner -C $BASE/addons && chmod -R a+rX $BASE/addons"

ssh "$HOST" "bash -s" <<EOF
set -u
trap 'docker stop $PG >/dev/null; rm -rf $BASE/addons' EXIT
docker network inspect $NET >/dev/null 2>&1 || docker network create $NET >/dev/null
if docker container inspect $PG >/dev/null 2>&1; then
  docker start $PG >/dev/null
else
  docker run -d --name $PG --network $NET -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD=odoo -e POSTGRES_DB=postgres \
    -v $BASE/pg:/var/lib/postgresql/data postgres:16 >/dev/null
fi
for i in \$(seq 60); do docker exec $PG pg_isready -h 127.0.0.1 -U odoo >/dev/null 2>&1 && break; sleep 2; done
[ $RESET = 1 ] && docker exec $PG dropdb -U odoo --if-exists t && rm -rf $BASE/data/*
installed=\$(docker exec $PG psql -U odoo -d t -Atc "select 1 from ir_module_module where name='int_kalender' and state='installed'" 2>/dev/null)
if [ "\$installed" = 1 ]; then mode="-u int_kalender --i18n-overwrite"; else mode="-i int_kalender --load-language=de_DE"; fi
echo "mode: \$mode"
status=0
start=\$(date +%s)
docker run --rm --network $NET -e HOST=$PG -e USER=odoo -e PASSWORD=odoo \
  -v $BASE/addons:/mnt/extra-addons:ro -v $BASE/data:/var/lib/odoo $IMAGE \
  odoo -d t --db_host $PG --db_user odoo --db_password odoo --data-dir=/var/lib/odoo --no-http \
  \$mode --test-enable --test-tags /int_kalender --stop-after-init </dev/null >$BASE/tests.log 2>&1 || status=\$?
echo "exit \$status after \$(( \$(date +%s) - start )) s"
grep -E 'tests\.stats|tests\.result|FAIL:|ERROR: Test|AssertionError| CRITICAL ' $BASE/tests.log | cut -c1-200 | head -30
grep -q 'tests\.result: 0 failed, 0 error' $BASE/tests.log || status=1
exit \$status
EOF
