# RGB-37 · Registro de implementación

Rama `rgb-37` (worktree `.claude/worktrees/rgb-37`), desde `origin/main` (`eed2e5b`). Tarea **full-stack** «Trámite
municipal: requerimientos y subsanaciones». Deepseek escribió el plan, el dominio y los casos de uso y se quedó sin
créditos a mitad de la infraestructura; Claude terminó la infraestructura, la API, el front, la verificación y este
registro. Nada aplicado a Supabase, nada desplegado, sin PR.

## Commits

| Commit | Qué |
| --- | --- |
| `299db62` | Plan (deepseek) |
| `54e8d21` | Dominio `municipal/domain` (deepseek) |
| `611a036` | Casos de uso `municipal/application` (deepseek) |
| `2847362` | Infraestructura `PostgresMunicipal` y migración `026_municipal_procedure.sql` |
| `daac0dd` | Rutas, composición, fakes, contratos, tests de rutas y de arquitectura |
| `18b7113` | Tests del front en rojo |
| `167bdca` | Pestaña «Trámite municipal» y pantallazos |
| `e5b8a9f` | Registro de implementación y estado |
| merge | `origin/main` con el PR #145 (`873a1fa`), sin conflictos |
| `378526c` | Back: «hoy» en Madrid (`studio_today`) y `expected_answer` en la vista |
| `5d9273b` | Front: `todayIsoDate` y «Respuesta prevista», pantallazos regenerados |

## Back

### Qué se hizo

- **Migración 026** (sin aplicar a Supabase): `municipal_procedures`, `municipal_requirements` y
  `municipal_requirement_tasks`, con `study_id`, FKs compuestas por estudio (proyecto, trámite, requerimiento y los dos
  entregables), CHECKs de estado, fechas, licencia coherente (concedida ⇔ fecha y condiciones no vacías) y versión
  n+1 de la corrección. `UNIQUE (study_id, id)` en `deliverables` para las FKs. Las tres tablas con
  `protect_study_table` (RLS forzada y política por estudio) y `REVOKE DELETE, TRUNCATE` a `rgb_app`. Verificado en
  `test_municipal_schema.py`: `tables_without_rls()` vacío, `relforcerowsecurity` en las tres, `rgb_app` recibe
  `InsufficientPrivilege` al borrar o truncar y otro estudio no ve filas; los tests del adaptador corren con
  `study_transaction` (rol `rgb_app`), así que `SELECT/INSERT/UPDATE` funcionan bajo RLS.
- **`PostgresMunicipal`**: proyecto (con `FOR UPDATE`), trámite con requerimientos y tareas en orden de creación
  (`position`), altas que devuelven los ids de la base, guardado de trámite, requerimiento y tarea, el último entregable
  emitido (o el indicado) y `open_correction`, que aplica la transición documental `CORRECT` del contexto
  `deliverables` sobre la fila viva; la versión emitida de `deliverable_versions` no se toca.
- **API** `backend/app/api/municipal_routes.py` bajo `/api/projects/{code}/municipal`: `GET`, `POST` (presentar),
  `POST /requirements`, `PATCH /requirements/{r}/tasks/{t}`, `POST /requirements/{r}/correct`, `POST /license`;
  404 / 403 / 409 / 422 como en el plan y 405 para el resto. Seis unidades de trabajo en `api/dependencies.py` (una
  transacción por petición con `PostgresMunicipal`, `PostgresPauses`, roles y auditoría) y el router en `main.py`.
- **Fakes** `backend/tests/support/fake_municipal.py` (`FakeMunicipal`, `FakePauses`) cableados en `fake_app.py`, con
  contrato contra Postgres en `backend/tests/contracts/test_municipal_contract.py` (13 escenarios × 2 = 26 tests).
- **Tests de rutas**: 32 funciones (41 casos) sobre fakes en `test_municipal_routes_fakes.py` y 3 de punta a punta
  contra Postgres en `test_municipal_routes_postgres.py` (trámite completo con pausas, versión emitida inmutable y
  auditoría; RLS entre estudios; rechazo auditado sin cambios).
- **Arquitectura** (`test_architecture.py`): dominio puro y adaptador cableado solo por la raíz de composición; `ai`
  y `report` no importan `municipal`; los casos de uso de escritura solo los alcanzan su contexto, su ruta y
  `dependencies.py`; la ruta no menciona IA; `municipal` añadido a los contextos que piden permiso a la política.

### Decisiones

- **`can_present` en `GET`** (desviación del plan, que solo devolvía `{procedure: null}`): sin trámite, la pantalla no
  podía saber si la persona puede presentarlo y enseñaba un formulario que acababa en 403. `GET` devuelve
  `{procedure, can_present}`; `can_present` es verdadero solo sin trámite, en fase 4 y con edición del proyecto
  (`GetMunicipalProcedure.can_present`, 5 tests de aplicación).
