# RGB-17a · Registro del Tester (dos rondas)

Rama `feat/RGB-17-sheet-read`. Verificación de punta a punta con el build real de Next (`next build` + `next start` en el 3010, `NEXT_PUBLIC_API_URL=http://localhost:8000`) contra el back real (uvicorn) y el Postgres local de docker `back-db-1` (puerto 54329, migraciones al día). Solo local: nada de Supabase, Cloud Run ni Vercel. Datos ficticios. El Tester no tocó código de producción ni de tests. Veredicto del Juez: pendiente.

**Segunda ronda:** tras los cambios del Desarrollador (`traffic_light` opcional con source `auto`, etiquetas «automático»/«del scoring», `break-words`, aviso de error con prefijo) se reconstruyó el front, se reinició uvicorn (puerto 8001 tras un proxy de fallos en el 8000, Next en el 3010) y se repitió todo con datos ficticios, sin interceptar peticiones. Todos los pantallazos se regeneraron.

## Qué se hizo (17a)

Ficha del proyecto de solo lectura en la fase 1: `GET /api/projects/{code}/sheet` (dominio `project_sheet.py`, caso de uso `get_project_sheet.py`, adaptador Postgres, ruta y cableado) y, en el front, `lib/sheet.ts` y `components/project/sheet/` (`ProjectSheet`, `SheetBlock`) montados en `/projects/[code]/phase/1` para proyectos reales. Ocho bloques, 20 obligatorios (el semáforo es opcional y automático); los campos «del scoring» se leen de la oportunidad, del plan confirmado y del scoring; los manuales salen vacíos y marcados hasta RGB-17b.

## Decisiones

- La completitud la calcula el dominio (un campo cuenta si no es nulo ni solo espacios); el front solo pinta.
- El back no copia los campos «del scoring» al contenido del entregable: fuente única.
- La ficha no tumba la página: 404 `sheet_not_found` se muestra como «Todavía no hay ficha para este proyecto.» y cualquier otro fallo de la API como aviso `role=alert` («No se pudo cargar la ficha del proyecto.» + motivo).
- Los proyectos de ejemplo conservan su vista (sin ficha).

## Ejecutado

- Cifras de tests aportadas por el Desarrollador (no reejecutadas por el Tester): back **1154**, front **1664**, en verde.
- `next build` en verde con la API en `localhost:8000`.
- Datos sembrados por la API (nada de SQL a mano): estudio de desarrollo, 6 oportunidades ficticias con scoring y promoción a Inicio con `POST /start` en local: `PRY-2026-916` (industrial, media), `917` (vivienda unifamiliar, pequeña), `918` (rehabilitación, grande, plan de 1 semana por fase, textos de 120/120/200 caracteres), `920` (textos de 120/120/200 caracteres sin espacios), `921` (HTML y comillas en los textos); `PRY-2026-919` se queda en fase 0.
- Para provocar fallos sin interceptar el navegador, un proxy local en el 8000 reenvía al uvicorn (8001) y, a petición, responde 500 (con y sin cuerpo `detail`), cierra la conexión, devuelve HTML, una forma errónea o tarda 20 s solo en `/sheet`. El navegador y el servidor de Next hablan con el proxy como con una API real.
- Playwright (Chromium, `es-ES`), claro y oscuro, con axe-core (wcag2a/aa/21aa y best-practice; en una segunda pasada, todas las reglas): sin violaciones en ficha recién promovida, otros campos, textos largos, fase 0 sin ficha y error.
- Procesos parados al terminar (uvicorn, proxy, next del 3010). `back-db-1` ya existía y se deja como estaba. El `next-server` del 3000 es ajeno y no se tocó.

## Criterios

| Criterio | Resultado |
|---|---|
| Los campos obligatorios vacíos se marcan | **Cumple.** Cada vacío obligatorio muestra «Obligatorio · falta» (texto, no solo color) y se repite en el resumen «Faltan por rellenar:» (13 en la ficha recién promovida). Los opcionales vacíos (Equipo, Colaboradores externos) llevan «—», sin marca. |
| Cada bloque indica si está completo o cuántos faltan | **Cumple.** Cada bloque lleva «Falta 1», «Faltan N» o «Completo»; en la ficha recién promovida: Identificación falta 1, Encargo 3, Gobierno 3, Cliente 1, Tiempo 2, Riesgo 2, Información 1 y **Estado «Completo»** (sin obligatorios); resumen «35 % completa · 7 de 20». Un bloque manual completo no se puede ver hasta 17b. |
| Etiqueta «del scoring» | **Cumple.** Nombre, cliente, ubicación, tipología, escala y plan confirmado llevan «del scoring»; el código y el semáforo llevan «automático» (el semáforo vacío muestra «—» sin etiqueta). |
| 404 claros | **Cumple.** API: `project_not_found` («No existe el proyecto PRY-2026-999.») y `sheet_not_found` («El proyecto aún no tiene ficha: es una oportunidad (fase 0).»). Pantalla: proyecto inexistente, 404 de Next; fase 0, «Todavía no hay ficha para este proyecto.» |
| Ninguna acción de IA cambia el estado; sin escrituras | **Cumple.** Sin peticiones distintas de GET al cargar la página (medido en claro y oscuro) y sin errores de consola. |

## Pruebas adicionales

- **Contraste y tema:** axe sin violaciones de contraste en claro y oscuro; las marcas rojas/ámbar/gris se leen en ambos.
- **Teclado:** la ficha no tiene elementos interactivos (0 focusables dentro); el orden de tabulación recorre el menú, las pestañas, las fases y «Guardar» del entregable sin trampas ni foco perdido. Hay «Saltar al contenido».
- **Lector de pantalla (árbol de roles, no un lector real):** h1 → h2 «Entregable · Inicio» → h2 «Ficha del proyecto» → h3 por bloque; cada bloque es una `section` con nombre (`aria-labelledby`); el resumen es `role=status` `aria-live=polite`; el aviso de error es `role=alert`. Las etiquetas y valores son `span` en un `li` (no una lista de definiciones): se leen en orden, sin asociación programática (hallazgo 8).
- **Anchos de escritorio:** 1024, 1280, 1440 y 1920 px, sin desbordamiento horizontal con textos normales ni con los largos con espacios (120/120/200). A 640 px tampoco. Con textos de 120 caracteres sin espacios la ficha ya no desborda (ver hallazgo 3).
- **Plan de 1 semana:** «7 semanas» en total y «1 semana» (singular) por fase.
- **HTML en los textos:** `<b>`, `<script>` y comillas se muestran como texto; 0 elementos inyectados.
- **Errores del back con la página real:** 500 sin cuerpo → «No se pudo cargar la ficha del proyecto. Ocurrió un error inesperado. Inténtalo de nuevo.»; 500 con `detail` → «No se pudo cargar la ficha del proyecto. La base de datos no responde.»; conexión cortada → «No se pudo conectar con el servidor…»; HTML o forma inválida → «La respuesta de la ficha no es válida. Inténtalo de nuevo.». Siempre `role=alert`, y el resto de la página (fases, entregable) sigue funcionando.
- **Vistas:** la ficha no aparece en las fases 0, 2 ni en proyectos distintos de la fase 1 (solo en `/phase/1`).

