#!/usr/bin/env bash
# Read-only smoke test of the staging API: health and one business route without a session.
#
# With AUTH_MODE=dev the API lets every request through without a token, so a 200 on
# /api/portfolio proves the service, the secret and the database connection work. Set
# STAGING_API_URL to test another URL (for example a tagged candidate).
set -euo pipefail
# shellcheck source=scripts/staging/_common.sh
. "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

require_cmd curl
API_URL="${STAGING_API_URL:-}"
if [ -z "$API_URL" ]; then
    require_cmd gcloud
    require_project
    API_URL="$(gcloud run services describe "$SERVICE" \
        --project "$GCP_PROJECT" \
        --region "$REGION" \
        --format='value(status.url)')"
fi
[ -n "$API_URL" ] || die "No tengo la URL de la API: define STAGING_API_URL."

API_URL="${API_URL%/}"

health="$(curl -fsS --retry 3 --retry-delay 2 "${API_URL}/api/health")"
case "$health" in
    *'"status":"ok"'*) ;;
    *) die "GET /api/health no devolvió status ok." ;;
esac
echo "OK  GET /api/health"

status="$(curl -sS -o /dev/null -w '%{http_code}' "${API_URL}/api/portfolio")"
[ "$status" = "200" ] || die "GET /api/portfolio devolvió ${status} (se esperaba 200 en modo dev)."
echo "OK  GET /api/portfolio (200, sin sesión)"

echo "Smoke de staging correcto: ${API_URL}"
