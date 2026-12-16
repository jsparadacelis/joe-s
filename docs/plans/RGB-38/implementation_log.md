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

## Front · Tester

Rama `rgb-38/front` rebasada sobre `origin/main` (con la pestaña «Entregables» de RGB-36, PR #135). Conflictos en
`ProjectTabs.tsx` y su test: se conservan las dos pestañas, «Cambios» después de «Entregables», y la barra con
`overflow-x-auto` (`ul` con `w-max min-w-full`, de RGB-36). Build de producción real (`npx next build --webpack` +
`npx next start -p 3038`, sin tocar el 3000), sin backend: los `PRY-EJ-*` responden con la API simulada de
`lib/change-requests.ts`. Navegador: Chromium headless de Playwright (`playwright-core` 1.66 + headless shell 1248),
1280 × 900 y 320 px, `locale` es-ES, tema con `localStorage['rgb-theme']` (`data-theme` comprobado en cada pasada).
Script de verificación con 44 comprobaciones por tema (88 en total), todas en verde al final.

### Comandos y resultados

- `npm run lint`: **0 errores**, los 2 avisos preexistentes de `__tests__/lib/auth.test.ts` (`_omit`).
- `npm run typecheck`: limpio con un `node_modules/@playwright/test` (y `playwright`, `playwright-core`) temporal en la
  raíz del worktree, enlazado al del worktree `staging` y borrado al terminar (el `node_modules` compartido no lo tiene;
  ajeno a RGB-38).
- `npm test`: **167 suites, 3812 tests en verde** (3803 tras el rebase + 9 nuevos del Tester).
- `npx next build --webpack`: compila; `ƒ /projects/[code]/change-requests` en la lista de rutas.
- Consola del navegador: solo lo preexistente del shell sin backend (`localhost:8000` rechazado). Ninguna petición de
  cambios a la red con los `PRY-EJ`; ningún error de página.

### Criterios verificados (build real)

- **Pestaña:** «Cambios» es la quinta de «Secciones del proyecto», tras «Entregables», con `aria-current` en su ruta. ✔
- **Lista:** `PRY-EJ-003` con los cinco estados como chip con texto; versión «vN»; `PRY-EJ-002` con «Aún no hay
  cambios registrados.». ✔
- **Crear:** vacío → errores junto a cada campo (`aria-invalid`) y foco en el primero; área marcada sin descripción →
  «Describe el impacto en el alcance.». Enlaces rechazados en el cliente: `javascript:alert(1)`, `ftp://…`, `https://`,
  `mailto:…`, `//…`, `data:…`, `http://ej emplo.example`, `https:///x` (tras el fallo 2), `JAVASCRIPT://…`. Un enlace en
  mayúsculas con espacios y líneas en blanco se acepta recortado. ✔
- **Detalle:** foco en la región «Detalle del cambio» al abrir; documentos con `target="_blank"` y
  `rel="noopener noreferrer"`, entregables por su nombre (sin UUID visibles); fecha DD/MM/AAAA, medio en español y quién
  lo registró. ✔
- **Permisos:** en `PRY-EJ-001` «Aprobar» y «Rechazar» desactivados con «Solo el director de proyecto puede registrar la
  decisión del promotor.» como descripción accesible. El motivo sin permiso de edición (`EDIT_REASON`) no se da en las
  muestras (el equipo edita todas) y queda cubierto por los tests de componentes. ✔
- **Decisión del promotor:** sin fecha ni medio, solo fecha o solo medio → error junto al campo y sin llamada (sigue
  «v2 · Analizado»); con los dos, «v3 · Aprobado», «10/12/2026», «Reunión», «director-ejemplo». ✔
- **Doble clic:** «Registrar cambio» crea una sola fila; «Analizar» e «Implantar» suben una sola versión; «Rechazar»
  solo abre el grupo; «Confirmar rechazo» decide una vez. ✔
- **Solo lectura:** aprobado, rechazado e implantado sin formulario ni controles, con «El cambio está …: ya no se puede
  modificar.». ✔
- **Teclado y foco:** Enter en la fila enfoca el detalle; Tab llega a «Cerrar» con `outline` visible; «Cerrar» devuelve
  el foco a la fila; «Cancelar» de la decisión vuelve a «Aprobar»/«Rechazar»; tras una transición el foco va a «Cambio
  actualizado». ✔ (tras el fallo 1)
- **Textos largos:** descripción de 640 caracteres sin espacios y enlace de más de 300 sin desbordar la página. ✔
- **320 px:** sin desplazamiento horizontal de la página en lista, detalle con el grupo de decisión y formulario; la
  tabla y las pestañas se desplazan dentro de su caja. ✔ (tras el fallo 3)
- **Claro y oscuro:** tokens de tema en todas las vistas (pantallazos). ✔

### Fallos encontrados (todos con test en rojo antes del arreglo)

1. **El foco caía al `body`.** Al cerrar el detalle (la fila no recuperaba el foco, ya apuntado por el Desarrollador),
   al cancelar «Nuevo cambio», al cancelar el grupo de decisión y tras una transición que quita el botón pulsado
   (p. ej. «Analizar»). Arreglo: `ChangeRequestsScreen` recuerda a dónde volver (la fila, por `data-change-id`, o
   «Nuevo cambio»); el detalle guarda referencias de los botones de acción y enfoca «Cambio actualizado»
   (`tabIndex=-1`) tras cada transición. Tests: bloque «focus after closing or acting» (4) de
   `ChangeRequestsScreen.test.tsx`.
2. **`https:///x` se aceptaba en el cliente.** El `URL` del navegador ignora las barras de más (host `x`), pero el
   `urlsplit` del servidor no encuentra host y responde 422; además la API simulada lo guardaba. Arreglo: `isWebLink`
   exige un carácter de host tras `//` (`/^https?:\/\/[^/?#\s]/i`, como `lib/deliverables.ts`). Tests: «… has no host
   for the server, so it is not a web link» (4 casos) en `__tests__/lib/change-requests.test.ts`.
3. **A 320 px el origen se partía cada dos letras.** La columna se encogía a unos píxeles («Pe/ón/pr/ot…») en vez de
   desplazar la tabla. Arreglo: el origen tiene `min-w-40` (sigue con `wrap-anywhere`). Test: «the origin keeps a
   minimum width and still wraps a long text».

Observaciones sin arreglo: el `input type="date"` del headless shell muestra `mm/dd/yyyy` aunque el `locale` sea es-ES
(lo decide el navegador); el detalle editable muestra los campos en el formulario y no en lectura, como en el plan.

### Pantallazos (`docs/plans/RGB-38/screenshots/`, datos ficticios de los `PRY-EJ`)

- `front-01-list-{light,dark}.png`: lista de `PRY-EJ-003` con los cinco estados.
- `front-02-create-error-{light,dark}.png`: «Nuevo cambio» con área sin descripción y enlace `javascript:` rechazado.
- `front-03-detail-actions-{light,dark}.png`: `PRY-EJ-001`, cambio analizado con «Aprobar» y «Rechazar» desactivados
  y su motivo.
- `front-04-decision-{light,dark}.png`: grupo «Registrar decisión del promotor» relleno (fecha y medio).
- `front-05-locked-{light,dark}.png`: cambio aprobado bloqueado, con el motivo, la decisión, fecha, medio y quién.
- `front-06-narrow-{light,dark}.png`: 320 px con la tabla desplazable y el detalle con el grupo de decisión.

## Front · Juez

**Veredicto: APROBADO.**

- **Contrato:** coincide con `backend/app/api/change_request_routes.py` y el dominio de `changes`. Rutas
  `GET/POST /api/projects/{code}/change-requests`, `PATCH …/{id}` (solo los campos cambiados) y
  `POST …/{id}/transitions` con `{action}` o `{action, decision_date, decision_medium}`; acciones, estados y medios con
  los mismos valores (`analyze/approve/reject/implement`, `email/meeting/signature/other`); respuesta con `version`,
  `decision_date`, `decision_medium`, `decided_by` y `permissions {can_edit, actions}`. Códigos: 404
  (`project_not_found`, `change_request_not_found`), 403 `forbidden`, 409 (`invalid_transition`,
  `change_request_locked`) y 422 `invalid_field` con `field`. La validación espejo usa los mismos límites (5000
  caracteres, 20 opciones, 20 documentos, años 2000–2100, UUID canónico, enlace con host) y la API simulada da los
  mismos mensajes.
- **Criterios:** todos cumplidos (pestaña, lista con chips y vacío, formulario de una página para crear y editar con
  edición parcial, errores junto al campo y avisos `role="alert"`, foco al detalle, enlaces con
  `rel="noopener noreferrer"`, transiciones según `permissions` con motivo, doble clic ignorado, decisión del promotor
  obligatoria, solo lectura con motivo, simulación PRY-EJ-001/003 y tokens de tema).
- **Tests:** no se ha debilitado ninguno. Entre los tests en rojo y la implementación no cambia ningún test; el Tester
  solo añade (9). En `ProjectTabs.test.tsx`, tras el rebase, se conservan todas las comprobaciones de RGB-36 y se
  añaden las de «Cambios» (orden, `href`, `aria-current`, Tab y axe); el único cambio es el nombre «four tabs» →
  «tabs», que ya no son cuatro.
- **Idioma, tokens, datos:** código en inglés e interfaz en español; solo colores de tema (`p-[18px]` es el mismo
  espaciado que `Panel`); datos ficticios (`(ejemplo)`, `ejemplo.example`, UUID inventados, `director-ejemplo`).
- **Accesibilidad:** etiquetas reales, `aria-invalid`/`aria-describedby`, motivos como descripción accesible de los
  botones desactivados, foco visible y axe sin violaciones en lista, formulario con errores, decisión y solo lectura.
- **Arreglos del Tester:** los tres tienen test. Mutaciones (restauradas después): quitar el host de `isWebLink`
  (`/^https?:\/\//i`) pone 2 tests en rojo (`https:///x`, `http:////…`); quitar el retorno del foco al cerrar y el
  foco en «Cambio actualizado» pone 2 en rojo del bloque «focus after closing or acting». `min-w-40` lo comprueba
  «the origin keeps a minimum width…».
- **Pantallazos:** los 12 `front-*` existen, se ven bien en claro y oscuro y corresponden al cambio (lista, error de
  creación, acciones desactivadas con motivo, decisión, bloqueado y 320 px).
- **Checks (Juez):** `npm run lint` 0 errores (2 avisos previos de `auth.test.ts`); `npm run typecheck` limpio con
  `@playwright/test` enlazado temporalmente en `<worktree>/node_modules` desde `staging` (borrado después);
  `npm test -- change-requests ProjectTabs`: 4 suites, 149 tests en verde.

Observación sin bloqueo: al editar, el formulario ordena los documentos (entregables marcados primero, después los
enlaces). Un cambio guardado con otro orden fuera de este formulario se enviaría como `affected_documents` modificado
aunque no se haya tocado. El servidor lo acepta y solo deja una edición sin efecto en la auditoría.
