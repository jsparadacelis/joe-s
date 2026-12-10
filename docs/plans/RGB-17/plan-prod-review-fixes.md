# RGB-17/18 · Arreglos de la revisión en producción del 2026-12-10

Rama `e3/prod-review-fixes`, un solo PR contra `main`. No se despliega ni se escribe en la API
de producción. Los hallazgos vienen de los comentarios de Notion de RGB-17 y RGB-18 fechados el
2026-12-10.

## Alcance y reparto

| # | Hallazgo | Tarea | Capa |
|---|---|---|---|
| 1 | El bloque «Estado» usa el mismo criterio en la ficha editable y en la v1 congelada; la v1 conserva el semáforo de cuando se congeló y, si una v1 antigua no lo tiene, dice «No registrado al congelar» en vez de «—» | RGB-17 | Front |
| 2 | Las fechas de la ficha (firma del contrato y próximo hito) se muestran como dd/mm/aaaa, no en ISO | RGB-17 | Front |
| 3 | Tipología y Escala no llevan «del scoring» al editar Identificación; sí en la vista de lectura | RGB-17 | Front |
| 4 | «Probar con: La de la ficha» usa la referencia de la ficha vigente o de la v1 congelada en proyectos reales; si no hay referencia, el botón desactivado explica por qué | RGB-18 | Front |
| 5 | Comprobar con tests que el formulario de Identificación valida la referencia al pulsar Guardar («ABC», 14 caracteres con los 6 que faltan y foco en el campo) | RGB-18 | Front (tests) |

Sin cambios de estado, sin migraciones, sin auditoría nueva y sin IA. No se tocan el PR #115 ni
el #88.

## Contrato y decisiones

### 1 · Bloque Estado

- El criterio de completitud es el mismo en las dos vistas: un bloque sin obligatorios y con el
  semáforo vacío es «Opcional»; con semáforo es «Completo». La ficha v1 se sirve desde el `sheet`
  resuelto que RGB-19 guarda dentro de `frozen_versions.content` (ya incluye el semáforo del día
  de la congelación, probado en
  `backend/tests/opportunity/application/test_get_project_sheet.py`).
- `SheetBlock` recibe `frozen` desde `ProjectSheet` (`frozen_version !== null`) y, si el semáforo
  está vacío en una vista congelada, muestra el texto «No registrado al congelar». En la ficha
  editable un semáforo vacío sigue siendo «—».
- No se recalcula nunca el semáforo de la v1: se conserva el que se congeló.

### 2 · Fechas

- `sheetValueText` formatea `contract_signed_on` y `next_milestone_on` con `formatDate` de
  `frontend/lib/timing.ts` (dd/mm/aaaa, sin pasar por `Date` ni zonas horarias).
- La edición sigue usando `type=date` e ISO en el PUT; solo cambia la vista de lectura.

### 3 · «del scoring» al editar

- El formulario de edición de Identificación no pinta las etiquetas de origen de Tipología ni
  Escala; la vista de lectura sí las conserva. Se añade un test de regresión; si el código ya lo
  cumple, no se cambia.

### 4 · Referencia catastral del relieve

- `fetchCadastralReference` deja de devolver solo la tabla local de los `PRY-EJ-*`: para un
  proyecto real pide `GET /api/projects/{code}/sheet` (ficha vigente en fase 1, v1 congelada
  desde la fase 2) y extrae `cadastral_reference`. Un 404 `sheet_not_found` equivale a «sin
  referencia».
- La página de fase 2/3 carga esa referencia de forma segura: si la API falla, avisa y deja el
  resto de la página en pie.
- `ReliefViewer`/`ReliefControls`: cuando la referencia de la ficha no existe, el atajo «La de la
  ficha» sigue desactivado y lleva un texto que explica el motivo (con `aria-describedby`).

### 5 · Validación en el formulario

- «ABC» y el foco ya están cubiertos en `SheetBlockEdit.test.tsx`; se añade el caso de 14
  caracteres que explica que faltan 6. No hay código de producción nuevo si el test pasa.

## Archivos

**Front**
- `frontend/lib/sheet.ts`: fechas de la ficha y extracción de la referencia catastral.
- `frontend/lib/projects.ts`: `fetchCadastralReference` contra la ficha real.
- `frontend/app/projects/[code]/phase/[phase]/page.tsx`: carga segura de la referencia.
- `frontend/components/project/sheet/SheetBlock.tsx` y `ProjectSheet.tsx`: vista congelada.
- `frontend/components/project/relief/ReliefViewer.tsx` y `ReliefControls.tsx`: motivo del atajo
  desactivado.
- `frontend/__tests__/`: `lib/sheet.test.ts`, `lib/projects.test.ts`, `SheetBlock.test.tsx`,
  `SheetBlockEdit.test.tsx`, `ProjectSheet.test.tsx` (si hace falta), `ReliefViewer*.test.tsx` y
  la página de fase.

**Docs**
- Este plan, `docs/plans/RGB-17/implementation_log.md`, `docs/plans/RGB-18/implementation_log.md`
  y `docs/plans/RGB-17/screenshots/` (claro y oscuro, datos ficticios).

## Verificación

- Rojo → verde en los tests nuevos de front (Jest + Testing Library).
- `ruff check backend`, `pytest backend`, y en `frontend/`: `lint`, `typecheck`, `test`, `build`.
- Pantallazos con el build real y una base local ficticia: ficha v1 con fechas dd/mm/aaaa y
  semáforo no registrado, edición de Identificación sin «del scoring», relieve con la referencia
  de la ficha y atajo activo, y error de referencia de 14 caracteres.
- PR único con el título «RGB-17/18»; sin merge y sin despliegue.
