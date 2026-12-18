# RGB-39: riesgos, incidencias y decisiones (backend)

## Objetivo
Cada proyecto lleva su **registro de riesgos e incidencias** y su **registro de decisiones aprobadas**:

- Un **riesgo** es algo que aún no ha ocurrido; una **incidencia**, algo que ya ha ocurrido. Ambos guardan descripción, impacto, propietario (miembro del estudio), respuesta, fecha de revisión y estado abierto/cerrado. Cuando un riesgo ocurre, pasa a incidencia y los dos quedan enlazados.
- Una **decisión aprobada** (también las del cliente) guarda qué se decidió, quién la tomó (texto libre) y cuándo. Es **inmutable**: solo se anula registrando otra que la sustituye.
- Las **alertas de cruce** (RGB-31) pueden proponer un riesgo: se crea en estado «propuesto» con el origen de la alerta y una persona lo acepta (pasa a abierto) o lo descarta con motivo obligatorio. Ni la IA ni el sistema aceptan nada por su cuenta.

Solo backend: el front irá en otro PR.

## Modelo de dominio (contexto nuevo `backend/app/risks/`, Python puro)

### `Risk` (`risks/domain/risk.py`)
Un solo agregado para riesgos e incidencias, distinguidos por `kind`:

| Campo | Tipo | Notas |
| --- | --- | --- |
| `id`, `project_id` | `str` | `id` vacío hasta que lo asigna la base. |
| `kind` | `RiskKind` | `RISK` / `ISSUE`. |
| `status` | `RiskStatus` | `PROPOSED`, `OPEN`, `CLOSED`, `DISMISSED`. |
| `description` | `str` | Obligatoria, ≤ 2000, `is_storable`. |
| `impact` | `Impact` | `LOW`, `MEDIUM`, `HIGH`. |
| `owner_id` | `str \| None` | `study_members.id`. Obligatorio salvo en «propuesto». |
| `response` | `str \| None` | ≤ 2000. Vacío → `None`. |
| `review_on` | `date \| None` | ISO `YYYY-MM-DD`. |
| `origin_alert` | `str \| None` | Código de la alerta que lo propuso. |
| `dismissal_reason` | `str \| None` | Obligatorio al descartar, ≤ 1000. |
| `from_risk_id` | `str \| None` | En una incidencia: el riesgo del que viene. |
| `issue_id` | `str \| None` | En un riesgo ocurrido: la incidencia en que se convirtió (lo calcula el repositorio). |
| `version` | `int` | Empieza en 1 y sube en cada cambio; es la «versión» de la auditoría. |

Fábricas y métodos:
- `Risk.create(project_id=, kind=, description=, impact=, owner_id=, response=, review_on=)` → abierto, versión 1.
- `Risk.propose_from_alert(project_id, alert: AlertRef)` → riesgo «propuesto», sin propietario, `origin_alert=alert.code`, descripción = mensaje de la alerta, respuesta = sugerencia, impacto `MEDIUM` si la alerta es `warning` y `LOW` si es `info`.
- `edit(changes: Mapping)` → campos `description`, `impact`, `owner_id`, `response`, `review_on`; `None` en `response`/`review_on` los vacía. Cerrados y descartados: `RiskLocked`.
- `accept()`, `dismiss(reason)`, `close()`, `occur() -> (riesgo_cerrado, incidencia_nueva)`.
- `allowed_transitions(risk)`, `permissions_for(risk, can_edit_project=)` → `RiskPermissions(can_edit, actions)`.
- `AlertRef(code, severity, message, suggestion)` vive en este módulo (lo usa `propose_from_alert`) y los puertos lo importan de aquí.

### `DecisionRecord` (`risks/domain/decision.py`)
`id`, `project_id`, `summary` (qué, ≤ 2000), `decided_by` (quién, texto ≤ 200), `decided_on` (`date`, no futura), `recorded_by` (usuario que la registra), `supersedes` (id de la que sustituye) y `superseded_by` (calculado). Sin métodos de edición. `DecisionRecord.record(project_id=, summary=, decided_by=, decided_on=, recorded_by=, today=, replaces=None)` valida y, si `replaces` ya está sustituida, lanza `DecisionAlreadySuperseded`. (No se llama `Decision` para no chocar con `access.domain.policy.Decision`.)

