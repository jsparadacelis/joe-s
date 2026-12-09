# Registro de ejecución · RGB-23 Semanas de la fase y pausas en la cartera (front)

Estado a 2026-10-24: **front hecho contra datos de ejemplo.** El reloj real lo darán RGB-20 (hecha, funciones puras) y RGB-21 (pausas y persistencia, sin hacer) y la cartera real, la parte back de RGB-11; ver [docs/huecos-backend.md](../../huecos-backend.md). Al ser una tarea solo de front, RGB-23 se puede cerrar con este PR, con la salvedad de los datos de ejemplo.

## Qué se hizo

- Plan: [plan.md](plan.md). Contrato: [contract.md](contract.md).
- `PortfolioRow.phaseWeeks` (`{ active, planned } | null`, semanas de la fase actual; `null` solo en oportunidades) y la función pura `phaseWeeksProgress` (porcentaje y semáforo reutilizando `consumptionPercent` y `consumptionTrafficLight`) en `frontend/lib/portfolio.ts`.
- Columna «Semanas de la fase» en `PortfolioTable` (celda `PhaseWeeksCell`) con barra de consumo: texto «{activas} / {plan} sem.», `progressbar` con `aria-valuenow` acotado a 100 y `aria-valuetext` con el porcentaje real (113 % se ve como barra llena y «113 % del plan»), color por tokens con texto además de color.
- En pausa: «Reloj parado», barra neutra (`bg-off`) con el avance congelado. Oportunidades: «Sin plan hasta promover» sin barra.

## Flujo

Escritor de tests (40 tests en rojo; helper `portfolio-rows.ts` y la prueba de cabeceras ajustados con comentario) → Desarrollador (1156 tests, lint, typecheck y build en verde) → Tester con el build real → Juez.

- El Tester comprobó fila a fila que semanas y color coinciden con «Plan y tiempos» (excepto la fila en pausa, que por contrato se muestra neutra), axe sin violaciones en claro y oscuro, sin scroll horizontal de página a 1440/1024/800 px y a 200 % de zoom, y que el enlace estirado cubre la celda nueva.
- Observación del Tester: la barra de pausa en tema claro (`bg-off`) da 3,13:1 frente a la celda. Cumple el 3:1 de WCAG para componentes gráficos y el significado lo da el texto «Reloj parado».

## Decisiones

- El color de la barra sale de `phaseWeeksProgress`, no del chip de estado: una fila en pausa no se colorea como avance.
- Una sola clase de color en el relleno y `style.width = min(percent, 100) %`.

## Juez

Aprobado a la primera, sin bloqueantes. Comprobó a mano que la cartera no contradice a «Plan y tiempos» en ninguna de las 7 filas (lección del rechazo B1 de RGB-11) y que cada coincidencia tiene un test. La barra de pausa (`bg-off`, 3,13:1 frente a la celda) pasa el 3:1 de WCAG 1.4.11 y el significado nunca depende solo de la barra: queda como seguimiento.

## Seguimientos

- Sustituir `phaseWeeks` por el valor que devuelva la API cuando existan RGB-20/21 y `GET /api/portfolio` (ver el log de RGB-11).
- Contraste de `bg-off` (`frontend/app/globals.css`, `--off` en claro): 2,83:1 frente a la pista `surface-2`; si se quiere más, oscurecerlo y repasar las demás barras sobre `surface-2`, incluida `TimingTable`.
- `BAR_COLOR` está duplicado en `PortfolioTable.tsx` y `TimingTable.tsx`: extraer una barra de consumo compartida; arreglaría también el `aria-valuenow` sin acotar de `TimingTable` (pendiente de RGB-22).
- `frontend/__tests__/lib/portfolio.test.ts` (invariante B1) compara `phase: current.phase` consigo mismo; debería comparar `r.phase` (hoy la fase la cubre `timing.test.ts`).
- Heredados de RGB-11: columna «Proyecto» fija en el scroll horizontal, contorno de foco sobre toda la fila, aviso `act(...)` de `next/link` en los tests de `PortfolioTable`.

