# E5 · Registro de implementación de los arreglos de front (RGB-28, RGB-26, RGB-32, RGB-51)

Rama `e5/front-review-fixes`. Solo front (`frontend/`) y documentación; **no** se tocó el backend ni `backend/tests/technical_data/domain/catalog_cases.json`. Tests y comentarios en inglés, interfaz en español, datos ficticios (`PRY-EJ-101`).

## Punto de partida

La rama traía el plan (`plan-e5-front-fixes.md`) y los tests en rojo en un commit, más trabajo a medias sin commitear (incluido `TechnicalDataSync.tsx`). Se revisó, se guardó tal cual en un commit WIP y se rebasó sobre `origin/main`:

```
git add -A
git commit -m "RGB-51: E5 front fixes, work in progress"   # 942c4f9
git fetch origin
git rebase origin/main                                      # sin conflictos
```

## Qué se hizo (los 8 puntos)

1. **RGB-28 · origen real del dato.** `DatumDefinition` lleva el `source` del catálogo (mismos ids que el servidor). `originLabel(definition, datum)` devuelve el nombre del origen real cuando el dato trae otro (`manual` → «Manual»), y el origen detallado del catálogo cuando coincide o no trae (`PRY-EJ`). `DatumRow` lo usa en la fila y en «Valor de …». (`lib/technical-data.ts`, `DatumRow.tsx`)
2. **RGB-26 · pendiente como estimación.** `isEstimate(definition, datum)` para `slope` y `slopeType` con valor, sin editar y del origen del catálogo. La fila muestra «Calculado · estimación» y la nota «Estimación con una malla de unos 90 m; puede no reflejar parcelas pequeñas», enlazada al control con `aria-describedby`. (`lib/technical-data.ts`, `DatumRow.tsx`)
3. **RGB-32 · aprobación del cliente obligatoria.** Se marca `aria-required` y la pista «Obligatorio: no puede quedar en «Pendiente» para promover». **`REQUIRED_BRIEF_FIELDS` no cambia** (siguen siendo los cinco de `completeness.missing`). Se corrigió, justificándolo, el test que exigía «Opcional». (`BriefForm.tsx`, `BriefForm.test.tsx`)
4. **RGB-32 · el brief se actualiza sin recargar.** Nuevo contexto cliente `TechnicalDataSync` que envuelve editor y brief en la página. El editor avisa tras cada cambio aceptado (consulta, edición, verificación, restaurar, «Marcar todo»); `BriefScreen` vuelve a pedir el brief y sustituye solo `completeness`, `permissions` y `technical_data`, sin tocar los borradores del formulario ni recargar la página. (`TechnicalDataSync.tsx`, `TechnicalDataEditor.tsx`, `BriefScreen.tsx`, `page.tsx`)
5. **RGB-51 · referencia consultada distinta de la ficha.** Nueva prop `sheetReference` y aviso no bloqueante al comparar (normalizando) la referencia del campo o la de la última consulta guardada con la de la ficha. Solo compara referencias completas, para no avisar a cada tecla. La consulta sigue funcionando. (`lib/cadastral-reference.ts`, `TechnicalDataEditor.tsx`, `page.tsx`)
6. **RGB-51 · «No se pudieron rellenar» sobrevive a la recarga.** Se deriva de los datos: con consulta hecha, los datos automáticos (no de planeamiento) que siguen vacíos, con la misma frase de ruta manual; solo en modo edición. (`lib/technical-data.ts`, `TechnicalDataEditor.tsx`)
7. **RGB-51 · «N sin verificar» ya no cuenta los vacíos.** `countPending` ignora los vacíos; `countEmpty` cuenta los que no tienen dato y se muestra un chip «N sin dato». (`lib/technical-data.ts`, `VerificationSummary.tsx`, `TechnicalDataEditor.tsx`)
8. **RGB-51 · descripción según el modo.** Edición, solo lectura (fase cerrada o 403/409) y vista previa tienen textos distintos. (`TechnicalDataEditor.tsx`)

### Accesibilidad

- Los avisos nuevos usan `Notice`: `role="status"` (polite) o `role="alert"` para errores, dentro de la región `aria-live` existente.
- La explicación de la estimación va enlazada con `aria-describedby` al campo; el origen visible también.
- Ningún estado nuevo usa el color como única señal: «Cumplido/Falta», «sin dato», «estimación» y los avisos son texto.
- Todo con tokens del tema (`text-warn`, `bg-warn-soft`, `text-muted`…), que ya cumplen contraste en claro y oscuro; se comprobó en los pantallazos de ambos temas.

## Tests

- Tests nuevos del plan: `__tests__/lib/technical-data-review-fixes.test.ts`, `__tests__/components/project/technical-data/TechnicalDataEditorReviewFixes.test.tsx`, `__tests__/components/project/brief/BriefScreenSync.test.tsx`.
- Se ajustaron los recuentos existentes (`26` → `19`/`18`/`3`) porque ahora los datos vacíos no son «sin verificar» (punto 7), y el aviso de «no mapeado» se prueba con hojas cuyos datos automáticos están rellenos, ya que ahora se deriva de los datos (punto 6). No se debilitó ninguna aserción: los tests siguen comprobando el comportamiento nuevo.
- El test de `BriefForm` que exigía «Opcional» en la aprobación se corrigió porque contradecía al panel de promoción; ahora exige `aria-required` y la pista de obligatorio (punto 3).

## Comandos y resultados (en `frontend/`)

| Comando | Resultado |
|---|---|
| `npm test` | **153 suites, 3372 tests en verde** |
| `npm run lint` | 0 errores; 2 avisos preexistentes (`auth.test.ts`, `_omit` sin usar) |
| `npm run typecheck` | verde |
| `npm run build` | verde (Next.js 16, build de producción) |

## Pantallazos

Build real (`npm run build && npm start`), navegador Chromium (Playwright, `es-ES`, 1440 px), claro y oscuro, con el proyecto ficticio **`PRY-EJ-101`** y datos simulados servidos por un stub temporal fuera del repo (nunca datos reales, ni red hacia servicios externos):

- [`screenshots/e5-technical-data-claro.png`](screenshots/e5-technical-data-claro.png) y [`e5-technical-data-oscuro.png`](screenshots/e5-technical-data-oscuro.png): hoja con «Manual» en un dato escrito a mano, «Calculado · estimación» en pendiente y tipo, aviso de consulta con otra referencia y «No se pudieron rellenar: Clase, Altitud», chips «20 sin verificar / 2 sin dato / 2 editados» y la descripción de edición.
- [`screenshots/e5-brief-claro.png`](screenshots/e5-brief-claro.png) y [`e5-brief-oscuro.png`](screenshots/e5-brief-oscuro.png): brief tras «Volver a consultar», con el panel de promoción ya actualizado («Datos técnicos obtenidos: Cumplido», «Falta 1 requisito» por la aprobación) sin recargar, y la aprobación del cliente marcada como obligatoria con su pista.

El stub y el script de capturas quedaron fuera del repo (scratchpad); los procesos se pararon al terminar.

## Alcance respetado

- Sin cambios de backend ni del JSON de paridad del catálogo.
- No se cambiaron los cortes de las categorías, ni quién edita los datos técnicos, ni `REQUIRED_BRIEF_FIELDS`.
- Ninguna acción de IA cambia el estado de un proyecto.
