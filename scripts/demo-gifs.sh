#!/usr/bin/env bash
# Records one GIF per finished feature against a LOCAL stack with fictitious demo data.
#
# What it does, in order:
#   1. Recreates the `rgb_demo` database (never the test or staging data), applies the migrations
#      and seeds the fictitious demo study (`seed_demo`).
#   2. Builds the web app (dev auth, API on $API_PORT) and starts it on $WEB_PORT.
#   3. Runs the Playwright walkthroughs in `frontend/e2e/demos/*.demo.ts` with video on. The API is
#      restarted for each persona (studio role) a group of walkthroughs needs: in dev auth the role
#      is fixed per API process.
#   4. Turns each video into `demo-gifs/<nn>-<feature>.gif` at the repo root (ignored by git).
#
# Usage: scripts/demo-gifs.sh [--skip-build] [demo-number ...]   e.g. scripts/demo-gifs.sh 05 10
# Needs: a Postgres reachable at $PG_ADMIN_URL (docker compose / staging-db), the backend venv,
# frontend/node_modules, `npx playwright install chromium` and ffmpeg.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# The backend venv lives at the root of the main checkout (also when this runs from a worktree).
MAIN_ROOT="$(cd "$ROOT" && cd "$(git rev-parse --git-common-dir)/.." && pwd)"
PYTHON="${PYTHON:-$MAIN_ROOT/.venv-back/bin/python}"
[[ -x "$PYTHON" ]] || PYTHON="$(command -v python3)"
PG_ADMIN_URL="${PG_ADMIN_URL:-postgresql://rgb:rgb@localhost:54329/rgb}"
DEMO_DB="${DEMO_DB:-rgb_demo}"
DEMO_DATABASE_URL="${PG_ADMIN_URL%/*}/$DEMO_DB"
API_PORT="${API_PORT:-8010}"
WEB_PORT="${WEB_PORT:-3010}"
FPS="${GIF_FPS:-10}"
WIDTH="${GIF_WIDTH:-960}"
MAX_BYTES=$((5 * 1024 * 1024))
OUT="$ROOT/demo-gifs"
RAW="$OUT/raw"
LOGS="$OUT/logs"
STUDY_ID="00000000-0000-0000-0000-00000000de00"

SKIP_BUILD=0
ONLY=()
for arg in "$@"; do
  case "$arg" in
    --skip-build) SKIP_BUILD=1 ;;
    *) ONLY+=("$arg") ;;
  esac
done

# Persona of each walkthrough: "<role> <qualifications> <user>". In dev auth the functions in a
# project come from the studio role and the qualifications (backend/app/access/infrastructure).
persona_of() {
  case "$1" in
    10) echo "technical_lead licensed_signatory demo-technical-lead" ;;
    11 | 12 | 16 | 17 | 18) echo "project_director licensed_signatory demo-project-director" ;;
    *) echo "partner sponsor demo-partner" ;;
  esac
}

