# RGB-36: entregables con estados documentales y permisos

## Objetivo
Cada proyecto gestiona sus **entregables** (documentos de trabajo: memoria, planos, informes...) con el ciclo documental del PRD: borrador → en revisión → aprobado → emitido → subsanado → final o archivado. Solo enlaces a la carpeta oficial: no se suben planos. Distinto del «entregable de salida» de cada fase (`ExitDeliverable`), que sigue como está.

## Reglas (PRD)
- Solo el **líder técnico** del proyecto pasa un entregable a «aprobado».
- Solo el **firmante habilitado** lo emite.
- Lo emitido **no se sobrescribe**: tras emitir, el contenido (versión, enlace, autores) queda congelado; las correcciones son una nueva versión (estado «subsanado»).
- Cada transición exige permiso y escribe en el registro de auditoría (quién, qué, cuándo, versión). Los rechazos por permiso también quedan registrados.
- Ninguna acción de IA cambia el estado.

## Diseño de dominio (contexto nuevo `deliverables`, Python puro)
- `Deliverable`: `id`, `project_id`, `name`, `phase`, `status`, `version` (≥ 1), `author`, `reviewer`, `approver`, `signatory`, `issued_at`, `folder_link` (URL http/https).
- `DocumentStatus`: `DRAFT`, `IN_REVIEW`, `APPROVED`, `ISSUED`, `CORRECTED`, `FINAL`, `ARCHIVED`.
- Transiciones permitidas: draft→in_review; in_review→draft (devolver) | approved; approved→issued; issued→corrected (abre versión n+1) | final; corrected→in_review; final→archived; draft|in_review|approved→archived. Cualquier otra: `InvalidTransition`.
- Permiso por transición: a «aprobado» `ProjectRole.TECHNICAL_LEAD`; a «emitido» `ProjectRole.LICENSED_SIGNATORY`; el resto, quien edite entregables en esa fase (`Action.EDIT_DELIVERABLE`). Nuevas acciones en `Action`: `APPROVE_DOCUMENT` y `ISSUE_DOCUMENT` (la política las resuelve por rol de proyecto, sin suplencias de socio o director, como en la matriz del PRD).
- Inmutabilidad: `edit()` en estado `ISSUED`/`FINAL`/`ARCHIVED` lanza `DeliverableLocked`.

## Aplicación y API
Casos de uso `create_deliverable`, `edit_deliverable`, `transition_deliverable`, `list_deliverables` con puertos (`DeliverableRepository`, `AuditLog`, `ProjectRoleReader`). Rutas bajo `/api/projects/{code}/deliverables` (GET lista, POST crea, PATCH edita, POST `/{id}/transitions`). Errores en español con `{detail:{code,message}}`: `invalid_transition`, `forbidden`, `deliverable_locked`, `invalid_link`.

## Base de datos
Migración `017_deliverables.sql`: tabla `deliverables` (+ `deliverable_versions` para conservar lo emitido), `protect_study_table` (RLS), sin `DELETE` para `rgb_app`.

## Front
Pestaña «Entregables» en el proyecto: tabla con estado (chip con texto), versión y enlace; panel de detalle con las acciones permitidas (botón desactivado y motivo cuando la persona no tiene el rol); confirmación al emitir («no se podrá modificar»). Todo el texto en español, solo tokens de tema.

## Archivos
Back: `backend/app/deliverables/{domain,application,infrastructure}/`, `backend/app/access/domain/{actions,policy}.py`, `backend/app/api/deliverable_routes.py`, `backend/app/api/main.py`, `backend/migrations/017_deliverables.sql`, tests en `backend/tests/`. Front: `frontend/lib/deliverables.ts`, `frontend/app/projects/[code]/deliverables/`, `frontend/components/deliverables/`, tests en `frontend/__tests__/`.

## Fuera de alcance
Vincular el estado del entregable de salida de fase (`approved`) a estos documentos (seguimiento), subida de archivos, notificaciones.

## Decisiones a confirmar
1. Entregables nuevos y separados del entregable de salida (propuesto) frente a ampliar `exit_deliverables`.
2. El archivado lo puede hacer quien edita entregables (propuesto).
3. «Subsanado» abre versión n+1 conservando la emitida (propuesto).

## Flujo
Back y front por separado (dos PR): Escritor de tests → Desarrollador → Tester → Juez, con pantallazos en el PR de front.