## Hallazgos

Severidad: Bloqueante, Alta, Media, Baja, Info. **No hay bloqueantes ni altos.**

### Resueltos y reverificados en la segunda ronda

1. **Baja, resuelto.** Semáforo vacío con «Obligatorio · falta» y «del scoring»: ahora es opcional, source `auto`, muestra «—» y la etiqueta «automático» solo en campos auto con valor; «del scoring» solo con source `scoring` y valor (6 en la ficha recién promovida: nombre, cliente, ubicación, tipología, escala, plan).
2. **Media, resuelto.** El bloque «Estado» ya sale «Completo» (0 de 0) y la ficha recién promovida marca **35 % · 7 de 20** (API y pantalla); ya no bloquea la completitud para RGB-19.
3. **Baja, resuelto en la ficha.** Con 120 caracteres sin espacios (`PRY-2026-920`) ninguna fila de la ficha desborda (0 elementos fuera de 1280 px). Sigue abierto, **fuera de alcance y previo a la tarea**, que el `h1` y el subtítulo de la cabecera desbordan la página (`scrollWidth` 2234) en todas las fases.
4. **Baja, resuelto.** El aviso dice «No se pudo cargar la ficha del proyecto.» seguido del motivo (con y sin `detail`), con `role=alert`. No hay botón de reintentar (mejora opcional).
6. **Baja, resuelto.** La etiqueta del plan confirmado va junto a «65 semanas» (ya no queda sola bajo las filas).

### Seguimientos abiertos (a propósito)

5. **Baja.** No hay límite de tiempo en la carga de la ficha: con 20 s de retraso en `/sheet`, toda la página espera 20 s (la petición se hace en el servidor, en serie con el resto).
8. **Info.** Etiqueta y valor no están asociados semánticamente (no hay `dl`/`dt`/`dd`); un lector los lee en orden. El porcentaje se lee fragmentado en el árbol de accesibilidad.
7. **Info.** El entregable de la fase 1 sigue mostrando «Guardar» encima de una ficha «solo lectura», también en el estado de error (hasta 17b).
9. **Info.** El ejemplo del contrato del plan (16 obligatorios) no coincide con la realidad (20); es solo un ejemplo del plan.
10. **Info.** A 360 px el shell desborda por la barra lateral fija (previo; plataforma de escritorio).
11. **Info (entorno).** Hay un `next-server` ajeno en el puerto 3000; la verificación usó el 3010.
12. **Info (previo).** Cabecera con textos sin espacios: ver hallazgo 3.

### Regresiones

Ninguna: axe sin violaciones en claro y oscuro (ficha recién promovida, otros campos, textos largos, fase 0 y error), sin desbordamiento a 1024, 1280, 1440 y 1920 px salvo la cabecera del hallazgo 3, sin peticiones distintas de GET y sin errores de consola.

## Pantallazos

[screenshots/](screenshots/), 1280 px, página completa (el menú lateral sticky aparece partido por la captura), claro y oscuro, con el build real y la API real, datos ficticios:

- `sheet-fresh-light.png` / `sheet-fresh-dark.png`: ficha recién promovida (`PRY-2026-916`), 35 % (7 de 20), bloque Estado «Completo».
- `sheet-other-light.png` / `sheet-other-dark.png`: otra tipología y escala (`PRY-2026-917`).
- `sheet-long-oneweek-light.png` / `sheet-long-oneweek-dark.png`: textos largos y plan de 1 semana por fase (`PRY-2026-918`).
- `sheet-phase0-light.png` / `sheet-phase0-dark.png`: fase 0, «Todavía no hay ficha para este proyecto.» (`PRY-2026-919`).
- `sheet-error-light.png` / `sheet-error-dark.png`: el back responde 500 en la ficha.

## No verificado

Supabase, Cloud Run, Vercel (prohibido); roles reales por sesión (RGB-2/4); lector de pantalla real (solo árbol de roles y axe); el «Completo» de un bloque en la interfaz real (solo en tests hasta 17b); reejecución de las suites (cifras del Desarrollador).

## Veredicto del Juez

**APROBADO** (RGB-17a, ficha de solo lectura).

Cifras que obtuvo el Juez, ejecutadas de nuevo: `ruff check backend` sin errores; `pytest backend -q` con `DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb`, 1154 pasan, 0 saltados ni fallidos; `npm --prefix frontend run lint` y `typecheck` limpios; `npm --prefix frontend test`, 74 suites y 1664 tests en verde.

Razones:
- Criterio 1 (obligatorios vacíos marcados): cumple. Cada vacío obligatorio lleva «Obligatorio · falta» en texto y se repite en el resumen (comprobado en los pantallazos).
- Criterio 2 (cada bloque indica completo o cuántos faltan): cumple. Aparecen «Falta 1», «Faltan N» y «Completo» (Estado, 0 de 0). El resumen dice 35 % · 7 de 20.
- DDD: dominio puro (`project_sheet.py` no importa nada externo), caso de uso con puertos, adaptador Postgres y test de arquitectura ampliado.
- RLS: la ruta lee dentro de `study_transaction`, y hay tests contra Postgres real de que otro estudio no ve el proyecto ni el contenido.
- Solo lectura: un único GET, sin migración, sin cambio de estado y sin IA.
- Idioma: código en inglés, interfaz en español, datos ficticios.
- TDD: hay tests de dominio, caso de uso, rutas, infraestructura y front para cada pieza. El cambio por el semáforo (opcional y `auto`) está justificado en el plan y en el log, y no debilita los tests: corrige un requisito que impedía completar la ficha.
- Pantallazos: 10 archivos en `screenshots/`, en claro y oscuro, referenciados en el log. Los dos de `sheet-fresh` que abrió el Juez corresponden al cambio actual (35 %, bloque Estado «Completo», etiquetas «del scoring» y «automático»).
- Los hallazgos abiertos (5 timeout, 8 `dl`, 3/12 cabecera que desborda, 9 ejemplo del plan) son seguimientos, ninguno bloqueante.

