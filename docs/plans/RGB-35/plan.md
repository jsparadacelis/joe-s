# RGB-35 · Paquete de anteproyecto como entregable de salida (fase 3 → 4)

Tarea full-stack de la épica E6 (Anteproyecto). Depende de RGB-9 (servicio de promoción),
RGB-32 (patrón de entregable editable + congelado) y RGB-34 (visor de relieve, que sigue en la
fase 3). Fuente: página RGB-35 del Backlog de Notion.

El paquete lo escribe el equipo. Ninguna ruta ni caso de uso de IA lo redacta ni promueve el
proyecto: solo el acto explícito `POST /preliminary-package/promote` cambia la fase, a través de
`PromotionService` (RGB-9). No se duplica el servicio de promoción.

## Alcance

- Checklist del paquete de anteproyecto:
  - alternativas estudiadas (al menos una);
  - coste objetivo en euros (importe > 0);
  - materialidad e imágenes (al menos un enlace `http`/`https` a la carpeta oficial);
  - aprobación del cliente registrada (fecha y quién la registra).
- Guardar el paquete mientras el proyecto está en la fase 3; cualquiera con permiso de edición
  del proyecto puede guardarlo.
- Mostrar en todo momento qué falta para promover.
- Promover a 4 · Proyecto básico: solo el director de proyecto de ese proyecto, con el paquete
  completo, usando el servicio de promoción existente. Al promover se congela el paquete como
  versión 1 (inmutable) y se escribe en auditoría (quién, qué, cuándo, versión).
- Con el proyecto en fase > 3 el paquete se devuelve congelado y en solo lectura.
- En la fase 3 se sustituye la sección genérica «Entregable · Anteproyecto» (botón «Guardar» sin
  efecto, caso genérico de RGB-36) por el paquete real. No se implementa RGB-36 en otras fases.

Fuera de alcance: adjuntar archivos (la plataforma aún no almacena documentos; solo enlaces),
visor de relieve (RGB-34, se mantiene debajo), generación con IA, exportar el paquete.

## Reglas de producto (por defecto; una persona las confirma)

1. **Los cuatro puntos son obligatorios para promover:** al menos una alternativa, coste
   objetivo > 0 €, al menos un enlace válido y aprobación del cliente con fecha.
2. **Quién guarda:** el permiso es una edición del proyecto, no la autoridad de promoción de la
   fase. Se añade la acción de política `EDIT_PROJECT` (contexto `access`): la tienen el socio y
   el director del estudio y, en el proyecto, el director de proyecto, el líder técnico, el
   arquitecto y el colaborador de obra. No la tienen administración ni las funciones de firma,
   dirección facultativa o sponsor (se incorporarán a la edición si RGB lo pide).
3. **Quién promueve:** solo el director de proyecto de ese proyecto (`PROMOTE` en la fase 3),
   como ya define la matriz de RGB-4. Un socio o director del estudio no hereda esa función.
4. **Sin autoridad de promoción se puede seguir guardando** si se tiene edición; el botón de
   promover queda deshabilitado con la razón visible.
5. **Una vez promovido, el paquete es solo lectura** (versión congelada 1). No hay edición
   posterior, ni siquiera para el director.
6. **Aprobación del cliente:** la fecha la introduce la persona; el servidor guarda como
   `registered_by` el `user_id` de quien la registra (no se acepta del cliente). Cambiar la fecha
   vuelve a fijar quién la registró. Queda además en la auditoría.
7. **Sin acción de IA:** ninguna acción de IA escribe el paquete ni llama a `promote`. El test de
   arquitectura lo vigila.
8. **Datos ficticios** en tests, semillas y pantallazos.

## Modelo

Contexto delimitado nuevo `preliminary` (`backend/app/preliminary/{domain,application,infrastructure}`),
con el lenguaje del PRD en español y el código en inglés. Se reutiliza el patrón de `briefing`
(RGB-32), pero con migración propia porque la checklist tiene listas ordenadas y URLs que conviene
validar y consultar aparte del JSON del entregable.

### Tabla `preliminary_packages` (migración 022)

Una fila por proyecto (clave `project_id`), con `study_id` y RLS como toda tabla de negocio:

| Columna | Tipo | Regla |
| --- | --- | --- |
| `study_id` | uuid | FK a `studies` |
| `project_id` | uuid PK | FK compuesta `(study_id, project_id)` a `projects` |
| `alternatives` | jsonb | array de textos, por defecto `[]` |
| `target_cost` | numeric(14,2) | `NULL` o `> 0` |
| `materiality_links` | jsonb | array de URLs, por defecto `[]` |
| `client_approval_date` | date | `NULL` o fecha real |
| `client_approval_registered_by` | text | `NULL` o no vacío; van juntos (CHECK) |
| `updated_at` | timestamptz | `now()` |

