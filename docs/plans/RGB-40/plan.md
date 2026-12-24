# RGB-40: tareas por fase y compromiso semanal (backend)

## Objetivo
Cada proyecto lleva un **tablero de tareas por fase** con tres columnas (`todo`, `in_progress`,
`done_this_week`) y un **límite WIP** configurable por proyecto (por defecto 4, entre 1 y 20).
Superar el límite avisa (`over_limit`), no bloquea. Además se pueden **comprometer tareas** para
la semana en curso o la siguiente (semana natural lunes–domingo en Europe/Madrid) y, desde el
viernes de esa semana, registrar el **motivo de incumplimiento** de un compromiso.

Solo backend: el front irá en otro PR.

## Decisiones de diseño (por confirmar con RGB)
1. **Contexto nuevo `backend/app/tasks/`** con `domain` (Python puro), `application` (casos de uso
   con puertos simulados) e `infrastructure` (Postgres). No importa FastAPI, Supabase ni otros
   contextos; la única dependencia externa del dominio es `shared.text` (`is_storable`).
2. **`Task`**:
   - `id`, `project_id`, `phase` (0..7), `title` (obligatorio, ≤ 300, `is_storable`),
     `assignee_id` opcional (`study_members.id`, miembro no revocado del mismo estudio),
     `status` (`todo` | `in_progress` | `done` | `discarded`), `discard_reason`, `completed_on`
     (día de calendario del estudio en que se terminó), `created_by`, `version`.
   - Nace en `todo`, versión 1, en la fase actual del proyecto. `completed_on` es `date`
     (no instante) porque las semanas y los compromisos son días del calendario de Madrid; se
     registra con el reloj inyectado (`studio_today`), nunca con `date.today()`.
3. **Transiciones** (`start`, `finish`, `return`, `reopen`, `discard`):
   - `start`: `todo` → `in_progress`.
   - `finish`: `in_progress` → `done` (fija `completed_on`).
   - `return`: `in_progress` → `todo`.
   - `reopen`: `done` → `in_progress`, solo si la semana actual es la misma en que se terminó
     (`completed_on`); limpia `completed_on`. Cualquier otra: `invalid_transition` 409.
   - `discard`: `todo` o `in_progress` → `discarded`, exige `reason` (≤ 1000). `discarded` es
     terminal.
4. **Fase actual**: crear, editar (título/asignado), mover (transiciones), comprometer y retirar
   un compromiso solo se permite sobre tareas de la fase actual del proyecto; cerrar/retirar una
   tarea de una fase anterior devuelve `task_read_only` 409. Las fases futuras no tienen tareas
   (el tablero las muestra vacías). Las fases anteriores se leen en modo solo lectura.
5. **Límite WIP** por proyecto (`projects.wip_limit`, `integer` 1..20, por defecto 4). Se cambia
   con la nueva acción `Action.EDIT_WIP_LIMIT` en `access`, con la misma autoridad que pausar
   (socio, director o director de proyecto de ese proyecto). `over_limit` se calcula sobre las
   tareas `in_progress` de la fase actual del proyecto y avisa, no bloquea.
6. **Semana**: lunes–domingo en Europe/Madrid. `week_start` es el lunes (fecha ISO). El reloj se
   inyecta en los casos de uso (por defecto `datetime.now(timezone.utc)`); el día del estudio se
   obtiene con `shared.clock.studio_today`.
