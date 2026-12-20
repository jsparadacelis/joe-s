# RGB-37 · Trámite municipal: requerimientos y subsanaciones (full-stack)

## Objetivo

Seguimiento interno, dentro de la **fase 4 · Proyecto básico**, del trámite de licencia municipal:

1. **Presentación** del proyecto básico al ayuntamiento.
2. **Requerimiento** municipal: descripción, fecha de recepción, plazo de subsanación, lista de tareas y creación de un **entregable de corrección enlazado a la versión emitida**.
3. **Subsanación**: solo con todas las tareas del requerimiento hechas; el entregable corregido queda disponible y el trámite vuelve a esperar a la autoridad.
4. **Licencia concedida** con sus condiciones (lista no vacía).

La espera de la autoridad se integra con el sistema de pausas de RGB-21: al presentar y al presentar una subsanación se abre una pausa con motivo `authority_wait`; al registrar un requerimiento o conceder la licencia se cierra la pausa de autoridad abierta (sin tocar una pausa de otro motivo). Es un registro interno de hitos de la fase 4, no un nuevo estado del proyecto: **ninguna acción de IA lo modifica**.

> Nota: la página de RGB-37 en Notion no está accesible en este entorno. Este plan se basa en el encargo recibido y en los patrones de RGB-36 (entregables), RGB-38 (cambios) y RGB-39 (riesgos). Actualizar Notion cuando esté disponible queda pendiente.

## Modelo de dominio (contexto nuevo `backend/app/municipal/`, Python puro)

### `MunicipalProcedure` (`municipal/domain/procedure.py`)
- `id`, `project_id`.
- `status`: `MunicipalStatus` → `PRESENTED` (`presented`), `REQUIREMENT` (`requirement`), `CORRECTED` (`corrected`), `GRANTED` (`granted`).
- `presented_on` (`date`), `granted_on` (`date | None`), `license_conditions: tuple[str, ...]` (vacío hasta conceder).
- `requirements: tuple[Requirement, ...]` en orden cronológico.
- `version`: empieza en 1 y sube en cada cambio (presentación, requerimiento, tarea, subsanación, licencia).

`Requirement`:
- `id`, `description` (obligatoria, ≤ 2000), `received_on`, `due_on` (`due_on >= received_on`), `status` (`open` / `corrected`), `completed_on: date | None`.
- `issued_deliverable_id`, `issued_version`, `correction_deliverable_id`, `correction_version`: enlace a la versión emitida y al entregable corregido (versión n+1).
- `tasks: tuple[RequirementTask, ...]` (al menos una al crear el requerimiento).

`RequirementTask`: `id`, `description` (obligatoria, ≤ 500), `done` (bool).

### Fábricas y métodos
- `MunicipalProcedure.present(project_id=, presented_on=)` → nace `PRESENTED`, versión 1.
- `register_requirement(description=, received_on=, due_on=, tasks=..., issued_deliverable_id=, issued_version=, correction_deliverable_id=, correction_version=, now=)` → solo desde `PRESENTED` o `CORRECTED`; valida campos/plazo/lista de tareas no vacía; nace `Requirement` `open`; pasa el trámite a `REQUIREMENT`.
- `toggle_task(requirement_id, task_id, done)` → solo en `REQUIREMENT` con el requerimiento `open`; actualiza `done` y sube versión.
- `correct(requirement_id, completed_on)` → solo en `REQUIREMENT` con el requerimiento `open`; exige todas las tareas hechas (`PendingTasks`, 409); marca el requerimiento `corrected` con `completed_on`; pasa el trámite a `CORRECTED`.
- `grant(conditions, granted_on)` → solo desde `PRESENTED` o `CORRECTED`; condiciones lista no vacía de textos no vacíos ≤ 1000; pasa a `GRANTED` y guarda `granted_on` y `license_conditions`.
- `allowed_actions`, `permissions_for(procedure, can_edit_project=)`:
  - `presented`: `require`, `grant`.
  - `requirement`: `correct`, `toggle_task` (la UI deshabilita «Subsanar» hasta completar las tareas; el servidor lo rechaza con 409).
  - `corrected`: `require`, `grant`.
  - `granted`: ninguna.
  - Sin `EDIT_PROJECT`: `can_edit_project=false`, `actions=[]`.
- `is_authority_waiting(status)`: `presented` o `corrected` (la espera está abierta).

