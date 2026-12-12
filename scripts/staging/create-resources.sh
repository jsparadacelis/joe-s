#!/usr/bin/env bash
# Create, once, everything the staging environment needs in Google Cloud and Vercel.
#
# It never runs from CI and never handles a production resource. Secrets are read from a hidden
# prompt and stored in Secret Manager; no value is written to the repo or printed. Running it
# again is safe: existing secrets are kept, the Job and the service are updated in place and the
# Vercel branch variables are replaced.
#
# Prerequisites: gcloud authenticated, billing enabled, a SEPARATE (non-production) Postgres, the
# owner connection string and the `rgb_api` connection string at hand, and the Vercel CLI linked
# to the project. See docs/staging.md.
set -euo pipefail
# shellcheck source=scripts/staging/_common.sh
. "$(dirname "${BASH_SOURCE[0]}")/_common.sh"

require_cmd gcloud
require_project
require_staging_domain
cd "$REPO_ROOT"

ENV_VARS="^@^AUTH_MODE=dev@RGB_ENV=staging@ENVIRONMENT=staging@CORS_ORIGINS=${STAGING_CORS_ORIGINS}"
ENV_VARS+="@DEV_STUDY_ID=${STAGING_DEV_STUDY_ID}@DEV_USER_ID=${STAGING_DEV_USER_ID}"
ENV_VARS+="@DEV_ROLE=${STAGING_DEV_ROLE}@DEV_QUALIFICATIONS=${STAGING_DEV_QUALIFICATIONS}"

echo "Proyecto: ${GCP_PROJECT} · región: ${REGION} · servicio: ${SERVICE}"

gcloud services enable \
    run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com \
    cloudbuild.googleapis.com \
    --project "$GCP_PROJECT" >/dev/null

create_secret_once() {
    local name="$1" prompt="$2" value
    if gcloud secrets describe "$name" --project "$GCP_PROJECT" >/dev/null 2>&1; then
        echo "Secreto ${name}: ya existe, no se toca."
        return
    fi
    read -r -s -p "${prompt} (entrada oculta): " value
    echo
    [ -n "$value" ] || die "La cadena no puede estar vacía."
    case "$value" in
        postgres://* | postgresql://*) ;;
        *) die "La cadena no empieza por postgresql:// (revisa el valor)." ;;
    esac
    assert_not_production "$value"
    printf '%s' "$value" | gcloud secrets create "$name" \
        --project "$GCP_PROJECT" \
        --replication-policy=automatic \
        --data-file=- >/dev/null
    unset value
    echo "Secreto ${name}: creado."
}

create_secret_once "$STAGING_OWNER_SECRET" \
    "Cadena del propietario de la base de staging (postgres.<ref> del pooler)"
create_secret_once "$STAGING_API_SECRET" \
    "Cadena de la API de staging (usuario rgb_api.<ref> del pooler)"

# The Cloud Run service account must be able to read both secrets.
resolve_service_account
for secret in "$STAGING_OWNER_SECRET" "$STAGING_API_SECRET"; do
    gcloud secrets add-iam-policy-binding "$secret" \
        --project "$GCP_PROJECT" \
        --member "serviceAccount:${SERVICE_ACCOUNT}" \
        --role roles/secretmanager.secretAccessor \
        --condition=None \
        --quiet >/dev/null
done
echo "Cuenta de servicio con acceso a los secretos: ${SERVICE_ACCOUNT}"

# Migration Job (the same image/Dockerfile as the API). deploy-api.sh updates it on each run.
gcloud run jobs deploy "$JOB" \
    --project "$GCP_PROJECT" \
    --region "$REGION" \
    --source backend \
    --command python \
    --args=-m,backend.app.shared.migrate \
    --service-account "$SERVICE_ACCOUNT" \
    --set-secrets "DATABASE_URL=${STAGING_OWNER_SECRET}:latest" \
    --max-retries 0 \
    --task-timeout 10m \
    --quiet
echo "Job de migraciones listo: ${JOB}"

# API service. It starts with the API connection string (rgb_api role), never the owner one.
if gcloud run services describe "$SERVICE" --project "$GCP_PROJECT" --region "$REGION" >/dev/null 2>&1; then
    gcloud run services update "$SERVICE" \
        --project "$GCP_PROJECT" \
        --region "$REGION" \
        --service-account "$SERVICE_ACCOUNT" \
        --update-env-vars "$ENV_VARS" \
        --update-secrets "DATABASE_URL=${STAGING_API_SECRET}:latest" \
        --quiet
    echo "Servicio actualizado: ${SERVICE}"
else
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
        --quiet
    echo "Servicio creado: ${SERVICE}"
fi

API_URL="$(gcloud run services describe "$SERVICE" \
    --project "$GCP_PROJECT" \
    --region "$REGION" \
    --format='value(status.url)')"
echo "URL de la API de staging: ${API_URL}"

# Vercel: variables of Preview only for the staging branch. NEXT_PUBLIC_* are baked at build time.
VERCEL_DIR="$REPO_ROOT"
[ -d "$REPO_ROOT/frontend/.vercel" ] && VERCEL_DIR="$REPO_ROOT/frontend"
if command -v vercel >/dev/null 2>&1 && [ -d "$VERCEL_DIR/.vercel" ]; then
    set_vercel_env() {
        local name="$1" value="$2"
        (cd "$VERCEL_DIR" && vercel env rm "$name" preview "$STAGING_VERCEL_BRANCH" --yes >/dev/null 2>&1 || true)
        (cd "$VERCEL_DIR" && printf '%s' "$value" |
            vercel env add "$name" preview "$STAGING_VERCEL_BRANCH" >/dev/null)
        echo "Vercel: ${name} (Preview, rama ${STAGING_VERCEL_BRANCH}) = ${value}"
    }
    set_vercel_env NEXT_PUBLIC_API_URL "$API_URL"
    set_vercel_env NEXT_PUBLIC_AUTH_MODE "dev"
else
    echo "Vercel CLI no está instalado o el proyecto no está enlazado: configura a mano"
    echo "  NEXT_PUBLIC_API_URL=${API_URL}  (Preview, rama ${STAGING_VERCEL_BRANCH})"
    echo "  NEXT_PUBLIC_AUTH_MODE=dev       (Preview, rama ${STAGING_VERCEL_BRANCH})"
fi

if [ -n "${STAGING_DEPLOYMENT_URL:-}" ] && command -v vercel >/dev/null 2>&1; then
    (cd "$VERCEL_DIR" && vercel alias set "$STAGING_DEPLOYMENT_URL" "$STAGING_DOMAIN")
else
    cat <<MSG

Dominio del front de staging: ${STAGING_DOMAIN}
  1. En Vercel → proyecto → Domains, añade ${STAGING_DOMAIN} y asígnalo a la rama ${STAGING_VERCEL_BRANCH}
     (o al despliegue de Preview de esa rama).
  2. O, después del primer despliegue de la rama, con la URL del despliegue:
       vercel alias set <url-del-despliegue> ${STAGING_DOMAIN}
  El dominio debe coincidir con CORS_ORIGINS (${STAGING_CORS_ORIGINS}).
MSG
fi

cat <<MSG

Recursos creados o comprobados. Siguiente paso:
  bash scripts/staging/deploy-api.sh
Después, para sembrar los datos ficticios:
  bash scripts/staging/reset-data.sh
MSG
