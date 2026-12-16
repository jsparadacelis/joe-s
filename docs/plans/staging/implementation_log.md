# Implementación · entorno de staging

Plan: [plan.md](plan.md). Rama: `staging-env`. No se ha creado ni modificado ningún recurso de
Google Cloud, Vercel, Supabase, Notion o producción: solo código, scripts y documentación.

## Qué se hizo

### Guardas de datos (backend)

- `backend/app/shared/seed_dev.py`
  - `SeedingForbidden` como base de las negativas; `NonLocalDatabase` sigue siendo la de siempre.
  - `database_identity()` separa host, usuario y nombre de base para buscar los marcadores de
    producción también en el usuario del pooler (`postgres.<ref>`), sin imprimir la cadena.
  - `production_db_markers()` usa `PRODUCTION_DB_MARKERS`; vacío mantiene el marcador de
    producción conocido (`teiegxepgraxxsuisgtb`).
  - `assert_not_production_database()` rechaza una identidad con marcador de producción también en
    el camino de `--force`; producción no se puede sembrar ni con el atajo de desarrollo.
  - `assert_staging_database()` exige `RGB_ENV=staging`, rechaza `ENVIRONMENT` de producción y
    cualquier identidad con un marcador de producción. `--force` no salta esta guarda.
  - CLI con `--staging` además de `--force`.
- `backend/app/shared/seed_demo.py`
  - `assert_demo_target(..., staging=True, rgb_env=..., production_markers=...)` reutiliza la
    guarda de staging; la rama normal conserva su comportamiento (solo local, sin Supabase).
  - `DemoSeedForbidden` hereda de `SeedingForbidden`; el CLI captura la base.
  - `--staging` en el CLI. El docstring ya no dice que solo funcione en local.
- `backend/app/shared/reset_staging.py` (nuevo)
  - Vacía todas las tablas del esquema actual salvo `schema_migrations` y `phase_config`
    (referencia de fases creada por la migración 004), desactivando y reactivando los disparadores
    `USER` en la misma transacción para poder truncar las tablas inmutables.
  - Vuelve a sembrar `seed_dev` + `seed_demo`; es idempotente.
  - CLI que exige `--staging` y aplica la guarda de staging antes de tocar nada.
- `backend/app/shared/config.py`
  - `RGB_ENV` (`rgb_env`) y `PRODUCTION_DB_MARKERS` (`production_db_markers`, separados por comas).
  - `UnsafeDevMode` y `assert_dev_mode_is_safe()`: rechaza `AUTH_MODE=dev` con
    `RGB_ENV=production` y, en Cloud Run (`K_SERVICE`), sin `RGB_ENV=staging`/`local`. `ENVIRONMENT`
    no decide el modo de acceso para no cerrar la vuelta atrás de emergencia documentada en
    `docs/despliegue.md`; el opt-in es explícito (`RGB_ENV=local`).
- `backend/app/api/main.py`
  - La guarda se ejecuta en `create_app()`, no en `Settings`, para que el Job de migraciones pueda
    importar la configuración en producción sin arrancar la API.
  - El aviso de dev queda para staging.

### Pruebas

- `backend/tests/shared/test_seed_dev.py`: guarda de staging, marcadores configurables, mensajes
  sin credenciales y CLI con `--staging`.
- `backend/tests/shared/test_seed_demo_guard.py`: aceptación de staging no productivo, rechazo de
  producción, de `ENVIRONMENT` de producción y de la base de producción incluso con `--force`.
- `backend/tests/shared/test_reset_staging.py` (integración con Postgres real): vaciado, conservación
  de `schema_migrations` y `phase_config`, reactivación de la inmutabilidad, idempotencia y negativas.
- `backend/tests/shared/test_config.py`: `RGB_ENV` y lista de marcadores.
- `backend/tests/test_architecture.py`: la semilla de demostración sigue siendo la única raíz de
  composición extra; el reset de staging queda como su único importador permitido por ser otro punto
  de entrada de línea de comandos, y se comprueba que ni `api/` ni ningún
  `domain`/`application`/`infrastructure` la importan.
- `backend/tests/api/test_dev_mode_guard.py` (nuevo) y `backend/tests/api/test_auth_modes.py`: la
  guarda en `create_app`, Cloud Run sin marcador, staging/local y el opt-in de emergencia.

### Scripts (`scripts/staging/`)

Todos con `set -euo pipefail`, `bash -n` y `shellcheck -x` en verde, sin secretos en el código.

- `_common.sh`: valores por defecto, `require_project`, resolución de la cuenta de servicio,
  `assert_not_production` (nunca imprime la cadena).
- `create-resources.sh`: APIs, dos secretos por entrada oculta, permisos, Job, servicio, variables
  de Vercel (Preview y rama `staging`) y alias del dominio. `STAGING_DOMAIN` es obligatorio (no se
  inventa un subdominio de Vercel). Idempotente.
- `deploy-api.sh`: revisión candidata con `--no-traffic --tag`, comprobación por la etiqueta,
  actualización del Job con la imagen de la revisión, ejecución de migraciones y
  `update-traffic --to-revisions <revisión>=100` explícito; smoke final.
