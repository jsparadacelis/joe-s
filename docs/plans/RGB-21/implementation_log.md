# RGB-21 · Registro de implementación

Pausas con motivo, fecha prevista y reanudación (full-stack). Contrato: [contract.md](contract.md), sin cambios. Detalle de cada frente: [backend-log.md](backend-log.md) y [front-log.md](front-log.md).

## Cómo se hizo (con honestidad)

- **Ningún frente usó subagentes anidados.** El frente back y el frente front trabajaron en paralelo, cada uno en su rama y en una sola sesión, y los roles (Escritor de tests, Desarrollador, Tester) se hicieron en secuencia dentro de esa sesión. Los tests se escribieron antes del código (rojo, verde), pero sin agentes separados. El Juez (agente independiente) revisó la rama integrada y la aprobó sin bloqueantes; ejecutó él mismo `ruff`, `pytest backend` (658) y el front (1345).
- El front se probó solo contra un servidor falso; la integración es la primera vez que los dos lados se ven.

## Frente back (`feat/RGB-21-back`)

Migración `007_pauses.sql` (tabla `pauses`, una única pausa abierta por proyecto, RLS), contexto `timing` (dominio puro, `PauseService`, `PostgresPauses`), rutas `POST /api/projects/{code}/pause`, `POST .../resume`, `GET .../pauses` y el campo aditivo `pause` de `GET /api/portfolio`. Auditoría de pausar, reanudar y rechazos por permiso. 658 tests.

## Frente front (`feat/RGB-21-front`)

`lib/pauses.ts`, `PauseManager` en «Plan y tiempos» de un proyecto real (panel «Pausa activa», «Reanudar» con confirmación, formulario «Pausar proyecto», historial), chip «En pausa» con «Reanudación prevista el …» y «Vencida hace N días» en la cartera. 1344 tests.

## Integración

- Fusión de las dos ramas sobre `feat/RGB-21`: **sin conflictos**.
- Una discrepancia, de texto. El contrato dejó abierto el mensaje de una fecha mal escrita. El back responde «debe ser una fecha con formato aaaa-mm-dd» cuando el texto no tiene la forma `aaaa-mm-dd` y «no es una fecha existente» solo cuando la forma es correcta pero el día no existe (2026-02-30). El front decía «no es una fecha existente» para ambos casos. Mandan los del back: test en rojo en `__tests__/lib/pauses.test.ts` y corrección en `validatePause` (`lib/pauses.ts`). Con el selector de fecha del navegador esa rama casi no se alcanza, pero la validación y la API dicen ya lo mismo.
- Revisado y coincidente, sin cambios:
  - Mapeo de motivos: el front envía `client_wait` y muestra «Espera del cliente»; un motivo desconocido se mostraría como «Otra» (la API real no lo devuelve).
  - Textos reales de 403, 409 y 422: se muestran tal cual los envía la API, en español, junto a la acción o al campo.
  - «Hoy» es UTC en los dos lados (`todayUtc` en el front, el reloj UTC en el back); el campo de fecha lleva `min` con la fecha UTC. Cerca de medianoche UTC el servidor manda, y su mensaje se muestra.
  - `pause: null` con `status: paused` (dato heredado): el front muestra solo el chip «En pausa».
- Verificado: `ruff check backend` limpio, `pytest backend` 658 en verde (Postgres local `back-db-1`), en frontend `lint`, `typecheck`, `test` (1345 tests) y `build` en verde.

## Prueba de punta a punta (API real, build real, Playwright `es-ES`, claro y oscuro, axe)

Migraciones aplicadas a la base local; uvicorn con `DEV_ROLE=project_director` (8000, el que usa el front con `NEXT_PUBLIC_API_URL=http://localhost:8000`), otro con `partner` (8001, solo para promover, porque promover desde la fase 0 exige partner o director) y, durante los pasos de 403, el de 8000 se sustituye por uno con `DEV_ROLE=architect`. La base se limpió antes de cada pasada (claro y oscuro). 104 comprobaciones en verde y axe sin violaciones en cada estado:

