# Despliegue

Front en Vercel, backend en Google Cloud Run (`europe-west1`, Bélgica, dentro de la capa gratuita) y base de datos en Supabase (`eu-west-1`, Irlanda). Hasta el 2026-11-22 la API estuvo en `us-central1`; se movió en RGB-54 porque cada consulta cruzaba el Atlántico (1,3–1,8 s por petición, ver [el plan](plans/RGB-54/plan.md)). Ahora los datos no salen de la UE.

> **Staging:** hay un entorno aparte para probar antes de producción, con su propia base,
> `rgb-api-staging` en Cloud Run, el front desde la rama `staging` de Vercel y datos ficticios.
> Cómo crearlo, desplegarlo, resetearlo y sus riesgos: [docs/staging.md](staging.md).

## 1. Base de datos (Supabase)

1. Crea el proyecto (región UE). Guarda la contraseña de la base de datos; si lleva símbolos (`@`, `/`, `:`, `#`, espacios) rompe la URL, así que usa una de solo letras y números.
2. Copia la cadena del **pooler en modo sesión** (*Project Settings → Database → Connection string → Session pooler*, puerto 5432, usuario `postgres.<ID-del-proyecto>`). Esa es la cadena del **propietario**: se usa para migrar, `bootstrap_member`, `seed_dev` y `seed_demo`, no para la API. La API usa otra cadena con el usuario `rgb_api.<ID-del-proyecto>` (ver «Dos cadenas de conexión», abajo). No uses la conexión directa (`db.<ID>.supabase.co`): en el plan gratuito solo responde por IPv6, que muchas redes y Cloud Run no tienen. El modo transacción también sirve para la API, porque `SET LOCAL ROLE` y `set_config(..., true)` viven dentro de la transacción.
3. Aplica las migraciones desde tu máquina, con la contraseña por entrada interactiva (zsh; en bash, `read -rs -p "Contraseña: " PW`):

   ```bash
   python3 -m venv .venv-back && .venv-back/bin/pip install -r requirements.txt
   read -rs "PW?Contraseña: "; echo
   DATABASE_URL="postgresql://postgres.<ID>:${PW}@<host-del-pooler>:5432/postgres" \
     .venv-back/bin/python -m backend.app.shared.migrate; unset PW
   ```

   Salida esperada: la lista de migraciones nuevas (`001_baseline.sql` … `008_scoring.sql` en una base vacía; `ninguna` si ya está al día). Probado contra Supabase (2026-10-24): `002_multistudy.sql` (rol `rgb_app` y `GRANT`) se aplica sin problemas. Ejecútalo en una terminal normal: dentro de Claude Code, `!` no da entrada interactiva y la contraseña llega vacía.
4. Plan gratuito: Supabase **pausa el proyecto tras una semana sin actividad**. Reactívalo desde el panel o programa un ping que haga una consulta (`/api/health` no toca la base).

### Dos cadenas de conexión (RGB-5)

Desde la migración `017_audit_hardening.sql` hay dos roles y, por tanto, dos secretos:

- **`database-url`** (`postgres.<ID>`, propietario): solo para migraciones, `bootstrap_member`, `seed_dev` y `seed_demo`.
- **`database-url-api`** (`rgb_api.<ID>`): es el que usa la API. `rgb_api` es un rol de login sin propiedad, miembro de `rgb_app`; cada transacción hace `SET LOCAL ROLE rgb_app`. No puede desactivar ni borrar el disparador de auditoría. No tiene permisos propios: solo `USAGE` sobre el esquema para encontrar las tablas por nombre.

En una instalación nueva, el orden es: aplicar las migraciones con `database-url`, crear la contraseña de `rgb_api` y el secreto `database-url-api`, y desplegar o actualizar la API con ese secreto. Para crear el secreto, pide la contraseña por entrada interactiva (no la dejes en el historial):

```bash
read -rs "PW?Contraseña de rgb_api: "; echo
printf '%s' "postgresql://rgb_api.<ID>:${PW}@<host-del-pooler>:5432/postgres" \
  | gcloud secrets create database-url-api --data-file=-; unset PW
```

Si el secreto ya existe, añade una versión nueva con `gcloud secrets versions add database-url-api --data-file=-`. Para rotar la contraseña: `ALTER ROLE rgb_api PASSWORD '…'` desde una terminal propia y una versión nueva del secreto. `database-url` no se toca.

## 2. Backend (Cloud Run)

Requisitos: proyecto de Google Cloud con facturación activada (la capa gratuita lo exige) y `gcloud` instalado.

```bash
PROYECTO=<id-del-proyecto>
REGION=europe-west1  # Tier 1 y cerca del pooler de Supabase (Irlanda); no uses una región de Tier 2

gcloud config set project $PROYECTO
gcloud services enable run.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com cloudbuild.googleapis.com

# Secretos con las dos conexiones a la base de datos (ver «Dos cadenas de conexión»)
printf '%s' 'postgresql://...' | gcloud secrets create database-url --data-file=-
# database-url-api se crea después de aplicar la 017 y poner contraseña a rgb_api.

# Primer despliegue (construye con backend/Dockerfile)
gcloud run deploy rgb-api \
  --source backend \
  --region $REGION \
  --allow-unauthenticated \
  --min-instances 0 --max-instances 2 \
  --memory 512Mi --cpu 1 \
  --set-secrets DATABASE_URL=database-url-api:latest \
  --set-env-vars CORS_ORIGINS=https://<dominio-de-vercel>
```

La API usa `database-url-api` (rol `rgb_api`). El Job de migraciones sigue usando `database-url` (propietario). En una instalación nueva, aplica primero las migraciones con el Job, crea `database-url-api` y después despliega el servicio.

Dale a la cuenta de servicio de Cloud Run el rol `Secret Manager Secret Accessor`. La URL resultante (hoy `https://rgb-api-368607571687.europe-west1.run.app`) es el valor de `NEXT_PUBLIC_API_URL` en Vercel.

Comprobación: `curl https://rgb-api-….run.app/api/health` → `{"status":"ok"}`.

### Migraciones

La imagen **no** migra al arrancar: con escala a cero cada arranque en frío las repetiría. Se aplican en un Cloud Run Job con la misma imagen, antes de cada despliegue:

```bash
gcloud run jobs deploy rgb-migrar \
  --source backend --region $REGION \
  --command python --args=-m,backend.app.shared.migrate \
  --set-secrets DATABASE_URL=database-url:latest
gcloud run jobs execute rgb-migrar --region $REGION --wait
```

El Job usa el secreto `database-url` (propietario), el mismo que se usó para migrar a mano. La API usa `database-url-api` (`rgb_api`): no los intercambies. Si el servicio `rgb-api` se despliega con `database-url`, vuelve a conectar como propietario y puede desactivar el disparador de auditoría.

### Reporte semanal con Claude (RGB-42)

