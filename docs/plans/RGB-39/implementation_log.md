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

## Front · Tester

Rama `rgb-39/front`, rebasada sobre `origin/main` (con la pestaña «Entregables» de RGB-36). Build de producción real
(`npx next build --webpack` + `npx next start -p 3039`, sin tocar el 3000), sin backend: los `PRY-EJ-*` responden con
la API simulada de `lib/risks.ts`. Navegador: Chromium 1248 de Playwright (`playwright-core`) a 1280 × 900 y a 320 px.
El tema se fija con `localStorage['rgb-theme']`, y en cada pasada se comprueba `data-theme`.

### Rebase

- Conflictos en `ProjectTabs.tsx` y `ProjectTabs.test.tsx`. Se conservan las dos pestañas, en este orden: «Fase y
  promoción», «Plan y tiempos», «Equipo», «Entregables» y «Riesgos». La barra mantiene `overflow-x-auto`.
- El test de orden exige las cuatro primeras en su sitio y «Riesgos» después de «Entregables», sin fijar su índice,
  porque otra rama meterá «Cambios» entre ambas. El test de axe recorre también `/deliverables` y `/risks`, «Riesgos
  no activo» incluye `/deliverables` y el test duplicado de `overflow-x-auto` se queda en uno.
- Tests afectados en verde tras el rebase: 5 suites, 145 tests.

### Comandos y resultados

- `npm run lint`: **0 errores**. Quedan los 2 avisos de siempre en `__tests__/lib/auth.test.ts` (`_omit`).
- `npm run typecheck`: limpio. El `node_modules` compartido no trae `@playwright/test`, así que se enlazaron
  temporalmente `@playwright/test`, `playwright` y `playwright-core` en `<worktree>/node_modules`, desde el worktree
  `staging`. Los enlaces se borraron al terminar.
- `npm test`: **168 suites, 3819 tests en verde**: 3808 tras el rebase y 11 nuevos del Tester.
- `npx next build --webpack`: compila, con `ƒ /projects/[code]/risks` en la lista de rutas. Se repitió tras cada
  arreglo.
- Consola del navegador: solo lo que ya salía en el shell sin backend (`favicon.ico` 404 y las llamadas rechazadas a
  `localhost:8000`). La pestaña no hace ninguna petición de riesgos, decisiones, miembros ni alertas a la red con los
  `PRY-EJ`.

### Criterios verificados (build real)

- **Pestaña:** «Riesgos» es la quinta, después de «Entregables», con `aria-current` solo en `/projects/[code]/risks`. ✔
- **Lista:** se muestran tipo, descripción (botón), impacto, propietario (correo o «Sin propietario»), revisión
  (dd/mm/aaaa o «—») y estado en texto: Propuesto, Abierto, Cerrado y Descartado. Con `PRY-EJ-003` sale el mensaje de
  lista vacía, tanto en riesgos como en decisiones. ✔
- **Crear:** vacío da «La descripción es obligatoria.» y «El propietario es obligatorio.», con `aria-invalid` y el foco
  en el primer campo. Una descripción de 2000 caracteres se acepta y una de 2001 da «Admite como máximo 2000
  caracteres.». En `PRY-EJ-002` el 403 sale en el aviso `role="alert"` con el mensaje del servidor. ✔
- **Detalle:** estado y versión, edición solo con `can_edit`, el motivo del descarte, el bloqueo de cerrado o
  descartado con su motivo, y «Ver la incidencia enlazada» / «Ver el riesgo de origen» (`RSK-EJ-005`/`006`). ✔
- **Aceptar sin propietario:** queda desactivado con «Asigna un propietario antes de aceptarlo.» (`aria-describedby`).
  Al guardar el propietario se habilita y, al aceptar, pasa a v3 · Abierto. ✔
- **Descartar:** el motivo vacío o solo con espacios da «El motivo es obligatorio.» y no llama a la API. Con motivo
  queda descartado, bloqueado y con el motivo a la vista. ✔
- **Cerrar y «Ha ocurrido»:** piden confirmación. «Ha ocurrido» relee la lista: el riesgo pasa a Cerrado y aparece la
  incidencia enlazada nueva (una sola). ✔