7. **Compromisos (`Commitment`)**: uno por `(task_id, week_start)` único.
   - Una tarea `todo` o `in_progress` puede comprometerse para la semana actual o la siguiente.
     Otra semana: `invalid_field` en `week_start` (422).
   - Retirar un compromiso activo (`DELETE`) solo antes del viernes de su semana (lunes–jueves);
     desde el viernes: `withdrawal_closed` 409. No se borra la fila: se marca `withdrawn_at`.
   - Volver a comprometer reutiliza la fila (limpia `withdrawn_at`, actualiza `committed_by` y
     versión). Un `PUT` sobre un compromiso ya activo es idempotente.
   - **Cumplido** si la tarea se terminó en esa semana o antes (`completed_on <= domingo`).
   - **Motivo de incumplimiento** (`miss_cause`, texto obligatorio ≤ 1000): solo desde el viernes
     de esa semana (antes: `miss_cause_too_early` 409), sobre un compromiso activo y no cumplido
     (retirado: `commitment_not_active` 409; ya cumplido: `commitment_already_fulfilled` 409).
     Se puede registrar en semanas posteriores y aunque el proyecto haya cambiado de fase o la
     tarea se haya descartado. Si después se termina en la misma semana, el compromiso pasa a
     cumplido y el motivo se conserva.
8. **Permisos**:
   - Escribir (tareas, compromisos, causas): `Action.EDIT_PROJECT`, resuelto por la política
     central en cada operación.
   - Cambiar el límite WIP: `Action.EDIT_WIP_LIMIT` (misma autoridad que pausar).
   - Leer: cualquier miembro del estudio; los permisos de cada elemento se calculan en servidor.
   - Ningún camino de IA llega a `tasks` (regla y test de arquitectura).
9. **Auditoría**: todo cambio y todo rechazo de negocio se audita con quién, qué, cuándo y
   versión. Entidades `task` (`create`, `update`, `start`, `finish`, `return`, `reopen`,
   `discard`), `task_commitment` (`commit`, `recommit`, `withdraw`, `miss_cause`) y `project`
   (`edit_wip_limit`). Los 404 (proyecto/tarea/compromiso inexistente) se elevan y no auditan,
   como en RGB-39. El cambio del límite WIP no tiene versión propia en `projects`: se audita con
   el valor anterior y el nuevo.
10. **Tablero** (`GET /api/projects/{code}/tasks?phase=N`):
    - `phase` por defecto la fase actual; debe estar entre 0 y 7 (`invalid_field` 422).
    - `week_start` = lunes de la semana actual; `wip_limit`, `over_limit`.
    - `columns`: `todo`, `in_progress`, `done_this_week` (tareas `done` con `completed_on` dentro
      de la semana actual). Las descartadas no aparecen en columnas.
    - `commitment`: `{total, fulfilled}` de los compromisos activos de la semana actual de las
      tareas de la fase consultada.
    - `pending_causes`: compromisos activos, no cumplidos y sin motivo, de cualquier fase y
      semana, solo cuando el motivo ya se puede registrar (hoy ≥ viernes de su semana).
    - `permissions`: `{can_edit, can_edit_wip_limit}`; cada tarea lleva además
      `permissions: {can_edit, actions}`.
11. **Errores** `{detail: {code, message, ...}}` en español: `project_not_found`,
    `task_not_found`, `commitment_not_found` 404; `forbidden` 403 (+ `allowed`);
    `invalid_transition`, `task_read_only`, `task_not_committable`, `withdrawal_closed`,
    `commitment_not_active`, `miss_cause_too_early`, `commitment_already_fulfilled` 409;
    `invalid_field` (+ `field`) 422. Un `id` que no sea UUID o una fecha que no sea lunes nunca
    producen 500 (el repositorio comprueba UUID y la fecha se valida en el dominio → 422/404).

## Modelo de dominio (`backend/app/tasks/domain/`)
- `task.py`: `Task`, `TaskStatus`, `TaskTransition`, `TaskPermissions`, `allowed_transitions`,
  `permissions_for`; `Task.create`, `edit`, `start`, `finish(today)`, `return_to_todo()`,
  `reopen(today)`, `discard(reason)`.
- `commitment.py`: `Commitment`, `CommitmentPermissions` (si hiciera falta) y reglas puras:
  `week_start_of`, `week_end`, `parse_week_start`, `can_withdraw`, `can_record_cause`,
  `is_fulfilled`, `commit`, `recommit`, `withdraw`, `record_cause`.
