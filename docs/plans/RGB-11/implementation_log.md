# Registro de ejecución · RGB-11 Cartera del estudio (parte de front)

Estado a 2026-10-24: **front hecho contra datos de ejemplo; RGB-11 NO se cierra.** La tarea es full-stack y falta el backend (`GET /api/portfolio`): ver [backend-analysis.md](backend-analysis.md), [docs/huecos-backend.md](../../huecos-backend.md) y las decisiones pendientes. En Notion la tarea no pasa a «En revisión» ni «Hecho» con este PR; queda anotada como «front hecho, back pendiente».

## Qué se hizo

- Plan: [plan.md](plan.md). Contrato asumido y rondas de corrección: [contract.md](contract.md).
- `frontend/lib/portfolio.ts` (contrato, resumen, filtros, datos de ejemplo), `frontend/components/portfolio/{PortfolioSummary,PortfolioFilters,PortfolioTable,PortfolioView}.tsx` y `frontend/app/portfolio/page.tsx`; `Table` gana la prop opcional `rowClassName`.
- Proyectos de ejemplo `PRY-EJ-005`, `006` y `007` en `lib/projects.ts` y planes de ejemplo para 005 y 006 en `lib/timing.ts` (007 es oportunidad: «Sin plan hasta promover»), para que cada fila de la cartera abra una página real.

## Flujo (4 subagentes, 3 rondas)

1. **Ronda 1:** Escritor de tests (96 tests en rojo), Desarrollador (verde; un test mal escrito, que contaba también las `<option>` del filtro, se acotó a la tabla), Tester (build real).
   - F1: 3 de 7 filas llevaban a 404 (los proyectos de ejemplo solo llegaban a PRY-EJ-004).
   - F2: la tabla desbordaba la página a 1024 y 800 px.
   - Corregido: invariante cartera↔proyectos↔planes, región con scroll horizontal accesible («Tabla de la cartera») y `whitespace-nowrap` en los días. Un test de teclado se ajustó con justificación (la región es ahora una parada de Tab).
2. **Ronda 2:** segunda pasada del Tester: pasa (28 pantallazos, axe sin violaciones, contrastes ≥ 4,5:1).
3. **Juez, primera vez: rechazado (B1).** El semáforo de la cartera contradecía el de «Plan y tiempos» en 3 de 4 proyectos con plan (PRY-EJ-001, 004 y 006) y la fecha de reanudación de PRY-EJ-003 difería. La invariante no comprobaba el semáforo.
4. **Ronda 3:** nuevos tests (el semáforo de la cartera es siempre `consumptionTrafficLight` de la fase actual del plan; la fecha del hito de una pausa es la reanudación prevista) y datos corregidos: 001 ámbar, 004 verde, 006 ámbar, 003 con hito el 09/11/2026. «En riesgo» pasa de 2 a 3.

## Decisiones

- Activos = todas las filas de la cartera (incluidas las pausadas y las sin plan); el resumen no cambia con los filtros.
- Fila clicable con un único enlace extendido (`after:absolute after:inset-0`); fichas desactualizadas con el chip «Desactualizada», no solo con color.
- Cartera vacía, error con «Reintentar» y «sin resultados con los filtros» son estados distintos.

## Seguimientos

- Al conectar `GET /api/portfolio`: mapear snake_case → camelCase y `no_plan` → `no-plan`; añadir el estado `unknown` («Sin calcular», fuera de «En riesgo»); admitir hito con fecha nula; recibir `owner_id` y `owner_name`; usar `as_of` como fecha de referencia del resumen.
- `todayIso()` de `PortfolioView` usa la fecha UTC del navegador; puede desfasarse un día respecto a Europe/Madrid hasta tener `as_of`.
- Opcionales: columna «Proyecto» fija al hacer scroll horizontal; contorno de foco sobre toda la fila.
- Los hitos de ejemplo tienen fechas fijas: «Hitos en 7 días» irá bajando a 0 con el tiempo.
- El aviso `act(...)` de `next/link` sigue saliendo en los tests de `PortfolioTable`; solo se silenció en `PortfolioView`.

## Pantallazos

En [screenshots/](screenshots/) (datos ficticios, claro y oscuro): cartera completa, filtrada por semáforo y por responsable, sin resultados, error, vacía, foco de teclado, 1024 y 800 px (con scroll interno) y «Plan y tiempos» de PRY-EJ-001 y PRY-EJ-007.

## Slice A · Contenido de la cartera (2026-12-06)

Plan: [plan-slice-a.md](plan-slice-a.md). Rama `rgb-11/portfolio-content`. Sin migración.

### Qué se hizo