Seguimientos:
1. Poner un límite de tiempo a la carga de la ficha (hallazgo 5).
2. Usar `dl`/`dt`/`dd` para asociar etiqueta y valor (hallazgo 8).
3. Arreglar el desbordamiento de la cabecera con textos sin espacios (previo a la tarea).
4. Corregir el ejemplo del contrato del plan: dice 16 obligatorios y son 20.
5. «Guardar» encima de una ficha de solo lectura queda hasta 17b.
6. `.mcp.json` está sin seguimiento y no es parte de la tarea: no incluirlo en el commit ni en el PR (conviene añadirlo a `.gitignore`).

---

# RGB-17b · Registro del Tester

Rama `feat/RGB-17b-sheet-edit`. Verificación de punta a punta con el build real de Next (`next build` + `next start` en el 3010, `NEXT_PUBLIC_API_URL=http://localhost:8000`) contra uvicorn real y el Postgres local `back-db-1` (54329, migraciones al día). Solo local: nada de Supabase, Cloud Run ni Vercel. Datos ficticios. El Tester no tocó código de producción ni de tests. Veredicto del Juez: pendiente.

## Qué se hizo (17b)

`PUT /api/projects/{code}/sheet` (campos manuales y plan recalculado en el contenido del entregable de la fase 1, sin migración; la línea base `project_plans` no se toca) y, en el front, edición por bloque («Editar X», formulario con etiquetas, errores por campo, «Guardar»/«Cancelar»), selector de tipología y escala con plan propuesto editable y «Confirmar recálculo». Solo editable con el proyecto en la fase 1.

## Ejecutado

- Cifras del Desarrollador (no reejecutadas por el Tester): primera ronda back **1336**, front **1755**; segunda ronda back **1355**, front **1763**, en verde. `next build` en verde.
- Entorno: uvicorn con rol `partner` (8001), otro con `architect` (8002) y otro con `director` (8003) por `DEV_ROLE`; un proxy local en el 8000 reenvía al 8001 y, a petición, responde 500 (con y sin `detail`), corta la conexión, devuelve HTML, añade latencia al PUT o falla `GET /api/plan`, y puede enviar el PUT al 8002 (403). No se interceptó el navegador. Proyectos ficticios `PRY-2026-922…941` sembrados por la API (oportunidad, scoring, `/start`); el paso a fase 2 con el entregable marcado completo y aprobado en la BD local.
- Playwright (Chromium, `es-ES`), claro y oscuro, axe-core (todas las reglas).

## Criterios

| Criterio | Resultado |
|---|---|
| Los obligatorios vacíos se marcan y al rellenarlos la ficha lo refleja al guardar | **Cumple.** Se rellenó cada bloque desde la pantalla (7 PUT): 35 % -> 100 % «20 de 20», sin lista «Faltan por rellenar», y la API devuelve cada valor. Persiste al recargar. |
| Cada bloque indica completo o cuántos faltan, y se actualiza | **Cumple.** «Falta 1»/«Faltan N» pasan a «Completo» al guardar los 7 bloques; Estado ya era «Completo»; los 8 en «Completo» al 100 %. Borrar un valor (vacío o solo espacios) vuelve a «Falta 1», 95 % · 19 de 20, y vuelve a la lista de faltas; la API da `null`. |
| Cambiar tipología o escala recalcula el plan con confirmación | **Cumple.** Aviso explícito, plan propuesto igual a `GET /api/plan`, siete semanas editables, total en vivo, botón «Confirmar recálculo» (no hay «Guardar» hasta confirmar). La ficha muestra el plan nuevo (75 semanas, tipología y escala nuevas) y persiste. `project_plans` queda idéntico (1 fila, semanas originales, mismo `confirmed_by`) y `GET /api/projects/{code}/plan` no cambia. |
| Sin cambios de estado; cada guardado, en la auditoría | **Cumple.** La fase no cambia con ninguna operación. Auditoría `project_sheet`: `update` (valores anteriores y nuevos de los campos tocados), `recalculate_plan` (plan anterior y nuevo) y `update`/`rejected` con el código del error (`invalid_field`, `unknown_field`, `invalid_request`, `invalid_weeks`, `invalid_scale`, `invalid_project_type`, `no_authority`, `sheet_not_editable`). |

## Pruebas adicionales