**Nada de esto está creado todavía.** Sin `ANTHROPIC_API_KEY` la API funciona igual y `POST /api/weekly-reports` responde 503 `ai_not_configured`.

Antes de activarlo, una persona debe:

- Aceptar la retención de datos: `claude-opus-5-6` exige 30 días de retención en Anthropic y no está disponible con retención cero. Lo que se envía son códigos de proyecto, fases, cifras y fechas; nunca nombres, clientes, direcciones ni textos libres.
- Crear la clave en la Consola de Claude, con un límite de gasto, y guardarla como secreto (nunca en el repositorio ni en un chat).

Orden: migración 029, secreto, despliegue de la API y Job.

```bash
# La clave se pega en la terminal; no queda en el historial
gcloud secrets create anthropic-api-key --data-file=-

# API: permite generar a mano
gcloud run services update rgb-api --region $REGION \
  --update-secrets ANTHROPIC_API_KEY=anthropic-api-key:latest

# Job semanal, uno por estudio, con la conexión de la API (rol rgb_api, con RLS), no la del propietario
gcloud run jobs deploy rgb-reporte-semanal \
  --source backend --region $REGION \
  --command python --args=-m,backend.app.weekly_report.run,--study,<id-del-estudio> \
  --set-secrets DATABASE_URL=database-url-api:latest,ANTHROPIC_API_KEY=anthropic-api-key:latest \
  --max-retries 1 --task-timeout 10m

# Cada lunes a las 07:00 de Madrid
gcloud services enable cloudscheduler.googleapis.com
gcloud scheduler jobs create http rgb-reporte-semanal \
  --location $REGION --schedule "0 7 * * 1" --time-zone "Europe/Madrid" \
  --uri "https://run.googleapis.com/v2/projects/$PROYECTO/locations/$REGION/jobs/rgb-reporte-semanal:run" \
  --http-method POST --oauth-service-account-email <cuenta-con-permiso-run.invoker>
```

- El comando se puede repetir: si ya hay reporte de la semana no lo toca. Sale con 0 si hay reporte o no hay proyectos en marcha, y con 1 si la generación falla; la causa queda en `ai_runs` (`failure_reason`, `failure_detail`).
- `WEEKLY_REPORT_MODEL` cambia el modelo sin desplegar código.
- Si Claude rechaza la petición por sus filtros, Anthropic la sirve con otro modelo (`fallbacks`); el que respondió queda en `ai_runs.model`.

### Notas

- Escala a cero: la primera petición tras un rato sin uso tarda 6–7 s (arranque en frío). `--min-instances 1` lo evita, pero sale de la capa gratuita (~9–10 $/mes).
- Mientras no exista autenticación (RGB-2) la API usa un estudio y usuario ficticios (`DEV_ESTUDIO_ID`, `DEV_USUARIO_ID`). No publiques endpoints de negocio ni datos reales hasta tenerla.
- **Estudio ficticio de desarrollo.** Las escrituras de la API (por ejemplo `PUT /api/settings/plan/...`) necesitan que exista la fila de `studies` con el id `DEV_STUDY_ID` (por defecto `00000000-0000-0000-0000-00000000e001`); sin ella la clave foránea falla. En local la siembra `bash scripts/dev.sh` con `python -m backend.app.shared.seed_dev` (idempotente, nombre «Estudio de desarrollo»). No es una migración a propósito: producción y Supabase no la reciben, y el script se niega a correr contra un host que no sea local salvo con `--force`; esa excepción tampoco acepta la base de producción (`PRODUCTION_DB_MARKERS`) ni `ENVIRONMENT=production`. Para staging existe la vía explícita `--staging` (ver [staging.md](staging.md)). Cuando llegue la autenticación (RGB-2) los estudios reales se crearán por su propio flujo.
- Topes de los ajustes del plan: semanas enteras entre 1 y 520 (7 valores) y factor de escala entre 0,1 y 10; fuera de rango la API responde 422 con `{detail:{code,message}}` (`invalid_weeks`, `invalid_factor`). Cualquier otra petición mal formada responde 422 con `code: "invalid_request"` (no el `detail` en lista de FastAPI).
- El Dockerfile y las dependencias de Python viven en `backend/`; el contexto de construcción es esa carpeta. `railway.toml` (primera opción, Railway) se eliminó.

### Mantenerlo gratis

La capa gratuita de Cloud Run es por cuenta de facturación y cubre las regiones de Tier 1, `europe-west1` incluida (~180.000 vCPU-s, 360.000 GiB-s y 2 millones de peticiones al mes). Con el tráfico de hoy (unas 600 peticiones al mes) se usa menos del 1 %. Para no salir de ella:

- **Servicio:** `--min-instances 0`, `--max-instances 2` y facturación por petición. No uses `--no-cpu-throttling` ni la facturación por instancia.
- **Imágenes:** cada `--source` sube una imagen a Artifact Registry (`cloud-run-source-deploy`, en la región del servicio). La capa gratuita es de 0,5 GB. El repositorio de `europe-west1` tiene una política de limpieza que guarda las 3 versiones más recientes. Si cambias de región, crea la misma política en la nueva y borra el repositorio antiguo:
  ```bash
  gcloud artifacts repositories set-cleanup-policies cloud-run-source-deploy \
    --location $REGION --policy cleanup.json --no-dry-run
  ```
  con `cleanup.json` = `[{"name":"keep-latest-3","action":{"type":"Keep"},"mostRecentVersions":{"keepCount":3}},{"name":"delete-older","action":{"type":"Delete"},"condition":{"tagState":"any"}}]`.
- **Presupuesto:** «RGB Proyectos 5 USD», con avisos por correo al 20 % (1 $), 50 % y 100 %. Solo avisa: no corta el gasto.
- **Cada mes:** en *Facturación → Informes*, filtra el proyecto y agrupa por servicio. Todo debería salir a 0 (Cloud Run, Artifact Registry, Cloud Build, Secret Manager). Si algo cobra, revisa los puntos de arriba.

## 3. Front (Vercel)

1. Importa el repositorio; en *Root Directory* pon `frontend`. No hace falta `vercel.json`.
2. Variable de entorno `NEXT_PUBLIC_API_URL` = URL de Cloud Run (`https://rgb-api-368607571687.europe-west1.run.app`), fijada en los entornos de producción y de preview (ya está fijada con el valor de Cloud Run). En local se define en `frontend/.env.local` (ver `frontend/.env.example`). Al ser `NEXT_PUBLIC_*`, Next.js la incrusta en el build: si cambia, hay que redesplegar el front para que surta efecto.
3. Añade el dominio de Vercel (y los de preview que uses) a `CORS_ORIGINS` en Cloud Run, separados por comas:
   `gcloud run services update rgb-api --region $REGION --update-env-vars ^@^CORS_ORIGINS=https://a.vercel.app,https://b.vercel.app`
