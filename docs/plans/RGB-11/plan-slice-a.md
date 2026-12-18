# RGB-11 · Slice A · Contenido de la cartera (sin migración)

Rama `rgb-11/portfolio-content`. Decisiones ya tomadas por el revisor; aquí, cómo se aplican y qué archivos se tocan.

## 1. Qué proyectos: fuera los descartados («no perseguir»)

La cartera lista todo proyecto en fases 0–7 **salvo** los que tienen una decisión registrada `do_not_pursue` (fila en `promotions` con `outcome = 'ok'`). La fase 7 sí aparece (en «Por promover» sigue oculta, como hoy). Una recomendación de scoring «no perseguir» no excluye: solo la decisión registrada.

**Dónde vive la regla (una sola vez):** en el contexto `lifecycle`, que es quien registra la decisión.

- Dominio: `lifecycle/domain/promotion.py` gana `discards_project(action, outcome) -> bool` (Python puro): una decisión descarta el proyecto si y solo si es `Action.DO_NOT_PURSUE` con `PromotionOutcome.OK`.
- Infraestructura: `lifecycle/infrastructure/pursued.py` con `pursued_project(alias)`, el único fragmento SQL (`NOT EXISTS (... promotions ...)`) que aplica esa regla en una consulta. Se construye con los valores de los enumerados del dominio (`Action.DO_NOT_PURSUE.value`, `PromotionOutcome.OK.value`), no con literales.
- `portfolio/infrastructure/postgres_projects.py` y `to_promote/infrastructure/postgres_candidates.py` usan ese fragmento en su `WHERE`.

**Por qué fragmento SQL y no vista de Postgres:** una vista obliga a una migración (019) y, para respetar la RLS, a `security_invoker = true` (si no, la vista se ejecuta con los permisos de su dueño y se salta la RLS). El fragmento no necesita migración, mantiene la consulta única de cada lectura (sin N+1) y sigue bajo la RLS de la transacción. La coherencia dominio ↔ SQL la vigila un test de infraestructura que recorre las combinaciones válidas de acción/resultado y comprueba que el fragmento excluye exactamente las que `discards_project` declara.

**Test de arquitectura:** falla si algún archivo de `portfolio` o `to_promote` escribe `do_not_pursue` (en cualquier caja) por su cuenta, y comprueba que ambos adaptadores importan `lifecycle.infrastructure.pursued`.

`find(code)` (cabecera de un proyecto) no filtra: un proyecto descartado sigue pudiéndose abrir por su código.

## 2. Bloqueo

La columna «Bloqueo» muestra la etiqueta en español del motivo de la pausa abierta; sin pausa abierta, nada («Sin bloqueo»). Las etiquetas ya existen en el front (`REASON_LABEL` de `frontend/lib/timing.ts`: «Espera del cliente», «Espera de organismo», «Decisión interna», «Otra») y la API ya envía `pause.reason`. Para no duplicar las etiquetas en el backend, el front deriva `blocker` en `toRow`: si la API trae un `blocker` explícito (hoy siempre `null`, reservado) gana ese; si no, la etiqueta del motivo de la pausa; si no hay pausa, `null`.

## 3. Días sin actualizar

Días UTC enteros desde el `audit_events` más reciente con `outcome = 'ok'` cuyo `entity_id` es el código del proyecto (cualquier `entity`); si no hay ninguno, desde `projects.updated_at`.

- Infraestructura: la consulta de la cartera añade un `LEFT JOIN` a un agregado `max(created_at) ... GROUP BY entity_id` sobre `audit_events` (una sola consulta, sin N+1; la RLS limita el agregado al estudio). Nuevo campo `last_audited_at` en `ProjectRecord`.
- Dominio: `last_update(record)` = `last_audited_at` o, si es `None`, `updated_at`. El caso de uso calcula `days_since(last_update(record), now)`.
- Índice: **no se añade**. El índice existente es `(study_id, entity, entity_id, created_at)`; la consulta no filtra por `entity`, así que hace un recorrido del registro del estudio. Con el volumen del MVP (un estudio, cientos o pocos miles de eventos) es despreciable. Si crece, el índice natural sería `(study_id, entity_id, created_at) WHERE outcome = 'ok'` (migración 019), anotado como seguimiento.
- Front: ya usa el valor del servidor (`days_since_update` → `daysSinceUpdate`) y resalta con «Desactualizada» a partir de **más de 7 días** (`STALE_AFTER_DAYS = 7`, criterio del PRD «más de 7 días»). No se cambia.

