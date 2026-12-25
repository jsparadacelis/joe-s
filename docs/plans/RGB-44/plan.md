# RGB-44: exportación completa del estudio (backend)

## Objetivo
Un socio o un director puede, en cualquier momento, llevarse **todos los datos del estudio** (JSON y CSV) y la **ficha de un proyecto en PDF**. Solo backend: los botones del front irán en otra tarea (contrato en el log, apartado «Seguimiento de front»).

## API

| Ruta | Respuesta |
| --- | --- |
| `GET /api/export/study.json` | Un documento: `format_version`, `exported_at` (Madrid, con desfase), `study` (la fila del estudio) y una clave por entidad con su lista de filas. |
| `GET /api/export/study.zip` | Un CSV por entidad (incluido `studies.csv`) y `manifest.json` (entidades, columnas y filas). |
| `GET /api/projects/{code}/sheet.pdf` | La ficha del proyecto en PDF, en español, con código, versión (congelada v1 o en curso) y fecha. |

Cabeceras: `Content-Disposition: attachment` con nombre ASCII seguro, `Cache-Control: no-store`. CORS expone `Content-Disposition` para que el front pueda leer el nombre.

## Autoridad y auditoría
- Acción nueva `Action.EXPORT_STUDY` en `access`, solo para socio y director (junto a `EDIT_SETTINGS`, `SCORE`…). Cualquier otro rol: 403 `no_authority` con mensaje en español.
- El rechazo se audita (`outcome=rejected`) en una transacción propia que se confirma; el éxito también (quién, qué, cuándo por la BD, **recuento por entidad**, nunca el contenido).
  - `entity=study_export`, `entity_id=<study_id>`, `action=export_json | export_zip`, `new_value={"counts": {...}}`.
  - `entity=project_sheet`, `entity_id=<code>`, `action=export_pdf`, `new_value={"version": "frozen" | "in_progress"}`.
- La autoridad se comprueba **antes** de mirar si el proyecto existe (quien no puede exportar no averigua qué códigos existen). Un 404 (proyecto sin ficha) no se audita: no se exportó nada.

## Contexto nuevo `backend/app/export/`

### Dominio (Python puro)
- `entities.py`: catálogo `EXPORTED_ENTITIES` (tabla, orden estable de filas, columnas de persona) y `EXCLUDED_TABLES` (tabla → motivo). Ver «Entidades».
- `snapshot.py`: `EntityRows(name, columns, rows)` y `StudySnapshot(study_id, entities)` con `counts()`.
- `cells.py`: pasar un valor de BD a celda JSON y a celda CSV. La neutralización de fórmulas es regla de dominio.
- `ports.py`: `StudySnapshotReader.read() -> StudySnapshot`, `SheetPdfRenderer.render(sheet, exported_at) -> bytes`.

### Aplicación
- `export_study.py`: `ExportStudy(open_reader, open_audit, clock)`: exige la acción, lee la instantánea, audita con recuentos y devuelve `StudyExport(snapshot, exported_at)`.
- `export_project_sheet.py`: `ExportProjectSheet(sheets, renderer, audit_log, clock)`: exige la acción, lee la ficha con `GetProjectSheet` (la misma que ve la pantalla), audita y devuelve el PDF.
- `formats.py`: `write_json(export, fileobj)`, `write_zip(export, fileobj)`: texto de salida, solo biblioteca estándar.

### Infraestructura
- `postgres_study_snapshot.py`: lee cada entidad con `SELECT *` ordenado, bajo RLS, y sustituye los identificadores de persona.
- `pdf_sheet.py`: renderizador con **fpdf2** y la fuente DejaVu Sans (incluida en el repo con su licencia).
- `shared/db.py`: `study_snapshot_transaction` (REPEATABLE READ, READ ONLY) junto a `study_transaction`.

### API
- `api/export_routes.py` y composición en `api/dependencies.py` (única raíz de composición).

## Entidades
**Exportadas** (todas las tablas con `study_id`, auditoría incluida, más `studies`): `studies`, `study_members`, `projects`, `project_members`, `project_plans`, `opportunities`, `opportunity_scorings`, `scoring_settings`, `plan_templates`, `scale_factors`, `exit_deliverables`, `frozen_versions`, `promotions`, `internal_milestones`, `pauses`, `preliminary_packages`, `technical_data`, `technical_data_queries`, `deliverables`, `deliverable_versions`, `change_requests`, `risks`, `decisions`, `municipal_procedures`, `municipal_requirements`, `municipal_requirement_tasks`, `audit_events`.