### Errores (`municipal/domain/errors.py`, mensajes en español)
`MunicipalError` base (`code`, `message`, `details()`):
- `ProjectNotFound` (`project_not_found`, 404), `ProcedureNotFound` (`procedure_not_found`, 404), `RequirementNotFound` (`requirement_not_found`, 404), `TaskNotFound` (`task_not_found`, 404).
- `Forbidden` (`forbidden`, 403, `allowed`).
- `AlreadyPresented` (`already_presented`, 409), `NotInPhaseFour` (`not_in_phase_four`, 409), `ProjectPaused` (`project_paused`, 409), `InvalidTransition` (`invalid_transition`, 409, `status`, `action`), `PendingTasks` (`pending_tasks`, 409), `IssuedDeliverableMissing` (`issued_deliverable_missing`, 409, `deliverable_id` si se indicó).
- `InvalidField` (`invalid_field`, 422, `field`), con `required`/`invalid` en español.

### Puertos (`municipal/domain/ports.py`)
- `MunicipalProject(id, code, study_id, current_phase)`.
- `MunicipalRepository`: `get_project(code, lock=False)`, `get(project_id, lock=False)`, `add(project_id, procedure)`, `save(procedure)`, `find_issued_deliverable(project_id, deliverable_id=None)` → `IssuedDeliverableRef(id, version, phase, status)` | `None`, `open_correction_deliverable(project_id, deliverable_id, actor, at)` → `(issued_version, correction_version)`.
  - La implementación Postgres hace la transición documental con las reglas de `deliverables` (`Transition.CORRECT` sobre un entregable `ISSUED`) y guarda la fila viva; la versión emitida permanece inmutable en `deliverable_versions`. La implementación en memoria replica ambos.
- Se reutiliza `timing.domain.ports.PauseRepository` (`get_open_pause`, `add`, `close`, `set_paused`) para las pausas `authority_wait`.

## Estados y transiciones

| Acción | Desde | Hasta | Notas |
| --- | --- | --- | --- |
| `present` | — | `presented` | Crea el trámite; solo fase 4; abre pausa `authority_wait` con `expected_resumption` recibido. |
| `require` | `presented`, `corrected` | `requirement` | Crea requerimiento con plazo y tareas; crea/abre entregable corrector enlazado a la versión emitida; cierra pausa `authority_wait`. |
| `toggle_task` | `requirement` | `requirement` | Marca/desmarca una tarea del requerimiento abierto. |
| `correct` | `requirement` | `corrected` | Todas las tareas hechas; marca el requerimiento `corrected`; abre pausa `authority_wait` con `expected_resumption`. |
| `grant` | `presented`, `corrected` | `granted` | Condiciones no vacías; cierra pausa `authority_wait`; terminal. |

Cualquier otra transición: `InvalidTransition` (409) auditado. Un requerimiento corregido no se reabre; si el ayuntamiento pide más, se registra otro requerimiento desde `corrected`.

## Permisos, auditoría e IA

- **Escribir** (presentar, requerir, tareas, subsanar, conceder): `Action.EDIT_PROJECT` vía `access.application.actors.decide` (mismo equipo que edita el proyecto, RGB-35/36/39). La fase 4 exige que el proyecto esté en fase 4 para crear/actuar.
- **Leer**: cualquier miembro del estudio (bajo RLS), con permisos calculados por el servidor.
- **Auditoría**: cada éxito y cada rechazo (permiso, fase, pausa, transición inválida, tareas pendientes, campos, entrega inexistente/no emitida) se registra con quién, qué, cuándo y versión. Entidad `municipal_procedure` (y `deliverable` cuando el requerimiento abre la corrección), acciones `present`, `require`, `update_task`, `correct`, `grant`. En rechazos sin trámite todavía se usa el código del proyecto como `entity_id`.
- **IA**: `ai`/`report` no importan `municipal` y nadie fuera del contexto, su ruta y la raíz de composición alcanza los casos de uso de escritura.
- **Pausas**: `expected_resumption` es obligatorio en `present` y `correct`, fecha ISO `>= hoy` (reloj UTC como `PauseService`). Si hay cualquier pausa abierta al presentar/subsanar → `project_paused` (409). `require`/`grant` cierran solo una pausa abierta con motivo `authority_wait`; si hay otra pausa abierta, no la tocan.

## Migración `backend/migrations/026_municipal_procedure.sql`

Sin aplicar a Supabase (solo archivo y tests locales).

