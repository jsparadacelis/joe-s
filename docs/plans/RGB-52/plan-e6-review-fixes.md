# RGB-52 · Arreglos del visor de relieve tras la auditoría de E6

Rama `e6/relief-review-fixes`, desde `origin/main`. Solo front y documentación; no se toca el backend, Notion ni producción. Todo el código y los tests en inglés; los textos de interfaz en español y con datos ficticios.

Contexto: hallazgos del Tester y seguimientos del Juez de RGB-52 (`implementation_log.md`) y contrato de RGB-33 (`docs/plans/RGB-33/implementation_log.md`).

## Objetivo

Cerrar los puntos de la revisión de E6 sin tocar la pendiente ni su cálculo (decisión de producto pendiente de RGB-26) ni el backend:

1. **RGB-52, el importante.** Cambiar Recorte o Lado con otra referencia escrita consultaba la referencia del relieve anterior (`relief.reference`): el campo mostraba una parcela y el dibujo otra.
2. **RGB-33.** Con la vista recortada, «Altitud en la parcela» y «Desnivel» son de la parte visible y el texto no lo decía.
3. **RGB-52.** Tras un error al volver a consultar quedaba el terreno anterior con los controles ya cambiados.
4. **RGB-52.** «Parcela mayor que la ventana» salía también cuando solo el margen excedía el lado y la parcela cabía entera (`clipped: true`, `parcel_clipped: false`).
5. **RGB-52.** El 503 `cadastre_unavailable` mostraba el mensaje del servidor «Introduce los datos a mano.» dentro del visor, que no tiene ruta manual.
6. **RGB-33.** Desfase de media celda: el WCS entrega cada valor en el centro de su celda y el visor lo colocaba de borde a borde.
7. **RGB-52.** El éxito de la carga no se anunciaba al lector de pantalla.

Fuera de alcance: pendiente y su cálculo, backend, «La de la ficha», el mensaje de 14 caracteres, el botón «Guardar» del entregable y los hallazgos 1 (escala), 5 (validación local), 6 (debounce), 9 (texto de flechas) y 10 (superficie de la parcela entera), que no forman parte de este encargo.

## Decisiones

### 1. Referencia escrita frente a referencia dibujada

Se elige la primera opción del encargo: **cambiar Recorte o Lado vuelve a consultar la referencia escrita, si es válida**, en vez de la del relieve anterior.

- `changeViewWindow` valida el texto actual con `validateCadastralReference` (mismo kernel que «Ver relieve»). Si es válido, consulta esa referencia con el nuevo margen/lado y normaliza el campo (mayúsculas, sin espacios). Si no es válido, no consulta y muestra el error local junto al campo.
- Además, mientras haya un relieve dibujado cuya referencia no coincida con la escrita (mientras se teclea otra, o si la escrita no es válida), se muestra un aviso visible y en región viva: «El relieve mostrado es de X. Para consultar otra referencia, pulsa «Ver relieve».». Así se cumple el invariante «campo y dibujo nunca muestran parcelas distintas **sin avisar**» incluso antes de pulsar nada.
- El aviso usa `Notice` (`role="status"`, tono `warn`), no solo color, y se anuncia en la misma región viva que el resto de mensajes.

### 3. Terreno anterior tras un error

La respuesta más simple y sin ambigüedad: **al fallar la última consulta se retira el relieve anterior** (`setRelief(null)` en el `catch` de la petición vigente). Se libera el WebGL y desaparecen también sus lecturas; queda el aviso de error y los controles, que siguen siendo utilizables. Las respuestas obsoletas de peticiones anteriores se siguen descartando por `requestId` y no retiran el relieve vigente.

### 2. Lecturas de la parte visible

`calculateReadings` sigue igual (no se toca el cálculo de la pendiente). `ReliefReadings` recibe `plotClipped` y, cuando la parcela se cortó, cambia las etiquetas a «Altitud en la parte visible» y «Desnivel de la parte visible». La superficie sigue siendo la de la parcela entera que devuelve el servidor (`plot_area_m2`), como ya documenta el contrato de RGB-33.

### 4. Ventana limitada con la parcela entera

Se separan los dos casos en `ReliefNotices`:

