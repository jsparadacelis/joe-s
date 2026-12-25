# RGB-40 · Registro de implementación

Rama `rgb-40/task-board`. Tarea **backend** de «Tareas por fase y compromiso semanal»: contexto nuevo
`backend/app/tasks/` con el tablero de tareas por fase (`todo`, `in_progress`, `done_this_week`), el límite WIP
configurable por proyecto, los compromisos de la semana actual o la siguiente, la retirada antes del viernes y el
motivo de incumplimiento desde el viernes. El **front** de esta misma tarea se añadió después en esta rama
(`rgb-40/task-board-front`); su registro está en la sección «Front» al final.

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

## Revisión del PR #154 (commit `5a37d08`)

Se aplicaron los seis puntos de revisión con tests primero en rojo, después código y por último la suite
completa tras integrar `origin/main` (`a6257e3`). El merge con `main` no tuvo conflictos.

1. **Compromisos y semanas comprometibles en cada tarea:** `TaskPermissions` añade `can_commit_weeks` y
   `TaskView` añade `commitments`. La regla pura `committable_weeks` (en `domain/commitment.py`) calcula la
   semana actual y/o la siguiente, vacío sin permiso de edición, fuera de la fase actual, en tareas
   `done`/`discarded` o para semanas con compromiso activo; `CommitTask` y `ListTasks` usan las mismas reglas.
   `ListTasks` expone por tarea sus compromisos activos de la semana actual y la siguiente, cada uno con
   `week_start`, `fulfilled`, `miss_cause` y `permissions: {can_withdraw, can_record_cause}`.
2. **Causas pendientes con contexto y permiso:** `CommitmentView` lleva `task_id`, `task_title`, `task_phase`,
   `task_status`, `can_withdraw` y `can_record_cause`; `pending_causes` serializa además `task_title`,
   `task_phase`, `task_status` y el `can_record_cause` de quien consulta, en cualquier fase.
3. **Retirada sin quedar atrapada por el cambio de fase:** `WithdrawCommitment` ya no rechaza tareas de fase
   anterior por `task_read_only`; la tarea sigue siendo de solo lectura para editar/terminar/comprometer.
   `can_withdraw` y `can_record_cause` de la vista dependen del permiso de edición y del reloj, no de la fase.
   Tests añadidos con tarea de fase anterior y compromiso de la semana siguiente, en fakes y Postgres real.
4. **`over_limit` por fase consultada:** solo puede ser `true` si la fase pedida es la actual del proyecto;
   al consultar una fase distinta devuelve `false`.
5. **Acciones malformadas sin 500 ni eco del valor crudo:** nuevo
   `backend/app/audit/application/action_label.py` con `safe_action(action, known)` y `UNKNOWN_ACTION =
   "unknown"`. Guarda solo acciones conocidas recortadas y almacenables; vacío, `null`, número, NUL, surrogate
   o texto de 100 000 caracteres quedan como `unknown`. Se usa en `TransitionTask`, `TransitionRisk`,
   `TransitionChangeRequest` y `TransitionDeliverable`; los `InvalidTransition` usan una frase genérica en
   español sin insertar la acción desconocida. Tests de aplicación y de API contra Postgres real para los cuatro
   contextos comprueban 4xx, respuesta acotada (< 2000 bytes), `detail.transition == "unknown"` y auditoría
   `("unknown", "rejected")`. Revisado `backend/app/api/municipal_routes.py` y
   `backend/app/municipal/application/`: las acciones son constantes internas (`present`, `require`,
   `update_task`, `correct`, `grant`) y ninguna ruta recibe una acción de la persona; no requirió cambio.
6. **Permiso antes de validar la transición en tareas:** `TransitionTask.execute` resuelve el rol y la decisión
   de edición antes de parsear/comprobar la transición; quien no es editor recibe 403 incluso con una acción
   desconocida (`finish` sobre `todo` o `fly`), auditado con la etiqueta segura correspondiente.

### Contrato JSON final del tablero (`GET /api/projects/{code}/tasks?phase=N`)