`protect_study_table('preliminary_packages')` activa RLS forzada con política por `study_id`.
El JSON de las listas se valida también en la base (`jsonb_typeof = 'array'`).

### Contenido congelado

Al promover, el contenido del entregable de salida de la fase 3 pasa a
`{"preliminary_package": {fields...}}`, se marca completo y aprobado, y `PromotionService` lo
congela como versión 1 de la fase 3 en `frozen_versions`. La fila de `preliminary_packages` se
conserva como borrador histórico, pero el GET con fase > 3 lee siempre la versión congelada.

### Dominio puro

- `PRELIMINARY_PHASE = 3`, `PRELIMINARY_PACKAGE_KEY = "preliminary_package"`,
  `FROZEN_PACKAGE_VERSION = 1`.
- Campos editables: `alternatives`, `target_cost`, `materiality_links`, `client_approval`.
- Validación (`validate_package_update`):
  - texto de alternativas: lista de cadenas no vacías, recortadas, hasta 500 caracteres y 20
    elementos; un `null` o una lista vacía borra;
  - enlaces: lista de cadenas, cada una `http`/`https` con host, hasta 2 000 caracteres y 20
    elementos; se recortan y se descartan vacíos;
  - coste: número JSON (no texto, no booleano), en euros, `> 0`, hasta 1 000 000 000 y 2
    decimales como máximo; se guarda entero si es entero;
  - aprobación: `null` o `{"date": "AAAA-MM-DD"}` (fecha real entre 2000 y 2100); cualquier otra
    clave se rechaza; el `registered_by` lo pone la aplicación.
- Completitud: `alternatives_studied`, `target_cost_set`, `materiality_links_added`,
  `client_approval_recorded`; `missing` son las etiquetas en español en ese orden.
- Permisos: `can_edit = fase 3 y editor`; `can_promote = fase 3 y promotor y completo`.

## API

Rutas bajo `/api/projects/{code}/preliminary-package`:

- `GET /` — lectura abierta a cualquier miembro del estudio. Fase 3: borrador vivo. Fase > 3:
  versión congelada 1. Fase < 3: 404 `package_not_found`.
- `PUT /` — cuerpo `{"fields": {...}}` con solo los campos que cambian. Fase 3 y permiso de
  edición. Devuelve el paquete con permisos recalculados.
- `POST /promote` — sin cuerpo. Solo el director de proyecto y con la checklist completa.
  Devuelve la transición (3 → 4, `frozen_version: 1`) y el paquete congelado.

Forma de respuesta:

```json
{
  "code": "PRY-2026-001",
  "phase": 3,
  "frozen_version": null,
  "fields": {
    "alternatives": ["Rehabilitación integral", "Ampliación en dos plantas"],
    "target_cost": 250000,
    "materiality_links": ["https://ejemplo.example/carpeta-anteproyecto"],
    "client_approval": {"date": "2026-12-01", "registered_by": "demo-user"}
  },
  "completeness": {
    "missing": [],
    "alternatives_studied": true,
    "target_cost_set": true,
    "materiality_links_added": true,
    "client_approval_recorded": true,
    "complete": true
  },
  "permissions": {"can_edit": true, "can_promote": true}
}
```

Errores `{"detail": {code, message, ...}}` con mensaje en español:

| Estado | `code` | Cuándo |
| --- | --- | --- |
| 403 | `no_authority` (+ `allowed`) | No tiene edición (PUT) o no es el director de proyecto (promote) |
| 404 | `project_not_found` | El proyecto no existe o es de otro estudio |
| 404 | `package_not_found` | El proyecto aún no está en fase 3 |
| 409 | `package_not_editable` | El proyecto no está en fase 3 |
| 422 | `unknown_field` / `invalid_field` (+ `field`) | Clave o valor inválidos |
| 422 | `invalid_request` | `fields` ausente, vacío o no es un objeto; cuerpo mal formado |
| 422 | `incomplete_deliverable` (+ `missing`) | Faltan requisitos al promover |

Orden de comprobaciones, como RGB-32: proyecto con bloqueo `FOR UPDATE` → fase 3 (409) →
autoridad (403) → validación/completitud (422). Todo rechazo de negocio se devuelve y se audita
(`entity = "preliminary_package"`); el éxito de la edición audita `update` y el de la promoción
`project/promote` (servicio) más `preliminary_package/freeze` con la versión.

