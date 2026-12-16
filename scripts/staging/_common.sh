#!/usr/bin/env bash
# Shared defaults and guards for the staging scripts. Source it after `set -euo pipefail`.
# The scripts never create or change resources unless the person runs them; none contains a
# secret, and none prints a connection string.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export REPO_ROOT

: "${GCP_PROJECT:=$(gcloud config get-value project 2>/dev/null || true)}"
: "${REGION:=europe-west1}"
: "${SERVICE:=rgb-api-staging}"
: "${JOB:=rgb-migrar-staging}"
: "${STAGING_OWNER_SECRET:=database-url-staging}"
: "${STAGING_API_SECRET:=database-url-api-staging}"
# Required: the real staging front domain (a custom domain or the Vercel branch preview URL).
: "${STAGING_DOMAIN:=}"
: "${STAGING_VERCEL_BRANCH:=staging}"
: "${STAGING_FRONT_ORIGIN:=${STAGING_DOMAIN:+https://${STAGING_DOMAIN}}}"
: "${STAGING_CORS_ORIGINS:=${STAGING_FRONT_ORIGIN}}"
: "${STAGING_DEV_STUDY_ID:=00000000-0000-0000-0000-00000000de00}"
: "${STAGING_DEV_USER_ID:=demo-partner}"
: "${STAGING_DEV_ROLE:=partner}"
: "${STAGING_DEV_QUALIFICATIONS:=sponsor}"
: "${PRODUCTION_DB_MARKERS:=teiegxepgraxxsuisgtb}"

die() {
    echo "Error: $*" >&2
    exit 1
}

require_cmd() {
    command -v "$1" >/dev/null 2>&1 || die "Falta el comando '$1'."
}

require_project() {
    [ -n "${GCP_PROJECT:-}" ] || die "Define GCP_PROJECT o configura 'gcloud config set project'."
}

require_staging_domain() {
    [ -n "${STAGING_DOMAIN:-}" ] ||
        die "Define STAGING_DOMAIN con el dominio real del front de staging (sin https://)."
}

# Cloud Run uses the Compute default service account unless another one is configured. It needs
# Secret Manager access; the scripts use the same account for the service and the migration Job.
resolve_service_account() {
    if [ -z "${SERVICE_ACCOUNT:-}" ]; then
        SERVICE_ACCOUNT="$(gcloud iam service-accounts list \
            --project "$GCP_PROJECT" \
            --format='value(email)' 2>/dev/null |
            grep -E -- '-compute@developer\.gserviceaccount\.com$' |
            head -n 1 || true)"
    fi
    [ -n "${SERVICE_ACCOUNT:-}" ] || die "No encuentro la cuenta de servicio de Compute. Define SERVICE_ACCOUNT."
    export SERVICE_ACCOUNT
}

# Refuse a connection string that mentions any configured production identifier.
assert_not_production() {
    local value marker
    value="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
    local -a markers
    IFS=',' read -ra markers <<<"$PRODUCTION_DB_MARKERS"
    for marker in "${markers[@]}"; do
        marker="$(printf '%s' "$marker" | tr '[:upper:]' '[:lower:]')"
        [ -n "$marker" ] || continue
        if [[ "$value" == *"$marker"* ]]; then
            die "La cadena contiene el identificador de producción '$marker'; no se guarda."
        fi
    done
}
