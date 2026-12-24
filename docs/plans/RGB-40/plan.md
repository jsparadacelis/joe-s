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
4. **Fase actual**: crear, editar (título/asignado), mover (transiciones) y comprometer solo se
   permite sobre tareas de la fase actual del proyecto; editar o mover una tarea de una fase
   anterior devuelve `task_read_only` 409. Retirar un compromiso sí se permite aunque la tarea
   haya quedado en una fase anterior: así un compromiso de la semana siguiente no queda atrapado
   tras cambiar de fase el proyecto (la tarea sigue siendo de solo lectura para terminar/editar).
   Las fases futuras no tienen tareas (el tablero las muestra vacías). Las fases anteriores se
   leen en modo solo lectura.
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
   el valor anterior y el nuevo. La etiqueta de acción de auditoría se normaliza con un helper
   compartido (`safe_action`): solo se guarda una acción conocida recortada; cualquier valor
   malformado (vacío, NUL, surrogate, número, `null` o texto enorme) queda como `unknown` sin
   almacenar ni devolver el valor original a la persona. En `TransitionTask` el permiso se
   comprueba antes que la validez de la transición: quien no edita siempre recibe 403.
10. **Tablero** (`GET /api/projects/{code}/tasks?phase=N`):
    - `phase` por defecto la fase actual; debe estar entre 0 y 7 (`invalid_field` 422).
    - `week_start` = lunes de la semana actual; `wip_limit`, `over_limit` (si se consulta una
      fase distinta de la actual, `over_limit` es `false`).
    - `columns`: `todo`, `in_progress`, `done_this_week` (tareas `done` con `completed_on` dentro
      de la semana actual). Las descartadas no aparecen en columnas.
    - `commitment`: `{total, fulfilled}` de los compromisos activos de la semana actual de las
      tareas de la fase consultada.
    - `pending_causes`: compromisos activos, no cumplidos y sin motivo, de cualquier fase y
      semana, solo cuando el motivo ya se puede registrar (hoy ≥ viernes de su semana). Cada uno
      incluye `task_id`, `task_title`, `task_phase`, `task_status` y `can_record_cause` según el
      permiso de quien consulta.
    - `permissions`: `{can_edit, can_edit_wip_limit}`; cada tarea lleva además
      `permissions: {can_edit, actions, can_commit_weeks}` y `commitments`.
    - `can_commit_weeks`: lunes ISO de la semana actual y/o la siguiente todavía comprometibles
      por quien consulta; vacío sin permiso de edición, fuera de la fase actual, en tareas
      `done`/`discarded` o para semanas ya comprometidas activamente. Se calcula con
      `committable_weeks`, la misma regla pura que usa `CommitTask`.
    - `commitments` de cada tarea: solo activos de la semana actual y la siguiente, con
      `{week_start, fulfilled, miss_cause, permissions: {can_withdraw, can_record_cause}}`.
      `can_withdraw` depende del permiso de edición y del reloj (antes del viernes), no de la fase
      de la tarea. `can_record_cause` depende del permiso de edición, del reloj (desde el viernes)
      y de que el compromiso no esté cumplido.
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
- `commitment.py`: `Commitment` y reglas puras:
  `week_start_of`, `week_end`, `parse_week_start`, `can_withdraw`, `can_record_cause`,
  `committable_weeks`, `fulfilled_by`, `commit`, `recommit`, `withdraw`, `record_cause`.
- `errors.py`: `TaskError` base con `code`, `message`, `details()` y los errores anteriores.
- `ports.py`: `TaskProject(id, code, current_phase, wip_limit)`, `TaskRepository` (proyecto con
  lock opcional, fijar límite WIP, listar/obtener/crear/guardar tareas, `is_member`, listar/
  obtener/crear/guardar compromisos).