- **Puertos**: el puerto final de deepseek difiere del plan (`add_requirement`, `save_requirement`, `save_task`,
  `get_issued_deliverable`, `open_correction` en vez de `find_issued_deliverable` y
  `open_correction_deliverable`). Se respeta porque los casos de uso ya estaban escritos y probados contra él.
- **Orden de los eventos de auditoría** en una misma transacción: comparten `now()`, así que el test Postgres ordena
  por `created_at, entity DESC` (el evento del trámite antes que el del entregable) en vez de por `id` aleatorio.
- **«Hoy» es la fecha de Madrid**. Al principio el PR #145 no estaba en `origin/main` y se usó el reloj UTC con un
  TODO. Mergeado #145, se fusionó `origin/main` y:
  - back: `fields.studio_day(clock)` llama a `shared/clock.py::studio_today` en presentar (`presented_on`, validación
    de `expected_resumption`, inicio de la pausa), registrar requerimiento (cierre de la pausa), subsanar
    (`completed_on`, validación, pausa) y conceder (`granted_on`, cierre). TDD: `TestStudioToday`, con un reloj a
    2026-03-29T23:30Z (ya 30 de marzo en Madrid), 5 tests en rojo con UTC (29 de marzo) y en verde después;
  - los tests de rutas calculan su `TODAY` con `studio_today()`, no con la fecha UTC (fallarían cerca de medianoche);
  - front: `localToday` desaparece y se usa `lib/today.ts::todayIsoDate`. El test de medianoche de Madrid
    (`jest.useFakeTimers` a 2026-03-29T23:30Z, con la TZ de Jest fijada en `Europe/Madrid`) **pasó a la primera**:
    `localToday` ya usaba la fecha local, no la UTC; el cambio es quitar el duplicado.
- **Fecha prevista de respuesta** (resuelve la duda 3): `MunicipalView.expected_answer` es la
  `expected_resumption` de la pausa `authority_wait` abierta, solo con el trámite presentado o subsanado.
  `GetMunicipalProcedure` recibe ahora el puerto `PauseRepository` (`PostgresPauses` en `dependencies.py`, `FakePauses`
  en `fake_app.py`); presentar y subsanar devuelven la fecha recién enviada; registrar y conceder, `null`. La API
  añade `expected_answer` (ISO o `null`) al JSON del trámite; el front lo valida y «Estado del trámite» muestra
  «Respuesta prevista: dd/mm/aaaa». Tests nuevos: 5 de aplicación (`TestGet`) y aserciones en presentar y subsanar,
  4 rutas sobre fakes y 2 aserciones contra Postgres; en el front, 2 lecturas rechazadas sin el campo o con un tipo
  incorrecto, la API simulada en todo el recorrido y 3 de pantalla.

### Tests corregidos (justificación)

- `test_postgres_municipal.py::TestProcedures::test_add_requirement_assigns_ids_and_persists_fields_and_tasks`: el
  valor esperado vaciaba los ids de las tareas pero no el del requerimiento, que el mismo test ya comprueba que la base
  asigna (`assert saved.id`). El código era correcto; el test comparaba un id asignado con `""`. Se vacía también
  `id` en la comparación; la aserción de que se asigna se mantiene, así que no se debilita.
- Mismo archivo: `ruff` (B023) señalaba una lambda que capturaba la variable del bucle; se enlaza como argumento por
  defecto. Sin cambio de lo que se prueba.

## Front

### Qué se hizo

- `frontend/lib/municipal.ts`: tipos del contrato, cliente HTTP con comprobación de forma
  (`invalid_municipal_response`), etiquetas, `openRequirement`, `pendingTasks`, `correctReason`, `deadlineLabel`,
  validación espejo del servidor y API simulada (`createSampleMunicipalApi`, `municipalApiFor`). PRY-EJ-006 (fase 4)
  empieza sin trámite y se puede recorrer entero; PRY-EJ-005 tiene la licencia concedida con un requerimiento
  subsanado (solo lectura); el resto de muestras no está en fase 4.
- `frontend/components/municipal/`: `MunicipalScreen` (estado, avisos y foco), `ExpectedResumptionForm` (presentar y
  subsanar, propone hoy + 30 días), `RequirementForm`, `OpenRequirement` (plazo, tareas con casillas, «Subsanar»
  desactivado con el motivo visible y como descripción), `LicenseForm`, `RequirementHistory` y `DeliverableLink`
  (enlaces a la pestaña «Entregables» con nombre y versión).