```json
{
  "phase": 4,
  "current_phase": 4,
  "week_start": "2026-12-14",
  "wip_limit": 4,
  "over_limit": false,
  "columns": {
    "todo": [
      {
        "id": "uuid",
        "project_id": "uuid",
        "phase": 4,
        "title": "Título",
        "assignee_id": "uuid-o-null",
        "status": "todo",
        "discard_reason": null,
        "completed_on": null,
        "created_by": "demo-user",
        "version": 1,
        "permissions": {
          "can_edit": true,
          "actions": ["start", "discard"],
          "can_commit_weeks": ["2026-12-21"]
        },
        "commitments": [
          {
            "week_start": "2026-12-14",
            "fulfilled": false,
            "miss_cause": null,
            "permissions": {"can_withdraw": true, "can_record_cause": false}
          }
        ]
      }
    ],
    "in_progress": [],
    "done_this_week": []
  },
  "commitment": {"total": 1, "fulfilled": 0},
  "pending_causes": [
    {
      "id": "uuid",
      "project_id": "uuid",
      "task_id": "uuid",
      "week_start": "2026-12-14",
      "committed_by": "demo-user",
      "committed_at": "2026-12-14T09:00:00+00:00",
      "withdrawn_at": null,
      "miss_cause": null,
      "cause_recorded_by": null,
      "cause_recorded_at": null,
      "version": 1,
      "active": true,
      "fulfilled": false,
      "task_title": "Título",
      "task_phase": 4,
      "task_status": "todo",
      "can_record_cause": true
    }
  ],
  "permissions": {"can_edit": true, "can_edit_wip_limit": true}
}
```

Las respuestas de tarea individual (`POST /tasks`, `PATCH /tasks/{id}`, `POST /tasks/{id}/transitions`) usan
la misma forma `_task_json`; los compromisos de una tarea recién creada/respondida sin haber consultado el
tablero llevan `commitments: []` y `can_commit_weeks` calculado con las reglas puras de semana/permiso. Las
respuestas de compromiso (`PUT/DELETE .../commitments/...`, `PUT .../miss-cause`) añaden también
`task_title`, `task_phase`, `task_status` y `can_record_cause` al formato existente.

## Verificación

### Inicial (commits `48e61a3` y `90e0faf`)

Con `/home/sebastian/Projects/joe-s/.venv-back/bin/python` y
`DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb`:

- `ruff check backend`: **All checks passed!**
- `ruff format --check backend`: **737 files already formatted**.
- `pytest backend -n 3` (suite completa, integración incluida): **6501 passed, 6 warnings** en 396.78 s
  (0:06:36).

### Tras la revisión y el merge con `origin/main` (commits `5a37d08` y `a6257e3`)

Comandos ejecutados con el mismo Python y `DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb`:

- `ruff check backend`: **All checks passed!**
- `ruff format --check backend`: **742 files already formatted**.
- `pytest backend -n 3 -q`: **6576 passed, 6 warnings** en 426.05 s (0:07:06). Los 6 warnings son avisos
  preexistentes de Starlette/Pydantic en otros módulos, no fallos.
- `git diff --check`: sin errores.

### No verificado / fuera de alcance
- No se ha probado contra Supabase, Vercel ni Notion, ni se ha tocado producción ni otras ramas/worktrees.
- No hay cambios de frontend ni capturas (tarea backend; el front irá en otro PR).
- Las decisiones del plan marcadas «por confirmar con RGB» siguen pendientes de confirmación humana.
- El commit final de documentación solo toca `docs/plans/RGB-40/`; no requiere repetir la suite de código.

---

## Front (rama `rgb-40/task-board-front`)

Pestaña «Tareas y semana» en `/projects/[code]/tasks`, con el mismo patrón que «Riesgos» (RGB-39): cliente en
`lib/`, simulación local de los `PRY-EJ-*`, componentes separados en `components/tasks/` y página servidor. No se
modificó código de backend.

### Qué se hizo
- `frontend/lib/tasks.ts`: tipos del contrato del tablero y de sus escrituras, validador de forma
  (`invalid_tasks_response`), cliente HTTP (`fetchBoard`, `createTask`, `editTask`, `transitionTask`,
  `commitTask`, `withdrawCommitment`, `recordMissCause`, `editWipLimit`), etiquetas en español, fechas de semana
  calculadas solo en UTC (`addDaysIso`, `weekRangeLabel`), validación espejo y API simulada
  (`createTasksApi`, `createSampleTasksApi`, `tasksApiFor`, `localToday`).
- `frontend/components/tasks/`: `TasksScreen.tsx` (selector de fase 0–7, carga inmediata con estado de carga,
  avisos de fase anterior/futura, recarga del tablero tras cada escritura y foco tras mover), `TaskCard.tsx`
  (acciones de estado, comprometer la semana actual/siguiente, retirar, editar título y responsable, descartar con
  motivo obligatorio, etiquetas accesibles con el título de la tarea), `NewTaskForm.tsx`, `PendingCauses.tsx`,
  `WipLimitForm.tsx` y `fields.tsx` (campos, errores junto al campo o en alerta, doble clic ignorado).
