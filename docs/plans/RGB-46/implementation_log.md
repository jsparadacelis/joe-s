# RGB-46 — Registro de implementación

## Qué se hizo

- `backend/tests/e2e/app.py`: app FastAPI solo de tests (`create_e2e_app`, se arranca con `uvicorn backend.tests.e2e.app:create_e2e_app --factory`). Envuelve `create_app` y, solo en su proceso: sustituye los cinco gateways por los clientes reales con `httpx.MockTransport` y las respuestas grabadas de `backend/tests/external_data`; añade `POST /__e2e__/identity`, `GET /__e2e__/audit` y `GET /__e2e__/unmatched`. Se niega a arrancar con `ENVIRONMENT`/`RGB_ENV` de producción, con `K_SERVICE`, con `AUTH_MODE` distinto de `dev` o con una base que no sea local. Nada cambia en `backend/app`.
- `backend/tests/e2e/test_app.py` (TDD: escrito antes, rojo por ImportError): 15 tests (guardas, identidad, servicios simulados, lectura de auditoría).
- `frontend/e2e/opportunity-to-preliminary.spec.ts`: un recorrido 0 → 4 que crea su propia oportunidad. Cada promoción la intenta antes `architect` (interfaz, 403 de la API, fase sin cambios, fila `rejected` con acción esperada) y luego `partner` (0→1, 1→2) o `project_director` (2→3, 3→4): fase nueva, versión congelada en solo lectura y auditoría `ok`.
- `scripts/e2e-local.sh`: ejecución local (BD propia, puertos 8146/3146, para los procesos por grupo). `npm run test:e2e` ejecuta ambos specs; el job `e2e` de CI usa la app de tests.
- Plan corregido: relieve y pausa antes de 3→4; la identidad con autoridad en 2→3 y 3→4 es `project_director` (el plan decía `technical_lead`, que en `DevProjectRoles` da solo líder técnico).

## Resultados reales

- `ruff check backend`: limpio. `ruff format --check backend`: 668 archivos bien.
- `pytest backend -n 3` (BD `rgb`): 5977 passed, 1 failed en 6:52. El fallo es `test_timing_routes_postgres.py::test_the_last_phase_counts_like_any_other` (cálculo de fechas por el cambio de hora; arreglado en `main` con el PR #150 y ya fusionado en esta rama).
- Front: `npm run lint` 0 errores (2 avisos ya existentes en `__tests__/lib/auth.test.ts`), `typecheck` limpio, `jest` 175 suites / 4025 tests, `build` correcto.
- E2E (`scripts/e2e-local.sh`, base `rgb_46`):

| Pasada | Condiciones | Spec del flujo | Total Playwright | Total script |
| --- | --- | --- | --- | --- |
| 1 | base nueva (`--fresh`) + build | 21,4 s | 23,8 s | 1:44 |
| 2 | misma base, sin build | 17,0 s | 18,5 s | 23,3 s |
| 3 | misma base, sin build | 12,0 s | 13,0 s | 15,7 s |
| 4 | misma base, sin build (tras ajustar el script) | 10,9 s | 12,0 s | 14,6 s |
| 5 | misma base, con capturas | 21,2 s | 22,9 s | — |

  `portfolio.spec.ts` en verde en todas. Relieve: en esta máquina Chromium dibujó el canvas WebGL (ver captura 02); la rama «sin WebGL» no se ejercitó.

## Fallos del producto

Ninguno bloqueante. Observaciones: (1) un dato técnico sin valor de origen (p. ej. «Zona climática» vacía) no muestra «Editado» al rellenarlo; se tomó como diseño y el test edita «Clase», que sí viene del Catastro. (2) Editar, restaurar o verificar un dato técnico sí genera fila en `audit_events`, con entidad `technical_datum` y clave `<código>/<campo>`; el recorrido solo consulta por `<código>`, así que no la comprueba (corregido en la revisión: la primera versión de este registro decía que no se auditaba).

## Desviaciones y dudas

- Las respuestas grabadas son de parcelas distintas (Catastro `9872023VH5797S`, WFS `4714805BC6841S`), por lo que aparece el aviso de superficies que difieren; es consecuencia de los datos grabados, no un fallo.
- El WFS grabado se sirve para cualquier `refcat` (no se comprueba el parámetro); el resto se casa por host y ruta.
- Playwright reutiliza `fullyParallel: false`; el spec fija timeouts de acción de 15 s (sin `waitForTimeout`).
- Capturas solo en tema por defecto (el cambio no afecta al tema); se generan con `E2E_SCREENSHOTS=<dir>`.
- Los tests de integración de backend dieron «permission denied for function app_study_id» mientras otra rama alteró los permisos por defecto de `rgb`; se restauró y la pasada final usa `rgb`.

## No verificado

- El job `e2e` de GitHub Actions no se ha podido ejecutar localmente (solo la sintaxis YAML y el mismo flujo con el script).
- Rama sin WebGL del relieve.
- Tema oscuro (no aplicable al cambio).
