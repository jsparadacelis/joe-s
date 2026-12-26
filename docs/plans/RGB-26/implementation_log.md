# RGB-26: registro de implementación (backend)

Altitud, pendiente y producción fotovoltaica. Plan e investigación en [plan.md](plan.md). Todo con TDD (cada pieza tras un test en rojo), sin llamadas reales en CI.

## Qué se hizo

- **Dominio** (`backend/app/external_data/domain/`):
  - `terrain.py`: categorías, regla de la pendiente, `TerrainProfile`.
  - `pv.py`: `PvLocation` (redondeo a 3 decimales, clave de la caché), `PvYield`, constantes `PEAK_POWER_KWP = 1`, `SYSTEM_LOSS_PCT = 14`, `LOCATION_DECIMALS = 3`.
  - `plot.py` gana `vertices`, `horizontal_distance_m` y `farthest_vertices` (en el plano UTM de RGB-25).
  - `errors.py` gana `ExternalServiceUnavailable` (`external_service_unavailable`, «No se pudo consultar el servicio externo. Introduce el dato a mano.»). Hereda de `CadastreError` para que las rutas la contesten con 503 sin tocar `_rejected`.
  - Puertos `ElevationGateway`, `TerrainCache`, `PvGateway`, `PvCache`.
- **Aplicación**: `GetTerrainProfile` y `GetPvYield` (caché de 30 días por estudio, transacciones cortas y ninguna conexión abierta mientras se llama a un servicio).
- **Infraestructura**: `HttpElevationGateway` (Open-Meteo, lotes de 100), `HttpPvGateway` (PVGIS `PVcalc`: `peakpower=1`, `loss=14`, `optimalangles=1`, `outputformat=json`; constantes con nombre), analizadores con lista blanca (`elevation_parser`, `pvgis_parser`, lectura JSON estricta en `json_support`: `NaN`/`Infinity` se rechazan), cachés `PostgresTerrainCache` y `PostgresPvCache`. `http_retry.get_body` acepta ahora la excepción a lanzar (por defecto la del Catastro, así que RGB-24/25 no cambian).
- **Migración `015_terrain_pv_cache.sql`** (la 014 ya existía): `terrain_cache (study_id, reference[14])` y `pv_cache (study_id, location "lat,lon" redondeada)`, ambas con `protect_study_table` (RLS forzada), upsert y `REVOKE DELETE, TRUNCATE`. Hay que aplicarla en producción antes de desplegar la API.
- **API**: `GET /api/cadastre/{reference}/terrain` → `{altitude_m, slope_pct, slope_category, estimated: true}`; `GET /api/cadastre/{reference}/pv` → `{annual_kwh_per_kwp, assumptions: {peak_power_kwp, system_loss_pct, optimal_angles, slope_deg, azimuth_deg}}`. Errores como RGB-18/25: 422, 404 `plot_not_found`, 503 `cadastre_unavailable` o `external_service_unavailable`.
- **Conexión con RGB-28**: `RefreshTechnicalData` rellena `polygonPlotArea` (`inspire`), `altitude` (`open_meteo`), `slope` y `slopeType` (`calculated`) y `pvProduction` (`pvgis`). Cableado en `refresh_technical_data_unit_of_work`.

## Decisiones