- `frontend/app/projects/[code]/tasks/page.tsx`: página servidor con `metadata.title = "Tareas y semana"`,
  `fetchProject` + `notFound()`, tablero y miembros en paralelo con `Promise.allSettled`; un fallo del tablero
  muestra el motivo y «Reintentar» sin ocultar la cabecera; los miembros caídos dejan el tablero con «Persona
  desconocida»; los `PRY-EJ-*` no tocan la red.
- `frontend/components/project/ProjectTabs.tsx`: nueva pestaña «Tareas y semana» (`/projects/{code}/tasks`) después
  de «Plan y tiempos» (8 pestañas en total).
- Simulación `PRY-EJ-*` con las mismas reglas que `list_tasks.py` y los casos de uso: `PRY-EJ-001` (fase 3,
  editable, tres columnas, compromisos actual/siguiente, límite 4 y causa pendiente de la semana anterior),
  `PRY-EJ-002` (solo lectura, sin acciones ni formularios, causa legible y 403 al escribir), `PRY-EJ-003`
  (fase 6, 5 en curso con límite 4: `over_limit`), y `PRY-EJ-004` a `007` vacíos en sus fases.
- Tests escritos antes de la implementación: `frontend/__tests__/helpers/task-fixtures.ts`,
  `frontend/__tests__/lib/tasks.test.ts`, `frontend/__tests__/components/tasks/TasksScreen.test.tsx`,
  `frontend/__tests__/app/tasks-page.test.tsx` y actualización de
  `frontend/__tests__/components/project/ProjectTabs.test.tsx`.
- E2E `frontend/e2e/tasks-board.spec.ts` añadido a `test:e2e`: crear, comprometer para esta semana, empezar,
  terminar, descartar con motivo, superar el límite WIP avisando sin bloquear (y volver a por hacer), y rol sin
  permiso en solo lectura con 403 de la API. Usa el proyecto sembrado `PRY-2026-005` (fase 3) y títulos únicos;
  no prueba retirada ni causa de incumplimiento porque dependen del día de la semana y el entorno E2E no controla
  el reloj.

### Decisiones y correcciones
1. **Orden de `ProjectTabs`:** la nueva pestaña se inserta entre «Plan y tiempos» y «Equipo». El test que comparaba
   la lista exacta de 4 enlaces se actualizó a los 8 enlaces en su orden real, añadiendo tests de `href`,
   `aria-current="page"` solo en `/tasks` y secuencia de Tab. No se debilitó ninguna aserción.
2. **Test de `invalid_transition` en `tasks.test.ts`:** la versión inicial reabría una tarea y probaba `finish`
   sobre ella, pero tras `reopen` la tarea queda legítimamente `in_progress` y `finish` es válido. Se corrigió el
   test para probar `finish` sobre una tarea descartada (`other.id`) y exigir 409 `invalid_transition`; sigue
   siendo una expectativa estricta de transición inválida, no se eliminó la comprobación.
3. **Error de serialización detectado por E2E:** la primera versión pasaba el objeto `api` desde la página
   servidor a `TasksScreen`, y Next fallaba en tiempo de ejecución con «Functions cannot be passed directly to
   Client Components». Se eliminó la prop en la página: el servidor carga el estado inicial con `tasksApiFor` y
   `TasksScreen` obtiene su propia API en cliente con `tasksApiFor(code)`, igual que `RisksScreen`. Los tests
   unitarios no lo veían; el build/E2E real sí.
4. **Foco visible:** `TaskCard` tenía `focus:outline-none`, que el test existente de `keyboard-focus.test.tsx`
   prohíbe; se quitó y se mantuvo el anillo con tokens (`focus-visible:ring-2 focus-visible:ring-point`) más el
   `:focus-visible` global.
5. **Rol sin permiso en E2E:** en `AUTH_MODE=dev`, `DevProjectRoles` asigna el rol de estudio `architect` a la
   función de edición, por lo que un actor `architect` sí podía editar. El paso de solo lectura usa la identidad
   `administration` sin cualificaciones, que no es gestión ni función de edición.
6. **Consultas E2E:** el formulario WIP tiene nombre accesible «Editar límite de trabajo en curso», que también
   coincide parcialmente con la etiqueta del campo; el test acota el localizador al formulario.

### Verificación ejecutada
- `npm --prefix frontend ci`: instalación completada (708 paquetes; avisos `EBADENGINE` por Node v20.12.2).
- `npm --prefix frontend run lint`: **0 errores**, 2 avisos preexistentes en `__tests__/lib/auth.test.ts`.
- `npm --prefix frontend run typecheck`: limpio.
- `npm --prefix frontend test -- --runInBand`: **178 suites, 4116 tests pasados** en 169.403 s.
- `npm --prefix frontend run build`: build de producción correcto (incluida la ruta `/projects/[code]/tasks`).
- `scripts/e2e-local.sh --fresh` (con build real y API/Postgres local en `localhost:54329`): **3 tests E2E
  pasados** en 14.9 s: `opportunity-to-preliminary.spec.ts`, `portfolio.spec.ts` y `tasks-board.spec.ts`.