mkdir -p "$OUT" "$RAW" "$LOGS"
API_PID=""
WEB_PID=""
cleanup() {
  [[ -n "$WEB_PID" ]] && kill "$WEB_PID" 2>/dev/null || true
  [[ -n "$API_PID" ]] && kill "$API_PID" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT

wait_for() {
  local url="$1"
  for _ in $(seq 1 90); do
    curl --fail --silent "$url" >/dev/null && return 0
    sleep 1
  done
  echo "No responde: $url" >&2
  return 1
}

start_api() {
  local role="$1" qualifications="$2" user="$3"
  [[ -n "$API_PID" ]] && { kill "$API_PID" 2>/dev/null || true; wait "$API_PID" 2>/dev/null || true; }
  (
    cd "$ROOT"
    DATABASE_URL="$DEMO_DATABASE_URL" ENVIRONMENT=testing AUTH_MODE=dev \
      DEV_STUDY_ID="$STUDY_ID" DEV_USER_ID="$user" DEV_ROLE="$role" DEV_QUALIFICATIONS="$qualifications" \
      CORS_ORIGINS="http://127.0.0.1:$WEB_PORT,http://localhost:$WEB_PORT" \
      exec "$PYTHON" -m uvicorn backend.app.api.main:app --host 127.0.0.1 --port "$API_PORT"
  ) >>"$LOGS/api.log" 2>&1 &
  API_PID=$!
  wait_for "http://127.0.0.1:$API_PORT/api/health"
}

echo "== Base de datos $DEMO_DB (solo datos ficticios)"
if command -v psql >/dev/null 2>&1; then
  psql "$PG_ADMIN_URL" -q -c "DROP DATABASE IF EXISTS $DEMO_DB WITH (FORCE)" -c "CREATE DATABASE $DEMO_DB"
else
  container="${PG_CONTAINER:-staging-db-1}"
  docker exec "$container" psql -q -U rgb -d rgb -c "DROP DATABASE IF EXISTS $DEMO_DB WITH (FORCE)" -c "CREATE DATABASE $DEMO_DB"
fi
(cd "$ROOT" && DATABASE_URL="$DEMO_DATABASE_URL" ENVIRONMENT=testing "$PYTHON" -m backend.app.shared.migrate)
(cd "$ROOT" && DATABASE_URL="$DEMO_DATABASE_URL" ENVIRONMENT=testing "$PYTHON" -m backend.app.shared.seed_demo)

export NEXT_PUBLIC_AUTH_MODE=dev
export NEXT_PUBLIC_API_URL="http://127.0.0.1:$API_PORT"
if [[ "$SKIP_BUILD" -eq 0 ]]; then
  echo "== Build del front"
  npm --prefix "$ROOT/frontend" run build >"$LOGS/build.log" 2>&1
fi
echo "== Arranque del front en :$WEB_PORT"
(cd "$ROOT/frontend" && exec node node_modules/.bin/next start --hostname 127.0.0.1 --port "$WEB_PORT") >"$LOGS/web.log" 2>&1 &
WEB_PID=$!

# Walkthroughs in numeric order: later ones may rely on what earlier ones wrote (all demo data).
mapfile -t DEMOS < <(cd "$ROOT/frontend/e2e/demos" && ls -1 [0-9][0-9]-*.demo.ts | sort)
current=""
FAILED=()
for file in "${DEMOS[@]}"; do
  number="${file%%-*}"
  if [[ ${#ONLY[@]} -gt 0 && ! " ${ONLY[*]} " =~ " $number " ]]; then continue; fi
  persona="$(persona_of "$number")"
  if [[ "$persona" != "$current" ]]; then
    echo "== API como: $persona"
    # shellcheck disable=SC2086
    start_api $persona
    current="$persona"
  fi
  wait_for "http://127.0.0.1:$WEB_PORT/portfolio"
  name="${file%.demo.ts}"
  echo "== Grabando $name"
  rm -rf "$ROOT/frontend/demo-results"
  if ! (cd "$ROOT/frontend" && DEMO_BASE_URL="http://127.0.0.1:$WEB_PORT" \
    npx playwright test -c playwright.demos.config.ts "e2e/demos/$file"); then
    echo "!! $name falló; se convierte igualmente el vídeo para revisarlo" >&2
    FAILED+=("$name")
    context="$(find "$ROOT/frontend/demo-results" -name 'error-context.md' | head -1)"
    [[ -n "$context" ]] && cp "$context" "$LOGS/$name.error-context.md"
  fi
  video="$(find "$ROOT/frontend/demo-results" -name 'video.webm' | head -1)"
  [[ -n "$video" ]] || { echo "!! $name: sin vídeo" >&2; continue; }
  cp "$video" "$RAW/$name.webm"

  gif="$OUT/$name.gif"
  fps="$FPS"
  width="$WIDTH"
  for _ in 1 2 3 4; do
    ffmpeg -loglevel error -y -i "$RAW/$name.webm" \
      -vf "fps=$fps,scale=$width:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle" \
      "$gif"
    size=$(stat -c %s "$gif")
    [[ "$size" -le "$MAX_BYTES" ]] && break
    fps=$((fps > 6 ? fps - 2 : fps))
    width=$((width - 160))
    echo "   $name.gif ocupa $((size / 1024)) KB: se repite con fps=$fps y ancho=$width"
  done
  echo "   -> $gif ($(( $(stat -c %s "$gif") / 1024 )) KB)"
done
echo "== Hecho: GIFs en $OUT"
if [[ ${#FAILED[@]} -gt 0 ]]; then
  echo "!! Fallaron: ${FAILED[*]} (detalle en $LOGS)" >&2
  exit 1
fi
