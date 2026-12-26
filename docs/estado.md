# Estado del MVP

Actualizado: 2026-12-26 (revisión en producción: 16 tareas pasan a «Hecho», ver «Revisiones en producción»). El mismo día (RGB-26, pendiente desde el relieve del IGN de 5 m, **publicada y probada**: PR #161, migración 030 y API `rgb-api-00042-yog`). Antes, 2026-12-25 (**publicado**: migraciones 028 y 029, API `rgb-api-00024-w6x` y front de los PR #155 y #158: tareas y compromiso semanal de RGB-40, exportación y ficha en PDF de RGB-44 y backend del reporte semanal de RGB-42, este inactivo hasta tener la clave de la API de Claude. Borrada la API antigua de us-central1, RGB-54. La entrada con sesión funciona tras la 027). Antes, 2026-12-24 (mergeadas RGB-44, RGB-46 y los backends de RGB-40 y RGB-42). Antes, 2026-12-23 (RGB-37, trámite municipal: mergeada en el PR #147 y desplegada, migración 026 y API `rgb-api-00023-bzj`; la pestaña carga con sesión, falta probar el flujo en fase 4. SEC-2: `resolve_member` cerrada a la API pública de Supabase, PR #149 y migración 027 aplicada. RGB-33 y 52: relieve real comprobado en producción. RGB-55: 110 ms de mediana en tres muestras. RGB-54: la API de us-central1 se borró el 2026-12-25). Antes, 2026-12-16 (RGB-36, entregables con estados documentales, **backend en revisión** en la rama `rgb-36/document-deliverables`: migración 023 sin aplicar y nada desplegado; el front va en otro PR. Antes, 2026-12-12 (E6: RGB-35, paquete de anteproyecto, mergeado en PR #130 con la migración 022 y la API `rgb-api-00020-r8k`; arreglos del visor de relieve de RGB-33/52 en PR #129. Deepseek y subagentes; revisado y mergeado por Claude. Antes, 2026-12-11: turno de noche: botón de tema claro/oscuro en la barra lateral (PR #124); arreglos de la auditoría de E5 en producción: front PR #125 (RGB-28, 32, 51), back PR #126 (RGB-24, 26, 28; API `rgb-api-00019-jrz`) y tipo de pendiente sincronizado en pantalla, PR #127. Implementado por deepseek y revisado y mergeado por Claude. RGB-11: arreglos B1–B4 en PR #122. Antes, 2026-12-10: E1, E2, E3 y E4 cerradas. E4: aviso en la app de pausas vencidas (RGB-21, PR #120, API `rgb-api-00018-bb5`) y RGB-21 y RGB-23 en «Hecho» tras revisarlas en producción. E3: arreglos de la revisión en producción en PR #118, solo front, y RGB-17, 18 y 19 en «Hecho» tras probarlas en producción, con el proyecto ficticio PRY-2026-006 promovido a Briefing. E1 y E2: RGB-11 y RGB-16 en «Hecho» tras revisarlas en producción; arreglos de RGB-16 en PR #116, desplegados con la API `rgb-api-00017-qwr`; antes, 2026-12-09: RGB-23 B mergeada, PR #112, sin desplegar; revisión E3 mergeada, PR #111, sin desplegar; antes, RGB-11 desplegada con la API `rgb-api-00015-z6h`). Notion: 31 tareas en «Hecho», 7 en «En revisión», 8 en curso y 15 en backlog. RGB-5, 7, 8, 9 y 59 ya están en «Hecho»; RGB-49 mantiene abierto el hallazgo de que, si falla `/api/me`, no hay «Reintentar»; RGB-48 mantiene seguimientos menores y RGB-2, 27, 55 y 58 esperan una comprobación que no es de código. RGB-11 pasa a «En revisión»; RGB-12 (épica E1) sigue en curso con las decisiones de diseño del 2026-12-06 en sus hilos de Notion. Fuente de verdad del backlog: Notion («RGB Proyectos · PRD y backlog del MVP»).

## Hecho

| Tarea | Qué quedó | Plan |
| --- | --- | --- |
| Baseline del repo (PR #1, #2) | README con alcance y stack, `CLAUDE.md` con reglas y flujo, skills de backend y frontend | — |
| **RGB-6** · Diseño base de la interfaz (PR #3) | Proyecto Next.js 16 + React 19 + Tailwind v4 en la raíz; layout con barra lateral y cabecera; 5 rutas con estado vacío; tokens claro/oscuro; Button, Panel, StatusChip, Notice, Table; 185 tests | [plan](plans/RGB-6/plan.md) · [log](plans/RGB-6/implementation_log.md) |
| **RGB-10** · Línea de fases navegable (PR #6) | `PhaseTimeline` con 8 fases (hecha/actual/vista), rutas `/projects`, `/projects/[code]` y `/projects/[code]/phase/[phase]` (antes en español), modos edición / solo lectura / vista previa. Construida contra datos de ejemplo (`lib/phases.ts`, `lib/projects.ts`) porque RGB-9 no existe; 361 tests; 11 pantallazos | [plan](plans/RGB-10/plan.md) · [log](plans/RGB-10/implementation_log.md) |
| **RGB-22** · Pestaña «Plan y tiempos» y semáforo por consumo (PR #8) | Pestañas del proyecto (`ProjectTabs`, layout `app/projects/[code]/layout.tsx`), ruta `plan-and-timing` con resumen, tabla por fase con barras de consumo, historial de pausas y pausa activa. Contrato en `lib/timing.ts` con datos de ejemplo (RGB-20/21 no existen). Semáforo ámbar ≥80 %, rojo >100 % decidido con enteros; 496 tests; 12 pantallazos | [plan](plans/RGB-22/plan.md) · [log](plans/RGB-22/implementation_log.md) |
| **RGB-29** · Pantalla de datos técnicos editables (PR #14) | Panel en la fase 2 (Briefing): referencia catastral validada, «Obtener datos técnicos», 26 datos en Parcela / Condiciones técnicas / Planeamiento con origen, «Editado» + Restaurar y «Verificado», contadores, capacidad en vivo, ruta manual si falla la consulta. Contrato en `lib/datos-tecnicos.ts` y `lib/capacidad.ts` con datos de ejemplo (RGB-24/27/28 sin hacer); proyecto de ejemplo `PRY-EJ-004`; 672 tests; 12 pantallazos | [plan](plans/RGB-29/plan.md) · [log](plans/RGB-29/implementation_log.md) |
| **RGB-34** · Visor 3D del terreno (PR #21) | Panel «Relieve 3D del terreno» en la fase 3: referencia catastral validada, Recorte, Lado máximo y Exageración; escena three.js (malla por altura, parcela con relleno que sigue el terreno, norte, zoom, teclado); lecturas y avisos en el DOM; libera WebGL al salir de la vista y mensaje sin WebGL. `three` 0.186.1 en un chunk diferido de 569 KB. Contrato en `lib/relief.ts` con datos sintéticos (RGB-33 sin hacer). Incluye el **refactor a inglés de todo el front** (tabla en `docs/front-rename-english.md`); 827 tests; 20 pantallazos | [plan](plans/RGB-34/plan.md) · [log](plans/RGB-34/implementation_log.md) |
| **RGB-1** · Baseline del backend (PR #10) | Backend FastAPI en `backend/` con `/api/health`, Postgres 16 local con Docker, migrador propio, `bash scripts/dev.sh` levanta todo, CI de front y backend, test de arquitectura DDD | [plan](plans/RGB-1/plan.md) · [log](plans/RGB-1/implementation_log.md) |
| **RGB-3** · Modelo multiestudio con seguridad por fila | Tabla `studies`, rol `rgb_app`, plantilla `protect_study_table`, comprobación `tables_without_rls()` en CI, `RequestContext` y `study_transaction`; test de aislamiento A/B con Postgres real | [plan](plans/RGB-3/plan.md) · [log](plans/RGB-3/implementation_log.md) |
| **RGB-5** · Registro de auditoría inalterable | Tabla `audit_events` solo de inserción (permisos y disparador), `AuditEvent`, puerto `AuditLog`, `audit()` y adaptador Postgres que escribe en la transacción de negocio; 61 tests | [plan](plans/RGB-5/plan.md) · [log](plans/RGB-5/implementation_log.md) |
| **RGB-8** · Modelo de ciclo de vida | Migración `004`: `phase_config` (8 fases), `projects`, `exit_deliverables`, `frozen_versions` e `promotions` inmutables, `internal_milestones`; dominio `PHASES`, `Proyecto`, `FrozenVersion`, `Promocion`; 147 tests. **Corregido el 2026-12-05:** una sola regla `activation_gaps` (fase iniciada, responsable, hito y semáforo), migración `018` que la lleva al CHECK y `active` en `GET /api/portfolio`; excluye oportunidades y «no perseguir» | [plan](plans/RGB-8/plan.md) · [log](plans/RGB-8/implementation_log.md) |
| **RGB-9** · Servicio de promoción | `PromotionService` (promover, retener, no perseguir) en una transacción con RLS: autoridad por rol o habilitación, validador de entregable por fase, congela versión, abre la fase siguiente y audita también los rechazos. Rutas `POST /api/projects/{code}/promote`, `/hold`, `/no-perseguir` con 403 (quién puede) y 422 (qué falta); 216 tests | [plan](plans/RGB-9/plan.md) · [log](plans/RGB-9/implementation_log.md) |
| Preparación del despliegue (PR #17) | `Dockerfile` del backend para Cloud Run (EE. UU.), dependencias de desarrollo en `requirements-dev.txt`, guía en [despliegue](despliegue.md). Falta crear los proyectos en Supabase, Cloud Run y Vercel (cuentas) | — |
| **RGB-11** · Cartera del estudio (full-stack, desplegada, «Hecho» el 2026-12-10) | Front con resumen de 4 cifras, filtros y tabla (PR #32). Back por porciones: **A** contenido de la cartera (#104, arreglo #105: descartados fuera, bloqueo, días sin actualizar, en riesgo); **B** próximo hito como dato del proyecto con fecha (#106, migración 020, `PUT /api/projects/{code}/next-milestone`, editor en «Plan y tiempos»); **C** semáforo calculado en el servidor (#109, migración 021: regla en `timing`, `phase_weeks` y `traffic_light` calculados en una sola consulta, «Sin calcular» sin plan, la columna `traffic_light` queda sin uso). Verificado en producción el 2026-12-09: «Proyectos activos» 2 y «En riesgo» 1 (antes 0). Revisada otra vez en producción el 2026-12-10 (resumen, filtros, clic a la fase actual) y pasada a «Hecho» | [plan](plans/RGB-11/plan.md) · [A](plans/RGB-11/plan-slice-a.md) · [B](plans/RGB-11/plan-slice-b.md) · [C](plans/RGB-11/plan-slice-c.md) · [log](plans/RGB-11/implementation_log.md) |
| **RGB-23** · Semanas de la fase y pausas en la cartera | Columna «Semanas de la fase» (activas / plan) en `/portfolio` con barra de consumo (`aria-valuenow` acotado a 100, `valuetext` con el porcentaje real), «Reloj parado» en pausa y «Sin plan hasta promover» en oportunidades; el color sale de `consumptionTrafficLight` y coincide con «Plan y tiempos». Datos de ejemplo hasta RGB-20/21 y el back de RGB-11; 1156 tests; 30 pantallazos | [plan](plans/RGB-23/plan.md) · [log](plans/RGB-23/implementation_log.md) |
| **RGB-23 (B)** · «Plan y tiempos» con el reloj real (full-stack, PR #112, desplegada, «Hecho» el 2026-12-10 tras revisarla en producción) | `GET /api/projects/{code}/timing` en el contexto `timing` (dominio puro con `summarize_time`, lector Postgres bajo RLS, 404 `project_not_found` / `timing_not_available`, sin migración): mismas semanas de la fase actual que `phase_weeks` de la cartera, probado contra Postgres real. «Plan y tiempos» lee la API en los proyectos reales: resumen, consumo por fase e historial reales, con el editor del hito y el gestor de pausas, «Reloj parado» en pausa y refresco tras pausar o reanudar. Orquestada por Claude con subagentes tras quedarse sin créditos la sesión de deepseek. Veredicto del Juez: aprobado; 63 tests nuevos de back y 3167 de front; 6 pantallazos | [plan](plans/RGB-23/plan-real-timing.md) · [contrato](plans/RGB-23/contract-real-timing.md) · [log](plans/RGB-23/implementation_log.md) |
| **RGB-13** · Alta de oportunidad (full-stack, lista salvo decisiones de producto) | Migración `006_opportunities`, contexto `opportunity` (alta con código `PRY-AAAA-NNN` y auditoría) y contexto `portfolio` de solo lectura; `POST /api/opportunities`, `GET /api/portfolio`, `GET /api/projects/{code}`. Front: `/opportunities/new`, cartera y fichas leen la API (los `PRY-EJ-00N` siguen locales). Verificado de punta a punta con la API real y Playwright (claro y oscuro, axe); 549 tests de back y 1278 de front; pantallazos `integration-*` | [plan](plans/RGB-13/plan.md) · [log](plans/RGB-13/implementation_log.md) |
| **RGB-21** · Pausas con motivo, fecha prevista y reanudación (full-stack, desplegada, «Hecho» el 2026-12-10) | Migración `007_pauses`, contexto `timing` (pausar, reanudar, historial, auditoría y 403 auditado), `POST /api/projects/{code}/pause`, `.../resume`, `GET .../pauses` y campo `pause` en la cartera. Front: «Plan y tiempos» de un proyecto real con «Pausa activa», «Reanudar» con confirmación e historial; cartera con «En pausa», «Reanudación prevista el …» y «Vencida hace N días». Verificado de punta a punta con la API real y Playwright (claro y oscuro, axe, 403/409/422 reales); 658 tests de back y 1345 de front; pantallazos `integration-*`. **Aviso de pausa vencida (PR #120, 2026-12-10):** `GET /api/notices` (pausas abiertas con `expected_resumption` anterior a hoy, filtradas por permiso de reanudar, ordenadas por días de retraso), página `/notices` y entrada «Avisos» con contador en la barra lateral. Revisada en producción (caso vacío) | [plan](plans/RGB-21/plan.md) · [aviso](plans/RGB-21/plan-overdue-notice.md) · [contrato](plans/RGB-21/contract-overdue-notice.md) · [log](plans/RGB-21/implementation_log.md) |
| Topes y 422 uniformes en los ajustes del plan (PR #29) | Semanas enteras entre 1 y 520, factor entre 0,1 y 10, mismos mensajes que el front; los valores que no caben dan 422 con CORS (antes 500); cualquier 422 de FastAPI sale como `{detail:{code,message}}`; siembra idempotente del estudio ficticio de desarrollo (`python -m backend.app.shared.seed_dev`, la llama `scripts/dev.sh`) | [plan](plans/backend-plan-limits/plan.md) · [log](plans/backend-plan-limits/implementation_log.md) |
| **RGB-15** · Plantillas de semanas y factor de escala | `make_plan(project_type, scale)` con redondeo half-up y mínimo 1 semana (industrial grande = 3-3-5-7-10-52-5); valores del PRD por defecto en el dominio y ajustes editables por estudio (`plan_templates`, `scale_factors`, con RLS y auditoría); rutas `GET /api/plan`, `GET /api/settings/plan` y `PUT` de plantillas y factores; 274 tests | [plan](plans/RGB-15/plan.md) · [log](plans/RGB-15/implementation_log.md) |
| **RGB-20** · Reloj activo por fase y calendario | Funciones puras `summarize_time` y `phase_spans_from_entries` (días → semanas con un decimal): activas y pausa por fase, pausa por motivo, total activo, calendario y desviación; pausa que cruza fases repartida; 317 tests. Sin persistencia ni ruta (RGB-21) | [plan](plans/RGB-20/plan.md) · [log](plans/RGB-20/implementation_log.md) |
| **RGB-14** · Scoring de oportunidades (full-stack, lista salvo despliegue y veredicto del Juez) | Migración `008_scoring` (`scoring_settings` por estudio, `opportunity_scorings` insert-only con ratings, pesos y umbral usados), dominio `compute_score` (half-up con `Decimal`), `GET/PUT /api/settings/scoring`, `POST/GET /api/projects/{code}/scoring`, auditoría; página `/projects/[code]/scoring` con nota en vivo, recomendación («la decisión es de la persona») e historial, sección «Scoring» en `/settings`, enlace desde la ficha de fase 0. Integración: mensajes de pesos del front iguales a los de la API y `computeScore` en aritmética entera (test cruzado con `score_cases.json`); 910 tests de back y 1479 de front en verde; prueba de punta a punta con la API real | [plan](plans/RGB-14/plan.md) · [log](plans/RGB-14/implementation_log.md) |
| **RGB-16** · Plan propuesto y promoción a Inicio o «no perseguir» (full-stack, desplegada el 2026-10-25) | Migración `009_project_plans` (línea base solo de inserción, con RLS), caso de uso `StartProject` (autoridad de la fase 0 antes de escribir, exige scoring, guarda la línea base, deja scoring y plan en el entregable de salida y promueve en una sola transacción, con rechazos auditados), `POST /api/projects/{code}/start`, `GET /api/projects/{code}/plan` y `project_type` en `GET /api/projects/{code}`. Front: `StartPanel` bajo el scoring con escala, plan propuesto editable (7 semanas, 1–520), «Promover a 1 · Inicio» con confirmación y «No perseguir» con motivo. Veredicto del Juez: aprobado; 1085 tests de back y 1579 de front; 34 pantallazos con el build real. **Arreglos de la auditoría en vivo (PR #116, 2026-12-10, «Hecho»):** un descartado no se puede promover (`check_promotable` con `discards_project`, 409 `project_discarded` con el motivo, auditado; `discarded` y `discard_reason` en `GET /api/projects/{code}`; `StartPanel` lo lee del servidor) y la fase 0 cerrada enseña el scoring y el plan congelados (`FrozenStartSummary`). Probado en producción con la oportunidad ficticia PRY-2026-005 (descartada) | [plan](plans/RGB-16/plan.md) · [arreglos](plans/RGB-16/plan-audit-fixes.md) · [log](plans/RGB-16/implementation_log.md) |
| **RGB-17a** · Ficha del proyecto, parte de solo lectura (full-stack, mergeada) | `GET /api/projects/{code}/sheet`: 8 bloques (identificación, encargo, gobierno, cliente, tiempo, riesgo, información, estado) con 20 campos obligatorios, completitud por bloque y total, y datos precargados de la oportunidad y el plan confirmado. Sin migración: la ficha es el contenido del entregable de la fase 1. Front: ficha en `/projects/[code]/phase/1` con «Obligatorio · falta», «Falta N»/«Completo», etiqueta «del scoring» y resumen accesible. El semáforo es opcional y automático (si fuera obligatorio, la ficha nunca llegaría al 100 %). Veredicto del Juez: aprobado; 1154 tests de back y 1664 de front; 10 pantallazos con el build real | [plan](plans/RGB-17/plan.md) · [log](plans/RGB-17/implementation_log.md) |
| **RGB-17b** · Edición de la ficha del proyecto (full-stack, desplegada el 2026-10-25) | `PUT /api/projects/{code}/sheet`: guarda los 15 campos manuales por bloque (texto, fechas ISO, límites de longitud, sin caracteres no almacenables) y el plan recalculado al cambiar tipología o escala. Solo con autoridad de la fase 1 y solo en la fase 1 (403/409/422 auditados). Sin migración: se fusiona en el contenido del entregable de la fase 1; la línea base `project_plans` no se toca y el plan recalculado gana al leer la ficha. Front: «Editar» por bloque con errores junto al campo, foco gestionado, recálculo con plan propuesto editable y «Confirmar recálculo». Veredicto del Juez: aprobado; 1355 tests de back y 1764 de front; 20 pantallazos `edit-*` | [plan](plans/RGB-17/plan-17b.md) · [log](plans/RGB-17/implementation_log.md) |
| **RGB-19** · Completitud de la ficha y promoción a Briefing, ficha v1 (full-stack, desplegada el 2026-10-25, «Hecho» el 2026-12-10 tras probarla en producción con PRY-2026-006) | `POST /api/projects/{code}/sheet/promote`: solo con la ficha al 100 % (20 obligatorios) y con autoridad de la fase 1; congela la ficha como versión 1 (con el `sheet` ya resuelto dentro, que no se recalcula), marca el entregable de la fase 1 completo y aprobado y promueve a Briefing en una sola transacción, con `FOR UPDATE` sobre el proyecto (la perdedora de una carrera recibe 409 auditado). `GET`/`PUT /sheet` devuelven `frozen_version` y `permissions {can_edit, can_promote}` que calcula el servidor; con la fase > 1 se muestra la versión congelada en solo lectura. Auditoría de `promote` y `freeze` y de los rechazos. Sin migración. Front: `PromotePanel` (porcentaje, faltantes por bloque, botón con la razón visible, confirmación, éxito con enlace a la fase 2, 403/409/422 accesibles) y aviso «Ficha v1 congelada · solo lectura». Veredicto del Juez: aprobado; 1491 tests de back y 1814 de front; 24 pantallazos | [plan](plans/RGB-19/plan.md) · [log](plans/RGB-19/implementation_log.md) |
| **RGB-2a** · Autenticación y usuarios del estudio, parte del servidor (back, mergeada, `AUTH_MODE=dev` por defecto) | Verificación del JWT de Supabase Auth (solo ES256, `kid`, `iss`, `aud`, `exp`, `sub`, correo verificado; JWKS con caché y recarga acotada; la firma se verifica antes de abrir conexión). Tabla `study_members` (migración 010, RLS, `resolve_member` SECURITY DEFINER con rol `rgb_member_resolver`): invitación → activación al primer acceso. Doble factor (`aal2`) para socio, director y administración (`Role.ADMINISTRATION` nuevo). `POST /api/members/invitations`, `GET /api/members`, `POST /api/members/{id}/revoke` con auditoría; solo un socio invita o revoca a socio, director o administración y concede cualificaciones; no se puede revocar al último socio (con bloqueo de filas). Script `bootstrap_member` para el primer socio. En `AUTH_MODE=supabase` todas las rutas de negocio exigen token; en `dev` (por defecto) todo sigue como antes. Veredicto del Juez: aprobado; 1854 tests de back | [plan](plans/RGB-2/plan.md) · [log](plans/RGB-2/implementation_log.md) |
| **RGB-4** · Roles de estudio y de proyecto con permisos (back, mergeada en el PR #47 y desplegada el 2026-10-26) | Contexto `access` con la función central `can(actor, acción, recurso)` y la matriz «quién promueve» del PRD en una sola tabla, probada fase a fase (0-1 socio y director; 2-3 director de proyecto; 4-5 firmante habilitado; 6 dirección facultativa; 7 sponsor). Las funciones de las fases 2 a 7 se tienen **por proyecto**: tabla `project_members` (migración 011, RLS, claves compuestas que impiden cruzar estudios, solo altas y bajas) y `GET/POST /api/projects/{code}/members`, `DELETE .../{id}` con auditoría; las funciones de firma, dirección facultativa y sponsor solo las da un socio o director a quien tiene la cualificación. Promoción, inicio, ficha y pausas dejan de decidir por su cuenta (`has_authority`, `who_can` y `can_manage_pauses` retirados; test de arquitectura que lo vigila). La IA solo puede leer: un test recorre todas las acciones. En `AUTH_MODE=dev` las funciones salen del rol y las cualificaciones del usuario ficticio, como antes. 2020 tests de back en verde (con Postgres real) | [plan](plans/RGB-4/plan.md) · [log](plans/RGB-4/implementation_log.md) |
| **RGB-18** · Validación de la referencia catastral (back y front, «Hecho» el 2026-12-10) | Reglas puras en el kernel compartido `shared/domain/cadastral_reference.py` (normaliza mayúsculas y espacios; valida 20 alfanuméricos con mensajes en español, uno específico para la referencia de 14 de parcela y códigos estables); `external_data/domain/cadastral_reference.py` queda como reexportación. Mismo módulo en `frontend/lib/cadastral-reference.ts` y 16 casos compartidos que leen los tests de los dos lados. La ficha valida y normaliza `cadastral_reference` al guardar (422 `invalid_field` con el mensaje de 20, antes aceptaba «ABC»), el formulario rechaza antes de enviar y enfoca el campo, y el relieve muestra el mensaje de 14 + 6 en vez del genérico. 31 tests de back y front en verde; pantallazos `sheet-format-error-*` y `relief-format-error-*` | [plan](plans/RGB-18/plan.md) · [log](plans/RGB-18/implementation_log.md) |
| **Revisión E3** · Arreglos de la auditoría de RGB-17/18/19 (full-stack, en revisión) | Marca «Obligatorio · falta» visible también en edición; un único resumen de completitud (en `PromotePanel`, con `role=status`); bloque sin obligatorios y vacío como «Opcional»; referencia catastral validada en ficha, formulario y relieve con el kernel compartido; 422 de proyecto en pausa cubierto en el front. Back **4175** tests y front **3109** en verde; pantallazos `review-*` (RGB-17) y `*-format-error-*` (RGB-18) | [17](plans/RGB-17/implementation_log.md) · [18](plans/RGB-18/implementation_log.md) · [19](plans/RGB-19/implementation_log.md) |
| **RGB-2b** · Pantalla de acceso con Google, sesión, doble factor y cierre de sesión (front + `GET /api/me`, en revisión; apagada con `NEXT_PUBLIC_AUTH_MODE=dev` por defecto) | `/login` con «Entrar con Google» y avisos (no invitada, acceso retirado, correo sin verificar), `/login/mfa` con alta del TOTP (QR y clave) y verificación, cierre de sesión y persona + rol en la cabecera. Sesión en cookies con `@supabase/ssr` y `proxy.ts` (que refresca y redirige a `/login`), para que las páginas que leen la API en el servidor envíen el token; `createApiClient` acepta un proveedor de token. `GET /api/me` devuelve rol y cualificaciones. En modo `dev` no cambia nada y el build no necesita variables de Supabase. Veredicto del Juez: aprobado; 2009 tests de front y 278 de la API; 18 pantallazos con el build real (claro y oscuro). Google, el TOTP y `aal2` reales **no están verificados**: el Tester usó un Supabase simulado | [plan](plans/RGB-2/plan-2b.md) · [log](plans/RGB-2/implementation_log.md) |
| **RGB-2c** · Alta del doble factor sin bloqueos (PR #55, desplegada el 2026-11-01) | Corrige dos fallos que salieron al probar con Supabase real: el QR no se veía en tema oscuro (ahora sobre blanco) y, al recargar, la persona quedaba bloqueada sin poder terminar el alta. Muestra la causa del fallo. Acceso con Google y TOTP activado en producción el 2026-11-01 | [plan](plans/RGB-2c/plan.md) |
| **RGB-53b** · Botón «Invitar a alguien» en la cabecera (en revisión) | Diálogo modal accesible para invitar desde cualquier pantalla (correo, rol, cualificaciones), con mensaje para copiar; reutiliza `inviteMember`, sin cambios de back. Seguimientos: `whitespace-nowrap` en el botón a 360 px e ignorar Escape mientras hay una petición en curso | [plan](plans/RGB-53/plan-53b.md) |
| **RGB-48** · Equipo del estudio (PR #56, desplegada) | En «Ajustes y equipo» un socio invita (correo, cargo, cualificaciones), ve invitadas, activas y retiradas, y retira el acceso con confirmación | [plan](plans/RGB-48/plan.md) · [log](plans/RGB-48/implementation_log.md) |
| **RGB-49** · Equipo del proyecto (PR #57, desplegada) | Pestaña «Equipo» por proyecto para asignar y quitar funciones (director de proyecto, líder técnico, arquitecto, colaborador de obra y las tres de firma). Probado de punta a punta con la API real | [plan](plans/RGB-49/plan.md) · [log](plans/RGB-49/implementation_log.md) |
| **RGB-24** · Cliente del Catastro (PR #58, desplegada) | Consulta de datos no protegidos desde el servidor (nunca titularidad), caché de 30 días por referencia y ruta manual si falla | [plan](plans/RGB-24/plan.md) |
| **RGB-28** · Modelo del dato técnico (PR #59, desplegada) | 26 datos con valor, origen, original, editado y verificado. Reconsultar sustituye lo no tocado, conserva lo editado y no toca el planeamiento manual | [plan](plans/RGB-28/plan.md) |
| **RGB-51** · Datos técnicos conectados a la API (PR #60, desplegada) | El panel de la fase 2 usa el servidor en proyectos reales; editar, verificar y restaurar quedan auditados; un dato verificado no se desmarca, se edita. Los `PRY-EJ-*` siguen locales | [plan](plans/RGB-51/plan.md) |
| **RGB-25 · 26 · 27** · Perímetro, terreno y tablas del CTE (PR #61-#63) | Perímetro INSPIRE y superficie; altitud, pendiente estimada y fotovoltaica anual (si una fuente falla, las demás se guardan); tablas del CTE DB-HE, NCSE-02 y DB-SE-AE para Barcelona y Valencia, **sin cablear** hasta la revisión humana | [25](plans/RGB-25/plan.md) · [26](plans/RGB-26/plan.md) · [27](plans/RGB-27/plan.md) |
| **RGB-30 · 31** · Capacidad edificable y alertas de cruce (PR #64 y #65) | `/capacity` en el servidor con la misma regla que la pantalla; cinco alertas informativas que se recalculan al leer y nunca cambian datos (umbrales por revisar con RGB) | [30](plans/RGB-30/plan.md) · [31](plans/RGB-31/plan.md) |
| **RGB-32a · 32b** · Brief manual y promoción a Anteproyecto (PR #66 y #67, desplegada) | Brief (necesidades, programa, condicionantes, presupuesto, plazo; topográfico y alineación opcionales), aprobación del cliente y panel con los siete requisitos. Solo el director de proyecto de ese proyecto promueve; el brief y la foto de los 26 datos se congelan como versión 1 | [plan 32](plans/RGB-32/plan.md) · [plan 32b](plans/RGB-32/plan-32b.md) |
| **RGB-33 · 52** · Relieve real en el visor 3D (PR #68 y #69) | Servicio de relieve con el MDT de 5 m del IGN por ventana recortada; el visor 3D lo usa en lugar del terreno sintético | [33](plans/RGB-33/plan.md) · [52](plans/RGB-52/plan.md) |
| **RGB-7** · Semillas de demostración ficticias (PR #70, solo local) | 9 personas y 8 proyectos entre las fases 0 y 6; se niega a ejecutarse contra producción | [plan](plans/RGB-7/plan.md) · [log](plans/RGB-7/implementation_log.md) |
| **RGB-12a · 12b** · «Por promover» (PR #71 y #72) | Servidor y vista del estudio: proyectos listos, en curso o bloqueados por pausa, con quién promueve y «Puedes promover» solo con autoridad; contador en la barra lateral. Solo informa. Por revisar con RGB: si «no perseguir» cuenta como listo y cómo se ve la fase 7 | [plan](plans/RGB-12/plan.md) · [12b](plans/RGB-12/plan-12b.md) |
| **RGB-51b** · Avisos, alertas y capacidad en datos técnicos (PR #73, mergeada y desplegada) | Aviso cuando falla una fuente (`inspire`, `open_meteo`, `pvgis`), alertas de RGB-31 sobre los datos y capacidad del servidor en proyectos reales. El Juez rechazó una primera versión por una prueba debilitada; se corrigió y se aprobó. 2815 tests de front | [plan](plans/RGB-51b/plan.md) · [log](plans/RGB-51b/implementation_log.md) |
| **PERF-1** · Acciones más rápidas | Grupo de conexiones (`DB_POOL_MAX=4`): el tiempo en servidor bajó de ~1,2 s a ~0,6 s. El resto es la distancia API (EE. UU.) – base (Irlanda) | [plan](plans/PERF-1/plan.md) · [log](plans/PERF-1/implementation_log.md) |
| **SEC-1** · `schema_migrations` fuera de la API pública de Supabase (PR #107) | ERROR del asesor de seguridad (lint 0013): con la clave pública se podía leer, borrar e insertar en `schema_migrations` vía `/rest/v1`. Migración 019: RLS sin políticas y `REVOKE` a `anon`/`authenticated`/`PUBLIC`. Desplegada el 2026-12-08 (Job `rgb-migrar` reconstruido y ejecutado); el ERROR ya no aparece en el asesor. Quedan 8 WARN del asesor (ver plan) | [plan](plans/SEC-1/plan.md) · [log](plans/SEC-1/implementation_log.md) |
| Regla de pantallazos (PR #4) | Todo PR de front incluye pantallazos en `docs/plans/RGB-N/screenshots/` | — |
| Reordenado del repo (PR #23) y URLs en inglés (PR #24) | `frontend/` y `backend/` separados (Dockerfile y dependencias de Python dentro de `backend/`), URLs de página en inglés (`/projects`, `/portfolio`, `/to-promote`, `/settings`, `/weekly-report`, `plan-and-timing`, `phase`, `#content`). `main` protegida con el ruleset `main-rule`: todo por PR y checks `front`, `backend` y `Vercel` en verde | — |
| Infra desplegada | API en Cloud Run (`https://rgb-api-368607571687.europe-west1.run.app`, pública, con CORS para `https://joe-s.vercel.app` y `http://localhost:3000`), base en Supabase, front en Vercel (*Root Directory* `frontend`). Verificado el 2026-10-24: `/api/health`, `/api/settings/plan` y `/api/plan` responden. Falta `NEXT_PUBLIC_API_URL` en Vercel | [despliegue](despliegue.md) |
| **Conexión front–API**, paso 1 · Ajustes del plan (PR #27) | Cliente HTTP (`lib/api.ts`) y pantalla `/settings` con las plantillas de semanas y los factores de escala conectados a la API, con topes en el cliente, errores accesibles y foco gestionado; 957 tests; 15 pantallazos. `NEXT_PUBLIC_API_URL` fijada en Vercel y aplicada: en producción `/settings` carga (200) con la URL de Cloud Run incrustada. Siguiente: botones de promoción | [plan](plans/connect-api-settings/plan.md) · [log](plans/connect-api-settings/implementation_log.md) |
| **RGB-37** · Trámite municipal: requerimientos y subsanaciones (full-stack, PR #147, desplegada; presentación probada en fase 4, faltan requerimientos y licencia) | Contexto `municipal` (dominio puro, casos de uso con rechazos auditados), migración `026` aplicada (tres tablas con RLS forzada y sin DELETE), rutas `/api/projects/{code}/municipal` (presentar, requerimiento, tareas, subsanar, licencia) que abren y cierran la pausa `authority_wait` y abren la corrección n+1 del entregable emitido. Pestaña «Trámite municipal» tras «Riesgos» con muestras PRY-EJ-006 y PRY-EJ-005; «hoy» en Madrid (PR #145) y «Respuesta prevista» mientras espera al ayuntamiento; 20 pantallazos claro/oscuro | [plan](plans/RGB-37/plan.md) · [log](plans/RGB-37/implementation_log.md) |
| **RGB-44** · Exportación del estudio y ficha en PDF (PR #151 y #158, desplegada el 2026-12-25) | `GET /api/export/study.json`, `GET /api/export/study.zip` y `GET /api/projects/{code}/sheet.pdf`, solo socio y director, con auditoría. Botones en Ajustes (JSON y CSV) y en la ficha del proyecto (PDF). Falta descargar un archivo real en producción | [plan](plans/RGB-44/plan.md) · [log](plans/RGB-44/implementation_log.md) |
| **RGB-46** · Recorrido de la fase 0 a la 4 (PR #153) | Tests de extremo a extremo con API y Postgres reales, en la CI | [plan](plans/RGB-46/plan.md) · [log](plans/RGB-46/implementation_log.md) |
| **RGB-40** · Tareas por fase y compromiso semanal (PR #154 y #155, desplegada el 2026-12-25) | Contexto `tasks`, migración `028`, límite de trabajo en curso que avisa sin bloquear, compromiso semanal y causa del incumplimiento. Incluye el arreglo de los 500 por acciones mal formadas. La pestaña «Tareas y semana» carga en producción; falta crear una tarea real | [plan](plans/RGB-40/plan.md) · [log](plans/RGB-40/implementation_log.md) |
| **RGB-42** · Borrador del reporte semanal con Claude (backend, PR #156, desplegado el 2026-12-25, inactivo) | Contexto `weekly_report`, migración `029`. El paquete no lleva nombres ni textos libres; el servidor comprueba proyectos, cifras y fechas antes de guardar, y registra cada ejecución en `ai_runs`. Sin llamadas reales todavía: faltan la clave, aceptar la retención de 30 días y programar el job. La vista es RGB-43 | [plan](plans/RGB-42/plan.md) · [log](plans/RGB-42/implementation_log.md) |

## Revisiones en producción (2026-12-26)

Claude revisa las tareas «En revisión» y las pasa a «Hecho» si cumplen, con permiso expreso de la persona. Pruebas con sesión de socio en PRY-2026-006 (ficticio), que queda en la fase 4.

**Hecho:** RGB-26, 33, 35, 38, 39, 40, 44, 46, 48, 49, 52, 54, 55, 58, 60 y 61. El detalle de cada prueba está en su página de Notion.

**A medias, por la cualificación de firmante:**

- **RGB-36:** probado crear, enviar a revisión y aprobar. Falta emitir, subsanar y cerrar.
- **RGB-37:** probada la presentación, la pausa por organismo y el rechazo de un requerimiento sin entregable emitido. Faltan requerimiento, subsanación y licencia. El trámite queda en «Presentado».

**Fallos encontrados, sin corregir:**

- No se pueden cambiar las cualificaciones (firmante, dirección facultativa, sponsor) de una persona ya activa: solo se dan al invitar. Impide emitir y promover desde la fase 4.
- Se ve el identificador interno en vez del correo en entregables (autor, revisor, aprobador, firmante), cambios («Registrada por») y paquete de anteproyecto (aprobación del cliente).
- Si el Catastro no encuentra la referencia (404), la pantalla de datos técnicos no ofrece introducirlos a mano; solo lo hace cuando el servicio falla (503).
- El rechazo al asignar una función sin la cualificación no queda en la auditoría.
- Con una sola tarea, el texto dice «1 tareas» (RGB-40).

**Por decidir (RGB):** un entregable aprobado y sin emitir permite cambiar el nombre y el enlace.

**Aviso externo:** PVGIS (producción fotovoltaica) redirigía el 2026-12-26 a su página de servicio no disponible. La aplicación lo avisa y conserva el resto de datos.

## Decisiones

- **Stack del front:** el mismo de parcerolegal (Next.js 16, React 19, TypeScript estricto, Tailwind v4, `lucide-react`, Jest + Testing Library + `jest-axe`). Next en `frontend/` (Vercel, *Root Directory* `frontend`). El backend es Python/FastAPI en `backend/` (Cloud Run, ver [despliegue](despliegue.md)), con DDD y TDD: ver [arquitectura](arquitectura.md).
- **Scaffold dentro de RGB-6:** El scaffold del front se hizo en RGB-6 y RGB-1 completó backend, Postgres, migraciones y CI.
- **Accesibilidad como criterio:** texto ≥ 4.5:1 y foco ≥ 3:1 en ambos temas, medido en tests desde el CSS real. Dos tokens de foco (`--focus`, `--focus-on-side`) porque un solo color no servía en la barra lateral clara.
- **Front contra contrato propio:** cuando el backend no existe, el front define el contrato como tipos TypeScript y lo sirve desde datos ficticios (RGB-10). Al llegar el backend se sustituye `lib/projects.ts` por el cliente de la API.
- **Sin colores sueltos:** `--color-*: initial` en `@theme` y un test que falla si un componente usa una clase de color que no es un token.

## Flujo de trabajo

Cada tarea de front se orquesta con subagentes y se documenta en `docs/plans/RGB-N/`:

1. Escritor de tests (desde RGB-10): tests desde el plan y los criterios.
2. Desarrollador: implementa con buenas prácticas.
3. Tester: verifica los criterios e intenta romper.
4. Juez: aprobado o rechazado. Solo con aprobado se abre el PR.

El PR incluye pantallazos. La tarea pasa a «En revisión» y una persona la pasa a «Hecho». En RGB-6 el Juez rechazó la primera vez por un fallo real (foco invisible en la barra lateral clara) que los tests no detectaban.

## Pendiente conocido

- Pasada visual de RGB-6 en navegador (nadie la hizo; RGB-6 se mergeó antes de exigir pantallazos).
- `next/font/google` necesita red en el build: pasar a fuentes locales antes de montar CI.
- RGB-10: el anillo de la fase en pantalla se distingue poco de la tarjeta de la fase actual en claro (propuesta del Juez: `ring-inset ring-on-point`); las migas no muestran el nombre del proyecto; usar `phaseState` en `lib/projects.ts`.
- RGB-22: `aria-valuenow` >100 en barras sobre el plan (propuesta: `valuenow` acotado a 100 + `aria-valuetext` con el porcentaje real, ajustando plan y tests); `obtenerProyecto` se llama en layout y página (usar `cache()` o una sola fuente para la fase actual al conectar la API); fases hechas con 100 % exacto muestran «Atención» (decisión de producto).
- RGB-1 (infra): Postgres con Docker, migraciones, CI.
- Observaciones menores del Juez: enlace «Saltar al contenido» con foco de contenido sobre la barra lateral clara; pares de contraste del test mantenidos a mano; versiones con `^`.

## Siguiente trabajo (2026-11-12)

- **Desplegado (comprobado el 2026-11-13):** front en Vercel en el commit `7cd8be6` (último de `main`), API en Cloud Run `rgb-api-00019-cmr` al 100 % con `/api/health` en `ok` y migraciones aplicadas hasta la 016. Relieve, «Por promover», RGB-51b, RGB-53 y RGB-53b están en producción.
- **Seguimientos:** cablear las tablas de RGB-27 tras la revisión humana, `AlertConfig` por estudio, RGB-50 (correo, bloqueada por el proveedor) y los seguimientos de RGB-11 (abajo).
- **Siguiente épica:** E7 «Trabajo del proyecto» (6 tareas), E8 reporte semanal y E9 piloto.
- **Decisiones del dueño pendientes:** qué proyectos entran en la cartera, origen del hito, semáforo calculado o fijo, dueño del «bloqueo», recuperación del segundo factor, proveedor de correo, mover la API cerca de la base, permisos de edición del Briefing, tablas de RGB-27 y reglas de RGB-31/32.

(Lo que sigue de esta sección es histórico, anterior al 2026-10-26.)

## Siguiente trabajo de front (histórico)

**Conexión con la API (paso 1 hecho):** la API de `main` solo ofrece promoción, `GET /api/plan` y los ajustes del plan; no hay lecturas de proyectos, entregables, tiempos, datos técnicos ni relieve, así que esas capas siguen con datos de ejemplo hasta que el backend las publique. Lo primero que se conecta son los ajustes del plan (`/settings`); ver [plan](plans/connect-api-settings/plan.md) y su [log](plans/connect-api-settings/implementation_log.md).

Con RGB-6, 10, 22, 29 y 34 hechas, la única tarea de front que queda es RGB-23 (semanas de la fase y pausas en la cartera), que necesita la cartera (RGB-11, full-stack, sin hacer). El resto de pendientes del front son seguimientos de las tareas ya hechas y la conexión de las capas de datos de ejemplo (`lib/projects.ts`, `lib/timing.ts`, `lib/technical-data.ts`, `lib/relief.ts`) con la API real cuando existan los servicios.

## Pendientes de RGB-29 (front)

- Comentario de `DatoTecnico` (manual = grupo Planeamiento) y descripción del panel cuando no es editable; quitar el `testTimeout` global de `frontend/jest.config.js`; aviso al reconsultar (sustituye lo escrito a mano); contraste del borde de controles `border-hair` (1,4:1, heredado de toda la app) y estilo de `aria-invalid`.
- Al llegar RGB-24/27/28/30: sustituir `obtenerDatosTecnicos` por el cliente de la API y `calcularCapacidad` por el servicio.

## Pendientes de RGB-34 (front)

- Rampa del tema oscuro con poco rango de luminancia (ampliar hasta un tono arena, manteniendo los umbrales de `frontend/__tests__/lib/relief-contrast.test.ts`); relleno más tenue o solo contorno cuando la parcela cubre la ventana; ×3 apenas se distingue de ×2 en la rústica con encuadre cenital.
- Encuadre inicial que recorta el borde sur en lienzos anchos y bajos; escuchar `webglcontextlost` y avisar; los colores de la escena no siguen un cambio de tema en caliente.
- Las URLs pasaron a inglés (decisión del usuario, 2026-10-24): `/proyectos`→`/projects`, `/cartera`→`/portfolio`, `/por-promover`→`/to-promote`, `/ajustes`→`/settings`, `/reporte-semanal`→`/weekly-report`, `plan-y-tiempos`→`plan-and-timing`, `fase`→`phase` y el ancla `#contenido`→`#content`. Los códigos de ejemplo (`PRY-EJ-00N`) siguen igual. Los planes antiguos de `docs/plans/` citan las URLs en español.

## Huecos del backend

Qué falta en el backend para quitar los datos de ejemplo del front, con su tarea y el orden recomendado: [huecos-backend.md](huecos-backend.md).

## Pendientes de la conexión con la API (ajustes del plan)

- Aviso de validación que persiste al volver al valor guardado; respuesta 200 mal formada que deja «Cargando…» sin «Reintentar»; etiquetas de dos líneas que desalinean los campos; `UNEXPECTED_MESSAGE` duplicado.
- Resuelto en el PR #29: topes alineados, 422 en vez de 500 sin CORS y siembra del estudio ficticio de desarrollo. Desplegado en Cloud Run el 2026-10-25.
- Scroll horizontal a 360 px por las migas del layout.

## Pendientes de E6 (2026-12-12)

- **RGB-52:** seguimientos del Juez del PR #129: aviso de ventana con referencia inválida y reintento al cambiar controles tras un error. El rótulo «parte visible» ya está (RGB-26). La corrección de media celda cambia algo los valores de pendiente mostrados (22,5 → 23,7 % en la parcela de prueba).

## Pendientes de E5 (2026-12-11)

- **Decisiones de producto sin tomar** (los arreglos no las tocan): los requisitos de promoción de RGB-32, si socio y director pueden editar datos técnicos, y la revisión humana de las tablas de RGB-27.
- **Catastro (RGB-24):** las consultas cacheadas (30 días) siguen sin superficie de parcela hasta que caduquen o se vuelva a consultar. Falta probar en producción con una referencia real.
- **PVGIS (RGB-26):** la causa era la barra final en la URL (404). Comprobado contra el servicio real; falta ver una consulta real desde la app.

## Pendientes de RGB-11

- 2026-12-10: arreglos de la revisión (PR #122, desplegado en Vercel y comprobado en producción). Hito vencido con «Vencido hace N días» en la cartera y en «Plan y tiempos»; enlace de fila «CÓDIGO Nombre»; filtro «Responsable» por id, con «Sin responsable». B1 ya estaba resuelto por RGB-23 (B).
- Que la lectura del próximo hito devuelva `as_of`, para que el editor y la cartera cuenten igual los días de retraso en cualquier zona horaria.
- `responsible_id` es texto libre y `owner_name` va siempre a `null`: los homónimos del filtro solo se separarán cuando el responsable sea un usuario (RGB-4).

- **Decisión de diseño del dueño (F3):** en una fila en pausa, el chip y la barra son grises, así que su ámbar o rojo no se ve aunque cuenta en «En riesgo».
- Aviso en registro cuando datos incoherentes (promoción futura, pausas solapadas) dejan un proyecto «Sin calcular» (F2).
- «Hoy» está en UTC (cartera, pausas, entrada en fase, un único punto: `clock_day`); pasar a Europe/Madrid es un cambio de todo el sistema.
- Reloj inyectable en `to_promote/application/missing.py`; `promotions.created_at` sale del reloj del servidor y `audit_events.created_at` de `now()`.
- Índice `promotions (project_id, to_phase) WHERE action='promote' AND outcome='ok'` si crece el volumen; borrar `projects.traffic_light` en otra migración.
- Opcionales del front: columna «Proyecto» fija en el scroll horizontal; contorno de foco sobre toda la fila; aviso `act(...)` de `next/link` en los tests de `PortfolioTable`.

## Pendientes de RGB-13

- `/opportunities/new` no tiene entrada de menú (solo el botón de la cartera); la barra lateral no marca nada activo en esa pantalla.
- `/projects` es `force-dynamic` (lee la API en cada petición); valorar caché o revalidación.
- Dato técnico, relieve, entregables y referencia catastral de un proyecto real siguen siendo de ejemplo (vacíos); «Plan y tiempos» muestra «Sin plan hasta promover».
- Permisos por rol para dar de alta oportunidades (RGB-4); la API de Cloud Run es pública (back y migración 006 desplegados el 2026-10-25).
- Estado `unknown` en cartera: sin cálculo de semáforo en servidor hasta RGB-16/17/21.
- Cliente y servidor recortan distinto (`trim` de JS no quita U+001C a U+001F ni U+0085; `strip` de Python no quita U+FEFF): un nombre solo de U+001F pasa el cliente y el servidor responde 422 «obligatorio» junto al campo. Inocuo, pero se puede alinear.
- Decisiones de producto pendientes: ver [huecos-backend](huecos-backend.md) (qué proyectos entran en la cartera, quién manda en el hito, dueño de «bloqueo»).

## Pendientes de RGB-23 (front)

- Contraste de la barra de pausa (`bg-off`) frente a su pista; barra de consumo compartida entre `PortfolioTable` y `TimingTable` (arregla también el `aria-valuenow` sin acotar de RGB-22); una comparación de fase del test B1 que compara un valor consigo mismo.
- Resuelto: la cartera recibe `phase_weeks` de la API desde RGB-11 C y «Plan y tiempos» lee `GET /api/projects/{code}/timing` desde RGB-23 B.

## Pendientes de RGB-23 (B)

- Desplegar junto con la revisión E3 (#111).
- Desviación total negativa sin explicar el signo: rotular «adelanto»/«retraso».
- En pausa con el plan superado, «Reloj parado» oculta «Plan superado» (también en la cartera).
- Exponer el `id` de la pausa en el contrato (clave React del historial).
- Tests de Postgres sensibles a la medianoche UTC; otras rutas con `{code}` probablemente responden 500 con `%00`.

## Pendientes de RGB-13

- «Plan y tiempos» de un proyecto real con fase mayor que 0 debería decir «Sin calcular», no «Sin plan hasta promover».
- La ficha de una oportunidad real muestra «Guardar» sobre un entregable sin campos (llega con RGB-36).
- `/opportunities/new` sin entrada de menú; `trim` de JS y `strip` de Python recortan distinto; permisos por rol (RGB-4).
- Hecho el 2026-10-25: backend en Cloud Run y migración 006 en Supabase. El estudio ficticio se sembró el 2026-10-25 (ver [despliegue](despliegue.md)).

## Pendientes de RGB-21

- Desplegado el 2026-10-25: migración `007_pauses.sql` y backend (`/api/portfolio` responde 200).
- Resuelto el 2026-12-10: aviso en la app de pausas vencidas (`/notices`, PR #120). Sin correo ni planificador.
- No hay ruta para completar y aprobar el entregable de salida de la fase 0: para probar la promoción en local se inserta por SQL.
- Semanas planificadas de un proyecto real «Sin calcular» hasta RGB-16; unificar el `Pause` de ejemplo (`lib/timing.ts`) con `ProjectPause`.
- Permisos por rol real (RGB-2 y RGB-4): hoy el rol sale del contexto de desarrollo.
- «Proyectos activos» de la cartera cuenta también los proyectos en pausa (decisión de producto).

## Pendientes de RGB-21 (pausas)

- Resuelto el 2026-12-10: aviso en la app (`/notices` y contador «Avisos»). Seguimientos: los contadores de la barra lateral no se refrescan tras pausar o reanudar; nombre de test UTC en `test_overdue_notices.py`; anotar `roles` en `dependencies.py` con el puerto de `timing`. En producción no se ha visto aún un aviso con filas (no hay pausas vencidas).
- KPI «Proyectos activos» 3 frente a «5 de 5» en la tabla de la cartera (revisión en producción del 2026-12-10): confirmar la definición.
- Ruta para aprobar el entregable de salida de la fase 0 (para promover por la API sin SQL); unificar `Pause` de ejemplo y `ProjectPause`; pausa que cruza fases (RGB-20/22); «Proyectos activos» cuenta los proyectos en pausa.
- Desplegado el 2026-10-25: migración 007 y backend en Cloud Run.

## Pendientes de RGB-14

- Desplegado el 2026-10-25: migración `008_scoring.sql` y backend (`GET /api/settings/scoring` responde 200). Estudio ficticio sembrado el mismo día.
- Permisos por rol (RGB-2 y RGB-4): hoy cualquier rol puntúa y edita pesos y umbral.
- Un 422 del servidor en los pesos no nombra el criterio: el front marca los siete pesos (solo con el cliente validando antes se marca uno).
- Elegir tipología y escala a partir del scoring (RGB-16) y usar la recomendación en la ficha (RGB-17); la recomendación no cambia el estado del proyecto.
- Los roles de Escritor de tests, Desarrollador, Tester y verificación se ejecutaron en sesión única por frente; falta el veredicto independiente del Juez.

## Pendientes de RGB-2

- **RGB-2b (front):** hecha (ver arriba). Para pasar a `AUTH_MODE=supabase` hay que seguir el **orden de activación** de [despliegue](despliegue.md): front desplegado en `dev` → Google en Supabase y primer socio → front en `supabase` (variables `NEXT_PUBLIC_*`, exige redesplegar) → solo entonces Cloud Run en `AUTH_MODE=supabase`. Si se invierte, el front deja de funcionar.
- **Acciones de la persona responsable** (ver [despliegue](despliegue.md)): activar Google en Supabase con credenciales OAuth propias, probar la migración 010 con el rol `postgres` (puede necesitar el GRANT/REVOKE de `CREATE` que ya incluye; no verificado fuera de local), crear al primer socio con `bootstrap_member`.
- Microsoft queda pendiente (el servidor ya es independiente del proveedor).
- No verificado: Google real, `aal2` real de Supabase, claims reales y producción.
- Seguimientos: mismo correo en dos estudios, un trigger que limite `status` a `revoked`, reactivar revocados, 503 si falla el JWKS, `/docs` público, cualquier rol lista los miembros.
- Siguiente: RGB-2b (pantalla de acceso). RGB-4 ya está hecha.

## Pendientes de RGB-19

- 2026-12-10: probada en producción con PRY-2026-006 (queda como dato de prueba en fase 2). En Gobierno, Promotor, Dirección del proyecto y Responsable técnico son texto libre, no un selector de personas del equipo; hay que revisarlo con el PRD.

- Desplegado el 2026-10-25: RGB-17 y RGB-19 en Cloud Run (revisión `rgb-api-00006-r42`, sin migración).
- Tras un 409 o tras promover, la página queda desactualizada hasta recargar: siguen visibles «Guardar» y «Editar» (el servidor los rechaza) y «Cambios guardados» en los bloques.
- Resuelto en la revisión E3: el resumen de la ficha y el panel de promoción ya no repiten «Faltan por rellenar» y el porcentaje; solo queda el del panel. Promover un proyecto en pausa responde 422 `project_paused` (ya en RGB-9) y el front lo cubre con test.
- No verificado: roles reales (RGB-2 y RGB-4), producción y lector de pantalla real.
- Siguiente en el backlog: la épica E5 (brief manual y promoción a Anteproyecto) y RGB-2/RGB-4 (acceso con usuarios y roles) antes de dar acceso a más personas.

## Pendientes de RGB-17

- 2026-12-10, PR #118: el bloque Estado tiene el mismo criterio en la ficha editable y en la v1 («No registrado al congelar»), y las fechas salen en dd/mm/aaaa. Decisión: las etiquetas de origen («del scoring») solo se ven en la lectura, no al editar. Seguimiento del Juez: romper el ciclo de imports `projects → sheet → timing → projects` (`lib/samples.ts`).

- Última escritura gana, sin control de versión; Escape y Cancelar descartan el borrador sin avisar; cambiar de escala descarta las semanas editadas.
- Hay dos planes (el de la ficha y la línea base de `project_plans`) hasta que RGB-19 congele la ficha v1; `/plan` y `/plan-and-timing` siguen con la línea base.
- Seguimientos de 17a: límite de tiempo en la carga de la ficha, `dl`/`dt`/`dd` para etiqueta y valor, la cabecera de la página desborda con nombres largos sin espacios (previo), «Guardar» del entregable convive con los de cada bloque, 360 px.
- El semáforo lo rellenará el consumo de tiempos; RGB-19 no debe exigirlo. Falta añadir `.mcp.json` a `.gitignore`.
- Resuelto en la revisión E3: «Obligatorio · falta» sigue visible al editar, el resumen de completitud ya no se duplica y un bloque sin obligatorios y vacío se muestra como «Opcional», no «Completo».

## Pendientes de RGB-16

- 2026-12-10, tras la prueba en producción: `/scoring` sigue editable en una oportunidad descartada (selectores, «Guardar puntuación», escala); «Puntuado por» muestra un UUID en vez del nombre; `/phase/0` de un descartado no avisa del descarte. El mensaje de `ProjectDiscarded` queda con «..» si el motivo ya termina en punto; descartar y promover a la vez en dos pestañas no tiene bloqueo de fila. PRY-2026-005 queda en producción como dato de prueba descartado.

- Desplegado el 2026-10-25: migración `009_project_plans.sql` en Supabase y backend en Cloud Run (revisión `rgb-api-00005-9tj`). Estudio ficticio sembrado en producción (`Estudio de desarrollo`), así que las escrituras ya funcionan.
- «No perseguir» solo registra la decisión (heredado de RGB-9): la fase sigue en 0 y el panel vuelve a ofrecer «Promover». Decidir si descartar cierra la oportunidad (tarea aparte).
- Con el proyecto ya promovido, un rol sin autoridad recibe 409 en vez de 403 (ordenar con RGB-4).
- Tras promover, el formulario de scoring sigue visible hasta recargar (guardar daría 409).
- Cambiar de escala descarta en silencio las semanas editadas; `save_exit_content` sobrescribe un entregable de fase 0 existente.
- A 360 px la barra lateral fija desborda todo el shell (previo); con la API caída `/projects/[code]/scoring` responde 500 (previo).
- La ficha en borrador llega con RGB-17: hoy el contenido congelado lleva cliente, ubicación, tipología, escala y plan.
- Permisos por rol reales (RGB-2 y RGB-4).

## Pendientes de RGB-4

- **Desplegado el 2026-10-26** (PR #47 y siguientes): migraciones 010 y 011 en Supabase y backend en Cloud Run (revisión `rgb-api-00007-5tc`). Mientras `AUTH_MODE=dev`, nada cambia para el front.
- **Antes de `AUTH_MODE=supabase`:** asignar el equipo de cada proyecto (director de proyecto en los proyectos en fase 2 o 3, etc.); sin asignaciones nadie salvo socio y director promueve en fases 0 y 1, y nadie en las siguientes. No hay pantalla para asignar equipo (tarea de front aparte).
- **Cambia el comportamiento en fases 2 y 3:** promueve el director de proyecto **de ese proyecto** (decisión del 2026-10-26, según el PRD); socio y director ya no lo suplen.
- **RGB-4b (2026-10-26):** scoring, ajustes del plan y del scoring y alta de oportunidades ya consultan la política: puntuar y cambiar ajustes, solo socio y director (antes, cualquier rol); alta de oportunidades, socio, director y director de proyecto. Un rol sin permiso recibe 403 `no_authority`. Esos rechazos no se auditan.
- `APPROVE_DELIVERABLE` y `MANAGE_STUDY_MEMBERS` existen en la política pero los usarán RGB-36 y la gestión de miembros de RGB-2a (que mantiene su propia regla de invitación).
- Una persona con la cualificación pero sin la función en el proyecto no promueve: la cualificación solo la habilita para recibirla.
- Veredicto del Juez: aprobado (PR #118).

## Pendientes de RGB-18

- 2026-12-10, PR #118: «Probar con: La de la ficha» usa la referencia de la ficha real (vigente o v1). Seguimiento: con la API de la ficha caída, el botón desactivado dice «La ficha no tiene referencia catastral.» en vez del motivo real (`page.tsx:155`, `ReliefViewer.tsx:141`).

- RGB-24 (cliente del Catastro) debe llamar a `validate_cadastral_reference` antes de consultar.
- Resuelto en la revisión E3: la ficha valida y normaliza la referencia al guardar (antes aceptaba texto libre), el formulario de la ficha rechaza antes de enviar y el relieve muestra el mensaje de 14 + 6; las reglas viven en el kernel compartido `shared/domain/cadastral_reference.py`.
- Veredicto del Juez: pendiente.

## Pendientes de RGB-2b

- **Antes de activar:** probar con Supabase real Google, el alta del TOTP, `aal2` y el camino servidor autenticado (`/projects` leyendo el token de las cookies); aplicar la migración 010 en una rama de Supabase primero (`ALTER … OWNER` puede fallar con `postgres`).
- 401/403 en páginas del servidor sin traducir a pantallas: una persona revocada con sesión válida ve un instante la estructura y un error hasta que la cabecera la expulsa (la API no filtra datos). Una persona revocada no es expulsada al instante, sino en la siguiente carga.
- TOTP: cada visita a `/login/mfa` sin factor verificado crea un factor sin verificar, sin nombre y sin limpieza (posible `mfa_factor_name_conflict` real). Sin recuperación del factor perdido.
- `registerServerTokenProvider` (registro global del lector de cookies) funciona y falla cerrado, pero es una solución con pegas; alternativa: dividir `lib/api` en servidor y cliente.
- `getSession()` en el servidor escribe un aviso por render (solo reenvía el token; la API lo verifica). `isAsset` del proxy deja pasar rutas cuyo último segmento tenga extensión. La cookie de ayuda del doble factor puede caducar hasta una hora mal.
- Sin aviso al caer en `/login` por un 401. Volver a `dev` exige cambiar la variable en Vercel y redesplegar. Microsoft queda fuera (segundo botón más adelante).
- `.mcp.json` sigue sin seguir ni ignorar (añadirlo a `.gitignore`).

## Pendientes de RGB-4b

- **Cambia el comportamiento:** en `AUTH_MODE=supabase` (y en `dev` con otro rol) un arquitecto, líder técnico, colaborador de obra o administración ya no puede puntuar, cambiar ajustes ni dar de alta oportunidades. Con el usuario de desarrollo por defecto (socio) nada cambia.
- Los rechazos de estas tres acciones no quedan en el registro de auditoría.
- El front no oculta aún los botones a quien no tiene permiso (recibe el 403 y su mensaje).
- Veredicto del Juez: pendiente.

## Despliegue del 2026-10-26

Producción lleva ya RGB-2a/2b, RGB-4/4b y RGB-18: migraciones 010 y 011, backend `rgb-api-00007-5tc` y front en Vercel (`6a90af1`), todo en modo `dev` (sin acceso con usuarios). Detalle y vuelta atrás en [despliegue](despliegue.md). **Falta** (acciones de la persona responsable): activar Google en Supabase, crear al primer socio con `bootstrap_member` y encender el acceso en el orden indicado.

## Rendimiento (PERF-1, 2026-10-27)
Las acciones tardaban ≥ 1,2 s porque la API (`us-central1`) abría una conexión nueva a la base de datos (Irlanda) en cada petición. Pool de conexiones desplegado (`DB_POOL_MAX=4`): ~0,64 s en servidor. El resto es distancia API↔BD; pendiente decidir el traslado (Railway o región UE). Detalle en `docs/plans/PERF-1/`.

## RGB-2c · alta del doble factor (2026-11-01)
Primer contacto con Supabase real: Google, TOTP y `aal2` funcionan. El socio quedó bloqueado por dos fallos de `/login/mfa`: recargar dejaba un factor pendiente sin QR recuperable y el QR (SVG transparente) no se veía en tema oscuro. Arreglo: la pantalla retira los factores pendientes (los lee de `listFactors().all`, no de `totp`) antes de crear uno nuevo, muestra «Código de error» con el `code` de Supabase y pinta el QR sobre blanco. Sigue sin haber recuperación del segundo factor perdido. Plan: [plan-2c](plans/RGB-2/plan-2c.md).

## RGB-48 · Equipo del estudio (2026-11-01)
Sección «Equipo del estudio» en `/settings`: invitar por correo con rol y cualificaciones, ver el estado de cada persona (invitada, activa, acceso retirado) y retirar acceso con confirmación. Usa las rutas de RGB-2a, sin cambios de back; la persona invitada se activa al entrar con Google con ese correo. Veredicto del Juez: aprobado; 2096 tests de front; 29 pantallazos con el build y la API reales. Seguimiento menor: título visible del formulario, nombre accesible del foco tras retirar, 403 al listar con un rol sin permiso, desbordamiento a 320 px del shell. Plan: [plan](plans/RGB-48/plan.md) · [log](plans/RGB-48/implementation_log.md).

## RGB-49 · Equipo del proyecto (2026-11-01)
Pestaña «Equipo» en el proyecto (`/projects/[code]/team`): asignar y quitar funciones por proyecto (director de proyecto, líder técnico, arquitecto, colaborador de obra, firmante habilitado, dirección facultativa y sponsor) con las rutas de RGB-4, sin cambios de back. Probado de extremo a extremo: una persona sin autoridad global puede promover las fases 2 y 3 solo del proyecto donde es director de proyecto, y deja de poder al quitarla. Veredicto del Juez: aprobado; 2170 tests de front; 52 pantallazos. Seguimiento menor: recargar el equipo tras 404/409, título visible del formulario. Plan: [plan](plans/RGB-49/plan.md) · [log](plans/RGB-49/implementation_log.md).

## RGB-24 · Cliente del Catastro (2026-11-01)
`GET /api/cadastre/{reference}` consulta en servidor los datos no protegidos del Catastro (`Consulta_DNPRC` y `Consulta_CPMRC`, XML, sin certificado): dirección, municipio, provincia, clase, uso, año de construcción, superficies, unidades constructivas y coordenadas WGS84. Nunca titularidad: el modelo no la tiene y un test inyecta campos de titular en parser, gateway y base de datos. Caché de 30 días por referencia y estudio (`cadastral_cache`, migración 012, con RLS); la llamada externa se hace sin conexión de la base abierta. Errores: 422 (mensajes de RGB-18), 404 `cadastral_reference_not_found`, 503 `cadastre_unavailable` con la ruta manual. Probado con respuestas grabadas (calles ficticias); 2187 tests de back. Pendiente: conectar la pantalla de datos técnicos (hoy con datos de ejemplo) y guardar los datos en el modelo de dato técnico (RGB-28). Plan: [plan](plans/RGB-24/plan.md) · [log](plans/RGB-24/implementation_log.md).

## RGB-28 · Modelo de dato técnico (2026-11-01)
Contexto `technical_data`: catálogo de 26 datos (parcela, condiciones técnicas, planeamiento) con valor, origen, original, editado y verificado. Editar, restaurar, verificar, verificar todo y «volver a consultar» el Catastro (RGB-24): lo editado y lo manual se conservan, lo no editado se sustituye y pierde la verificación si cambia; si el Catastro falla no se toca nada. Todo queda en auditoría, también los rechazos. Solo en fase 2 y con autoridad vía `can(EDIT_DELIVERABLE)`: hoy solo el director de proyecto de ese proyecto (un socio puede asignarse esa función desde la pestaña «Equipo»). Rutas `/api/projects/{code}/technical-data…`; migración 013 con RLS; JSON de paridad del catálogo con el front. 2418 tests de back. Pendiente: conectar la pantalla de datos técnicos (RGB-29), congelar los datos al promover. Plan: [plan](plans/RGB-28/plan.md) · [log](plans/RGB-28/implementation_log.md).

## RGB-51 · Pantalla de datos técnicos conectada (2026-11-01)
El panel de datos técnicos de la fase 2 ya lee y guarda en el servidor (RGB-24 y RGB-28): editar, restaurar, verificar, «Marcar todo como verificado» y «Obtener datos técnicos» / volver a consultar el Catastro, con los errores reales (403 y 409 → solo lectura con el mensaje del servidor, 422 en la fila, 503 con ruta manual) y los mensajes de la referencia catastral de RGB-18. Se pinta lo que devuelve el servidor. Los proyectos de ejemplo `PRY-EJ-*` siguen con datos locales. Un dato verificado ya no se puede desmarcar (el servidor no lo permite). Veredicto del Juez: aprobado; 2302 tests de front; 46 pantallazos. Seguimientos: «Sin dato» en listas con valor da 422, `readOnly` en solo lectura, prueba de foco en navegador real, y verificar con una asignación real de director en modo `supabase`. Plan: [plan](plans/RGB-51/plan.md) · [log](plans/RGB-51/implementation_log.md).

## RGB-25 · Perímetro INSPIRE (2026-11-01, PR abierto)
`GET /api/cadastre/{reference}/plot` consulta el WFS INSPIRE del Catastro (sin certificado, siempre en EPSG:4326) y devuelve el polígono en GeoJSON, la superficie calculada con proyección UTM propia (parcela de prueba 4714805BC6841S0001FY: 2.905,99 m² frente a 2.908 oficial, 0,07 %), la diferencia con la superficie catastral (aviso si supera el 3 %), longitudes de lindes y centroide. Caché de 30 días por estudio (migración 014, con RLS), sin conexión de la base abierta durante la llamada externa y sin titularidad. 2565 tests de back. **Pendiente de cerrar:** mergear el PR, aplicar la migración 014 en producción y desplegar la API. Plan: [plan](plans/RGB-25/plan.md) · [log](plans/RGB-25/implementation_log.md).

## RGB-26 · Altitud, pendiente y producción fotovoltaica (2026-11-01; publicada el 2026-12-26, en revisión)
`GET /api/cadastre/{reference}/terrain` devuelve altitud en el centroide (Open-Meteo) y pendiente media con su categoría, calculada con el MDT de 5 m del IGN y el mismo cálculo que el visor 3D (`relief_slope.py`, port exacto de `relief-readings.ts` + `relief-api.ts`; reintento con lado 500 m si la parcela queda recortada y `null` si sigue recortada). `GET .../pv` mantiene la producción anual (PVGIS con inclinación óptima y 14 % de pérdidas). «Obtener datos técnicos» (`/refresh`) rellena `polygonPlotArea` (INSPIRE), `altitude` (Open-Meteo), `slope` y `slopeType` (`ign_relief`, con `slope` origen `ign` y `slopeType` `calculated`) y `pvProduction`; cada fuente falla por separado y, si falla INSPIRE, `ign_relief` también queda no disponible. Caché de 30 días por estudio (migraciones 015 y 016, con RLS). **Cierre:** migración `030_ign_slope_source.sql` amplía el CHECK de `technical_data.source` con `'ign'`; las filas antiguas `calculated` siguen siendo legibles, editables y congelables, con nota propia en la pantalla que invita a volver a consultar. **Probado en producción (2026-12-26, PRY-2026-001):** la pendiente pasa de 0 % «Llana» a 3,7 % «Suave», igual que en el visor 3D. **Seguimiento menor:** el subtítulo del bloque «Parcela» no nombra al IGN. Plan: [plan](plans/RGB-26/plan.md) · [log](plans/RGB-26/implementation_log.md).

## RGB-27 · Tablas técnicas normativas (2026-11-01, pendiente de revisión humana)
Tablas en JSON con fuente, documento, URL, versión, fecha, páginas y sha256 del PDF, y `status` por entrada (`ok` / `verify`), más funciones de dominio puro `climate_zone`, `seismic_acceleration`, `seismic_k`, `wind_zone` y `snow_zone` que devuelven `{value, source, table, status}` o `None`. Solo Barcelona (08) y Valencia (46): zona climática del CTE DB-HE (Anejo B), 510 entradas del Anejo 1 de la NCSE-02 (todas K = 1,0), y viento y nieve del DB-SE-AE, que en el documento vigente son **mapas** (figuras D.1 y E.2), leídos a nivel de provincia y marcados `verify`. **No está cableado** al botón «Obtener datos técnicos» ni a ninguna ruta, a propósito: hasta que una persona revise la transcripción, estos valores no llegan a un proyecto. Pendiente: revisión humana, el resto de provincias, y el cableado. Plan: [plan](plans/RGB-27/plan.md) · [log](plans/RGB-27/implementation_log.md).

## RGB-30 · Capacidad edificable (2026-11-01, PR abierto)
Función de dominio puro `compute_capacity` (Decimal, sin redondeo, igual que el front) y `GET /api/projects/{code}/capacity` de solo lectura: techo por edificabilidad, huella máxima, huella por plantas, techo máximo, condición que limita, cumplimiento de parcela mínima y porcentaje usado por lo existente, y la lista de datos que faltan. Caso del PRD (96 m², 1,5, 70 %, PB+2) → 144 m²t, limita la edificabilidad. 21 casos compartidos en JSON entre back y front (paridad con `capacity.ts`, que no cambió). Sin migración. Pendiente: conectar `CapacityPanel` a la ruta (hoy calcula en el cliente), la envolvente edificable con el retranqueo más restrictivo (v1.1) y decidir si el catálogo incorpora la superficie topográfica (hoy «Topográfico» usa la catastral). Plan: [plan](plans/RGB-30/plan.md) · [log](plans/RGB-30/implementation_log.md).

## RGB-31 · Alertas de cruce entre datos (2026-11-01, PR abierto)
`GET /api/projects/{code}/alerts` (solo lectura, abierta al estudio, sin escritura ni auditoría) evalúa cinco reglas puras sobre los datos técnicos vigentes: superficie catastral frente al polígono (> 3 %), uso catastral frente a tipología (tabla de incompatibilidades conservadora), construcción anterior a 1980, pendiente sobre el umbral (10 %) y municipio del Catastro frente a la ubicación de la ficha. Se recalculan en cada lectura (desaparecen al corregir el dato) y nunca cambian datos. Umbrales y tabla en `AlertConfig`, **marcados «para revisar con RGB»** en el log. Sin migración. 2991 tests de back. Pendiente: mostrar las alertas encima de los datos técnicos en el front y guardar la configuración por estudio. Plan: [plan](plans/RGB-31/plan.md) · [log](plans/RGB-31/implementation_log.md).

## RGB-32a · Brief y promoción a Anteproyecto, servidor (2026-11-01, PR abierto)
Contexto `briefing`: `GET/PUT /api/projects/{code}/brief` y `POST .../brief/promote`. El brief (necesidades, programa, condicionantes, presupuesto objetivo y plazo obligatorios; levantamiento topográfico y alineación opcionales; aprobación del cliente: pendiente / por correo / en reunión / con firma) vive en el entregable de la fase 2 (sin migración). Se promueve a Anteproyecto solo con los obligatorios completos, datos técnicos obtenidos y aprobación registrada; brief y fotografía de los 26 datos técnicos (con origen, original, editado y verificado; los no verificados quedan marcados) se congelan juntos como versión 1. El validador de la fase 2 también protege la ruta genérica de promoción. Solo el director de proyecto del proyecto edita y promueve; fase y autoridad como en RGB-19; carrera de 8 promociones: gana una y el resto recibe 409 auditado. 3253 tests de back. **Decisiones para revisar con RGB** en el log. Pendiente: la pantalla (RGB-32b). Plan: [plan](plans/RGB-32/plan.md) · [log](plans/RGB-32/implementation_log.md).

## RGB-32b · Pantalla del brief y promoción a Anteproyecto (2026-11-01, PR abierto)
En la fase 2 de un proyecto real, bajo los datos técnicos: formulario del brief (necesidades, programa, condicionantes, presupuesto objetivo y plazo obligatorios; levantamiento topográfico y alineación opcionales; aprobación del cliente), panel de promoción con los siete requisitos y la razón visible del botón, y, tras promover, el brief v1 congelado en solo lectura con la tabla de los datos técnicos (los no verificados señalados). Solo edita y promueve quien el servidor dice (director de proyecto del proyecto). Los `PRY-EJ-*` no llaman a la API. Veredicto del Juez: aprobado tras corregir el desbordamiento con textos largos; 2558 tests de front; 50 pantallazos. Seguimientos: proyecto en fase ≥ 3 sin versión congelada (tratar `phase > 2` como congelado), actualizar el panel de promoción tras «Obtener datos técnicos», limpiar avisos tras «Recargar» o promover, y repetir en navegador real el caso del texto largo. Plan: [plan](plans/RGB-32/plan-32b.md) · [log](plans/RGB-32/implementation_log.md).

## RGB-33 · Servicio de relieve (2026-11-01, PR abierto)
`GET /api/cadastre/{reference}/relief?margin=&max_side=` pide a la IDEE solo la ventana necesaria del MDT de 5 m (WCS `Elevacion4258_5`, formato `ArcGrid`, sin clave): ventana = parcela + margen (0, 10, 25, 50, 100 m), centrada en el centroide y marcada `clipped` si supera el lado máximo (100, 200, 300, 500 m); devuelve rejilla de alturas (norte→sur, `null` si no hay dato), límites, perímetro recortado a la ventana y si la parcela quedó cortada. Caché de 30 días por estudio (migración 016, con RLS), sin conexión de la base abierta durante la llamada externa. Criterio: parcela de 9 ha con lado 200 m → ventana de 200 × 200 m recortada. 3456 tests de back. **Seguimientos:** conectar el visor 3D (hoy con terreno sintético en `lib/relief.ts`; el log trae la tabla de equivalencias de nombres), y calcular la pendiente de RGB-26 sobre este MDT de 5 m (la malla de 90 m de Open-Meteo la exagera). Plan: [plan](plans/RGB-33/plan.md) · [log](plans/RGB-33/implementation_log.md).

## RGB-52 · Visor 3D conectado al servicio de relieve (2026-11-01, PR abierto)
El visor de la fase 3 de un proyecto real pide el relieve a `GET /api/cadastre/{reference}/relief` (RGB-33: MDT de 5 m del IGN por ventana recortada) en vez de generar un terreno sintético, con «Cargando relieve…», errores 422/404 junto a la referencia, 503/red/502 en un aviso con el resto de la pantalla intacto, carrera entre consultas resuelta, avisos de parcela cortada, celdas sin dato (estimadas con las vecinas) y perímetro ausente. Los `PRY-EJ-*` siguen con terreno sintético y sin llamadas. Las dimensiones en metros salen de la propia caja en grados (latitud media), no de los lados nominales UTM del servidor (que daban una escala ~3 % corta): el Juez rechazó la primera versión por eso. 2646 tests de front; 36 pantallazos (anteriores a la corrección de escala). Seguimientos: terreno anterior tras un error al reconsultar, texto impreciso de «Parcela mayor que la ventana», «Introduce los datos a mano» dentro del visor, desfase de media celda, y los pares claro/oscuro que faltan. Plan: [plan](plans/RGB-52/plan.md) · [log](plans/RGB-52/implementation_log.md).

## RGB-7 · Semillas de demostración ficticias (2026-11-01, rama `rgb-7/demo-seeds`, sin PR)
`python -m backend.app.shared.seed_demo` (o `bash scripts/seed-demo.sh`) siembra en local el «Estudio de demostración (ficticio)» (id propio `...de00`), 9 personas (`@example.com`, `active`, sin cuentas de Supabase) y 8 proyectos entre las fases 0 y 6, con una pausa en plazo y otra vencida y semáforo verde/ámbar/rojo. Usa los casos de uso reales como actor `seed`, en una transacción e idempotente. Se niega siempre (incluso con `--force`) con `ENVIRONMENT` no de desarrollo o hosts Supabase/pooler. Referencias catastrales `FICT…DEMO…ZZZZ`, válidas pero inexistentes. El test de arquitectura admite la siembra como segundo punto de composición. 3564 tests de back en verde. Plan: [plan](plans/RGB-7/plan.md) · [log](plans/RGB-7/implementation_log.md) · cómo entrar: [despliegue](despliegue.md).

## RGB-12a · «Por promover», servidor (2026-11-01, mergeado en #71)
`GET /api/to-promote` (solo lectura, abierta al estudio): una fila por proyecto con fase, entregable de salida, estado (`ready` / `in_progress` / `blocked`), motivo, quién promueve (Socio o director · Director de proyecto · Firmante habilitado · Dirección facultativa) y si la persona que consulta puede promover (`can`), más `ready_count` para la barra lateral. Listos primero, luego en curso y bloqueados, por antigüedad en la fase y código. «Listo» reutiliza los requisitos de cada fase (scoring, ficha 100 %, brief completo, entregable aprobado); «bloqueado» = pausa activa; se excluyen la fase 7 y los «no perseguir». 4 lecturas en bloque más 1 de funciones, sin N+1. Sin migración. 3670 tests de back. **Para revisar con RGB:** que un scoring «no perseguir» siga contando como listo, y si la fase 7 debe verse como «cerrado». Plan: [plan](plans/RGB-12/plan.md) · [log](plans/RGB-12/implementation_log.md).

## RGB-12b · Vista «Por promover» y contador de la barra lateral (2026-11-09, PR abierto)
`/to-promote` lee `GET /api/to-promote`: tabla con fase, entregable de salida, estado (chip con texto además de color), motivo, quién promueve y marca «Puedes promover» solo donde el servidor dice `can`; vacío, carga y error con «Reintentar». Solo lee: ningún botón promueve. Contador de listos en la barra lateral (oculto con 0 o ante un fallo; solo se pide con sesión o en modo dev). Veredicto del Juez: aprobado; 2736 tests de front (la suite completa tiene un fallo intermitente por carga en `TechnicalDataEditorConnected`, que pasa solo y en `main`); 6 pantallazos. Seguimientos menores: `role="status"` en «Cargando…» y pantallazos de vacío, error y móvil. Plan: [plan](plans/RGB-12/plan-12b.md) · [log](plans/RGB-12/implementation_log.md).

## RGB-51b · Seguimientos de datos técnicos (2026-11-09, PR abierto)
Front: aviso de fuentes no disponibles tras «Obtener datos técnicos» (`unavailable`: polígono INSPIRE, altitud y pendiente, producción fotovoltaica), panel de alertas de cruce de RGB-31 encima de los datos (gravedad en texto, mensaje, sugerencia y datos afectados; se recarga tras cada cambio y un fallo no bloquea) y capacidad edificable del servidor (`/capacity`) en los proyectos reales; los `PRY-EJ-*` siguen con cálculo local. Además `role="status"` en el «Cargando…» de «Por promover». El Juez rechazó una vez por una aserción debilitada (restaurada); 2815 tests de front; 10 pantallazos. Siguen pendientes `AlertConfig` por estudio y cablear las tablas de RGB-27. Plan: [plan](plans/RGB-51b/plan.md) · [log](plans/RGB-51b/implementation_log.md).


## RGB-55 · Una sola transacción por petición, piloto (2026-11-22, mergeado en #82 y desplegado el 2026-12-02)

`GET /api/projects/{code}` resuelve a la persona dentro de la transacción del endpoint: pasa de 12 a 5 viajes a la base. Los demás endpoints bajan de 12 a 9 por dos piezas compartidas: el estudio se fija en `resolve_member` y el pool comprueba la conexión solo si puede estar muerta. La RLS, las respuestas 401/403/404, la revocación inmediata y la auditoría de la activación no cambian. Pendiente: medir en producción (criterio: ≤ 120 ms) y migrar el resto de endpoints en otra tarea. [Plan](plans/RGB-55/plan.md) · [log](plans/RGB-55/implementation_log.md)

## RGB-56 · Elegir cuenta de Google al entrar (2026-12-02)
«Entrar con Google» pasa `prompt=select_account`: Google muestra siempre su selector de cuenta en vez de devolver a la persona sin preguntar (tras cerrar sesión se llegaba directo al segundo factor sin ver con qué cuenta). No cambian las pantallas propias, el TOTP ni el back. Veredicto del Juez: aprobado; 2842 tests de front; 6 pantallazos. Seguimientos: importar `AuthClient` desde `@supabase/supabase-js` en el test de integración (o declarar `@supabase/auth-js`) y actualizar Next (el build se corta a veces con `SecurityFatalError`). [Plan](plans/RGB-56/plan.md) · [log](plans/RGB-56/implementation_log.md)

## RGB-57 · Next.js 16.4.6 (2026-12-03)
`next` y `eslint-config-next` de 16.4.2 a 16.4.6 (solo cambian `next`, `eslint-config-next` y `@next/*` en el lockfile): quita los 7 avisos moderados de `npm audit` (caché de `use cache`, SVG en la optimización de imágenes, cabeceras en Edge, respuestas reenviadas) y el `SecurityFatalError` que cortaba el build. Sin cambios de código. Veredicto del Juez: aprobado; 2842 tests de front; 18 pantallazos. Seguimientos: probar login, cartera con datos y visor 3D en la vista previa de Vercel; no usar `npm update` (el `^` resolvería 16.5.0) hasta una tarea propia para 16.5. [Plan](plans/RGB-57/plan.md) · [log](plans/RGB-57/implementation_log.md)

## RGB-58 · Interruptor del segundo factor (2026-12-04, desplegado y **apagado** para demos)
Permite quitar de momento el TOTP del socio y volver a ponerlo sin rehacer nada: `MFA_REQUIRED` en la API y `NEXT_PUBLIC_MFA_REQUIRED` en el front. **Por defecto sigue encendido**: mergear no cambia nada; hay que fijar las dos variables y desplegar, primero la API y después el front para quitarlo, y al revés para volver a ponerlo ([pasos](despliegue.md)). No se borran la pantalla, los tests ni los factores. Riesgo aceptado mientras esté apagado: quien entre en la cuenta de Google de un socio tiene todos sus permisos. **Estado actual (2026-12-04): apagado en producción.**

- API: `MFA_REQUIRED=false`, revisión `rgb-api-00004-k9p`.
- Front: `NEXT_PUBLIC_MFA_REQUIRED=false` y redesplegado.

**Segunda revisión del Juez:** aprobado. Se ajustó que la API solo acepte `true`/`false`, igual que el front.

**Incidente al desplegar:**

- `opentelemetry-api` 1.46.0 rompió FastAPI y la API dio 500 un par de minutos.
- Se volvió a la revisión anterior y se fijó `opentelemetry-api<1.46` en el #87.
- Seguimiento: fijar las versiones exactas de la imagen.

**Pendiente:** confirmar con la cuenta de socio que se entra sin código.

[Plan](plans/RGB-58/plan.md) · [log](plans/RGB-58/implementation_log.md)

## Arreglos de la revisión del Tester (2026-12-05, PRs #90 a #95, mergeados)
El Tester dejó comentarios en seis tareas en revisión. Cada una se arregló con el flujo de siempre (tests rojos, desarrollo, Tester, Juez) y lleva en Notion un comentario con lo que cambió.

| Tarea | PR | Qué se arregló |
| --- | --- | --- |
| **RGB-5** · Auditoría | #94 | Migración `017_audit_hardening.sql`: la base fija `created_at = now()` en todo evento (nadie puede inventarse la fecha). Rol nuevo `rgb_api`, sin propiedad, que no puede apagar el disparador de inmutabilidad. **Activado en producción el 2026-12-05** (ver abajo). |
| **RGB-7** · Semillas | #90 | `npm --prefix frontend run seed` siembra la demo. RGB-59: el script comprueba el destino con `--check-only` antes de migrar. |
| **RGB-27** · Tablas técnicas | #92 | `climate_zone` devuelve `None` con una altitud no finita o no numérica, en vez de fallar. |
| **RGB-48** · Equipo del estudio | #95 | Invitar y retirar solo para socio y director; nadie puede retirarse a sí mismo (409 `cannot_revoke_self`, `is_self` en `GET /api/members`); foco accesible tras retirar; barra lateral plegable con botón «Menú» por debajo de `md`. |
| **RGB-49** · Equipo del proyecto | #93 | Aviso claro en la pestaña «Equipo» de los proyectos de ejemplo; «Asignar» y «Quitar» solo para quien tiene autoridad. |
| **RGB-53** · Invitar desde la cabecera | #91 | La lista del equipo se refresca al invitar; el botón solo lo ven socio y director; no se parte a 360 px. |

**RGB-5 en producción (activado el 2026-12-05)**, detalle en el [log](plans/RGB-5/implementation_log.md):
- Migración 017 aplicada con el Job `rgb-migrar` (15:37).
- La API se conecta como `rgb_api` con el secreto `database-url-api`; revisión `rgb-api-00008-w7q` con el 100 % del tráfico (el tráfico ya no está fijado a una revisión: sigue a la última). Después RGB-48 desplegó `rgb-api-00009-dkt` con el mismo secreto.
- `database-url` (propietario) queda solo para el Job de migraciones y para `bootstrap_member`, `seed_dev` y `seed_demo`.
- Comprobado: `rgb_api` no puede desactivar el disparador, y una escritura real (`PUT /api/settings/scoring`, 204) quedó en `audit_events` con la fecha de la base.
- Incidente: la primera versión del secreto llevaba la plantilla sin rellenar y la API no conectó durante unos minutos; se volvió a `rgb-api-00004-k9p` y se corrigió con una versión nueva del secreto.
- Vuelta atrás: `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00004-k9p=100`.

**Seguimientos**
- **RGB-59** (corregida 2026-12-05, pendiente de revisión): `scripts/seed-demo.sh` comprueba el destino con `seed_demo --check-only` antes de migrar; test de orden en `package-scripts.test.ts` y tests de CLI.
- 4 tests `test_row_level_security_is_forced_on_the_table` de `external_data` buscan la tabla en `pg_class` solo por nombre: fallan si dos ejecuciones comparten base.
- RGB-5: una tabla temporal `audit_events` podría tapar la real en una conexión del pool (anterior a este cambio).
- RGB-48: el panel del menú tapa el botón «Menú» y no retiene el foco con Tab; el arquitecto aún ve «Guardar» en plan y scoring.
- RGB-49: si falla `/api/me`, un socio ve la nota de permisos sin opción de reintentar.
- RGB-53: en modo supabase `/api/me` se pide dos veces por página.
- Salvo RGB-48, que se verificó en producción con sesión real de socio el 2026-12-05, nada de lo anterior se ha probado con una sesión real de Supabase.

## Segunda revisión del Tester (2026-12-05)
Un Tester de repositorio y otro de interfaz (Claude in Chrome y Chromium) repasaron las tareas en «En revisión» y luego los arreglos de los PRs #90 a #95. Cada hallazgo está en el hilo de la tarea en Notion (`[Tester]`, `[Re-test]`), escrito para que otro agente lo arregle.

**Pasadas a «Hecho»:** RGB-1, 3, 4, 20, 56 y 57 (primera revisión, sin hallazgos) y RGB-53 (arreglos verificados contra la API real local).

**API desplegada:** `rgb-api-00009-dkt` desde `main` (76d28b4, incluye el #95), sin migraciones nuevas (la 017 ya estaba) y conservando el secreto `database-url-api` (rol `rgb_api`). Health 200, 401 sin token y sin errores. Verificado con sesión real de socio: la fila propia de `/settings` muestra «—». Vuelta atrás: `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00008-w7q=100`.

| Tarea | Estado | Qué falta |
| --- | --- | --- |
| **RGB-5** · Auditoría | En revisión | Arreglo sólido (nadie inventa la fecha ni apaga el disparador; 3782 tests). **Media resuelta:** `docs/despliegue.md` ya usa `database-url-api` para la API y deja `database-url` para migraciones y semillas; el log y la página de Notion reflejan la activación en producción. |
| **RGB-7** · Semillas | En revisión | `npm run seed` funciona e idempotente. **Media resuelta:** el script comprueba el destino con `--check-only` antes de migrar (RGB-59). |
| **RGB-27** · Tablas técnicas | En revisión | Arreglo correcto. Falta la revisión humana de las tablas. Nota: un `Decimal` finito devuelve `None`; importará al cablearlo. |
| **RGB-48** · Equipo del estudio | En revisión | Los 4 arreglos funcionan y están desplegados. Baja: el director ve opciones de socio y administración (403 al usarlas, también en el diálogo de RGB-53); el panel del menú móvil tapa «Menú» y no retiene el foco. |
| **RGB-49** · Equipo del proyecto | En revisión | **Resuelto:** `canManageTeam` usa `is_self` y el director de proyecto ya ve los controles en modo dev. Queda baja: si falla `/api/me` no hay «Reintentar»; sin comprobar con sesión real. |
| **RGB-2** · Autenticación | En revisión | Sin hallazgos; falta entrar con una cuenta de Google real invitada y otra sin invitar. Por verificar en Supabase: si `anon`/`authenticated` pueden ejecutar `resolve_member` (SECURITY DEFINER) por `/rest/v1/rpc`. |
| **RGB-55** · Una transacción por petición | Hecho (2026-12-26) | Mediana de 117 ms en 37 peticiones reales (criterio ≤ 120 ms). |
| **RGB-58** · Interruptor del segundo factor | En revisión | Sin hallazgos; el socio entra solo con Google (`aal1`). Probado el 2026-12-26 con un socio que tiene TOTP configurado: Hecho. |

**Fuera de estas tareas:** el arquitecto ve «Guardar» en plan y scoring (403 al usarlo); 4 tests de RLS de las cachés de `external_data` fallan si el esquema `public` ya está migrado.

## Auditoría en vivo de RGB-8 (2026-12-05; desplegada y en «Hecho» el 2026-12-06)
La auditoría del 2026-12-03 vio que la cartera contaba 4 «Proyectos activos» sin que ninguno cumpliese el criterio (responsable, fase iniciada, próximo hito y semáforo) y que una oportunidad «no perseguir» también contaba.

- La regla es única: `activation_gaps` en el dominio de ciclo de vida (fase iniciada, responsable, próximo hito y semáforo). `Project.missing_for_activation()`, la cartera y el CHECK `active_requires_data` la comparten; la migración `018` añade `current_phase > 0` al CHECK sin editar la `004`.
- La fase 0 es una oportunidad (incluidas las descartadas) y nunca cuenta; un proyecto en pausa sigue contando si conserva esos datos.
- `GET /api/portfolio` devuelve `active` por proyecto y el resumen del front cuenta ese campo en vez de `rows.length`. Si la API no envía el campo, el front mantiene el recuento anterior (`project.active ?? true`).
- Tests: dominio de ciclo de vida y cartera, consultas y contrato de la ruta, migración con Postgres real, arquitectura (la cartera reutiliza la regla), mapeo y resumen del front.

**Para tener en cuenta:** ningún caso de uso escribe todavía responsable, próximo hito ni semáforo (`seed_demo._track` solo lo hace con la demo). Fuera de la demo, «Proyectos activos» marcará 0 en producción; es correcto según el PRD y no es un fallo.
- Despliegue (2026-12-06): PR #100 (`eb9bca2`); el Job `rgb-migrar` aplicó la `018` (ejecución `rgb-migrar-jwgbt`) y después se desplegó la API `rgb-api-00010-26j` (100 % del tráfico, con `database-url-api`). `/api/health` → 200, `/api/portfolio` sin token → 401 y sin errores en los registros. Vuelta atrás de la API: `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00009-dkt=100` (la `018` no hace falta deshacerla).

## Auditoría en vivo de RGB-9 (2026-12-06; desplegada y en «Hecho»)

La auditoría del 2026-12-03 vio que un proyecto en pausa se podía promover y que faltaba el botón «Retener». Arreglado en PR #102 (`9abc991`):

- La regla «un proyecto en pausa no se promueve» vive solo en `PromotionService` (`check_promotable`: fase final, autoridad y pausa, en ese orden). La ficha, el brief y el arranque del proyecto la llaman antes de escribir y auditan el rechazo (`project_paused`, 409). Sus DTOs ya no leen `paused`; un test de arquitectura lo protege.
- `HoldControl`: botón «Retener» con motivo obligatorio en la ficha y en el brief (`POST /api/projects/{code}/hold`). Retener no cambia de fase y «Promover» sigue disponible.
- Despliegue: API `rgb-api-00011-mr2` (sin migraciones) y Vercel. Vuelta atrás de la API: `gcloud run services update-traffic rgb-api --region europe-west1 --to-revisions rgb-api-00010-26j=100`.
- Comprobado en producción, solo lectura: «Retener» en la ficha (PRY-2026-004) y en el brief (PRY-2026-001), y el error de motivo vacío. La retención real y el bloqueo por pausa se verificaron en local con la demo y en los tests. Capturas en `docs/plans/RGB-9/screenshots/`.

## RGB-36 · Entregables con estados documentales, servidor (2026-12-16, PR #134)

Backend de los entregables de trabajo del proyecto (memoria, planos, informes), distintos del entregable de salida de
cada fase. Ciclo del PRD: borrador → en revisión → aprobado → emitido → subsanado → final, y borrador / en revisión /
aprobado / final → archivado.

- Migración `023_deliverables.sql` (la 017 ya estaba ocupada): `deliverables` (documento vivo) y
  `deliverable_versions` (copias inmutables de lo emitido), RLS forzada por estudio, `rgb_app` sin `DELETE`/`TRUNCATE`
  y sin `UPDATE` en las versiones (disparador `reject_alteration()` de la 004), CHECK de enlace `http`/`https` y de
  emitido con firmante y fecha. **Sin aplicar en Supabase.**
- Contexto nuevo `backend/app/deliverables/` (DDD, dominio Python puro): `Deliverable`/`DocumentStatus`/`Transition`,
  `allowed_transitions`, `permissions_for`, cuatro casos de uso (`create`, `edit`, `transition`, `list`), adaptador
  Postgres y rutas `GET/POST /api/projects/{code}/deliverables`, `PATCH /{id}` y `POST /{id}/transitions`. Errores
  `{detail:{code,message}}`: 404 `project_not_found`/`deliverable_not_found`, 403 `forbidden` (con `allowed`), 409
  `invalid_transition`/`deliverable_locked`, 422 `invalid_link`/`invalid_field`.
- Política: `APPROVE_DOCUMENT` solo para el líder técnico del proyecto y `ISSUE_DOCUMENT` solo para el firmante
  habilitado del proyecto; ni socio ni director suplen. El resto de actos documentales van con `EDIT_PROJECT` (equipo
  de RGB-35: socio, director, director de proyecto, líder técnico, arquitecto y colaborador de obra).
- Emitir guarda una copia inmutable de la versión y deja la fila bloqueada; subsanar abre la versión n+1 con los datos
  emitidos y limpia firma, aprobador, revisor y fecha. Cada transición y cada rechazo queda en auditoría con quién,
  qué, cuándo y versión. Ninguna acción de IA toca el estado.
- 222 tests nuevos; `pytest backend` **5046 en verde** con Postgres real y `ruff` limpio. Sin tocar Notion, sin
  desplegar y sin aplicar la migración.
- Decisiones a confirmar con RGB antes de desplegar: permisos documentales sin suplencias y número de migración
  (detalle en [plan](plans/RGB-36/plan.md) y [log](plans/RGB-36/implementation_log.md)). El front (pestaña
  «Entregables») va en otro PR.

- PR #88 (RGB-11, rama `rgb-11/pr-88`): puesta al día con `main` el 2026-12-18 sin mergear; cartera igual que `main` (fase 7 incluida, sin «Sin fecha»), OpenAPI oculto en producción y en Cloud Run salvo `RGB_ENV=staging`/`local`, y E2E de cartera con Postgres real (detalle en [log](plans/RGB-11/implementation_log.md)).
