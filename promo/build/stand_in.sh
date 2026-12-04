#!/usr/bin/env bash
# Local stand-in for the live app, for review and test builds only. It is not the live app.
#
#   setup            create the throwaway database, migrate, load items, import the Guildford rules (no approval)
#   approve NAME     approve the metal-can rule as NAME (a real reviewer, not seed-import), publish the region locally
#   serve            start the API on 127.0.0.1:8000 and the web build on 127.0.0.1:8081
#   stop             stop both
#   teardown         stop, then drop the database
#
# Needs: Postgres 16 and Redis 7 running locally, backend/.venv, and promo/build/web (from `expo export --platform web`).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
BACKEND="$ROOT/backend"
PY="$BACKEND/.venv/bin/python"
BUILD="$ROOT/promo/build"
DB_NAME="whichbin_promo"
DB_URL="postgresql+psycopg://$(whoami)@127.0.0.1:5432/$DB_NAME"

export APP_ENV=development
export DATABASE_URL="$DB_URL"
export REDIS_URL="redis://127.0.0.1:6379/0"
export DEVICE_HASH_SECRET="local-dev-secret"
export OFF_CONTACT="local-dev"
export CORS_ORIGINS='["http://127.0.0.1:8081","http://localhost:8081"]'

cmd="${1:-}"

db_exists() {
  psql -d postgres -tAc "select 1 from pg_database where datname='$DB_NAME'" | grep -q 1
}

setup() {
  db_exists || createdb "$DB_NAME"
  (cd "$BACKEND" && .venv/bin/alembic upgrade head)
  (cd "$BACKEND" && "$PY" -m app.cli items load --file ../data/items.json)
  local rows
  rows=$(psql -d "$DB_NAME" -tAc "select count(*) from rule_versions")
  if [ "$rows" = "0" ]; then
    (cd "$BACKEND" && "$PY" -m app.cli rules import ../data/regions/guildford.json --by seed-import)
  else
    echo "rules already imported ($rows versions); not importing again"
  fi
  echo "setup done. Rules are pending review until a reviewer approves them."
}

approve() {
  local name="${1:-}"
  if [ -z "$name" ] || [ "$name" = "seed-import" ]; then
    echo "STOP: give the reviewer's name, not seed-import. Usage: stand_in.sh approve \"Reviewer Name\"" >&2
    exit 2
  fi
  (cd "$BACKEND" && "$PY" -m app.cli rules approve --item metal-can --by "$name" guildford)
  (cd "$BACKEND" && "$PY" -m app.cli regions publish --accept-unverified-licence guildford)
}

serve() {
  (cd "$BACKEND" && nohup .venv/bin/uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 \
     > "$BUILD/api.log" 2>&1 & echo $! > "$BUILD/.api.pid")
  (cd "$ROOT" && nohup python3 promo/build/serve_web.py promo/build/web 8081 \
     > "$BUILD/serve.log" 2>&1 & echo $! > "$BUILD/.web.pid")
  sleep 4
  echo "api: $(curl -s -m 5 http://127.0.0.1:8000/v1/health)"
  echo "web: HTTP $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8081/)"
}

stop() {
  for f in .api.pid .web.pid; do
    if [ -f "$BUILD/$f" ]; then
      kill "$(cat "$BUILD/$f")" 2>/dev/null || true
      rm -f "$BUILD/$f"
    fi
  done
  echo "stopped"
}

case "$cmd" in
  setup) setup ;;
  approve) shift; approve "$@" ;;
  serve) serve ;;
  stop) stop ;;
  teardown) stop; db_exists && dropdb "$DB_NAME" && echo "dropped $DB_NAME" ;;
  *) echo "usage: $0 {setup|approve NAME|serve|stop|teardown}" >&2; exit 2 ;;
esac