- `errors.py`: `TaskError` base con `code`, `message`, `details()` y los errores anteriores.
- `ports.py`: `TaskProject(id, code, current_phase, wip_limit)`, `TaskRepository` (proyecto con
  lock opcional, fijar límite WIP, listar/obtener/crear/guardar tareas, `is_member`, listar/
  obtener/crear/guardar compromisos).

## Aplicación (`backend/app/tasks/application/`)
- `authority.py`: `edition` (`EDIT_PROJECT`) y `wip_edition` (`EDIT_WIP_LIMIT`) con `decide`.
- `view.py`: `TaskView`, `TaskResult`, `CommitmentView`, `CommitmentResult`, `BoardView` y
  funciones de vista.
- Casos de uso: `ListTasks` (`read`), `CreateTask`, `EditTask`, `TransitionTask`, `CommitTask`
  (PUT), `WithdrawCommitment` (DELETE), `RecordMissCause`, `EditWipLimit`. Constructor con
  repositorio, lector de funciones, log de auditoría y reloj inyectable (`_utc_now`).
- `trail.py`: entidades, snapshots y `audit_rejection`.

## Infraestructura
- `postgres_tasks.py` (`PostgresTasks(conn)`): consultas dentro de la transacción de negocio con
  RLS; `is_uuid` para ids; `FOR UPDATE` del proyecto/tarea/compromiso en escrituras; `save` con
  `version` y `updated_at = now()`; `set_wip_limit` actualiza `projects.wip_limit`.
- Migración `backend/migrations/028_tasks.sql`:
  - `projects.wip_limit integer NOT NULL DEFAULT 4 CHECK (wip_limit BETWEEN 1 AND 20)`.
  - `project_tasks`: `study_id`, `project_id`, `phase` 0..7, `title` no vacío ≤ 300,
    `assignee_id` FK compuesta `(study_id, assignee_id) → study_members (study_id, id)`, `status`
    con CHECK, `discard_reason` coherente con `discarded`, `completed_on` coherente con `done`,
    `created_by`, `version ≥ 1`, timestamps, `UNIQUE (study_id, id)` y
    `UNIQUE (study_id, project_id, id)`, FK compuesta del proyecto. `protect_study_table` y
    `REVOKE DELETE, TRUNCATE`.
  - `task_commitments`: `study_id`, `project_id`, `task_id`, `week_start date` con CHECK de lunes
    (`extract(isodow from week_start) = 1`), `committed_by`, `committed_at`, `withdrawn_at`,
    `miss_cause` ≤ 1000, `cause_recorded_by`, `cause_recorded_at`, `version ≥ 1`, timestamps,
    `UNIQUE (task_id, week_start)` y `UNIQUE (study_id, id)`, FK compuesta
    `(study_id, project_id, task_id) → project_tasks (study_id, project_id, id)` y de proyecto.
    `protect_study_table` y `REVOKE DELETE, TRUNCATE`. Sin funciones SQL nuevas.
- Exportación RGB-44 (`backend/app/export/domain/entities.py`): añadir `project_tasks`
  (`order_by created_at, id`, persona `created_by`) y `task_commitments`
  (`order_by created_at, id`, personas `committed_by`, `cause_recorded_by`). El test de
  migraciones/exportación exige clasificar toda tabla con `study_id`.

## API (`backend/app/api/task_routes.py`, `main.py`, `dependencies.py`)
| Método y ruta | Caso de uso | Respuesta |
| --- | --- | --- |
| `GET /api/projects/{code}/tasks?phase=N` | `ListTasks.read(context, code, phase)` | 200, tablero |
| `POST /api/projects/{code}/tasks` `{title, assignee_id?}` | `CreateTask.execute` | 201 |
| `PATCH /api/projects/{code}/tasks/{task_id}` `{title?, assignee_id?}` | `EditTask.execute` | 200 |
| `POST /api/projects/{code}/tasks/{task_id}/transitions` `{action, reason?}` | `TransitionTask.execute` | 200 |
| `PUT /api/projects/{code}/tasks/{task_id}/commitments/{week_start}` | `CommitTask.execute` | 200/201 |
| `DELETE /api/projects/{code}/tasks/{task_id}/commitments/{week_start}` | `WithdrawCommitment.execute` | 200 |
| `PUT /api/projects/{code}/tasks/{task_id}/commitments/{week_start}/miss-cause` `{cause}` | `RecordMissCause.execute` | 200 |
| `PUT /api/projects/{code}/wip-limit` `{limit}` | `EditWipLimit.execute` | 200 |

