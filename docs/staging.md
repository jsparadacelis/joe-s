# Entorno de staging

Copia desechable de RGB Proyectos para probar antes de producción. Tiene su propia base de datos,
su propia API en Cloud Run y un despliegue del front en Vercel desde la rama `staging`. **Todo son
datos ficticios y el acceso es de desarrollo, sin contraseñas.**

> No se crea ningún recurso desde este repositorio: los scripts están escritos para que otra persona
> los revise y los ejecute. Producción (`rgb-api`, su base de Supabase, `main` en Vercel) no se toca.

| Pieza | Producción | Staging |
| --- | --- | --- |
| Base de datos | Supabase de producción | proyecto o rama de Supabase aparte |
| API | Cloud Run `rgb-api` en `europe-west1` | Cloud Run `rgb-api-staging` en `europe-west1`, misma imagen/Dockerfile |
| Migraciones | Job `rgb-migrar` | Job `rgb-migrar-staging` |
| Acceso | `AUTH_MODE=supabase` | `AUTH_MODE=dev` con el contexto ficticio del estudio de demostración |
| Front | Vercel, rama `main` | Vercel, rama `staging`, variables de Preview solo para esa rama |
| Datos | los reales | `seed_dev` + `seed_demo` (ficticios) y un reset completo |

## Riesgos

- **La API de staging es pública y está en modo dev.** Cualquiera que tenga la URL puede leer y
  escribir sin sesión; CORS solo protege el navegador, no la API. No pongas datos reales de
  clientes, ni correos reales, ni invites a personas reales: las cuentas del estudio son ficticias.
- **Cualquiera con la URL puede provocar escrituras** (oportunidades, puntuaciones, promociones,
  pausas) y **el reset vacía la base**. Es el precio de probar sin contraseñas. Si eso no es
  aceptable en un momento dado, borra el servicio (`gcloud run services delete rgb-api-staging
  --region europe-west1`) o cambia `AUTH_MODE` a `supabase` mientras dure la prueba.
- **El rol es único y global.** En modo dev la API usa el `DEV_ROLE`/`DEV_USER_ID` de la revisión
  desplegada, así que todo el mundo prueba como la misma persona. Para probar otro rol hay que
  cambiar variables y desplegar; no se pueden probar dos roles a la vez.
- **La prueba de Playwright muta los datos**: promueve una oportunidad ficticia de la fase 0 a 1.
  Ejecuta el reset antes de una pasada limpia.
- **La salvaguarda de producción es deliberada.** La API se niega a arrancar con `AUTH_MODE=dev` si
  `RGB_ENV=production` o si corre en Cloud Run sin `RGB_ENV=staging`/`local`. La siembra y el reset
  exigen `RGB_ENV=staging` + `--staging`, rechazan `ENVIRONMENT` de producción y una cadena que
  contenga los identificadores de producción (`PRODUCTION_DB_MARKERS`). Nunca uses los scripts de
  staging contra la base de producción.

## Creación (una sola vez)

### 0. Requisitos

- `gcloud` autenticado (`gcloud auth login`) con un proyecto con facturación y permisos para Cloud
  Run, Secret Manager, Cloud Build y Artifact Registry.
- Un Postgres de staging **separado de producción**: un proyecto de Supabase distinto o una rama
  con su propio identificador. Anota:
  - la cadena del **propietario** (`postgres.<ref>` del pooler en modo sesión, puerto 5432), que
    sirve para migrar y sembrar;
  - la cadena de **`rgb_api`** (`rgb_api.<ref>`), que usa la API.
- Si el proyecto de staging es **nuevo** (no una rama que ya trae el esquema y los roles de
  producción), prepara la base antes de crear los secretos: aplica las migraciones con la cadena
  del propietario y pon una contraseña a `rgb_api` (la crea la migración 017, sin contraseña):

  ```bash
  DATABASE_URL='postgresql://...' .venv-back/bin/python -m backend.app.shared.migrate
  # En el SQL editor de staging:
  # ALTER ROLE rgb_api PASSWORD '<contraseña de solo letras y números>';
  ```

  `create-resources.sh` pide las dos cadenas a la vez, y `deploy-api.sh` volverá a ejecutar las
  migraciones (sin cambios) antes de mover el tráfico.
- `vercel` CLI enlazado con el proyecto del front (`vercel link` dentro de `frontend/` o en la raíz).
- La rama `staging` empujada al repositorio (Vercel crea un Preview por rama).
- Python con las dependencias de desarrollo para el reset desde tu máquina:
  `python3 -m venv .venv-back && .venv-back/bin/pip install -r backend/requirements-dev.txt`.

### 1. Recursos de Google Cloud y variables de Vercel

```bash
export GCP_PROJECT=<id-del-proyecto>
export STAGING_DOMAIN=<dominio-real-del-front-de-staging>   # sin https://
bash scripts/staging/create-resources.sh
```