- **Regla de la pendiente.** Se toman los dos vértices más alejados del centroide (distancia horizontal en el plano UTM, al centímetro; un vértice repetido cuenta una vez y los empates conservan el orden del contorno). De los dos se usa el de mayor diferencia de altura absoluta con el centroide (el primero si empatan) y la pendiente es esa diferencia / su distancia horizontal, en %, redondeada a 1 decimal. Un vértice a distancia 0 no dice nada y se ignora; si no queda ninguno, la pendiente es `null` (sin categoría). Solo se piden 3 elevaciones por parcela (centroide + 2 vértices): el lote de 100 del cliente es una protección general, no se llega a usar con este flujo.
- **Categorías y límites** (igualdad exacta con las opciones de `slopeType`, probada contra el catálogo de RGB-28): menos de 3 % Llana; de 3 a menos de 10 Suave; de 10 a menos de 20 Moderada; de 20 a 35 **inclusive** Pronunciada; más de 35 Muy pronunciada. Las etiquetas del front dicen «< 3» y «> 35» (estrictos); en 10 y 20 el texto es ambiguo y se eligió el límite inferior inclusivo. La categoría se calcula sobre la pendiente ya redondeada a 1 decimal, para que nunca contradiga el valor mostrado, y es derivada: no se guarda (la caché guarda solo la altitud y la pendiente).
- **Límites de precisión de la malla de 90 m.** Open-Meteo devuelve la elevación de un modelo de ~90 m. En la parcela de prueba (2.900 m², fixture grabada) el centroide da 45 m y los vértices 29 y 33 m: 16 m de desnivel en 46 m, 34,6 %, cuando el terreno real de una parcela así rara vez pasa de unos pocos %. Con parcelas menores que la celda, los puntos caen en celdas vecinas y la pendiente es un orden de magnitud, no una medida; con parcelas que caben en una sola celda saldría 0 %. Por eso la respuesta lleva `estimated: true` y el front debe presentarla como estimada y editable. No se intenta suavizar ni interpolar (sería falsa precisión); el topográfico real llega por edición manual.
- **Caché.** Terreno por referencia de parcela (14 posiciones, como el contorno); un acierto de la caché no necesita ni el contorno. PVGIS por ubicación redondeada a 3 decimales (~110 m, la malla de radiación es mucho más gruesa): la ubicación sale del centroide del contorno (que va a su vez por su caché) y es exactamente lo que se pide a PVGIS, así que el valor cacheado corresponde a la clave. Una entrada caducada nunca sirve de reserva.
- **Hipótesis de PVGIS** (constantes con nombre y devueltas en `assumptions`): 1 kWp, pérdidas 14 % (valor por defecto de PVGIS), ángulos óptimos de inclinación y azimut (PVGIS los devuelve: p. ej. 35° y -3°). Se acepta un rendimiento entre 0 y 8.760 kWh/kWp·año (las horas de un año); fuera de eso, no disponible.
- **Errores del servicio.** Cualquier 4xx (400 con `error: true` de Open-Meteo o con `message`/`status` de PVGIS, 429), JSON inválido, `NaN`/`Infinity`, nº de elevaciones distinto, red, tiempo de espera y 5xx dan `ExternalServiceUnavailable`. Un reintento solo en red/tiempo/5xx (política de `http_retry`, 10 s).
- **Formato de los datos**: coma decimal y sin ceros finales: superficie del polígono y altitud y pendiente con hasta 1 decimal, producción FV entera. Los valores pasan por las reglas de RGB-28 (rango de pendiente 0-100 %, de altitud -500 a 9.000 m, opciones de `slopeType`): lo que no cabe no se escribe y se lista en `unmapped`.
- **Refresco, fuente por fuente.** Patrón de tres pasos (autoridad y fase → Catastro y después INSPIRE, Open-Meteo, PVGIS **sin conexión abierta** → escritura que vuelve a comprobar la fase). El Catastro sigue siendo obligatorio (si falla no se escribe nada, como en RGB-28). Cada una de las demás falla por separado: sus datos se quedan como estaban y se listan en `unavailable` (`inspire`, `open_meteo`, `pvgis`; también en la auditoría, junto a `unmapped`). El terreno y la FV necesitan el contorno: si INSPIRE falla, se declaran las tres no disponibles **sin volver a pedirlo** (repetiría la misma espera lenta); es una simplificación asumida (el PVGIS podría pedirse con las coordenadas del Catastro, pero no se hizo). `unmapped` solo cuenta los campos de las fuentes que sí respondieron, así que una fuente caída no se anota dos veces. Las reglas de RGB-28 no cambian: lo editado y lo manual se conservan, lo no editado se sustituye y pierde la verificación si cambia, todo auditado.
- `RefreshTechnicalData` recibe las tres fuentes como argumentos opcionales de solo palabra clave (`get_plot`, `get_terrain`, `get_pv`; sin ellas no se consultan). Así los tests de RGB-28 siguen intactos; la composición real las pasa siempre.

## Cambios a tests de RGB-28 (solo ampliar)

