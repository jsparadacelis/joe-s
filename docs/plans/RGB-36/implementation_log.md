# RGB-36 · Registro de implementación

Rama `rgb-36/document-deliverables`. Tarea **backend** de «Entregables con estados documentales y permisos»: el
contexto `deliverables` con el ciclo documental del PRD (borrador → en revisión → aprobado → emitido → subsanado →
final o archivado), las dos acciones documentales de la política, la copia inmutable de cada versión emitida, la
auditoría de cada transición y rechazo, y las rutas bajo `/api/projects/{code}/deliverables`. El front va en otro PR.

Los tests en rojo se escribieron antes de implementar (commit `c4a9608`); este registro empieza con el Desarrollador.

## Escritor de tests

- `backend/tests/deliverables/domain/test_deliverable.py`: las siete transiciones del PRD y las que no lo son
  (`invalid_transition`), los permisos por transición, `Deliverable.create` (v1 en borrador), `edit()` bloqueado en
  emitido/final/archivado, la emisión (firmante y fecha) y la corrección (versión n+1 que limpia la firma), y el enlace
  solo `http`/`https` (más `ftp`, `javascript` y texto suelto).
- `backend/tests/deliverables/application/{support.py,test_use_cases.py}`: los cuatro casos de uso con puertos
  simulados (`create_autospec`): crear/editar/listar/transicionar, permisos por función del proyecto, auditoría de cada
  éxito y de cada rechazo (permiso, transición inválida, bloqueado), proyecto o entregable desconocido, y las
  `permissions` (incluidas `can_edit` y `actions`) que se devuelven.
- `backend/tests/access/domain/test_policy.py` (`TestDocumentActions`): `APPROVE_DOCUMENT` solo para el líder técnico
  del proyecto y `ISSUE_DOCUMENT` solo para el firmante habilitado, en las ocho fases; socio y director **no** pueden
  suplirlos; ninguna otra función del proyecto los tiene; un rechazo devuelve quién puede; la IA tampoco.
- `backend/tests/deliverables/infrastructure/test_postgres_deliverables.py`: migración `023` con RLS forzada en las dos
  tablas, CHECKs (estado, versión, enlace, emitido con firmante y fecha, proyecto del mismo estudio), `rgb_app` no puede
  borrar entregables ni reescribir/borrar versiones, una versión por número, el adaptador (proyecto con `FOR UPDATE`,
  alta con id de la base, lectura por proyecto, guardado y versiones) y el aislamiento entre estudios A/B.
- `backend/tests/api/test_deliverable_routes.py`: las cuatro rutas con casos de uso simulados, forma de la respuesta,
  códigos de error (`project_not_found`, `deliverable_not_found`, `forbidden` con `allowed`, `invalid_transition`,
  `deliverable_locked`, `invalid_link`, `invalid_field`) y que solo existe `POST` bajo `/transitions`.
- `backend/tests/api/test_deliverable_routes_postgres.py`: el ciclo completo por HTTP contra Postgres real (crear,
  editar, enviar, aprobar, emitir con copia inmutable, bloqueo, subsanar, reemitir, finalizar y archivar), los permisos
  por rol de `AUTH_MODE=dev`, la auditoría de los rechazos, el aislamiento entre estudios y los 404/409/422.
- `backend/tests/test_architecture.py`: `deliverables` entre los contextos que piden permiso a la política; el dominio
  puro; el adaptador Postgres solo cableado en `api/dependencies.py`; ni `ai` ni `report` importan el contexto; solo
  `api/dependencies.py` y `api/deliverable_routes.py` tocan los casos de uso de escritura.

## Desarrollador

### Qué se hizo

**Base de datos** — `backend/migrations/023_deliverables.sql` (la 017 ya está ocupada por el endurecimiento de
auditoría):

- `deliverables`: una fila por documento con `study_id`, `project_id`, `name`, `phase`, `status` (CHECK con los siete
  estados), `version >= 1`, `author`, `reviewer`, `approver`, `signatory`, `issued_at`, `folder_link` (CHECK
  `^https?://[^[:space:]]+$`), `created_at`/`updated_at`. FK compuesta `(study_id, project_id)` a `projects`: ninguna
  fila cruza estudios. CHECK `issued_requires_signature` (emitido exige firmante y fecha).
