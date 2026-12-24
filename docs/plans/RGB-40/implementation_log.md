# RGB-40 · Registro de implementación

Rama `rgb-40/task-board`. Tarea **backend** de «Tareas por fase y compromiso semanal»: contexto nuevo
`backend/app/tasks/` con el tablero de tareas por fase (`todo`, `in_progress`, `done_this_week`), el límite WIP
configurable por proyecto, los compromisos de la semana actual o la siguiente, la retirada antes del viernes y el
motivo de incumplimiento desde el viernes. El front va en otro PR.

Las decisiones de diseño del plan (secciones 1–11) se ejecutaron tal cual y siguen marcadas como **por confirmar con
RGB**.

## Qué se hizo

### Base de datos
- `backend/migrations/028_tasks.sql`:
  - `projects.wip_limit integer NOT NULL DEFAULT 4 CHECK (wip_limit BETWEEN 1 AND 20)`.
  - `project_tasks`: `study_id`, `project_id`, `phase` 0..7, `title` no vacío ≤ 300, `assignee_id` opcional con FK
    compuesta a `study_members (study_id, id)`, `status` (`todo`/`in_progress`/`done`/`discarded`),
    `discard_reason` obligatorio solo en `discarded` (≤ 1000), `completed_on` obligatorio solo en `done`, `created_by`,
    `version ≥ 1`, timestamps, `UNIQUE (study_id, id)`, `UNIQUE (study_id, project_id, id)` y FK compuesta del
    proyecto. `protect_study_table` y `REVOKE DELETE, TRUNCATE` a `rgb_app`.
  - `task_commitments`: `week_start date` con CHECK de lunes (`extract(isodow ...) = 1`), `committed_by`,
    `committed_at`, `withdrawn_at`, `miss_cause` ≤ 1000 con `cause_recorded_by`/`cause_recorded_at` que viajan juntos,
    `version ≥ 1`, timestamps, `UNIQUE (task_id, week_start)`, `UNIQUE (study_id, id)` y FK compuesta
    `(study_id, project_id, task_id) → project_tasks`. `protect_study_table` y `REVOKE DELETE, TRUNCATE`.
  - Sin funciones SQL nuevas.

### Dominio (Python puro, solo importa `backend.app.shared.text`)
- `backend/app/tasks/domain/task.py`: `Task`, `TaskStatus`, `TaskTransition`, `TaskPermissions`, transiciones
  (`start`, `finish`, `return`, `reopen` solo en la misma semana, `discard` terminal), creación/edición y reglas de
  permisos.
- `backend/app/tasks/domain/commitment.py`: `Commitment` con semana lunes–domingo, `week_start_of`, `week_end`,
  `parse_week_start`, `can_withdraw`, `can_record_cause`, `is_fulfilled`/`fulfilled_by`, `commit`, `recommit`,
  `withdraw`, `record_cause` (conserva el motivo si luego se termina).
- `backend/app/tasks/domain/errors.py` y `ports.py` (`TaskProject`, `TaskRepository`).

### Aplicación
- `backend/app/tasks/application/`: `authority.py` (`EDIT_PROJECT` y `EDIT_WIP_LIMIT` por la política central),
  `clock.py`, `trail.py`, `view.py` y los casos de uso `ListTasks`, `CreateTask`, `EditTask`, `TransitionTask`,
  `CommitTask`, `WithdrawCommitment`, `RecordMissCause`, `EditWipLimit`.
- Permisos calculados en servidor por fase (la fase actual se edita; las anteriores se leen solo; las futuras no
  tienen tareas), reloj inyectado y `studio_today` de `shared.clock`.
- Todo cambio y todo rechazo de negocio se audita con quién, qué, versión y entidad (`task`, `task_commitment`,
  `project`); los 404 se elevan sin auditar. Ninguna acción cambia el estado ni la fase del proyecto.

### Infraestructura, API y accesos
- `backend/app/tasks/infrastructure/postgres_tasks.py` (con `ids.py`): aislamiento por RLS, comprobación `is_uuid`,
  bloqueos `FOR UPDATE` en escrituras, `save_*` actualizando `version` y `updated_at = now()` y `set_wip_limit`.