- **Proyectos descartados fuera:** la cartera lista las fases 0–7 salvo los proyectos con una decisión `do_not_pursue` registrada (`outcome = 'ok'`). La regla vive una sola vez en `lifecycle`: `discards_project` (dominio, `lifecycle/domain/promotion.py`) y su fragmento SQL `pursued_project(alias)` (`lifecycle/infrastructure/pursued.py`), construido con los enumerados del dominio. «Por promover» (`postgres_candidates.py`) y la cartera (`postgres_projects.py`) lo usan; un test de infraestructura comprueba que el fragmento excluye exactamente lo que dice el dominio y un test de arquitectura impide que `portfolio` o `to_promote` escriban `do_not_pursue`. La fase 7 aparece en la cartera; `find(code)` no filtra (la página de un descartado se sigue abriendo). Una recomendación de scoring «no perseguir» no excluye.
- **Bloqueo:** el front deriva `blocker` de la pausa abierta con las etiquetas existentes (`REASON_LABEL` de `lib/timing.ts`); un `blocker` explícito de la API ganaría (hoy siempre `null`).
- **Días sin actualizar:** último `audit_events` con `outcome = 'ok'` cuyo `entity_id` es el código (cualquier entidad), con `projects.updated_at` de respaldo. Una sola consulta (agregado `GROUP BY entity_id` unido por código, bajo RLS). Sin índice nuevo (volumen del MVP); seguimiento: `(study_id, entity_id, created_at) WHERE outcome = 'ok'` si crece. El front ya usaba el valor del servidor y resalta con «Desactualizada» a partir de más de 7 días (sin cambios).
- **En riesgo:** la API añade `traffic_light` (semáforo guardado de un proyecto arrancado, también en pausa; `null` en fase 0) y el front cuenta ámbar o rojo por ese campo, así que un pausado cuenta. Back antiguo sin el campo: se usa el semáforo del `status`.
- «Proyectos activos» sin cambios (`activation_gaps`).

### Tests

- Backend: `ruff check backend` y `ruff format --check backend` limpios; `pytest backend` contra Postgres 16 propio: 3839 en verde.
- Front: `npm test` 3029 en verde (138 suites), `typecheck` limpio, `lint` sin errores (3 avisos previos en tests ajenos), `build` correcto.
- Fixtures del front (`portfolio-rows.ts`, `portfolio-sample.ts`) ganan `trafficLight`; el test de claves exactas de `fetchPortfolio` añade `trafficLight` (campo nuevo del contrato, no se debilita nada).

### Pantallazos

Build real con la API local y la semilla de demostración, más datos ficticios solo en la base local: `PRY-2026-009` descartado (no aparece) y `PRY-2026-010` sin eventos de auditoría y `updated_at` de hace 12 días («12 días», «Desactualizada»). «En riesgo» = 5 (incluye los dos pausados, ámbar y rojo).

- [slice-a-portfolio-claro.png](screenshots/slice-a-portfolio-claro.png), [slice-a-portfolio-oscuro.png](screenshots/slice-a-portfolio-oscuro.png)
- [slice-a-paused-blockers-claro.png](screenshots/slice-a-paused-blockers-claro.png), [slice-a-paused-blockers-oscuro.png](screenshots/slice-a-paused-blockers-oscuro.png)

## Slice B · Próximo hito como dato del proyecto