- **Doble clic:** en Aceptar, Confirmar descarte, «Ha ocurrido» + Confirmar, Cerrar + Confirmar cierre, Proponer
  riesgo y Sustituir se ejecuta una sola acción. ✔ En «Registrar», «Guardar cambios» y «Registrar decisión» también,
  tras el fallo 2.
- **Proponer desde una alerta:** el riesgo nace Propuesto y se abre su detalle. Con un riesgo propuesto o abierto, la
  alerta queda desactivada con «Ya hay un riesgo propuesto o abierto para esta alerta.». Si el riesgo de la alerta se
  descartó, se puede volver a proponer. Nada se acepta solo. ✔
- **Solo lectura (`PRY-EJ-002`):** sin formulario de edición y con «Solo el equipo que edita el proyecto puede
  modificar…». Las acciones están desactivadas con su motivo, crear da 403 en el aviso y «Sustituir» está desactivado
  con «Solo el equipo que edita el proyecto puede sustituir decisiones.». ✔
- **Decisiones:** la cadena DEC-EJ-001 → 002 → 003 se muestra con «Sustituye a «…»» y «Sustituida por «…»», Vigente o
  Sustituida, y «Sustituir» desactivado en las sustituidas con su motivo. Al sustituir, el formulario pasa a
  «Sustituir decisión» con la de origen visible y el foco en «Qué se decidió». Una fecha futura da «La fecha de la
  decisión no puede ser futura.». Tras registrar, la antigua pasa a Sustituida y la nueva queda Vigente. ✔
- **Teclado y foco:** todo es alcanzable con Tab y el foco es visible. Al abrir un elemento el foco va al detalle. ✔
  (tras el fallo 1)
- **Textos largos:** con una descripción de 2000 caracteres sin espacios, un «Qué se decidió» de 2000 y un «Quién» de
  200, el documento mide 1280 de ancho a 1280 px y 320 a 320 px. El título del detalle se parte dentro de su caja. ✔
- **320 px:** la página no se desplaza en horizontal; las tablas y las pestañas se desplazan dentro de su caja. ✔ (tras
  el fallo 3)
- **Claro y oscuro:** tokens de tema en todos los estados (ver los pantallazos). ✔

### Fallos encontrados (todos con un test en rojo antes del arreglo)

1. **El foco caía a `<body>` cuando desaparecía el control que lo tenía.** Pasaba al pulsar Descartar, Cerrar o «Ha
   ocurrido» (los botones se sustituyen por la confirmación), al cancelar, al terminar una transición (la confirmación
   se desmonta), al proponer desde una alerta (el botón se desactiva) y al cancelar una sustitución. Para quien usa el
   teclado suponía volver a empezar desde el principio de la página.
   - Arreglo en `RiskDetail`: al abrir la confirmación, el foco va al motivo (Descartar) o al botón de confirmar
     (Cerrar o «Ha ocurrido»). Cancelar y Escape cierran la confirmación y devuelven el foco a la acción de origen,
     como «Emitir» en RGB-36. Tras la transición, el foco va al aviso «Registro actualizado», o al aviso de error si
     falla.
   - Proponer abre el detalle del riesgo nuevo y le pasa el foco, igual que al abrirlo desde la tabla.
   - «Cancelar sustitución» devuelve el foco al «Sustituir» de esa decisión.
   - Tests: ««Descartar» moves the focus to the reason…», ««Cerrar» moves the focus to its confirmation and Escape
     closes it…», ««Ha ocurrido» moves the focus to «Confirmar»», «after a transition the focus goes to the notice…»,
     «a failed transition moves the focus to the alert» y «proposing from an alert moves the focus to the detail…»
     (`RisksScreen.test.tsx`), y ««Cancelar sustitución» brings the focus back…» (`DecisionsRegister.test.tsx`).
2. **El doble clic en un botón de envío reenviaba el formulario.** La API simulada responde enseguida (y un servidor
   rápido también), así que el segundo clic llegaba con la petición ya terminada. En «Registrar» enviaba el formulario
   recién vaciado: el aviso «Registro creado» desaparecía y salían «La descripción es obligatoria.» y «El propietario
   es obligatorio.». En «Guardar cambios», «Cambios guardados» pasaba a «No hay cambios que guardar». En «Registrar
   decisión», el formulario nuevo salía con «Indica qué se decidió.».
   - Arreglo: `ignoreRepeatSubmit` en `fields.tsx` hace `preventDefault` en el segundo clic (`detail >= 2`) de los
     tres botones de envío. Con el teclado el valor es 0, así que no le afecta.
   - Tests: «the second click of a double click on «Registrar» / «Guardar cambios» …» y «…on «Registrar decisión»
     does not send the blank form».