### Puertos (`risks/domain/ports.py`)
- `RiskProject(id, code, current_phase)`.
- `RiskRepository`: `get_project(code, lock=False)`, `list(project_id)`, `get(project_id, risk_id, lock=False)`, `add(project_id, risk)`, `save(risk)`, `is_member(member_id)` (miembro no revocado del estudio, con RLS), `has_pending_alert(project_id, alert_code)` (riesgo propuesto o abierto con ese origen).
- `DecisionRepository`: `get_project(code, lock=False)`, `list(project_id)`, `get(project_id, decision_id, lock=False)`, `add(project_id, decision)`.
- `ActiveAlerts`: `alerts_of(project_id) -> list[AlertRef]` (las alertas vigentes, recalculadas). Su adaptador `risks/infrastructure/technical_data_alerts.py` (`TechnicalDataAlerts(conn)`) reutiliza las reglas de RGB-31 dentro de la transacción con RLS; la aplicación de `risks` nunca importa `technical_data`.

### Errores (`risks/domain/errors.py`, mensajes en español)
`RiskError` (base con `code`, `message`, `details()`), `ProjectNotFound`, `RiskNotFound`, `DecisionNotFound`, `Forbidden(allowed)`, `InvalidField(field, reason)`, `InvalidTransition(status, transition)`, `RiskLocked(status)`, `UnknownAlert(alert_code)`, `AlertAlreadyProposed(alert_code)`, `DecisionAlreadySuperseded(decision_id)`.

## Estados y transiciones

| Transición (`RiskTransition`) | Desde | Hasta | Notas |
| --- | --- | --- | --- |
| `accept` | propuesto | abierto | Exige propietario (se pone antes con PATCH); si falta, `invalid_field` en `owner_id`. |
| `dismiss` | propuesto | descartado | Motivo obligatorio (`reason`). |
| `close` | abierto | cerrado | Riesgo o incidencia. |
| `occur` | abierto (solo riesgo) | cerrado | Crea una incidencia abierta con los mismos datos y `from_risk_id`; el riesgo muestra `issue_id`. |

Cualquier otra: `InvalidTransition`. Una incidencia nunca está propuesta ni descartada. Cerrados y descartados no se editan (`RiskLocked`). Acciones visibles por estado: propuesto → `accept`, `dismiss`; riesgo abierto → `close`, `occur`; incidencia abierta → `close`; cerrado/descartado → ninguna.

Decisiones: sin estados. Registrar con `supersedes` deja la anterior como sustituida (`superseded_by`); una decisión solo se sustituye una vez (`decision_already_superseded`).

## Permisos
- **Escribir** (crear, proponer desde alerta, editar, aceptar, descartar, cerrar, ocurrir, registrar y sustituir decisiones): `Action.EDIT_PROJECT` vía `access.application.actors.decide` (gerencia o función de edición en el proyecto: mismo equipo que RGB-35/36). Nada se decide por rol en la capa de aplicación (`test_use_cases_do_not_decide_permissions_by_role` incluye `risks`).
- **Leer**: cualquier miembro del estudio (como entregables), con los permisos calculados por el servidor en cada elemento.
- **IA**: ningún camino de IA llega a estos casos de uso (test de arquitectura: `ai`/`report` no importan `risks`). Proponer desde una alerta lo hace una persona y deja el riesgo «propuesto»; solo una persona con `EDIT_PROJECT` lo acepta.
- **Auditoría**: todo cambio y todo rechazo (permiso, transición inválida, campo inválido, bloqueado, alerta desconocida o ya propuesta, decisión ya sustituida) se registra con quién, qué, cuándo y versión. Entidades `risk` y `decision`; acciones `create`, `propose`, `update`, `accept`, `dismiss`, `close`, `occur` y, en decisiones, `create` y `supersede`. Un rechazo sin elemento todavía usa el código del proyecto como `entity_id`. `occur` deja dos eventos: `occur` en el riesgo y `create` en la incidencia.

## API (`backend/app/api/risk_routes.py` y `decision_routes.py`)