1. Alta de la oportunidad desde el formulario (RGB-13): aparece en la cartera con «Sin plan hasta promover». «Plan y tiempos» de la fase 0 no tiene botones; la API responde 422 `cannot_pause_opportunity` si se fuerza.
2. Promoción a la fase 1: no hay ruta para aprobar el entregable de salida de la fase 0, así que se insertó la fila de `exit_deliverables` completa y aprobada por SQL **solo en la base local** y se promovió por la API (200, fase 1).
3. «Plan y tiempos» del proyecto real: «Sin calcular», sin pausa, historial vacío.
4. «Pausar proyecto»: errores de cliente (campos vacíos; fecha anterior a hoy); 422 reales del servidor junto al campo, provocados alterando el cuerpo de la petición en el navegador (fecha 2026-02-30 → «no es una fecha existente»; motivo `client-wait` → «no es un motivo admitido»), con foco en el campo; API caída (petición abortada) → «No se pudo conectar con el servidor» y datos conservados; 403 real con el proceso `architect` → «Solo el director de proyecto o la dirección pueden pausar o reanudar.».
5. Pausa válida (espera del cliente, 09/11/2026): panel «Pausa activa» con foco en el encabezado; la API guarda `client_wait`, fase 1.
6. Cartera: «En pausa» y «Reanudación prevista el 09/11/2026».
7. 409 real al pausar dos veces (pestaña desactualizada): «El proyecto ya está en pausa.» y no se crea otra fila.
8. Pausa vencida: se desplazaron las fechas con SQL en la base local (inicio hace 20 días y reanudación prevista hace 4 días, `update pauses … current_date - 4`); cartera y panel muestran «Vencida hace 4 días» en texto.
9. 403 real al reanudar con el rol `architect`.
10. «Reanudar» con confirmación: la pausa pasa al historial, la API la devuelve cerrada y la cartera vuelve a la normalidad. 409 real al reanudar dos veces («El proyecto no está en pausa.»).
11. RGB-13 y los ejemplos: alta y cartera siguen bien, `/projects` lista el real y los `PRY-EJ-00N`; los `PRY-EJ-001` a `004` abren «Plan y tiempos» sin botones de pausa y `PRY-EJ-003` conserva su pausa de ejemplo; un código inexistente da 404.
- Cloud Run solo en lectura: `GET /api/portfolio` y `GET /api/projects/{code}/pauses` responden 404 (aún no tiene este back), como se esperaba. No se escribió nada.
- Limpieza: base local vaciada (proyectos, oportunidades, pausas, entregables, promociones y versiones congeladas) en una transacción única que desactiva y reactiva los triggers de solo inserción de `promotions` y `frozen_versions`, solo en local; `audit_events` no se tocó. Procesos parados.
- Pantallazos: [screenshots/](screenshots/) (`integration-*`, claro y oscuro, fechas en es-ES, con datos ficticios). Se eliminaron los `front-*` del servidor falso.

## Supuestos provisionales del plan (siguen vigentes)

1. «Dirección» = `director` y `partner`; la autoridad por rol real llega con RGB-2 y RGB-4.
2. Una oportunidad (fase 0) no se puede pausar; se puede desde la fase 1.
3. Fechas en UTC; la fecha prevista no puede ser anterior a hoy (sí hoy).
4. El aviso diario al director de proyecto queda fuera: no hay canal de avisos ni planificador. Se entrega el indicador «Vencida» con los días de retraso.
5. Sin plan base confirmado (RGB-16), las semanas de un proyecto real salen «Sin calcular».

## Seguimientos

- Aviso diario al director de proyecto cuando una pausa vence (canal de avisos y planificador).
- Ruta para completar y aprobar el entregable de salida de la fase 0 (hoy solo por SQL en local).
- Semanas planificadas de un proyecto real, sin RGB-16: «Sin calcular».
- Unificar el `Pause` de ejemplo de `lib/timing.ts` con `ProjectPause`.
- Pausa que cruza fases (el back guarda la fase de apertura) y el reloj activo con pausas reales (RGB-20/22) aún no se conectan.
- Dato heredado `projects.paused = true` sin fila en `pauses`: se muestra «En pausa» sin fecha, y no se puede reanudar (`not_paused`).
- Cartera: «Proyectos activos» cuenta los proyectos en pausa; decidir si deben contarse aparte.
- Sin pantalla para ver las pausas desde la cartera más allá del chip; el historial vive en «Plan y tiempos».