No se modificó ni se debilitó ninguna aserción. Se ampliaron `test_refresh_technical_data.py` (18 funciones de test nuevas), `test_technical_data_routes.py` (2: `unavailable`) y `test_technical_data_routes_postgres.py` (5 nuevos). Un único ajuste inevitable en este último: su fixture `client_for` ahora también simula los puertos de INSPIRE, Open-Meteo y PVGIS (`plot_gateway`, `elevation_gateway`, `pv_gateway`); sin eso el refresco llamaría a los servicios reales en CI. El resto de aserciones antiguas siguen valiendo tal cual (con todas las fuentes respondiendo, `unmapped == []`).

## Nota sobre la respuesta de `/refresh` (documentación de RGB-28)

`POST /api/projects/{code}/technical-data/refresh` devuelve ahora, además de la hoja y `unmapped`, `unavailable: string[]` (`inspire`, `open_meteo`, `pvgis`; vacío si todo respondió). `unmapped` incluye también los campos externos que una fuente que sí respondió no pudo rellenar (p. ej. `slope` y `slopeType` sin pendiente estimable). El cambio es aditivo: el cliente del front (RGB-51, `lib/technical-data-api.ts`) ignora claves desconocidas, así que no hay ajuste obligatorio; mostrar un aviso con `unavailable` queda para una tarea de front. No se reescribe `docs/plans/RGB-28/implementation_log.md`.

## Fixtures grabadas (solo lectura, 2026-11-01)

`pvgis_ok.json` (38,640 / 0,039), `pvgis_bad_request.json` (400), `open_meteo_ok.json` (centroide y los dos vértices más lejanos de `wfs_parcel_ok.xml`: 45, 29 y 33 m) y `open_meteo_error.json` (400 con `error: true`). Son coordenadas de la parcela de prueba, sin datos de clientes.

## Resultados

- `ruff check backend` y `ruff format backend`: limpios.
- `pytest backend` completo con Postgres real (`DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb`): **2798 passed** en 7 min 48 s, sin omitidos. Tests nuevos de RGB-26: 157 funciones (varias parametrizadas).
- Front: `npm --prefix frontend run typecheck` sin errores y `npm --prefix frontend run test` con 102 suites / 2302 tests en verde, sin tocar el front (el cambio de `/refresh` es aditivo).

# RGB-26 · Cierre: pendiente desde el relieve (2026-12-25)

## Qué se hizo

- **Dominio**: `backend/app/external_data/domain/relief_slope.py` con `mean_slope_pct(relief)`, port exacto de `frontend/lib/relief-readings.ts` + `frontend/lib/relief-api.ts` (caja métrica WGS84, anillo exterior de mayor área, relleno de huecos, 61 × 61 muestras, diferencias centrales de 2 m, par-impar, redondeo a 1 decimal). `terrain.py` queda con `TerrainProfile` solo de altitud y `PlotSlope` con `slope_category`; `sampling_positions` devuelve solo el centroide. Se retiran `farthest_vertices` y `horizontal_distance_m` de `Plot` por quedar sin uso.
- **Aplicación**: `GetPlotSlope` (`get_plot_slope.py`) usa `GetRelief` con margen 25 / lado 300 y su caché; si `parcel_clipped`, reintenta con lado 500; si sigue recortada devuelve `slope_pct=None`. `GetTerrainProfile` pide solo el centroide a Open-Meteo.
- **API**: `/api/cadastre/{reference}/terrain` compone altitud y pendiente con `terrain_unit_of_work` + `slope_unit_of_work`; `ReliefUnavailable` se contesta con el mismo 503. `dependencies.py` cablea `GetPlotSlope` en el refresco.
- **Refresco**: `external_mapping.py` separa `OPEN_METEO_FIELDS = ("altitude",)` e `IGN_RELIEF_FIELDS = ("slope", "slopeType")`; `RefreshTechnicalData` admite `get_slope` opcional, pide `ign_relief` como origen independiente y captura `ReliefUnavailable`; si falla INSPIRE, `ign_relief` también se marca no disponible.
- **Catálogo y migración**: `Source.IGN = "ign"`; `slope` pasa a `Source.IGN` y `slopeType` sigue `Source.CALCULATED`. `030_ign_slope_source.sql` amplía el CHECK de `technical_data.source` con `'ign'` sin tocar filas existentes. `catalog_cases.json` incluye `source` y los dos tests de paridad lo comparan.
- **Front**: `technical-data.ts` añade `"ign"` a `DatumSource`, `slope` con `source: "ign"` / `origin: "IGN"`, `SOURCE_NAMES.ign = "IGN"`; `isEstimate` acepta `ign`, `calculated` y muestras sin origen; `estimateNote` devuelve la nota del IGN 5 m o la de la malla antigua de ~90 m según la procedencia (para `slopeType` sigue la de la pendiente); `DatumRow` pinta esa nota y el origen «IGN · estimación» / «Calculado · estimación». `technical-data-api.ts` separa `open_meteo: "Altitud"` e `ign_relief: "Pendiente"`; `brief.ts` añade `ign: "IGN"`; `ReliefReadings` rotula «Pendiente media de la parte visible» si la parcela está recortada.
- **E2E y fixtures**: `open_meteo_ok.json` pasa a una sola elevación (centroide, 45 m); los tests unitarios de multi-punto usan una respuesta inline; `test_app.py` comprueba la elevación del centroide y una lectura del relieve grabado.

