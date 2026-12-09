# RGB-23 (B) · «Plan y tiempos» con el reloj real

Segunda parte de RGB-23, tras la auditoría en vivo del 2026-12-03 (página de Notion). La primera parte (PR #33) pintó la columna de la cartera con datos de ejemplo; desde RGB-11 C la cartera ya recibe `phase_weeks` y el semáforo calculados en el servidor. Falta lo que la auditoría marca en su punto 2 y el «reloj parado» en pausa fuera de la cartera.

Tipo: Full-stack. Orquesta Claude (la sesión de deepseek se quedó sin créditos el 2026-12-09); implementan subagentes.

## Problema

En un proyecto real (no `PRY-EJ-*`) con plan confirmado, «Plan y tiempos» dice «El plan base de semanas todavía no está confirmado» y «Sin calcular», porque `fetchTimingPlan` solo conoce los proyectos de ejemplo. La ficha, en cambio, muestra «Plan confirmado: N semanas».

## Alcance

- **Back:** `GET /api/projects/{code}/timing` (contrato en [contract-real-timing.md](contract-real-timing.md)) en el contexto `timing`: caso de uso que lee las fases, las pausas y el plan confirmado del proyecto y usa `summarize_time`. Mismo cálculo (y mismo día de reloj, `clock_day`) que la cartera, para que las semanas de la fase actual coincidan con `phase_weeks` de `GET /api/portfolio`.
- **Front:** `fetchTimingPlan` lee la API para los proyectos reales (los `PRY-EJ-*` siguen con los datos de ejemplo). La página `plan-and-timing` muestra resumen, consumo por fase e historial con datos reales y conserva el editor del próximo hito y el gestor de pausas. En pausa, «Reloj parado» en el resumen (texto, no solo color). Sin plan: se mantiene el aviso actual.

## Archivos previstos

- Back: `backend/app/timing/application/` (caso de uso de consulta), `backend/app/timing/domain/ports.py` si hace falta un puerto de lectura, `backend/app/timing/infrastructure/` (adaptador Postgres), `backend/app/api/` (ruta nueva o en `pause_routes.py`), tests en `backend/tests/timing/` y `backend/tests/api/`.
- Front: `frontend/lib/timing.ts` (cliente de la API y traducción del contrato), `frontend/app/projects/[code]/plan-and-timing/page.tsx`, `frontend/components/timing/TimingSummary.tsx`, tests en `frontend/__tests__/`, pantallazos en `docs/plans/RGB-23/screenshots/real-timing-*`.

## Criterios de aceptación

- [ ] Un proyecto real con plan confirmado muestra en «Plan y tiempos» sus semanas por fase, el consumo, el total, el calendario y la desviación reales; nunca «todavía no está confirmado».
- [ ] Las semanas activas y del plan de la fase actual coinciden con las de la cartera para cada proyecto de la demo.
- [ ] En pausa: «Reloj parado», las semanas activas no avanzan mientras dura la pausa y la pausa en curso aparece en el historial.
- [ ] Oportunidad (fase 0): «Sin plan hasta promover». Proyecto iniciado sin plan: el aviso actual.
- [ ] El editor del próximo hito y el gestor de pausas siguen en la página.
- [ ] 404 auditado o con el patrón de errores del resto de rutas; RLS por estudio probada con Postgres real.