## Seguimientos del Juez

- Capturas del formulario con el campo de fecha nativo en formato EE. UU. (`11/09/2026` se lee como 11 de septiembre en español, es el 9 de noviembre): regenerarlas con Chromium en `--lang=es-ES`. No es un fallo de la app.
- `integration-form-error-server-422-*` muestra una fecha válida junto a «no es una fecha existente» porque el cuerpo se alteró a mano para provocar el 422 del servidor.
- **Aviso diario:** forma parte del alcance y del prompt de RGB-21 en Notion, aunque no de sus criterios. Queda fuera por falta de canal de avisos y de planificador: hay que crear una tarea aparte (canal + planificador) o reabrir el alcance.
- `portfolio/application/queries.py` importa `timing.domain.pause.days_past`: acoplamiento entre contextos declarado; llevarlo a `shared` si crece.
- «Proyectos activos» de la cartera cuenta también los proyectos en pausa; pausa que cruza fases con RGB-20/22.

## Aviso de pausa vencida · back (2026-12-10)

Rama `feat/RGB-21-notices-back`, desde `rgb-21/overdue-pause-notice`. Plan: [plan-overdue-notice.md](plan-overdue-notice.md). Contrato: [contract-overdue-notice.md](contract-overdue-notice.md), **sin cambios**. Una sola sesión: Escritor de tests, Desarrollador y Tester en secuencia, sin subagentes.

**Qué se hizo**

- Dominio (`timing/domain/notice.py`, puro): `PausedProject` (pausa abierta con código, nombre y fase actual del proyecto), `PauseOverdueNotice.of(paused, today)` (None si la pausa está cerrada o no ha vencido; `days_overdue` con el mismo `Pause.days_overdue`) y `sort_notices` (retraso descendente y, a igualdad, código ascendente). Puertos nuevos en `timing/domain/ports.py`: `OverduePauseReader.list_overdue(today)` y `RoleDirectory` (misma firma que el de `to_promote`, para no acoplar contextos; los adaptadores existentes lo cumplen).
- Caso de uso `OverdueNotices` (`timing/application/overdue_notices.py`): «hoy» = `clock_day(reloj)` (día UTC, como la cartera); una lectura de pausas vencidas y una de funciones por proyecto; filtra con `decide(context, Action.RESUME, …)` como `PauseService`. Sin pausas vencidas no lee funciones. Solo lectura, sin auditoría.
- Infraestructura: `PostgresPauses.list_overdue(today)` une `pauses` y `projects` (pausa abierta y `expected_resumption < hoy`), con RLS de las dos tablas.
- API: `GET /api/notices` (`api/notice_routes.py`), registrada en `api/main.py`; `notices_unit_of_work` en `api/dependencies.py`, con `DevRoleDirectory` en `AUTH_MODE=dev` y `PostgresRoleDirectory` en `supabase`, como `to_promote_unit_of_work`.

**Tests (rojo → verde)**

- Rojo (commit `5c8d807`): 4 módulos sin poder importarse (`timing.domain.notice`, `timing.application.overdue_notices`, `notices_unit_of_work` no existían) y, en la ruta sobre Postgres, 5 fallos (404) y 1 en verde por casualidad («no escribe nada»).
- Verde: 46 tests nuevos: dominio 7, caso de uso 10 (`create_autospec`), infraestructura sobre Postgres real 8 (corte por fecha, datos del proyecto, RLS A/B, director de proyecto con asignaciones reales, arquitecto, no escribe), ruta con caso de uso simulado 15 (forma exacta del contrato, 405 en escrituras, 401) y ruta sobre Postgres real 6.
- `ruff check backend` y `ruff format --check backend` limpios. `pytest backend` con el venv del proyecto (`.venv-back`) y el Postgres local `testers-db-1`: 4291 en verde y 4 en rojo, ajenos a este cambio. Son los `test_row_level_security_is_forced_on_the_table` de `plot_cache`, `pv_cache`, `relief_cache` y `terrain_cache`. Consultan `pg_class` por nombre sin filtrar por esquema, y esa base compartida tiene también esas tablas en `public`, así que salen dos filas. Contra una base recién creada pasan: `external_data/infrastructure`, `timing`, las rutas de avisos y el test de arquitectura dan 592 en verde.
- Con el Python del sistema (PyJWT 2.3.0, cuando `requirements.txt` pide ≥ 2.8.0) fallan además los tests del verificador JWT: es un problema del entorno, no del código.