## Front

- `lib/preliminary.ts`: contrato tipado, cliente HTTP (`getPreliminaryPackage`,
  `savePreliminaryPackage`, `promotePreliminaryPackage`), etiquetas en español y validación de
  cliente espejo de la del servidor. Incluye una **API simulada para los proyectos `PRY-EJ-*`**
  (datos ficticios y estado en memoria) para que la pantalla de ejemplo sea interactiva sin tocar
  el backend.
- `components/project/preliminary/PreliminaryScreen.tsx` (cliente): estado, recarga del servidor
  tras guardar, vista congelada.
- `PreliminaryForm.tsx`: alternativas (una por línea), coste objetivo, enlaces (una URL por
  línea) y fecha de aprobación; errores junto al campo, foco gestionado, `aria-invalid`,
  `aria-describedby`, etiquetas reales.
- `PreliminaryPromotePanel.tsx`: checklist con «Cumplido»/«Falta» (texto, no solo color),
  razón visible del botón deshabilitado, confirmación, éxito con enlace a la fase 4, 403/409/422
  accesibles.
- En `app/projects/[code]/phase/[phase]/page.tsx`, para la fase 3 se sustituye el panel genérico
  por el paquete; el visor de relieve (RGB-34) sigue debajo. Los `PRY-EJ-*` usan la API simulada.
- Todo en español, tokens del tema (claro y oscuro), sin color como única señal.

## Archivos

Backend:

- `backend/migrations/022_preliminary_packages.sql`
- `backend/app/preliminary/domain/{preliminary_package.py,errors.py,ports.py,validator.py}`
- `backend/app/preliminary/application/{view.py,get_package.py,update_package.py,promote_package.py}`
- `backend/app/preliminary/infrastructure/postgres_preliminary_packages.py`
- `backend/app/api/preliminary_routes.py`, `backend/app/api/dependencies.py`, `backend/app/api/main.py`
- `backend/app/access/domain/{actions.py,policy.py}` (acción `EDIT_PROJECT`)
- `backend/app/lifecycle/application/validators.py` (fase 3)
- Tests espejo en `backend/tests/preliminary/…`, `backend/tests/api/test_preliminary_routes*.py`,
  `backend/tests/access/domain/test_policy.py`, `backend/tests/lifecycle/application/test_validators.py`,
  `backend/tests/test_architecture.py`

Frontend:

- `frontend/lib/preliminary.ts`
- `frontend/components/project/preliminary/{PreliminaryScreen,PreliminaryForm,PreliminaryPromotePanel}.tsx`
- `frontend/app/projects/[code]/phase/[phase]/page.tsx`
- Tests en `frontend/__tests__/lib/preliminary.test.ts`,
  `frontend/__tests__/components/project/preliminary/*.test.tsx`,
  `frontend/__tests__/app/preliminary-phase-page.test.tsx`

Docs: este plan, `implementation_log.md` y pantallazos en `screenshots/` (incompleto, completo
listo para promover y promovido/congelado, claro y oscuro).

## Criterios de aceptación

- [ ] Guardar el paquete en fase 3 con permiso de edición; solo lectura en fase > 3.
- [ ] La checklist informa de lo que falta para promover y el botón solo se habilita al
      director de proyecto con los cuatro puntos.
- [ ] Promover usa `PromotionService`, congela una sola versión 1 de la fase 3 y audita
      (quién, qué, cuándo, versión); un rechazo no deja nada a medias.
- [ ] La IA no puede cambiar el estado ni escribir el paquete.
- [ ] RLS: un estudio no ve ni escribe el paquete de otro.
- [ ] En la fase 3 la sección genérica se sustituye por el paquete real; RGB-36 no se toca.
- [ ] Todo en español, accesible, claro y oscuro, con datos ficticios.
- [ ] `ruff check backend`, `pytest backend`, `npm run lint`, `typecheck`, `test` y `build` en
      verde (o con las fallas de entorno documentadas, nunca ocultas).
- [ ] Pantallazos en `docs/plans/RGB-35/screenshots/` referenciados en el log y en el PR.

## TDD

Rojo → verde → refactor por capa: dominio puro, casos de uso con `create_autospec`, Postgres real
(RLS, carrera de dos promociones, atomicidad), rutas con dobles y con Postgres real, y front con
Jest + Testing Library + `jest-axe`. Los tests se escriben antes del código y se commitean en rojo.
