# Entorno de staging

Tarea transversal de infraestructura: preparar un entorno de staging para probar antes de
producción, sin contraseñas y con datos ficticios. **No se crea ni se modifica ningún recurso en la
nube desde este repositorio**: solo se escriben los scripts y la documentación; la otra persona los
revisa y los ejecuta.

## Objetivo

Tener una copia desechable de la plataforma (base de datos + API + front) separada de producción:

| Pieza | Producción | Staging |
| --- | --- | --- |
| Postgres | Supabase de producción | proyecto o rama de Supabase aparte (`database-url-staging`, `database-url-api-staging`) |
| API | Cloud Run `rgb-api` (`europe-west1`) | Cloud Run `rgb-api-staging` (`europe-west1`), misma imagen/Dockerfile |
| Migraciones | Job `rgb-migrar` | Job `rgb-migrar-staging` |
| Acceso a la API | `AUTH_MODE=supabase` | `AUTH_MODE=dev` con el contexto ficticio del estudio de demostración |
| Front | Vercel `main` | Vercel, rama `staging`, variables de Preview solo para esa rama |
| Datos | los reales | `seed_dev` + `seed_demo` (ficticios) y un reset completo |

## Decisiones

1. **Marcador explícito de staging.** La siembra y el reset exigen `RGB_ENV=staging` *y* el flag
   `--staging`. No basta con `--force`, que sigue sirviendo solo para un Postgres no local de
   desarrollo.
2. **Producción sigue siendo imposible de sembrar o resetear.** Además del marcador, la cadena de
   conexión se compara con `PRODUCTION_DB_MARKERS` (lista separada por comas; por defecto incluye
   el identificador del proyecto de Supabase de producción). La comparación mira usuario, host y
   nombre de base, porque el identificador de Supabase viaja en el usuario del pooler
   (`postgres.<ref>`). `ENVIRONMENT=production` o `RGB_ENV=production` se rechazan siempre.
3. **Modo dev en un servidor público.** La API se niega a arrancar con `AUTH_MODE=dev` si
   `RGB_ENV=production`, o si corre en Cloud Run (`K_SERVICE`) sin `RGB_ENV=staging`/`RGB_ENV=local`.
   Así `rgb-api` no puede quedarse en dev por error. `ENVIRONMENT` no decide el modo de acceso (la
   vuelta atrás de emergencia en producción exige un opt-in explícito con `RGB_ENV=local`). En
   local no cambia nada.
4. **Tráfico explícito.** El despliegue de staging crea la revisión con `--no-traffic`, ejecuta el
   Job de migraciones y mueve el 100 % con `update-traffic --to-revisions <revisión>=100`. El
   proyecto ya ha visto quedarse el tráfico fijado a la revisión anterior.
5. **Secretos fuera del código.** Los scripts piden las cadenas de conexión por entrada interactiva
   y guardan versiones en Secret Manager. Nunca se escriben en el repo ni se imprimen.

## Cambios de código

### Backend

- `backend/app/shared/seed_dev.py`
  - `SeedingForbidden` (base de `NonLocalDatabase` y de las negativas de staging).
  - `database_identity()`: host, usuario y nombre de la base sin filtrar credenciales.
  - `production_db_markers()`: lista configurable (`PRODUCTION_DB_MARKERS`, por defecto el
    identificador de producción).
  - `assert_not_production_database()`: producción se rechaza también en el camino de `--force`.
  - `assert_staging_database()`: exige `RGB_ENV=staging`, rechaza entornos de producción y
    cualquier cadena que contenga un marcador de producción.
  - CLI con `--staging` (y `--force` como hasta ahora).
- `backend/app/shared/seed_demo.py`
  - `assert_demo_target(..., staging=..., rgb_env=..., production_markers=...)`: la rama de staging
    usa la guarda anterior; la rama normal conserva exactamente su comportamiento.
  - CLI con `--staging`.