## Pantallazos

En [screenshots/](screenshots/) (datos ficticios, claro y oscuro): cartera completa, filtrada por «En pausa» y «Sin plan», detalle de la columna, 1024 y 800 px con scroll interno, foco de teclado, zoom 200 % y «Plan y tiempos» de PRY-EJ-001 y PRY-EJ-005 para ver la coincidencia.

---

# RGB-23 (B) · «Plan y tiempos» con el reloj real

Plan: [plan-real-timing.md](plan-real-timing.md). Contrato: [contract-real-timing.md](contract-real-timing.md) (sin cambios).

## Back

`GET /api/projects/{code}/timing` en el contexto `timing`, en TDD (tests en rojo por módulos inexistentes → verde → pasada de Tester).

- **Dominio** (`timing/domain/project_timing.py`): `project_timing(record, as_of)` sobre `phase_spans_from_entries` y `summarize_time`. El día de entrada en cada fase es `clock_day` de su promoción correcta, como en la cartera. Cada pausa cuenta solo dentro del tramo de la fase en que se abrió: la cartera solo lee las pausas de la fase actual, así que la fase actual coincide siempre con `phase_weeks`. El historial va de la más reciente a la más antigua, con las semanas que cuenta cada pausa (hasta hoy si está abierta). `TimingNotAvailable` (`timing_not_available`) en fase 0, sin plan confirmado, sin entrada en la fase actual o con fechas incoherentes (entrada o pausa abierta en el futuro, pausas solapadas): los mismos casos en que la cartera no da semanas.
- **Aplicación** (`timing/application/get_project_timing.py`): `GetProjectTiming` con el puerto `ProjectTimingReader` (`timing/domain/ports.py`) y reloj inyectado; solo lectura, sin auditoría (como `GET /pauses`). Un código con NUL o surrogados (no almacenable en Postgres) es `project_not_found` sin consultar: la pasada de Tester encontró un 500 con `%00`.
- **Infraestructura** (`timing/infrastructure/postgres_project_timing.py`): proyecto y plan, `max(created_at)` de las promociones `promote`/`ok` por fase (mismas fuentes que `phase_clock`) y todas las pausas, bajo la RLS de la transacción. `postgres_pauses.py` expone `PAUSE_COLUMNS` y `pause_from_row` para reutilizarlos.
- **API** (`api/timing_routes.py`, `timing_unit_of_work` en `dependencies.py`): mismo acceso que `GET /pauses` (cualquier miembro del estudio), 404 con `{"detail": {"code", "message"}}` en español para `project_not_found` y `timing_not_available`. Semanas como número JSON con un decimal.
- Sin migración.

### Tests

- Unitarios: dominio (fases, pausas, totales, no disponible y paridad con `phase_consumption`), caso de uso con `create_autospec`, ruta con el ejemplo exacto del contrato.
- Postgres real: lector con RLS (mismo código en dos estudios, `hold` y `rejected` no son entradas), ruta de punta a punta (normal, en pausa, pausas cerradas, fase 7, oportunidad, sin plan, pausa que cruza de fase, código desconocido, proyecto de otro estudio, pausar y reanudar por la API, códigos raros, ninguna escritura en auditoría).
- **Invariante:** para cada proyecto de la cartera, la fase actual de `/timing` coincide con `phase_weeks` (y sin semanas ⇒ 404 `timing_not_available`), con los casos a mano y con la semilla demo real (`seed_demo`).

### Decisiones

- Pausa que cruza de fase (datos incoherentes: la promoción se bloquea en pausa): cuenta solo en su fase, recortada a su tramo; sigue en el historial.
- Datos incoherentes ⇒ `timing_not_available` en vez de un 500, igual que la cartera deja la fila sin semanas.

## Front

