# RGB-38 · Registro de implementación

Rama `rgb-38/backend`. Tarea **backend** del «Registro de cambios»: el contexto `changes` con el ciclo propuesto →
analizado → aprobado o rechazado → implantado, la acción `RECORD_CHANGE_DECISION` de la política, la auditoría de
cada transición y rechazo, y las rutas bajo `/api/projects/{code}/change-requests`. El formulario de una página va en
otro PR.

Los tests en rojo se escribieron antes de implementar (commit `38108a2`); este registro empieza con el Desarrollador.

## Desarrollador

### Qué se hizo

**Base de datos**: `backend/migrations/024_change_requests.sql`, sin aplicar en Supabase.

- `change_requests`: `study_id`, `project_id`, `origin`, `cause`, `description` y `recommendation` (CHECK de texto no
  vacío), el impacto como un par de columnas por área (`impact_<área>` booleano e `impact_<área>_description`) con el
  CHECK `marked_impact_has_description`, `options` y `affected_documents` como `jsonb` array (CHECK
  `jsonb_typeof = 'array'`), `decision` (texto libre, vacío por defecto), `status` (CHECK con los cinco estados),
  `version >= 1`, `decision_date` (entre 2000 y 2100), `decision_medium` (CHECK con los cuatro medios), `decided_by`,
  `created_at` y `updated_at`.
- CHECK `decision_complete`: aprobado, rechazado e implantado llevan fecha, medio y quién lo registró; propuesto y
  analizado no llevan ninguno de los tres.
- FK compuesta `(study_id, project_id)` a `projects (study_id, id)`, índice por proyecto y orden de creación,
  `protect_study_table` (RLS forzada) y `REVOKE DELETE, TRUNCATE ... FROM rgb_app`.

**Dominio**: `backend/app/changes/domain/` (Python puro; solo importa el núcleo `shared`).

- `status.py`: `ChangeStatus`, `Transition` y `DecisionMedium`.
- `change_request.py`: la tabla `TRANSITIONS` (origen → destino y permiso), `allowed_transitions`,
  `required_permission`, `ImpactArea`/`Impact` (con `as_dict`), `ChangeRequest.create` (v1 en propuesto), `edit`
  (bloqueado en aprobado, rechazado e implantado; solo los campos del formulario), `transition` (versión +1; aprobar y
  rechazar validan y guardan fecha, medio y quién) y `permissions_for`. Validaciones: textos de hasta 5000
  caracteres, hasta 20 opciones y 20 documentos, documento = enlace `http`/`https` o UUID canónico (minúsculas) de
  entregable.
- `errors.py`: `project_not_found`, `change_request_not_found`, `forbidden` (con `allowed`), `invalid_transition`,
  `change_request_locked` e `invalid_field` (con `field`), con mensajes en español.
- `ports.py`: `ChangeProject`, `ChangeRequestRepository` y `DeliverableDirectory`.
- `is_web_link` pasa de `deliverables/domain/deliverable.py` a `backend/app/shared/links.py` para que lo usen los dos
  contextos sin importarse entre sí; `deliverables` lo sigue reexportando.

**Aplicación**: `backend/app/changes/application/`.

- `authority.py` (`edition` con `EDIT_PROJECT` y `deciding` con `RECORD_CHANGE_DECISION`) y `view.py`
  (`ChangeRequestView`, `view_for`).
- `documents.py`: comprueba con el puerto `DeliverableDirectory` que los ids de entregable sean del mismo proyecto
  (solo consulta si el cambio nombra alguno).
- `create_change_request.py`, `edit_change_request.py`, `transition_change_request.py` y `list_change_requests.py`.
  Los de escritura bloquean el proyecto (y el cambio) con `FOR UPDATE`, piden permiso a la política, auditan el éxito
  y cada rechazo (`change_request`, `Outcome.REJECTED`, `{"error": code}`, con versión) y solo elevan el proyecto o el
  cambio desconocidos (404, sin auditar).
- `access`: `Action.RECORD_CHANGE_DECISION`, resuelta en `policy.py` junto a las acciones documentales: solo el
  director de proyecto del proyecto, sin suplencia de socio ni director, en cualquier fase.

**Infraestructura y API**:

- `infrastructure/postgres_change_requests.py`: `PostgresChangeRequests` (proyecto con `FOR UPDATE` opcional, listado
  por creación, `get` que devuelve `None` si el id no es un UUID, alta con el id de la base y `ProjectNotFound` si el
  proyecto no es visible, guardado con `updated_at`) y `PostgresDeliverableDirectory` (ids de entregables del
  proyecto), todo con la conexión de `study_transaction` (RLS).
- `api/change_request_routes.py` (GET, POST, PATCH y `POST /{id}/transitions`), cuatro unidades de trabajo en
  `api/dependencies.py` y el router en `api/main.py`.

### Decisiones

- **Ids que no son UUID:** el adaptador devuelve `None` antes de consultar, así que la ruta responde 404
  `change_request_not_found` en vez de un error de Postgres.
