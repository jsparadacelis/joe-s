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
- Permiso por transición: a «aprobado» solo `ProjectRole.TECHNICAL_LEAD` del proyecto (`Action.APPROVE_DOCUMENT`); a «emitido» solo `ProjectRole.LICENSED_SIGNATORY` del proyecto (`Action.ISSUE_DOCUMENT`); el resto (crear, editar, mandar a revisión, devolver a borrador, subsanar, pasar a final y archivar) `Action.EDIT_PROJECT`, el mismo equipo que edita el paquete de RGB-35. Sin suplencias de socio ni director en las dos acciones documentales. Nuevas acciones en `Action`: `APPROVE_DOCUMENT` y `ISSUE_DOCUMENT`.
- Inmutabilidad: `edit()` en estado `ISSUED`/`FINAL`/`ARCHIVED` lanza `DeliverableLocked`.

## Aplicación y API
Casos de uso `create_deliverable`, `edit_deliverable`, `transition_deliverable`, `list_deliverables` con puertos (`DeliverableRepository`, `AuditLog`, `ProjectRoleReader`). Rutas bajo `/api/projects/{code}/deliverables` (GET lista, POST crea, PATCH edita, POST `/{id}/transitions`). Errores en español con `{detail:{code,message}}`: `invalid_transition`, `forbidden`, `deliverable_locked`, `invalid_link`.

## Base de datos
Migración `023_deliverables.sql` (la 017 ya está usada por el endurecimiento de auditoría): tablas `deliverables` y `deliverable_versions`, `protect_study_table` (RLS) y `REVOKE DELETE, TRUNCATE` para `rgb_app` como en la 022.

## Decisiones de esta entrega (backend)
- **Versiones inmutables:** al emitir se guarda una copia inmutable de la versión en `deliverable_versions`; «subsanado» abre la versión n+1 con los datos de la emitida y la emitida no cambia nunca (la tabla rechaza `UPDATE` y `DELETE`).
- **Auditoría completa:** cada transición y cada rechazo (permiso, transición inválida, bloqueado) se registra con quién, qué, cuándo y versión.
- **Enlace:** `folder_link` solo admite `http`/`https`; cualquier otro esquema responde 422 `invalid_link`.

## Front
Pestaña «Entregables» en el proyecto, junto a «Fase y promoción», «Plan y tiempos» y «Equipo» (ruta
`/projects/[code]/deliverables`).

- **Tabla:** nombre, fase (número y nombre), estado documental como chip con texto (Borrador, En revisión, Aprobado,
  Emitido, Subsanado, Final, Archivado), versión y enlace a la carpeta oficial. El enlace abre en pestaña nueva con
  `target="_blank"` y `rel="noopener noreferrer"`; si no hay filas, mensaje de vacío.
- **Crear entregable:** nombre y enlace http/https con validación en el cliente (espejo del servidor) y los errores del
  servidor junto al campo (`invalid_field`, `invalid_link`). La fase la asigna el servidor (fase actual del proyecto) y
  se muestra en el formulario como dato de solo lectura; no se envía en el cuerpo.
- **Detalle y edición:** el panel muestra el estado, la versión, los intervinientes y las fechas. Nombre y enlace solo
  son editables si `permissions.can_edit`; el servidor decide. Emitido, final y archivado se muestran bloqueados con el
  motivo visible («El entregable está emitido o cerrado: no se puede modificar…»).
- **Acciones de transición:** se pintan las transiciones válidas para el estado actual y cada una se habilita solo si
  aparece en `permissions.actions` (el servidor decide). Si la persona no puede, el botón queda desactivado con el
  motivo y quién puede hacerlo («Solo el líder técnico de este proyecto puede aprobar», «Solo el firmante habilitado
  de este proyecto puede emitir», «Solo el equipo que edita el proyecto puede…»). Emitir pide confirmación:
  «Una vez emitido no se podrá modificar».