- `git diff --check`: sin problemas de espacios.

### Revisión del PR #155
Tests en rojo antes del código para los fallos 1, 2 y 3.
1. **Guardado con recarga fallida:** `onWrite` solo falla si falla la escritura. Si falla la recarga, el formulario se
   cierra o se limpia y la pantalla avisa «Se guardó, pero no se pudo actualizar el tablero.» con «Actualizar», que solo
   recarga. La causa ya guardada muestra «Motivo registrado.» para que no se envíe otra vez. Probado al crear, empezar y
   registrar una causa.
2. **Respuestas fuera de orden:** cada petición del tablero lleva un número y solo se pinta la última. Tras una
   escritura se recarga la fase elegida en ese momento y, si la persona cambió de fase, no se le mueve el foco.
   Añadido: si la escritura falla cuando ya se dejó la fase, el error sale en la pantalla, porque su formulario ya no
   existe.
3. **Selector de fase** siempre visible; conserva el foco al cargar y con error.
4. **Tarjetas:** acción principal y «Más acciones». Si solo existe la principal, el segundo botón no aparece. Al abrir
   «Editar» o «Descartar» el desplegable se cierra, y «Cancelar» devuelve el foco a «Más acciones».
5. **Orden:** compromisos no cumplidos y «Nueva tarea» encima del tablero; límite dentro de «En curso». Plegar «Nueva
   tarea» conserva el borrador.
6. **Texto** de fase anterior corregido.

Tests ajustados al diseño nuevo, sin quitar comprobaciones de comportamiento: abren antes el desplegable o el
formulario; la lista vacía de compromisos ya no tiene texto, se comprueba que el bloque no aparece; el límite de solo
lectura se comprueba en el contador «n / 4».

Verificación sobre el código final (`origin/main` ya estaba incluido en la rama):
- lint: 0 errores (2 avisos preexistentes en `auth.test.ts`); typecheck: limpio.
- jest completo: **178 suites, 4131 tests en verde**.
- `scripts/e2e-local.sh --fresh` (build de producción, API y Postgres reales): **3 tests E2E pasados**.
- Con un guion temporal de Playwright sobre ese montaje se forzó un 500 solo en la recarga tras crear una tarea: aviso
  visible, un único `POST` y una sola tarea después de «Actualizar».

### Pantallazos (`docs/plans/RGB-40/screenshots/`, build real, datos ficticios, claro y oscuro)
Rehechos tras la revisión y mirados uno a uno:
- `front-01-board-{light,dark}.png`: tablero de `PRY-EJ-001`.
- `front-02-over-limit-{light,dark}.png`: `PRY-EJ-003` (5 / 4) con el aviso de límite superado.
- `front-03-discard-reason-{light,dark}.png`: descarte con el motivo escrito.
- `front-04-pending-causes-{light,dark}.png`: causa de un compromiso no cumplido, encima del tablero.
- `front-05-read-only-{light,dark}.png`: `PRY-EJ-002`, sin acciones ni formularios.
- `front-06-320px-{light,dark}.png`: 320 px con «Más acciones» abierto; `scrollWidth === 320`.
- `front-07-more-actions-{light,dark}.png`: «Más acciones» con dos compromisos que retirar.
- `front-08-new-task-and-limit-{light,dark}.png`: «Nueva tarea» y «Cambiar límite» desplegados.
- `front-09-saved-not-refreshed-{light,dark}.png`: guardado correcto con la recarga fallida (`PRY-2026-005`, demo).

### No verificado / notas
- No se ha probado contra Supabase, Vercel, producción ni Notion, ni en dispositivos reales; no se tocaron otras
  ramas/worktrees ni producción.
- El E2E no cubre retirada de compromiso ni registro de causa (dependen del día de la semana; el entorno no tiene
  control de reloj). Esas reglas están cubiertas por los tests unitarios de `tasks.test.ts` y
  `TasksScreen.test.tsx` con fechas fijas.
- Los avisos `EBADENGINE` y de Supabase por Node 20 son preexistentes del entorno, no del cambio.

## Publicación (2026-12-25)

Migración 028 aplicada, API `rgb-api-00024-w6x` y PR #155 mergeado. Con sesión de socio, la pestaña «Tareas y semana» carga vacía con el límite 0/4. No se ha creado ninguna tarea en producción.