## Tests cambiados y por qué

- **Regla antigua de la pendiente (justificado por la decisión de producto):**
  - `backend/tests/external_data/domain/test_terrain.py`: se retiran los tests de `estimate_slope_pct` y de la regla de los dos vértices; se conservan y adaptan los de `TerrainProfile` (solo altitud) y se añaden los de `PlotSlope` y `sampling_positions` (solo centroide).
  - `backend/tests/external_data/domain/test_plot.py`: se retiran los tests de `farthest_vertices` y `horizontal_distance_m`, métodos eliminados por no tener más uso.
  - `backend/tests/external_data/application/test_get_terrain_profile.py`, `backend/tests/api/test_terrain_pv_routes.py`, `backend/tests/api/test_terrain_pv_routes_postgres.py`: el perfil ya no lleva pendiente; la ruta `/terrain` la recibe de un `GetPlotSlope` simulado (en Postgres, relieve plano para un 0 % estable).
  - `backend/tests/external_data/infrastructure/test_postgres_terrain_cache.py`: la caché antigua con `slope_pct` se lee ignorándolo.
  - `backend/tests/technical_data/application/test_external_mapping.py`, `test_refresh_technical_data.py`: `open_meteo` solo rellena `altitude`; `slope`/`slopeType` salen de `ign_relief` con `Source.IGN` / `Source.CALCULATED`; se añaden fallos independientes y el caso de INSPIRE caído.
  - `backend/tests/technical_data/domain/test_catalog.py` y `catalog_cases.json`: el catálogo de `slope` pasa a `ign`; la paridad con el front compara también `source`.
  - `backend/tests/e2e/test_app.py`, `test_elevation_parser.py`, `test_http_elevation_gateway.py` y `open_meteo_ok.json`: Open-Meteo recibe solo el centroide.
  - `frontend/__tests__/lib/technical-data-review-fixes.test.ts`, `technical-data.test.ts`, `technical-data-catalog-parity.test.ts`, `TechnicalDataEditorReviewFixes.test.tsx`, `TechnicalDataEditorFollowups.test.tsx`, `brief.test.ts`, `technical-data-api-unavailable.test.ts`, `ReliefViewer.test.tsx`: origen `IGN`, notas nueva/antigua, etiquetas de fuentes separadas y rótulo de pendiente recortada.
- **Tests nuevos:** `backend/tests/external_data/domain/test_relief_slope.py` (8 casos compartidos + fuera de ventana + huecos), `backend/tests/external_data/application/test_get_plot_slope.py` (reintento 500 m, recorte persistente, propagación de errores), `frontend/__tests__/lib/relief-slope-parity.test.ts` (mismos casos por `reliefFromResponse` + `calculateReadings`), `TestMigration030` en `test_postgres_technical_data.py` (aplicar 030 sobre una base con una fila `calculated` la conserva y acepta `ign`).

## No verificado