Composición en `dependencies.py` con unidades de trabajo por transacción (fila y auditoría
juntas): `list_tasks_unit_of_work`, `create_task_unit_of_work`, `edit_task_unit_of_work`,
`transition_task_unit_of_work`, `commit_task_unit_of_work`, `withdraw_commitment_unit_of_work`,
`record_miss_cause_unit_of_work` y `edit_wip_limit_unit_of_work`.

## Archivos
- Nuevos: `backend/app/tasks/{__init__,domain/{__init__,task,commitment,errors,ports},application/{__init__,authority,trail,view,list_tasks,create_task,edit_task,transition_task,commit_task,withdraw_commitment,record_miss_cause,edit_wip_limit},infrastructure/{__init__,postgres_tasks,ids}}.py`,
  `backend/app/api/task_routes.py`, `backend/migrations/028_tasks.sql`.
- Cambian: `backend/app/access/domain/actions.py` (nueva acción),
  `backend/app/access/domain/policy.py`, `backend/app/api/dependencies.py`,
  `backend/app/api/main.py`, `backend/app/export/domain/entities.py`.
- Tests: `backend/tests/tasks/domain/{test_task,test_commitment}.py`,
  `backend/tests/tasks/application/{support,test_task_use_cases,test_commitment_use_cases,test_board}.py`,
  `backend/tests/tasks/infrastructure/{test_postgres_tasks,test_postgres_commitments}.py`,
  `backend/tests/api/{test_task_routes,test_task_routes_postgres}.py`,
  `backend/tests/support/{fake_tasks,..}` y ampliaciones en
  `backend/tests/access/domain/test_policy.py`, `backend/tests/test_architecture.py`,
  `backend/tests/export/infrastructure/test_postgres_study_snapshot.py` si procede.

## Pruebas (TDD rojo → verde → refactor)
- Dominio puro: validaciones, transiciones (incluida reapertura en la misma semana y no en otra),
  semanas lunes–domingo, retirada antes/desde el viernes, motivo desde el viernes, cumplido antes/
  dentro/después de la semana, causa conservada al terminar.
- Aplicación con `create_autospec`: permisos, fase actual vs. anterior, auditoría de cambios y
  rechazos, reloj inyectado con DST de marzo/octubre, domingo 23:59, lunes 00:00 y cambio de año.
- Postgres real: migración 028 (CHECKs, FKs compuestas, RLS forzada, `REVOKE`), adaptador
  (incluye ids no UUID, bloqueo concurrente y aislamiento entre estudios) y RLS.
- API: TestClient con fakes (rumbos, errores, auditoría, IA ausente) y con Postgres real
  (integración, aislamiento, no-UUID/no-lunes sin 500).
- Arquitectura: dominio puro, adaptadores sólo desde la raíz de composición, `tasks` como cliente
  de la política central y ningún camino de IA al tablero.
- Exportación: `tasks` clasificado en `EXPORTED_ENTITIES`; test de catálogo y snapshot.

## Verificación
`ruff check backend`, `ruff format --check backend`, `pytest backend -n 3` con
`DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb` y el Python
`/home/sebastian/Projects/joe-s/.venv-back/bin/python`. Los resultados reales y lo no verificado
se registran en `docs/plans/RGB-40/implementation_log.md`.

## Fuera de alcance
Front, notificaciones, arrastrar y soltar, subtareas, dependencias entre tareas, historial de
cambios de fase desde tareas (una tarea nunca cambia el estado del proyecto), IA.
