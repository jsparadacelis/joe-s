# RGB-39 · Registro de implementación

Rama `rgb-39/backend`. Tarea **backend** de «Riesgos, incidencias y decisiones»: el contexto `risks` con el registro de
riesgos e incidencias (propuesto → abierto/descartado, abierto → cerrado, riesgo abierto → ocurrido con incidencia
enlazada), las propuestas desde las alertas de cruce de RGB-31, el registro inmutable de decisiones aprobadas, la
auditoría de cada cambio y rechazo, y las rutas bajo `/api/projects/{code}/risks` y `/decisions`. El front va en otro PR.

Los tests en rojo se escribieron antes de implementar (commit `6886af4`).

## Desarrollador

### Qué se hizo

**Base de datos** — `backend/migrations/025_risks_issues_decisions.sql`:

- `risks`: `kind` (`risk`/`issue`), `status` (`proposed`/`open`/`closed`/`dismissed`), `description` (no vacía,
  ≤ 2000), `impact` (`low`/`medium`/`high`), `owner_id`, `response` (≤ 2000), `review_on date`, `origin_alert`,
  `dismissal_reason` (≤ 1000), `from_risk_id` (`UNIQUE`), `version ≥ 1`, `created_at`/`updated_at`. CHECKs con nombre:
  una incidencia solo está abierta o cerrada; abierto y cerrado exigen propietario; descartado exige motivo;
  `from_risk_id` solo en incidencias. FKs compuestas por `study_id`: a `projects`, a `study_members (study_id, id)`
  (propietario) y a la propia `risks (study_id, id)` (riesgo de origen). Índice único parcial: un solo riesgo propuesto
  o abierto por `(project_id, origin_alert)`. `protect_study_table` y `REVOKE DELETE, TRUNCATE` a `rgb_app`.
- `decisions`: `summary` (≤ 2000), `decided_by` (≤ 200), `decided_on date`, `recorded_by`, `supersedes` (`UNIQUE`, FK
  `(study_id, supersedes)` → `decisions (study_id, id)` y CHECK `supersedes <> id`), `created_at`. FK compuesta a
  `projects`. `protect_study_table`, `REVOKE UPDATE, DELETE, TRUNCATE` y disparador `reject_alteration()` (el de la 004)
  `BEFORE UPDATE OR DELETE OR TRUNCATE ... FOR EACH STATEMENT`: ni el dueño la reescribe.
- El plan pedía añadir `UNIQUE (study_id, id)` a `study_members`, pero ya existe desde `011_project_members.sql`
  (`study_members_study_id_id_key`); volver a crearlo rompía la migración. La 025 solo lo cita en un comentario.

**Dominio** — `backend/app/risks/domain/` (Python puro; solo importa `shared.text`):

- `risk.py`: `RiskKind`, `RiskStatus`, `Impact`, `RiskTransition`, `AlertRef`, `RiskPermissions`, la tabla de
  transiciones por `(kind, status)`, `allowed_transitions`, `permissions_for` y el agregado `Risk` (`create`,
  `propose_from_alert`, `edit`, `accept`, `dismiss`, `close`, `occur`). Cada cambio sube la versión. También los
  validadores compartidos con las decisiones (`required_text`, `parse_date`, `optional_date`): fecha ISO estricta
  `AAAA-MM-DD`.
- `decision.py`: `DecisionRecord` (inmutable, sin métodos de edición) y `DecisionRecord.record`, que valida qué, quién y
  cuándo (no futura) y rechaza sustituir una decisión ya sustituida.
- `errors.py`: `RiskError` y los once errores del plan, con mensajes en español y `details()`.
- `ports.py`: `RiskProject`, `RiskRepository`, `DecisionRepository` y `ActiveAlerts`.

**Aplicación** — `backend/app/risks/application/`:

- `authority.py` (`edition`: `Action.EDIT_PROJECT` por la política central), `view.py` (`RiskView`, `RiskResult`,
  `DecisionView`, `DecisionResult`) y `trail.py` (entidades, instantánea de un riesgo y auditoría de rechazos, para no
  repetirlas en cada caso de uso).