- `deliverable_versions`: copia inmutable de cada versión emitida, PK `(deliverable_id, version)`, FK compuesta igual y
  `frozen_by`/`frozen_at`. `protect_study_table` (RLS forzada) en ambas; `REVOKE DELETE, TRUNCATE` en `deliverables` y
  `REVOKE UPDATE, DELETE, TRUNCATE` en `deliverable_versions`, más el disparador `reject_alteration()` (el de la 004)
  `BEFORE UPDATE OR DELETE OR TRUNCATE ... FOR EACH STATEMENT`.

**Dominio** — `backend/app/deliverables/domain/` (Python puro):

- `status.py`: `DocumentStatus` y `Transition`.
- `deliverable.py`: tabla `TRANSITIONS` (origen → destino y permiso), `allowed_transitions`, `required_permission`,
  `is_web_link`, `Deliverable.create` (v1 en borrador) y `edit`, `Deliverable.transition` (aprobar deja revisor y
  aprobador; emitir deja firmante y fecha; subsanar abre n+1 y limpia la firma) y `permissions_for` (`can_edit` y
  `actions` ordenadas). `edit()` en emitido/final/archivado lanza `DeliverableLocked`.
- `errors.py`: `project_not_found`, `deliverable_not_found`, `forbidden` (con `allowed`), `invalid_transition`,
  `deliverable_locked`, `invalid_field`/`invalid_link`, con mensajes en español.
- `ports.py`: `DeliverableRepository` y `DeliverableProject`.

**Aplicación** — `backend/app/deliverables/application/`:

- `authority.py` pregunta a la política central (`edition`, `approval`, `issuing`); `view.py` compone
  `DeliverableView(deliverable, permissions)`.
- `create_deliverable.py`, `edit_deliverable.py`, `transition_deliverable.py` y `list_deliverables.py`. Los tres de
  escritura bloquean proyecto y entregable (`FOR UPDATE`), calculan el permiso de cada acto, auditan éxito y rechazo
  (con `version` y `Outcome.REJECTED`) y solo elevan el proyecto/entregable desconocido. Al emitir, guardan primero la
  copia inmutable y después la fila viva.
- `access`: `Action.APPROVE_DOCUMENT` y `Action.ISSUE_DOCUMENT`; `policy.py` las resuelve por la función del
  proyecto (`TECHNICAL_LEAD`, `LICENSED_SIGNATORY`), sin suplencia de socio/director.

**Infraestructura y API**:

- `infrastructure/postgres_deliverables.py`: proyecto con `FOR UPDATE` opcional, listado por creación, alta con el id
  que asigna la base, guardado, copia de versión y versiones ordenadas; todo por la conexión de `study_transaction`
  (RLS).
- `api/deliverable_routes.py` (GET, POST, PATCH y `POST /{id}/transitions`), cuatro unidades de trabajo en
  `api/dependencies.py` y el router en `api/main.py`.

### Decisiones

- **Permisos documentales sin suplencias:** aprobar es solo del líder técnico del proyecto y emitir solo del firmante
  habilitado del proyecto. Ni socio ni director sustituyen; el resto de actos (crear, editar, enviar, devolver,
  subsanar, finalizar, archivar) van con `EDIT_PROJECT`, el mismo equipo que edita el paquete de RGB-35. Queda anotado
  en el plan como decisión a confirmar con RGB antes de desplegar.
- **Inmutabilidad:** la copia se escribe al emitir y la tabla no admite `UPDATE`/`DELETE`/`TRUNCATE` ni siquiera para
  `rgb_app`. «Subsanado» abre la versión n+1 en la fila viva con los datos de la emitida (mismo enlace y nombre) y
  limpia firma, aprobador, revisor y fecha; la emitida no se toca. Volver a emitir guarda la copia de la n+1.
- **Auditoría:** cada transición y cada rechazo (permiso, transición inválida, entregable bloqueado, enlace o campo
  inválido) escribe `deliverable`/acción/`ok|rejected` con la versión. El alta rechazada se audita con el código del
  proyecto porque todavía no hay id de entregable.
- **Errores:** se devuelven como resultado (`Resultado(error)`) dentro de la transacción para que la auditoría del
  rechazo se confirme; la ruta los traduce a 403/409/422. Proyecto y entregable desconocidos sí se elevan (404), porque
  no hay nada que auditar.
- **Enlace:** el dominio exige `http`/`https` con dominio y sin espacios; la base lo repite como CHECK. Cualquier otro
  esquema es 422 `invalid_link`.