- `reset-data.sh`: lee la cadena del propietario de Secret Manager, comprueba que no es producción,
  pide confirmación y ejecuta `reset_staging --staging`.
- `smoke.sh`: `/api/health` y `/api/portfolio` sin sesión (modo dev).

### Front

- `frontend/playwright.config.ts` y `frontend/e2e/staging-smoke.spec.ts`: prueba contra `STAGING_URL`
  que abre la oportunidad ficticia, entra en su scoring, elige la escala media y la promueve de la
  fase 0 a Inicio. Se salta con un mensaje claro si falta `STAGING_URL`.
- `frontend/package.json`: `@playwright/test` en `devDependencies` y script `test:staging`.
- `frontend/jest.config.js`: ignora `e2e/` para que Jest no intente ejecutar la prueba de
  Playwright.
- `.gitignore`: `test-results`, `playwright-report` y `blob-report`.

### Documentación

- `docs/staging.md`: qué es, riesgos, creación, dominio, primer despliegue, despliegue antes de cada
  merge, vuelta atrás, reset, cambio de rol, Playwright, comprobaciones, costes y rotación de
  secretos.
- `docs/despliegue.md`: enlace a staging y actualización de las variables de Cloud Run y de la
  vuelta atrás de autenticación (la API ya no se queda en dev por error).
- `.env.example`: `RGB_ENV` y `PRODUCTION_DB_MARKERS`.

## Comprobaciones

| Comprobación | Resultado |
| --- | --- |
| `ruff check backend` | sin avisos |
| `ruff format --check backend` (0.17.7) | 516 archivos ya formateados |
| pytest de lo tocado (config, semillas, reset, guarda dev, auth) | 171 pasan |
| pytest `backend/tests/shared` + `backend/tests/api` | 1254 pasan (8:44) |
| pytest `backend/tests/test_architecture.py` + `backend/tests/shared` | 31 + 160 pasan (99 de integración omitidos sin Postgres local) |
| `shellcheck -x scripts/staging/*.sh` + `bash -n` | sin avisos |
| `npm run lint` / `npm run typecheck` | sin errores (2 avisos previos en `auth.test.ts`) |
| Jest (`npx jest`) | 158 suites y 3574 pruebas pasan (los 158 tests de Jest no incluyen `e2e/`) |
| Playwright contra staging real | no ejecutado: no hay recursos creados; el test se salta sin `STAGING_URL` |

No hay pantallazos: el cambio no altera ninguna pantalla; solo añade una prueba de humo de
Playwright. Los scripts de staging no se han ejecutado contra la nube.

## Decisiones y desviaciones

- **`ENVIRONMENT` no bloquea el modo dev.** La guarda de dev se centra en `RGB_ENV` y en Cloud Run,
  como pedía el encargo, y deja un opt-in explícito (`RGB_ENV=local`) para una vuelta atrás de
  emergencia en producción. Las guardas de siembra y reset sí rechazan `ENVIRONMENT=production`.
- **`--force` de `seed_dev` ya no puede tocar producción.** Antes solo miraba el host; ahora
  comprueba los marcadores de producción y rechaza `ENVIRONMENT=production`, sin dejar de permitir
  un Postgres remoto de desarrollo que no sea el de producción.
- **`phase_config` se conserva en el reset.** Son filas de referencia sembradas por la migración 004,
  no datos de negocio; truncarlas rompería la FK de `projects`.
- **El reset desactiva los disparadores `USER`.** Las tablas de auditoría, versiones congeladas y
  promociones tienen disparadores de inmutabilidad que también bloquean `TRUNCATE`; se desactivan y
  se reactivan dentro de la misma transacción.
- **El reset de staging puede importar la semilla de demostración.** RGB-7 declara la semilla como
  raíz de composición de línea de comandos y prohíbe que el código de aplicación la importe. El
  reset de staging también es un punto de entrada de línea de comandos (solo corre tras la guarda
  de staging) y reutiliza `seed_demo` después de vaciar la base; el test de arquitectura lo admite
  como único importador permitido y sigue exigiendo que ni `api/` ni ningún
  `domain`/`application`/`infrastructure` la importen. No se añade a `COMPOSITION_ROOTS` porque no
  cablea ningún adaptador: trunca con psycopg y delega en las dos semillas.
- **El Job y el servicio comparten cuenta de servicio.** `create-resources.sh` resuelve la cuenta
  de Compute, le da acceso a los dos secretos y la fija en ambos recursos.

## Siguiente paso (persona)

1. Crear el proyecto o rama de Supabase de staging y las dos cadenas.
2. `bash scripts/staging/create-resources.sh` con `GCP_PROJECT` y las cadenas por entrada oculta.
3. `bash scripts/staging/deploy-api.sh` y `bash scripts/staging/reset-data.sh`.
4. Configurar el dominio de Vercel y lanzar `STAGING_URL=... npm run test:staging` desde `frontend/`.
