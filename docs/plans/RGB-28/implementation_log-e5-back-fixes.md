# E5 · Registro de implementación de los arreglos de back (RGB-24, RGB-26, RGB-28)

Rama `e5/back-review-fixes`. Origen: auditoría de producción del 2026-12-03. Sin migración,
sin despliegue y sin tocar Notion ni Supabase.

El punto de partida era el trabajo a medias del worktree, conservado tal cual y agrupado en un
commit WIP. TDD: cada comportamiento tiene su test; el que faltaba (la auditoría del tipo de
pendiente en «Volver a consultar») se escribió primero. Además, todos los tests nuevos se
comprobaron en rojo restaurando temporalmente las versiones de `origin/main` de los archivos de
producción y volviendo después al código del worktree.

## Qué se hizo

### 1. RGB-28 · El tipo de pendiente sigue a la pendiente

- La regla de categorías (`SLOPE_CATEGORIES`, `STEEP_LIMIT_PCT` y `slope_category`) se movió al
  kernel compartido `backend/app/shared/domain/slope.py`. `external_data/domain/terrain.py`
  mantiene sus nombres públicos como re-export, así que la regla y sus cortes no cambian.
- `technical_data/domain/technical_data.py`: al editar o restaurar `slope`, y al volver a
  consultar cuando la respuesta incluye `slope` o `slopeType`, el tipo se recalcula desde el
  valor vigente de la pendiente. Se guarda como dato calculado nuevo (`refreshed`): valor y
  original pasan a la categoría, el origen es `calculated` y la verificación se pierde si el
  valor cambia.
- Se respeta a la persona: si `slopeType` está editado (valor distinto del original), o se
  escribió a mano (`manual` con valor), no se toca. Una pendiente vacía no recalcula nada y
  editar otro dato no cambia el tipo.
- `technical_data/application/datum_operation.py`: cada dato que cambia por arrastre genera su
  propio evento de auditoría (`technical_datum`, `CODIGO/slopeType`, acción `recalculate`,
  `{value, verified}` antes y después y `derived_from`). En «Volver a consultar» el cambio ya
  entra en el resumen `changed` del evento `refresh`.
- El contrato de `PUT` y `restore` no cambia: devuelven el dato pedido. El front debe recargar
  la hoja (o `slopeType`) tras editar o restaurar la pendiente; queda como seguimiento de front.

### 2. RGB-28 · La alerta de superficies nombra el origen real

- `technical_data/domain/alerts.py`: `evaluate_alerts` y `area_mismatch` reciben el conjunto de
  datos puestos por una persona. El mensaje usa «la superficie del Catastro» o «la superficie
  catastral introducida a mano», y «la del polígono» o «la del polígono introducida a mano».
- `technical_data/application/get_alerts.py`: el conjunto se construye desde la hoja (`edited` o
  `source == manual`).

### 3. RGB-24 · Solar sin uso ni superficie de parcela

- `external_data/infrastructure/http_cadastre_gateway.py`: `Consulta_DNPRC` pasa al servicio
  REST (`OVCWcfCallejero/COVCCallejero.svc/rest/Consulta_DNPRC`) con `RefCat`; `Consulta_CPMRC`
  sigue en el servicio anterior.
- `external_data/infrastructure/cadastre_parser.py`: la superficie de parcela sale de
  `bico/finca/dff/ss`, también en inmuebles construidos; si el nodo no está, se mantiene la suma
  de `lspr/spr/dspr/ssp`.
- `technical_data/application/cadastral_mapping.py`: el uso se compara sin tildes, sin
  mayúsculas y sin puntuación, y se añaden los alias del Catastro
  «…suelos sin edificar» → «Suelo sin edificar» y «Almacén-Estacionamiento» → «Almacén y
  estacionamiento». Los usos agrarios siguen sin opción y no se mapean.
- Fixtures saneadas y ficticias: `dnprc_ok.xml` regrabado con `finca` y `dnprc_unbuilt_ok.xml`
  (solar, sin unidades y con superficie en `finca/dff/ss`).
- La caché de 30 días no se invalida: lo ya guardado seguirá sin superficie hasta que caduque.

### 4. RGB-26 · Producción FV no disponible

- `external_data/infrastructure/http_pv_gateway.py`: el cliente separa el directorio y el nombre
  de la herramienta de `BASE_URL`, de modo que la petición va a la ruta exacta
  `/api/v5_2/PVcalc` y no a `/api/v5_2/PVcalc/` (PVGIS contestaba 404 a la barra final).