| Método y ruta | Caso de uso | Respuesta |
| --- | --- | --- |
| `GET /api/projects/{code}/risks` | `ListRisks.read(context, code)` | 200, lista |
| `POST /api/projects/{code}/risks` | `CreateRisk.execute(context, code, body)` | 201 |
| `POST /api/projects/{code}/risks/from-alert` `{alert_code}` | `ProposeRiskFromAlert.execute(context, code, body)` | 201 |
| `PATCH /api/projects/{code}/risks/{risk_id}` | `EditRisk.execute(context, code, risk_id, body)` | 200 |
| `POST /api/projects/{code}/risks/{risk_id}/transitions` `{action, reason?}` | `TransitionRisk.execute(context, code, risk_id, action, reason)` | 200 |
| `GET /api/projects/{code}/decisions` | `ListDecisions.read(context, code)` | 200, lista |
| `POST /api/projects/{code}/decisions` `{summary, decided_by, decided_on, supersedes?}` | `RecordDecision.execute(context, code, body)` | 201 |

No hay `PATCH`, `PUT` ni `DELETE` de decisiones (405).

Forma de un riesgo: `{id, kind, status, description, impact, owner_id, response, review_on, origin_alert, dismissal_reason, from_risk_id, issue_id, version, permissions: {can_edit, actions}}`. Forma de una decisión: `{id, summary, decided_by, decided_on, recorded_by, supersedes, superseded_by, permissions: {can_supersede}}`.

Errores `{detail: {code, message, ...}}`: `project_not_found`, `risk_not_found`, `decision_not_found` 404; `forbidden` 403 (+ `allowed`); `invalid_transition`, `risk_locked`, `alert_already_proposed`, `decision_already_superseded` 409; `invalid_field` (+ `field`), `unknown_alert` 422.

Casos de uso: `CreateRisk(repo, roles, audit_log)`, `ProposeRiskFromAlert(repo, alerts, roles, audit_log)`, `EditRisk(repo, roles, audit_log)`, `TransitionRisk(repo, roles, audit_log)`, `ListRisks(repo, roles)`, `RecordDecision(repo, roles, audit_log, today)` y `ListDecisions(repo, roles)`; resultados `RiskResult(risk, error)` y `DecisionResult(decision, error)` con vistas `RiskView(risk, permissions)` y `DecisionView(decision, can_supersede)` en `application/view.py`.

Composición en `dependencies.py`: `list_risks_unit_of_work`, `create_risk_unit_of_work`, `propose_risk_unit_of_work`, `edit_risk_unit_of_work`, `transition_risk_unit_of_work`, `list_decisions_unit_of_work` y `record_decision_unit_of_work`, cada uno una transacción con RLS (fila y auditoría juntas).

## Migración `backend/migrations/025_risks_issues_decisions.sql` (la escribe el Desarrollador)
- `study_members`: `UNIQUE (study_id, id)` para poder referenciar al propietario sin cruzar estudios.
- `risks`: `id`, `study_id`, `project_id`, `kind` (`risk`/`issue`), `status` (`proposed`/`open`/`closed`/`dismissed`), `description` (no vacía), `impact` (`low`/`medium`/`high`), `owner_id`, `response`, `review_on date`, `origin_alert`, `dismissal_reason`, `from_risk_id` (`UNIQUE`, FK `(study_id, from_risk_id)` → `risks (study_id, id)`), `version ≥ 1`, `created_at`, `updated_at`. Restricciones: FK `(study_id, project_id)` → `projects`; FK `(study_id, owner_id)` → `study_members (study_id, id)`; una incidencia no puede estar propuesta ni descartada; abierto y cerrado exigen propietario; descartado exige motivo; `from_risk_id` solo en incidencias; índice único parcial: un solo riesgo propuesto o abierto por `(project_id, origin_alert)`. `protect_study_table` y `REVOKE DELETE, TRUNCATE` a `rgb_app`.
- `decisions`: `id`, `study_id`, `project_id`, `summary`, `decided_by`, `decided_on date`, `recorded_by`, `supersedes` (`UNIQUE`, FK `(study_id, supersedes)` → `decisions (study_id, id)`: no se sustituye una decisión de otro estudio), `created_at`. FK `(study_id, project_id)` → `projects`. `protect_study_table`, `REVOKE UPDATE, DELETE, TRUNCATE` y trigger `reject_alteration` (inmutable).