- `clamped && plotClipped`: «Parcela mayor que la ventana: se muestra centrada en su centroide.» y, aparte, «El borde se corta en el límite de la vista.» (textos actuales).
- `clamped && !plotClipped`: «La vista se ha limitado al lado máximo: la parcela cabe entera y se muestra centrada; solo se recorta el margen.».
- `!clamped && plotClipped`: «El borde se corta en el límite de la vista.».

### 5. 503 del Catastro dentro del visor

El visor traduce `cadastre_unavailable` a un texto propio, sin ruta manual: «No se pudo consultar el Catastro. Inténtalo de nuevo más tarde.». Los demás errores conservan el mensaje del servidor (`relief_unavailable`, red, 502…), y 422/404 siguen junto a la referencia.

### 6. Media celda del WCS

El visor recibe del WCS una rejilla cuyos valores son el centro de cada celda, no sus bordes. Se corrige de forma acotada en `heightAt` con una marca opcional en `Relief`:

- `cellCentered?: boolean` (por defecto `false`, para no cambiar el terreno sintético ni los helpers existentes).
- `reliefFromResponse` la pone a `true`.
- Con `cellCentered`, la coordenada local se convierte a índice de celda `(x - x0)/dx - 0,5` (y análogamente al norte) y se acota a `[0, n-1]`; el borde exterior de media celda se queda con el valor del centro más cercano. La interpolación bilineal es la misma.
- Test unitario de `heightAt` con centros exactos y bordes acotados, y test de que la respuesta de la API activa la marca.

La inclinación y la pendiente no cambian: solo se corrige dónde se lee cada altura.

### 7. Anuncio del fin de la carga

En la región `aria-live="polite"` del visor, al pasar a `ready`, se añade un texto solo para lectores de pantalla (`sr-only`): «Relieve cargado.». Al empezar otra consulta desaparece y se anuncia «Cargando relieve…», así que cada carga se vuelve a anunciar.

## Archivos

- `frontend/components/project/relief/ReliefViewer.tsx`: referencia escrita en `changeViewWindow`; aviso de referencia anterior; retirada del relieve al fallar; mensaje propio de `cadastre_unavailable`; anuncio de carga terminada; paso de `plotClipped` a las lecturas.
- `frontend/components/project/relief/ReliefReadings.tsx`: etiquetas de la parte visible.
- `frontend/components/project/relief/ReliefNotices.tsx`: textos separados de ventana limitada y parcela cortada.
- `frontend/lib/relief.ts`: `cellCentered?: boolean` en `Relief` y documentación.
- `frontend/lib/relief-readings.ts`: `heightAt` con rejilla centrada en celda.
- `frontend/lib/relief-api.ts`: marca `cellCentered: true` en la traducción de la respuesta.
- Tests:
  - `frontend/__tests__/components/project/relief/ReliefViewer.test.tsx`: referencia escrita al cambiar Recorte/Lado, aviso de referencia anterior, etiquetas de parte visible, texto de margen, anuncio de carga.
  - `frontend/__tests__/components/project/relief/ReliefViewerApi.test.tsx`: retirada del terreno anterior al fallar, mensaje propio de `cadastre_unavailable`, casos de recorte.
  - `frontend/__tests__/lib/relief-readings.test.ts`: centros de celda y bordes.
  - `frontend/__tests__/lib/relief-api.test.ts`: `cellCentered` en la respuesta traducida.
- `docs/plans/RGB-52/screenshots/e6-*-{claro,oscuro}.png`: pantallazos con build real y datos ficticios.
- `docs/plans/RGB-52/implementation_log-e6-review-fixes.md`: comandos, resultados y referencia a los pantallazos.

## TDD y verificación

1. Escribir primero los tests anteriores y comprobar que fallan por el motivo esperado (rojo). Commit con el plan y los tests en rojo.
2. Implementar hasta verde. Un test existente solo se corrige si su expectativa documentaba el comportamiento erróneo (el texto de «Parcela mayor que la ventana» con la parcela entera), justificándolo en el log.
3. `cd frontend && npm run lint && npm run typecheck && npm test && npm run build` (si Turbopack falla por el `node_modules` enlazado, build con webpack y se indica en el log).
4. Pantallazos claro/oscuro con `next build` + `next start`, un proyecto ficticio y una API simulada con respuestas grabadas/ficticias; Playwright y WebGL por software, sin red a Catastro/IGN ni datos reales.
5. Accesibilidad: avisos con texto además del color, contraste de los tokens existentes, `role=status`/`aria-live` y `axe` en los estados nuevos.