**Excluidas con motivo**: `cadastral_cache`, `plot_cache`, `terrain_cache`, `pv_cache`, `relief_cache` (cachés de servicios externos, se rehacen y no son datos del estudio), `schema_migrations` (mantenimiento de la plataforma, sin `study_id`), `phase_config` (configuración fija del PRD común a todos los estudios, sin `study_id`).

**Guardia**: un test con Postgres real lista las tablas con columna `study_id` del esquema migrado y falla si alguna no está en una de las dos listas (y si una lista cita una tabla que ya no existe). Una migración futura que añada una tabla obliga a decidir.

## Identificadores de persona
`user_id` (el `sub` de Supabase Auth) no sale en claro:
- `study_members.user_id` se omite (la fila ya lleva el correo).
- En las columnas de persona de las demás tablas (`user_id`, `*_by`, `author`, `reviewer`, `approver`, `signatory`, `responsible_id`) el valor se sustituye por el **correo del miembro** si coincide con el `user_id` o el `id` de un miembro del estudio; si no coincide (por ejemplo un nombre libre o un usuario ya desaparecido) se deja **el propio valor**.
- Los ids de miembro que son claves relacionales (`risks.owner_id`, `project_members.member_id`) se conservan para poder cruzar tablas.
- Límite conocido: los JSON de `audit_events` y de los contenidos congelados se exportan tal cual.

## Lectura coherente
Una transacción `REPEATABLE READ READ ONLY` bajo `rgb_app` y `app.study_id`: todas las entidades salen de la misma instantánea. La auditoría de la exportación se escribe en otra transacción, después (una transacción de solo lectura no escribe). Si la auditoría falla, no se entrega nada.

## Formatos
- JSON: UTF-8, fechas ISO (las horas con zona, en hora de Madrid con desfase), `numeric` como cadena (sin perder precisión), uuid como texto.
- CSV: UTF-8 con BOM, separador `;`, fin de línea CRLF, cabecera siempre, JSON anidado y listas como texto JSON, booleanos `true`/`false`, vacío = NULL.
- Neutralización de fórmulas: una celda de **texto** que empieza por `=`, `+`, `-`, `@`, tabulador o retorno de carro lleva delante una comilla simple. Números reales (int, Decimal, float), incluidos los negativos, no se tocan.

## Memoria (Cloud Run pequeño)
La instantánea se carga una vez en memoria (filas como tuplas) y la salida se genera en un `SpooledTemporaryFile` (8 MB en RAM, el resto a disco), una entidad cada vez; la respuesta se emite en trozos desde ese fichero. Los fallos de generación ocurren antes de enviar nada. Límite conocido: el pico es aproximadamente la instantánea completa más un trozo; para estudios de decenas de miles de filas va sobrado, para millones habría que paginar con cursor.

## PDF
fpdf2 (LGPL-3.0, Python puro, solo depende de Pillow, defusedxml y fonttools, todos con ruedas) frente a reportlab (BSD, más grande). Versión fijada en `requirements.txt`. DejaVu Sans y Bold (licencia libre de Bitstream Vera/DejaVu) cubren tildes, ñ, € y m². Texto largo con `multi_cell` (saltos de línea y de página); pie con página x de y.

## Tests (TDD, en este orden)
1. Dominio: catálogo (sin duplicados, motivos), celdas JSON/CSV (inyección de fórmulas, negativos, fechas, uuid, decimal).
2. `access`: `EXPORT_STUDY` solo para socio y director; IA nunca.
3. Aplicación con `create_autospec`: rechazo auditado sin leer datos, éxito auditado con recuentos y sin contenido, la autoridad se comprueba antes del 404.
4. Formatos: JSON (claves, `exported_at` con desfase), zip (manifiesto, BOM, `;`, cabecera con 0 filas).
5. Infraestructura con Postgres real: lectura bajo RLS, aislamiento A/B, columnas y filas en orden estable, sustitución de identificadores, instantánea coherente (una escritura concurrente no se ve a mitad), guardia de tablas.
6. PDF: texto extraído con pypdf, tildes/ñ/€/m², texto largo en varias páginas.
7. Rutas con fakes (RGB-60): 200/403/404, cabeceras, auditoría; y con Postgres un recorrido de extremo a extremo.
8. CORS expone `Content-Disposition`; arquitectura: el adaptador solo se cablea en la raíz de composición.