- **422 junto al campo:** texto de 201 caracteres (campo corto) y de 2001 (área de texto): mensaje bajo el campo, `aria-invalid`, `aria-describedby`, foco en el campo, el resto del borrador intacto, sin aviso genérico; el error se borra al teclear. Fecha: el control `type=date` impide fechas inválidas; solo se alcanza el 422 con un año de 6 dígitos (`275760-01-01`), que se muestra junto al campo. Semanas inválidas (0, vacío, 521, 2,5, -3): sin PUT, error y foco en la primera inválida.
- **API (422):** cuerpo vacío, `fields` lista, clave desconocida o no editable (`code`, `name`, `project_type`, `traffic_light`), valores no texto, fechas (`2026-02-30`, mes 13, con hora, dígitos Unicode, año 0000), 200/201 y 2000/2001 caracteres, recorte de espacios, plan con tipología/escala inválida, 6 semanas, 0, 521, 2,5, `2.0`, bool y cadenas; todo atómico (un campo malo no guarda los buenos).
- **Cancelar, Escape y teclado:** Cancelar y Escape no guardan (sin PUT, API intacta), el foco vuelve a «Editar X» y al reabrir se muestra el valor guardado. Guardar sin cambios cierra sin PUT. Orden de tabulación: campos -> Guardar -> Cancelar -> siguiente bloque. Enter en un campo guarda; Enter en el área de texto inserta salto de línea. Escape se ignora mientras se guarda.
- **Foco tras guardar:** al «Cambios guardados» (`role=status`, `tabIndex=-1`).
- **Doble clic en Guardar y Enter repetido** (latencia de 1,5 s): un único PUT, «Guardando…» deshabilitado, campos y Cancelar deshabilitados. Doble clic en «Confirmar recálculo»: un PUT.
- **Dos pestañas:** gana la última escritura en el mismo campo; los campos distintos de cada pestaña se conservan (fusión de claves). La pestaña que guardó primero queda desactualizada hasta recargar. 12 PUT en paralelo a campos distintos: todos presentes; 12 al mismo campo: gana uno, 24 eventos de auditoría, ninguno perdido.
- **403:** `architect` -> 403 `no_authority` por API (también con cuerpo inválido: el 403 gana) y en pantalla «No tienes autoridad para esta acción en la fase 1. Pueden hacerlo: Socio, Director.» en el formulario, sin guardar nada y con el borrador intacto. Rechazo auditado.
- **409:** proyecto en fase 0 y en fase 2 (partner y architect): 409 `sheet_not_editable`. En pantalla (proyecto promovido en otra pestaña con el formulario abierto): «La ficha solo se puede editar mientras el proyecto está en la fase 1.»; al recargar, sin botones «Editar» y con la descripción «Solo lectura…». Fases 0, 2, 3 y proyecto de ejemplo: sin ficha editable.
- **Errores de red:** 500 con `detail` («La base de datos no responde.»), 500 sin cuerpo, conexión cortada y HTML en un 200: aviso `role=alert`, borrador conservado, reintento posible y con éxito después.
- **Texto con HTML, emoji y comillas** (`<b>`, `<script>`, `<img onerror>`, comillas, `😀`, `«Ö»`, RTL): se muestra literal, 0 elementos inyectados, ningún script ejecutado, ida y vuelta idéntica en el formulario y tras recargar.
- **axe:** 0 violaciones, claro y oscuro, en la ficha al 100 %, bloque en edición, error de campo, recálculo abierto, error de semanas, aviso genérico, 403, 409, solo lectura en fase 2, y los 7 bloques en edición a la vez con recálculo.
- **Anchos 1024, 1280, 1440 y 1920 px**, claro y oscuro, todos los bloques en edición, recálculo abierto y 420 caracteres sin espacios: sin desbordamiento horizontal de la página ni de los bloques.
- **Carrera de recálculo:** dos cambios de tipología seguidos con latencia en `GET /api/plan`: las semanas son las de la última elección.
- Consola sin errores salvo los registros del navegador de las respuestas 4xx/5xx provocadas.

## Hallazgos

Severidad: Bloqueante, Alta, Media, Baja, Info. **No hay bloqueantes ni altos.**

1. **Media.** Un texto con carácter NUL (`\u0000`) o sustituto suelto (`\ud800`) devuelve 500 «Internal Server Error» (PostgreSQL rechaza el NUL en `jsonb`; el dominio no lo valida). Repro: `PUT /api/projects/PRY-2026-923/sheet` con `{"fields":{"main_risk":"a\u0000b"}}`. En la interfaz sale «Ocurrió un error inesperado»; no se audita (la transacción se revierte). Pegar un NUL desde el portapapeles es raro, pero es un 500 evitable (rechazar con 422 `invalid_field`).
2. **Media/Baja (accesibilidad).** Tras un error (aviso genérico, 403, 409) el foco queda en `body`: «Guardar» se deshabilita durante el envío y no se devuelve el foco. El aviso es `role=alert` y se anuncia, pero quien usa teclado pierde su sitio. En RGB-16 el foco iba al aviso. Los errores de campo sí llevan el foco.
3. **Baja.** Si falla la carga del plan al cambiar tipología o escala, el formulario solo ofrece «Cancelar»: no se puede guardar otro campo editado del bloque sin volver a la tipología original. Con el plan cargando, Enter en un campo se ignora en silencio (sin PUT ni aviso).
4. **Baja.** El mensaje de la API usa «Sponsor» («El campo «Sponsor» no es válido…»), mientras que la interfaz dice «Promotor»; el texto visible mezcla idiomas. Los demás nombres están en español.
5. **Baja.** Escape (y Cancelar) descartan el borrador sin avisar, también desde el área de texto.
6. **Baja.** Cambiar tipología o escala descarta las semanas ya editadas (ya conocido de RGB-16, hallazgo 5).
7. **Baja.** Una fecha a medio teclear en el `type=date` queda como valor vacío y, al guardar, borra la fecha anterior sin aviso (el control del navegador no deja pasar fechas inválidas; solo se vio con valores tecleados raros).
8. **Info (decisión del plan).** El plan recalculado vive solo en la ficha: `GET /api/projects/{code}/plan` y otras vistas (`/plan-and-timing`, cartera) siguen con la línea base. Hay dos «planes» hasta que RGB-19 los reconcilie. Además `/plan-and-timing` de un proyecto en fase 1 con plan confirmado dice «El plan base de semanas todavía no está confirmado» (previo a 17b).
9. **Info.** Guardar un valor idéntico al almacenado, enviado por API, genera un evento `update` y reescribe el contenido; desde la pantalla no ocurre (no se envía sin cambios). Una pestaña desactualizada puede no restaurar un valor que alguien cambió si el usuario lo vuelve a su valor inicial (solo se envían los campos tocados).
10. **Info.** El orden de comprobación es proyecto -> fase -> autoridad -> validación, así que un rol sin autoridad recibe 409 en fases 0 y 2+ (igual que RGB-16, hallazgo 6).
11. **Info.** El «Guardar» del entregable de la fase 1 sigue sin hacer nada y convive con los «Guardar» de cada bloque (seguimiento 5 de 17a).
12. **Info.** Con `1e2` en una semana se envía 100 (válido, como en RGB-16).
13. **Info (entorno).** `next-server` ajeno en el 3000 (no se tocó); la verificación usó el 3010.

## Pantallazos

[screenshots/](screenshots/), claro y oscuro, build real y API real, datos ficticios (recortes de bloque a 1280 px; la ficha completa es de página entera, con el menú lateral sticky partido por la captura):