`STAGING_DOMAIN` es obligatorio: usa el dominio propio de staging o la URL del Preview de la rama
`staging` (Vercel → Deployments). Debe coincidir con el dominio que abre el front; si lo cambias,
vuelve a ejecutar el script para actualizar `CORS_ORIGINS` y las variables de Vercel.

El script, que se puede volver a ejecutar:

1. Activa las APIs necesarias.
2. Pide por entrada oculta la cadena del propietario y la de `rgb_api` y las guarda como
   `database-url-staging` y `database-url-api-staging` en Secret Manager. Si ya existen, no las
   toca (para rotarlas, añade una versión nueva).
3. Da acceso a esos secretos a la cuenta de servicio de Cloud Run.
4. Crea o actualiza el Job `rgb-migrar-staging` (secreto propietario) y el servicio
   `rgb-api-staging` (secreto de `rgb_api`).
5. Fija en Vercel, **solo en Preview y solo para la rama `staging`**, `NEXT_PUBLIC_API_URL` y
   `NEXT_PUBLIC_AUTH_MODE=dev`.
6. Deja documentado el alias del dominio (`STAGING_DOMAIN`).

Variables para cambiar nombres (el dominio es obligatorio):

| Variable | Por defecto |
| --- | --- |
| `GCP_PROJECT` | proyecto activo de `gcloud` |
| `REGION` | `europe-west1` |
| `SERVICE` | `rgb-api-staging` |
| `JOB` | `rgb-migrar-staging` |
| `STAGING_OWNER_SECRET` | `database-url-staging` |
| `STAGING_API_SECRET` | `database-url-api-staging` |
| `STAGING_DOMAIN` | obligatorio: dominio real del front (sin `https://`) |
| `STAGING_FRONT_ORIGIN` | `https://${STAGING_DOMAIN}` |
| `STAGING_CORS_ORIGINS` | igual que `STAGING_FRONT_ORIGIN` (admite lista separada por comas) |
| `STAGING_DEV_STUDY_ID` | `00000000-0000-0000-0000-00000000de00` (estudio de demostración) |
| `STAGING_DEV_USER_ID` | `demo-partner` |
| `STAGING_DEV_ROLE` | `partner` |
| `STAGING_DEV_QUALIFICATIONS` | `sponsor` |
| `PRODUCTION_DB_MARKERS` | `teiegxepgraxxsuisgtb` |

Si el proyecto de Supabase de staging comparte el identificador de producción (una rama que reutiliza
el mismo `ref`), la guarda lo rechazará aunque sea staging. Usa un proyecto o rama con un `ref`
distinto; no quites el marcador de producción de la lista.

### 2. Dominio del front

En Vercel, añade el dominio de staging y asígnalo al Preview de la rama `staging` (Project →
Domains → Add, o el alias de un despliegue concreto). Si usas un dominio propio:

```bash
vercel alias set <url-del-despliegue-de-staging> <dominio-de-staging>
```

El dominio debe ser exactamente el de `CORS_ORIGINS` (o estar en la lista). Si usas la URL del
Preview de la rama, copia la que muestra Vercel en Deployments. Si lo cambias, vuelve a ejecutar
`create-resources.sh` para actualizar la API y las variables de Vercel.

### 3. Primer despliegue y datos

```bash
bash scripts/staging/deploy-api.sh   # imagen, migraciones y tráfico
bash scripts/staging/smoke.sh        # health + /api/portfolio sin sesión
bash scripts/staging/reset-data.sh   # vacía y siembra seed_dev + seed_demo
```

`deploy-api.sh` despliega la rama actual como revisión candidata **sin tráfico**, comprueba
`/api/health` por la etiqueta, actualiza el Job con la misma imagen, ejecuta las migraciones y mueve
el 100 % del tráfico con `update-traffic --to-revisions <revisión>=100`. Si algo falla antes del
movimiento, staging sigue sirviendo la revisión anterior.

## Desplegar antes de cada merge (back o migraciones)

Cuando el PR toca backend, migraciones o variables, despliega staging y pruébalo antes de mergear
(con `GCP_PROJECT` y `STAGING_DOMAIN` exportados, apartado 1):

```bash
git checkout staging          # o la rama del PR
bash scripts/staging/deploy-api.sh
```

Por qué existe el script y no basta `gcloud run deploy`: en este proyecto el tráfico se ha quedado
fijado a la revisión anterior después de un despliegue con `--no-traffic`. Por eso se lee la revisión
recién creada y se mueve el tráfico de forma explícita. Comprueba siempre `status.traffic`:

```bash
gcloud run services describe rgb-api-staging --region europe-west1 \
  --format='value(status.traffic)'
```

Vuelta atrás a una revisión anterior:

```bash
gcloud run services update-traffic rgb-api-staging --region europe-west1 \
  --to-revisions <revisión-anterior>=100
```

Las migraciones solo se aplican hacia delante. Si una migración nueva rompe la revisión anterior,
revierte también el front y, si hace falta, recrea la base de staging con el reset.

## Resetear los datos