4. `next/font/google` necesita red en el build; en Vercel la hay. Pasar a fuentes locales sigue pendiente (ver [estado](estado.md)).

Hoy el front llama a la API en `/settings`, `/portfolio`, `/projects`, `/opportunities/new`, «Plan y tiempos» (pausas) y `/projects/[code]/scoring`; el resto sigue con datos de ejemplo.

## Datos de demostración (RGB-7)

Un estudio de ejemplo para ver la app con contenido: **«Estudio de demostración (ficticio)»**, 9 personas y 8 proyectos ficticios repartidos entre las fases 0 y 6. Todo es inventado: correos `@example.com`, nombres y clientes imaginarios, sin ningún dato de titularidad.

### Cómo ejecutarla en local

```bash
npm --prefix frontend run seed                 # Postgres + migraciones + siembra
# equivale a:
bash scripts/seed-demo.sh
# o, con la base local ya levantada y migrada:
python -m backend.app.shared.seed_demo
```

Es idempotente: si el estudio de demostración ya tiene proyectos no escribe nada («ya existía (sin cambios)»). La auditoría es inalterable, así que no hay «reiniciar»: para empezar de cero recrea la base local (`docker compose down -v` y vuelve a ejecutar). Corre en una sola transacción: o queda entera o no queda nada.

### Por qué nunca en producción

La siembra no es una migración y se protege por varias vías (con tests):

1. **Siempre se niega**, incluso con `--force`, si `ENVIRONMENT` no es de desarrollo (`development`, `dev`, `local`, `test`; `production`, `staging` o vacío se rechazan) o si el host contiene `supabase` o `pooler`.
2. `scripts/seed-demo.sh` comprueba el destino **antes de migrar** con `python -m backend.app.shared.seed_demo --check-only`: si se rechaza, sale con error sin tocar la base y `schema_migrations` no cambia.
3. Reutiliza `assert_local_database`: un host que no sea local exige `--force` (solo para un Postgres propio, p. ej. en una red de Docker).
4. Usa un estudio **propio y fijo** (`00000000-0000-0000-0000-00000000de00`), distinto de `DEV_STUDY_ID` (`...e001`). Si ese id existe con otro nombre, aborta. Corre como el rol `rgb_app` con la RLS del estudio de demostración: no puede ver ni tocar otro estudio ni la tabla de miembros reales.
5. Los mensajes de error nunca incluyen la URL ni credenciales.
6. Quien actúa es `seed` (no una persona) en la auditoría, las promociones, el scoring, las pausas y las asignaciones. Ninguna acción de IA interviene.

### Qué crea

| Elemento | Detalle |
| --- | --- |
| Personas (`study_members`, estado `active`, `user_id` inventado) | las de la tabla de abajo; no se crea ninguna cuenta de Supabase |
| Proyectos | 2 en fase 0 (uno por encima y otro por debajo del umbral), y uno en cada fase de la 1 a la 6 |
| Pausas | una activa (fase 2, en plazo) y una vencida (fase 4) |
| Semáforo | verde (fases 1 y 6), ámbar (fase 3), rojo (fase 5); las pausas aparecen como «En pausa» |
| Equipo por proyecto (`project_members`) | director de proyecto, líder técnico, arquitecta y sponsor desde la fase 2; firmante habilitado desde la 4; dirección facultativa y colaborador de obra en la 6 |
| Referencias catastrales | 20 caracteres con prefijo `FICT` y marca `DEMO` (p. ej. `FICT0001DEMO0001ZZZZ`): pasan la validación pero **no existen** (una real empieza por 7 dígitos). Ninguna consulta al Catastro |

La siembra usa los casos de uso reales (alta de oportunidad, scoring, inicio, ficha, brief, promociones, pausas, asignaciones) para que el estado sea coherente. Donde aún no hay caso de uso (entregables de las fases 3 a 5 y los campos de seguimiento) escribe directamente y lo deja en la auditoría como `seed`.

### Cómo entrar a la demo

Sin cuentas reales: arranca la API con `AUTH_MODE=dev` y el contexto de la persona que quieras en `.env`:

```
AUTH_MODE=dev
DEV_STUDY_ID=00000000-0000-0000-0000-00000000de00
DEV_USER_ID=<user_id>
DEV_ROLE=<rol>
DEV_QUALIFICATIONS=<cualificaciones, separadas por comas>
```

| Persona | Correo | `DEV_USER_ID` | `DEV_ROLE` | `DEV_QUALIFICATIONS` |
| --- | --- | --- | --- | --- |
| Socia (también sponsor) | `socio@example.com` | `demo-partner` | `partner` | `sponsor` |
| Director | `director@example.com` | `demo-director` | `director` | |
| Directora de proyecto | `director.proyecto@example.com` | `demo-project-director` | `project_director` | |
| Líder técnico | `lider.tecnico@example.com` | `demo-technical-lead` | `technical_lead` | |
| Arquitecta | `arquitecta@example.com` | `demo-architect` | `architect` | |
| Colaborador de obra | `colaborador.obra@example.com` | `demo-site-collaborator` | `site_collaborator` | |
| Administración | `administracion@example.com` | `demo-administration` | `administration` | |
| Arquitecto firmante habilitado | `firmante@example.com` | `demo-licensed-signatory` | `architect` | `licensed_signatory` |
| Arquitecta con dirección facultativa | `direccion.facultativa@example.com` | `demo-site-management` | `architect` | `site_management` |

En modo `dev` la autoridad por fase sale del rol y las cualificaciones de `.env` (no de las asignaciones por proyecto, que se ven en la API y en cuanto se active `AUTH_MODE=supabase`). Para promover en las fases 2 y 3 usa `project_director`; en la 4 y la 5, `architect` con `licensed_signatory`; en la 6, `architect` con `site_management`.

## Puesta al día: migraciones 006–008 y backend (hecha el 2026-10-25)

Estaba pendiente: producción tenía migradas la 001–005 y el backend anterior, y `main` añade `006_opportunities`, `007_pauses` y `008_scoring`. Queda hecha así:

- **Migraciones:** aplicadas en Supabase con el MCP (`apply_migration`, una por una y en orden) y registradas a mano en `schema_migrations` (`006_opportunities.sql`, `007_pauses.sql`, `008_scoring.sql`) para que el migrador del repo no las repita. No se usó el Job `rgb-migrar`.
- **Backend:** `gcloud run deploy rgb-api --source backend --region us-central1` desde la rama `docs/deploy-checklist` (commit `c1a59ec`, que no cambia código del backend respecto de `main`). Revisión nueva `rgb-api-00004-zp6` con el 100 % del tráfico; la anterior, `rgb-api-00003-5xn`. Se conservaron secretos y variables.
- **Comprobado (solo lectura):** `/api/health` 200 `ok`; `/api/portfolio` 200 con `projects` vacío; `/api/settings/scoring` 200 con los pesos por defecto (todos 1.0, umbral 60); `/api/projects/PRY-0000-000/pauses` 404 con `{detail:{code:"project_not_found",…}}`. No se lanzó ningún `POST`/`PUT`.
- **Sin hacer a propósito:** la siembra del estudio ficticio (paso 3). Hasta que se decida, las escrituras contra producción (alta de oportunidad, pausas, scoring, ajustes) fallarán por clave foránea.
- **Vuelta atrás:** `gcloud run services update-traffic rgb-api --to-revisions rgb-api-00003-5xn=100`.