## Aplicación (`backend/app/tasks/application/`)
- `authority.py`: `edition` (`EDIT_PROJECT`) y `wip_edition` (`EDIT_WIP_LIMIT`) con `decide`.
- `view.py`: `TaskView`, `TaskResult`, `CommitmentView`, `CommitmentResult`, `BoardView` y
  funciones de vista; `CommitmentView` lleva `fulfilled`, `can_withdraw`, `can_record_cause` y
  los datos de la tarea para las causas pendientes; `TaskView` lleva sus compromisos.
- Casos de uso: `ListTasks` (`read`), `CreateTask`, `EditTask`, `TransitionTask`, `CommitTask`
  (PUT), `WithdrawCommitment` (DELETE), `RecordMissCause`, `EditWipLimit`. Constructor con
  repositorio, lector de funciones, log de auditoría y reloj inyectable (`_utc_now`).
- `trail.py`: entidades, snapshots y `audit_rejection`.
- `backend/app/audit/application/action_label.py`: `safe_action` y `UNKNOWN_ACTION`, compartido
  por las transiciones de tareas, riesgos, cambios y entregables.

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

## Revisión del PR #154
Correcciones pedidas en revisión, con tests en rojo antes del código y prueba real contra
Postgres:
1. Compromisos por tarea y `can_commit_weeks` en el tablero.
2. Causas pendientes con datos de la tarea y permiso `can_record_cause` por persona.
3. Retirada permitida aunque la tarea sea de una fase anterior, sin habilitar terminar/editar.
4. `over_limit` en `false` al consultar una fase distinta de la actual.
5. Etiqueta de auditoría segura compartida para acciones malformadas en tareas, riesgos, cambios
   y entregables; revisado el procedimiento municipal (no acepta acciones de la persona: solo
   constantes internas) y no requiere cambio.
6. En `TransitionTask`, permiso comprobado antes que la validez de la transición.

## Front

Pestaña «Tareas y semana» en el proyecto (`/projects/[code]/tasks`), después de «Plan y tiempos» en
`ProjectTabs`. Sigue el patrón de la pestaña «Riesgos» de RGB-39: cliente en `lib/`, simulación de los
`PRY-EJ-*`, pantalla cliente con componentes separados y página servidor. El servidor decide permisos, acciones,
semanas comprometibles, retirada y causa; el cliente solo pinta lo que recibe en `permissions` y recarga el tablero
tras cada escritura.

### Criterios
- **Cabecera:** «Semana del 21 al 27 de diciembre» a partir de `week_start` (fechas en UTC, nunca con la zona del
  navegador) y «Compromiso: N tareas · cumplidas M · lo no cumplido se registra con su causa desde el viernes».
- **Fase:** selector de 0 a 7 con la fase actual por defecto, siempre visible (también al cargar y con error); fases
  anteriores con el aviso «Fase anterior: sus tareas son de solo lectura.» (un compromiso futuro suyo sí se puede
  retirar); futuras vacías con aviso.
- **Orden:** cabecera y fase; «Compromisos no cumplidos», solo si hay alguno; botón «Nueva tarea»; tablero.
- **Columnas:** «Por hacer», «En curso» con contador `en curso / wip_limit` y «Hecho esta semana». Si `over_limit`,
  texto «Por encima del límite de trabajo en curso» además del color; avisa y no bloquea.
- **Tarjeta:** título, responsable (correo del miembro o «Sin responsable»), etiqueta «comprometida» (semana actual)
  o «comprometida la próxima semana», acciones según `permissions.actions` (Empezar, Hecho, Volver a por hacer,
  Reabrir, Descartar con motivo obligatorio), comprometer semana actual/siguiente según `can_commit_weeks`, retirar
  según `can_withdraw`, y editar título y responsable según `can_edit`. A la vista solo la acción principal (Empezar,
  Hecho o Reabrir) y «Más acciones», que despliega el resto (`aria-expanded`, cierre con Escape y foco de vuelta).
  Con dos compromisos, «Retirar el de esta semana» y «Retirar el de la próxima».