Plan: [plan-slice-b.md](plan-slice-b.md). Rama `rgb-11/next-milestone`, rebasada sobre `main` tras la slice A (#104).

### Qué cambia

- **Migración `020_next_milestone_on.sql`:** `projects.next_milestone_on date` (nullable). Trae lo que ya estaba en las fichas de fase 1: un proyecto sin hito toma nombre y fecha de su ficha; uno con el mismo nombre toma la fecha. No toca `updated_at` ni las versiones congeladas. `active_requires_data` y `activation_gaps` sin cambios (siguen pidiendo solo el nombre).
- **Permiso `edit_next_milestone`** en `access.domain.policy`: socio, director o la persona con la función «Director de proyecto» en ese proyecto, en cualquier fase; la negativa dice quién puede. Un actor de IA nunca.
- **Caso de uso `NextMilestoneService`** (`lifecycle`): `read` (sin bloqueo; devuelve `can_edit`) y `change` (bloquea la fila; orden: proyecto 404 → permiso 403 → campos 422). Valor `NextMilestone` en el dominio: nombre recortado, obligatorio, máx. 200, almacenable; fecha `AAAA-MM-DD` real. **Fecha pasada admitida** (hito vencido; la cartera no la cuenta). Audita `set_next_milestone` con valores anterior y nuevo, y también los rechazos (`outcome=rejected`). Actualiza `updated_at`.
- **Rutas:** `GET /api/projects/{code}/next-milestone` → `{name, due_on, can_edit}` y `PUT` con `{name, due_on}`. Se eligió una lectura propia del recurso en vez de ampliar `GET /api/projects/{code}` (contexto `portfolio`, que tocaba la slice A, y sin funciones del proyecto en esa transacción).
- **Ficha:** «Próximo hito» y «Fecha del próximo hito» pasan a AUTO (desde las columnas del proyecto), siguen siendo obligatorios para el 100 % (también en «Por promover») y `PUT /sheet` los rechaza como campo desconocido. La v1 congelada conserva lo que guardó. En el front, el bloque «Tiempo» pierde «Editar» y enlaza a «Plan y tiempos».
- **Cartera:** `next_milestone.date = next_milestone_on`. El front ya contaba «Hitos en 7 días» como hoy ≤ fecha ≤ hoy+7 (tests existentes lo cubren). Además, al cambiar el hito se escribe un evento de auditoría, así que cuenta como actividad en «Días sin actualizar» (regla de la slice A).
- **Front:** `lib/next-milestone.ts` y `components/timing/NextMilestoneEditor.tsx` en «Plan y tiempos» de proyectos reales desde la fase 1: hito y fecha, «Editar próximo hito» → Nombre y Fecha → Guardar / Cancelar; errores por campo con `role="alert"` (mismos textos que la API), foco al primer error y de vuelta al botón; sin permiso, botón deshabilitado con el motivo visible (`aria-describedby`).
- **Semilla de demostración:** el hito se fija con el caso de uso real (fechas a 3, 6, 12, −2, 21 y 5 días) en vez de escribirlo en la ficha; `seed_tracking` ya no escribe el hito.

### Tests ajustados (con justificación)

El hito dejó de ser campo manual de la ficha, así que los fixtures que construían una ficha completa lo ponen ahora en el proyecto: listas de campos manuales sin los dos del hito, recuentos 13 → 11 faltantes y 7 → 9 rellenos sin contenido, `EDITABLE_FIELDS` sin ellos, y en el front «Tiempo» ya no tiene «Editar» (7 → 6 bloques editables). No se debilitó ninguna comprobación: se añadieron las nuevas (los campos son AUTO, se leen del proyecto, un valor manual guardado se ignora, `PUT /sheet` los rechaza).

### Tests

- Backend: `ruff check backend` y `ruff format --check backend` limpios; `pytest backend` contra Postgres 16 propio (contenedor desechable): 3958 en verde. Nuevos: dominio del hito y política, caso de uso con puertos `create_autospec`, adaptador, servicio extremo a extremo con RLS y migración 020 (aplicada sobre un esquema hasta la 019) contra Postgres real, contrato de rutas y rutas contra Postgres (incluida la fecha en la cartera), semilla.
- Front: `npm test` 3056 en verde (140 suites), `typecheck` limpio, `lint` sin errores (3 avisos previos en tests ajenos), `build` correcto.

### Pantallazos

Build real con la API local y la semilla de demostración (datos ficticios), 1440 px, claro y oscuro:

- Editor en reposo: [slice-b-editor-claro.png](screenshots/slice-b-editor-claro.png), [slice-b-editor-oscuro.png](screenshots/slice-b-editor-oscuro.png)
- Editando con error de campo: [slice-b-error-claro.png](screenshots/slice-b-error-claro.png), [slice-b-error-oscuro.png](screenshots/slice-b-error-oscuro.png)
- Guardado: [slice-b-guardado-claro.png](screenshots/slice-b-guardado-claro.png), [slice-b-guardado-oscuro.png](screenshots/slice-b-guardado-oscuro.png)
- Cartera con la fecha del hito («Hitos en 7 días» = 4; el vencido no cuenta): [slice-b-cartera-claro.png](screenshots/slice-b-cartera-claro.png), [slice-b-cartera-oscuro.png](screenshots/slice-b-cartera-oscuro.png)
- Ficha de fase 1 con el hito automático y el enlace a «Plan y tiempos»: [slice-b-ficha-claro.png](screenshots/slice-b-ficha-claro.png), [slice-b-ficha-oscuro.png](screenshots/slice-b-ficha-oscuro.png)

### Seguimientos

- La ficha muestra la fecha del hito en ISO (`2026-12-09`), igual que hoy la fecha de firma del contrato; formatearla es un cambio aparte de `sheetValueText`.
- El hito se puede editar en cualquier fase por API; la pantalla solo lo ofrece desde la fase 1 (una oportunidad no tiene pestaña de pausas ni plan).

## Slice B · rebase (2026-12-09)

La resolución anterior contra `main` revertía el arreglo de la slice A (#105). Se rehízo la rama desde `origin/main` (con #104, #105 y SEC-1) y se volvió a aplicar solo lo que necesita la slice B.

- Se conserva intacto lo de #105: `discards_project(current_phase, action, outcome)`, `DISCARDABLE_PHASE`, la condición de fase en `pursued_project`, sus tests de regresión (dominio, SQL y «Por promover») y la sección «arreglo» de `plan-slice-a.md`.
- La migración pasa de `019_next_milestone_on.sql` a **`020_next_milestone_on.sql`**, porque la 019 ya es `019_schema_migrations_rls.sql` (SEC-1, en producción). Actualizados el test de migración (esquema hasta la 019), el plan y este log.
- En `to_promote` solo cambia lo que el hito necesita: la consulta de fichas lee `next_milestone` y `next_milestone_on`, más su test.
- Tests: `ruff check` y `ruff format --check` limpios; front 3056 en verde (140 suites), `typecheck`, `lint` (0 errores, 3 avisos previos) y `build` correctos. Backend: `pytest backend` 3972 en verde (Postgres 16 local).

## Slice C · implementación (2026-12-09)

Desarrollador. Los tests del Escritor de tests (37dc0b8) eran la especificación; se implementó hasta ponerlos en verde, siguiendo `plan-slice-c.md`.

### Qué se hizo

- **Dominio `timing`:** nuevo `timing/domain/traffic_light.py` (Python puro): `TrafficLight` (movido desde `lifecycle`), `consumption_traffic_light`, `clock_day` (UTC), `PhaseClock`, `PhaseConsumption` y `phase_consumption` (datos incoherentes o fase 0 → `None`, sin tumbar la cartera). Reutiliza `summarize_time`; el semáforo se decide con `Fraction(active_days, 7)`.
- **SQL de `timing`:** `timing/infrastructure/phase_clock.py` con `phase_clock_joins(alias)`, `PHASE_CLOCK_COLUMNS` y `phase_clock_from_row`. Plan (`project_plans`, único por proyecto), última promoción `promote`/`ok` a la fase actual (`LEFT JOIN LATERAL` con `max`) y pausas de la fase actual (`array_agg` paralelos). Construido con `Action.PROMOTE.value` y `PromotionOutcome.OK.value`. Una sola consulta bajo RLS.
- **`portfolio`:** `ProjectRecord` pierde `traffic_light` y gana `clock`; `status_of(record, light)` e `is_active(record, light)`; `traffic_light_of` desaparece; `PortfolioPhaseWeeks(active, planned)` y `PortfolioEntry.phase_weeks`. La API serializa `active` como número JSON con un decimal y `phase_weeks`/`traffic_light` son `null` a la vez.
- **`lifecycle`:** `activation_data_gaps` y `activation_gaps(..., traffic_light)` con el semáforo calculado; `Project` sin `traffic_light`; `postgres_lifecycle` ya no lo lee; `Promotion.recorded_at` (por defecto `None` → `now()` en BD) y `PromotionService(clock=...)`.
- **Ficha y «Por promover»:** `SheetProject.clock`; `build_sheet(..., as_of)` calcula el AUTO `traffic_light`; `GetProjectSheet`, `UpdateProjectSheet` y `PromoteProjectSheet` reciben `clock=`; `postgres_project_sheets` usa el fragmento de `timing`; `postgres_candidates` ya no lee `p.traffic_light`.
- **Migración `021_calculated_traffic_light.sql`:** el CHECK `active_requires_data` deja de exigir `traffic_light`; `COMMENT ON COLUMN`; la columna no se borra.
- **Semilla:** `ProjectSpec.days_in_phase` (7, 35, 36, 60, 80, 60); las promociones se sellan con `now - días` (entrada a cada fase anterior 7 días antes que la siguiente); `_track` ya no escribe el semáforo. Resultado: verde 2, ámbar 1, rojo 1, pausados 2 (ámbar y rojo), «En riesgo» = 4.
- **Front:** `phaseWeeksProgress(row)` toma el color de `row.trafficLight` (`null` sin semanas o sin semáforo) y `lib/portfolio.ts` ya no importa `consumptionTrafficLight`; `PhaseWeeksCell` apaga la barra en pausa o sin semáforo; `lib/timing.ts` conserva la función solo para los ejemplos `PRY-EJ-*` (comentado).

### Tests corregidos

- `frontend/__tests__/app/portfolio.test.tsx` («painted with that light»): `screen.getByText("En plazo")` encontraba dos elementos (el chip y el `<option>` del filtro de estado). Se acota a la tabla con `within(screen.getByRole("table"))`; la aserción no se debilita (sigue exigiendo la etiqueta en la tabla).
- Ningún test del backend se modificó.

### Verificación

- Backend: `ruff check` y `ruff format --check` limpios; `pytest backend` **4168 en verde** (Postgres 16 local, 3181 sin integración + 987 de integración).
- Front: `npm test` **3098 en verde** (140 suites), `typecheck` limpio, `lint` 0 errores (3 avisos previos en tests ajenos), `build` correcto.
- Pendiente para el Tester: pantallazos claro y oscuro con el build real y la semilla (`docs/plans/RGB-11/screenshots/slice-c-*`).

## Slice C · pruebas del Tester (2026-12-09)

Build real: Postgres 16 local con una base nueva (migraciones 001-021 y semilla de demostración), API FastAPI (`AUTH_MODE=dev`) y `next build` + `next start` (producción). Datos ficticios solo en la base local. Playwright (Chromium) a 1440 px, claro y oscuro.

### Criterios de aceptación

- Regla en `timing/domain/traffic_light.py` y casos compartidos: **pasa** (`pytest backend/tests/timing` 176 en verde; `timing.test.ts` 102 en verde).
- `GET /api/portfolio`: **pasa**. `phase_weeks {active (1 decimal), planned}` y `traffic_light` con plan; `null` en fase 0 y sin plan; invariante «`phase_weeks` es null si y solo si `traffic_light` es null» comprobada en las 21 filas.
- En pausa: **pasa**. PRY-2026-004 (ámbar, 4,3/5) y PRY-2026-006 (rojo, 2,9/2) con `status = "paused"`, semanas congeladas, «Reloj parado»; «En riesgo» = 4 con la semilla (ámbar 005, rojo 007 y los dos pausados).
- Fase ≥ 1 sin plan: **pasa**. PRY-X-001 (fase 2 sin plan) y PRY-X-008 (plan sin promoción): `status = "unknown"`, ambos campos `null`, `active = false`, «Sin calcular».
- Una consulta y RLS: **pasa** por comportamiento. `PRY-OTHER-1` (otro estudio, fase 4, con plan y promociones) no sale en la cartera y `GET /api/projects/PRY-OTHER-1` da 404.
- Promover un activo sin `traffic_light` guardado: **pasa**. PRY-X-005 (activo, `traffic_light` NULL) promovido 1→2 con `POST /promote` (entregable aprobado): `frozen_version: 1`, sigue activo y verde.
- 021: **pasa** (aplicada; activos con `traffic_light` NULL aceptados; la columna sigue).
- Ficha de fase 1: **pasa**. «Semáforo · En plazo · automático» (`source: auto`).
- v1 congelada: **pasa**. PRY-2026-004/005/006 (fase ≥ 2) muestran el semáforo de la foto del día de la promoción (verde, verde, ámbar), no el calculado hoy (ámbar, ámbar, rojo).
- Semilla: **pasa**. Verde 2, ámbar 2 y rojo 2 en la API (cuentan los pausados; sin pausar: verde 2, ámbar 1, rojo 1), «En riesgo» = 4.
- Front sin cálculo propio: **pasa** (el color viene de `traffic_light`; las barras de las filas pausadas van en gris).

### Intentos de romperlo (datos ficticios en la base local)

| Caso | Resultado |
| --- | --- |
| Fase 2 sin plan (X-001) | «Sin calcular», no activo |
| Plan sin ninguna promoción a la fase (X-008) | «Sin calcular» |
| Promoción fechada en el futuro (X-002) | «Sin calcular» |
| Dos pausas cerradas solapadas en la fase actual (X-003) | «Sin calcular» (ver F2) |
| Pausa de la fase anterior (X-003) y pausa anterior a la entrada (X-004) | no restan; 5 días = 0,7 sem. |
| Entrada hoy (X-005) | 0 / 3 sem., verde |
| Plan 3 sem. (21 d): 16 d, 17 d, 21 d, 22 d | verde, ámbar, ámbar (3 / 3), rojo |
| Fase 0 con plan (X-009) | «Sin plan hasta promover», `null` |
| Otro estudio | invisible (RLS) |

### Hallazgos

- **F1 (baja, UX) · resuelto en 9a5d999, verificado.** Los pantallazos de la cartera se regeneraron y muestran «4,3 / 5 sem.», «11,4 / 10 sem.». Original: las semanas se muestran con punto decimal («4.3 / 5 sem.»); la interfaz es en español y el plan habla de «1,6 / 2». Reproducir: cartera con la semilla, fila PRY-2026-004.
- **F2 (baja, robustez).** Datos incoherentes (pausas solapadas, promoción futura) se degradan a «Sin calcular» sin aviso ni registro. Es el comportamiento del plan; sin tests de la API, un dato corrupto no deja rastro operativo. Reproducir: X-003 y X-002 de la tabla.
- **F3 (info, UX).** Una fila en pausa muestra el chip gris «En pausa» y la barra gris; el color calculado que cuenta en «En riesgo» no se ve en la cartera, así que 4 «en riesgo» no se pueden reconstruir mirando la tabla (solo 2 filas son ámbar/rojo visibles). El filtro «Semáforo» y el contador deberían explicarlo o mostrar el color en el chip.
- **F4 (info).** La ficha de un proyecto insertado por SQL sin oportunidad devuelve 404 (`project_not_found`); no es un fallo de la slice (la ficha exige la oportunidad de origen).

Sin hallazgos bloqueantes.

### Accesibilidad

axe-core (`wcag2a`, `wcag2aa`, `wcag21aa`, `best-practice`) sobre `/portfolio`, claro y oscuro, con la semilla y con 21 filas (todos los estados): **0 violaciones, 0 «incompletos»** (incluye contraste de chips y barras). Probado con el `axe.min.js` de `jest-axe`.

### Pantallazos (1440 px, datos ficticios)

- Cartera con semilla: [claro](screenshots/slice-c-portfolio-claro.png), [oscuro](screenshots/slice-c-portfolio-oscuro.png)
- «Sin calcular» y casos límite (base local con datos ficticios añadidos): [claro](screenshots/slice-c-sin-calcular-claro.png), [oscuro](screenshots/slice-c-sin-calcular-oscuro.png)
- Ficha de fase 1 (Semáforo AUTO): [claro](screenshots/slice-c-ficha-claro.png), [oscuro](screenshots/slice-c-ficha-oscuro.png)
- Corrección del Tester (F1): las semanas activas de la cartera se escriben con coma decimal («4,3 / 5 sem.», enteros sin decimales) con `formatWeeks` de `lib/timing.ts`, también en el `aria-label` de la barra; test rojo primero en `PortfolioTable.test.tsx` y `timing.test.ts`.

## Slice C · Juez (2026-12-09): APROBADO

Sobre `04eac52`. `ruff` limpio; `pytest` de timing, portfolio, lifecycle, opportunity, to_promote, shared, api y arquitectura: 2499 passed (con Postgres); front 3105 passed, `typecheck` limpio, `lint` sin errores. Ningún test debilitado: cada aserción quitada tiene su equivalente con el semáforo calculado. Arquitectura: dominio de `timing` puro, fragmento SQL dueño de `timing` y construido con los enumerados, una sola consulta bajo RLS, ningún SQL de los cuatro contextos lee `traffic_light`. La 021 solo relaja un CHECK. Los 6 pantallazos existen, son ficticios y corresponden al cambio (coma decimal incluida).

Seguimientos (no bloquean):
- F2: registrar un aviso cuando datos incoherentes dejan un proyecto «Sin calcular» (en el borde de aplicación/infraestructura, sin ensuciar el dominio).
- F3 (decisión de diseño del dueño): en una fila en pausa, el chip y la barra son grises, así que su ámbar/rojo no se ve aunque cuenta en «En riesgo».
- `to_promote/application/missing.py` usa `datetime.now(timezone.utc)` sin reloj inyectable (sin efecto hoy).
- `promotions.created_at` sale ahora del reloj del servidor y `audit_events.created_at` de `now()` de la base (milisegundos de diferencia).
- Índice de `promotions`, paso a Europe/Madrid y borrar `projects.traffic_light` (ya listados en el plan).

## Despliegue de C (2026-12-09)

PR #109 mergeada con checks en verde. Datos de producción comprobados antes (4 proyectos en fases 1–3, todos con plan y entrada en su fase: ninguno queda «Sin calcular»). `rgb-migrar` reconstruido desde `main` aplicó `021_calculated_traffic_light.sql`; API `rgb-api-00015-z6h` (health 200, 401 sin token). Vuelta atrás de la API: `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00014-rmp=100` (la 021 no hace falta deshacerla). Verificado en `/portfolio` de producción: PRY-2026-001 «4 / 3 sem.» «Plan superado»; el resto «En plazo» con coma decimal («0,9 / 3 sem.»); «Proyectos activos» 2 y «En riesgo» 1.

## Arreglos de la revisión (B2, B3, B4) · implementación

Rama `rgb-11/review-fixes`. Se implementó el código de producción hasta poner en verde las pruebas de `4cbb3d1`; ninguna prueba se debilitó ni se corrigió.

- **B2 (hito vencido).** `lib/next-milestone.ts`: `milestoneDaysOverdue`, `milestoneOverdueText` («Vencido hace N día(s)») y `todayIsoDate` (fecha local). `PortfolioTable` acepta `asOf?` y muestra el texto bajo la fecha en `text-xs font-medium text-bad` (sin `asOf` no muestra nada). `PortfolioView` pasa `today ?? portfolio.asOf`. `NextMilestoneEditor` acepta `today?` (por defecto `todayIsoDate()`) y muestra el texto junto a la fecha en reposo.
- **B3 (nombre accesible).** Un `{" "}` entre los dos `span` del enlace de la fila: el nombre es «CODE Nombre», sin cambio visual.
- **B4 (filtro por id).** `lib/portfolio.ts`: `PortfolioRow.ownerId` (de `owner_id`), `OwnerOption`, `NO_OWNER_FILTER`, `ownerOptions` (únicos por id, orden por etiqueta, sufijo « (n)» solo si hay colisión, «Sin responsable» al final solo si hace falta); `filterPortfolio` compara por `ownerId`. `PortfolioFilters` recibe `OwnerOption[]` y usa el id como valor. Las filas de ejemplo `PRY-EJ-*` ya traían `ownerId` desde los helpers de prueba.

Archivos: `lib/next-milestone.ts`, `lib/portfolio.ts`, `components/portfolio/{PortfolioTable,PortfolioFilters,PortfolioView}.tsx`, `components/timing/NextMilestoneEditor.tsx`.

Resultados: `lint` 0 errores (2 avisos previos en `auth.test.ts`); `typecheck` limpio; `test` 148 suites, 3325 pruebas, todas en verde; `build` correcto.

## Arreglos de la revisión · pruebas del Tester

Probado con el build real (`next build` + `next start` en 3100, API local `AUTH_MODE=dev` en 8100, Postgres desechable con la demo ficticia sembrada), Chromium a 1440 px, claro y oscuro (`<html data-theme>`). «Hoy» del servidor: 2026-12-10. Datos ficticios, solo en la base local. Para los casos he puesto en la base local el próximo hito de PRY-2026-003 (2026-12-09), -004 (hoy), -005 (2026-11-30), el de -006 ya vencía (2026-12-08), y he dejado -002 sin responsable.

### Criterios

| Criterio | Resultado | Evidencia |
| --- | --- | --- |
| B2 cartera | Pasa | «Vencido hace 1 día» (-003), «Vencido hace 10 días» (-005), «Vencido hace 2 días» (-006); el de hoy (-004) y los futuros (-007, -008) no muestran nada. Texto rojo bajo la fecha, claro y oscuro. |
| B2 Plan y tiempos | Pasa | PRY-2026-005 muestra «Vencido hace 10 días» junto a la fecha; PRY-2026-004 (hoy) y -007 (futuro) no. |
| «Hitos en 7 días» | Pasa | Sigue en 2 (el de hoy y el del 15/12); los vencidos (-003, -005, -006) no cuentan. |
| B3 | Pasa | `getByRole('link', { name: 'PRY-2026-001 Vivienda unifamiliar Los Almendros (demo)', exact: true })` encuentra 1 enlace; los 8 enlaces tienen el espacio entre código y nombre; el aspecto no cambia. |
| B4 | Pasa | Con dos ids distintos de nombre «Carla Prueba» (respuesta de `/api/portfolio` modificada en el navegador con `page.route`, ver hallazgo 2) salen dos opciones, «Carla Prueba» y «Carla Prueba (2)», que filtran por separado (4 y 2 filas); «Sin responsable» (centinela `__no-owner__`) filtra solo PRY-2026-002; «Todos» restaura las 8 filas. |
| `lint`, `typecheck`, `test`, `build` | Pasa | lint 0 errores (2 avisos previos en `__tests__/lib/auth.test.ts`, archivo no tocado), typecheck limpio, jest 148 suites / 3325 tests en verde, build correcto. |
| axe-core (ejecutado en el navegador) | Pasa | 0 violaciones en `/portfolio` y en `/projects/PRY-2026-005/plan-and-timing`, claro y oscuro. |
| Consola | Pasa | Sin errores ni `pageerror` en cartera, Plan y tiempos, `/projects` ni PRY-EJ-001/002. |
| Teclado y foco | Pasa | El enlace de fila recibe foco con contorno sólido de 2 px; el filtro «Responsable» responde a `End` (selecciona «Sin responsable» y filtra). |
| Ejemplos PRY-EJ | Pasa | `/projects` y `/projects/PRY-EJ-001|002/plan-and-timing` cargan sin errores; el ejemplo con plan sigue mostrando sus tiempos. |

### Intentos de romperlo

- Hito de hoy (0 días) y de mañana: sin texto de vencido. Singular/plural: 1 día y 2/10 días correctos.
- Fecha del navegador en otra zona (`Pacific/Auckland`, ya 2026-12-11): la cartera sigue diciendo «Vencido hace 10 días» (usa `asOf`) y Plan y tiempos «hace 11 días» (usa el reloj local). Ver hallazgo 1.
- Fila con pausa vencida y hito vencido a la vez (PRY-2026-006): se muestran las dos («Vencida hace 8 días» en el semáforo y «Vencido hace 2 días» en el hito), sin pisarse.
- Responsable nulo: etiqueta «Sin responsable» en la fila y opción propia en el filtro, sin colisión con ningún id.

### Hallazgos

1. **Baja · Plan y tiempos usa el reloj del navegador.** Con el navegador en una zona adelantada, el editor puede diferir en un día de la cartera (que usa `asOf` de la API). Es la decisión del plan (no hay `asOf` en la lectura del hito); no bloquea. Reproducción: contexto Chromium con `timezoneId: "Pacific/Auckland"`, comparar PRY-2026-005.
2. **Informativa · el filtro por id no se puede ejercitar con la API actual.** `/api/portfolio` devuelve siempre `owner_name: null`, así que la etiqueta visible es el propio `owner_id` y dos personas homónimas no existen todavía en datos reales. Los homónimos se probaron simulando `owner_name` en el navegador. El arreglo queda listo para cuando la API devuelva nombres.

No he podido verificar nada contra producción (no se ha tocado, por indicación). No hay fallos que bloqueen.

### Pantallazos (datos ficticios)

- Cartera con hitos vencidos: [claro](screenshots/review-fixes-portfolio-overdue-claro.png) · [oscuro](screenshots/review-fixes-portfolio-overdue-oscuro.png)
- Filtro «Responsable» con homónimos (filtrando «Carla Prueba (2)»): [claro](screenshots/review-fixes-owner-filter-claro.png) · [oscuro](screenshots/review-fixes-owner-filter-oscuro.png)
- Editor de «Plan y tiempos» con hito vencido: [claro](screenshots/review-fixes-editor-overdue-claro.png) · [oscuro](screenshots/review-fixes-editor-overdue-oscuro.png)

## Arreglos de la revisión · Juez

**Veredicto: APROBADO** (con dos arreglos menores del Juez, commit «RGB-11: judge fixes on the review fixes»).

### Criterios

| Criterio | Veredicto | Evidencia |
| --- | --- | --- |
| B2 · hito vencido en cartera y en «Plan y tiempos» | Cumple | `lib/next-milestone.test.ts` (días, hoy, sin fecha, singular/plural), `PortfolioTable.test.tsx`, `PortfolioView.test.tsx` (usa `asOf` de la API, no el reloj), `NextMilestoneEditor.test.tsx` (hoy/futuro sin texto, tras guardar aparece/desaparece); pantallazos `review-fixes-portfolio-overdue-*` y `review-fixes-editor-overdue-*`; «Hitos en 7 días» sin cambios (Tester). |
| B3 · nombre accesible «CODE Nombre» | Cumple | `PortfolioTable.test.tsx` con `getByRole('link', { name: … })`; Tester en el build real (8 enlaces con espacio). Sin cambio visual en los pantallazos. |
| B4 · homónimos con ids distintos | Cumple | `portfolio.test.ts` (`ownerOptions`, `filterPortfolio`), `PortfolioFilters.test.tsx`, `PortfolioView.test.tsx` (dos opciones, filtran por separado, «Sin responsable» con centinela); pantallazos `review-fixes-owner-filter-*`. |
| `lint`, `typecheck`, `test`, `build` | Cumple | Ver resultados abajo (ejecutados por el Juez tras sus arreglos). |
| Reglas de CLAUDE.md | Cumple | Código, tests y comentarios en inglés; UI en español; solo tokens (`text-bad`, `text-muted`…); jest-axe en todo lo tocado; datos ficticios («Carla Prueba», «Daniel Simulado», «(demo)»). |
| Pantallazos claro/oscuro | Cumple | Los 6 `review-fixes-*.png` existen, corresponden al cambio y solo llevan datos ficticios. |

### Tests primero

`4cbb3d1` (tests) precede a `fdd5803` (producción) y `fdd5803` no toca ningún test. Las pruebas existentes editadas en `4cbb3d1` (`PortfolioFilters.test.tsx`, el valor «id-Ana Test» en `PortfolioView.test.tsx`, los helpers con `ownerId`) solo adaptan el valor del `<option>` de nombre a id, que es justo el cambio pedido en B4: no se debilita ninguna aserción.

### Puntos del orquestador

- **(a) JSDoc descolocado** en `NextMilestoneEditor.tsx` («Saves the milestone…» encima de `today`): no bloqueante; corregido por el Juez.
- **(b) Fecha del navegador en el render del servidor.** El editor es un componente cliente que el servidor (UTC) pre-renderiza; con `todayIsoDate()` en el render, entre medianoche local y medianoche UTC el texto del servidor y el del navegador difieren (aviso de hidratación y re-render en cliente). No rompe datos, pero es un error de consola evitable: corregido por el Juez con `useSyncExternalStore` (instantánea de servidor `null` → el servidor no pinta «Vencido»; el cliente lo pinta tras hidratar con su fecha local). Test nuevo en rojo primero: `NextMilestoneEditor · server render` (`renderToString` sin `today` no contiene «Vencido hace»; con `today` sí).
- **(c) «Plan y tiempos» usa la fecha del navegador y la cartera `asOf`.** Es la decisión documentada del plan (la lectura del hito no trae `asOf`); en zonas adelantadas puede haber un día de diferencia. No bloquea. Seguimiento.

### Seguimientos (no bloquean)

1. Que la lectura del próximo hito (o la de «Plan y tiempos») devuelva `as_of` de la API y el editor lo use como `today`, para que cartera y editor cuenten igual en cualquier zona horaria.
2. `/api/portfolio` devuelve `owner_name: null`: la etiqueta del filtro es el `owner_id`. Cuando la API dé nombres, el filtro por id ya está listo (hallazgo 2 del Tester).

### Resultados (Juez, con sus arreglos)

`lint` 0 errores (2 avisos previos en `__tests__/lib/auth.test.ts`, no tocado); `typecheck` limpio; `test` 148 suites, 3327 pruebas en verde (las 3325 del Tester + 2 del Juez); `build` correcto.

## Puesta al día del PR #88 (2026-12-18)

Se fusionó `origin/main` (`04547fd`) en la rama `rgb-11/pr-88` **sin rebase** y se resolvieron los 14 conflictos. Lo que `main` ya resolvía (cartera con `unknown`, descartados con la regla de fase 0, semáforo calculado por `phase_clock`, hito con fecha, una sola consulta y siembra con planes/promociones) se quedó como está en `main`.

### Corrección de la revisión (2026-12-18)

- **Cartera igual que `main`:** se revirtió el cambio de fase 7. `postgres_projects.py` y `test_postgres_projects.py` quedan exactamente como en `origin/main`: los proyectos en fase 7 (Cierre) siguen en la cartera y el test de infraestructura vuelve a exigirlo (en rojo con el filtro, en verde tras revertir).
- **Cartera del front igual que `main`:** se revirtió `daysSinceUpdate: number | null` → «Sin fecha» en `lib/portfolio.ts`, `PortfolioTable.tsx`, sus tests y `portfolio-sample.ts`; quedan exactamente como en `origin/main` (`days_since_update: number` y «Desactualizada» solo con más de 7 días).
- **OpenAPI:** nueva función pura `openapi_enabled(settings, *, cloud_run=None)` en `backend/app/shared/config.py`, mismo patrón que `assert_dev_mode_is_safe` y reutilizando `PRODUCTION_ENVIRONMENTS`, `SAFE_DEV_CLOUD_ENVIRONMENTS` y `K_SERVICE`. Devuelve `False` si `RGB_ENV` o `ENVIRONMENT` están en `PRODUCTION_ENVIRONMENTS`; fuera de Cloud Run (sin `K_SERVICE`) está activo; en Cloud Run solo con `RGB_ENV=staging` o `local`. Así el servicio de producción de Cloud Run (sin `ENVIRONMENT`) ya no expone `/docs`, `/redoc` ni `/openapi.json`. `create_app` usa la función y `/api/health` sigue respondiendo 200. Tests unitarios en `backend/tests/shared/test_config.py` y de rutas en `backend/tests/api/test_openapi_environment.py` (incluido Cloud Run sin variables → 404 con `K_SERVICE` simulado y staging → 200).
- **E2E real:** `frontend/e2e/portfolio.spec.ts` carga `/portfolio` contra la API local y PostgreSQL con la semilla de demo, comprobando la fila de fase 1 y la oportunidad con «Sin plan hasta promover». El job `e2e` de CI es independiente (`front` ya no tiene `needs: e2e`); `test:staging` y `test:e2e` separan sus specs y el `playwright.config.ts` cubre ambos entornos.
- **Limpieza:** fuera `frontend/vercel.json`, `docs/loop-equipo.md`, `docs/plans/RGB-69/plan.md` y la captura obsoleta del PR; `AGENTS.md` queda en una línea que remite a `CLAUDE.md`. Se descartó el rango duplicado de `opentelemetry-api` que añadía el PR y se conserva el pin de `main` (`opentelemetry-api<1.46`). `docs/estado.md` parte de `main` con una única línea sobre este PR. `docs/despliegue.md` conserva la sección de despliegue del 2026-12-17 de `main` (la fusión la había perdido y se restauró). `package-lock.json` se regeneró con `npm install --package-lock-only` y coincide con `main` (la dependencia de Playwright ya estaba).
- **Bloqueantes de la revisión:** la siembra de demo de `main` ya crea planes, promociones y fechas ficticias y el test de semáforo calculado pasa sin tocarla; `list_projects` sigue siendo una sola consulta y `test_request_round_trips_postgres.py` pasa sin cambios.
- **Caso de 0 semanas planificadas:** back y front ya devuelven `green` (sin plan no hay desvío) y ambos leen los mismos casos compartidos en `backend/tests/timing/domain/traffic_light_cases.json`, que incluyen plan 0 con 0 y 3 activas y plan negativo; la paridad pasa en los dos lados sin cambios.

### Verificación

- `ruff check backend` y `ruff format --check backend`: limpios.
- `pytest backend/tests/api backend/tests/shared backend/tests/portfolio -q` contra PostgreSQL local: **1548 passed** (15:39).
- Front: `npx jest __tests__/lib/portfolio.test.ts __tests__/components/portfolio` **6 suites, 238 tests passed**; `npx tsc --noEmit` limpio.
- E2E local (`npm run test:e2e` con la API en `AUTH_MODE=dev` y el front de `next build` + `next start`, base Postgres `rgb_e2e_pr88` con migraciones y semilla de demo): **1 passed** (`e2e/portfolio.spec.ts`).
- Commits locales `5100021` (fusión con `main`) y `83971e8` (fase 7 fuera, revertido), más los de esta corrección y documentación. Sin push ni PR abierto.
