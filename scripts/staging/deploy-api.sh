#!/usr/bin/env bash
# Deploy the current checkout to rgb-api-staging, migrate the staging database and move the
# traffic to the new revision explicitly.
#
# The project has seen the traffic stay pinned to the previous revision after `--no-traffic`
# deployments, so this script never trusts `gcloud run deploy` to move it: it reads the new
# revision name and calls `update-traffic --to-revisions <revision>=100`.
#
# Order: candidate without traffic -> health check on the tagged URL -> migration Job with the
# same image -> move traffic -> smoke test. If anything fails before the traffic move, staging
# keeps serving the previous revision.
set -euo pipefail
# shellcheck source=scripts/staging/_common.sh
. "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

require_cmd gcloud
require_cmd curl
require_project
require_staging_domain
resolve_service_account
cd "$REPO_ROOT"

for secret in "$STAGING_OWNER_SECRET" "$STAGING_API_SECRET"; do
    gcloud secrets describe "$secret" --project "$GCP_PROJECT" >/dev/null 2>&1 ||
        die "Falta el secreto ${secret}: ejecuta scripts/staging/create-resources.sh."
done

TAG="${STAGING_TAG:-staging-candidate}"
ENV_VARS="^@^AUTH_MODE=dev@RGB_ENV=staging@ENVIRONMENT=staging@CORS_ORIGINS=${STAGING_CORS_ORIGINS}"
ENV_VARS+="@DEV_STUDY_ID=${STAGING_DEV_STUDY_ID}@DEV_USER_ID=${STAGING_DEV_USER_ID}"
ENV_VARS+="@DEV_ROLE=${STAGING_DEV_ROLE}@DEV_QUALIFICATIONS=${STAGING_DEV_QUALIFICATIONS}"

echo "Rama: $(git branch --show-current) · commit: $(git rev-parse --short HEAD)"
echo "Desplegando una revisión candidata de ${SERVICE} sin tráfico (tag ${TAG})…"

gcloud run deploy "$SERVICE" \
    --project "$GCP_PROJECT" \
    --region "$REGION" \
    --source backend \
    --allow-unauthenticated \
    --min-instances 0 \
    --max-instances 1 \
    --memory 512Mi \
    --cpu 1 \
    --service-account "$SERVICE_ACCOUNT" \
    --set-env-vars "$ENV_VARS" \
    --set-secrets "DATABASE_URL=${STAGING_API_SECRET}:latest" \
    --no-traffic \
    --tag "$TAG" \
    --quiet

REVISION="$(gcloud run services describe "$SERVICE" \
    --project "$GCP_PROJECT" \
    --region "$REGION" \
    --format='value(status.latestCreatedRevisionName)')"
SERVICE_URL="$(gcloud run services describe "$SERVICE" \
    --project "$GCP_PROJECT" \
    --region "$REGION" \
    --format='value(status.url)')"
TAG_URL="https://${TAG}---${SERVICE_URL#https://}"
[ -n "$REVISION" ] || die "No se pudo leer la revisión recién creada."
[ -n "$SERVICE_URL" ] || die "No se pudo leer la URL del servicio."
echo "Revisión candidata: ${REVISION}"
echo "Comprobando la etiqueta ${TAG_URL}/api/health…"
curl -fsS --retry 6 --retry-delay 5 "$TAG_URL/api/health" >/dev/null

IMAGE="$(gcloud run revisions describe "$REVISION" \
    --project "$GCP_PROJECT" \
    --region "$REGION" \
    --format='value(spec.containers[0].image)')"
[ -n "$IMAGE" ] || die "No se pudo leer la imagen de la revisión ${REVISION}."

echo "Actualizando el Job de migraciones con la misma imagen…"
gcloud run jobs deploy "$JOB" \
    --project "$GCP_PROJECT" \
    --region "$REGION" \
    --image "$IMAGE" \
    --command python \
    --args=-m,backend.app.shared.migrate \
    --service-account "$SERVICE_ACCOUNT" \
    --set-secrets "DATABASE_URL=${STAGING_OWNER_SECRET}:latest" \
    --max-retries 0 \
    --task-timeout 10m \
    --quiet

echo "Ejecutando las migraciones de staging…"
gcloud run jobs execute "$JOB" \
    --project "$GCP_PROJECT" \
    --region "$REGION" \
    --wait \
    --quiet

echo "Moviendo el 100 % del tráfico a ${REVISION} de forma explícita…"
gcloud run services update-traffic "$SERVICE" \
    --project "$GCP_PROJECT" \
    --region "$REGION" \
    --to-revisions "${REVISION}=100" \
    --quiet

echo "Comprobación final contra ${SERVICE_URL}…"
STAGING_API_URL="$SERVICE_URL" bash "$REPO_ROOT/scripts/staging/smoke.sh"
echo "Staging desplegado en ${SERVICE_URL} (revisión ${REVISION})."