## Archivos
- Nuevos: `backend/app/risks/{__init__,domain/{__init__,risk,decision,errors,ports},application/{__init__,authority,view,create_risk,propose_risk_from_alert,edit_risk,transition_risk,list_risks,record_decision,list_decisions},infrastructure/{__init__,postgres_risks,postgres_decisions,technical_data_alerts}}.py`, `backend/app/api/{risk_routes,decision_routes}.py`, `backend/migrations/025_risks_issues_decisions.sql`.
- Cambian: `backend/app/api/dependencies.py`, `backend/app/api/main.py`.
- Tests: `backend/tests/risks/{domain/{test_risk,test_decision},application/{support,test_risk_use_cases,test_decision_use_cases},infrastructure/{test_postgres_risks,test_postgres_decisions,test_technical_data_alerts}}.py`, `backend/tests/api/{test_risk_routes,test_decision_routes,test_risk_routes_postgres}.py` y `backend/tests/test_architecture.py`.

## Decisiones por confirmar
1. **Permisos:** escribir con `Action.EDIT_PROJECT` (gerencia o funciones de edición del proyecto) y leer cualquier miembro del estudio. Sin acción nueva en `Action`. ¿Debe aceptar/descartar un riesgo propuesto alguien más restringido (p. ej. director de proyecto)?
2. **Un solo agregado `Risk` con `kind`** en lugar de dos tablas; «ocurrir» crea una incidencia nueva enlazada y cierra el riesgo (los dos registros se conservan).
3. **Impacto como escala** baja/media/alta, no texto libre. Sin probabilidad.
4. **Propietario**: miembro no revocado del estudio (invitado o activo), por `study_members.id`. Un riesgo propuesto puede no tenerlo; para aceptarlo hay que asignarlo antes.
5. **Sin reabrir**: un riesgo o incidencia cerrado no se reabre (se crea otro).
6. **Proponer desde alerta**: solo con una alerta vigente del proyecto y sin otro riesgo propuesto o abierto del mismo origen; un descartado puede volver a proponerse. La descripción y la respuesta vienen de la alerta y se pueden editar antes de aceptar.
7. **Decisiones**: «quién» es texto libre (cliente incluido, sin bandera aparte); la fecha no puede ser futura; una decisión solo se sustituye una vez (la nueva puede volver a sustituirse).
8. **Número de migración**: `025`, como indica la tarea (la última en `main` es la `023`; la `024` queda libre para otra tarea en curso).

## Fuera de alcance
Front (pestaña de riesgos y decisiones, en otro PR), notificaciones y recordatorios por fecha de revisión, propuestas automáticas sin persona, probabilidad o matriz de riesgos, adjuntos.

## Flujo
Escritor de tests → Desarrollador → Tester → Juez. Este PR solo toca backend.

## Front
Pestaña «Riesgos» en el proyecto, junto a las demás de `ProjectTabs` (ruta `/projects/[code]/risks`). Sigue el estilo
de la pestaña «Entregables» de RGB-36 (cliente en `lib/`, simulación de los `PRY-EJ-*`, pantalla cliente con detalle,
página servidor) y los arreglos de su Tester: ignorar el segundo clic de un doble clic en las acciones, foco en el
detalle al abrirlo, `wrap-anywhere` en los textos largos y tabla dentro de `overflow-x-auto`.

### Riesgos e incidencias
- **Lista** (tabla «Riesgos e incidencias del proyecto»): tipo (Riesgo/Incidencia), descripción (botón que abre el
  detalle), impacto (Bajo/Medio/Alto), propietario (correo del miembro del estudio, «Sin propietario» si falta),
  fecha de revisión (dd/mm/aaaa o «—») y estado en texto (Propuesto, Abierto, Cerrado, Descartado). Vacía: mensaje.
- **Crear** (formulario «Nuevo riesgo o incidencia»): tipo, descripción, impacto, propietario (miembros no revocados
  de `/api/members`), respuesta y fecha de revisión. Validación espejo del servidor y errores 422 junto al campo.
