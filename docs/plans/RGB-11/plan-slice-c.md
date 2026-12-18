# RGB-11 · Slice C · Semáforo calculado (migración 021)

Rama `rgb-11/calculated-traffic-light`, desde `main` tras mergear y desplegar la slice B (#106, migración 020). Aplica las decisiones del dueño del 2026-12-06 (hilo de RGB-11 en Notion): el semáforo se **calcula** en el servidor, nunca se fija a mano.

## 0. Punto de partida (verificado en el código)

- La regla solo existe en el front: `consumptionTrafficLight(active, plan)` de `frontend/lib/timing.ts`. La cartera la vuelve a calcular en `phaseWeeksProgress` (`frontend/lib/portfolio.ts`) a partir de `phase_weeks`, que la API manda siempre a `null` (`backend/app/api/opportunity_routes.py`, `get_portfolio`).
- Hoy el semáforo es la columna `projects.traffic_light`. Solo la escribe la semilla (`_track` en `backend/app/shared/seed_demo.py`). La leen:
  - `lifecycle/infrastructure/postgres_lifecycle.py` (`get_project` → `Project.traffic_light`);
  - `portfolio/infrastructure/postgres_projects.py` (`ProjectRecord.traffic_light`, `status_of`, `traffic_light_of`, `is_active`);
  - `opportunity/infrastructure/postgres_project_sheets.py` (`SheetProject.traffic_light`, campo AUTO de la ficha);
  - `to_promote/infrastructure/postgres_candidates.py` (el mismo `SheetProject`, solo para completitud).
- El reloj de RGB-20 ya existe y nadie lo llama: `summarize_time`, `PhaseSpan`, `PauseSpan`, `to_weeks` en `backend/app/timing/domain/time_tracking.py`.
- Datos:
  - **Entrada en la fase actual:** fila de `promotions` con `action='promote'`, `outcome='ok'`, `to_phase = current_phase`; su `created_at` (`DEFAULT now()`). A la fase 1 se entra por `POST /api/projects/{code}/start` (`StartProject` escribe `project_plans` y llama a `PromotionService.promote`, que deja `promote 0→1`).
  - **Plan:** `project_plans.weeks` (7 enteros), una fila por proyecto, insertada al confirmar el plan en `/start`. Un proyecto en fase ≥ 1 sin fila no tiene plan (puede pasar si llegó por `POST /promote` genérico).
  - **Pausas:** tabla `pauses` (`phase` = fase en que se abrió, `started_on`/`resumed_on`, días UTC). Una sola pausa abierta por proyecto y no se puede promover en pausa: las pausas de la fase actual son las de `phase = current_phase`.
- `projects.active` solo lo escribe la semilla; la cartera calcula «activo» con `is_active` → `activation_gaps`. El CHECK `active_requires_data` (018) aún exige `traffic_light IS NOT NULL`.

## 1. La regla, en el dominio `timing`

Nuevo `backend/app/timing/domain/traffic_light.py` (Python puro):

- `TrafficLight(str, Enum)` (`GREEN`, `AMBER`, `RED`), movido desde `lifecycle/domain/project.py`.
- `consumption_traffic_light(active_weeks, plan_weeks: int) -> TrafficLight`, igual que el front: `plan <= 0` → verde; `active > plan` → rojo; `active * 5 >= plan * 4` → ámbar; si no, verde.
- `clock_day(moment: datetime) -> date`: único punto que convierte un instante en el día del reloj. **UTC** (ver §3).
- `PhaseClock` (dataclass congelada): `phase`, `entered_at: datetime`, `plan_weeks: tuple[int, ...]` (las 7), `pauses: tuple[PauseSpan, ...]` (las de la fase actual).
- `PhaseConsumption`: `phase`, `active_days`, `plan_weeks: int`; propiedades `active_weeks -> Decimal` (`to_weeks`, lo que se muestra) y `traffic_light` (`consumption_traffic_light(Fraction(active_days, 7), plan_weeks)`).
- `phase_consumption(clock: PhaseClock | None, as_of: date) -> PhaseConsumption | None`: `None` sin reloj o en fase < 1; si no, `summarize_time([PhaseSpan(phase, clock_day(entered_at))], pauses, plan_weeks=..., as_of=as_of)` y toma `phases[phase - 1]`. Datos incoherentes (`InvalidSpan`, `ValueError` del plan, entrada posterior a `as_of`) → `None` («Sin calcular»), para que un proyecto mal no tumbe la cartera.
- **En pausa:** los días en pausa no cuentan como activos; el semáforo se sigue calculando con las semanas congeladas.

## 2. Con qué valor se compara: días exactos

Decisión: **días exactos** (`Fraction(active_days, 7)` frente a `plan_weeks`), el mismo criterio de «valor real» que ya fijan los tests del front (79,6 % sigue verde; 100,2 % es rojo).

- Rojo: con días enteros, exacto y redondeado a 1 decimal nunca difieren.
- Ámbar: solo difieren un día cuando el plan es 2, 7, 12… semanas (p. ej. plan 2, 11 días: se muestra «1,6 / 2» y 80 %, pero 78,6 % → verde). El front deja de recalcular el semáforo de proyectos reales, así que no hay dos semáforos contradictorios. Un test documenta el caso en el back y otro en la celda del front.

**Casos compartidos:** `backend/tests/timing/domain/traffic_light_cases.json` (`[{name, active, plan, expected}]`) con los casos de `frontend/__tests__/lib/timing.test.ts` más 79/80/99/100/101 sobre 100, 501/500 y 199/250. Lo leen `backend/tests/timing/domain/test_traffic_light_front_parity.py` (patrón de `test_scoring_front_parity.py`) y un `describe` nuevo en `frontend/__tests__/lib/timing.test.ts` (patrón de `scoring.test.ts`).

## 3. «Hoy» y zona horaria: UTC

`as_of` de la cartera (`PortfolioQueries.portfolio`, test `test_as_of_is_today_in_utc`) y las fechas de las pausas (`PauseService._today`, `007_pauses.sql`) son días **UTC**. La entrada en fase debe usar la misma zona: si no, una promoción a las 23:30 UTC empezaría «mañana» respecto a `as_of`. Esta slice usa UTC en todo, con `clock_day` como único punto de cambio. Pasar a Europe/Madrid (as_of, días sin actualizar, pausas, días vencidos, entrada en fase) es un seguimiento aparte.

## 4. Quién lee qué, sin N+1

- **`timing` es dueño del cálculo y de su fragmento SQL:** nuevo `backend/app/timing/infrastructure/phase_clock.py` (patrón de `lifecycle/infrastructure/pursued.py`):
  - `phase_clock_joins(alias) -> str`: `LEFT JOIN project_plans`, `LEFT JOIN LATERAL` con `max(created_at)` de la promoción correcta a la fase actual (con `Action.PROMOTE.value` y `PromotionOutcome.OK.value`, nunca literales) y `LEFT JOIN LATERAL` con los `array_agg` de las pausas de la fase actual.
  - `PHASE_CLOCK_COLUMNS` y `phase_clock_from_row(...) -> PhaseClock | None` (`None` sin entrada o sin plan).
  - Cada lectura sigue siendo **una sola consulta** para todos los proyectos, bajo RLS. Sin índice nuevo (volumen del MVP); seguimiento: `promotions (project_id, to_phase) WHERE action='promote' AND outcome='ok'`.
- **`portfolio`:** `postgres_projects.py` añade el fragmento; `ProjectRecord` pierde `traffic_light` y gana `clock: PhaseClock | None`; `status_of(record, light)` (`no_plan` en fase 0, luego `paused`, luego el color, si no `unknown`); `traffic_light_of` desaparece; `is_active(record, light)` sigue delegando en `activation_gaps`. `PortfolioQueries.portfolio`: `today = clock_day(now)`, `consumption = phase_consumption(record.clock, today)`; `PortfolioEntry` gana `phase_weeks` (`active: Decimal`, `planned: int`).
- **API `GET /api/portfolio`:** `phase_weeks: {active (1 decimal), planned}` o `null`; `traffic_light` calculado (se mantiene en pausa); `status`. Invariante: `phase_weeks` es `null` si y solo si `traffic_light` es `null`.
- **Ficha (`opportunity`):** `SheetProject.traffic_light` → `clock: PhaseClock | None`; `build_sheet(..., as_of)` rellena el AUTO `traffic_light` con `phase_consumption`. `GetProjectSheet`, `UpdateProjectSheet` y `PromoteProjectSheet` reciben un reloj inyectable. La v1 congelada guarda el semáforo del día de la promoción (foto). Ojo con `test_opportunity_and_briefing_do_not_read_the_pause_flag`: nada llamado `paused`.
- **«Por promover»:** `postgres_candidates.py` deja de leer `p.traffic_light` y construye `SheetProject(clock=None)` (el semáforo no cuenta para la completitud).
- **Plan usado:** siempre la línea base `project_plans`, la de `/plan` y «Plan y tiempos». Fase ≥ 1 sin plan → `status = unknown` («Sin calcular»).

## 5. Activación y `lifecycle`

- `lifecycle/domain/project.py`: nueva `activation_data_gaps(current_phase, responsible_id, next_milestone)` (lo que refleja el CHECK); `activation_gaps(..., traffic_light)` = eso + «semáforo» si el semáforo **calculado** es `None` («tiene semáforo» = «tiene plan para la fase actual»). `Project` pierde `traffic_light` y valida `active` con `activation_data_gaps` (si no, cargar un activo con `traffic_light NULL` rompería `promote`).
- `postgres_lifecycle.get_project` deja de leer `traffic_light`.
- `backend/migrations/021_calculated_traffic_light.sql`: el CHECK `active_requires_data` deja de exigir `traffic_light` (relajarlo no invalida filas existentes) y `COMMENT ON COLUMN projects.traffic_light` («sin uso desde RGB-11 slice C»). **No** se borra la columna.
- Efecto visible en producción: los proyectos con plan, responsable e hito cuentan en «Proyectos activos» y «En riesgo» refleja el semáforo real (hoy valen 0 porque nadie escribe `traffic_light`).

## 6. Semilla de demostración

Con `created_at = now()` todas las promociones de la semilla serían de hoy: 0 días activos, todo verde. Por eso:

- `PromotionService` recibe `clock: Callable[[], datetime]` (como `PauseService`); `Promotion` gana `recorded_at` y `record_promotion` lo inserta en `created_at`.
- `ProjectSpec` (`shared/demo_data.py`) gana `days_in_phase`; `seed_demo` promueve cada proyecto con el reloj en `now - days_in_phase`. `_track` deja de escribir `traffic_light`.
- `ProjectSpec.traffic_light` pasa a ser el semáforo **esperado**, comprobado por un test puro. Se mantiene el reparto: fases 1 y 6 verde, 3 ámbar, 5 rojo, pausados de fase 2 (ámbar) y 4 (rojo); «En riesgo» = 4.

## 7. Front

- `frontend/lib/portfolio.ts`: `phaseWeeksProgress(row)` toma el color de `row.trafficLight` (de la API) y deja de importar `consumptionTrafficLight`; `percent` sigue siendo `consumptionPercent`.
- `frontend/components/portfolio/PortfolioTable.tsx` (`PhaseWeeksCell`): barra apagada en pausa o sin semáforo; si no, el color del semáforo de la API. Textos «Sin plan hasta promover», «Sin calcular», «Reloj parado» sin cambios.
- `lib/timing.ts`: `consumptionTrafficLight` queda solo para los ejemplos `PRY-EJ-*`.
- Tests que cambian por la decisión del dueño (justificados, no debilitados): `__tests__/lib/portfolio.test.ts`, `__tests__/components/portfolio/PortfolioTable.test.tsx`, `__tests__/app/portfolio.test.tsx` (el color es el de la API aunque la regla local dijera otra cosa); las fixtures cumplen «`phaseWeeks` ≠ `null` ⇒ `trafficLight` ≠ `null`».

## Criterios de aceptación

- [ ] La regla vive en `timing/domain/traffic_light.py` y pasa los casos compartidos en el back y en el front.
- [ ] `GET /api/portfolio` devuelve `phase_weeks {active (1 decimal), planned}` y `traffic_light` calculados con plan; `null` en fase 0 y sin plan.
- [ ] En pausa: `status = "paused"`, semáforo con las semanas congeladas y cuenta en «En riesgo» si es ámbar o rojo.
- [ ] Fase ≥ 1 sin plan: `status = "unknown"` («Sin calcular»), `phase_weeks` y `traffic_light` a `null`, no activo.
- [ ] Cartera en una sola consulta bajo RLS (sin N+1); un estudio no ve promociones, pausas ni planes de otro.
- [ ] `activation_gaps` recibe el semáforo calculado; `Project` valida solo los datos guardados; promover un activo sin `traffic_light` guardado funciona.
- [ ] `021_*.sql`: el CHECK ya no exige `traffic_light`; filas existentes válidas; la columna sigue.
- [ ] Ninguna lectura de `lifecycle`, `portfolio`, `opportunity` ni `to_promote` lee `traffic_light` (test de arquitectura).
- [ ] La ficha de fase 1 muestra el semáforo calculado como AUTO.
- [ ] El front no calcula el semáforo de proyectos reales; `PRY-EJ-*` siguen con la función local.
- [ ] La semilla produce verde 2, ámbar 1, rojo 1, pausados 2 (ámbar y rojo), «En riesgo» = 4, todo calculado.
- [ ] `ruff check`, `ruff format --check`, `pytest backend`, `npm test`, `typecheck`, `lint` y `build` en verde; pantallazos.

## Tests por capa (TDD, rojo antes)

- **Dominio timing:** `test_traffic_light.py` (umbrales, `Fraction` exacta: plan 2 con 11 días → verde; plan 5 con 36 → rojo, 35 y 28 → ámbar, 27 → verde; `phase_consumption` sin reloj, fase 0, entrada posterior a `as_of`, pausas solapadas, pausa cerrada y abierta, semanas congeladas en pausa, redondeo a 1 decimal; `clock_day`) y `test_traffic_light_front_parity.py`.
- **Dominio lifecycle / portfolio / ficha / demo:** `activation_data_gaps`, `activation_gaps` con semáforo `None`, `Project(active=True)` sin semáforo válido; `status_of` e `is_active` con el semáforo; `build_sheet(..., as_of)`; semáforo esperado de la semilla.
- **Aplicación** (`create_autospec(..., spec_set=True, instance=True)`, reloj fijo): cartera (semanas y semáforo, en pausa, sin plan → `unknown`, `as_of` UTC), ficha (get/update/promote con reloj), `PromotionService` registra `recorded_at`.
- **Infraestructura** (Postgres real): `test_phase_clock.py` (última promoción correcta a la fase actual, ignora rechazadas/`hold`/`do_not_pursue`, solo pausas de la fase actual, sin plan → `None`, RLS entre estudios); cartera en una consulta; ficha; esquema: activo sin semáforo con fase, responsable e hito se acepta; `created_at = recorded_at`; semilla.
- **API:** contrato de `phase_weeks`, `traffic_light`, `status` e invariante de `null`.
- **Arquitectura:** ningún SQL de esos cuatro contextos contiene `traffic_light`.
- **Front:** paridad con el JSON, cartera, tabla y página.

## Pantallazos

Build real con la API local y la semilla, en `docs/plans/RGB-11/screenshots/`: `slice-c-portfolio-{claro,oscuro}.png` (columna «Semanas de la fase» en verde, ámbar y rojo; pausados con «Reloj parado»; oportunidad «Sin plan hasta promover»), `slice-c-sin-calcular-{claro,oscuro}.png` (fase ≥ 1 sin plan, dato ficticio solo en la base local), `slice-c-ficha-{claro,oscuro}.png` (semáforo AUTO en fase 1).

## Fuera de alcance

Endpoint real de «Plan y tiempos» para proyectos reales; pasar a Europe/Madrid; borrar `projects.traffic_light`; reconciliar el plan recalculado de la ficha con la línea base (RGB-19); índice de `promotions`.

## Riesgos

Datos incoherentes → «Sin calcular» en silencio (con test por caso); proyectos en fase ≥ 1 sin plan → no activos; los contadores de producción cambian; el reloj de `PromotionService` cambia el origen de `created_at`; el caso de un día en ámbar con planes de 2, 7, 12… semanas.

## Flujo

Escritor de tests → Desarrollador → Tester (build real, pantallazos claro/oscuro) → Juez. Un PR, con monitor; tras mergear, `rgb-migrar` (021) y despliegue de la API.