Estado a 2026-12-09: **front hecho contra el contrato** ([contract-real-timing.md](contract-real-timing.md)), en paralelo al endpoint del back. Sin cambios en el contrato.

### Qué se hizo

- `frontend/lib/timing.ts`: `fetchTimingPlan(code, request?)` pide `GET /api/projects/{code}/timing` para los proyectos reales y traduce snake_case y motivos (`client_wait` → `client-wait`, etc.; uno desconocido se ve como «Otra», con `reasonFromApi` de `lib/pauses.ts`). 404 `timing_not_available` → `null` (sin plan); cualquier otro error (incluido 404 `project_not_found`) se lanza como `ApiError`. Los `PRY-EJ-*` siguen con los datos de ejemplo y no tocan la red.
- Página `plan-and-timing`: proyecto real con plan → resumen, «Consumo por fase», «Próximo hito», gestor de pausas e «Historial de pausas» con datos reales. Las tres cargas (reloj, pausas, hito) van en paralelo y cada fallo es un `Notice` con `role="alert"` sin romper la página ni disfrazarse de «sin plan». Fase 0: «Sin plan hasta promover» sin llamar al reloj. Sin plan tras la fase 0: el aviso de siempre con el gestor de pausas completo.
- En pausa: el resumen dice «Reloj parado» (texto, chip neutro) y «Las semanas activas no avanzan desde el dd/mm/aaaa», sin semáforo en la fase actual. La tabla por fase hace lo mismo en la fila de la fase actual (barra `bg-off` y «Reloj parado»), como la cartera. Esto también se aplica a la muestra PRY-EJ-003.
- Semanas con coma decimal (`formatWeeks`) en el resumen, la tabla y el historial: el reloj real trae decimales (6,5; 1,4).

### Pausas sin duplicar

Antes, con plan, el resumen tenía un aviso de pausa y el gestor de pausas su bloque «Pausa activa» y su propio historial. Ahora cada dato sale una vez:

- **Pausa activa** (motivo, desde, reanudación prevista, vencida y «Reanudar»): solo el gestor de pausas. El aviso del resumen se oculta (`showPauseNotice={false}`), salvo si las pausas no se pudieron cargar, para no perder la información.
- **Historial**: solo el del reloj (`PauseHistory`), que incluye la pausa en curso y las semanas de cada pausa. El gestor oculta el suyo (`showHistory={false}`).
- **«Reloj parado»**: en el resumen y en la fila de la fase actual, como estado del reloj, no como descripción de la pausa.
- Como el historial y el resumen vienen del servidor, `RefreshingPauseManager` (envoltorio cliente) llama a `router.refresh()` tras pausar o reanudar, para que «Reloj parado» y el historial no se queden desfasados.

### Tests (TDD)

Primero en rojo (38 tests y una suite sin módulo), luego en verde. Nuevos: `__tests__/lib/timing-api.test.ts`, `__tests__/app/plan-and-timing-real-timing.test.tsx`, `__tests__/components/timing/RefreshingPauseManager.test.tsx`; ampliados `TimingSummary`, `TimingTable`, `PauseHistory` y `PauseManager`. Dos tests existentes ajustados con justificación: en `timing.test.ts`, «código inexistente → null» ahora pasa por la API (con cliente inyectado que responde 404 `timing_not_available`), y el stub de `plan-and-timing-real.test.tsx` responde ese 404 a `/timing` (antes devolvía el proyecto a cualquier ruta desconocida). Suite completa: 143 suites, 3167 tests en verde; lint (solo los 2 avisos previos de `auth.test.ts`), typecheck y build en verde.

Probado como Tester: error 500, 403, red caída y 404 `project_not_found` del reloj; fallo de pausas con plan (el resumen recupera el aviso); fallo del hito; historial vacío; pausa en curso con `to: null`; fase 7; motivo desconocido; código con caracteres a codificar; axe con y sin pausa.

### Pantallazos

Build de producción contra un **stub local** (servidor Python en `127.0.0.1`) que devuelve el JSON de ejemplo del contrato; el endpoint real aún no existía. Datos ficticios; no se tocó producción.