**Tester (API local y base local `rgb21_notices_tester`, datos ficticios; nunca producción)**

| Caso | Resultado |
| --- | --- |
| Socio: pausas vencidas hace 9 y 1 días, una que vence hoy, una reanudada, un proyecto sin pausa | 2 avisos: `T-LATE` 9, `T-YESTERDAY` 1 (fase 4, la del proyecto). La de hoy y la reanudada no cuentan |
| `AUTH_MODE=dev`, `DEV_ROLE=architect` | `{"notices": [], "count": 0}` |
| Otro estudio (`DEV_STUDY_ID` distinto) | Solo su propia pausa vencida (5 días); no ve las del estudio de desarrollo |
| Director de proyecto asignado solo a `T-LATE` (arquitecto en `T-YESTERDAY`), asignaciones reales con `PostgresRoleDirectory` | Solo `T-LATE` |
| Director de proyecto sin asignaciones / arquitecto asignado | 0 / 0 |
| Director | Los 2 |
| 3 lecturas seguidas | `audit_events` sigue en 0 |
| `POST /api/notices` | 405 |
| Reanudar `T-LATE` por la API | El aviso desaparece (queda 1) |
| Mover la fecha prevista de `T-YESTERDAY` a dentro de 3 días (SQL, no hay ruta para ello) | 0 avisos |

**No verificado**

- El caso del director de proyecto de otro proyecto no se pudo probar por HTTP: la API local en `AUTH_MODE=dev` da a la persona ficticia sus funciones en todos los proyectos (`DevRoleDirectory`), y `supabase` exige un JWT real. Se probó con el caso de uso y los adaptadores reales (`PostgresRoleDirectory`) sobre la base local, y en el test de infraestructura.
- Cerca de medianoche UTC: cubierto solo en el test del caso de uso (reloj inyectado), no con la API.
- Producción: fuera de alcance de este frente.

## Qué hay que desplegar (acciones de la persona usuaria)

1. Aplicar la migración `007_pauses.sql` en Supabase (antes, que estén aplicadas la 004 a la 006 si no lo están).
2. Desplegar el backend en Cloud Run (hoy responde 404 en estas rutas y en `/api/portfolio`).
3. Desplegar el front en Vercel con `NEXT_PUBLIC_API_URL` apuntando a Cloud Run.

## Aviso de pausa vencida · front (2026-12-10)

Rama `feat/RGB-21-notices-front` (sobre `rgb-21/overdue-pause-notice`). Plan: [plan-overdue-notice.md](plan-overdue-notice.md). Contrato: [contract-overdue-notice.md](contract-overdue-notice.md), sin cambios. Escritor de tests, Desarrollador y Tester en secuencia en una sola sesión.

### Qué se hizo

- `frontend/lib/notices.ts`: `fetchNotices` sobre `GET /api/notices` con el cliente real (`lib/api.ts`), validación de forma (respuesta mal formada → `ApiError` 502 con «La respuesta del servidor no es válida. Inténtalo de nuevo.»), mapeo a camelCase, motivo con `reasonFromApi` de `lib/pauses.ts` (un motivo desconocido se muestra como «Otra»), orden del contrato (`days_overdue` desc., `project_code` asc.) aunque el servidor no lo respete, `count` = avisos que el front sabe mostrar (los `kind` desconocidos se ignoran) y `delayText` («1 día», «N días»).
- `frontend/lib/nav.ts`: «Avisos» (`/notices`, icono `Bell`) tras «Por promover».
- `frontend/components/layout/NavCountBadge.tsx`: el contador de la barra lateral, extraído de `ReadyCountBadge` (misma lógica: recarga al cambiar de ruta, oculto con 0, cargando o con cualquier fallo, solo llama a la API en modo dev o con sesión). `ReadyCountBadge` y el nuevo `NoticeCountBadge` («N avisos pendientes» / «1 aviso pendiente») lo usan; `canCallApi` pasa a `lib/auth-token.ts`.
- `frontend/app/notices/page.tsx` + `components/notices/NoticesView.tsx` y `NoticesTable.tsx`: «Avisos», tabla «Proyecto» (enlace a `/projects/{code}/plan-and-timing`), «Motivo» (`REASON_LABEL` de `lib/timing.ts`), «Reanudación prevista» (`formatDate`, dd/mm/aaaa), «Retraso»; vacío «No hay avisos pendientes.»; error con el mensaje de la API y «Reintentar» (mismo patrón que `/to-promote`).