## 4. «En riesgo»

Proyectos con semáforo ámbar o rojo, **incluidos los pausados**. Hoy el front cuenta por `status` y un pausado tiene `status = "paused"`, así que nunca cuenta.

- Backend: `traffic_light_of(record)` en `portfolio/domain/project.py`: el semáforo guardado (green/amber/red) si el proyecto ha arrancado (fase ≥ 1), aunque esté en pausa; `None` en fase 0 o sin semáforo. La API añade el campo `traffic_light` a cada proyecto.
- Front: `PortfolioRow` gana `trafficLight: TrafficLight | null` (de `traffic_light`; si la API es antigua y no lo trae, se usa `status` cuando es un semáforo). `summarizePortfolio` cuenta `atRisk` por `trafficLight` ámbar o rojo.

## 5. «Proyectos activos»

Sin cambios: `is_active` / `activation_gaps` (RGB-8).

## Archivos

Backend:
- `backend/app/lifecycle/domain/promotion.py` (`discards_project`), `backend/app/lifecycle/infrastructure/pursued.py` (nuevo).
- `backend/app/portfolio/domain/project.py` (`last_audited_at`, `last_update`, `traffic_light_of`), `backend/app/portfolio/application/queries.py` (`traffic_light`, días desde la última actividad), `backend/app/portfolio/infrastructure/postgres_projects.py`.
- `backend/app/to_promote/infrastructure/postgres_candidates.py` (usa el fragmento compartido).
- `backend/app/api/opportunity_routes.py` (`traffic_light`).
- Tests: `backend/tests/lifecycle/domain/` (regla), `backend/tests/lifecycle/infrastructure/` (fragmento contra Postgres), `backend/tests/portfolio/{domain,application,infrastructure}`, `backend/tests/api/test_opportunity_routes.py`, `backend/tests/test_architecture.py`.

Front:
- `frontend/lib/portfolio.ts` (`trafficLight`, `atRisk`, `blocker` derivado de la pausa).
- Tests y fixtures: `frontend/__tests__/lib/portfolio.test.ts`, `frontend/__tests__/lib/portfolio-pause.test.ts`, `frontend/__tests__/helpers/{portfolio-rows,portfolio-sample}.ts`.

Sin migración.

## Verificación

`ruff check backend`, `ruff format --check backend`, `pytest backend` con Postgres propio; `npm test`, `typecheck`, `lint`, `build`; pantallazos `docs/plans/RGB-11/screenshots/slice-a-*-{claro,oscuro}.png` con datos ficticios (incluido un proyecto descartado que no aparece).

## Slice A · arreglo (regresión en producción)

**Síntoma:** en producción, PRY-2026-004 está en fase 1 «Inicio» pero desapareció de la cartera y de «Por promover». **Causa:** `do_not_pursue` solo se registra en fase 0, pero el servicio de promoción sigue dejando promover una oportunidad descartada; PRY-2026-004 se descartó en fase 0 y luego se promovió, así que vuelve a perseguirse. La regla excluía cualquier proyecto con un `do_not_pursue` correcto, para siempre.

**Decisión:** un proyecto está descartado solo mientras sigue en fase 0 y tiene una decisión `do_not_pursue` con `outcome = 'ok'`.

- Dominio: `discards_project(current_phase, action, outcome)` y la constante `DISCARDABLE_PHASE = 0` en `lifecycle/domain/promotion.py`; la validación de `Promotion` usa la misma constante.
- Infraestructura: `pursued_project(alias)` pasa a `NOT (<alias>.current_phase = 0 AND EXISTS (... do_not_pursue ok ...))`, construido con las constantes del dominio.
- Tests (rojo antes del arreglo): dominio (un descartado en fases 1, 3 y 7 ya no está descartado), fragmento SQL, cartera y «Por promover» con un proyecto descartado en fase 0 y promovido después a fase 1 (aparece en las dos listas). Se mantienen los casos anteriores.