## Archivos
Nuevos: `backend/app/export/**`, `backend/app/api/export_routes.py`, `backend/tests/export/**`, tests de rutas, fuentes y licencia. Modificados: `access/domain/{actions,policy,errors}.py`, `shared/db.py`, `api/{dependencies,main}.py`, `requirements.txt`, `requirements-dev.txt`, `tests/support/fake_app.py`, `tests/test_architecture.py`, `docs/arquitectura.md`.

## Sin migración
No hace falta ninguna tabla ni función nueva. Si algo obligara, sería la 028 (la 027 es de SEC-2).

# Front: botones de descarga

## Objetivo
Que un socio o un director descargue desde la interfaz lo que ya sirve la API: el estudio completo (Ajustes) y la ficha de un proyecto en PDF (junto a la ficha). Sin cambios de backend.

## Qué ve cada rol
| | Socio y director | Resto de roles, o rol ilegible |
| --- | --- | --- |
| Ajustes | Panel «Exportar datos del estudio» con «Descargar JSON» y «Descargar CSV (zip)» | Nada |
| Ficha (fase 1 de un proyecto real ya promovido) | «Descargar PDF» dentro del panel de la ficha | Nada |

En fase 0 y en los `PRY-EJ-*` no hay botón de PDF para nadie. El rol sale de `GET /api/me`; ocultar es comodidad, quien decide es el servidor y su 403 se enseña con su mensaje.

## Diseño
- `lib/api.ts`: el envío (URL base, token, errores) se extrae a una función interna que comparten `request` y la nueva `download(path, { signal })`, que devuelve `{ blob, contentDisposition }`. El token solo viaja en la cabecera.
- `lib/downloads.ts`: `safeFileName(cabecera, nombrePorDefecto)` y `saveBlob(blob, nombre)`. Del nombre recibido se toma el último tramo de la ruta, solo `[A-Za-z0-9._-]`, sin puntos iniciales, con longitud máxima y con la extensión esperada; si no cumple, el nombre por defecto. La URL del blob se libera pasados unos segundos (algunos navegadores la leen después del clic).
- `lib/me.ts`: `canExport(role)`, separada de `canInvite` porque son permisos distintos aunque hoy coincidan.
- `components/export/`: `DownloadButton` (estado, errores, anuncio, foco, cancelación), `useCanExport`, `StudyExportPanel` y `SheetPdfDownload`.
- `ProjectSheet` admite `actions`; la página de la fase decide si pasa el botón.

## Comportamiento
«Preparando…» y botón desactivado mientras dura, con una guarda síncrona contra el doble clic y anuncio `role="status"`. Al fallar, aviso `role="alert"` con el mensaje del servidor; el mismo botón vuelve a estar activo para reintentar. Al desmontar se aborta la petición y no se guarda nada.

## Tests (antes que el código)
1. `api-download`: token en cabecera y nunca en la URL, URL base, 403, 404, 500 sin JSON, red caída, corte a mitad del cuerpo, sesión ilegible, señal.
2. `downloads`: con y sin cabecera, rutas, comillas, caracteres de control, extensión cambiada, longitud; creación y liberación de la URL.
3. `can-export`: cada rol.
4. Componentes: doble clic, desmontaje, errores y reintento, roles, foco, axe.
5. Páginas: Ajustes, fase 0, ejemplos, ficha.
6. E2E `e2e/downloads.spec.ts`: descarga real de JSON, zip y PDF contra la API local, 403 real y rol sin permiso.

## Archivos
Nuevos: `frontend/lib/downloads.ts`, `frontend/components/export/*`, sus tests, `frontend/e2e/downloads.spec.ts`, `docs/plans/RGB-44/screenshots/`. Modificados: `frontend/lib/{api,me}.ts`, `frontend/app/settings/page.tsx`, página de la fase, `ProjectSheet.tsx`, `frontend/package.json` (`test:e2e`), `scripts/e2e-local.sh` (comentario).

**Despliegue:** la API con estas rutas debe estar en producción antes de mergear el front.