### Puesta al día: migración 009 y RGB-16 (hecha el 2026-10-25)

- **Migración:** `009_project_plans` aplicada con el MCP de Supabase y registrada a mano en `schema_migrations` (`009_project_plans.sql`).
- **Backend:** `gcloud run deploy rgb-api --source backend --region us-central1` desde `main` (`8217d84`). Revisión `rgb-api-00005-9tj` con el 100 % del tráfico; la anterior, `rgb-api-00004-zp6`. Vuelta atrás: `gcloud run services update-traffic rgb-api --to-revisions rgb-api-00004-zp6=100`.
- **Estudio ficticio sembrado** en producción por decisión expresa de la persona responsable: fila `studies` con `00000000-0000-0000-0000-00000000e001` y nombre «Estudio de desarrollo», insertada con el MCP (equivale a `seed_dev --force`). Las escrituras ya no fallan por clave foránea. Sigue valiendo solo mientras la API use el contexto ficticio (RGB-2).
- **Comprobado (solo lectura):** `/api/health`, `/api/portfolio`, `/api/settings/scoring` en 200 y `/api/projects/PRY-0000-000/plan` en 404 con `project_not_found` (la ruta nueva existe).

### Puesta al día: RGB-17 y RGB-19 (hecha el 2026-10-25)

- **Sin migraciones:** RGB-17 (ficha del proyecto, lectura y edición) y RGB-19 (promoción a Briefing y ficha v1) no tocan el esquema; usan `exit_deliverables`, `frozen_versions` y `project_plans` ya existentes.
- **Backend:** `gcloud run deploy rgb-api --source backend --region us-central1` desde `main` (`17d9e0a`). Revisión `rgb-api-00006-r42` con el 100 % del tráfico; la anterior, `rgb-api-00005-9tj`. Vuelta atrás: `gcloud run services update-traffic rgb-api --to-revisions rgb-api-00005-9tj=100`.
- **Comprobado (solo lectura):** `/api/health`, `/api/portfolio` y `/api/settings/scoring` en 200; `/api/projects/PRY-0000-000/sheet` y `/plan` en 404 con `project_not_found` (las rutas existen). No se lanzó ningún `POST`/`PUT`.

### Puesta al día: RGB-2, RGB-4, RGB-4b, RGB-2b y RGB-18 (hecha el 2026-10-26)

- **Migraciones:** `010_study_members` y `011_project_members` aplicadas con el MCP de Supabase (`apply_migration`, en orden) y registradas a mano en `schema_migrations` (`010_study_members.sql`, `011_project_members.sql`). La 010 se aplicó sin errores con el rol `postgres` de Supabase (el `GRANT/REVOKE CREATE` alrededor de `ALTER FUNCTION … OWNER` funciona). Comprobado: RLS forzada, `resolve_member` propiedad de `rgb_member_resolver`, que no puede crear objetos; ninguna tabla sin RLS; `rgb_app` no puede modificar `project_members`; ambas tablas vacías.
- **Backend:** `gcloud run deploy rgb-api --source backend --region us-central1` desde `main` (`6a90af1`). Revisión `rgb-api-00007-5tc` con el 100 % del tráfico; la anterior, `rgb-api-00006-r42`. Vuelta atrás: `gcloud run services update-traffic rgb-api --to-revisions rgb-api-00006-r42=100`. Secretos y variables intactos: **sin `AUTH_MODE`, es decir `dev`**.
- **Comprobado (solo lectura):** `/api/health`, `/api/me` (`partner`, el usuario de desarrollo), `/api/portfolio`, `/api/settings/scoring`, `/api/settings/plan` y `/api/members` en 200, y `/api/projects/PRY-0000-000/members` en 404 con `project_not_found` (la ruta existe). No se lanzó ningún `POST`/`PUT`/`DELETE`.
- **Front:** Vercel despliega solo al mergear en `main`; despliegue de producción `READY` sobre `6a90af1`. Sin `NEXT_PUBLIC_AUTH_MODE`, queda en `dev`: `/login`, `/login/mfa` y `/auth/callback` redirigen a `/`, `/portfolio`, `/projects` y `/settings` cargan y el CORS con la API es correcto.
- **Qué NO se hizo a propósito:** activar el acceso con usuarios. Sigue el orden de la sección siguiente: Google en Supabase y primer socio → `NEXT_PUBLIC_AUTH_MODE=supabase` y variables de Supabase en Vercel (redesplegar) → solo entonces `AUTH_MODE=supabase` en Cloud Run.
- **Qué cambia ya en producción con el usuario de desarrollo (socio):** nada visible. Con otro rol o con el acceso activado, puntuar, cambiar ajustes y dar de alta oportunidades queda para los roles de la política (RGB-4/4b), y las fases 2 y 3 las promueve el director de proyecto asignado a ese proyecto.

### Puesta al día: RGB-55 (hecha el 2026-12-02)

- **Backend:** `gcloud run deploy rgb-api --source backend --region europe-west1` desde `main` (`8b86137`). Revisión `rgb-api-00002-9wd` con el 100 % del tráfico; la anterior, `rgb-api-00001-7t7`. Vuelta atrás: `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00001-7t7=100`. Sin migraciones (la última sigue siendo la 016). Variables y secretos intactos (`AUTH_MODE=supabase`).
- **Comprobado:** `/api/health` en 200 `ok`, un endpoint de negocio sin token en 401 y ningún error en los logs de la revisión nueva.
- **Pendiente:** medir `GET /api/projects/{code}` con una sesión real (criterio de RGB-55: mediana ≤ 120 ms).
- **Front:** sin cambios; Vercel publicó `main` al mergear.

La guía de abajo se conserva como referencia del procedimiento.