- Open-Meteo e INSPIRE toleran la barra final y no se tocan.

## Decisiones

- **Regla de pendiente compartida, sin duplicarla:** el dominio de datos técnicos no puede
  importar `external_data`; ambos contextos usan el kernel compartido. Los cortes y las opciones
  se mantienen literalmente.
- **La persona manda:** un tipo editado o escrito a mano no se recalcula, aunque cambie la
  pendiente. Un tipo calculado solo se reconstruye cuando la pendiente cambia.
- **Evento propio para lo derivado:** la auditoría distingue la acción de la persona (`edit`,
  `restore`) de la consecuencia calculada (`recalculate`) y deja `derived_from`.
- **Servicio REST solo para `DNPRC`:** es el que añade `finca` sin cambiar los nodos ni los
  errores conocidos; `CPMRC` se queda como estaba.
- **Sin cambios de producto pendientes:** no se tocó qué pendiente cuenta, ni los cortes de las
  categorías, ni los requisitos de promoción de RGB-32, ni quién puede editar datos técnicos.

## Tests

- Dominio de datos técnicos (`backend/tests/technical_data/domain/test_technical_data.py`):
  editar, restaurar, refrescar, tipos editado y manual preservados, misma pendiente sin cambios,
  otro dato sin efecto y cortes de categoría.
- Aplicación de datos técnicos (`test_write_use_cases.py` y `test_refresh_technical_data.py`):
  guardado de los dos datos, dos eventos de auditoría con `recalculate` y `derived_from`, y el
  resumen `changed` del evento `refresh` cuando el tipo se recalcula desde la pendiente que
  mantuvo la persona.
- Dominio y aplicación de alertas: las cuatro combinaciones de origen de las superficies.
- Infraestructura y mapeo del Catastro: ruta REST y `RefCat`, `finca/dff/ss`, respaldo por
  subparcelas, superficie no numérica, solar sin unidades y alias de uso.
- Infraestructura de PVGIS: la ruta no lleva barra final.

## Verificación

Comandos ejecutados desde la raíz del worktree:

- `ruff check backend`: limpio.
- `ruff format --check backend`: limpio (`484 files already formatted`).
- `pytest backend/tests/technical_data backend/tests/external_data` con
  `DATABASE_URL=postgresql://rgb:rgb@localhost:54329/rgb_e5_test`: **1004 passed**.
- `pytest backend` con la misma base: **4114 passed, 70 failed, 148 errors** (18:07).
  - **106 errores no son del código**: el entorno global tiene `pytest-base-url` 2.1.0, que
    choca con el fixture `base_url` de `tests/api/test_brief_routes_postgres.py` y
    `tests/api/test_sheet_promote_routes_postgres.py` (`ScopeMismatch`). Esos dos archivos, con
    `-p no:base_url`, dan **106 passed**. La CI no instala ese plugin (no está en
    `requirements-dev.txt`).
  - Los **70 fallos y los 42 errores restantes** son de autenticación: el PyJWT del sistema
    (2.3.0) lanza `NotImplementedError` al construir JWKS con claves EC
    (`test_supabase_jwt_verifier.py`, `test_auth_*`, `test_mfa_switch_postgres.py`, etc.),
    como avisaba la tarea. No afectan a `technical_data` ni a `external_data`.
- Rojo comprobado con las versiones de `origin/main` de los archivos tocados:
  - pendiente: 7 fallos en dominio y 3 en aplicación (incluido el evento `recalculate`);
  - alerta de superficies: 4 fallos en dominio y 1 en aplicación;
  - Catastro: 1 fallo en gateway, 2 en parser y 5 en mapeo;
  - PVGIS: 1 fallo por la barra final.
- Postgres: `docker compose up -d` no pudo publicar el 54329 porque ya lo ocupaba el contenedor
  `testers-db-1`; se reutilizó su servidor con una base nueva y vacía, `rgb_e5_test`.

## Sin migración

No hay migración: los cambios son de dominio, aplicación, gateways, parser, mapeo y tests. No se
desplegó nada, no se tocó producción, Notion ni Supabase.

## Seguimientos

- Front: recargar la hoja (o `slopeType`) después de editar o restaurar la pendiente.
- Los datos del Catastro ya cacheados seguirán sin superficie de parcela hasta que caduquen
  (30 días).