- No se ha probado contra los servicios reales (IGN/IDEE, Open-Meteo, Catastro, PVGIS): todo con fixtures y dobles, como el resto de la suite.
- La migración 030 solo se ha probado en Postgres local; no se ha aplicado en Supabase ni desplegado nada.
- No se ha abierto Notion ni tocado producción (fuera del alcance de esta sesión).
- Los pantallazos son con el build real y datos ficticios; no sustituyen una revisión visual humana en producción.

## Pantallazos (`screenshots/`, datos ficticios)

Build real de Next.js (`npm --prefix frontend run build`) con la API local y la demo ficticia (`PRY-2026-004`, estudio de demostración). Para la nota antigua se intercepta la lectura de `/technical-data` y se cambia el origen de `slope` a `calculated`; la nota nueva sale del dato `ign` sembrado por el refresco.

- [`slope-ign-note-light.png`](screenshots/slope-ign-note-light.png): tema claro; «IGN · estimación» y nota «Estimación: pendiente media de la parcela con el modelo del terreno del IGN (5 m).», con `slopeType` en «Calculado · estimación».
- [`slope-ign-note-dark.png`](screenshots/slope-ign-note-dark.png): el mismo estado en oscuro.
- [`slope-legacy-note-light.png`](screenshots/slope-legacy-note-light.png): tema claro con una fila antigua `calculated`; «Calculado · estimación» y nota «Estimación antigua con una malla de unos 90 m. Vuelve a obtener los datos técnicos para actualizarla.».
- [`slope-legacy-note-dark.png`](screenshots/slope-legacy-note-dark.png): el mismo estado antiguo en oscuro.

## Verificación ejecutada

- Backend: `DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb pytest backend -n auto -q` → **6880 passed** en 4:57 (Postgres local en el puerto 54329). `ruff check backend` y `ruff format --check backend` limpios.
- Front: `npm --prefix frontend run typecheck` limpio; `npm --prefix frontend run lint` solo con los 2 avisos preexistentes de `auth.test.ts`; `npm --prefix frontend test -- --runInBand` → **185 suites / 4235 tests passed**; `npm --prefix frontend run build` correcto.
- E2E de navegador: `scripts/e2e-local.sh --fresh` (con la API simulada de `backend/tests/e2e/app.py`, que ya incluye el relieve del IGN) → **8 passed**, incluido `opportunity-to-preliminary.spec.ts` con la consulta de datos técnicos.
- Migración 030 aplicada en Postgres local antes de arrancar la API y la siembra demo; no aplicada en Supabase.

## Revisión (Claude, 2026-12-25)

- **Fallo corregido:** una pendiente antigua (`calculated`) editada a mano aprendía el valor original nuevo del IGN pero conservaba la procedencia antigua; al pulsar «Restaurar» se habría visto el valor bueno con la nota de la malla de 90 m. `TechnicalDatum.refreshed` actualiza ahora la procedencia junto con el original (test en rojo antes).
- **Fixture corregida:** `open_meteo_ok.json` había quedado con 33 m, que es la altura de un vértice; el centroide grabado es 45 m.
- **Paridad con relieve real:** los casos compartidos eran planos, con la misma pendiente en todos los puntos, y no detectaban errores de muestreo. Se añade `recorded_plot`, con las respuestas grabadas de la parcela de prueba: 23,7 %, el valor que mostró el visor en la revisión de RGB-52.
- **Vuelta atrás:** la API anterior no conoce el origen `ign` ni la caché de terreno sin `slope_pct`. Si hay que volver a ella después de que alguien consulte datos técnicos, antes: `UPDATE technical_data SET source = 'calculated' WHERE source = 'ign'; UPDATE terrain_cache SET fetched_at = 'epoch';`. La migración 030 se puede dejar.
- **Seguimiento menor:** el subtítulo del bloque «Parcela» dice «Catastro, INSPIRE y Open-Meteo» y no nombra al IGN; la fila de la pendiente sí.

## Publicación (2026-12-26)

Migración 030, API `rgb-api-00042-yog` y PR #161 en producción. Probado con el IGN real en PRY-2026-001: de 0 % «Llana» (malla de 90 m) a 3,7 % «Suave» (IGN), el mismo valor que el visor 3D. Detalle y vuelta atrás en `docs/despliegue.md`.
