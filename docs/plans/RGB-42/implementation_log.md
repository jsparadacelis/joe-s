# RGB-42 · Registro de implementación

Rama `rgb-42/weekly-report`. Solo backend: contexto nuevo `backend/app/weekly_report/`, migración 029, rutas
`/api/weekly-reports` y comando semanal. La vista, la edición, «Marcar como revisado» y el correo son de RGB-43.

## Qué se hizo
- **Paquete mínimo** (`domain/packet.py`): el tipo no tiene campo para nombres, clientes, personas ni textos libres. Lo
  ausente viaja como «no disponible»; lo que no corresponde, como «no aplica».
- **Comprobación de la respuesta** (`domain/draft.py`, `domain/claims.py`): códigos, secciones, longitudes y cada cifra,
  fecha, fase y color de semáforo contra los datos del mismo proyecto (en el resumen, contra los totales).
- **Datos no disponibles y omisiones**: los escribe el servidor, no el modelo.
- **Ejecuciones** (`ai_runs`): se insertan antes de llamar y se cierran una vez, con salida o con la causa del fallo.
- **Rutas y comando**: socio y director; el comando actúa como `weekly-report-job` con autoridad de director.
- **Exportación**: `ai_runs` y `weekly_reports` entran en la exportación del estudio (RGB-44).

## Desviaciones y decisiones
- El contexto se llama `weekly_report`, no `report` como preveía `docs/arquitectura.md` (actualizada).
- `ai_runs.output` es texto, no JSON: hay que poder guardar una respuesta que no sea JSON válido. Se le quitan los
  caracteres que Postgres no admite.
- Si la clave no está configurada, el intento también queda registrado (`not_configured`).
- Un proyecto que cumple una sección y el modelo no menciona no invalida el borrador: se lista en `omitted`.
- `WeeklyReport` devuelve el modelo que respondió de verdad, que puede no ser el pedido (`fallbacks`).
- Todos los tests corren con `ANTHROPIC_API_KEY` vacía, para que ninguno pueda llamar a la API.

## Límites conocidos
- La comprobación no entiende la frase: detecta cifras, fechas, fases y colores ajenos a los datos, pero no una
  afirmación falsa sin ellos ni una recomendación de cambiar de fase. Eso lo prohíben las instrucciones y lo revisa una
  persona.
- Es estricta: un cálculo correcto («faltan 10 días») también rechaza el borrador entero. Con respuestas reales puede
  haber que ajustar las instrucciones o reintentar.
- La petición HTTP espera a la respuesta (90 s y un reintento como máximo).

## Sin verificar
- Ninguna llamada real a la API de Claude: calidad del texto, tasa de rechazo, coste, latencia y aceptación real de los
  parámetros están sin probar. El adaptador se prueba con el SDK real sobre un transporte simulado.
- Los comandos de Cloud Run y Scheduler de `docs/despliegue.md` no se han ejecutado.
- `docs/estado.md` y Notion no se han tocado: los actualiza quien orquesta.

## Pruebas
- Suite completa en local (`pytest backend -n 4`, Postgres real): 6818 pasan y 1 falla. El fallo era del propio test
  nuevo de permisos, que usaba un rol inexistente (`reader`); corregido tomando los roles de `Role`.
- Tras la corrección se repitieron los tests de RGB-42 y los de arquitectura: 283 pasan. La suite completa no se repitió
  en local; la ejecuta la CI del PR.
- `ruff check` y `ruff format --check`: limpios.

## Revisión 1 del PR #156 (artículo «un/una»)
`claims.py` leía siempre «un/una» + sustantivo como la cifra 1, y una frase normal («Ha sido una semana tranquila.»)
tiraba el borrador entero.

- **Regla:** sigue contando como 1 salvo en una lista cerrada de formas descriptivas. En el resumen: «es / ha sido / fue
  una semana» a principio de frase, seguida de «con…» o de un adjetivo de una lista corta. En un proyecto: «es un
  proyecto…», «un hito el / para el / en <fecha>», «una fase nueva / siguiente» y «en una pausa» si está en pausa.
  Solo se quita el artículo: las cifras y fechas de alrededor se siguen comprobando.
- **Se sigue rechazando** cualquier otra forma, por ejemplo «cerramos una semana tranquila», «queda un proyecto por
  revisar» (si ningún total es 1), «es un problema menor» (si no hay justo uno), «requiere un día de atención» o «se
  acerca un hito importante».
- **Instrucciones:** `weekly-report/2` pide al modelo que evite el artículo para describir.
- **Pruebas:** primero en rojo (9 frases normales rechazadas), después en verde. Tests de RGB-42 y arquitectura: 324
  pasan. No se repitió la suite completa en local; la ejecuta la CI.

## Publicación (2026-12-25)

Migración 029 aplicada y API `rgb-api-00024-w6x` desplegada, sin `ANTHROPIC_API_KEY`: la generación queda inactiva. Pasos para activarla en `docs/despliegue.md`.
