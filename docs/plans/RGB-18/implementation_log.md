# RGB-18 · Registro de implementación

## 2026-10-26

TDD: casos compartidos y tests en rojo (el módulo no existía), luego el módulo.

- Back: `validate_cadastral_reference` / `normalize_cadastral_reference` con 16 casos compartidos (válida, minúsculas, espacios exteriores e interiores, tabulador y espacio duro, 14 de parcela, corta, larga, vacía, solo espacios, guiones, símbolos, tilde, `ß`, símbolo con longitud errónea, carácter de control) y códigos de error estables. 31 tests.
- Front: `lib/cadastral-reference.ts` con los mismos casos; `isValidCadastralReference` delega en él. Los 1814 tests anteriores siguen verdes sin cambios (el caso «espacio interior» de `technical-data.test.ts` se sigue rechazando, ahora por longitud). 1845 en total; lint, `typecheck` y `build` en verde.
- Sin cambios de interfaz, así que no hay pantallazos.
- Un hallazgo de diseño: pasar a mayúsculas antes de validar convertiría `ß` en `SS`; por eso la comprobación de caracteres va antes. Hay un caso compartido que lo fija.
- Sin veredicto de Juez independiente.

## Revisión E3 (2026-12-09)

Correcciones de la auditoría en vivo de RGB-17/18/19, en la rama `e3/review-fixes`. TDD: primero los tests en rojo, después el código.

- **Kernel compartido.** Las reglas puras (normalizar, validar, códigos y mensajes) pasan a `backend/app/shared/domain/cadastral_reference.py`. `backend/app/external_data/domain/cadastral_reference.py` queda como reexportación para no romper los casos de uso ni los tests de `external_data`, y el dominio de `opportunity` importa el kernel compartido en vez de otro contexto delimitado. Un test de arquitectura fija las dos cosas.
- **La ficha valida la referencia.** `PUT /api/projects/{code}/sheet` ya no guarda «ABC»: `_validate_value` llama a `validate_cadastral_reference` y traduce `InvalidCadastralReference` a `InvalidSheetField`, así que responde 422 `invalid_field` con `field: "cadastral_reference"` y el mensaje de 20 caracteres (14 + 6). Un valor en blanco sigue borrando el campo y una referencia válida se guarda normalizada. Tests de dominio y de ruta con el caso de uso real.
- **Formulario de la ficha.** `SheetBlockForm` valida la referencia antes de enviar, enfoca el campo y muestra el mismo mensaje del módulo; envía el valor normalizado (mayúsculas, sin espacios). No hay petición si la referencia no es válida.
- **Relieve.** `ReliefViewer` usa `validateCadastralReference` en vez de la comprobación de longitud: una referencia de 14 caracteres explica que es la de la parcela y que faltan 6, y una de 20 con símbolos habla de letras y números. El mensaje genérico «debe tener 20 caracteres» desaparece de la pantalla.
- Pantallazos con el build real, API real y datos ficticios (`screenshots/`): `sheet-format-error-*` (ficha, «ABC») y `relief-format-error-*` (relieve, 14 caracteres), claro y oscuro.
- Suites: back **4175** tests y front **3109**, en verde; `ruff`, `lint` y `typecheck` limpios. El test de `ReliefViewerApi` y los de `ReliefViewerInput`/`ReliefViewer` se actualizan al mensaje nuevo (antes fijaban el genérico); no se debilita ninguna aserción.

---

## Arreglos de la revisión en producción (2026-12-10)

Hallazgos de los comentarios de Notion del 2026-12-10, en la rama `e3/prod-review-fixes` (plan: `docs/plans/RGB-17/plan-prod-review-fixes.md`). deepseek escribió el plan y los tests en rojo (commit `f06e4ba`) y se quedó sin créditos; Claude implementó el código de producción.

- **«Probar con: La de la ficha» con la ficha real.** `fetchCadastralReference` (`frontend/lib/projects.ts`) sigue usando la tabla local para los `PRY-EJ-*` (sin red); para un proyecto real pide `GET /api/projects/{code}/sheet` (ficha vigente o v1 congelada) y extrae la referencia con `sheetCadastralReference` (`frontend/lib/sheet.ts`). Un 404 `sheet_not_found` es «sin referencia»; cualquier otro fallo se lanza.
- **Carga segura en la página de fase.** `app/projects/[code]/phase/[phase]/page.tsx` carga la referencia en las fases 2 y 3 con `loadCadastralReference`: si la API falla, avisa con «No se pudo cargar la referencia catastral de la ficha.» y el motivo, y el resto de la página sigue en pie.
- **Atajo desactivado con motivo.** `ReliefShortcut` admite `unavailable`; `ReliefControls` pinta ese texto junto al botón desactivado y lo enlaza con `aria-describedby`. `ReliefViewer` lo rellena para «La de la ficha»: «La ficha no tiene referencia catastral.».
- **Validación al guardar.** Test nuevo en `SheetBlockEdit.test.tsx` para una referencia de 14 caracteres (explica que faltan 6, no guarda y enfoca el campo). Pasaba ya; sin cambios de producción.
- Archivos: `frontend/lib/projects.ts`, `frontend/lib/sheet.ts`, `frontend/app/projects/[code]/phase/[phase]/page.tsx`, `frontend/components/project/relief/ReliefControls.tsx`, `frontend/components/project/relief/ReliefViewer.tsx`.
- Tests: `__tests__/lib/projects.test.ts` y `__tests__/lib/sheet.test.ts` (referencia), `__tests__/components/project/relief/ReliefViewer.test.tsx` (motivo accesible) y, añadidos por el Desarrollador porque el plan los pedía y no estaban, tres tests de página en `__tests__/app/projects.test.tsx` (referencia de la ficha real, 404 sin error y fallo 500 con aviso y página en pie, con axe).
- Test corregido con justificación: el stub de `__tests__/app/brief-phase-page.test.tsx` respondía a `/sheet` con el JSON del proyecto, porque la fase 2 no pedía la ficha. Ahora la pide, así que el stub responde 404 `sheet_not_found`. No cambia ninguna aserción.
- Suite front: **3195** tests en verde; `lint` sin errores, `typecheck` y `build` limpios. Backend sin cambios.