- `edit-block-*`: bloque Gobierno en edición.
- `edit-errors-*`: error de campo (texto de más de 200 caracteres).
- `edit-saved-*`: bloque tras guardar («Completo» y «Cambios guardados»).
- `edit-recalc-*`: recálculo del plan con aviso, semanas y «Confirmar recálculo»; `edit-recalc-error-*`: semana inválida.
- `edit-complete-*`: ficha al 100 %, todos los bloques «Completo».
- `edit-403-*` y `edit-409-*`: avisos de autoridad y de fase.
- `edit-readonly-phase2-*`: la ficha de un proyecto en fase 2, sin «Editar».

## No verificado

Supabase, Cloud Run y Vercel (prohibido); roles reales por sesión (RGB-2/4: el rol sale de `DEV_ROLE`); lector de pantalla real (solo axe y árbol de roles); reejecución de las suites (cifras del Desarrollador).

## Segunda ronda (RGB-17b)

Cambios del Desarrollador: back 1355 tests (`\u0000` y sustitutos sueltos dan 422 `invalid_field` con `field` y «contiene caracteres no permitidos»; los mensajes usan las etiquetas de la interfaz) y front 1763 tests (foco al aviso tras un fallo, «Reintentar» si falla el plan propuesto, aviso «Espera a que termine de calcularse el plan», fecha incompleta que no se envía). Se reconstruyó el front (`next build`, `next start` en el 3010) y se reiniciaron los uvicorn (8001 `partner`, 8002 `architect`) con el código nuevo; el proxy de fallos en el 8000. Sin interceptar el navegador. Proyectos ficticios nuevos; todos los scripts de la primera ronda se repitieron como regresión.

| Hallazgo | Estado | Verificación con el build real |
|---|---|---|
| 1. NUL / sustituto suelto -> 500 | **Resuelto** | API: 422 `invalid_field` con `field: main_risk` y «El campo «Riesgo principal» no es válido: contiene caracteres no permitidos.» (NUL y `\ud800`). En pantalla: el mensaje sale junto al campo, con el foco en él y sin aviso genérico; corregido el texto, guarda. axe sin violaciones en claro y oscuro. |
| 2. Foco perdido tras un error | **Resuelto** | Tras 500 con `detail`, 500 sin cuerpo, conexión cortada, HTML en un 200, 403 y 409, el foco queda en el aviso `role=alert` (`tabIndex=-1`). axe sin violaciones con el aviso enfocado. |
| 3. Fallo del plan sin salida / Enter ignorado | **Resuelto** | Con `GET /api/plan` fallando: aviso + «Reintentar» + «Cancelar», borrador conservado; al reintentar (con latencia) «Cargando plan…», y al terminar aparecen las semanas y «Confirmar recálculo»; se guardó el campo y el plan juntos. Enter con el plan cargando: «Espera a que termine de calcularse el plan», sin PUT. |
| 4. «Sponsor» en el mensaje de la API | **Resuelto** | «El campo «Promotor» no es válido…» y ««Dirección del proyecto»…» por API y en pantalla. |
| 7. Fecha a medio teclear borra la anterior | **Resuelto en lo importante, con matiz (Baja)** | La fecha previa no se borra: al vaciar un segmento (`badInput`) no se envía ningún PUT y la API conserva `2026-11-03`; vaciarla del todo sí la borra. Pero el aviso «Fecha incompleta» de la aplicación **no llega a verse**: el `<form>` no lleva `noValidate`, el navegador bloquea el envío antes (`checkValidity()` falso, tooltip nativo «Please enter a valid value. The field is incomplete…», en el idioma del navegador) y el `submit` de la aplicación no se ejecuta. Repro: «Editar Encargo», borrar solo el día de la fecha con Retroceso, pulsar «Guardar». Propuesta: `noValidate` en el formulario para que salga el mensaje en español junto al campo. |

**Seguimientos a propósito** (sin cambios): 5 (Escape/Cancelar descartan el borrador), 6 (cambiar de escala descarta las semanas editadas) y 8 (el plan recalculado vive solo en la ficha), además de 9 a 13.

**Regresiones:** ninguna. Flujo 35 % -> 100 % repetido (7 bloques, 7 PUT, «Completo» en los 8, borrado vuelve a «Falta 1», 95 %); 422 junto al campo, Cancelar/Escape, doble clic y Enter repetido con un solo PUT, HTML y emoji literales, 403 y 409 en pantalla, dos pestañas (última escritura gana, campos distintos conservados), recálculo con confirmación; `project_plans` idéntico (1 fila, semanas originales) y `GET /projects/{code}/plan` sin cambios; fase sin cambios. axe sin violaciones en claro y oscuro en edición, error de campo, caracteres no permitidos, «Reintentar», «Espera…», avisos con foco, 403, 409, recálculo y error de semanas. Sin desbordamiento a 1024, 1280, 1440 y 1920 px con todos los bloques en edición y recálculo abierto.

**Pantallazos regenerados y nuevos** (claro y oscuro, `screenshots/`): todos los `edit-*` anteriores regenerados con el build nuevo, y nuevos `edit-forbidden-chars-*` (error de campo por caracteres no permitidos), `edit-plan-retry-*` («Reintentar» tras fallar el plan) y `edit-plan-wait-*` (aviso «Espera a que termine de calcularse el plan»). No hay pantallazo de «Fecha incompleta» porque el aviso de la aplicación no se muestra (ver hallazgo 7).

---

## Veredicto del Juez (17b)

**APROBADO** (RGB-17b, edición de la ficha y recálculo del plan).

Cifras que obtuvo el Juez, ejecutadas de nuevo: `ruff check backend` sin errores; `pytest backend -q` con `DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb` (entorno `.venv-back`), 1355 pasan, 0 saltados ni fallidos; `npm --prefix frontend run lint` y `typecheck` limpios; `npm --prefix frontend test`, 78 suites y 1764 tests en verde.

