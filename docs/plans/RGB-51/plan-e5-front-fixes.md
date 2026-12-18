# E5 · Arreglos de front de la auditoría (RGB-28, RGB-32, RGB-51)

Rama `e5/front-review-fixes` desde `main`. Solo front (`frontend/`); sin cambios de backend ni del JSON de paridad del catálogo (`backend/tests/technical_data/domain/catalog_cases.json`). TDD: primero los tests en rojo, luego el código.

## Arreglos

| # | Tarea | Problema (auditoría 2026-12-03) | Arreglo | Archivos |
|---|---|---|---|---|
| 1 | RGB-28 | Un dato introducido a mano muestra «Catastro» como origen: `DatumRow` pinta `definition.origin` e ignora `datum.source`. | Cada definición del front sabe su `source` del catálogo (mismo id que el servidor). `originLabel(definition, datum)`: si el dato trae un `source` distinto del del catálogo, se muestra su nombre («Manual», «Catastro»…); si coincide o no trae (`PRY-EJ`), el origen del catálogo. La línea «Valor de …» de un dato editado usa el mismo texto. | `lib/technical-data.ts`, `components/project/technical-data/DatumRow.tsx` |
| 2 | RGB-26 | La pendiente sale «Calculado» sin decir que es una estimación gruesa (Open-Meteo, malla ~90 m). | Regla de presentación del front: `isEstimate(datum)` para `slope` y `slopeType` (el tipo se deriva de la pendiente) con valor, sin editar y con el origen del catálogo. La fila dice «Calculado · estimación» y añade la explicación «Estimación con una malla de unos 90 m; puede no reflejar parcelas pequeñas», visible y enlazada con `aria-describedby`. | `lib/technical-data.ts`, `DatumRow.tsx` |
| 3 | RGB-32 | «Aprobación del cliente» dice «Opcional» y promover la exige. | Se marca obligatoria (`aria-required`, pista «Obligatorio: no puede quedar en «Pendiente»»). `REQUIRED_BRIEF_FIELDS` no cambia (son los cinco de `completeness.missing`). Se corrige el test que exigía «Opcional», justificándolo. | `components/project/brief/BriefForm.tsx` |
| 4 | RGB-32 | Tras «Obtener datos técnicos» el panel de promoción sigue con «Falta: Datos técnicos obtenidos» hasta recargar. | Contexto cliente `TechnicalDataSync` que envuelve editor y brief en la página. El editor avisa tras cada cambio aceptado de la hoja (consulta, edición, verificación, restaurar, marcar todo); `BriefScreen` vuelve a pedir el brief y actualiza solo lo que calcula el servidor (`completeness`, `permissions`, `technical_data`) sin tocar los borradores del formulario. | `components/project/technical-data/TechnicalDataSync.tsx` (nuevo), `TechnicalDataEditor.tsx`, `components/project/brief/BriefScreen.tsx`, `app/projects/[code]/phase/[phase]/page.tsx` |
| 5 | RGB-51 | Sin aviso si la referencia consultada no es la de la ficha. | Nueva prop `sheetReference`. Aviso no bloqueante «La referencia consultada no coincide con la de la ficha: …» comparando tras normalizar (recortar, mayúsculas, sin espacios) la referencia del campo y la de la última consulta guardada con la de la ficha. | `lib/cadastral-reference.ts`, `TechnicalDataEditor.tsx`, `page.tsx` |
| 6 | RGB-51 | El aviso «No se pudieron rellenar» vive solo en el estado y se pierde al recargar. | Se deriva de los datos: con una consulta hecha, los datos de origen automático (no de planeamiento) que siguen vacíos, con la misma frase de ruta manual. Solo en modo edición. | `lib/technical-data.ts`, `TechnicalDataEditor.tsx` |
| 7 | RGB-51 | «25 sin verificar» cuenta los datos vacíos. | `countPending` ignora los vacíos; `countEmpty` nuevo y chip «N sin dato» en el resumen. | `lib/technical-data.ts`, `VerificationSummary.tsx`, `TechnicalDataEditor.tsx` |
| 8 | RGB-51 | «Todos editables» fijo aunque la fase esté cerrada. | La descripción depende del modo: edición, solo lectura (fase cerrada o 403/409) y vista previa. | `TechnicalDataEditor.tsx` |

## Tests

- `__tests__/lib/technical-data.test.ts`: `originLabel`, `isEstimate`, `countPending` sin vacíos, `countEmpty`, `unfilledAfterQuery`.
- `__tests__/lib/cadastral-reference.test.ts`: `sameCadastralReference`.
- `__tests__/components/project/technical-data/TechnicalDataEditorE5.test.tsx` (nuevo): origen real en la fila, estimación de la pendiente, aviso de referencia distinta, aviso derivado tras recargar, conteos, texto por modo, aviso a `TechnicalDataSync`.
- `__tests__/components/project/brief/BriefForm.test.tsx`: aprobación obligatoria.
- `__tests__/components/project/brief/BriefScreenSync.test.tsx` (nuevo): el panel se actualiza sin recargar y sin perder borradores.

## Verificación

`lint`, `typecheck`, `test`, `build`; build real con un proyecto ficticio (`PRY-EJ`) y datos simulados; pantallazos claro y oscuro en `docs/plans/RGB-51/screenshots/e5-*`.
