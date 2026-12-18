# E5 · El tipo de pendiente sigue a la pendiente en pantalla (front, RGB-28)

Rama `e5/slope-type-sync`, desde `origin/main` (incluye el PR #126: el servidor recalcula
`slopeType` al editar, restaurar o refrescar `slope`). Solo front: no cambia el backend, ni las
reglas de producto (qué pendiente cuenta, cortes, promoción o permisos), ni producción, Notion
o Supabase.

## Problema

`PUT /technical-data/{field}` y `POST .../restore` siguen devolviendo solo el dato pedido. Tras
editar o restaurar la pendiente, el editor pinta ese dato pero conserva el `slopeType` anterior
hasta recargar la página. Además, `isEstimate` marca el `slopeType` como «estimación» aunque la
pendiente vigente la haya puesto una persona.

## Plan

1. **Tests primero** (en rojo):
   - `frontend/__tests__/lib/technical-data-review-fixes.test.ts`: cortes de `slopeTypeFor`
     idénticos al servidor y `isEstimate` del tipo dependiente de la pendiente.
   - `frontend/__tests__/components/project/technical-data/TechnicalDataEditorReviewFixes.test.tsx`:
     tras editar o restaurar `slope`, se vuelve a pedir la hoja y solo se sustituye `slopeType`
     (el resto de datos y un borrador de otra fila no se tocan); el tipo junto a una pendiente
     editada no lleva la nota de estimación.
   - `frontend/__tests__/lib/technical-data-api.test.ts`: el api de ejemplo deriva el tipo al
     editar/restaurar la pendiente, lo conserva si una persona lo eligió y no deriva con una
     pendiente vacía.
2. **Código**:
   - `frontend/lib/technical-data.ts`: `slopeTypeFor` con los mismos cortes que
     `backend/app/shared/domain/slope.py` (3, 10, 20; 35 % sigue siendo «Pronunciada»),
     `withDerivedSlopeType` para los datos ficticios y `isEstimate(definition, datum, slope)`
     con la regla nueva.
   - `frontend/lib/technical-data-api.ts`: el api de ejemplo aplica la regla al editar,
     restaurar y refrescar, respetando el tipo elegido.
   - `frontend/components/project/technical-data/{DatumRow,GroupPanel}.tsx`: la fila recibe la
     pendiente vigente para decidir la nota de estimación.
   - `frontend/components/project/technical-data/TechnicalDataEditor.tsx`: tras guardar
     `slope`, `client.load` y reemplazo únicamente de `slopeType`; nunca se reemplaza el resto
     de la hoja.
3. **Verificación**: `npm run lint`, `npm run typecheck`, `npm test`, build de producción y
   pantallazos claro/oscuro con `PRY-EJ-004` (fase 2, datos ficticios) tras editar la pendiente.
4. **Cierre**: commits con el prefijo `RGB-28:`, push de la rama y PR sin mergear.

## Archivos tocados

- `frontend/lib/technical-data.ts`
- `frontend/lib/technical-data-api.ts`
- `frontend/components/project/technical-data/TechnicalDataEditor.tsx`
- `frontend/components/project/technical-data/DatumRow.tsx`
- `frontend/components/project/technical-data/GroupPanel.tsx`
- Tests y helper del api falsa en `frontend/__tests__/`
- `docs/plans/RGB-28/plan-e5-slope-sync.md`,
  `docs/plans/RGB-28/implementation_log-e5-slope-sync.md` y
  `docs/plans/RGB-28/screenshots/e5-slope-sync-{claro,oscuro}.png`