### Datos de ejemplo

No se añadieron avisos de ejemplo al camino de ejecución: la cartera y «Por promover» ya solo leen la API, y un aviso fijo de `PRY-EJ-00N` dejaría el contador siempre en 1 para todo el mundo y haría inalcanzable el estado vacío. Los datos ficticios viven en `__tests__/helpers/notices-fixtures.ts` y en un stub local fuera del repo para la prueba en navegador.

### Tests

- Nuevos: `__tests__/lib/notices.test.ts`, `__tests__/components/layout/NoticeCountBadge.test.tsx`, `__tests__/components/layout/Sidebar-notice-count.test.tsx`, `__tests__/app/notices.test.tsx` (lista, orden, motivo, fecha, «1 día»/«N días», enlace, vacío, error, red caída, «Reintentar», axe en lista, vacío y error).
- Ajustado (justificado): `__tests__/lib/nav.test.ts` incluye `/notices` en la lista exacta de secciones (el contrato añade la entrada) y comprueba el icono `Bell`.
- Rojo (commit `25c8141`): 5 suites en rojo (3 sin módulo; en `nav` y `Sidebar-notice-count`, 8 tests en rojo y 1 en verde). Verde: 148 suites, 3260 tests (antes 144 y 3195). `lint` (0 errores; 2 avisos previos en `auth.test.ts`), `typecheck` y `build` en verde.

### Prueba en navegador real

`next build` + `next start` (puerto 3741, `NEXT_PUBLIC_AUTH_MODE=dev`) contra un stub local de `GET /api/notices` (puerto 8731, fuera del repo, datos ficticios) con modos lista, vacío y error, en Chrome (Claude in Chrome), tema forzado con `data-theme`. Comprobado: contador «4 avisos pendientes» solo dentro del enlace «Avisos» y `aria-current` en `/notices`; orden, fechas dd/mm/aaaa, «1 día»/«9 días»/«30 días»; enlaces a `/projects/{code}/plan-and-timing` (navega); vacío sin contador; 503 con su mensaje en español y «Reintentar», que tras recuperarse el stub carga la lista; API caída del todo: «No se pudo conectar con el servidor…» con «Reintentar» y la barra lateral entera (6 enlaces, sin contador).

| Estado | Claro | Oscuro |
| --- | --- | --- |
| Barra lateral con contador | [notice-sidebar-count-light.png](screenshots/notice-sidebar-count-light.png) | [notice-sidebar-count-dark.png](screenshots/notice-sidebar-count-dark.png) |
| Página con avisos | [notice-list-light.jpg](screenshots/notice-list-light.jpg) | [notice-list-dark.jpg](screenshots/notice-list-dark.jpg) |
| Página vacía | [notice-empty-light.jpg](screenshots/notice-empty-light.jpg) | [notice-empty-dark.jpg](screenshots/notice-empty-dark.jpg) |
| Error | [notice-error-light.jpg](screenshots/notice-error-light.jpg) | [notice-error-dark.jpg](screenshots/notice-error-dark.jpg) |

### Desviaciones y pendientes

- Sin desviaciones del contrato. El front ordena por su cuenta (redundante si el back cumple) e ignora `kind` desconocidos; `count` del servidor no se usa (se recalcula).
- Tras «Reintentar» con éxito, el contador de la barra lateral no se refresca hasta la siguiente navegación (mismo comportamiento que el de «Por promover»).
- No verificado: contra el back real (no existía), en modo supabase con sesión real, ni la página «Plan y tiempos» de destino (el stub no sirve proyectos).

## Integración (2026-12-10)

Integrador en el worktree `Testers`, rama `rgb-21/overdue-pause-notice`.

### Merge