- **Nueva tarea:** botón que despliega el formulario (título y responsable opcional entre miembros no revocados) solo si
  `permissions.can_edit`.
- **Compromisos no cumplidos:** `pending_causes` con tarea, fase y semana; motivo obligatorio (máx. 1000) editable
  solo si `can_record_cause`, legible sin permiso.
- **Límite WIP:** dentro de «En curso», junto al contador; «Cambiar límite» despliega el campo (1 a 20) solo si
  `can_edit_wip_limit`.
- **Guardado sin recarga:** si la escritura va bien y falla la recarga, el formulario se cierra y la pantalla avisa «Se
  guardó, pero no se pudo actualizar el tablero.» con «Actualizar», que solo recarga.
- **Respuestas fuera de orden:** solo se pinta la respuesta de la última petición, para la última fase elegida.
- **Reglas de interfaz:** tras cada escritura se recarga el tablero (`GET /tasks?phase=N`), sin fiarse de las
  respuestas individuales que traen `commitments: []`; errores del servidor en español junto al campo o acción;
  segundo clic de doble clic ignorado; lo escrito se conserva si falla; estados de carga, error con reintento y
  vacío; mover con botones y foco razonable tras mover; botones y campos con etiquetas accesibles que incluyan el
  título de la tarea; `jest-axe`; `wrap-anywhere` en textos largos; sin desbordar a 320 px; solo tokens del tema.

### Archivos
- `frontend/lib/tasks.ts`: tipos del contrato, cliente HTTP (`fetchBoard`, `createTask`, `editTask`,
  `transitionTask`, `commitTask`, `withdrawCommitment`, `recordMissCause`, `editWipLimit`), etiquetas, formato de
  semana sin zona local, validación espejo y API simulada (`createTasksApi`, `createSampleTasksApi`, `tasksApiFor`).
- `frontend/components/tasks/`: `TasksScreen.tsx` (contenedor, fase, recarga y foco), `TaskCard.tsx`,
  `NewTaskForm.tsx`, `PendingCauses.tsx`, `WipLimitForm.tsx` y `fields.tsx`.
- `frontend/app/projects/[code]/tasks/page.tsx`: página servidor (tablero y miembros en paralelo; fallo con reintento
  en la pantalla cliente).
- `frontend/components/project/ProjectTabs.tsx`: pestaña «Tareas y semana».
- Tests: `frontend/__tests__/helpers/task-fixtures.ts`, `frontend/__tests__/lib/tasks.test.ts`,
  `frontend/__tests__/components/tasks/TasksScreen.test.tsx`,
  `frontend/__tests__/app/tasks-page.test.tsx` y `frontend/__tests__/components/project/ProjectTabs.test.tsx`.
- E2E: `frontend/e2e/tasks-board.spec.ts` (crear, comprometer, empezar, terminar, descartar, superar el límite y
  rol sin permiso; sin depender del día de la semana) y alta en `test:e2e`.
- Pantallazos: `docs/plans/RGB-40/screenshots/front-*.png` (claro y oscuro): tablero, límite superado, descartar
  con motivo, compromisos no cumplidos, solo lectura, 320 px, «Más acciones», formularios desplegados y guardado sin
  recarga.

### Simulación de los `PRY-EJ-*`
Sin red: `PRY-EJ-001` (fase 3, editor) con tareas en las tres columnas, compromisos de la semana actual y la
siguiente y un compromiso incumplido pendiente de causa; `PRY-EJ-002` de solo lectura (sin acciones, formularios ni
edición, 403 al escribir); `PRY-EJ-003` (fase 6) con el límite WIP superado; el resto empieza vacío. Las tareas de
fases anteriores se devuelven en solo lectura y las futuras vacías.

## Fuera de alcance
Notificaciones, arrastrar y soltar, subtareas, dependencias entre tareas, historial de cambios de fase
desde tareas (una tarea nunca cambia el estado del proyecto), IA.