- [real-timing-normal-light.png](screenshots/real-timing-normal-light.png), [real-timing-normal-dark.png](screenshots/real-timing-normal-dark.png): PRY-2026-005 con el ejemplo del contrato.
- [real-timing-paused-light.png](screenshots/real-timing-paused-light.png), [real-timing-paused-dark.png](screenshots/real-timing-paused-dark.png): el mismo plan en pausa desde el 30/11/2026 (pausa en curso en el historial).

### Pendiente de verificar

- Contra el endpoint real del back (y la invariante con `phase_weeks` de la cartera): solo probado contra el ejemplo del contrato.
- El `router.refresh()` tras pausar o reanudar está probado con un router simulado, no en el navegador.

## Integración

Rama `rgb-23/real-timing-integrated` desde `af61b50`, con el merge del back (`rgb-23/real-timing-back`, 4656989) y del front (e1b141d, 3ebfa50). Único conflicto: este registro (secciones «Back» y «Front» juntas bajo el mismo título). Sin cambios de comportamiento ni de código.

### Comprobaciones

- `ruff check backend`: sin avisos.
- `pytest backend` (Postgres local): 4230 en verde y 4 en rojo, los ya conocidos `test_row_level_security_is_forced_on_the_table` de `external_data` (caché de parcela, PV, relieve y terreno), que fallan solo en local porque la base compartida también tiene migrado el esquema `public`; en CI la base está limpia.
- Front: `lint` (solo los 2 avisos previos de `auth.test.ts`), `typecheck`, `test` (143 suites, 3167 tests) y `build` en verde.

### De punta a punta con la API real

API real del worktree en local (`AUTH_MODE=dev`, socia del estudio demo) contra la semilla demo ya cargada, y build de producción del front servido con `next start`. Datos ficticios; no se tocó producción.

| Proyecto | Fase | «Plan y tiempos» (fase actual) | `phase_weeks` de `/api/portfolio` | `/portfolio` | Coincide |
|---|---|---|---|---|---|
| PRY-2026-001 | 0 | «Sin plan hasta promover» | `null` | «Sin plan hasta promover» | sí |
| PRY-2026-002 | 0 | «Sin plan hasta promover» | `null` | «Sin plan hasta promover» | sí |
| PRY-2026-003 | 1 | 1 / 2 | 1.0 / 2 | 1 / 2 sem. | sí |
| PRY-2026-004 (en pausa) | 2 | 4,3 / 5, «Reloj parado» | 4.3 / 5 | 4,3 / 5 sem., «Reloj parado» | sí |
| PRY-2026-005 | 3 | 5,1 / 6 | 5.1 / 6 | 5,1 / 6 sem. | sí |
| PRY-2026-006 (en pausa, vencida) | 4 | 2,9 / 2, «Reloj parado» | 2.9 / 2 | 2,9 / 2 sem., «Reloj parado» | sí |
| PRY-2026-007 | 5 | 11,4 / 10 | 11.4 / 10 | 11,4 / 10 sem. | sí |
| PRY-2026-008 | 6 | 8,6 / 30 | 8.6 / 30 | 8,6 / 30 sem. | sí |

Las oportunidades responden 404 `timing_not_available` en `/timing` y la página no lo trata como error. Sin errores en la consola del navegador.

**Pausar y reanudar** desde la interfaz en PRY-2026-005: tras «Guardar pausa», sin recargar, la página muestra «Reloj parado» en el resumen y en la fila de la fase actual, y la pausa «en curso» en el historial (el `router.refresh()` funciona en el navegador); `/timing` y la cartera siguen dando 5,1 / 6 y la fila de `/portfolio` pasa a «En pausa». Tras «Reanudar», sin recargar, desaparece «Reloj parado», el historial muestra la pausa cerrada (09/12/2026 – 09/12/2026, 0 semanas) y la cartera vuelve a «Atención» con 5,1 / 6. Queda esa pausa cerrada de 0 semanas en la base local.