- `create_risk.py`, `propose_risk_from_alert.py`, `edit_risk.py`, `transition_risk.py`, `list_risks.py`,
  `record_decision.py` y `list_decisions.py`. Los de escritura bloquean el proyecto (`FOR UPDATE`) y el riesgo, piden
  permiso a la política, auditan éxito y rechazo con versión y solo elevan proyecto, riesgo o decisión desconocidos.
- `occur` guarda la incidencia nueva, completa `issue_id` en el riesgo cerrado y deja dos eventos: `occur` en el riesgo
  (con `issue_id`) y `create` en la incidencia (con `from_risk_id`).

**Infraestructura y API**:

- `infrastructure/postgres_risks.py` (`issue_id` se lee con un `LEFT JOIN` sobre `from_risk_id`; `FOR UPDATE OF r`),
  `infrastructure/postgres_decisions.py` (`superseded_by` igual, sobre `supersedes`) e `infrastructure/ids.py` (un id que
  no es uuid no encuentra nada, en vez de dar un error de la base).
- `infrastructure/technical_data_alerts.py`: `TechnicalDataAlerts(conn)` recalcula las alertas de RGB-31 con las mismas
  reglas que `GET /alerts`. Para no duplicar la evaluación, `technical_data/application/get_alerts.py` expone
  `sheet_alerts(sheet, facts, config)`, que ahora usa también `GetAlerts` (sin cambio de comportamiento).
- `api/risk_routes.py` (GET, POST, `POST /from-alert`, PATCH y `POST /{id}/transitions`), `api/decision_routes.py` (GET
  y POST; sin PATCH/PUT/DELETE), siete unidades de trabajo en `api/dependencies.py` y los dos routers en `api/main.py`.

### Decisiones

- **Bloqueo de decisiones:** `PostgresDecisions.get(lock=True)` no toma `FOR UPDATE`: Postgres lo exige con privilegio
  `UPDATE`, que `rgb_app` no tiene sobre `decisions`. Los escritores ya se serializan con el bloqueo del proyecto y la
  base mantiene `supersedes` único, así que una doble sustitución concurrente acaba en `UniqueViolation`, nunca en dos
  sustituciones.
- **Alertas sin el adaptador de datos técnicos:** el test de arquitectura de RGB-27/30 solo deja importar
  `postgres_technical_data` a `api/dependencies.py`, y el test de RGB-39 fija `TechnicalDataAlerts(conn)`. Por eso el
  adaptador lee las filas de `technical_data` con su propia consulta (la misma que `PostgresTechnicalData.load`) y usa
  `PostgresProjectFacts` para la ficha. La regla de las alertas no se duplica: es `sheet_alerts`.
- **Orden de comprobaciones en las transiciones:** primero si la transición existe para ese estado (`invalid_transition`)
  y después el permiso, como en RGB-36.
- **Validación en el dominio:** la propuesta copia el mensaje y la sugerencia de la alerta (recortados a 2000) y no
  pasa por `required_text`, porque viene del servidor, no de la persona.
- **Fecha «hoy» de las decisiones:** `RecordDecision` usa la fecha UTC por defecto, como `PauseService`; la imagen
  `python:3.11-slim` no trae `tzdata` para `Europe/Madrid`. Ver dudas.

### Tests corregidos (justificación)

- `backend/tests/risks/infrastructure/test_postgres_risks.py`: el auxiliar `raw(owner_id, **changes)` recibía
  `owner_id` como posicional y también dentro de `changes` en los casos `{"status": "open", "owner_id": None}` y
  `{"status": "closed", "owner_id": None}`, así que fallaba con `TypeError` antes de llegar a la base y no probaba los
  CHECKs de propietario. Se renombra el parámetro a `owner` (todas las llamadas son posicionales) para que `changes`
  pueda sobrescribir `owner_id`. No se debilita: ahora esos dos casos comprueban de verdad el `CheckViolation`.

### Verificación

- `ruff check backend` y `ruff format --check backend` (0.17.7): sin avisos.
- `pytest backend` completo con `DATABASE_URL` al Postgres de `staging-db-1` (puerto 54329): **5324 passed**, 0 fallos
  (24 min, sin fallos de concurrencia con el otro agente). Sin base: 4027 passed y 1297 deseleccionados (integración).