- **Impacto en columnas:** diez columnas en vez de un `jsonb`, para que la regla «área marcada ⇒ descripción» sea un
  CHECK sencillo. Un área sin marcar se guarda con descripción vacía aunque llegue texto.
- **Decisión completa en la base:** además de exigir fecha, medio y quién al decidir, la base impide que un cambio no
  decidido los tenga.
- **Orden de comprobaciones al transicionar:** primero la transición (409), luego el permiso (403) y por último fecha y
  medio (422), como fijan los tests.
- **Auditoría:** la edición guarda el valor anterior y el nuevo de los campos tocados (el impacto como objeto, las
  listas como listas); aprobar y rechazar añaden `decision_date` y `decision_medium` al valor nuevo. El alta rechazada
  se audita con el código del proyecto, porque todavía no hay id.
- **Campos ausentes al crear:** `options` y `affected_documents` valen lista vacía y `decision` texto vacío; los
  textos obligatorios y el impacto no tienen valor por defecto.

### Tests corregidos (justificación)

- `backend/tests/changes/domain/test_change_request.py` (`TestDocuments.test_other_texts_are_not_deliverable_ids`):
  uno de los casos era `DELIVERABLE_ID.upper()`, pero `33333333-3333-3333-3333-333333333333` no tiene letras y en
  mayúsculas es el mismo texto, que `test_a_canonical_uuid_is_a_deliverable_id` exige aceptar. Los dos tests se
  contradecían. Se cambia por `ABCDEF00-3333-3333-3333-333333333333`, un UUID con letras en mayúsculas, que es lo que
  el caso quería comprobar. No se debilita.

### Verificación

Ruff 0.17.7 (la versión de CI), con `/home/sebastian/Projects/joe-s/.venv-back/bin`:

- `ruff check backend`: `All checks passed!`
- `ruff format --check backend`: `570 files already formatted`

Postgres local `staging-db-1` (puerto 54329, compartido con otro agente):

- `DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb pytest -q backend/tests/changes
  backend/tests/api/test_change_request_routes_postgres.py backend/tests/deliverables`: **402 passed**.
- `pytest -q backend/tests/api/test_change_request_routes.py backend/tests/test_architecture.py
  backend/tests/changes` (sin base): 225 passed y 34 skipped (los de integración).
- `DATABASE_URL=... pytest -q backend` (la suite entera): **5327 passed, 1 failed** en 23 min 57 s.

**Fallo de entorno, ajeno a RGB-38:**
`backend/tests/external_data/infrastructure/test_postgres_plot_cache.py::test_row_level_security_is_forced_on_the_table`
devuelve `[(True, True), (True, True)]` en vez de `[(True, True)]`. Su consulta a `pg_class` no filtra por esquema, y
en la base compartida queda un esquema de test huérfano (`t_4d43b962`, de otra ejecución) con su propia tabla
`plot_cache`. Falla igual al repetirlo solo y no toca nada de este cambio. El esquema no se ha borrado porque la base la
usa otro agente. Se arregla limpiando ese esquema o filtrando por `relnamespace = current_schema()::regnamespace`, como
hace el test de `change_requests`.

## Front · Desarrollador

Implementación sobre los tests en rojo de `d7b2475`, sin tocar ningún test (ninguno resultó incorrecto).

- `frontend/lib/change-requests.ts`: tipos del contrato, cliente HTTP con comprobación de la forma de las respuestas,
  etiquetas y motivos en español, validación espejo del servidor (`validateChangeRequestForm`, `validateDecision`,
  `isWebLink`, `isDeliverableId`) y API simulada para los `PRY-EJ-*` (PRY-EJ-001 equipo que edita, PRY-EJ-003
  director de proyecto, el resto sin cambios; entregables con UUID ficticios; mismos códigos y mensajes que el servidor).
- `frontend/components/change-requests/`: `ChangeRequestsScreen` (contenedor), `ChangeRequestTable` (tabla con
  `overflow-x-auto` y `wrap-anywhere`), `ChangeRequestForm` (crear y editar; la edición envía solo los campos
  cambiados; errores 422 junto a su campo y el resto en `role="alert"`) y `ChangeRequestDetail` (región con foco al
  abrir, campos en solo lectura, transiciones según `permissions` con el motivo como descripción accesible, doble clic
  ignorado y grupo «Registrar decisión del promotor»).
- `frontend/app/projects/[code]/change-requests/page.tsx` y pestaña «Cambios» en `ProjectTabs` (con `overflow-x-auto`
  en el `<nav>` y `whitespace-nowrap` en cada pestaña).

Checks en `frontend/`: `npm run lint` (0 errores; 2 avisos previos en `__tests__/lib/auth.test.ts`), `npm run typecheck`
(en verde con `@playwright/test` enlazado temporalmente desde el worktree `staging`; enlace borrado después) y
`npm test` (164 suites, 3716 tests en verde).