- `git fetch origin` y merge `--no-ff` de `origin/feat/RGB-21-notices-back` (`fc2a156`) y después de `origin/feat/RGB-21-notices-front` (`787fb75`). **Sin conflictos**: git combinó solo `implementation_log.md` y quedan las dos secciones («Aviso de pausa vencida · back» y «· front»). No se tocó código: el front ya usaba `request("/api/notices")` sin datos de ejemplo.

### Comandos

| Comando | Resultado |
| --- | --- |
| `ruff check backend` | All checks passed |
| `ruff format --check backend` | 483 archivos ya formateados |
| `pytest backend` (venv `/home/sebastian/Projects/joe-s/.venv-back`) contra una base **recién creada** (`rgb21_test` en `testers-db-1`) | **4295 en verde**, 0 en rojo |
| `pytest backend` contra la base compartida `rgb` | 4291 en verde y 4 en rojo: los `test_row_level_security_is_forced_on_the_table` de `plot_cache`, `pv_cache`, `relief_cache` y `terrain_cache`. Son los mismos que vio el frente back (tablas duplicadas en `public` de esa base); con la base nueva pasan. No se arreglan aquí |
| `npm --prefix frontend run lint` | 0 errores, 2 avisos previos (`_omit` en `__tests__/lib/auth.test.ts`) |
| `npm --prefix frontend run typecheck` | Limpio |
| `npm --prefix frontend test` | 148 suites, 3260 tests en verde |
| `npm --prefix frontend run build` | Verde (`/notices` estática), con `NEXT_PUBLIC_API_URL=http://localhost:8121` y `NEXT_PUBLIC_AUTH_MODE=dev` |

### Prueba de punta a punta (solo local, datos ficticios)

- Base nueva `rgb21_int` en `testers-db-1`: migraciones 001–021 y `seed_demo` (estudio de demostración). Ya traía `PRY-2026-006` con la pausa vencida el 02/12/2026 (8 días), `PRY-2026-004` con la pausa en plazo (30/12/2026) y proyectos sin pausa (`PRY-2026-001`, `003`, `007`, `008`). Para el caso «venció ayer» se pausó `PRY-2026-005` por la API local (`POST /api/projects/PRY-2026-005/pause`, «Decisión interna») y se retrasaron sus fechas por SQL en la base local (inicio 01/12, reanudación prevista 09/12/2026), porque la API no deja abrir una pausa ya vencida.
- API local en el puerto 8121 (`AUTH_MODE=dev`, `demo-director`/`director`, estudio de demostración) y build real con `next start` en el 3121.
- `GET /api/notices`: `PRY-2026-006` (8 días) y `PRY-2026-005` (1 día), `count` 2, forma exacta del contrato. Con `DEV_ROLE=architect` (puerto 8122): `{"notices": [], "count": 0}`. Con `partner` (8123): los dos.
- Chrome (Claude in Chrome):
  - «Avisos» con contador 2 en la barra lateral; tabla en orden 006 → 005, motivos «Espera de organismo» y «Decisión interna», fechas 02/12/2026 y 09/12/2026, retraso «8 días» y «1 día». Ni la pausa en plazo ni los proyectos sin pausa aparecen.
  - El enlace de `PRY-2026-005` abre `/projects/PRY-2026-005/plan-and-timing` («Pausa activa», «Vencida hace 1 día»).
  - «Reanudar» → «Confirmar reanudación» (escritura en la API **local**): «Proyecto reanudado: el reloj vuelve a correr.», historial 01/12/2026 – 10/12/2026. `audit_events` registra `pause_project` y `resume_project` de `demo-director`; las lecturas de `/api/notices` no escriben nada.
  - Al volver a «Avisos» por la barra lateral, queda solo `PRY-2026-006` y el contador baja a 1. `GET /api/notices` confirma `count` 1.
- Datos de ejemplo `PRY-EJ-*`: no aparecen en los avisos ni en el contador (solo vienen de la API) y su «Plan y tiempos» (`PRY-EJ-001`) sigue cargando bien, con el contador en 1. No rompen nada.

| Estado | Claro | Oscuro |
| --- | --- | --- |
| Avisos con la API local (2) | [notice-integrated-list-light.png](screenshots/notice-integrated-list-light.png) | [notice-integrated-list-dark.png](screenshots/notice-integrated-list-dark.png) |
| Tras reanudar `PRY-2026-005` (1) | [notice-integrated-after-resume-light.png](screenshots/notice-integrated-after-resume-light.png) | [notice-integrated-after-resume-dark.png](screenshots/notice-integrated-after-resume-dark.png) |

