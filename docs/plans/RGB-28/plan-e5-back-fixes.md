# E5 · Arreglos de back de la auditoría (RGB-24, RGB-26, RGB-28)

Rama `e5/back-review-fixes`. Un PR, sin migración. Origen: auditoría en producción del 2026-12-03.

## 1. RGB-28 · El tipo de pendiente no sigue a la pendiente

Problema: con la pendiente editada a 5 %, `slopeType` sigue en «Moderada»; «Restaurar» tampoco lo recalcula. La regla existe (`slope_category`, `external_data/domain/terrain.py`) pero el dominio de datos técnicos no la aplica.

Plan:

- Dominio (`technical_data/domain/technical_data.py`): cuando cambia la pendiente (editar o restaurar `slope`) y en cada «Volver a consultar», `slopeType` se recalcula desde el valor vigente de `slope` con `slope_category`. Se toma como un dato calculado nuevo (`refreshed`: valor y original pasan a la categoría, origen `calculated`, la verificación se pierde si el valor cambia).
- Se respeta a la persona: si `slopeType` está editado (valor distinto del original) o escrito a mano (`manual` con valor), no se toca.
- Sin pendiente válida (vacía) no se recalcula nada.
- Aplicación (`datum_operation.py`): además del evento del dato pedido, cada dato que cambie por arrastre se audita con su propio evento (`technical_datum`, `CODIGO/slopeType`, acción `recalculate`, antes y después `{value, verified}` y `derived_from`). En «Volver a consultar» el cambio ya entra en el resumen `changed` del evento `refresh`.
- Tests: dominio puro (editar, restaurar, refrescar, slopeType editado o manual preservado, pendiente igual no cambia nada); casos de uso con puertos `create_autospec` (guardado de los dos datos y dos eventos de auditoría).
- Nota de contrato: `PUT` y `restore` siguen devolviendo solo el dato pedido; el front debe recargar la hoja (o `slopeType`) tras editar o restaurar la pendiente. Seguimiento de front.

Archivos: `backend/app/technical_data/domain/technical_data.py`, `backend/app/technical_data/application/datum_operation.py`, tests en `backend/tests/technical_data/{domain,application}/`.

## 2. RGB-28 · La alerta de superficies dice «del Catastro» aunque el dato sea manual

Plan:

- `evaluate_alerts` recibe además los ids de los datos cuyo valor puso una persona (editados o manuales). `area_mismatch` nombra el origen real de cada superficie: «la superficie del Catastro» / «la superficie catastral introducida a mano» y «la del polígono» / «la del polígono introducida a mano».
- `GetAlerts` construye ese conjunto desde la hoja (`edited` o `source == manual`).
- Tests de dominio para las cuatro combinaciones y de aplicación para el cálculo del conjunto.

Archivos: `backend/app/technical_data/domain/alerts.py`, `backend/app/technical_data/application/get_alerts.py` y sus tests.

## 3. RGB-24 · Solar sin uso ni superficie de parcela (0911131YH6811S0001PD)

Investigación (solo lectura, sin datos de titularidad, que `Consulta_DNPRC` público no devuelve):

- `OVCSWLocalizacionRC/OVCCallejero.asmx/Consulta_DNPRC` (el que usamos) devuelve `debi/luso` = «Obras de urbanización y jardineria, suelos sin edificar» y **ningún nodo de superficie de parcela** (ni `lspr` ni `finca`).
- El servicio REST `OVCWcfCallejero/COVCCallejero.svc/rest/Consulta_DNPRC?RefCat=` devuelve el mismo XML (mismos nodos, mismos errores `lerr/err`) más `bico/finca/dff/ss`: la superficie gráfica de la parcela, también en inmuebles construidos.

Plan:

- Gateway: `Consulta_DNPRC` pasa al servicio REST (`RefCat`); `Consulta_CPMRC` sigue igual.
- Parser: superficie de parcela desde `bico/finca/dff/ss`; si no está, la suma de `lspr/spr/dspr/ssp` como hasta ahora.
- Mapeo del uso (`cadastral_mapping._use`): comparación sin tildes ni mayúsculas y alias de los textos del Catastro: «…suelos sin edificar» → «Suelo sin edificar», «Almacén-Estacionamiento» → «Almacén y estacionamiento».
- Grabaciones nuevas y saneadas (dirección, municipio y provincia ficticios; sin titularidad): `dnprc_ok.xml` regrabado del servicio REST (ahora con `finca`) y `dnprc_unbuilt_ok.xml` (solar).
- Caché: lo ya cacheado (30 días) sigue sin superficie hasta que caduque.

Archivos: `backend/app/external_data/infrastructure/{http_cadastre_gateway,cadastre_parser}.py`, `backend/app/technical_data/application/cadastral_mapping.py`, fixtures y tests.

## 4. RGB-26 · Producción FV no disponible

Diagnóstico (solo lectura): en los logs de Cloud Run (`rgb-api`, 2026-12-02 a 12-05) los `refresh` terminan en 200 en 1,3–2,3 s, sin tiempos de espera; el error de PVGIS no se registra (se reporta como origen no disponible). Llamando a PVGIS desde aquí con coordenadas de prueba responde 200 en ~1 s con `curl`, pero el propio `HttpPvGateway` falla: `httpx` con `base_url=…/PVcalc` y ruta `""` pide `…/PVcalc/` (barra final) y PVGIS contesta **404** «Not found. Please, revise the function call.». La causa está en nuestro código.

Plan: el gateway pide la URL exacta, sin barra final. Test con transporte simulado que comprueba la ruta `/api/v5_2/PVcalc`. Open-Meteo e INSPIRE toleran la barra final (comprobado), no se tocan.

Archivos: `backend/app/external_data/infrastructure/http_pv_gateway.py` y su test.

## Verificación

`ruff check backend` y `pytest backend` contra una base local nueva (`rgb_e5_test`). Sin despliegue, sin migración, sin tocar Notion ni producción.