- `backend/app/access/domain/actions.py` + `policy.py`: nueva acción `EDIT_WIP_LIMIT` con la misma autoridad que
  pausar (socio, director o director de proyecto); un `AiActor` queda denegado.
- `backend/app/api/task_routes.py`: las 8 rutas del plan (`GET/POST /tasks`, `PATCH /tasks/{id}`, `POST
  /tasks/{id}/transitions`, `PUT/DELETE /tasks/{id}/commitments/{week_start}`, `PUT .../miss-cause` y `PUT
  /wip-limit`) con errores `{detail: {code, message, ...}}` en español y sin camino de IA.
- `backend/app/api/dependencies.py` y `main.py`: ocho raíces de composición por transacción y router incluido.
- `backend/app/export/domain/entities.py`: `project_tasks` (persona `created_by`) y `task_commitments` (personas
  `committed_by`, `cause_recorded_by`) clasificados para RGB-44.

### Tests
- Nuevos: `backend/tests/tasks/domain/{test_task,test_commitment}.py`,
  `backend/tests/tasks/application/{support,test_task_use_cases,test_commitment_use_cases}.py`,
  `backend/tests/tasks/infrastructure/{test_postgres_tasks,test_postgres_commitments}.py`,
  `backend/tests/api/{test_task_routes_fakes,test_task_routes_postgres}.py`,
  `backend/tests/support/fake_tasks.py`.
- Ampliaciones: `backend/tests/access/domain/test_policy.py` (`EDIT_WIP_LIMIT`),
  `backend/tests/test_architecture.py` (pureza del dominio, `tasks` cliente de la política, aplicación sin otros
  contextos, adaptador solo desde raíces de composición, IA sin acceso al tablero y rutas sin IA),
  `backend/tests/export/domain/test_entities.py` y el soporte en memoria (`in_memory.py` son `wip_limit`,
  `project_tasks` y `task_commitments`; `fake_app.py` cables de tareas y reloj inyectable por cliente).

## Decisiones y correcciones

- **Reloj por cliente en fakes de API:** `fake_client` cachea la app por `Settings`; dos clientes de la misma
  configuración con relojes distintos compartían overrides y ganaba el último. La clave de caché incluye ahora la
  identidad del reloj cuando se pasa `clock`. No afecta a los tests existentes (no pasaban reloj).
- **Tests de friday/monday corregidos durante la escritura:** los casos de retirada y causas pendientes intentaban
  retirar un compromiso el viernes (cuando la retirada ya está cerrada) o comprometer una tarea `done` (prohibido).
  Se ajustaron para retirar en miércoles y usar una tarea terminada esa semana para el compromiso cumplido, de modo
  que prueban la regla del plan en vez de una situación imposible.
- **Orden de auditoría:** las expectativas de versión de `test_task_routes_postgres.py` se corrigieron para reflejar
  el orden real de las peticiones (la tarea principal sigue en la versión 7 al reanudarse y el rechazo de motivo
  conserva la versión existente del compromiso).
- **Fake de tareas:** `FakeTasks` replica `PostgresTasks` (estudio, UUIDs no encontrados, orden de creación,
  `ProjectNotFound` fuera del estudio y campos mutables).

## Verificación

Con `/home/sebastian/Projects/joe-s/.venv-back/bin/python` y
`DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb`:

- `ruff check backend`: **All checks passed!**
- `ruff format --check backend`: **737 files already formatted**.
- `pytest backend -n 3` (suite completa, integración incluida): **6501 passed, 6 warnings** en 396.78 s
  (0:06:36). Los 6 warnings son avisos preexistentes de Starlette/Pydantic en otros módulos, no fallos.
- `git diff --check`: sin errores.

### No verificado / fuera de alcance
- No se ha probado contra Supabase, Vercel ni Notion, ni se ha tocado producción ni otras ramas/worktrees.
- No hay cambios de frontend ni capturas (tarea backend; el front irá en otro PR).
- Las decisiones del plan marcadas «por confirmar con RGB» siguen pendientes de confirmación humana.