Los pantallazos se tomaron con Playwright (`color_scheme` claro y oscuro, `es-ES`, 1280×720) contra el mismo build y la misma API; la navegación interactiva, con Claude in Chrome.

### Discrepancias back ↔ front

- **Ninguna de contrato.** Los campos, tipos, `reason`, fecha ISO, `days_overdue` y el orden del back son los que el front valida y muestra; el front reordena y recalcula `count` (redundante).
- Comportamiento a tener en cuenta (no es del contrato): tras reanudar en «Plan y tiempos», el contador de la barra lateral sigue en 2 hasta la siguiente navegación, porque `NavCountBadge` solo recarga al cambiar de ruta (igual que «Por promover»). Se ve bien en cuanto se cambia de página.

### No verificado

- `AUTH_MODE=supabase` con sesión real y el `401` por HTTP (en `dev` no hay sesión que quitar; el back lo cubre en `test_notice_routes.py`).
- Director de proyecto asignado a otro proyecto por HTTP (en `dev` las funciones salen del `.env`); cubierto en los tests del back.
- Errores del front contra la API real caída (ya probados por el frente front con el stub).
- Producción: fuera de alcance.

### Juez (aviso de pausa vencida)

Juez (Opus) sobre la rama integrada `rgb-21/overdue-pause-notice` (`47175cb`) frente a `origin/main`. Solo lectura.

**Veredicto: APROBADO.** Sin bloqueantes.

**Evidencia**

- **Contrato, back.** `api/notice_routes.py:24-40` devuelve exactamente `kind`, `project_code`, `project_name`, `phase`, `reason` (`.value`, el enumerado de las pausas), `expected_resumption` (ISO) y `days_overdue`, y además `count` = `len(notices)` (`NoticeList.count`). Orden: `sort_notices` (`timing/domain/notice.py:58-60`) con `(-days_overdue, project_code)`. Vencida: `PostgresPauses.list_overdue` filtra `resumed_on IS NULL AND expected_resumption < hoy` y el dominio lo vuelve a exigir con `Pause.overdue` (`days_overdue > 0`, el mismo cálculo de `Pause.days_overdue`). «Hoy» = `clock_day(reloj)` en UTC (`overdue_notices.py:47`). Autoridad: `decide(context, Action.RESUME, …)`, la misma decisión que `PauseService`; sin pausas vencidas no se leen funciones. Tests: forma exacta y 405/401 en `test_notice_routes.py`, orden y filtro en `test_overdue_notices.py`, corte por fecha y director de proyecto con asignaciones reales en `test_postgres_overdue_pauses.py`.
- **Contrato, front.** `lib/notices.ts` valida la forma, mapea a camelCase, reutiliza `reasonFromApi` y `REASON_LABEL`, ordena como el contrato y recalcula `count` (los `kind` desconocidos se ignoran; redundante si el back cumple, y documentado). Entrada «Avisos» con `Bell` tras «Por promover», enlace a `/projects/{code}/plan-and-timing`, «No hay avisos pendientes.», error en español con «Reintentar». Sin datos de ejemplo en el camino de la app (solo en `__tests__/helpers/notices-fixtures.ts`); nada de `PRY-EJ` ni mocks en `lib/` ni `components/`.
- **DDD.** `timing/domain/notice.py` es Python puro (stdlib y dominio de `timing`). `ports.py` importa solo `access.domain.project_roles` y `study.domain.context`, igual que los puertos de `to_promote`. `RoleDirectory` duplicado frente a `to_promote/domain/ports.py:19`: correcto, porque cada contexto es dueño de sus puertos; importar el de `to_promote` acoplaría `timing` a otro contexto delimitado. Es un `Protocol` (tipado estructural), así que el mismo adaptador `PostgresRoleDirectory` lo cumple, y solo se cablea en la raíz de composición (`api/dependencies.py`). `test_architecture.py` en verde.
- **RLS y solo lectura.** `test_rls_keeps_each_studio_to_its_own_pauses` y `test_another_studio_sees_only_its_own` (el estudio B solo ve su pausa). `test_reading_the_notices_writes_nothing` compara `pauses`, `projects` y `audit_events` antes y después; la ruta solo admite `GET` (405 en el resto). El caso de uso no escribe ni audita y no hay IA de por medio: ningún estado cambia.
- **TDD.** Rojo en `5c8d807` (back) y `25c8141` (front). Desde el rojo, los tests del back solo cambiaron de formato (`ruff format`) y los del front no cambiaron. Ningún test existente se debilitó. `__tests__/lib/nav.test.ts`: la lista exacta de secciones añade `/notices` porque el contrato añade la entrada (sigue siendo una igualdad exacta, no se relaja) y suma un test del icono `Bell`. La extracción de `NavCountBadge` queda cubierta por los tests de `ReadyCountBadge`, que no se tocaron y siguen en verde.
- **Idioma y accesibilidad.** Código, tests y datos de prueba en inglés; interfaz en español. Contador con `role="img"` y nombre accesible «N avisos pendientes» / «1 aviso pendiente»; tabla con `caption`, región con nombre y foco visible; error con `role="alert"`; axe sin violaciones en lista, vacío, error y contador. Sin datos reales (proyectos «(demo)», `example.com`).
- **Pantallazos.** Los 14 `screenshots/notice-*` existen, en claro y oscuro. Revisados `notice-integrated-list-dark.png` (2 avisos, 8 y 1 días, contador 2), `notice-integrated-after-resume-light.png` (queda 1, contador 1), `notice-error-light.jpg` y `notice-empty-dark.jpg`: corresponden al cambio y llevan datos ficticios.