3. **A 320 px la columna «Quién» de las decisiones se partía letra a letra** («Cli/te/(ej/mp…»). Tenía
   `wrap-anywhere` sin ancho mínimo.
   - Arreglo: `block min-w-32` en la celda; la tabla se desplaza dentro de su panel, como en RGB-36.
   - Test: ««Quién» keeps a minimum width…». jsdom no mide, así que el test fija la clase; el efecto se midió en el
     build.

Observaciones sin arreglar (no son criterios):
- A 1280 px el correo del propietario se parte dentro de la palabra («arquitecta@ejemplo.e / xample»), porque la
  columna lleva `wrap-anywhere`. Se lee bien.
- El campo de fecha del Chromium headless muestra «mm/dd/yyyy» aunque se lance con `--lang=es-ES`: es el navegador
  de pruebas. En un navegador en español sale dd/mm/aaaa.
- Tras crear, el foco se queda en «Registrar» (el aviso «Registro creado» se anuncia con `role="status"`). Es útil
  para registrar varios seguidos, así que se deja así.

### Pantallazos (`docs/plans/RGB-39/screenshots/`, build real, datos ficticios, claro y oscuro)

- `front-01-list-{light,dark}.png`: la pestaña con la lista de riesgos e incidencias en todos los estados.
- `front-02-create-error-{light,dark}.png`: «Nuevo riesgo o incidencia» con los errores de validación junto a cada
  campo.
- `front-03-detail-actions-{light,dark}.png`: detalle de una propuesta sin propietario, con «Aceptar» desactivado y
  su motivo, y «Descartar» habilitado.
- `front-04-dismiss-reason-{light,dark}.png`: «Descartar el riesgo propuesto» con el motivo escrito.
- `front-05-dismissed-{light,dark}.png`: el riesgo ya descartado, bloqueado y con su motivo.
- `front-06-alerts-propose-{light,dark}.png`: alertas activas, una con «Proponer riesgo» y otra ya propuesta, con el
  botón desactivado y el motivo.
- `front-07-occurred-linked-{light,dark}.png`: un riesgo ocurrido, cerrado, con «Ver la incidencia enlazada».
- `front-08-decisions-chain-{light,dark}.png`: el registro de decisiones con la cadena y el formulario «Sustituir
  decisión» abierto.
- `front-09-read-only-{light,dark}.png`: `PRY-EJ-002` en solo lectura, con las acciones desactivadas y su motivo.
- `front-10-320px-{light,dark}.png`: la pestaña completa a 320 px.

## Front · Juez

**Veredicto: APROBADO.**

### Contrato (contra `backend/app/api/risk_routes.py` y `decision_routes.py`)
- Rutas y métodos coinciden: `GET`/`POST .../risks`, `POST .../risks/from-alert` con `{alert_code}`,
  `PATCH .../risks/{id}`, `POST .../risks/{id}/transitions` con `{action, reason?}`, `GET`/`POST .../decisions` con
  `{summary, decided_by, decided_on, supersedes?}`.
- Forma de la respuesta idéntica a `_risk_json` y `_decision_json`, incluidos `permissions.can_edit`/`actions` y
  `permissions.can_supersede`; el cliente la comprueba (`invalid_*_response`).
- Acciones por estado iguales a `_TRANSITIONS` del dominio. Límites espejo (2000, 1000, 200). El 422 con `field`
  (`InvalidField.details`) va junto al campo; el 403, 404, 409 y el 422 sin campo van a `role="alert"`.

### Criterios
- Todos los de la sección «Front» del plan están cubiertos por tests y verificados por el Tester en el build:
  lista, crear, detalle, acciones con motivo (`aria-describedby`), Aceptar sin propietario, Descartar con motivo,
  confirmación de Cerrar y «Ha ocurrido» (relee la lista), proponer desde alerta sin acción automática, registro de
  decisiones solo de inserción con cadena y sustitución, avisos, solo lectura en `PRY-EJ-002` y simulación sin red.

### Tests
- No se han debilitado. El cambio en `ProjectTabs.test.tsx` sustituye la igualdad exacta de cuatro enlaces por:
  las cuatro primeras en su orden, «Riesgos» una sola vez y después de «Entregables». Está justificado, porque otra
  rama mete «Cambios» entre ambas. Además, se añaden tests de `href`, de `aria-current` y de axe en `/risks`.
- Los tests prueban comportamiento por roles y textos (`within`, foco, llamadas a la API simulada), no detalles de
  implementación. Los de 320 px fijan clases porque jsdom no mide; el efecto se midió en el build.

### Reglas
- Código, identificadores y nombres de tests en inglés; interfaz en español.
- Solo tokens de tema: no hay colores sueltos en `components/risks/` ni en la página.
- Accesibilidad: etiquetas reales, `aria-invalid`/`aria-describedby`, foco visible, axe sin violaciones.
- Datos ficticios (`*@ejemplo.example`, «(ejemplo)», `PRY-EJ-*`).

### Arreglos del Tester y prueba de mutación
- Foco: confirmación, Cancelar/Escape, aviso tras la transición, alerta en error, detalle al proponer y «Cancelar
  sustitución». Doble clic en los envíos: `ignoreRepeatSubmit`. 320 px: `min-w-32` en «Quién».
- Mutaciones (restauradas después):
  - `ignoreRepeatSubmit` sin efecto: 3 tests en rojo.
  - Cancelar sin devolver el foco en `RiskDetail`: 2 en rojo.
  - Sin `min-w-32`: 1 en rojo.

### Pantallazos
- Los 20 `front-*` existen, en claro y oscuro, salen del build real con datos ficticios y corresponden a lo descrito
  (el de 320 px, sin desplazamiento horizontal de la página).

### Comandos
- `npm run lint`: 0 errores (los 2 avisos previos de `auth.test.ts`).
- `npm run typecheck`: limpio, con `@playwright/test`, `playwright` y `playwright-core` enlazados temporalmente en
  `<worktree>/node_modules` desde `staging/frontend/node_modules` (borrados después).
- `npm test -- risks ProjectTabs`: 5 suites y 156 tests en verde.

### Observaciones no bloqueantes
- Tras crear un riesgo se abre su detalle, pero el foco se queda en «Registrar». Es una decisión documentada del
  Tester, y el aviso se anuncia.
- `today` se calcula en el cliente cuando la página no lo pasa; cerca de la medianoche puede variar un día y el
  servidor decide.

## Arreglo: fechas en hora de Madrid (UTC → Europe/Madrid)

Cierra la duda 1 de la sección «Decisiones» del backend (la fecha de una decisión se calculaba en UTC y entre las
00:00 y las 01:00/02:00 de Madrid rechazaba como futura una decisión de «hoy»). El «hoy» civil de toda la aplicación
pasa a ser el día del calendario en `Europe/Madrid`; los instantes de reloj, la auditoría y las marcas de tiempo
siguen en UTC.

### Backend

- `backend/app/shared/clock.py` (nuevo): `STUDIO_TIMEZONE = ZoneInfo("Europe/Madrid")` y
  `studio_today(moment: datetime | None = None) -> date`, que convierte el instante a Madrid y devuelve su fecha. Sin
  argumento usa `datetime.now(timezone.utc)`; un `datetime` naive se interpreta como UTC.
- `backend/requirements.txt`: se fija `tzdata==2026.6`, porque la imagen `python:3.11-slim` no trae la base de zonas
  horarias del sistema.
- Usos civiles de «hoy» conectados a `studio_today`:
  - `risks/application/record_decision.py`: el reloj por defecto de `RecordDecision` es `studio_today` (antes
    `datetime.now(timezone.utc).date()`).
  - `timing/application/pause_service.py`: `_today()` es `studio_today(self._clock())`.
  - `timing/domain/traffic_light.py`: `clock_day(moment)` devuelve el día de Madrid (antes UTC). Es la fuente única
    de `as_of` del portfolio, del consumo semanal/tiempos, de las alertas de vencimiento y de la cola de promoción.
  - `to_promote/application/queue.py`: la cola juzga las pausas con `studio_today(self._clock())`.
  - `opportunity/application/create_opportunity.py`: el año del código `PRY-AAAA-NNN` sale del año de Madrid.
  - `portfolio/domain/project.py`: `days_since` cuenta días civiles de Madrid.
  - `shared/seed_demo.py`: las fechas civiles de la semilla salen de `studio_today(now)`.
- Revisado con grep el resto de `datetime.now(timezone.utc)`: son instantes de reloj, auditoría, `queried_at` o
  TTL, y se quedan en UTC.

### Frontend

- `frontend/lib/today.ts` (nuevo): `todayIsoDate(now: Date = new Date())` formatea la fecha local del navegador como
  `yyyy-mm-dd` con `getFullYear/getMonth/getDate` (no `toISOString()`). Se reexporta desde `lib/next-milestone.ts`
  para no romper a sus consumidores.
- `frontend/lib/pauses.ts`: `validatePause(draft, today = todayIsoDate())` valida contra el día local; se elimina
  `todayUtc()`.
- `frontend/components/timing/PauseManager.tsx`: el mínimo del campo de fecha y la validación por defecto usan
  `todayIsoDate()` (antes `todayUtc()`).
- `frontend/components/portfolio/PortfolioView.tsx`: si no recibe `today` ni `asOf`, el respaldo es
  `todayIsoDate()` (antes `new Date().toISOString().slice(0, 10)`).

### Tests (rojo → verde)

- Backend nuevos:
  - `backend/tests/shared/test_clock.py`: reloj fijo `2026-03-29T23:30Z` → `2026-03-30` (horario de verano), caso de
    invierno `2026-01-15T23:30Z` → `2026-01-16`, antes de medianoche y `datetime` naive.
  - `test_pause_service.py`: el día esperado se juzga con el día de Madrid del reloj inyectado (D/L).
  - `test_decision_use_cases.py`: el `today` por defecto de `RecordDecision` es el día de Madrid (reloj congelado).
- Backend existentes corregidos (antes fijaban el comportamiento UTC; no se debilitan, se les da el valor correcto):
  - `test_traffic_light.py`: `clock_day` y el día de entrada de fase pasan a esperar el día de Madrid; se añaden casos
    explícitos de 23:30 UTC (ya es el día siguiente) y de otra zona convertida a Madrid.
  - `test_queries.py`: `as_of` y el reloj cerca de medianoche esperan el día de Madrid.
  - `test_project.py`: `days_since` cuenta días civiles de Madrid.
  - `test_to_promote/application/test_queue.py`: pausa vencida a las 23:30 UTC del día anterior.
  - `test_create_opportunity.py`: el año del código cambia en Nochevieja a las 23:30 UTC (Madrid ya es el año nuevo).
  - `test_overdue_notices.py`: `TODAY` es el día de Madrid del reloj fijo; se quita el `.astimezone()` dependiente
    de la zona de la máquina y se fija el instante explícito en UTC.
  - `test_get_project_timing.py`: solo se actualiza la nomenclatura del test/comentario (el instante ya caía en el
    mismo día en Madrid).
  - `test_architecture.py`: se permite `backend.app.shared.clock` en la regla pura de `traffic_light.py`.
- Frontend nuevos:
  - `frontend/__tests__/lib/today.test.ts`: formato local y caso Madrid `2026-03-29T22:30Z` → `2026-03-30` con
    `TZ=Europe/Madrid`.
  - `__tests__/lib/pauses.test.ts`: `validatePause` sin `today` usa el día local de Madrid.
  - `__tests__/components/timing/PauseManager.test.tsx`: sin `today`, `min` y el rechazo de ayer usan la fecha de
    Madrid.
  - `__tests__/components/portfolio/PortfolioView.test.tsx`: sin `today` ni `asOf`, el resumen de hitos usa la fecha
    local de Madrid.
- Los tests se escribieron antes de implementar (en backend se observó el rojo antes de crear `clock.py` y conectar
  los usos).

### Verificación

- `ruff check backend` y `ruff format --check backend`: sin avisos.
- `pytest backend -n auto -q` con `DATABASE_URL` al Postgres local (54329): **5712 passed**, 11 warnings.
- Frontend: `npm run lint` sin errores (quedan los 2 avisos previos de `__tests__/lib/auth.test.ts`),
  `npx tsc --noEmit` limpio y `npm test -- --runInBand`: **172 suites, 3950 tests en verde** (incluidos los 5
  archivos afectados: 126 tests).
