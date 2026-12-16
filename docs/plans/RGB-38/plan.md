# RGB-38: registro de cambios (formulario de una página) · backend

## Objetivo
Cada proyecto lleva un **registro de cambios**: qué se quiere cambiar y por qué, con su impacto, las opciones
estudiadas, la recomendación, la decisión del promotor y los documentos afectados. Los cambios siguen una vida corta
y auditable (propuesto → analizado → aprobado o rechazado → implantado) y solo se implantan los aprobados. Esta
entrega es **solo el backend**; el formulario de una página irá en otro PR.

## Modelo de dominio (contexto nuevo `changes`, Python puro)
`ChangeRequest`:

- `id`, `project_id`; `origin`, `cause`, `description`, `recommendation` (textos obligatorios).
- `impact`: las cinco áreas del PRD —`scope` (alcance), `design` (diseño), `regulation` (normativa), `schedule`
  (plazo) y `documentation` (documentación)— y, en cada una, `applies` (marca) y `description` (descripción). Si un
  área está marcada, su descripción es obligatoria; si no, se guarda vacía.
- `options`: lista de opciones estudiadas (textos).
- `decision`: texto libre de la decisión (puede quedar vacío hasta que se conozca; se congela al aprobar o rechazar).
- `affected_documents`: enlaces `http`/`https` **o** identificadores de entregables de RGB-36 del mismo proyecto.
- `status`, `version` (1 al crear, +1 en cada transición, para la auditoría), `decision_date`, `decision_medium`,
  `decided_by`.

Las reglas de validación viven en el dominio (sin I/O). La pertenencia de los ids de entregable al proyecto la
comprueba la aplicación con un puerto (`DeliverableDirectory`), porque el dominio no puede consultar la base.

## Estados y transiciones
`PROPOSED` (propuesto) → `ANALYZED` (analizado) → `APPROVED` (aprobado) o `REJECTED` (rechazado);
`APPROVED` → `IMPLEMENTED` (implantado). Cualquier otra transición responde 409 `invalid_transition`; en particular
no se implanta nada rechazado. `APPROVED`, `REJECTED` e `IMPLEMENTED` no se editan (409 `change_request_locked`).

| Transición | Acción | Origen → destino |
| --- | --- | --- |
| analizar | `analyze` | proposed → analyzed |
| aprobar | `approve` | analyzed → approved |
| rechazar | `reject` | analyzed → rejected |
| implantar | `implement` | approved → implemented |

Aprobar y rechazar exigen **fecha** (`AAAA-MM-DD`, entre 2000 y 2100) y **medio** (`email`, `meeting`, `signature`,
`other`; en la interfaz: correo, reunión, firma, otro), y guardan quién lo registró. Es el registro manual de la
decisión del promotor: no hay portal de cliente.

## Permisos (decisión por confirmar)
- **Crear, editar, analizar e implantar:** `Action.EDIT_PROJECT`, el mismo equipo que edita el proyecto (RGB-35 y
  RGB-36): socio, director, director de proyecto, líder técnico, arquitecto y colaborador de obra.
- **Aprobar y rechazar:** acción nueva `Action.RECORD_CHANGE_DECISION`, solo para el **director de proyecto**
  (`ProjectRole.PROJECT_DIRECTOR`) del proyecto, sin suplencia de socio ni director. Se resuelve en la política
  central (`access.domain.policy`), no en los casos de uso.
- **La IA nunca cambia un estado:** el actor de IA solo tiene `READ` y ninguna ruta de IA toca este contexto.
- **Cada cambio de estado se audita** (también los rechazos) con quién, qué, cuándo y versión; proyecto y cambio
  desconocidos se elevan (404) sin auditar.

Estas reglas se anotan como **decisión por confirmar con RGB** antes de desplegar.

## API
Rutas bajo `/api/projects/{code}/change-requests`:

- `GET ""` → lista de cambios del proyecto con `permissions {can_edit, actions}`.
- `POST ""` → crea en `proposed` (201).
- `PATCH "/{change_request_id}"` → edición parcial de los campos del formulario; 409 si está bloqueado.
- `POST "/{change_request_id}/transitions"` con `{"action": "..."}` y, al aprobar o rechazar,
  `{"decision_date": "AAAA-MM-DD", "decision_medium": "email|meeting|signature|other"}`.

Respuesta: `{id, origin, cause, description, impact, options, recommendation, decision, affected_documents, status,
version, decision_date, decision_medium, decided_by, permissions}`. Errores con
`{detail: {code, message, ...}}`: 404 `project_not_found` / `change_request_not_found`, 403 `forbidden` (+
`allowed`), 409 `invalid_transition` / `change_request_locked`, 422 `invalid_field` (con `field`).

## Migración
`backend/migrations/024_change_requests.sql` (número indicado por la tarea; el 023 lo ocupa RGB-36): tabla
`change_requests` con CHECKs de estado, versión, medio y decisión completa, impacto con descripción cuando está
marcado, `options`/`affected_documents` como `jsonb` array, FK compuesta `(study_id, project_id)` a `projects`,
`protect_study_table` (RLS forzada) y `REVOKE DELETE, TRUNCATE` para `rgb_app`, como en la 022 y la 023. **No se
aplica en Supabase.**

## Archivos
- Dominio: `backend/app/changes/domain/{change_request.py,status.py,errors.py,ports.py}`.
- Aplicación: `backend/app/changes/application/{authority.py,view.py,create_change_request.py,edit_change_request.py,
  transition_change_request.py,list_change_requests.py}`.
- Infraestructura: `backend/app/changes/infrastructure/postgres_change_requests.py` (incluye la lectura de ids de
  entregables del proyecto).
- API: `backend/app/api/change_request_routes.py`, unidades de trabajo en `backend/app/api/dependencies.py` y router
  en `backend/app/api/main.py`.
- Política: `backend/app/access/domain/{actions.py,policy.py}`.
- Tests: `backend/tests/changes/**`, `backend/tests/api/test_change_request_routes*.py`,
  `backend/tests/access/domain/test_policy.py` y `backend/tests/test_architecture.py`.

## Decisiones por confirmar
1. **Permisos:** crear/editar/analizar/implantar con `EDIT_PROJECT` y aprobar/rechazar solo con
   `RECORD_CHANGE_DECISION` del director de proyecto del proyecto, sin suplencias. Confirmar con RGB.
2. **Bloqueo:** además de aprobado y rechazado, tampoco se edita lo ya implantado (viene de aprobado; editarlo
   cambiaría un cambio aprobado).
3. **Impacto:** las cinco áreas son obligatorias en el formulario (cada una marcada o no) y su descripción solo es
   obligatoria cuando el área está marcada.
4. **Decisión:** el texto `decision` es libre y opcional; el resultado estructurado vive en el estado y en
   `decision_date`/`decision_medium`/`decided_by`.
5. **Versión:** `version` cuenta cambios de estado (1 al crear) y es la que se escribe en la auditoría; no versiona
   el contenido editado.
6. **Número de migración:** `024_change_requests.sql`, el indicado por la tarea.

## Fuera de alcance
- Front (formulario de una página, tabla del registro, chips de estado y diálogo de aprobación/rechazo): otro PR.
- Notificaciones, adjuntos de archivo, portal del cliente y edición de un cambio ya decidido.
- Aplicar la migración en Supabase o desplegar.