Razones:
- Criterios del plan: cumplen. Obligatorios vacíos marcados y reflejados al guardar (pantallazo `edit-complete-*`: 100 %, 20 de 20, todos los bloques «Completo»); recálculo con aviso, semanas editables y «Confirmar recálculo» (`edit-recalc-*`); sin cambio de fase (el caso de uso no toca el estado ni la línea base `project_plans`); cada guardado (`update`, `recalculate_plan`) y cada rechazo quedan en la auditoría (caso de uso y tests contra Postgres real).
- DDD: validación en dominio puro (`project_sheet.py`, `text.py`, `errors.py`), caso de uso con puertos, adaptador Postgres y ruta delgada. Sin migración.
- Autoridad solo de fase 1 y solo en fase 1 (409/403 auditados); ninguna acción de IA.
- TDD: hay tests nuevos para cada capa (dominio, caso de uso, rutas, rutas con Postgres, infraestructura, front de lib, bloque, ficha y página). Los tests ya existentes solo se ampliaron (el único modificado, `sheet-phase-page.test.tsx`, solo tiene líneas añadidas); nada debilitado.
- Seguridad: consulta parametrizada, `Jsonb`, RLS vía `study_transaction`, longitud y NUL/sustitutos validados (422), React escapa el texto.
- Accesibilidad: etiquetas, `aria-invalid`/`aria-describedby`, foco al error y al aviso, `role=alert`/`status`, axe sin violaciones (Tester).
- Idioma: código en inglés, interfaz en español, datos ficticios.
- Pantallazos: 12 pares `edit-*` más 3 pares nuevos, claro y oscuro, abiertos (recálculo, errores, 403, 409 y completo): corresponden al cambio.
- `.mcp.json` sigue sin seguimiento: no incluirlo en el commit ni el PR.

Seguimientos (ninguno bloqueante):
1. Última escritura gana, sin control de versión (RGB-19 o posterior).
2. Hallazgo 5 (Escape/Cancelar descartan el borrador), 6 (cambiar escala descarta semanas editadas) y 8 (dos planes: ficha vs línea base hasta RGB-19).
3. Hallazgo 7: el aviso «Fecha incompleta» no se muestra porque el navegador bloquea el envío; hoy `<form>` ya lleva `noValidate` en el código, reverificar con el build real.
4. De 17a: timeout de carga de la ficha, `dl`/`dt`/`dd`, desbordamiento de la cabecera, ejemplo del plan (16 vs 20 obligatorios) y «Guardar» del entregable que convive con los de bloque.
5. Añadir `.mcp.json` a `.gitignore`.

---

## Revisión E3 (2026-12-09)

Correcciones de la auditoría en vivo de las tres tareas de E3, en la rama `e3/review-fixes`. TDD: tests en rojo primero, después el código.

- **Obligatorios en edición.** `SheetBlockForm` vuelve a mostrar «Obligatorio · falta» junto a cada campo obligatorio vacío mientras se edita, y la marca desaparece en cuanto se escribe un valor. El test de `SheetBlockEdit` que fijaba lo contrario se corrige justificado por la auditoría (el criterio de RGB-17a pide que el vacío obligatorio esté marcado; esconderlo al editar era una regresión de 17b).
- **Resumen una sola vez.** `ProjectSheet` deja de pintar el resumen de porcentaje y faltantes; el único resumen es el de `PromotePanel` (el que exige RGB-19), ahora dentro de un `div role="status" aria-live="polite"` para seguir anunciando los cambios tras guardar. Los tests de `ProjectSheet`, `ProjectSheetEdit` y `ProjectSheetPromote` se ajustan a ese único resumen.
- **Bloque opcional vacío.** Un bloque sin campos obligatorios y con todos los valores vacíos (hoy «Estado» sin semáforo) muestra «Opcional» en vez de «Completo»: no decir nada del proyecto no es tenerlo completo. Con el semáforo calculado se sigue mostrando «Completo».
- **Hito en la cartera.** Comprobado que `GET /api/portfolio` ya devuelve `next_milestone` con fecha (RGB-11 B) y que la ficha lo muestra en solo lectura, editable en «Plan y tiempos»; no requería cambios.
- Pantallazos nuevos con el build real, API real y datos ficticios (`screenshots/`): `review-edit-required-*` (marca «Obligatorio · falta» en edición) y `review-summary-once-*` (resumen único), claro y oscuro.
- Suites: back **4175** tests y front **3109** en verde; `lint` y `typecheck` limpios. Un aviso de lint preexistente (`API_SHEET` sin usar en `PromotePanel.test.tsx`) se elimina de paso.

---

## Arreglos de la revisión en producción (2026-12-10)

Hallazgos de los comentarios de Notion del 2026-12-10, en la rama `e3/prod-review-fixes` (plan: `plan-prod-review-fixes.md`). deepseek escribió el plan y los tests en rojo (commit `f06e4ba`) y se quedó sin créditos; Claude implementó el código de producción. TDD: rojo confirmado antes de tocar código (9 tests fallando por el motivo esperado).

- **Fechas dd/mm/aaaa.** `sheetValueText` (`frontend/lib/sheet.ts`) formatea `contract_signed_on` y `next_milestone_on` con `formatDate` de `lib/timing.ts`. La edición sigue con `type=date` e ISO. La tabla de etiquetas enumeradas pasa a resolverse en cada llamada: `lib/projects.ts` importa ahora `lib/sheet.ts` y `lib/timing.ts` importa `lib/projects.ts`, y una tabla en el nivel del módulo podía leer `TRAFFIC_LIGHT_LABEL` antes de que existiera.
- **Bloque Estado en la v1.** `SheetBlock` recibe `frozen` desde `ProjectSheet` (`frozen_version !== null`). El criterio de completitud es el mismo en las dos vistas (vacío → «Opcional», con semáforo → «Completo»); en una vista congelada un semáforo vacío dice «No registrado al congelar» en vez de «—». No se recalcula nada: se muestra el semáforo que la v1 guardó.
- **«del scoring» al editar Identificación.** El código ya lo cumplía; queda el test de regresión en `SheetBlockEdit.test.tsx`, sin cambios de producción.
- Archivos: `frontend/lib/sheet.ts`, `frontend/components/project/sheet/SheetBlock.tsx`, `frontend/components/project/sheet/ProjectSheet.tsx`.
- Tests: `__tests__/lib/sheet.test.ts` (fechas), `__tests__/components/project/sheet/SheetBlock.test.tsx` (fechas, semáforo congelado y «No registrado al congelar»), `SheetBlockEdit.test.tsx` (sin «del scoring» al editar).
- Suite front: **3195** tests en verde (144 suites); `lint` sin errores (2 avisos preexistentes en `__tests__/lib/auth.test.ts`), `typecheck` y `build` limpios. Backend sin cambios.
- Pantallazos claro/oscuro con el build real: los generó el Tester (abajo).

