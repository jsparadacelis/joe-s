#!/usr/bin/env bash
# Runs the browser tests (frontend/e2e) against a LOCAL stack with fictitious data.
#
# What it does, in order:
#   1. Creates the database $E2E_DB if it does not exist (never `rgb`), applies the migrations and
#      seeds the fictitious demo study. An existing database is reused, so the suite can be run
#      again on the same data; `--fresh` drops and recreates it first.
#   2. Starts the test-only API (`backend/tests/e2e/app.py`: recorded external services, identity
#      switch, audit read-out) on $API_PORT and the production build of the web app on $WEB_PORT.
#   3. Runs `npm run test:e2e` (portfolio, opportunity-to-preliminary flow and downloads).
#   4. Stops both processes by PID. `--drop` also drops the database.
#
# Usage: scripts/e2e-local.sh [--fresh] [--drop] [--skip-build] [-- <playwright args>]
# Needs: a Postgres at $PG_ADMIN_URL (docker compose up -d db), the backend venv,
# frontend/node_modules and `npx playwright install chromium`.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MAIN_ROOT="$(cd "$ROOT" && cd "$(git rev-parse --git-common-dir)/.." && pwd)"
PYTHON="${PYTHON:-}"
for candidate in "$ROOT/.venv-back/bin/python" "$MAIN_ROOT/.venv-back/bin/python"; do
  [[ -z "$PYTHON" && -x "$candidate" ]] && PYTHON="$candidate"
done
PYTHON="${PYTHON:-$(command -v python3)}"
PG_ADMIN_URL="${PG_ADMIN_URL:-postgresql://rgb:rgb@localhost:54329/rgb}"
E2E_DB="${E2E_DB:-rgb_e2e}"
E2E_DATABASE_URL="${PG_ADMIN_URL%/*}/$E2E_DB"
API_PORT="${API_PORT:-8146}"
WEB_PORT="${WEB_PORT:-3146}"
LOGS="${E2E_LOGS:-$ROOT/frontend/test-results/e2e-logs}"

FRESH=0
DROP=0
SKIP_BUILD=0
PLAYWRIGHT_ARGS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --fresh) FRESH=1 ;;
    --drop) DROP=1 ;;
    --skip-build) SKIP_BUILD=1 ;;
    --) shift; PLAYWRIGHT_ARGS=("$@"); break ;;
    *) echo "Opción desconocida: $1" >&2; exit 2 ;;
  esac
  shift
done

if [[ "$E2E_DB" == "rgb" ]]; then
  echo "E2E_DB no puede ser la base compartida 'rgb'." >&2
  exit 2
fi

mkdir -p "$LOGS"
API_PID=""
WEB_PID=""
cleanup() {
  # Each one runs in its own process group (setsid), so `npm` takes its `next-server` child along.
  [[ -n "$WEB_PID" ]] && { kill -- "-$WEB_PID" 2>/dev/null || kill "$WEB_PID" 2>/dev/null || true; }
  [[ -n "$API_PID" ]] && { kill -- "-$API_PID" 2>/dev/null || kill "$API_PID" 2>/dev/null || true; }
  wait 2>/dev/null || true
  if [[ "$DROP" == 1 ]]; then
    "$PYTHON" - "$PG_ADMIN_URL" "$E2E_DB" <<'PY' || true
import sys
import psycopg
from psycopg import sql

with psycopg.connect(sys.argv[1], autocommit=True) as conn:
    conn.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(sys.argv[2])))
PY
  fi
}
trap cleanup EXIT

wait_for() {
  for _ in $(seq 1 90); do
    curl --fail --silent "$1" >/dev/null && return 0
    sleep 1
  done
  echo "No responde: $1" >&2
  return 1
}

cd "$ROOT"
"$PYTHON" - "$PG_ADMIN_URL" "$E2E_DB" "$FRESH" <<'PY'
import sys
import psycopg
from psycopg import sql

admin_url, name, fresh = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
with psycopg.connect(admin_url, autocommit=True) as conn:
    exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone()
    if exists and fresh:
        conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
        exists = None
    if not exists:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
PY
export DATABASE_URL="$E2E_DATABASE_URL" ENVIRONMENT=testing
"$PYTHON" -m backend.app.shared.migrate
"$PYTHON" -m backend.app.shared.seed_demo

if [[ "$SKIP_BUILD" == 0 || ! -d frontend/.next ]]; then
  NEXT_PUBLIC_AUTH_MODE=dev NEXT_PUBLIC_API_URL="http://127.0.0.1:$API_PORT" \
    npm --prefix frontend run build
fi

AUTH_MODE=dev DEV_STUDY_ID=00000000-0000-0000-0000-00000000de00 DEV_USER_ID=demo-partner \
  DEV_ROLE=partner DEV_QUALIFICATIONS=sponsor \
  CORS_ORIGINS="http://127.0.0.1:$WEB_PORT,http://localhost:$WEB_PORT" \
  setsid "$PYTHON" -m uvicorn backend.tests.e2e.app:create_e2e_app --factory \
  --host 127.0.0.1 --port "$API_PORT" >"$LOGS/api.log" 2>&1 &
API_PID=$!
NEXT_PUBLIC_AUTH_MODE=dev NEXT_PUBLIC_API_URL="http://127.0.0.1:$API_PORT" \
  setsid npm --prefix frontend run start -- --hostname 127.0.0.1 --port "$WEB_PORT" >"$LOGS/web.log" 2>&1 &
WEB_PID=$!

wait_for "http://127.0.0.1:$API_PORT/api/health"
wait_for "http://127.0.0.1:$WEB_PORT/portfolio"

PLAYWRIGHT_TEST_BASE_URL="http://127.0.0.1:$WEB_PORT" E2E_API_URL="http://127.0.0.1:$API_PORT" \
  npm --prefix frontend run test:e2e -- ${PLAYWRIGHT_ARGS[@]+"${PLAYWRIGHT_ARGS[@]}"}
