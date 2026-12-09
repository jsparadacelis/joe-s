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