1. **Antes:** CI en verde en `main` y `curl https://rgb-api-368607571687.europe-west1.run.app/api/health` responde `ok`.
2. **Migraciones (en este orden, una sola ejecución):** `006`, `007`, `008` solo crean tablas nuevas (con RLS; `opportunity_scorings` es de solo inserción), sin tocar datos existentes. Aplícalas con el Job (`gcloud run jobs deploy rgb-migrar …` y `execute --wait`, ver arriba) o a mano con `python -m backend.app.shared.migrate`. Salida esperada: `006_opportunities.sql, 007_pauses.sql, 008_scoring.sql`. El migrador corre cada archivo en su transacción: si una falla, las anteriores quedan aplicadas y se puede reintentar.
3. **Estudio ficticio:** las escrituras (alta de oportunidad, pausas, scoring, ajustes) fallan por clave foránea si no existe la fila de `studies` con `DEV_STUDY_ID`. La siembra no es una migración y la guarda de producción impide ejecutarla contra la base de producción (identificadores en `PRODUCTION_DB_MARKERS` y `ENVIRONMENT=production` se rechazan aunque se pase `--force`). El procedimiento histórico con `seed_dev --force` ya no es una vía válida; producción tiene datos reales y `AUTH_MODE=supabase`, así que no debe recibir datos de demostración.
4. **Backend:** `gcloud run deploy rgb-api --source backend --region $REGION` (conserva secretos y variables del servicio actual).
5. **Comprobar (solo lectura):** `GET /api/health`, `GET /api/portfolio` (200 con `projects` vacío o con las filas sembradas), `GET /api/settings/scoring` (200 con los pesos por defecto) y `GET /api/projects/PRY-0000-000/pauses` (404 con `{detail:{code,message}}`, no el 404 genérico de ruta). No lances `POST`/`PUT` de prueba contra Cloud Run: la API es pública, sin autenticación, y cada escritura queda en la auditoría.
6. **Front:** no hace falta redesplegar (`NEXT_PUBLIC_API_URL` ya está fijada). Abre `/portfolio` y `/projects` en producción y comprueba que cargan.
7. **Vuelta atrás:** el backend se revierte con `gcloud run services update-traffic rgb-api --to-revisions <revisión-anterior>=100`; las migraciones solo añaden tablas, así que se pueden dejar aplicadas con el backend anterior.

## Activar el acceso con usuarios (RGB-2)

Hasta ahora la API corre con un estudio y un usuario ficticios (`AUTH_MODE=dev`, el valor por defecto). Esta sección pasa la API a `AUTH_MODE=supabase`: cada petición lleva el token de Supabase Auth y solo entran personas invitadas. Plan y reglas: [docs/plans/RGB-2/plan.md](plans/RGB-2/plan.md).

**Estado: nada de esto está activado ni verificado contra servicios reales.** El código y la migración 010 están probados en local con claves y tokens generados en los tests. Por verificar con servicios reales: el inicio de sesión con Google, el nivel `aal2` tras el segundo factor (TOTP) y los claims reales del token (`email`, `aal`, `user_metadata.email_verified`, firma ES256). Microsoft queda pendiente: no se configura en esta entrega.

### 1. Google (Google Cloud y Supabase)

1. En Google Cloud → APIs y servicios → Credenciales, crea un **ID de cliente OAuth** de tipo **Aplicación web**.
2. En «URI de redirección autorizados» añade exactamente `https://teiegxepgraxxsuisgtb.supabase.co/auth/v1/callback`.
3. En Supabase → Authentication → Providers → **Google**: actívalo y pega el **Client ID** y el **Client Secret** directamente en el panel. Nunca los pegues en un chat, en un issue ni en el repo.
4. En Supabase → Authentication → **URL Configuration**: **Site URL** = el dominio de Vercel; en «Redirect URLs» añade también `http://localhost:3000` (y su ruta de retorno cuando exista RGB-2b).
5. En Supabase → Authentication → **Multi-Factor** (MFA): activa **TOTP**. Solo el socio exige `aal2` (desde RGB-53; antes también director y administración); sin el segundo factor la API responde 403 `mfa_required` (salvo con el interruptor apagado, `MFA_REQUIRED=false`: ver el apartado 6).
6. Comprueba en el proyecto que las claves de firma de los tokens son asimétricas (ES256). La API solo acepta ES256; un proyecto con el secreto HS256 antiguo daría 401 a todos los tokens.

### 2. Variables en Cloud Run

| Variable | Valor | Notas |
| --- | --- | --- |
| `AUTH_MODE` | `dev` (por defecto) o `supabase` | Con `supabase` los endpoints de negocio exigen `Authorization: Bearer <token>`; `/api/health` sigue público. Un valor distinto no arranca. |
| `SUPABASE_URL` | `https://teiegxepgraxxsuisgtb.supabase.co` | Obligatoria con `AUTH_MODE=supabase`: sin ella la API no arranca. De ahí salen el emisor del token y las claves públicas (`/auth/v1/.well-known/jwks.json`). |
| `ENVIRONMENT` | `production` | Informativo para los datos y las guardas de siembra. No decide el modo de acceso. |
| `RGB_ENV` | vacío | Marca explícita de entorno. `production` impide `AUTH_MODE=dev`; en Cloud Run, dev solo se permite con `staging` o `local`. |
| `MFA_REQUIRED` | `true` (por defecto) o `false` | RGB-58. Con `false` la API no exige el segundo factor al socio. Vacía o con un valor distinto de `true`/`false` (también `0`, `off` o `FALSE`), la API no arranca. Ver el apartado 6. |

```bash
gcloud run services update rgb-api --region $REGION \
  --update-env-vars AUTH_MODE=supabase,ENVIRONMENT=production,SUPABASE_URL=https://teiegxepgraxxsuisgtb.supabase.co
```

### 2b. Variables del front en Vercel (RGB-2b)

| Variable | Valor | Notas |
| --- | --- | --- |
| `NEXT_PUBLIC_AUTH_MODE` | `dev` (por defecto) o `supabase` | Con `dev` el front no cambia: sin pantalla de acceso, sin cabecera nueva y sin variables de Supabase. Un valor distinto falla. |
| `NEXT_PUBLIC_SUPABASE_URL` | `https://teiegxepgraxxsuisgtb.supabase.co` | Obligatoria con `supabase`; sin ella el front falla con un mensaje claro. |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | clave **publicable** del proyecto | Obligatoria con `supabase`. Nunca la `service_role`. Se fija en el panel de Vercel, no en el repo. |
| `NEXT_PUBLIC_MFA_REQUIRED` | `true` (por defecto) o `false` | RGB-58. Con `false` el front no pide el segundo factor. Vacía cuenta como `true`; otro valor falla. Ver el apartado 6. |

Son `NEXT_PUBLIC_*`: Next las incrusta en el build, así que cambiar cualquiera exige **redesplegar** el front. La sesión va en cookies (`@supabase/ssr`); el `proxy` de Next refresca la sesión y redirige a `/login`, y las páginas que leen la API en el servidor envían el token leído de esas cookies. Rutas nuevas: `/login`, `/login/mfa` y `/auth/callback`. Añade `https://<dominio-de-vercel>/auth/callback` a «Redirect URLs» de Supabase (y `http://localhost:3000/auth/callback` para local).

### 3. Orden recomendado

