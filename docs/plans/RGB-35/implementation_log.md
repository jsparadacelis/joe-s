# RGB-35 · Registro de implementación

Rama `rgb-35/preliminary-package`. Tarea full-stack: el paquete de anteproyecto como entregable de salida de la fase 3 y
su promoción a 4 · Proyecto básico. Los tests en rojo se escribieron antes (commits `e7af222`, deepseek, y `3bf00f2`,
Escritor de tests); este registro empieza con el Desarrollador.

## Desarrollador

### Qué se hizo

**Backend** (patrón de `briefing`, RGB-32):

- `backend/migrations/022_preliminary_packages.sql` (la 022 era el siguiente número libre): tabla
  `preliminary_packages`, una fila por proyecto (`project_id` PK, FK compuesta `(study_id, project_id)` a `projects`),
  listas `jsonb` con `CHECK jsonb_typeof = 'array'` y `[]` por defecto, `target_cost numeric(14,2)` `NULL` o `> 0`,
  `client_approval_date` y `client_approval_registered_by` juntos (CHECK `client_approval_together`, quien registra no
  vacío), `updated_at`. `protect_study_table('preliminary_packages')` (RLS forzada por `study_id`) y `REVOKE DELETE,
  TRUNCATE` a `rgb_app`, como `technical_data`.
- Contexto nuevo `backend/app/preliminary/`:
  - `domain/preliminary_package.py`: constantes, `validate_package_update`, `build_package`, `Completeness`,
    `package_permissions`, `ProjectPackage`. `domain/errors.py`, `domain/ports.py` (`PreliminaryPackages`,
    `PackageProject`), `domain/validator.py` (`PreliminaryPackageValidator`). Python puro (solo `urllib.parse` de la
    biblioteca estándar para validar los enlaces).
  - `application/view.py` (`live_view`, `frozen_view`), `application/authority.py` (pregunta a la política central:
    `EDIT_PROJECT` para guardar, `PROMOTE` en la fase 3 para promover), `get_package.py`, `update_package.py`,
    `promote_package.py`.
  - `infrastructure/postgres_preliminary_packages.py`: proyecto con `FOR UPDATE`, borrador (upsert completo), coste
    `Decimal` → `int`/`float`, finalizar el entregable de la fase 3 y leer el congelado.
- `access`: acción `Action.EDIT_PROJECT`. La tienen socio y director del estudio y, en el proyecto, director de
  proyecto, líder técnico, arquitecto y colaborador de obra; un rechazo devuelve esas seis etiquetas. La IA no la tiene.
- `lifecycle/application/validators.py` registra el validador de la fase 3: la ruta genérica `POST /promote` no puede
  saltarse el paquete.
- `api/preliminary_routes.py` (GET, PUT y `POST /promote`), tres unidades de trabajo en `api/dependencies.py` y el
  router en `api/main.py`.
- La promoción pasa **solo** por `PromotionService` (RGB-9): `PromotePackage` finaliza el contenido
  `{"preliminary_package": ...}` y llama a `promote`; el servicio congela la versión 1, mueve la fase y audita
  `project/promote`; el caso de uso audita además `preliminary_package/freeze`. Si el servicio rechaza tras finalizar,
  se lanza `PromotionRejected` y la transacción se deshace entera.

**Front:**

- `frontend/lib/preliminary.ts`: contrato tipado, cliente (`getPreliminaryPackage`, `savePreliminaryPackage`,
  `promotePreliminaryPackage`), comprobación de forma (`invalid_preliminary_response`), etiquetas, validación espejo del
  servidor (`validatePreliminaryField`, `parseLines`, `parseCost`) y la API simulada de los `PRY-EJ-*`
  (`createSamplePreliminaryApi`, `preliminaryApiFor`): en memoria, mismas reglas y respuestas que el servidor, nunca la
  red. PRY-EJ-001 (fase 3) arranca a medias; PRY-EJ-003/005/006 (fase > 3) tienen una v1 congelada completa;
  PRY-EJ-002/004/007 (fase < 3) responden 404 `package_not_found`.