- `backend/app/shared/reset_staging.py` (nuevo)
  - Vacía todas las tablas del esquema actual salvo `schema_migrations` y `phase_config` (filas de
    referencia de la migración 004), desactivando los disparadores de inmutabilidad de forma
    temporal, y vuelve a sembrar `seed_dev` + `seed_demo`.
  - Solo se ejecuta con la guarda de staging. No toca producción.
- `backend/app/shared/config.py`
  - `rgb_env` (`RGB_ENV`) y `production_db_markers` (`PRODUCTION_DB_MARKERS`, separados por comas).
  - `assert_dev_mode_is_safe(settings, *, cloud_run=None)`.
- `backend/app/api/main.py`
  - Llama a la guarda antes de crear la app. Mantiene el aviso cuando dev se usa en staging.

### Front

- `frontend/playwright.config.ts` y `frontend/e2e/staging-smoke.spec.ts`: prueba de humo contra
  `STAGING_URL` (fase, scoring y promoción de una oportunidad ficticia). El test se salta con un
  mensaje claro si falta `STAGING_URL`.
- `frontend/package.json`: dependencia de desarrollo `@playwright/test` y script `test:staging`.

### Scripts (`scripts/staging/`, todos con `set -euo pipefail`)

- `create-resources.sh`: una sola vez; comprueba APIs y permisos, crea los dos secretos (entrada
  interactiva), el Job de migraciones, el servicio `rgb-api-staging`, las variables de Vercel de
  Preview solo para la rama `staging` y deja documentado el alias del dominio. Idempotente.
- `deploy-api.sh`: despliega la rama actual como revisión candidata sin tráfico, prueba la etiqueta,
  actualiza el Job con la misma imagen, ejecuta las migraciones, mueve el tráfico de forma explícita
  y vuelve a comprobar.
- `reset-data.sh`: recupera la cadena del propietario de Secret Manager, pide confirmación y ejecuta
  `reset_staging` (vaciar y resembrar).
- `smoke.sh`: `/api/health` y una ruta de negocio sin sesión (`/api/portfolio`, permitida por
  `AUTH_MODE=dev`).

### Documentación

- `docs/staging.md`: qué es, creación, despliegue antes de cada merge, reset, cambio de rol en modo
  dev, prueba de Playwright, costes y riesgos (API pública en dev con datos ficticios).
- Enlace desde `docs/despliegue.md`.

## Orden TDD

1. Tests de guardas (`backend/tests/shared/test_seed_dev.py`, `test_seed_demo_guard.py`) y de la
   guarda de dev (`backend/tests/api/test_dev_mode_guard.py`). Ejecutarlos en rojo.
2. Implementar las guardas y el reset; tests de integración del reset con Postgres real.
3. Scripts y documentación.
4. Checks: `ruff check backend`, `ruff format --check backend` (0.17.7), pytest de lo tocado,
   `backend/tests/shared`, `backend/tests/api`; `npm run lint` y `npm run typecheck` en `frontend/`;
   `shellcheck` si está instalado.

## Criterios de aceptación

1. `seed_dev`/`seed_demo`/reset solo aceptan staging con `RGB_ENV=staging` + `--staging` y una
   cadena que no contenga ningún marcador de producción; nunca aceptan producción, ni con `--force`.
2. `rgb-api` (Cloud Run) no arranca con `AUTH_MODE=dev` sin `RGB_ENV=staging`/`local`; en local
   sigue funcionando igual.
3. Los cuatro scripts son idempotentes, no contienen secretos y piden las cadenas por entrada
   interactiva.
4. `deploy-api.sh` mueve el tráfico a la revisión recién creada con `update-traffic` explícito.
5. La prueba de Playwright se puede lanzar con `STAGING_URL` y promueve un proyecto ficticio.
6. `docs/staging.md` explica creación, despliegue, reset, roles, costes y riesgos, y está enlazado
   desde `docs/despliegue.md`.
