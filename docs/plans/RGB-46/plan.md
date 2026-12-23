# Plan RGB-46 — E2E del flujo completo de Oportunidad a Anteproyecto

## Objetivo

Cubrir con Playwright el flujo real completo **Oportunidad (0) → Inicio (1) → Briefing y concepto (2) → Anteproyecto (3) → Proyecto básico (4)**, incluyendo para cada promoción el intento rechazado por falta de autoridad (403, fase sin cambios y rechazo registrado en `auditoría`) y la promoción autorizada con congelado de versión y auditoría.

El test crea su **propia oportunidad desde la interfaz** (no reutiliza los proyectos de `seed_demo`) y debe poder repetirse contra la misma base de datos. Los servicios externos (Catastro, INSPIRE, Open-Meteo, PVGIS e IGN WCS) se simulan **solo** desde una entrada de aplicación exclusiva de tests, con las respuestas grabadas de `backend/tests/external_data/infrastructure/fixtures/`. El código de producción no cambia.

## Archivos previstos

- `docs/plans/RGB-46/plan.md` (este documento) e `implementation_log.md` al terminar.
- `backend/tests/e2e/__init__.py` y `backend/tests/e2e/app.py`: entrada FastAPI exclusiva de E2E.
  - Rechaza arrancar con `ENVIRONMENT` de producción o con `K_SERVICE` (Cloud Run).
  - Importa la app real (`backend.app.api.main.create_app`) y sustituye solo en este proceso la identidad de `AUTH_MODE=dev` y los cinco gateways HTTP por clientes reales con `httpx.MockTransport` alimentados con fixtures.
  - Cualquier petición externa no simulada falla; nunca sale a Internet.
  - Rutas de control exclusivas: `POST /__e2e__/identity` para cambiar rol/cualificaciones por proceso y `GET /__e2e__/audit` para leer `audit_events` y comprobar los rechazos.
- `backend/tests/e2e/test_app.py`: tests del entrypoint (guardas de producción/Cloud Run, identidad y simulación sin red).
- `frontend/e2e/opportunity-to-preliminary.spec.ts`: especificación Playwright del flujo completo.
- `frontend/package.json`: `test:e2e` ejecuta `portfolio.spec.ts` y el nuevo spec.
- `.github/workflows/ci.yml`: el job `e2e` arranca la API con la app de tests (`uvicorn backend.tests.e2e.app:create_e2e_app --factory`), la web con build apuntando a esa API y ejecuta ambos specs.
- `scripts/e2e-local.sh` (o comando documentado en el log): ejecución local en los puertos **8146** (API) y **3146** (front).
- `docs/plans/RGB-46/implementation_log.md`: decisiones, dudas, tiempos de las ejecuciones y resultado.

## Identidades y autoridad

La matriz de autoridad está en `backend/app/access/domain/policy.py`:

| Promoción | Fase origen | Autoridad | Identidad autorizada | Identidad sin autoridad |
| --- | --- | --- | --- | --- |
| 0 → 1 Inicio | 0 | socio o director | `partner` | `architect` |
| 1 → 2 Briefing y concepto | 1 | socio o director | `partner` | `architect` |
| 2 → 3 Anteproyecto | 2 | director de proyecto | `project_director` (en `DevProjectRoles` el rol de estudio `project_director` da la función de director de proyecto; `technical_lead` daría solo la de líder técnico) | `architect` |
| 3 → 4 Proyecto básico | 3 | director de proyecto | `project_director` | `architect` |

Cada primer intento se hace con la identidad sin autoridad:

1. En la interfaz se comprueba que la acción se muestra en su sitio (botón deshabilitado o panel con motivo).
2. Se intenta la promoción contra la API con la identidad sin autoridad y se espera **403**.
3. Se comprueba que la fase sigue igual (API de proyecto / interfaz).
4. Se consulta `GET /__e2e__/audit` y se verifica la fila de rechazo (`outcome=rejected`) de la entidad correspondiente.
5. Se cambia a la identidad autorizada con `POST /__e2e__/identity`, se promueve desde la interfaz y se verifica la nueva fase, la versión congelada en solo lectura y la fila de auditoría correcta.

