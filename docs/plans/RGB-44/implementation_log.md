# RGB-44: registro de implementación

## Qué se hizo
Contexto nuevo `backend/app/export/{domain,application,infrastructure}`, rutas en `backend/app/api/export_routes.py` y dos raíces de composición en `api/dependencies.py`.

- `GET /api/export/study.json`, `GET /api/export/study.zip`, `GET /api/projects/{code}/sheet.pdf`.
- Acción nueva `Action.EXPORT_STUDY` (solo socio y director) en `access`; mensaje 403 en español.
- `shared/db.py`: `study_snapshot_transaction` (primera sentencia `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY`, después `SET LOCAL ROLE rgb_app` y el estudio).
- Sin migración (no hizo falta nada; la 028 queda libre).

Orden TDD seguido: plan → dominio (catálogo, celdas, personas, documento de la ficha) → `access` → casos de uso con `create_autospec` → formatos → adaptador Postgres → PDF → rutas con fakes (RGB-60) → rutas con Postgres → CORS y arquitectura. Cada bloque se escribió con su test antes que el código; el bloque de formatos (JSON/zip) y el de PDF pasaron a verde a la primera tras escribir el código (no se ejecutó un rojo intermedio separado: la importación fallaba al no existir el módulo).

## Entidades
**Exportadas (27)**: `studies`, `study_members`, `projects`, `project_members`, `project_plans`, `opportunities`, `opportunity_scorings`, `scoring_settings`, `plan_templates`, `scale_factors`, `exit_deliverables`, `frozen_versions`, `promotions`, `internal_milestones`, `pauses`, `preliminary_packages`, `technical_data`, `technical_data_queries`, `deliverables`, `deliverable_versions`, `change_requests`, `risks`, `decisions`, `municipal_procedures`, `municipal_requirements`, `municipal_requirement_tasks`, `audit_events`.

**Excluidas con motivo** (`EXCLUDED_TABLES`): `cadastral_cache`, `plot_cache`, `terrain_cache`, `pv_cache`, `relief_cache` (cachés de servicios externos: se rehacen, no son datos del estudio); `schema_migrations` (control de migraciones); `phase_config` (configuración del PRD común a todos los estudios). Estas dos últimas no tienen `study_id`, pero se listan para que la lista cubra todo el esquema.

**Guardia**: `TestEveryTableIsDecided` compara las tablas con columna `study_id` del esquema migrado con ambas listas (y que todas las listadas existan); otro test crea `future_thing(study_id)` y comprueba que la guardia lo detecta.

## Decisiones
- **Dos unidades por exportación**: la lectura va en una transacción de solo lectura; la auditoría, en otra (después). Si la auditoría falla, no se entrega nada. El rechazo también se audita en su propia transacción (con `raise` después, así que se confirma; en otros casos de uso esto se resuelve con un resultado en lugar de excepción porque comparten transacción).
- **Autoridad antes de buscar el proyecto** en el PDF: quien no puede exportar recibe 403 igual exista o no el código (probado). 404 (sin proyecto o sin ficha, fase 0) no se audita.
- **Identificadores de persona** (decisión pedida en el encargo): `study_members.user_id` se omite. En las columnas de persona (`user_id`, `*_by`, `author`, `reviewer`, `approver`, `signatory`, `responsible_id`) el valor pasa a ser el correo del miembro si coincide con el `user_id` (sub de Supabase) o el `id` de un miembro del estudio; si no, se deja el propio valor. En cualquier JSON (`jsonb`) de cualquier entidad, un texto **exactamente igual** a un sub de miembro se sustituye por el correo: lo descubrió el test «ningún sub sobrevive», porque `audit_events.new_value` del alta de miembros guardaba `{"user_id": "<sub>"}`. Se conservan los ids de miembro usados como relación (`risks.owner_id`, `project_members.member_id`). Límite: un sub dentro de un texto más largo, o de un usuario que no es miembro, no se toca.
- **Fechas**: horas con zona en hora de Madrid con desfase; `date` en ISO. `numeric` como cadena en JSON (sin perder precisión) y con punto decimal en CSV.
- **CSV**: UTF-8 con BOM, `;`, CRLF, cabecera siempre; `'` delante de texto que empieza por `= + - @ tab CR`; números (negativos incluidos) intactos; JSON anidado como texto JSON. La neutralización es solo de CSV (el JSON es dato, no hoja de cálculo).
- **PDF**: `fpdf2==2.8.9` (LGPL-3.0-only, Python puro; dependencias Pillow, defusedxml y fonttools, todas con ruedas) con DejaVu Sans y Sans Bold 2.37 incluidas en `infrastructure/fonts/` con su licencia (Bitstream Vera/DejaVu, libre, redistribuible). Se descartó reportlab (BSD) por tamaño; no se usó una fuente base de PDF porque Latin-1 no trae `€`. `pypdf==7.4.2` (BSD-3) solo en `requirements-dev.txt`, para comprobar el texto de los PDF. Las etiquetas y los valores en español son los de la pantalla (`frontend/lib/sheet.ts`); duplicadas a propósito en `export/domain/sheet_document.py`: si el front cambia una etiqueta hay que tocar las dos.
- **Cabeceras**: `Content-Disposition: attachment; filename="rgb-study-AAAA-MM-DD.json|zip"` y `rgb-sheet-<código saneado>.pdf` (solo `[A-Za-z0-9._-]`), `Cache-Control: no-store`, `Content-Length` en JSON y zip. CORS: `expose_headers=["Content-Disposition"]` en `main.py`.
- **Memoria**: el archivo se genera entero antes de responder en un `SpooledTemporaryFile` (8 MB en RAM, el resto a disco) y se emite en trozos de 64 KB; un fallo de generación es un 500 limpio. Medición con 300 000 filas ficticias de auditoría: JSON de 57,4 MB con un pico adicional de Python de 8,4 MB; zip de 1,8 MB con 2,4 MB. **Límite conocido**: la instantánea completa (filas como tuplas de Python) vive en memoria a la vez, unas 10-20 veces el tamaño del CSV; con decenas de miles de filas es trivial, con millones habría que paginar con cursor del servidor y auditar al final. No se midió el consumo real en Cloud Run.