- `municipal_procedures`: `id`, `study_id`, `project_id` único, `status` CHECK (`presented`, `requirement`, `corrected`, `granted`), `presented_on`, `granted_on`, `license_conditions jsonb` array de textos, `version ≥ 1`, `created_at`, `updated_at`. FK compuesta `(study_id, project_id)` a `projects`; CHECK de coherencia (`granted` exige `granted_on` y condiciones no vacías; no concedido no tiene licencia); `UNIQUE (study_id, id)`; `protect_study_table`, `REVOKE DELETE, TRUNCATE`.
- `municipal_requirements`: `id`, `study_id`, `procedure_id`, `description`, `received_on`, `due_on` (`due_on >= received_on`), `status` (`open`/`corrected`), `completed_on`, `issued_deliverable_id`, `issued_version`, `correction_deliverable_id`, `correction_version`, `created_at`, `updated_at`, `version`. FK compuesta `(study_id, procedure_id)` a `municipal_procedures`; FK compuesta a `projects`; FKs a `deliverables (study_id, id)` para ambos entregables; CHECKs de estado/fechas/versiones. Índice por procedimiento y creación. `protect_study_table`, `REVOKE DELETE, TRUNCATE`.
- `municipal_requirement_tasks`: `id`, `study_id`, `requirement_id`, `description`, `done`, `created_at`. FK compuesta `(study_id, requirement_id)` a `municipal_requirements`; `protect_study_table`, `REVOKE DELETE, TRUNCATE`.
- `deliverables` necesita `UNIQUE (study_id, id)` para las FK compuestas si aún no existe (se añade en 026).
- Todas las tablas tienen RLS forzada vía `protect_study_table`; `rgb_app` no puede borrar.

## API (`backend/app/api/municipal_routes.py`)

Bajo `/api/projects/{code}/municipal`:

| Método y ruta | Caso de uso | Respuesta |
| --- | --- | --- |
| `GET /` | `GetMunicipalProcedure.execute(context, code)` | 200 `{procedure: {...} | null}` (sin trámite: `{"procedure": null}`) |
| `POST /` `{expected_resumption}` | `PresentProcedure.execute(...)` | 201 vista del trámite |
| `POST /requirements` `{description, received_on, due_on, tasks, deliverable_id?}` | `RegisterRequirement.execute(...)` | 201 vista del trámite |
| `PATCH /requirements/{requirement_id}/tasks/{task_id}` `{done}` | `ToggleRequirementTask.execute(...)` | 200 vista del trámite |
| `POST /requirements/{requirement_id}/correct` `{expected_resumption}` | `CorrectRequirement.execute(...)` | 200 vista del trámite |
| `POST /license` `{conditions}` | `GrantLicense.execute(...)` | 200 vista del trámite |

Forma del trámite: `{id, status, presented_on, granted_on, license_conditions, version, requirements: [{id, description, received_on, due_on, status, completed_on, issued_deliverable_id, issued_version, correction_deliverable_id, correction_version, tasks: [{id, description, done}]}], permissions: {can_edit_project, actions}}`.

Errores `{detail: {code, message, ...}}`: 404 `project_not_found`, `procedure_not_found`, `requirement_not_found`, `task_not_found`; 403 `forbidden` (+ `allowed`); 409 `already_presented`, `not_in_phase_four`, `project_paused`, `invalid_transition`, `pending_tasks`, `issued_deliverable_missing`; 422 `invalid_field` (+ `field`). Cualquier otra ruta/método: 405.

Casos de uso en `municipal/application/`: `GetMunicipalProcedure`, `PresentProcedure`, `RegisterRequirement`, `ToggleRequirementTask`, `CorrectRequirement`, `GrantLicense`; vistas `MunicipalView`, `RequirementView`, `TaskView` y resultados con `error` para auditar rechazos dentro de la transacción. Composición en `api/dependencies.py` con unidades de trabajo RLS (una transacción por petición; reutilizan `PostgresPauses` y `PostgresDeliverables`/adaptador municipal).

## Front

Pestaña «Trámite municipal» en `ProjectTabs` (después de «Riesgos» o antes; se elige al final para no romper el orden existente), ruta `/projects/[code]/municipal`.