- `frontend/components/project/preliminary/`: `PreliminaryForm` (cuatro controles con etiqueta real,
  `aria-required`, pista «Obligatorio», errores junto al campo con `aria-invalid`/`aria-describedby` y foco; solo envía
  lo cambiado; nunca envía `registered_by`; vista de solo lectura en `<dl>`), `PreliminaryPromotePanel` (checklist
  «Cumplido»/«Falta» en texto, razón visible del botón deshabilitado, confirmación, éxito con enlace a la fase 4,
  403/409/422 accesibles) y `PreliminaryScreen` (estado, recarga de checklist y permisos tras cada guardado, vista
  congelada).
- `app/projects/[code]/phase/[phase]/page.tsx`: en la fase 3 el panel genérico «Entregable · Anteproyecto» se sustituye
  por el paquete (un GET en el servidor; los `PRY-EJ-*` usan la API simulada). 404 `package_not_found` → aviso «Todavía no
  hay paquete de anteproyecto para este proyecto.»; otro fallo → alerta con el motivo. El visor de relieve sigue debajo.
  El resto de fases conserva su panel genérico (RGB-36 no se toca).

### Decisiones

- **Quién registra la aprobación:** el cliente solo manda `{"date"}`; cualquier otra clave (incluida `registered_by`)
  es 422. Cada vez que se envía una fecha, `registered_by` pasa a ser quien hace la petición. Cambiar otros campos
  conserva el registro anterior.
- **Respuesta del PUT:** `can_promote` se recalcula con la autoridad real de promoción (un arquitecto guarda pero no
  promueve), no se asume.
- **Fase > 3 sin versión congelada** (proyectos que salieron de la fase 3 por la ruta genérica antes de RGB-35): se
  muestra el borrador (o vacío) en solo lectura con `frozen_version: null`, como el brief.
- **Orden de la promoción:** proyecto bloqueado → fase 3 (409) → autoridad (403) → precondiciones del servicio
  (`check_promotable`: pausa, última fase…) → completitud (422) → finalizar → `PromotionService.promote` → auditoría
  `freeze`.
- **Retener en la fase 3:** el panel de promoción incluye `HoldControl` como los de las fases 1 y 2, solo para proyectos
  reales (los `PRY-EJ-*` no tienen API de retención).
- **Recarga tras guardar:** `PreliminaryScreen` vuelve a pedir el paquete y aplica la checklist y los permisos del
  servidor al panel de promoción, sin pisar lo que el formulario muestra (mismo criterio que `BriefScreen`).
- **Semilla de demostración:** `seed_demo.py` promovía la fase 3 por la ruta genérica con un contenido ficticio sin el
  paquete; con el validador de la fase 3 eso falla, así que el contenido de la fase 3 lleva ahora un
  `preliminary_package` ficticio completo (ejemplo.example, «ficticia»). No puede usar `PromotePackage`: el test de
  arquitectura solo permite cablear los casos de uso de escritura en `api/dependencies.py`.

### Tests corregidos (justificación)

- `backend/tests/preliminary/application/test_get_package.py` (líneas 68 y 118): comparaban las alternativas con
  `["Rehabilitation (sample)"]`, pero el `FIELDS` de `support.py` (del mismo commit) tiene dos alternativas. El test
  quería comprobar que se devuelven las guardadas; ahora compara con `FIELDS["alternatives"]` (igualdad exacta, no se
  debilita).
- `backend/tests/to_promote/support.py`: `a_deliverable(3)` era un entregable «completo y aprobado» con contenido vacío.
  Con el validador de la fase 3 (el mismo que aplica la promoción) eso ya no está listo, así que por defecto lleva un
  paquete ficticio completo. Los tests de la cola siguen comprobando lo mismo (listo, en curso, bloqueado).
- `frontend/__tests__/app/projects.test.tsx`: el mock de `next/navigation` no tenía `useRouter` (los componentes del
  paquete lo usan, como el brief) y el test del visor de relieve de RGB-34 esperaba el panel genérico con «Guardar»
  encima; ahora comprueba que el visor queda debajo del «Paquete de anteproyecto» y que no hay panel genérico, que es
  justo lo que pide el plan.

### Comandos y resultados

(ver la sección de resultados más abajo)