## Seguimiento de front (contrato para otra tarea)
Botones (solo si el rol es socio o director; el front ya conoce el rol por `/api/me`):
- **Ajustes → «Exportar datos del estudio»**: dos botones, «Descargar JSON» (`GET /api/export/study.json`) y «Descargar CSV (zip)» (`GET /api/export/study.zip`). Con el `Authorization: Bearer` actual no sirven los enlaces directos: hacer `fetch` con la cabecera, `response.blob()` y descargar con un `<a download>`; el nombre sale de `Content-Disposition` (legible gracias a `expose_headers`).
- **Ficha del proyecto → «Descargar PDF»**: `GET /api/projects/{code}/sheet.pdf`, mismo mecanismo. No mostrarlo en fase 0 (404 `sheet_not_found`).
- Errores: 403 `{detail: {code: "no_authority", message}}`, 404 `{detail: {code: "project_not_found" | "sheet_not_found", message}}`. Mostrar `message`.
- Las exportaciones pueden tardar (lectura completa): mostrar estado «Preparando…» y desactivar el botón mientras dura.

## Verificación (resultados reales)
- `ruff check backend`: All checks passed. `ruff format --check backend`: 699 files already formatted.
- `pytest backend -n 3` contra `postgresql://rgb:rgb@localhost:54329/rgb`: **6148 passed, 1 failed** en 383,54 s. El fallo es `backend/tests/api/test_timing_routes_postgres.py::test_the_last_phase_counts_like_any_other`, ajeno a esta tarea (cálculo de fechas; la coordinación lo investiga aparte): no se tocó.
- Subconjunto de la tarea (`tests/export`, las dos suites de rutas de export, `tests/access`, arquitectura): 578 passed en 19,4 s.
- Lectura coherente: probado que una fila confirmada por otra conexión tras empezar la instantánea no se ve (8 proyectos antes y después), que no se puede escribir (`ReadOnlySqlTransaction`), que corre como `rgb_app` con el estudio puesto, que es `repeatable read`, y con el pool de conexiones que el nivel no se queda en la siguiente transacción normal.
- PDF: texto extraído con pypdf (tildes, ñ, ¿, €, m²), párrafos largos en 9 páginas sin perder ninguna frase, palabra de 400 caracteres sin salir de la página, «Página n de N», fuente incrustada, mismo contenido → mismos bytes. Renderizado a PNG con `pdftoppm` y revisado a ojo.
- Durante el trabajo la base `rgb` compartida tuvo los permisos por defecto alterados por otra rama («permission denied for function app_study_id»); los tests de esta tarea se desarrollaron en una base propia `rgb_rgb44` (borrada al terminar) y la ejecución completa final se hizo en `rgb` ya restaurada.

## Fusión con main (SEC-2)
Se fusionó `origin/main` (migración 027) en la rama antes de dar el PR por listo. Tras la fusión: `ruff check` y `ruff format --check` limpios y 592 tests passed (export, rutas de export, access, arquitectura y `test_function_grants.py`) en una base propia con la 027 aplicada. La suite completa de 6148 tests se ejecutó **antes** de la fusión; no se repitió después.

## Sin verificar
- Construcción de la imagen Docker (no hay Docker aquí): `fpdf2`, Pillow, defusedxml y fonttools tienen ruedas para `python:3.11-slim`, pero no se construyó la imagen. El entorno local usa Python 3.10.
- Consumo real de memoria y tiempo en Cloud Run, y exportación de un estudio real grande.
- Apertura de los CSV en Excel/LibreOffice en español (BOM y `;` son la convención, pero no se abrieron).
- Producción, staging, Supabase y despliegue: no se tocaron.

