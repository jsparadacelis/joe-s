# RGB-16 · Arreglos de la auditoría en vivo del 2026-12-03

Segunda pasada de RGB-16 (full-stack, P0). La épica E2 se cierra con estos dos puntos; el
punto 2 de la auditoría (un descartado salía como activo en cartera) ya quedó arreglado en
RGB-11 A (PR #104 y #105, `lifecycle/infrastructure/pursued.py`).

Fuente: sección «Auditoría en vivo · 2026-12-03» y «Para el agente que lo arregla» de la página
RGB-16 del Backlog de Notion.

## Alcance

1. **Un descartado no se puede promover.**
   - `PromotionService.check_promotable` aplica la regla que ya existe
     (`lifecycle.domain.promotion.discards_project`): si la oportunidad tiene una decisión
     `do_not_pursue` con resultado `ok` y sigue en fase 0, la promoción se rechaza con un error
     de negocio en español (`project_discarded`, con el motivo) sin cambiar de fase. El rechazo
     se audita como cualquier otro.
   - `StartProject` comprueba ese bloqueo antes de guardar la línea base (hoy `check_promotable`
     ya se llama antes de `add`/`save_exit_content`; solo faltaba la regla), así que deja de ser
     posible llegar al `RuntimeError` de la promoción por un descarte.
   - `GET /api/projects/{code}` expone `discarded` y `discard_reason` (solo mientras la regla los
     considere vigentes) reutilizando el fragmento SQL `pursued_project` que ya comparten la
     cartera y «Por promover».
   - El panel `StartPanel` recibe ese estado del servidor: al recargar no ofrece «Promover» ni
     «No perseguir» y dice que la oportunidad está descartada y por qué. Tras descartar en la
     propia pantalla, el aviso incluye también el motivo.

2. **La fase 0 cerrada enseña el scoring y el plan congelados.**
   - En `/projects/[code]/phase/0`, con el proyecto ya promovido (fase actual > 0) y para
     proyectos reales, se lee el último scoring (`GET /api/projects/{code}/scoring`) y la línea
     base confirmada (`GET /api/projects/{code}/plan`) y se muestran en solo lectura: nota,
     umbral y recomendación, y las siete semanas del plan con su total.
   - Los errores de la API no tumban la página: se muestran como aviso, igual que la ficha o el
     brief.

## Criterios de aceptación (los de la tarea)

- Solo socio o director pueden promover o descartar (ya implementado: no se toca la regla).
- El scoring y el plan quedan congelados.

## Archivos

**Back**
- `backend/app/lifecycle/domain/errors.py`: `ProjectDiscarded` (código `project_discarded`).
- `backend/app/lifecycle/domain/ports.py`: `LifecycleRepository.discarding_decision`.
- `backend/app/lifecycle/application/promotion_service.py`: la regla en `_promotion_blocker` vía
  `discards_project`, sin duplicarla.
- `backend/app/lifecycle/infrastructure/postgres_lifecycle.py`: lee la decisión `do_not_pursue`
  vigente.
- `backend/app/api/promotion_routes.py` y `backend/app/api/opportunity_routes.py`: 409.
- `backend/app/portfolio/domain/project.py`, `backend/app/portfolio/application/queries.py`,
  `backend/app/portfolio/infrastructure/postgres_projects.py`: `discarded` y `discard_reason` en
  la ficha del proyecto.
- Tests: `tests/lifecycle/domain/test_promotion.py` (si hace falta),
  `tests/lifecycle/application/test_promotion_service.py`,
  `tests/lifecycle/infrastructure/test_promotion_postgres.py`,
  `tests/opportunity/application/test_start_project.py`,
  `tests/portfolio/infrastructure/test_postgres_projects.py`,
  `tests/portfolio/application/test_queries.py`, `tests/api/test_opportunity_routes.py`.

**Front**
- `frontend/lib/projects.ts`: `Project.discarded` y `Project.discardReason` desde la API.
- `frontend/components/scoring/StartPanel.tsx`: estado inicial descartado con motivo; sin
  acciones y con los campos en solo lectura.
- `frontend/app/projects/[code]/scoring/page.tsx`: pasa el estado del servidor al panel.
- `frontend/components/scoring/FrozenStartSummary.tsx`: scoring y plan congelados en solo
  lectura.
- `frontend/app/projects/[code]/phase/[phase]/page.tsx`: los carga y los pinta en la fase 0
  cerrada.
- Tests: `__tests__/lib/projects.test.ts`, `__tests__/components/scoring/StartPanel.test.tsx`,
  `__tests__/app/scoring-start-page.test.tsx`,
  `__tests__/app/frozen-start-phase-page.test.tsx` (nuevo).
- Pantallazos claro y oscuro en `docs/plans/RGB-16/screenshots/` (`audit-*`, datos ficticios).

**Docs:** `implementation_log.md` (nota de esta pasada), `docs/estado.md` y Notion al cerrar.

## Verificación

- `ruff check backend`, `pytest backend` con el Postgres de `docker-compose.yml`.
- `npm --prefix frontend run lint`, `typecheck`, `test` y `build`.
- Pantallazos con el build real y la API local; nada de producción.