### Tester

**Veredicto: aprobado**, con una observación menor que no bloquea (ver «Lo que intenté romper», punto 6).

Entorno: Postgres local de `docker-compose.yml` (migraciones al día, `seed_demo` ya sembrado), API local con `AUTH_MODE=dev` y la socia ficticia `demo-partner` del estudio de demostración, y el front con `next build` + `next start`. Los puertos 8100 y 3100 los ocupaba otra sesión, así que usé **3110** (front) y **8111** (API), con un proxy local en **8110** que reenvía todo a la API y, cuando se activa, responde 500 a `GET /api/projects/{code}/sheet` para simular la ficha caída. Nada se escribió fuera de la base local.

Datos ficticios añadidos solo a la base local para los casos límite: `PRY-2026-010` «Prueba v1 sin semáforo (ficticia)», en fase 2, con una v1 copiada de la de `PRY-2026-004` pero con semáforo `null` y sin referencia catastral (simula una v1 antigua). La referencia viva de `PRY-2026-003` (fase 1) se cambió desde la interfaz a `FICT0009DEMO0009ZZZZ`, distinta de cualquier v1, para comprobar que el relieve toma la de la ficha vigente y no otra.

Recorrido en Chrome (Claude in Chrome) y pantallazos con Playwright contra el mismo build, en claro y oscuro (`color-scheme` emulado), en [screenshots/](screenshots/) con el prefijo `prod-review-`.

**Criterios**

1. **Bloque «Estado» con el mismo criterio.** Ficha editable (`PRY-2026-003`): «Completo», «Semáforo: En plazo · automático». v1 con semáforo (`PRY-2026-004`): «Completo», «En plazo», igual que la editable. v1 sin semáforo (`PRY-2026-010`): «Opcional» y «No registrado al congelar» (no «—»). ✔
   `prod-review-status-editable-{light,dark}.png`, `prod-review-status-v1-recorded-{light,dark}.png`, `prod-review-status-v1-not-recorded-{light,dark}.png`.
2. **Fechas dd/mm/aaaa.** v1 de `PRY-2026-004`: firma del contrato «18/11/2026» (ISO en la base: `2026-11-18`) y próximo hito «15/12/2026»; ficha editable de `PRY-2026-003`: próximo hito «12/12/2026». ✔
   `prod-review-dates-contract-v1-{light,dark}.png`, `prod-review-dates-milestone-v1-{light,dark}.png`, `prod-review-dates-milestone-editable-{light,dark}.png`.
3. **«del scoring» al editar Identificación.** Con el formulario abierto, el bloque solo tiene Tipología, Escala, Referencia catastral, Guardar y Cancelar: ningún «del scoring». Al guardar o cancelar, la vista de lectura vuelve a mostrar «del scoring» en Nombre, Cliente, Ubicación, Tipología y Escala. ✔
   `prod-review-edit-identification-{light,dark}.png`.
4. **«Probar con: La de la ficha».** Fase 3 de `PRY-2026-005` (v1 congelada): el campo llega con `FICT0003DEMO0003ZZZZ`; tras vaciarlo, el atajo activado con teclado (foco + Intro) lo vuelve a rellenar. Fase 3 de `PRY-2026-004` (vista previa, v1): `FICT0002DEMO0002ZZZZ`. Fase 3 de `PRY-2026-003` (ficha vigente en fase 1): `FICT0009DEMO0009ZZZZ`, recién guardada. Fase 3 de `PRY-2026-010` (v1 sin referencia): botón desactivado con «La ficha no tiene referencia catastral.» al lado, enlazado con `aria-describedby="relief-shortcut-sheet-reason"`. Los ejemplos `PRY-EJ-001` siguen usando su tabla local sin pedir `/sheet` a la API. ✔
   `prod-review-relief-sheet-reference-{light,dark}.png`, `prod-review-relief-no-reference-{light,dark}.png`.
5. **Validación al guardar.** «ABC» + Intro: no guarda, «La referencia catastral tiene 20 caracteres (14 de la parcela y 6 del inmueble) y has escrito 3.», `aria-invalid="true"`, `aria-describedby` al error y foco en el campo. 14 caracteres (`FICT0009DEMO00`), Tab hasta Guardar + Intro: «Has escrito 14 caracteres: es la referencia de la parcela. […] añade los 6 que faltan.» y el foco vuelve al campo. Al abrir el formulario el foco ya está en el campo. ✔
   `prod-review-reference-abc-{light,dark}.png`, `prod-review-reference-14-{light,dark}.png`.

**Lo que intenté romper**

1. *Referencia con espacios y minúsculas*: `  fict0003 demo0003zzzz  ` (con un espacio en medio) se guarda normalizada como `FICT0003DEMO0003ZZZZ`, con «Cambios guardados» y el bloque pasa a «Completo». El atajo del relieve la recoge ya normalizada.
2. *Ficha caída en fase 3* (500 simulado en `/sheet`, `PRY-2026-005`): la página sigue en pie con el aviso «No se pudo cargar la referencia catastral de la ficha. Servicio de prueba caido (simulado).», y el visor de relieve se puede usar escribiendo la referencia a mano. `prod-review-relief-sheet-api-down-{light,dark}.png` (página completa).
3. *Ficha caída en fase 2* (`PRY-2026-004`): mismo aviso; el editor de datos técnicos y el brief siguen cargando.
4. *Ficha caída en fase 1*: «No se pudo cargar la ficha del proyecto. …» y el resto de la página en pie (comportamiento previo, sin regresión).
5. *Teclado y foco*: envío con Intro desde el campo y con Tab + Intro sobre Guardar; el atajo del relieve se activa con Intro. El botón desactivado no recibe foco (botón nativo `disabled`), pero su motivo es texto visible junto a él y está enlazado con `aria-describedby`.
6. **Observación (menor, no bloquea):** con la API de la ficha caída, el atajo desactivado dice «La ficha no tiene referencia catastral.», que no es cierto: la ficha sí la tiene, lo que falla es la carga. El aviso rojo de encima explica el fallo real, pero los dos mensajes se contradicen. Origen: `frontend/app/projects/[code]/phase/[phase]/page.tsx:95` convierte el error en `""` y `:155` pasa solo esa cadena a `ReliefViewer`, cuyo motivo es fijo en `frontend/components/project/relief/ReliefViewer.tsx:141`. Reproducir: con la API de `/sheet` respondiendo 500, abrir `/projects/PRY-2026-005/phase/3`. Esperado: un motivo acorde, por ejemplo «No se pudo cargar la referencia de la ficha.». Queda para el Juez decidir si se arregla en este PR.
7. Artefacto de mis datos, no del código: la v1 de `PRY-2026-010` dice «Identificación · Completo» aunque falte la referencia, porque copié los contadores guardados de la v1 de `PRY-2026-004`; la vista muestra lo que la v1 guardó, como pide el plan.