1. **Migración 010** (`study_members` y la función `resolve_member`): pruébala antes en una rama de Supabase o, si no, con cuidado y en una ventana tranquila. Crea el rol `rgb_member_resolver` y cambia el propietario de la función; para eso concede `CREATE` sobre el esquema a ese rol solo durante la migración y lo revoca justo después, de modo que se aplica con el rol `postgres` (no superusuario). Aplícala con el Job de migraciones, como las anteriores.
2. **Desplegar el backend con `AUTH_MODE=dev`**: nada cambia para quien ya lo usa. Comprueba `/api/health` y una lectura.
3. **Primer socio (bootstrap).** El primero no puede invitarse a sí mismo. Desde una terminal propia, pidiendo `DATABASE_URL` por entrada interactiva (que no quede en el historial ni en un chat):

   ```bash
   read -rs -p "DATABASE_URL: " DATABASE_URL && export DATABASE_URL
   python -m backend.app.shared.bootstrap_member --study <id-del-estudio> --email <email> --role partner
   ```

   Es idempotente y solo deja una invitación pendiente (con su evento de auditoría); la persona la activa al entrar por primera vez con ese correo verificado. El estudio debe existir ya.
4. **Comprobar** con la API aún en `dev`: que la fila existe en `study_members` con estado `invited`.
5. **Pasar a `AUTH_MODE=supabase`:** `gcloud run services update rgb-api --region $REGION --update-env-vars AUTH_MODE=supabase`. Comprueba que sin token un endpoint de negocio responde 401 `unauthenticated` y que `/api/health` sigue en 200. Con RGB-2b el front ya envía el token, pero hazlo **después** de los pasos de front siguientes.

**Orden de activación completo (back y front):**

1. Desplegar el front con `NEXT_PUBLIC_AUTH_MODE=dev` (o sin la variable): nada cambia.
2. Configurar Google en Supabase (apartado 1) y crear al primer socio (paso 3).
3. En Vercel, fijar `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY` y `NEXT_PUBLIC_AUTH_MODE=supabase`, y redesplegar el front. Comprobar que `/login` se muestra y que el primer socio entra y da de alta el doble factor.
4. Con el front ya en `supabase`, pasar Cloud Run a `AUTH_MODE=supabase` (paso 5).

### 4. Vuelta atrás

En producción no se vuelve a `dev` sin querer: en Cloud Run la API se niega a arrancar con `AUTH_MODE=dev` salvo que `RGB_ENV` sea `staging` o `local`, y `RGB_ENV=production` también lo impide. Para una vuelta atrás de emergencia hay que hacer el opt-in explícito (`AUTH_MODE=dev,RGB_ENV=local`), comprobar `/api/health` y volver a `AUTH_MODE=supabase` en cuanto se arregle el acceso. Lo normal es probar sin acceso en [staging](staging.md). En el front, vuelve a `NEXT_PUBLIC_AUTH_MODE=dev` en Vercel y redespliega solo si el back también está en `dev`; si el back sigue en `supabase`, el front en `dev` no envía token y las rutas de negocio responden 401. La migración 010 solo añade una tabla y una función, así que se puede dejar aplicada con el backend anterior.

### 5. Qué no está verificado aún

- Google real de extremo a extremo (consentimiento, `email_verified` en el token).
- `aal2` real tras activar TOTP en Supabase.
- Los claims reales de un token de Supabase (nombres y tipos) frente a los generados en los tests.
- La migración 010 sobre Supabase con el rol `postgres`.
- Microsoft: pendiente; no hay proveedor configurado.

### 6. Quitar o volver a poner el segundo factor (RGB-58)

Hay un interruptor en cada lado, **encendido por defecto**: `MFA_REQUIRED` (Cloud Run) y `NEXT_PUBLIC_MFA_REQUIRED` (Vercel). Mergear el código no quita nada. Antes de usarlos, la API y el front desplegados tienen que incluir RGB-58.

**Riesgo aceptado mientras está apagado:** quien entre en la cuenta de Google de un socio tiene todos sus permisos en la app. Sigue sin entrar quien no está invitado, no tiene el correo verificado o tiene el acceso retirado.

**Quitarlo: primero la API, después el front.**

1. `gcloud run services update rgb-api --region $REGION --update-env-vars MFA_REQUIRED=false`
2. En Vercel, fija `NEXT_PUBLIC_MFA_REQUIRED=false` y **redespliega** el front: la variable se incrusta en el build y cambiarla no basta.

**Volver a ponerlo: primero el front, después la API.**

1. En Vercel, fija `NEXT_PUBLIC_MFA_REQUIRED=true` (o borra la variable) y **redespliega** el front. Espera a que el despliegue esté publicado.
2. `gcloud run services update rgb-api --region $REGION --update-env-vars MFA_REQUIRED=true`

**Si se hace al revés**, en los dos casos queda un rato el front apagado con la API encendida: el socio que no ha metido el código recibe 403 `mfa_required`, ve su cuenta sin papel y las pantallas sin datos, y no puede meter el código porque `/login/mfa` lo devuelve a la app. No se pierde nada: se arregla completando el otro paso. En el orden correcto, la combinación intermedia es la contraria (front encendido, API apagada): quien ya tiene TOTP sigue metiendo el código y los demás entran.

No se borra nada: la pantalla `/login/mfa` y los factores TOTP de Supabase siguen ahí, así que al volver a ponerlo cada socio usa el mismo código de antes. Una cookie `rgb-mfa-required` antigua se ignora mientras está apagado y caduca sola en 1 hora. Una pestaña abierta con el front anterior conserva el valor antiguo hasta que se recarga.

### Despliegue del 2026-12-04 (RGB-58, segundo factor apagado para demos)

- **Backend:** `gcloud run deploy rgb-api --source backend --region europe-west1 --update-env-vars MFA_REQUIRED=false`.
  - La primera revisión, `rgb-api-00003-2g8` desde `main` (`b1839e5`), daba 500 en todas las rutas. La imagen instaló `opentelemetry-api` 1.46.0, que rompe la telemetría de FastAPI 0.165 (`TypeError` en `get_logger`).
  - Se volvió a `rgb-api-00002-9wd` en un par de minutos y se fijó `opentelemetry-api<1.46` en `backend/requirements.txt`.
  - Revisión buena: `rgb-api-00004-k9p`, con el 100 % del tráfico. Se probó con una etiqueta antes de pasarle el tráfico.
- **Front:** `NEXT_PUBLIC_MFA_REQUIRED=false` en Vercel (producción) y redespliegue de `b1839e5`.
- **Vuelta atrás:** apartado 6, «Volver a ponerlo».
- **Lección:** `requirements.txt` solo pone versiones mínimas, así que cada despliegue puede traer versiones nuevas. Después de desplegar, prueba siempre `/api/health`, o mejor una revisión etiquetada antes de pasarle el tráfico.

### Despliegue del 2026-12-09 (E3 revisada y RGB-23 B)