### Pantallazos

Sustituyen a los del front contra el stub: build de producción contra la API real local y la semilla demo (ficticia).

- [real-timing-normal-light.png](screenshots/real-timing-normal-light.png), [real-timing-normal-dark.png](screenshots/real-timing-normal-dark.png): PRY-2026-008, en plazo y sin pausas.
- [real-timing-paused-light.png](screenshots/real-timing-paused-light.png), [real-timing-paused-dark.png](screenshots/real-timing-paused-dark.png): PRY-2026-006, en pausa vencida desde el 30/10/2026.
- [real-timing-portfolio-light.png](screenshots/real-timing-portfolio-light.png), [real-timing-portfolio-dark.png](screenshots/real-timing-portfolio-dark.png): tabla de la cartera con las mismas semanas de fase.

### Observaciones

- La desviación total sale negativa (adelanto) en proyectos cuya fase actual va por encima del plan (PRY-2026-007: «Plan superado» en la fase 5 y «-16,6 sem de desviación»), porque la semilla cierra cada fase anterior en 1 semana. Es coherente con el contrato (`deviation_weeks` positivo = retraso, fases cerradas frente a su plan más solo el exceso de la actual, en `summarize_time`, anterior a RGB-23 B): -18 de las fases 1 a 4 y +1,4 de la 5. No es un fallo de la integración.

### Juez (RGB-23 B)

**Veredicto: APROBADO**, a la primera y sin bloqueantes (rama `rgb-23/real-timing-integrated` @ 3dd147f frente a `af61b50`).

- Comprobaciones propias: `ruff` limpio; `pytest backend` 4230 en verde y 4 en rojo, los `external_data/*_cache.py::test_row_level_security_is_forced_on_the_table`, que fallan solo en local porque el esquema `public` de la base compartida está migrado (en CI la base está limpia) y no los toca este diff; front con `typecheck` limpio, `lint` con los 2 avisos previos de `auth.test.ts` y `jest` 143 suites / 3167 tests en verde.
- Criterios cumplidos con evidencia: plan y semanas reales; invariante fase actual = cartera probada en dominio (contra `phase_consumption`) y en Postgres (contra `/api/portfolio`, también con la semilla demo y tras pausar y reanudar); «Reloj parado» en texto en resumen y tabla; «Sin plan hasta promover» en fase 0; hito y pausas siguen en la página; 404 con el patrón de errores, RLS por estudio y lectura sin auditoría.
- Contrato respetado en los dos lados; DDD correcto; ningún test previo debilitado (los dos cambios se justifican por el paso a la API); accesibilidad con axe; NUL y surrogates tratados como 404.

Revisión del orquestador en Chrome con la API real y los datos de demo: PRY-2026-006 (en pausa) muestra resumen, consumo por fase con «Reloj parado», hito, pausa activa e historial sin duplicar; PRY-2026-001 muestra «Sin plan hasta promover»; la cartera da las mismas semanas que «Plan y tiempos».

**Seguimientos (no bloqueantes):**
1. La desviación total negativa no explica el signo («-1,1 sem» con la fase actual al 145 %; viene de `_deviation_days`): rotular «adelanto»/«retraso».
2. En pausa con el plan superado, el chip gris «Reloj parado» oculta «Plan superado» (queda el 145 %): añadir un texto secundario. Igual en la cartera.
3. La clave React `${from}-${phase}` del historial de pausas puede repetirse con datos reales: exponer el `id` de la pausa en el contrato.
4. Los tests de Postgres usan `now()` en varios momentos y pueden fallar si la ejecución cruza la medianoche UTC: reloj fijo.
5. Rutas con `{code}` distintas de `/timing` (p. ej. `/pauses`) probablemente responden 500 con `%00`: revisar.
6. Pausa de 0 semanas en PRY-2026-005 en la base local, resto de la integración.