## Dudas (elegí lo más prudente)
1. **Autoridad del PDF**: el alcance dice «solo socio y director» para todo; el PDF usa la misma acción. Un director de proyecto no puede descargar la ficha de su propio proyecto en PDF (sí la ve en pantalla). Si RGB quiere que sí, hay que añadir una acción propia.
2. **Decimales en CSV** con punto (`1234.50`): Excel en español con separador `;` podría tomarlos como texto. Se dejó el formato máquina; cambiarlo a coma es trivial si se quiere.
3. **La exportación aparece en la auditoría de la siguiente**, pero no en la suya (la auditoría se escribe después de leer).
4. **`exported_at` en el JSON** es el momento de generar, no el de la instantánea (milisegundos de diferencia).
5. La ficha PDF usa las etiquetas de la pantalla; si cambian, se duplican (ver arriba).

# Front: botones de descarga (2026-12-24)

## Qué se hizo
- **Ajustes**: panel «Exportar datos del estudio», al final de la página, con «Descargar JSON» y «Descargar CSV (zip)».
- **Ficha del proyecto**: «Descargar PDF» dentro del panel de la ficha (vista de la fase 1). No aparece si el proyecto está en fase 0 ni en los `PRY-EJ-*`.
- Los ven solo socio y director (`canExport`, con el rol de `/api/me`). Con otro rol, mientras carga o si no se puede leer, no se muestra nada.
- `lib/api.ts`: nueva `download`, que comparte con `request` el envío (URL base, token en cabecera y errores). `lib/downloads.ts`: nombre saneado y guardado del blob.
- `components/export/`: `DownloadButton`, `useCanExport`, `StudyExportPanel`, `SheetPdfDownload`. `ProjectSheet` acepta `actions`.
- `npm run test:e2e` incluye `e2e/downloads.spec.ts`, así que también corre en la CI.

Orden TDD: plan → tests (7 suites en rojo: módulos y funciones inexistentes) → código → verde.

## Decisiones
- **Nombre del archivo**: si el de la cabecera no conserva la extensión esperada (`evil.exe`), se usa el nombre por defecto. Se ignora `filename*`, que la API no envía.
- **Liberar la URL del blob** a los 10 s y no en el acto: algunos navegadores la leen después del clic.
- **Reintentar** es el mismo botón, que vuelve a estar activo junto al aviso; no hay un segundo botón.
- **Al salir de la pantalla** se aborta la petición. El servidor puede haberla auditado ya como exportación correcta aunque el archivo no se guarde.
- **Aviso de error en su propia línea**: la primera versión lo ponía bajo su botón y empujaba el otro a la derecha; se vio en los pantallazos y se corrigió.

## Verificación (resultados reales, en local)
- `npm run lint`: 0 errores, 2 avisos previos en `__tests__/lib/auth.test.ts`. `npm run typecheck`: limpio. `npm run build`: correcto.
- `jest` completo: 181 suites, 4111 tests, todos en verde.
- `scripts/e2e-local.sh --fresh --drop` con base propia (borrada al terminar): 7 de 7. Descargas reales: el JSON se parsea y trae proyectos; el zip tiene cabecera y cierre válidos con `manifest.json` y `projects.csv`; el PDF empieza por `%PDF-` y termina en `%%EOF`. También un 403 real y un rol sin permiso.

## Pantallazos (build real, datos ficticios)
| | Claro | Oscuro |
| --- | --- | --- |
| Ajustes | [claro](screenshots/settings-export-light.png) | [oscuro](screenshots/settings-export-dark.png) |
| Preparando | [claro](screenshots/settings-export-preparing-light.png) | [oscuro](screenshots/settings-export-preparing-dark.png) |
| 403 | [claro](screenshots/settings-export-forbidden-light.png) | [oscuro](screenshots/settings-export-forbidden-dark.png) |
| Ficha | [claro](screenshots/sheet-pdf-light.png) | [oscuro](screenshots/sheet-pdf-dark.png) |

## Sin verificar
- Producción y sesión real de Supabase: los E2E usan `AUTH_MODE=dev`, sin token; la cabecera `Authorization` solo está probada con tests unitarios.
- Firefox y Safari (solo Chromium) y lectores de pantalla reales.
- Exportaciones grandes: el blob se guarda entero en la memoria del navegador.

## Despliegue
**No mergear hasta desplegar la API**: las rutas de exportación aún no están en producción y los botones darían error.

## Publicación (2026-12-25)

API `rgb-api-00024-w6x` desplegada y PR #158 mergeado. Con sesión de socio se ven «Descargar JSON» y «Descargar CSV (zip)» en Ajustes y «Descargar PDF» en la ficha. No se ha descargado ningún archivo en producción.