- **Qué entra:** PR #111 (arreglos de la ficha de E3: referencia catastral validada en el servidor) y PR #112 (`GET /api/projects/{code}/timing` y «Plan y tiempos» con el reloj real).
- **Migraciones:** ninguna; producción ya tenía la `021`.
- **Backend:** `gcloud run deploy rgb-api --source backend --region europe-west1 --no-traffic --tag candidate` desde `main` (`c553e29`). Revisión `rgb-api-00023-yan`, probada por la etiqueta (`/api/health` 200; `/api/portfolio` y `/timing` 401 sin sesión, la ruta existe) y luego con el 100 % del tráfico. La anterior, `rgb-api-00015-z6h`. Sin errores en los logs de la revisión nueva.
- **Vuelta atrás:** `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00015-z6h=100`.
- **Front:** Vercel publicó `main` al mergear (`c553e29`, `READY`).

### Despliegue del 2026-12-10 (RGB-16, arreglos de la auditoría)

- **Qué entra:** PR #116 (un descartado no se puede promover; la fase 0 cerrada enseña el scoring y el plan congelados).
- **Migraciones:** ninguna.
- **Backend:** `gcloud run deploy rgb-api --source backend --region europe-west1` desde `main` (`5135ccd`). **Ojo:** el tráfico seguía fijado a `rgb-api-00023-yan` (etiqueta `candidate` del despliegue anterior), así que la revisión nueva `rgb-api-00017-qwr` se creó como «Retired», sin tráfico; se le pasó con `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00017-qwr=100`. Tras un despliegue con `--no-traffic`, el siguiente `deploy` no mueve el tráfico solo: comprueba `status.traffic`. `/api/health` 200; rutas de negocio 401 sin sesión.
- **Vuelta atrás:** `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00023-yan=100`.
- **Front:** Vercel publicó `main` al mergear (`5135ccd`).
- **Prueba en producción:** oportunidad ficticia PRY-2026-005 descartada; `POST /start` respondió 409 `project_discarded`.

### Despliegue del 2026-12-10 (RGB-21, aviso de pausa vencida)

- **Qué entra:** PR #120 (`GET /api/notices`, página `/notices` y contador «Avisos»).
- **Migraciones:** ninguna.
- **Backend:** `gcloud run deploy rgb-api --source backend --region europe-west1` desde `main` (`a74150c`), revisión `rgb-api-00018-bb5`, y `update-traffic --to-revisions rgb-api-00018-bb5=100`. `/api/health` 200; `/api/notices` 401 sin sesión y 200 con sesión.
- **Vuelta atrás:** `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00017-qwr=100`.
- **Front:** Vercel publicó `main` al mergear (`a74150c`).

### Despliegue del 2026-12-11 (E5, arreglos de la auditoría)

- **Qué entra:** PR #126: recálculo de `slopeType` con auditoría `recalculate`, origen real en la alerta de superficies, `Consulta_DNPRC` por el servicio REST con la superficie de parcela y PVGIS sin barra final.
- **Migraciones:** ninguna.
- **Backend:** `gcloud run deploy rgb-api --source backend --region europe-west1` desde `main` (`e536e4c`), revisión `rgb-api-00019-jrz`. El tráfico seguía fijado a `rgb-api-00018-bb5`; se movió con `update-traffic --to-revisions rgb-api-00019-jrz=100`. `/api/health` 200; `/api/portfolio` 401 sin sesión.
- **Vuelta atrás:** `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00018-bb5=100`.
- **Front:** Vercel publicó `main` con los PRs #124 (botón de tema), #125 y #127.

### Despliegue del 2026-12-12 (E6: RGB-35 y arreglos del visor)

- **Qué entra:** PR #130 (RGB-35, paquete de anteproyecto como entregable de salida de la fase 3 y su promoción a 4 · Proyecto básico) y PR #129 (arreglos del visor de relieve, solo front).
- **Migraciones:** `022_preliminary_packages` aplicada con el MCP de Supabase y registrada en `schema_migrations` (`022_preliminary_packages.sql`). Comprobado: RLS forzada con su política, `rgb_app` con SELECT/INSERT/UPDATE y sin DELETE, como las demás tablas de negocio.
- **Backend:** `gcloud run deploy rgb-api --source backend --region europe-west1` desde la rama del PR #130 (`ce33d95`, igual a lo mergeado en `main` `29cc86c`), revisión `rgb-api-00020-r8k`. El tráfico seguía fijado a `rgb-api-00019-jrz`; se movió con `update-traffic --to-revisions rgb-api-00020-r8k=100`. `/api/health` 200; `/api/projects/PRY-2026-003/preliminary-package` y `/api/portfolio` 401 sin sesión.
- **Vuelta atrás:** `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00019-jrz=100`. La 022 solo añade una tabla; con la API anterior el front de la fase 3 fallaría al pedir el paquete, así que revertir el back implica revertir también el front (Vercel) a antes del PR #130.
- **Front:** Vercel publicó `main` (`29cc86c`).
- **Sin verificar en el navegador:** la extensión de Chrome no estaba conectada; queda probar la fase 3 de PRY-2026-003 con sesión.

## Orden recomendado

1. Supabase y probar migraciones.
2. Cloud Run + Job de migraciones + comprobar `/api/health`.
3. Vercel con `NEXT_PUBLIC_API_URL` y ajustar `CORS_ORIGINS`.

### Despliegue del 2026-12-16 (RGB-36: entregables con estados documentales)