- **Detalle**: estado, impacto, propietario, respuesta, revisión, versión, motivo del descarte y enlace entre el riesgo
  ocurrido y su incidencia («Ver la incidencia enlazada» / «Ver el riesgo de origen»). Edición solo si
  `permissions.can_edit`; cerrado o descartado, bloqueado con el motivo; sin permiso, el motivo de quién puede.
- **Acciones**: las válidas del estado (propuesto → Aceptar, Descartar; riesgo abierto → Cerrar, Ha ocurrido;
  incidencia abierta → Cerrar), habilitadas solo si están en `permissions.actions`; si no, desactivadas con el motivo
  (`aria-describedby`). Aceptar sin propietario: desactivado con «Asigna un propietario antes de aceptarlo.».
  Descartar pide un motivo obligatorio. Cerrar y «Ha ocurrido» piden confirmación (no se reabre). «Ha ocurrido»
  recarga la lista para mostrar la incidencia enlazada nueva.
- **Proponer desde una alerta**: lista «Alertas activas de la ficha» (`GET /api/projects/{code}/alerts`, RGB-31) con
  «Proponer riesgo» por alerta (`POST .../risks/from-alert {alert_code}`); el riesgo nace «propuesto» y se abre su
  detalle. Si la alerta ya tiene un riesgo propuesto o abierto, el botón queda desactivado con el motivo. Ninguna
  acción automática: una persona acepta o descarta.

### Decisiones
- **Registro de solo inserción** (tabla «Decisiones del proyecto»): qué, quién, cuándo, estado (Vigente/Sustituida) y
  la cadena de sustituciones («Sustituye a «…»», «Sustituida por «…»»). Sin edición ni borrado.
- **Registrar** (formulario «Nueva decisión»): qué se decidió, quién decidió (texto libre) y fecha (no futura).
- **Sustituir**: botón por fila, habilitado solo con `permissions.can_supersede`; si no, desactivado con el motivo (ya
  sustituida, o solo el equipo que edita). Pasa el formulario a «Sustituir decisión» con la decisión de origen visible
  y envía `supersedes`.

### Comunes
- Errores: 422 con `field` junto al campo (`aria-invalid`, `aria-describedby`); 403, 404, 409 y 422 sin campo en un
  aviso `role="alert"` con el mensaje del servidor. Éxitos en `role="status"`.
- Crear una entrada no tiene un permiso calculado en la lista: el formulario se muestra y un 403 sale en el aviso.
- Simulación en memoria para los `PRY-EJ-*` (nunca red): PRY-EJ-001 con todos los estados, alertas y una cadena de
  decisiones (persona que edita); PRY-EJ-002 de solo lectura (acciones desactivadas, crear da 403); el resto vacíos.
- Tokens de tema (claro y oscuro), `Panel`, `Table`, `StatusChip`, `Notice`, `Button`; foco visible, etiquetas reales.

### Archivos del front
- `frontend/lib/risks.ts`: tipos del contrato, cliente HTTP (`fetchRisks`, `createRisk`, `proposeRiskFromAlert`,
  `editRisk`, `transitionRisk`, `fetchDecisions`, `recordDecision`), etiquetas, acciones por estado, motivos,
  validación espejo y API simulada (`createRisksApi`, `createSampleRisksApi`, `risksApiFor`).
- `frontend/components/risks/RisksScreen.tsx` (contenedor), `RiskTable.tsx`, `NewRiskForm.tsx`, `RiskDetail.tsx`,
  `ActiveAlerts.tsx`, `DecisionsRegister.tsx` (tabla y formulario de decisiones).
- `frontend/app/projects/[code]/risks/page.tsx`: página servidor (carga de riesgos, decisiones, miembros y alertas).
- `frontend/components/project/ProjectTabs.tsx`: pestaña «Riesgos».
- Tests: `frontend/__tests__/lib/risks.test.ts`, `frontend/__tests__/helpers/risk-fixtures.ts`,
  `frontend/__tests__/components/risks/{RisksScreen,DecisionsRegister}.test.tsx`,
  `frontend/__tests__/app/risks-page.test.tsx` y `frontend/__tests__/components/project/ProjectTabs.test.tsx`.
- Pantallazos en `docs/plans/RGB-39/screenshots/front-*.png` (claro y oscuro): lista, crear con error, detalle con
  acciones y una desactivada con motivo, estados clave, decisiones con cadena y 320 px.