**Comandos (Juez)**

| Comando | Resultado |
| --- | --- |
| `ruff check backend` | All checks passed |
| `pytest backend` (`.venv-back`, `DATABASE_URL` = base compartida `rgb`) | 4291 en verde y 4 en rojo: los `test_row_level_security_is_forced_on_the_table` de `plot_cache`, `pv_cache`, `relief_cache` y `terrain_cache` (tablas duplicadas en `public` de esa base) |
| Esos 4 tests contra `rgb21_test` (`testers-db-1`, `rgb:rgb@localhost:54329`) | 4 en verde |
| Tests de RGB-21, `timing` y arquitectura contra `rgb21_test` | 81 en verde |
| `npm --prefix frontend run lint` | 0 errores, 2 avisos previos (`auth.test.ts`) |
| `npm --prefix frontend run typecheck` | Limpio |
| `npm --prefix frontend test` | 148 suites, 3260 tests en verde |

**Contador sin refrescar tras reanudar: aceptable.** `NavCountBadge` recarga en cada cambio de ruta, como el de «Por promover» desde RGB-11. El aviso es informativo y no bloquea nada, y la página «Avisos» siempre lee al servidor, así que no hay decisión que dependa del número desfasado. Se corrige solo al navegar. Queda como seguimiento, sin bloquear.

**Seguimientos**

1. `backend/tests/timing/application/test_overdue_notices.py:53-59`: el instante `00:30 UTC` pasado a la hora local cae el mismo día en UTC y en Madrid, así que el test no distingue entre el día UTC y el local (y el nombre `madrid_midnight` engaña). Cambiarlo a `23:30 UTC` del 10/12 con una zona fija `+01:00` (00:30 del 11 en local) y esperar `date(2026, 12, 10)`. `clock_day` ya tiene sus tests propios; por eso no bloquea.
2. `backend/app/api/dependencies.py:424`: anota `roles` con el `RoleDirectory` de `to_promote` al cablear `timing`. Funciona por tipado estructural, pero conviene anotarlo con el puerto de `timing`. Si un tercer contexto necesita `PostgresRoleDirectory`, moverlo a `access/infrastructure`.
3. Refrescar los contadores de la barra lateral tras reanudar o pausar (por ejemplo, un evento o `router.refresh()` después de la mutación), para «Avisos» y «Por promover» a la vez.
4. Sin cambios en este PR: el frente valida `count` contra su propio cálculo; si llegan otros `kind`, decidir si el contador debe incluir los que el front aún no sabe mostrar.
5. Pendiente de producción: `AUTH_MODE=supabase` con sesión real, el `401` por HTTP y un director de proyecto de otro proyecto por HTTP. Se revisan con Claude in Chrome tras desplegar.