- **`permissions` en la respuesta:** las calcula el servidor con la política real (`can_edit` y `actions`); el cliente
  nunca decide qué puede hacer.
- **Fase del entregable:** se toma de la fase actual del proyecto al crearlo; no se mueve al transicionar (el
  seguimiento del entregable de salida queda fuera de alcance).

### Tests corregidos (justificación)

- `backend/tests/deliverables/domain/test_deliverable.py`: la tabla esperada incluía `corrected → archived` y
  `archive` entre las acciones de una versión subsanada. El plan solo permite archivar desde borrador, en revisión,
  aprobado o final; subsanado solo vuelve a revisión. Se corrige la expectativa (no se debilita: sigue comprobando
  todas las transiciones y que las demás fallan).
- `backend/tests/deliverables/application/test_use_cases.py`: esperaba que el líder técnico viera solo `approve` y
  `can_edit = False`. La decisión de esta entrega da `EDIT_PROJECT` al líder técnico (equipo de RGB-35), así que ve las
  acciones de edición y `can_edit = True`. Se corrige la expectativa.
- `backend/tests/deliverables/infrastructure/test_postgres_deliverables.py`: el estado inválido se probaba pasando
  `status="published"` por el adaptador, que falla antes en Python (`DocumentStatus`); ahora se inserta por SQL para
  comprobar el CHECK de la base. El alta de versión se prueba con `issued_at` real porque el CHECK de emitido exige
  firmante y fecha.
- `backend/tests/api/test_deliverable_routes_postgres.py`: el rechazo de alta se probaba con un arquitecto con
  cualificación de firmante; el arquitecto **sí** edita (equipo de RGB-35), así que ahora se usa administración con esa
  cualificación. Se quita al líder técnico de la lista de «no aprueban» (es quien aprueba).
- `backend/app/deliverables/domain/errors.py`: el mensaje de transición inválida no contenía la palabra
  «transición»; se añade «esa transición no está permitida» para que el test de mensajes en español compruebe lo que
  dice el plan sin rebajar la aserción.

## Comprobaciones

Entorno: `DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb` (Postgres 16 local, `rgb:rgb`; el contenedor
`staging-db-1` ya ocupaba el puerto y se usó tal cual, sin tocar `joe-s-db-1`), intérprete
`/home/sebastian/Projects/joe-s/.venv-back` (Python 3.10, FastAPI 0.162.0, ruff 0.17.7).

- `git fetch origin`: la rama está sobre `origin/main` (`08f63e9`, merge del PR #132); sin conflictos.
- `ruff check backend`: **All checks passed!**
- `ruff format --check backend`: **542 ficheros ya formateados**.
- Suites de la tarea (dominio, aplicación, infraestructura, rutas simuladas y con Postgres, política y arquitectura):
  **512 pasan, 0 fallan** (54 s). Incluye **222 tests nuevos** del contexto y sus rutas
  (`domain/test_deliverable.py` 107, `application/test_use_cases.py` 39,
  `infrastructure/test_postgres_deliverables.py` 29, rutas simuladas 22 y rutas con Postgres 25), más los de
  `TestDocumentActions` y los dos de arquitectura.
- `pytest backend` completo con Postgres real: **5046 pasan, 0 fallan, 0 omitidos** (18 min 37 s), 4 avisos
  preexistentes (2 de `starlette.testclient` y 2 de `pydantic` en tests de concurrencia ajenos). Incluye toda la
  integración con RLS, la inmutabilidad de las versiones, el ciclo documental por HTTP y el aislamiento A/B.
- Fallas de entorno conocidas: **ninguna en esta pasada**. El contenedor `joe-s-db-1` estaba parado y su puerto
  (54329) lo ocupaba `staging-db-1` con las mismas credenciales; se usó ese Postgres tal cual y no se tocó
  `joe-s-db-1` (sigue parado).

## Pendiente para el front (otro PR)

- Pestaña «Entregables» del proyecto, tabla con chip de estado, versión y enlace, panel de detalle con las acciones
  permitidas y confirmación al emitir. Consume estas rutas; el contrato ya incluye `permissions`.
- Confirmar con RGB las decisiones 4 y 5 del plan (permisos sin suplencias y número de migración) antes de desplegar.
- La migración `023` no se ha aplicado en Supabase ni se ha desplegado nada: queda para el despliegue.