### Dudas

1. **Fecha de una decisión en UTC:** entre las 00:00 y la 01:00/02:00 (hora de Madrid) una decisión tomada «hoy» se
   rechaza como futura. Si importa, hay que añadir `tzdata` a la imagen y usar `Europe/Madrid`, o tolerar un día.
2. Las del plan siguen abiertas (permisos de aceptar/descartar, impacto sin probabilidad, sin reabrir).

## Front · Desarrollador

Rama `rgb-39/front`. Parte de los tests en rojo del Escritor de tests (`69c3977`).

### Qué se hizo
- `frontend/lib/risks.ts`: tipos del contrato, cliente HTTP con comprobación de forma (`invalid_risks_response`,
  `invalid_decisions_response`), etiquetas, `validActions`, motivos (`ACTION_REASONS`, `EDIT_REASON`,
  `OWNER_REQUIRED_TO_ACCEPT`, `lockReason`, `supersedeReason`), `ownerLabel`, validación espejo del servidor y la API
  simulada de los `PRY-EJ-*` (`createSampleRisksApi`, `risksApiFor`): PRY-EJ-001 con todos los estados, dos alertas
  (una ya propuesta) y una cadena de tres decisiones; PRY-EJ-002 de solo lectura (403 al escribir); el resto vacíos.
- `frontend/components/risks/`: `RisksScreen` (contenedor y estado), `RiskTable`, `RiskDetail` (con el formulario de
  edición y las confirmaciones de Descartar, Cerrar y Ha ocurrido), `NewRiskForm`, `ActiveAlerts`, `DecisionsRegister`
  y `fields.tsx` (campo con etiqueta y error, campos comunes de riesgo, `placeError` e `isRepeatClick`).
- `frontend/app/projects/[code]/risks/page.tsx`: página servidor; carga riesgos, decisiones, miembros y alertas con
  `Promise.allSettled` (riesgos o decisiones fallidos: aviso; miembros fallidos: lista vacía; alertas fallidas: `null`).
- `ProjectTabs`: pestaña «Riesgos» y la fila con `overflow-x-auto` (`w-max min-w-full`, pestañas `whitespace-nowrap`).

### Decisiones
- Los avisos de éxito y error van dentro del formulario que los provoca (los tests los buscan con `within(form)`);
  los de las transiciones, en el detalle. El aviso «Decisión registrada» vive en el registro porque el formulario se
  vuelve a montar en blanco tras cada registro.
- Tras registrar una decisión el registro se actualiza en local con la respuesta (la nueva queda vigente y la
  sustituida pasa a «Sustituida» sin poder sustituirse); no se vuelve a leer `listDecisions`.
- «Ha ocurrido» sí vuelve a leer la lista (`api.list`) para traer la incidencia nueva; si falla, queda el riesgo
  cerrado y la incidencia aparece en la siguiente carga.
- Mientras se confirma una acción (Descartar, Cerrar, Ha ocurrido) los botones de acción se sustituyen por el grupo de
  confirmación, para que no haya dos caminos a la vez.
- El propietario actual que ya no se puede elegir (acceso retirado o desconocido) sigue apareciendo como opción en la
  edición, para no vaciar el campo sin querer.

### Tests corregidos (justificación)
- Ninguno.

### Verificación
- `npm run lint`: sin errores (2 avisos previos en `__tests__/lib/auth.test.ts`, ajenos a esta tarea).
- `npm run typecheck`: limpio, con `@playwright/test`, `playwright` y `playwright-core` enlazados temporalmente desde
  el worktree `staging` (enlaces borrados al terminar).
- `npm test`: 165 suites, 3721 tests en verde (incluidos los 6 archivos de RGB-39).

### Dudas
- `today` de la pantalla se calcula en el cliente con la fecha local si la página no lo pasa; en un despliegue con el
  servidor en otra zona horaria, el valor por defecto de «Fecha de la decisión» puede diferir un día cerca de la
  medianoche (el servidor tiene la última palabra).