## Recorrido de la especificación

1. **Alta** en `/opportunities/new` con datos ficticios; se obtiene el código `PRY-AAAA-NNN` de la cartera.
2. **Scoring** de la oportunidad (siete criterios), guardar y **promover 0 → 1**: denegado con `architect`, permitido con `partner`; verificar «Proyecto promovido a 1 · Inicio», plan congelado y auditoría.
3. **Ficha de fase 1**: rellenar los bloques manuales, intentar 1 → 2 denegado y permitido; verificar «La ficha v1 quedó congelada», «Ficha v1 congelada · solo lectura» y auditoría.
4. **Datos técnicos (fase 2)**: pulsar «Obtener datos técnicos» (servicios simulados), editar un dato y ver «Editado», restaurarlo o verificarlo; comprobar marcas de verificación.
5. **Brief (fase 2)**: rellenar campos obligatorios, aprobación del cliente y guardar; intentar 2 → 3 denegado y permitido; verificar «Brief v1 congelado · solo lectura» y auditoría.
6. **Relieve 3D** en fase 3, antes de promover a 4: fijar «Lado máximo de la vista» en `300 m`, pulsar «Ver relieve» y comprobar lecturas o, si Chromium sin GPU no tiene WebGL, el aviso exacto «Este navegador no puede mostrar el modelo 3D (WebGL no disponible).» (nunca un error).
7. **Pausa y reanudación** en fase 3 (antes de promover a 4), en `/plan-and-timing`: pausar con motivo y fecha prevista, ver «Reloj parado», reanudar y ver el historial.
8. **Paquete de anteproyecto (fase 3)**: rellenar sus cuatro puntos y guardar; intentar 3 → 4 denegado y permitido; verificar «Paquete de anteproyecto v1 congelado · solo lectura» y auditoría.

Los localizadores usan rol y nombre accesible; no se usa `waitForTimeout` ni los helpers de `frontend/e2e/demos/`.

## Simulación externa

Se instancian las clases HTTP reales (`HttpCadastreGateway`, `HttpPlotGateway`, `HttpElevationGateway`, `HttpPvGateway`, `HttpReliefGateway`) con `httpx.MockTransport` y se inyectan con `dependency_overrides` en la app de tests:

- Catastro DNPRC/CPMRC: `dnprc_ok.xml`, `cpmrc_ok.xml` para `9872023VH5797S0001WX`.
- INSPIRE WFS: `wfs_parcel_ok.xml` para la parcela `4714805BC6841S` (área 2908 m²).
- Open-Meteo: `open_meteo_ok.json` (altitudes `[45.0, 29.0, 33.0]`).
- PVGIS: `pvgis_ok.json` (producción anual 1617.61, inclinación 35°, azimut -3°).
- IGN WCS: `wcs_arcgrid_ok.asc` para la ventana 25×27 (`margin=25`, `max_side=300`, 125–131,18 m).

Cualquier URL/método/parámetro no previsto lanza un error para que el test falle y nunca se haga una llamada real.

## Comprobaciones previas al PR

- `ruff check backend` y `ruff format --check backend`.
- `pytest backend -n 4` con la base local de tests.
- `npm --prefix frontend run lint`, `typecheck`, `test` y `build`.
- Spec completo al menos 3 veces en local, dos sobre la misma base de datos, con tiempos registrados en `implementation_log.md`.
- `portfolio.spec.ts` sigue en verde.
- Captura de pantalla del resultado del flujo en `docs/plans/RGB-46/screenshots/` para el PR.
- Base de datos local aislada `rgb_46` en el puerto 54329 (nunca `rgb` ni el puerto 5432) y borrada al terminar.