- `frontend/app/projects/[code]/municipal/page.tsx`: carga trámite y entregables en el servidor; si falla el trámite,
  aviso `role="alert"`; si fallan los entregables, se nombran «Entregable».
- `ProjectTabs`: «Trámite municipal» después de «Riesgos» (orden fijado en el test).
- `Panel` acepta `titleId` opcional (la sección pasa a región con nombre); sin cambios para los usos existentes.
- `lib/deliverables.ts`: entregables de fase 4 en las muestras PRY-EJ-005 (`DLV-EJ-005-0`, final v2) y PRY-EJ-006
  (`DLV-EJ-006-1` y `-2`, emitidos), los mismos que enlaza el trámite simulado.

### Tests (escritos antes de implementar)

`__tests__/lib/municipal.test.ts` (32), `__tests__/components/municipal/MunicipalScreen.test.tsx` (26, incluidos los 2
del Tester), `__tests__/app/municipal-page.test.tsx` (8) y `ProjectTabs.test.tsx` (+4 y orden exacto
«Fase y promoción, Plan y tiempos, Equipo, Entregables, Cambios, Riesgos, Trámite municipal»).

### Tester (build real)

`npx next build --webpack` + `next start -p 3037` sin backend (las muestras no tocan la red; los
`ERR_CONNECTION_REFUSED` de consola son las llamadas del shell a `localhost:8000`, como en RGB-39). Chromium 1259 de
Playwright a 1280 px y 320 px, tema por `localStorage['rgb-theme']` comprobado con `data-theme`.

- Flujo completo en PRY-EJ-006: fecha pasada → error junto al campo; presentar → registrar requerimiento con tres
  tareas → marcar tareas («Subsanar» se habilita al marcar la última) → subsanar → conceder licencia. ✔
- PRY-EJ-005 (concedida, solo lectura) y PRY-EJ-001 (fuera de fase 4: sin formulario, con el motivo). ✔
- 320 px: sin desbordamiento horizontal en ninguna pantalla (`scrollWidth <= innerWidth`). ✔
- Hallazgos corregidos con test: (1) las casillas se desactivaban mientras se enviaba un cambio y el foco se perdía;
  ahora siguen activas y un segundo cambio espera al primero (test «a second task change waits…»); (2) caso de plazo
  vencido cubierto («Venció hace 2 días»). (3) `tokens.test`/`color-classes.test`: `divide-y` y `first:border-t-0` no
  son clases de tokens y «PR #145» en un comentario parecía un color: se usan tarjetas con `border-hair` y se reescribe
  el comentario.
- Solo lectura con un requerimiento abierto (casillas desactivadas con el motivo) se comprueba en Jest; ninguna
  muestra del build lo tiene.

Pantallazos en `screenshots/` (claro y oscuro): `01-present`, `02-present-error`, `03-requirement-tasks`,
`04-ready-to-correct`, `05-corrected`, `06-granted`, `07-granted-sample-read-only`, `08-not-phase-four`,
`09-320px-forms`, `10-320px-granted`.

### Juez (autoevaluación)

- Criterios del plan: presentación con pausa `authority_wait`, requerimiento con plazo, tareas y corrección enlazada a
  la versión emitida (n → n+1, emitida inmutable), subsanación solo con tareas hechas, licencia con condiciones,
  historial, solo lectura, auditoría de éxitos y rechazos, IA sin acceso: cubiertos por tests y pantallazos.
- Reglas: código en inglés, interfaz en español, datos ficticios, dominio puro, RLS forzada, sin DELETE.
- Veredicto: **aprobado**, con las salvedades de «Dudas».

## Verificación

Primera ronda (antes del merge): `pytest` **5942 passed** y Jest **4015 passed**.

Tras el merge de #145, la fecha de Madrid y `expected_answer`: `ruff check` y `ruff format --check backend` limpios; `pytest backend -n auto` con Postgres **5963 passed**; `npm run lint` 0 errores (2 avisos previos); `tsc --noEmit` limpio; Jest completo **4025 passed** (175 suites, incluida `today.test` de #145); `next build --webpack` correcto y 20 pantallazos regenerados.

## Dudas

1. ~~Fecha de «hoy» en UTC~~: resuelta con el PR #145 (ver «Decisiones»).
2. Las del plan: fase 4 obligatoria para escribir, `expected_resumption` obligatoria, licencia sin condiciones no
   admitida, elección del último emitido por defecto, otra pausa abierta bloquea presentar/subsanar.
3. ~~La espera del ayuntamiento no muestra la fecha prevista~~: resuelta con `expected_answer` («Respuesta prevista»).
4. Notion no estaba accesible en el entorno original del plan; falta actualizar la tarea.