```bash
bash scripts/staging/reset-data.sh          # pide confirmación escribiendo 'staging'
bash scripts/staging/reset-data.sh --yes    # sin confirmación
```

Lee la cadena del propietario de Secret Manager, comprueba que no es producción, vacía todas las
tablas del esquema salvo `schema_migrations` y `phase_config` (desactiva y vuelve a activar los
disparadores de inmutabilidad en la misma transacción) y vuelve a ejecutar `seed_dev` + `seed_demo`.
Siembra el estudio de desarrollo canónico (`…e001`) y el de demostración (`…de00`), aunque la API
use el de demostración como contexto. Es el único reset: la auditoría es inalterable, así que no
hay borrado selectivo.

## Cambiar de rol en modo dev

El front no muestra acceso (`NEXT_PUBLIC_AUTH_MODE=dev`). La API usa un contexto fijo por revisión.
El staging por defecto entra como la socia del estudio de demostración, que puede iniciar y promover
oportunidades:

```bash
gcloud run services update rgb-api-staging --region europe-west1 \
  --update-env-vars DEV_USER_ID=demo-project-director,DEV_ROLE=project_director,DEV_QUALIFICATIONS=
```

Personas y roles disponibles (los mismos de `docs/despliegue.md`):

| Persona | `DEV_USER_ID` | `DEV_ROLE` | `DEV_QUALIFICATIONS` |
| --- | --- | --- | --- |
| Socia (sponsor) | `demo-partner` | `partner` | `sponsor` |
| Director | `demo-director` | `director` | |
| Directora de proyecto | `demo-project-director` | `project_director` | |
| Líder técnico | `demo-technical-lead` | `technical_lead` | |
| Arquitecta | `demo-architect` | `architect` | |
| Firmante habilitado | `demo-licensed-signatory` | `architect` | `licensed_signatory` |
| Dirección facultativa | `demo-site-management` | `architect` | `site_management` |
| Colaborador de obra | `demo-site-collaborator` | `site_collaborator` | |
| Administración | `demo-administration` | `administration` | |

`gcloud run services update` crea una revisión nueva; si el tráfico está fijado, mueve el 100 % a
esa revisión con `update-traffic` como en el despliegue. Cambiar el rol afecta a todo el mundo: no
se pueden probar dos roles a la vez.

## Prueba de humo de Playwright

```bash
cd frontend
npx playwright install chromium        # una vez
bash ../scripts/staging/reset-data.sh  # deja la oportunidad ficticia en fase 0
STAGING_URL=https://joe-s-staging.vercel.app npm run test:staging
```

La prueba abre `/projects`, entra en la oportunidad ficticia «Vivienda unifamiliar Los Almendros»,
va a su scoring, elige la escala media y la promueve de la fase 0 a Inicio. Comprueba también que la
fase 1 se abre después. No arranca un servidor local: siempre apunta a `STAGING_URL`. Si falta la
variable, el test se salta con un mensaje claro.

## Comprobar que sigue en pie

```bash
bash scripts/staging/smoke.sh
curl -fsS https://<url-de-staging>/api/health
gcloud run services logs read rgb-api-staging --region europe-west1 --limit 50
gcloud run jobs executions list --job rgb-migrar-staging --region europe-west1 --limit 5
```

## Costes

Staging comparte la cuenta de facturación y la capa gratuita con producción. Con el uso previsto
(unas pocas pruebas al día) debería quedarse en 0 €, pero conviene vigilarlo:

- **Cloud Run:** `--min-instances 0 --max-instances 1`, 512 MiB y 1 vCPU. La primera petición tras
  un rato tarda 6–7 s (arranque en frío). La capa gratuita es por cuenta: el tráfico de staging
  consume la misma bolsa que producción.
- **Artifact Registry:** cada despliegue construye una imagen. `create-resources.sh` construye
  dos (Job y servicio); `deploy-api.sh` reutiliza la imagen de la revisión para el Job, así que
  gasta una por despliegue. Revisa la política de limpieza del repositorio si acumula imágenes.
- **Cloud Build y Secret Manager:** uso mínimo; los secretos y las ejecuciones del Job también
  cuentan en la capa gratuita.
- **Supabase:** un proyecto gratuito aparte (o una rama, según el plan). El plan gratuito pausa el
  proyecto tras una semana sin actividad; reactívalo desde el panel.
- **Vercel:** los Preview de una rama no añaden coste en el plan actual.
- **Presupuesto:** mantén el presupuesto y las alertas de producción; staging no tiene uno aparte.

## Rotar o cambiar secretos

```bash
read -rs -p "Nueva cadena del propietario: " URL && echo
printf '%s' "$URL" | gcloud secrets versions add database-url-staging --data-file=-
unset URL
```

La API y el Job usan `:latest`, así que la siguiente revisión o ejecución toma la versión nueva.
Para `database-url-api-staging`, rota antes la contraseña de `rgb_api` en staging
(`ALTER ROLE rgb_api PASSWORD '…'`), añade la versión del secreto y vuelve a desplegar.