- **Base de datos:** migración `023_deliverables.sql` aplicada en Supabase (`deliverables` y `deliverable_versions`; RLS forzada con una política cada una; `rgb_app` sin DELETE, y sin UPDATE en `deliverable_versions`, que además tiene el trigger `reject_alteration`).
- **Backend:** `gcloud run deploy rgb-api --source backend --region europe-west1` desde el commit `bb3ed00` (merge del PR #134), **no** desde la punta de `main`: `main` ya trae los backends de RGB-38 y RGB-39, que necesitan las migraciones 024 y 025, aún sin aplicar. Revisión `rgb-api-00021-fjn`; el tráfico seguía en `rgb-api-00020-r8k` y se movió con `update-traffic --to-revisions rgb-api-00021-fjn=100`. `/api/health` 200; `/api/projects/{code}/deliverables` 401 sin sesión; `/change-requests` 404 (no desplegado, a propósito).
- **Front:** PR #135 mergeado (`e83fa35`), Vercel en producción. Verificado con sesión: la pestaña «Entregables» de PRY-2026-003 carga la lista real (vacía) y el formulario; no se creó nada.
- **Vuelta atrás:** `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00020-r8k=100` y revertir el PR #135 en el front (si no, la pestaña daría 404). La migración 023 solo añade tablas: se puede dejar.
- **Siguiente despliegue de la API:** aplicar antes 024 y 025, porque la punta de `main` las necesita.

### Despliegue del 2026-12-17 (RGB-38: registro de cambios; RGB-39: riesgos, incidencias y decisiones)

- **Base de datos:** migraciones `024_change_requests.sql` y `025_risks_issues_decisions.sql` aplicadas en Supabase. `change_requests`, `risks` y `decisions` tienen RLS forzada con una política cada una; `rgb_app` sin DELETE en las tres y sin UPDATE en `decisions`, que además tiene el trigger `reject_alteration`.
- **Backend:** `gcloud run deploy rgb-api --source backend --region europe-west1` desde `main` (`040d433`). Revisión `rgb-api-00022-h49`, con el tráfico movido con `update-traffic --to-revisions rgb-api-00022-h49=100`. `/api/health` 200; `/change-requests`, `/risks`, `/decisions`, `/deliverables` y `/portfolio` 401 sin sesión.
- **Front:** PR #140 (pestaña «Cambios») y PR #139 (pestaña «Riesgos», tras fusionar `main`; orden Entregables, Cambios, Riesgos) mergeados; Vercel en producción (`04547fd`). Verificado con sesión en PRY-2026-003: las dos pestañas cargan listas vacías, formularios y las alertas de la ficha. No se creó nada.
- **Vuelta atrás:** `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00021-fjn=100` y revertir los PR #139 y #140. Las migraciones solo añaden tablas: se pueden dejar.

### Despliegue del 2026-12-23 (RGB-37: trámite municipal)

- **Base de datos:** migración `026_municipal_procedure.sql` aplicada con el Job `rgb-migrar` (reconstruido desde `189307e`). `municipal_procedures`, `municipal_requirements` y `municipal_requirement_tasks` tienen RLS forzada con una política cada una y `rgb_app` sin DELETE; `deliverables` gana la restricción única `(study_id, id)`.
- **Backend:** `gcloud run deploy rgb-api --source backend --region europe-west1` desde `main` (`189307e`). Revisión `rgb-api-00023-bzj`, con el tráfico movido con `update-traffic --to-revisions rgb-api-00023-bzj=100`. `/api/health` 200; `/municipal`, `/deliverables`, `/risks`, `/change-requests` y `/timing` 401 sin sesión. No confundir con `rgb-api-00023-yan`, la revisión antigua de la etiqueta `candidate`.
- **Front:** ya publicado por Vercel con el merge del PR #147. La pestaña «Trámite municipal» no se ha probado con sesión.
- **Vuelta atrás:** `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00022-h49=100` y revertir el PR #147 en el front. La migración se puede dejar.

### Aplicación de la migración 027 del 2026-12-23 (SEC-2: permisos de funciones)

- **Base de datos:** `027_function_grants.sql` aplicada con el Job `rgb-migrar` (ejecución `rgb-migrar-lzj7m`, reconstruido desde `642d719`). `anon`, `authenticated` y `service_role` ya no pueden ejecutar `resolve_member`; `rgb_app` sí. El asesor de seguridad ya no muestra los avisos de esa función. Quedan los de `search_path` (6 funciones) y el de contraseñas filtradas.
- **Backend y front:** sin cambios; sigue `rgb-api-00023-bzj`.
- **Comprobado:** con el rol `rgb_app`, `resolve_member` y `app_study_id()` responden en producción. **Sin comprobar:** una entrada real con sesión después de la migración (Chrome no estaba conectado).
- **Vuelta atrás:** ver [el plan](plans/SEC-2/plan.md).

### Despliegue del 2026-12-26 (RGB-26: pendiente desde el relieve del IGN)

- **Base de datos:** `030_ign_slope_source.sql` aplicada con el MCP de Supabase y registrada a mano en `schema_migrations`. Solo admite `ign` como origen; no cambia filas.
- **Backend:** `gcloud run deploy rgb-api --source backend --region europe-west1 --no-traffic --tag candidate` desde la rama del PR #161, igual a lo mergeado en `main` (`8415354`). Revisión `rgb-api-00042-yog`, probada por la etiqueta y luego con el 100 % del tráfico. `/api/health` 200; `/portfolio` y `/technical-data` 401 sin sesión.
- **Front:** PR #161 mergeado; Vercel en producción. **Incidencia:** el primer `update-traffic` falló por un error de argumentos y el PR se mergeó antes de mover el tráfico. Se corrigió mientras Vercel compilaba, así que la web nueva no llegó a usar la API antigua. Antes de mergear hay que comprobar qué revisión tiene el tráfico: `/api/health` responde 200 también en la antigua.
- **Comprobado con sesión de socio (PRY-2026-001):** nota «Estimación antigua» antes de consultar; tras «Volver a consultar», pendiente 3,7 % «Suave» con origen IGN (antes 0 % «Llana»), igual que el visor 3D. Al cambiar el valor, la pendiente vuelve a quedar sin verificar. Sin errores en los registros.
- **Vuelta atrás:** la API anterior no sabe leer el origen `ign`. Primero `UPDATE technical_data SET source = 'calculated' WHERE source = 'ign'; UPDATE terrain_cache SET fetched_at = 'epoch';`, luego `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00024-w6x=100` y revertir el PR #161. La migración se puede dejar.

### Despliegue del 2026-12-25 (RGB-40, RGB-42 y RGB-44) y borrado de la API de us-central1

- **Base de datos:** `028_tasks.sql` y `029_weekly_reports.sql` aplicadas con el Job `rgb-migrar` (ejecución `rgb-migrar-r6qws`, reconstruido desde `6fe5983`). `project_tasks`, `task_commitments`, `ai_runs` y `weekly_reports` tienen RLS forzada con una política cada una y `rgb_app` sin DELETE.
- **Backend:** `gcloud run deploy rgb-api --source backend --region europe-west1 --no-traffic` desde `main` (`6fe5983`). Revisión `rgb-api-00024-w6x`, probada por la etiqueta `candidate` y luego con el 100 % del tráfico. `/api/health` 200; `/tasks`, `/export/study.json`, `/export/study.zip`, `/sheet.pdf` y `/weekly-reports` 401 sin sesión. La etiqueta `candidate` apunta ahora a esta revisión.
- **Front:** PR #155 y #158 mergeados; Vercel en producción (`ff310e7`).
- **Comprobado con sesión de socio, solo lectura:** entrada (primera tras la 027), pestaña «Tareas y semana» vacía con límite 0/4 y los botones de exportación en Ajustes y de PDF en la ficha. **Sin comprobar:** crear tareas y descargar los archivos.
- **Reporte semanal:** inactivo; faltan los pasos de «Reporte semanal con Claude (RGB-42)».
- **API antigua:** borrado el servicio `rgb-api` de us-central1 (RGB-54). En 30 días no tuvo peticiones a `/api/` salvo dos a `/api/health` (un rastreador y una comprobación propia). Se conectaba como propietaria de la base (`database-url`). También se borraron sus 16 imágenes de Artifact Registry; el repositorio de us-central1 queda vacío.
- **Vuelta atrás:** `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00023-bzj=100` y revertir los PR #155 y #158. Las migraciones se pueden dejar.