- `frontend/lib/municipal.ts`: tipos, cliente HTTP (`fetchMunicipalProcedure`, `presentProcedure`, `registerRequirement`, `toggleRequirementTask`, `correctRequirement`, `grantLicense`), etiquetas en español, acciones por estado, motivos de deshabilitado, validación espejo y API simulada para `PRY-EJ-*` (`createSampleMunicipalApi`, `municipalApiFor`).
- `frontend/components/municipal/MunicipalScreen.tsx`: contenedor cliente con estado, avisos `role="status"`/`role="alert"`, recarga desde la API.
  - Sin trámite: panel explicativo y formulario «Presentar trámite» con fecha prevista de respuesta (`expected_resumption`), validación y error junto al campo.
  - Trámite presentado/en espera: estado, fecha de presentación, pausa de autoridad si está abierta, acciones «Registrar requerimiento» y «Conceder licencia».
  - Requerimiento: descripción, fechas recibida/límite (dd/mm/aaaa), plazo, lista de tareas con casillas (`role=checkbox`) y envío al marcarlas, botón «Subsanar» deshabilitado con motivo si faltan tareas; formulario de subsanación con fecha prevista de reaparición de la respuesta.
  - Licencia: formulario de condiciones (una por línea, al menos una) y, ya concedida, resumen con lista de condiciones y fecha.
  - Historial de requerimientos (incluidos los corregidos) con enlaces a la versión emitida y al entregable de corrección, mostrando el nombre del entregable si está cargado.
  - Solo lectura si `permissions.can_edit_project` es falso (controles desactivados con motivo visible).
- `frontend/app/projects/[code]/municipal/page.tsx`: página servidor que carga proyecto, trámite y entregables; errores de carga con `Notice tone="bad"`.
- Tests Jest/RTL: `frontend/__tests__/lib/municipal.test.ts`, fixtures, componentes, página y `ProjectTabs.test.tsx`.
- Pantallazos con datos ficticios `PRY-EJ-*`, claro y oscuro, en `docs/plans/RGB-37/screenshots/` (lista/presentación, requerimiento con tareas, subsanación, licencia concedida y 320 px).

## Archivos

- Back nuevo: `backend/app/municipal/{__init__,domain/{__init__,procedure,status,errors,ports},application/{__init__,authority,view,trail,get_municipal_procedure,present_procedure,register_requirement,toggle_requirement_task,correct_requirement,grant_license},infrastructure/{__init__,postgres_municipal}}.py`, `backend/app/api/municipal_routes.py`, `backend/migrations/026_municipal_procedure.sql`.
- Back cambios: `backend/app/api/dependencies.py`, `backend/app/api/main.py`, `backend/tests/test_architecture.py`, `backend/tests/support/{fake_app,in_memory,fake_municipal}.py` (nuevo fake), tests en `backend/tests/municipal/`, `backend/tests/api/`, `backend/tests/contracts/`.
- Front nuevo: `frontend/lib/municipal.ts`, `frontend/components/municipal/`, `frontend/app/projects/[code]/municipal/page.tsx`, tests y `docs/plans/RGB-37/screenshots/`.
- Front cambios: `frontend/components/project/ProjectTabs.tsx` y su test.

## Decisiones abiertas / dudas

1. **Fase 4 obligatoria**: se exige `current_phase == 4` para escribir; lectura disponible en cualquier fase. Confirmar si debe permitirse preparar el trámite en fase 3.
2. **Fecha prevista de respuesta**: `expected_resumption` obligatoria en presentar y subsanar porque `pauses.expected_resumption` es `NOT NULL`; el front propone una fecha. Confirmar si debe tener un valor por defecto.
3. **Condiciones de licencia**: lista no vacía; no se admite concesión sin condiciones porque el entregable de fase habla de «licencia concedida con condiciones».
4. **Entregable corregido**: se elige el `deliverable_id` emitido indicado o, si no se indica, el último entregable emitido del proyecto; la transición usa la regla documental existente (`ISSUED → CORRECTED`, versión n+1) y conserva la versión emitida inmutable.
5. **Pausa de autoridad**: si existe otra pausa abierta, presentar/subsanar devuelve 409 y requerir/conceder no la cierran.
6. **Número de migración**: `026`, siguiente a `025_risks_issues_decisions.sql` en `main`.
7. **Notion**: no accesible; pendiente actualizar la tarea (estado y línea de cambios) cuando el entorno lo permita.

## Fuera de alcance

Notificaciones o correo al ayuntamiento, subida de documentos, tasas, integración con sedes electrónicas, cambio automático de fase o de entregable de salida, y cualquier acción de IA.