- **Simulación:** `lib/deliverables.ts` incluye una API en memoria con las mismas reglas y respuestas que el servidor
  para los `PRY-EJ-*`, como `lib/preliminary.ts`, para pantallazos y pruebas sin backend ni red. Cada muestra tiene un
  reparto ficticio de permisos para poder ver acciones habilitadas, una deshabilitada con motivo y el flujo de emitir.
- **Estilo:** tokens de tema de `app/globals.css` (claro y oscuro), `Panel`, `Table` (alineación al final para versión),
  `StatusChip`, `Notice`, `Button`, `LoadingState` y `RequirementChecklist` donde encaje; foco visible, etiquetas reales,
  `aria-invalid`/`aria-describedby` en los campos con error y avisos `role="status"`/`role="alert"`.

### Archivos del front
- `frontend/lib/deliverables.ts`: tipos del contrato, cliente HTTP (`fetchDeliverables`, `createDeliverable`,
  `editDeliverable`, `transitionDeliverable`), etiquetas en español, transiciones por estado, validación espejo y API
  simulada de los `PRY-EJ-*` (`createSampleDeliverablesApi`, `deliverablesApiFor`).
- `frontend/components/deliverables/DeliverablesScreen.tsx`: contenedor cliente (lista, selección, creación, edición y
  transiciones; recarga desde el servidor).
- `frontend/components/deliverables/DeliverableTable.tsx`: tabla con chip de estado, fase, versión y enlace.
- `frontend/components/deliverables/NewDeliverableForm.tsx`: alta con validación y errores junto al campo.
- `frontend/components/deliverables/DeliverableDetail.tsx`: detalle, edición condicionada por permisos, acciones con
  motivo y confirmación al emitir.
- `frontend/app/projects/[code]/deliverables/page.tsx`: página servidor (carga inicial por API o simulación, errores).
- `frontend/components/project/ProjectTabs.tsx`: cuarta pestaña «Entregables».
- Tests: `frontend/__tests__/lib/deliverables.test.ts`, `frontend/__tests__/helpers/deliverable-fixtures.ts`,
  `frontend/__tests__/components/deliverables/`, `frontend/__tests__/app/deliverables-page.test.tsx` y la actualización
  de `frontend/__tests__/components/project/ProjectTabs.test.tsx`.
- Pantallazos en `docs/plans/RGB-36/screenshots/` (claro y oscuro): lista, crear, detalle con acciones (una
  deshabilitada con motivo), confirmación de emitir y emitido bloqueado.

## Archivos
Back: `backend/app/deliverables/{domain,application,infrastructure}/`, `backend/app/access/domain/{actions,policy}.py`, `backend/app/api/deliverable_routes.py`, `backend/app/api/main.py`, `backend/migrations/023_deliverables.sql`, tests en `backend/tests/`. Front: `frontend/lib/deliverables.ts`, `frontend/app/projects/[code]/deliverables/`, `frontend/components/deliverables/`, tests en `frontend/__tests__/`.

## Fuera de alcance
Vincular el estado del entregable de salida de fase (`approved`) a estos documentos (seguimiento), subida de archivos, notificaciones.

## Decisiones a confirmar
1. Entregables nuevos y separados del entregable de salida (propuesto) frente a ampliar `exit_deliverables`.
2. El archivado lo puede hacer quien edita entregables (propuesto).
3. «Subsanado» abre versión n+1 conservando la emitida (propuesto).
4. **Permisos documentales sin suplencias:** a «aprobado» solo el líder técnico del proyecto y a «emitido» solo el firmante habilitado del proyecto; ni socio ni director pueden suplirlos. El resto de acciones documentales van con `Action.EDIT_PROJECT` (el equipo que edita el paquete de RGB-35). Confirmar con RGB antes de desplegar.
5. **Número de migración:** `023_deliverables.sql` porque `017` ya está ocupada por el endurecimiento de auditoría.

## Flujo
Back y front por separado (dos PR): Escritor de tests → Desarrollador → Tester → Juez, con pantallazos en el PR de front.
