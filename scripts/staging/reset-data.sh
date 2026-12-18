#!/usr/bin/env bash
# Empty the staging database and seed the fictitious development and demo data again.
#
# It reads the owner connection string from Secret Manager (never from the repo), checks that the
# target is not production and asks for confirmation. `schema_migrations` and the phase reference
# rows are kept: the schema is not rebuilt. Apply pending migrations with deploy-api.sh first.
set -euo pipefail
# shellcheck source=scripts/staging/_common.sh
. "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

require_cmd gcloud
require_project
cd "$REPO_ROOT"

PYTHON="${PYTHON:-$REPO_ROOT/.venv-back/bin/python}"
if [ ! -x "$PYTHON" ]; then
    PYTHON="$(command -v python3 || true)"
fi
[ -n "$PYTHON" ] || die "No encuentro Python 3."
"$PYTHON" -c "import psycopg" >/dev/null 2>&1 ||
    die "Falta psycopg. Crea el entorno: python3 -m venv .venv-back && .venv-back/bin/pip install -r backend/requirements-dev.txt"

echo "Leyendo la cadena del propietario de staging desde el secreto ${STAGING_OWNER_SECRET}…"
DATABASE_URL="$(gcloud secrets versions access latest \
    --secret "$STAGING_OWNER_SECRET" \
    --project "$GCP_PROJECT")"
assert_not_production "$DATABASE_URL"

if [ "${1:-}" != "--yes" ]; then
    echo "Esto VACÍA la base de datos de staging y la vuelve a sembrar con datos ficticios."
    read -r -p "Escribe 'staging' para continuar: " answer
    [ "$answer" = "staging" ] || die "Cancelado."
fi

export DATABASE_URL
export RGB_ENV=staging
export ENVIRONMENT=staging
export PRODUCTION_DB_MARKERS
# The API runs as the demo study (DEV_STUDY_ID is the demo id in Cloud Run), so the reset must not
# read the API context: it seeds the canonical development study and the demo study.
export DEV_STUDY_ID=00000000-0000-0000-0000-00000000e001

"$PYTHON" -m backend.app.shared.reset_staging --staging