**Comprobaciones**: `npm --prefix frontend run lint` sin errores (2 avisos preexistentes en `__tests__/lib/auth.test.ts`), `typecheck` limpio y `test` con **3195** tests en verde (144 suites). `build` limpio (es el que se usó para el recorrido).

No verificado: la carga real de un relieve (necesita el servicio externo del terreno; fuera del alcance de estos arreglos) y el modo `AUTH_MODE=supabase`.

### Juez

**Veredicto: APROBADO.** Sin bloqueantes.

**Hallazgos, con evidencia**

1. *Bloque «Estado».* `SheetBlock.tsx` recibe `frozen` desde `ProjectSheet` (`frozen_version !== null`) y solo cambia el texto del semáforo vacío en la vista congelada; el criterio Opcional/Completo es el mismo en las dos vistas y no se recalcula nada. Tests en `SheetBlock.test.tsx` («keeps the traffic light», «No registrado al congelar»). Capturas `prod-review-status-*`: la v1 sin semáforo dice «Opcional» y «No registrado al congelar». ✔
2. *Fechas dd/mm/aaaa.* `sheetValueText` usa `formatDate` para `contract_signed_on` y `next_milestone_on`; la edición sigue con ISO. Tests en `lib/sheet.test.ts` y `SheetBlock.test.tsx`; captura `prod-review-dates-contract-v1-light.png` («18/11/2026»). ✔
3. *«del scoring» al editar.* El código ya lo cumplía; queda un test de regresión en `SheetBlockEdit.test.tsx`. Captura `prod-review-edit-identification-dark.png` sin la etiqueta. ✔
4. *«La de la ficha».* `fetchCadastralReference` lee `GET /api/projects/{code}/sheet` en proyectos reales (404 `sheet_not_found` es «sin referencia» y los demás errores se lanzan), y los `PRY-EJ-*` no tocan la red. La página lo carga con `loadCadastralReference`, que no tumba la página. El botón desactivado lleva el motivo visible y enlazado con `aria-describedby`. Tests en `lib/projects.test.ts`, `ReliefViewer.test.tsx` y tres de página en `app/projects.test.tsx` (con axe). Captura `prod-review-relief-no-reference-light.png`. ✔
5. *Validación al guardar.* Test nuevo de 14 caracteres (no guarda, `aria-invalid`, foco, «añade los 6 que faltan»); «ABC» ya estaba cubierto. Captura `prod-review-reference-14-dark.png`. ✔

**TDD y calidad**

- Rojo comprobado por el Juez: en un worktree temporal de `f06e4ba`, los 9 tests nuevos de las cinco suites fallan por el motivo esperado. Los 3 tests de página de `app/projects.test.tsx` llegaron con el código (`3ccb329`), pero copiados sobre `f06e4ba` también fallan los 3. Los tests de este PR no tienen ninguna aserción debilitada.
- Stub de `brief-phase-page.test.tsx`: la corrección está justificada. Antes la fase 2 no pedía `/sheet` y el stub respondía a esa ruta con el JSON del proyecto por defecto. Ahora la fase 2 lee la referencia de la ficha, y un 404 `sheet_not_found` es la respuesta realista para un proyecto sin ficha. No cambia ninguna aserción.
- No hay código muerto (la tabla `ENUM_LABELS` se sustituye, no se duplica), ni `.only`, `.skip`, `console.*` o mocks olvidados en el diff.
- El código y los comentarios están en inglés y la interfaz en español. No hay escrituras nuevas (solo un `GET` de la ficha), ni migraciones, ni cambios de estado. Los datos son ficticios (`FICT…`, `1234567DG3413S0001AB` de ejemplo).
- Accesibilidad: el motivo es texto visible y descripción accesible del botón, y los tests de página pasan con axe.
- Pantallazos: hay 26 `prod-review-*` (13 pares claro/oscuro). Revisados `status-v1-not-recorded-dark`, `relief-no-reference-light`, `dates-contract-v1-light`, `edit-identification-dark` y `reference-14-dark`: todos corresponden al cambio y llevan datos ficticios.
- Comprobaciones del Juez: `lint` da 0 errores (2 avisos preexistentes en `__tests__/lib/auth.test.ts`), `typecheck` sale limpio y `test` da **3195** en verde (144 suites).

**Ciclo de imports `projects → sheet → timing → projects`: aceptable.** `timing.ts` solo importa `isSampleProject`, que es una declaración de función y queda elevada, así que no hay TDZ. El único riesgo era la constante `TRAFFIC_LIGHT_LABEL` leída en una tabla al cargar el módulo, y resolverla en cada llamada lo evita. Además está comentado. No hace falta romper el ciclo en este PR.

**Observación menor del Tester (motivo «La ficha no tiene referencia catastral.» con la API caída): no bloquea.** El aviso rojo de encima da el error real, la página sigue en pie y se puede escribir la referencia a mano. Aun así, la descripción accesible del botón queda falsa en ese caso, así que pasa a seguimiento.

**Seguimientos (no bloqueantes)**

- `frontend/app/projects/[code]/phase/[phase]/page.tsx:155` y `frontend/components/project/relief/ReliefViewer.tsx:141`: pasar a `ReliefViewer` un motivo según el caso, por ejemplo una prop `referenceUnavailable` que la página rellena con «No se pudo cargar la referencia de la ficha.» cuando `referenceState` trae `error`, con un test de página para el 500.
- Sacar `isSampleProject` (y los códigos `PRY-EJ-*`) a un módulo hoja, por ejemplo `lib/samples.ts`, para romper el ciclo de raíz y que `sheet.ts` pueda volver a una tabla en el nivel del módulo.
